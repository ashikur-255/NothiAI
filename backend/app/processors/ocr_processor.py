"""OCR engine abstraction.

Engines:
  * tesseract — pytesseract + Tesseract binary (used in Docker image; supports OSD rotation detection)
  * rapidocr  — PaddleOCR detection/recognition models running on ONNX Runtime (pip-installable,
                no system binary needed; used for local development on machines without Tesseract)

`OCR_ENGINE=auto` prefers Tesseract when the binary is available, otherwise RapidOCR.
"""
from __future__ import annotations

import shutil
import threading
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from app.core.config import settings
from app.core.exceptions import ProcessingError
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class OCRLine:
    text: str
    confidence: float
    box: tuple[float, float, float, float] | None = None  # x0, y0, x1, y1


@dataclass
class OCRResult:
    text: str
    confidence: float | None
    engine: str
    lines: list[OCRLine] = field(default_factory=list)


class OCREngine:
    name = "base"

    def recognize(self, image: Image.Image) -> OCRResult:  # pragma: no cover - interface
        raise NotImplementedError

    def detect_rotation(self, image: Image.Image) -> int | None:
        """Return clockwise rotation (0/90/180/270) needed to make text upright, if detectable."""
        return None


def _group_lines(lines: list[OCRLine]) -> str:
    """Rebuild reading order: group boxes into rows by vertical overlap, then sort left-to-right."""
    boxed = [ln for ln in lines if ln.box]
    if not boxed:
        return "\n".join(ln.text for ln in lines)
    boxed.sort(key=lambda ln: (ln.box[1] + ln.box[3]) / 2)
    rows: list[list[OCRLine]] = []
    for ln in boxed:
        cy = (ln.box[1] + ln.box[3]) / 2
        h = max(ln.box[3] - ln.box[1], 1)
        if rows:
            last = rows[-1]
            ly = sum((x.box[1] + x.box[3]) / 2 for x in last) / len(last)
            lh = max(sum(x.box[3] - x.box[1] for x in last) / len(last), 1)
            if abs(cy - ly) < 0.5 * max(h, lh):
                last.append(ln)
                continue
        rows.append([ln])
    out = []
    for row in rows:
        row.sort(key=lambda x: x.box[0])
        out.append("   ".join(x.text for x in row))
    return "\n".join(out)


class TesseractEngine(OCREngine):
    name = "tesseract"

    def __init__(self) -> None:
        import pytesseract

        if settings.TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
        self._pt = pytesseract

    @staticmethod
    def available() -> bool:
        if settings.TESSERACT_CMD:
            return shutil.which(settings.TESSERACT_CMD) is not None or __import__("os").path.exists(settings.TESSERACT_CMD)
        return shutil.which("tesseract") is not None

    def _run_tesseract(self, image: Image.Image, *, psm: int) -> OCRResult:
        data = self._pt.image_to_data(
            image, lang=settings.OCR_LANGUAGE, config=f"--psm {psm}", output_type=self._pt.Output.DICT
        )
        lines: dict[tuple, list[tuple[str, float, tuple]]] = {}
        for i, word in enumerate(data["text"]):
            if not word or not word.strip():
                continue
            conf = float(data["conf"][i])
            if conf < 0:
                continue
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            box = (data["left"][i], data["top"][i], data["left"][i] + data["width"][i], data["top"][i] + data["height"][i])
            lines.setdefault(key, []).append((word, conf / 100.0, box))
        ocr_lines: list[OCRLine] = []
        for words in lines.values():
            text = " ".join(w for w, _, _ in words)
            conf = sum(c for _, c, _ in words) / len(words)
            x0 = min(b[0] for _, _, b in words)
            y0 = min(b[1] for _, _, b in words)
            x1 = max(b[2] for _, _, b in words)
            y1 = max(b[3] for _, _, b in words)
            ocr_lines.append(OCRLine(text=text, confidence=conf, box=(x0, y0, x1, y1)))
        confidence = (sum(ln.confidence for ln in ocr_lines) / len(ocr_lines)) if ocr_lines else None
        return OCRResult(text=_group_lines(ocr_lines), confidence=confidence, engine=self.name, lines=ocr_lines)

    @staticmethod
    def _binarize_for_noisy_scan(image: Image.Image) -> Image.Image:
        """Background-aware dark-ink threshold for low-contrast noisy scans (prevents Otsu speckle)."""
        from PIL import ImageFilter

        gray = image.convert("L").filter(ImageFilter.MedianFilter(size=3))
        arr = np.asarray(gray, dtype=np.float32)
        # Paper background is the upper quantile (documents are predominantly light paper)
        bg = float(np.percentile(arr, 75))
        upper = arr[arr >= np.percentile(arr, 40)]
        mad = float(np.median(np.abs(upper - bg))) if upper.size else 10.0
        sigma = max(mad * 1.4826, 6.0)
        # Keep only pixels substantially darker than paper background (true ink)
        thresh = max(40.0, bg - max(38.0, 4.0 * sigma))
        binary = np.where(arr < thresh, 0, 255).astype(np.uint8)
        return Image.fromarray(binary)

    @staticmethod
    def _ocr_score(res: OCRResult) -> float:
        conf = max(res.confidence or 0.0, 0.0)
        return (conf ** 3) * min(len(res.text.strip()), 600)

    def recognize(self, image: Image.Image) -> OCRResult:
        best = self._run_tesseract(image, psm=3)
        if len(best.text.strip()) >= 25 and (best.confidence or 0.0) >= 0.65:
            return best
        # Low-contrast or noisy scans often need paper-aware binarization + PSM 6
        binarized = self._binarize_for_noisy_scan(image)
        for cand in (
            self._run_tesseract(binarized, psm=6),
            self._run_tesseract(image, psm=6),
        ):
            if self._ocr_score(cand) > self._ocr_score(best):
                best = cand
        return best

    def detect_rotation(self, image: Image.Image) -> int | None:
        try:
            osd = self._pt.image_to_osd(image, output_type=self._pt.Output.DICT)
            return int(osd.get("rotate", 0)) % 360
        except Exception:  # OSD fails on images with little text
            return None


