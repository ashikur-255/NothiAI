"""Image processing: preprocessing (EXIF orientation, grayscale, denoise, contrast, upscaling, deskew,
90° rotation correction) followed by OCR. Supports JPG/JPEG/PNG and multi-page TIFF.
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from app.core.exceptions import ProcessingError
from app.processors.base import PageContent, ProcessedDocument, ProgressCallback
from app.processors.ocr_processor import OCREngine, OCRResult, get_ocr_engine

MIN_OCR_WIDTH = 1400
MAX_OCR_SIDE = 3500


def _estimate_skew(gray: Image.Image, max_angle: float = 5.0, step: float = 0.5) -> float:
    """Projection-profile deskew: find angle maximizing variance of row sums of the binarized image."""
    small = gray.copy()
    small.thumbnail((800, 800))
    arr = np.asarray(small, dtype=np.uint8)
    threshold = arr.mean() - 0.5 * arr.std()
    binary = Image.fromarray(((arr < threshold) * 255).astype(np.uint8))
    best_angle, best_score = 0.0, -1.0
    angle = -max_angle
    while angle <= max_angle + 1e-9:
        rotated = np.asarray(binary.rotate(angle, resample=Image.BILINEAR, expand=False, fillcolor=0), dtype=np.float32)
        profile = rotated.sum(axis=1)
        score = float(np.var(profile))
        if score > best_score:
            best_score, best_angle = score, angle
        angle += step
    return best_angle


def preprocess_image(image: Image.Image, *, deskew: bool = True) -> tuple[Image.Image, list[str]]:
    steps: list[str] = []
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "P"):
        background = Image.new("RGB", image.size, (255, 255, 255))
        rgba = image.convert("RGBA")
        background.paste(rgba, mask=rgba.split()[-1])
        image = background
        steps.append("flatten_alpha")
    gray = image.convert("L")
    steps.append("grayscale")
    w, h = gray.size
    if w < MIN_OCR_WIDTH:
        scale = MIN_OCR_WIDTH / max(w, 1)
        gray = gray.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
        steps.append(f"upscale_x{scale:.2f}")
    elif max(w, h) > MAX_OCR_SIDE:
        gray.thumbnail((MAX_OCR_SIDE, MAX_OCR_SIDE), Image.LANCZOS)
        steps.append("downscale")
    gray = gray.filter(ImageFilter.MedianFilter(size=3))
    steps.append("median_denoise")
    gray = ImageOps.autocontrast(gray, cutoff=1)
    steps.append("autocontrast")
    if deskew:
        angle = _estimate_skew(gray)
        if abs(angle) >= 0.5:
            gray = gray.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=255)
            steps.append(f"deskew_{angle:+.1f}deg")
    return gray, steps


def _score(result: OCRResult) -> float:
    conf = max(result.confidence or 0.0, 0.0)
    return (conf ** 3) * min(len(result.text.strip()), 600)


def ocr_with_orientation(engine: OCREngine, image: Image.Image) -> tuple[OCRResult, int]:
    """OCR an image, correcting 90/180/270 degree rotations when the text appears rotated."""
    rotation = engine.detect_rotation(image)
    if rotation:
        rotated_img = image.rotate(-rotation, expand=True, fillcolor=255)
        res = engine.recognize(rotated_img)
        if len(res.text.strip()) >= 15 and (res.confidence or 0.0) >= 0.55:
            return res, rotation
    result = engine.recognize(image)
    if (result.confidence or 0.0) < 0.80 or len(result.text.strip()) < 40:
        best, best_rot = result, 0
        for rot in (90, 270, 180):
            candidate = engine.recognize(image.rotate(-rot, expand=True, fillcolor=255))
            if _score(candidate) > _score(best) * 1.15:
                best, best_rot = candidate, rot
        if ((best.confidence or 0.0) < 0.60 or len(best.text.strip()) < 20) and engine.name == "tesseract":
            from app.processors.ocr_processor import RapidOCREngine

            if RapidOCREngine.available():
                fallback_img = image.rotate(-best_rot, expand=True, fillcolor=255) if best_rot else image
                fb_res = RapidOCREngine().recognize(fallback_img)
                if _score(fb_res) > _score(best):
                    return fb_res, best_rot
        return best, best_rot
    return result, 0


def ocr_pil_image(image: Image.Image, *, engine: OCREngine | None = None, deskew: bool = True) -> tuple[OCRResult, list[str]]:
    engine = engine or get_ocr_engine()
    prepared, steps = preprocess_image(image, deskew=deskew)
    result, rotation = ocr_with_orientation(engine, prepared)
    if rotation:
        steps.append(f"rotated_{rotation}deg")
    return result, steps


class ImageProcessor:
    def process(self, data: bytes, *, progress: ProgressCallback | None = None) -> ProcessedDocument:
        try:
            img = Image.open(io.BytesIO(data))
            img.load()
        except Exception as exc:
            raise ProcessingError(f"Image is corrupted or unreadable: {type(exc).__name__}", code="corrupted_file") from exc
        engine = get_ocr_engine()
        frames = getattr(img, "n_frames", 1) or 1
        doc = ProcessedDocument(file_type="image", is_scanned=True, ocr_used=True, page_count=frames)
        doc.metadata.update({"format": img.format, "mode": img.mode, "frames": frames, "ocr_engine": engine.name})
        all_steps: set[str] = set()
        for index in range(frames):
            try:
                img.seek(index)
            except EOFError:
                break
            frame = img.copy()
            result, steps = ocr_pil_image(frame, engine=engine)
            all_steps.update(s.split("_x")[0] for s in steps)
            if not result.text.strip():
                doc.warnings.append(f"Page {index + 1}: OCR produced no text")
            doc.pages.append(
                PageContent(
                    page_number=index + 1,
                    text=result.text,
                    method="ocr",
                    confidence=result.confidence,
                    width=float(frame.width),
                    height=float(frame.height),
                )
            )
            if progress:
                progress(index + 1, frames, f"OCR page {index + 1}/{frames}")
        doc.metadata["preprocessing"] = sorted(all_steps)
        return doc
