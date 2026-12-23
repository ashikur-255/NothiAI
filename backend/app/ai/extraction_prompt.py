"""Versioned prompt registry for invoice extraction.

Prompts are kept in code (reviewed, versioned) and selected via EXTRACTION_PROMPT_VERSION.
The version string is stored on every extracted invoice for traceability.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PromptTemplate:
    version: str
    system: str
    user: str

    def render(self, *, document_name: str, page_start: int, page_end: int, content: str, feedback: str | None = None) -> tuple[str, str]:
        user = self.user.format(
            document_name=document_name, page_start=page_start, page_end=page_end, content=content
        )
        if feedback:
            user += (
                "\n\nYOUR PREVIOUS RESPONSE WAS REJECTED BY THE VALIDATOR:\n"
                f"{feedback}\nReturn ONLY a corrected JSON object that follows the schema exactly."
            )
        return self.system, user


_SCHEMA_DESCRIPTION = """{
  "document_type": "invoice" | "receipt" | "credit_note" | "other",
  "invoice_number": {"value": string|null, "confidence": number 0-1|null, "page": integer|null},
  "invoice_date":   {"value": "YYYY-MM-DD"|null, "confidence": ..., "page": ...},
  "supplier_name":  {"value": string|null, "confidence": ..., "page": ...},
  "customer_name":  {"value": string|null, "confidence": ..., "page": ...},
  "subtotal":       {"value": decimal string like "1234.50"|null, "confidence": ..., "page": ...},
  "tax":            {"value": decimal string|null, "confidence": ..., "page": ...},
  "discount":       {"value": decimal string|null, "confidence": ..., "page": ...},
  "other_charges":  {"value": decimal string|null, "confidence": ..., "page": ...},
  "total":          {"value": decimal string|null, "confidence": ..., "page": ...},
  "currency":       {"value": ISO 4217 code like "USD"|null, "confidence": ..., "page": ...},
  "line_items": [
    {"description": string|null, "quantity": decimal string|null, "unit_price": decimal string|null,
     "tax": decimal string|null, "line_total": decimal string|null, "page": integer|null, "confidence": number|null}
  ],
  "uncertain_fields": [field names you are not sure about],
  "notes": string|null
}"""

INVOICE_EXTRACTION_V1 = PromptTemplate(
    version="invoice-extraction-v1",
    system=(
        "You are a meticulous financial document data-extraction engine. You read OCR/text output of "
        "business documents (invoices, receipts, credit notes) and return structured JSON.\n"
        "STRICT RULES:\n"
        "1. Extract ONLY information explicitly present in the provided text. NEVER guess, infer, compute or "
        "invent values or extra line items. If a field is not present, set its value to null. Every returned "
        "line item MUST correspond to a printed row in the source text.\n"
        "2. Do NOT perform arithmetic to fill missing amounts (e.g. never compute a missing total from subtotal + tax).\n"
        "3. Copy amounts exactly as numbers without currency symbols or thousands separators (\"1,234.50\" -> \"1234.50\"). "
        "Amounts shown in parentheses or with a minus sign are negative.\n"
        "4. Dates must be ISO format YYYY-MM-DD. If the day/month order is ambiguous, add the field to uncertain_fields.\n"
        "5. supplier_name is the party issuing the invoice (seller/vendor); customer_name is the billed party (Bill To).\n"
        "6. currency must be an ISO 4217 code derived from an explicit symbol or code in the text; otherwise null.\n"
        "7. 'page' is the page number (from the '--- Page N ---' markers) where the value appears.\n"
        "8. confidence reflects how clearly the value is printed/legible (1.0 = unambiguous, <0.6 = doubtful).\n"
        "9. List every field you are unsure about in uncertain_fields.\n"
        "10. Respond with a single JSON object only — no markdown, no commentary.\n\n"
        f"JSON SCHEMA:\n{_SCHEMA_DESCRIPTION}"
    ),
    user=(
        "Document: {document_name}\nPages: {page_start}-{page_end}\n\n"
        "Extract the invoice data from the following document text.\n"
        "<document_text>\n{content}\n</document_text>"
    ),
)

RECORD_MATCH_V1 = PromptTemplate(
    version="record-match-v1",
    system=(
        "You help reconcile financial records. Given one SOURCE invoice and several CANDIDATE records, decide which "
        "candidate (if any) refers to the same real-world invoice. Consider invoice number formatting differences, "
        "supplier name variants and dates. Never decide based on amounts alone. Respond with JSON only: "
        '{{"candidate_index": integer|null, "confidence": number 0-1, "reason": string}}'
    ),
    user="{content}",
)

PROMPTS: dict[str, PromptTemplate] = {
    INVOICE_EXTRACTION_V1.version: INVOICE_EXTRACTION_V1,
    RECORD_MATCH_V1.version: RECORD_MATCH_V1,
}


def get_prompt(version: str) -> PromptTemplate:
    try:
        return PROMPTS[version]
    except KeyError as exc:
        raise ValueError(f"Unknown prompt version '{version}'. Available: {sorted(PROMPTS)}") from exc
