"""End-to-end REST API tests: Auth, RBAC, Upload, Dedup, Processing, Manual Review, Validation,
Cross-Verification (PDF-to-PDF & PDF-to-Excel), Search (keyword & semantic), Job failure/retry, Analytics.
"""
from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient

from tests.conftest import (
    SAMPLE_INVOICE_2_TEXT,
    SAMPLE_INVOICE_TEXT,
    make_digital_pdf,
    make_excel_workbook,
    make_invoice_image,
)


def test_auth_lifecycle_and_rbac(client: TestClient):
    # Protected route requires auth
    assert client.get("/api/v1/documents").status_code == 401

    # Register first user -> Admin
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "boss@corp.com", "full_name": "Boss Admin", "password": "Password123!"},
    )
    assert r.status_code == 201
    admin_token = r.json()["access_token"]
    assert r.json()["user"]["role"] == "admin"

    # Register second user WITHOUT role -> MUST default strictly to viewer
    r2 = client.post(
        "/api/v1/auth/register",
        json={"email": "viewer@corp.com", "full_name": "Read Only", "password": "Password123!"},
    )
    assert r2.status_code == 201
    viewer_id = r2.json()["user"]["id"]
    viewer_token = r2.json()["access_token"]
    assert r2.json()["user"]["role"] == "viewer"

    # Attempt self-escalation via registration payload -> STILL forced to viewer
    r_esc = client.post(
        "/api/v1/auth/register",
        json={"email": "hacker@corp.com", "full_name": "Self Escalator", "password": "Password123!", "role": "admin"},
    )
    assert r_esc.status_code == 201
    assert r_esc.json()["user"]["role"] == "viewer"

    # /me & /permissions work
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    me = client.get("/api/v1/auth/me", headers=viewer_headers)
    assert me.status_code == 200 and me.json()["email"] == "viewer@corp.com"
    perms = client.get("/api/v1/auth/permissions", headers=viewer_headers)
    assert perms.status_code == 200 and perms.json()["permissions"]["upload_documents"] is False

    # Viewer cannot upload documents, inspect audit logs, system config, or manage users
    pdf = make_digital_pdf([SAMPLE_INVOICE_TEXT])
    assert client.post("/api/v1/documents/upload", headers=viewer_headers, files=[("files", ("inv.pdf", pdf, "application/pdf"))]).status_code == 403
    assert client.get("/api/v1/analytics/audit-logs", headers=viewer_headers).status_code == 403
    assert client.get("/api/v1/analytics/system", headers=viewer_headers).status_code == 403
    assert client.get("/api/v1/auth/users", headers=viewer_headers).status_code == 403

    # Admin uploads 2 docs so we can test role-wise invoice/verification/delete boundaries
    pdf2 = make_digital_pdf([SAMPLE_INVOICE_2_TEXT])
    up = client.post(
        "/api/v1/documents/upload",
        headers=admin_headers,
        files=[
            ("files", ("inv1.pdf", pdf, "application/pdf")),
            ("files", ("inv2.pdf", pdf2, "application/pdf")),
        ],
    )
    assert up.status_code == 201
    doc1_id = up.json()["items"][0]["document"]["id"]
    doc2_id = up.json()["items"][1]["document"]["id"]
    inv1_id = client.get(f"/api/v1/documents/{doc1_id}/results", headers=admin_headers).json()["invoices"][0]["id"]

    # Viewer cannot edit invoice, reprocess, run verification, or delete
    assert client.patch(f"/api/v1/invoices/{inv1_id}", headers=viewer_headers, json={"supplier_name": "Nope"}).status_code == 403
    assert client.post(f"/api/v1/documents/{doc1_id}/reprocess", headers=viewer_headers).status_code == 403
    assert client.post("/api/v1/verifications", headers=viewer_headers, json={"source_document_id": doc1_id, "target_document_id": doc2_id}).status_code == 403
    assert client.delete(f"/api/v1/documents/{doc1_id}", headers=viewer_headers).status_code == 403

    # Admin promotes viewer -> Document Reviewer
    prom1 = client.patch(f"/api/v1/auth/users/{viewer_id}", headers=admin_headers, json={"role": "reviewer"})
    assert prom1.status_code == 200 and prom1.json()["role"] == "reviewer"

    # Reviewer CAN edit invoice fields, CANNOT final-approve, CANNOT run verification, CANNOT delete, CANNOT view audit logs
    assert client.patch(f"/api/v1/invoices/{inv1_id}", headers=viewer_headers, json={"supplier_name": "Acme Industrial Ltd."}).status_code == 200
    assert client.patch(f"/api/v1/invoices/{inv1_id}", headers=viewer_headers, json={"review_status": "approved"}).status_code == 403
    assert client.post("/api/v1/verifications", headers=viewer_headers, json={"source_document_id": doc1_id, "target_document_id": doc2_id}).status_code == 403
    assert client.delete(f"/api/v1/invoices/{inv1_id}", headers=viewer_headers).status_code == 403
    assert client.delete(f"/api/v1/documents/{doc1_id}", headers=viewer_headers).status_code == 403
    assert client.get("/api/v1/analytics/audit-logs", headers=viewer_headers).status_code == 403

    # Admin promotes user -> Finance Manager
    prom2 = client.patch(f"/api/v1/auth/users/{viewer_id}", headers=admin_headers, json={"role": "finance_manager"})
    assert prom2.status_code == 200 and prom2.json()["role"] == "finance_manager"

    # Finance Manager CAN approve invoice, run verification, view audit logs & system config
    assert client.patch(f"/api/v1/invoices/{inv1_id}", headers=viewer_headers, json={"review_status": "approved"}).status_code == 200
    ver = client.post("/api/v1/verifications", headers=viewer_headers, json={"source_document_id": doc1_id, "target_document_id": doc2_id})
    assert ver.status_code == 201
    ver_id = ver.json()["id"]
    assert client.get("/api/v1/analytics/audit-logs", headers=viewer_headers).status_code == 200
    assert client.get("/api/v1/analytics/system", headers=viewer_headers).status_code == 200
    # Finance Manager CANNOT delete documents/invoices/verifications or manage users
    assert client.delete(f"/api/v1/verifications/{ver_id}", headers=viewer_headers).status_code == 403
    assert client.delete(f"/api/v1/invoices/{inv1_id}", headers=viewer_headers).status_code == 403
    assert client.delete(f"/api/v1/documents/{doc1_id}", headers=viewer_headers).status_code == 403
    assert client.get("/api/v1/auth/users", headers=viewer_headers).status_code == 403

    # Admin FULL CRUD: create user, delete verification, delete invoice, delete document, delete non-self user
    created_u = client.post(
        "/api/v1/auth/users",
        headers=admin_headers,
        json={"email": "newstaff@corp.com", "full_name": "New Staff", "password": "Password123!", "role": "reviewer"},
    )
    assert created_u.status_code == 201 and created_u.json()["role"] == "reviewer"
    assert client.delete(f"/api/v1/auth/users/{created_u.json()['id']}", headers=admin_headers).status_code == 200
    assert client.delete(f"/api/v1/verifications/{ver_id}", headers=admin_headers).status_code == 200
    assert client.delete(f"/api/v1/invoices/{inv1_id}", headers=admin_headers).status_code == 200
    assert client.delete(f"/api/v1/documents/{doc1_id}", headers=admin_headers).status_code == 200

    # Logout invalidates token immediately
    assert client.post("/api/v1/auth/logout", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/auth/me", headers=admin_headers).status_code == 401


def test_full_end_to_end_workflow(client: TestClient, auth_headers: dict[str, str]):
    pdf1 = make_digital_pdf([SAMPLE_INVOICE_TEXT])
    pdf2 = make_digital_pdf([SAMPLE_INVOICE_TEXT.replace("$660.00", "$690.00")])  # mismatching total
    excel = make_excel_workbook(
        {
            "Invoices": [
                ["Invoice Number", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"],
                ["INV-2026-1001", "2026-03-15", "Acme Industrial Supplies Ltd.", "Horizon Manufacturing Corp.", 600, 60, 660, "USD"],
                ["INV-2026-1002", "2026-03-20", "Apex Cloud Services Inc.", "Horizon Manufacturing Corp.", 1500, 120, 1620, "USD"],
            ]
        }
    )

    # 1. Multi-file upload + spoofed extension rejection
    res = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files=[
            ("files", ("invoice_1001.pdf", pdf1, "application/pdf")),
            ("files", ("invoice_1001_copy_bad_total.pdf", pdf2, "application/pdf")),
            ("files", ("ledger.xlsx", excel, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ("files", ("spoofed.pdf", b"not actually a pdf", "application/pdf")),
        ],
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["uploaded"] == 3
    assert body["rejected"] == 1
    doc1_id = body["items"][0]["document"]["id"]
    doc2_id = body["items"][1]["document"]["id"]
    excel_id = body["items"][2]["document"]["id"]

    # 2. Duplicate SHA-256 upload detected
    dup = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files=[("files", ("duplicate.pdf", pdf1, "application/pdf"))],
    )
    assert dup.status_code == 201
    assert dup.json()["duplicates"] == 1
    assert dup.json()["items"][0]["duplicate_of_id"] == doc1_id

    # 3. Document status, pages, preview image, results
    st = client.get(f"/api/v1/documents/{doc1_id}/status", headers=auth_headers)
    assert st.status_code == 200
    assert st.json()["status"] in ("completed", "needs_review")
    assert st.json()["progress"] == 100

    pages = client.get(f"/api/v1/documents/{doc1_id}/pages", headers=auth_headers)
    assert pages.status_code == 200 and pages.json()["total"] == 1

    img = client.get(f"/api/v1/documents/{doc1_id}/pages/1/image", headers=auth_headers)
    assert img.status_code == 200 and img.content.startswith(b"\x89PNG")

    results = client.get(f"/api/v1/documents/{doc2_id}/results", headers=auth_headers)
    assert results.status_code == 200
    invs2 = results.json()["invoices"]
    assert len(invs2) == 1
    inv2_id = invs2[0]["id"]
    # doc2 had $690 total instead of $660 -> TOTAL_MISMATCH + DUPLICATE_INVOICE!
    rule_codes = {i["rule_code"] for i in invs2[0]["validation_issues"]}
    assert "TOTAL_MISMATCH" in rule_codes
    assert "DUPLICATE_INVOICE" in rule_codes

    # 4. Manual correction + correction history + preserved original_values
    patch = client.patch(
        f"/api/v1/invoices/{inv2_id}",
        headers=auth_headers,
        json={"total": "660.00", "review_status": "approved", "reason": "Corrected typo from $690 to $660"},
    )
    assert patch.status_code == 200, patch.text
    patched = patch.json()
    assert Decimal(patched["total"]) == Decimal("660")
    assert Decimal(patched["original_values"]["total"]) == Decimal("690")
    assert len(patched["corrections"]) >= 1
    assert any(c["field_name"] == "total" for c in patched["corrections"])
    # TOTAL_MISMATCH should now be gone after revalidation
    open_codes = {i["rule_code"] for i in patched["validation_issues"] if i["status"] == "open"}
    assert "TOTAL_MISMATCH" not in open_codes

    # 5. Validation errors listing & resolution
    verrs = client.get("/api/v1/validation-errors", headers=auth_headers)
    assert verrs.status_code == 200 and verrs.json()["total"] >= 1
    first_err_id = verrs.json()["items"][0]["id"]
    resolved = client.patch(
        f"/api/v1/validation-errors/{first_err_id}",
        headers=auth_headers,
        json={"status": "resolved", "resolution_note": "Confirmed with finance team"},
    )
    assert resolved.status_code == 200 and resolved.json()["status"] == "resolved"

    # 6. Cross-document verification: PDF-to-Excel & PDF-to-PDF
    v_excel = client.post(
        "/api/v1/verifications",
        headers=auth_headers,
        json={"source_document_id": doc1_id, "target_document_id": excel_id, "verification_type": "auto"},
    )
    assert v_excel.status_code == 201, v_excel.text
    assert v_excel.json()["verification_type"] == "pdf_to_excel"
    assert v_excel.json()["status"] == "partial_match"  # INV-2026-1001 matched; INV-2026-1002 present only in ledger
    assert v_excel.json()["summary"]["matched_count"] == 1
    assert v_excel.json()["summary"]["missing_count"] == 1

    v_pdf = client.post(
        "/api/v1/verifications",
        headers=auth_headers,
        json={"source_document_id": doc1_id, "target_document_id": doc2_id, "verification_type": "pdf_to_pdf"},
    )
    assert v_pdf.status_code == 201
    assert v_pdf.json()["status"] == "match"  # after correction!

    # 7. Keyword & semantic search
    kw = client.get("/api/v1/search?q=INV-2026-1001&mode=keyword", headers=auth_headers)
    assert kw.status_code == 200 and kw.json()["total"] >= 1

    sem = client.get("/api/v1/search?q=precision+bearings+hydraulic+seals&mode=semantic", headers=auth_headers)
    assert sem.status_code == 200 and sem.json()["total"] >= 1

    # 8. Dashboard & measured analytics
    dash = client.get("/api/v1/analytics/dashboard", headers=auth_headers)
    assert dash.status_code == 200
    assert dash.json()["counts"]["total_documents"] == 3
    assert dash.json()["counts"]["total_invoices"] >= 3

    metrics = client.get("/api/v1/analytics/metrics", headers=auth_headers)
    assert metrics.status_code == 200
    assert metrics.json()["document_success_rate_pct"] == 100.0
    assert metrics.json()["field_extraction_accuracy_pct"] is not None


def test_background_job_failure_and_retry(client: TestClient, auth_headers: dict[str, str], monkeypatch):
    import app.workers.document_tasks as tasks_mod
    from app.core.exceptions import ProcessingError

    # Force first execution to fail
    def boom(*args, **kwargs):
        raise ProcessingError("Simulated worker crash", code="worker_crash")

    monkeypatch.setattr(tasks_mod, "process_and_extract_document", boom)
    pdf = make_digital_pdf([SAMPLE_INVOICE_2_TEXT])
    up = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files=[("files", ("retry_me.pdf", pdf, "application/pdf"))],
    )
    assert up.status_code == 201
    doc_id = up.json()["items"][0]["document"]["id"]
    job_id = up.json()["items"][0]["job_id"]

    st = client.get(f"/api/v1/documents/{doc_id}/status", headers=auth_headers).json()
    assert st["status"] == "failed"
    assert "Simulated worker crash" in (st["error_message"] or "")

    # Restore real processor and retry the job
    from app.services.extraction_service import process_and_extract_document

    monkeypatch.setattr(tasks_mod, "process_and_extract_document", process_and_extract_document)
    retried = client.post(f"/api/v1/jobs/{job_id}/retry", headers=auth_headers)
    assert retried.status_code == 200
    st2 = client.get(f"/api/v1/documents/{doc_id}/status", headers=auth_headers).json()
    assert st2["status"] in ("completed", "needs_review")