class RapidOCREngine(OCREngine):
    name = "rapidocr"
    _lock = threading.Lock()
    _instance = None

    def __init__(self) -> None:
        with RapidOCREngine._lock:
            if RapidOCREngine._instance is None:
                from rapidocr_onnxruntime import RapidOCR

                RapidOCREngine._instance = RapidOCR()
        self._ocr = RapidOCREngine._instance

    @staticmethod
    def available() -> bool:
        try:
            import rapidocr_onnxruntime  # noqa: F401

            return True
        except Exception:
            return False

    def recognize(self, image: Image.Image) -> OCRResult:
        arr = np.array(image.convert("RGB"))
        result, _elapse = self._ocr(arr, use_cls=True)
        lines: list[OCRLine] = []
        for item in result or []:
            box_pts, text, score = item
            xs = [p[0] for p in box_pts]
            ys = [p[1] for p in box_pts]
            lines.append(OCRLine(text=str(text), confidence=float(score), box=(min(xs), min(ys), max(xs), max(ys))))
        confidence = (sum(ln.confidence for ln in lines) / len(lines)) if lines else None
        return OCRResult(text=_group_lines(lines), confidence=confidence, engine=self.name, lines=lines)


_engine: OCREngine | None = None
_engine_lock = threading.Lock()


def get_ocr_engine() -> OCREngine:
    global _engine
    with _engine_lock:
        if _engine is not None:
            return _engine
        choice = settings.OCR_ENGINE
        if choice == "none":
            raise ProcessingError("OCR is disabled (OCR_ENGINE=none)", code="ocr_unavailable")
        if choice in ("auto", "tesseract") and TesseractEngine.available():
            _engine = TesseractEngine()
        elif choice in ("auto", "rapidocr") and RapidOCREngine.available():
            _engine = RapidOCREngine()
        elif choice == "tesseract":
            raise ProcessingError("Tesseract binary not found; install tesseract-ocr or set OCR_ENGINE=auto", code="ocr_unavailable")
        else:
            raise ProcessingError("No OCR engine is available (install tesseract-ocr or rapidocr-onnxruntime)", code="ocr_unavailable")
        logger.info("OCR engine selected: %s", _engine.name)
        return _engine


def ocr_engine_name() -> str:
    try:
        return get_ocr_engine().name
    except ProcessingError:
        return "unavailable"
