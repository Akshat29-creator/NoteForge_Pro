"""Live verification of all PostgreSQL-migrated User Studio routes + cross-user IDOR isolation."""

from __future__ import annotations

import secrets

import httpx

BASE = "http://proxy:8080"
ORIGIN = BASE


def _h(csrf: str | None = None) -> dict[str, str]:
    d = {"Origin": ORIGIN}
    if csrf:
        d["X-CSRF-Token"] = csrf
    return d


def main() -> int:
    tag = secrets.token_hex(3)
    ua, pa = f"stu_a_{tag}", f"StrongA!{secrets.token_hex(6)}"
    ub, pb = f"stu_b_{tag}", f"StrongB!{secrets.token_hex(6)}"

    ca = httpx.Client(base_url=BASE, timeout=60.0)
    cb = httpx.Client(base_url=BASE, timeout=30.0)
    try:
        # 1. Signup A & B
        ra = ca.post("/api/auth/signup", json={"username": ua, "password": pa}, headers=_h())
        assert ra.status_code == 200, ra.text
        csrf_a = ra.json()["csrf_token"]
        rb = cb.post("/api/auth/signup", json={"username": ub, "password": pb}, headers=_h())
        assert rb.status_code == 200, rb.text
        csrf_b = rb.json()["csrf_token"]

        # 2. System, telemetry, models, diagnostics
        assert ca.get("/api/system/telemetry").status_code == 200
        assert ca.get("/api/system/models").status_code == 200
        assert ca.get("/api/system/diagnostics", headers=_h(csrf_a)).status_code == 200
        assert ca.get("/api/images/status", headers=_h(csrf_a)).status_code == 200

        # 3. Create project, save doc, generate via vertical slice
        proj = ca.post("/api/projects", json={"title": "Studio Binary Search", "theme": "parchment"}, headers=_h(csrf_a)).json()
        pid = proj["id"]
        md = (
            "# Binary Search\n\n> **TL;DR:** Halve sorted intervals in O(log n).\n\n"
            "## Code\n```python\nprint('ok')\n```\n\n## Details\nBinary search requires sorted input arrays.\n"
        )
        assert ca.put(f"/api/projects/{pid}/document", json={"markdown": md, "summary": "v1"}, headers=_h(csrf_a)).status_code == 200

        # 4. Advisor + Design Director + Prefs + Verify + Polish + SVG
        adv = ca.post("/api/advisor/analyze", json={"project_id": pid, "text": md}, headers=_h(csrf_a))
        assert adv.status_code == 200, adv.text
        dd = ca.post("/api/design/direct", json={"project_id": pid, "domain": "dsa"}, headers=_h(csrf_a))
        assert dd.status_code == 200, dd.text
        assert ca.put("/api/preferences/design", json={"domain": "dsa", "theme": "terminal"}, headers=_h(csrf_a)).status_code == 200
        ver_py = ca.post("/api/verify/python", json={"code": "print(2 + 2)"}, headers=_h(csrf_a))
        assert ver_py.status_code == 200 and "4" in str(ver_py.json().get("stdout", "")), ver_py.text
        ver_doc = ca.post("/api/verify/document", json={"project_id": pid}, headers=_h(csrf_a))
        assert ver_doc.status_code == 200, ver_doc.text
        pol = ca.post("/api/polish/document", json={"project_id": pid}, headers=_h(csrf_a))
        assert pol.status_code == 200, pol.text
        svg = ca.post("/api/render/svg-ds", json={"spec": "array: [1, 2, 3, 4]"}, headers=_h(csrf_a))
        assert svg.status_code == 200, svg.text
        prev = ca.post("/api/export/pdf/preview-html", json={"project_id": pid, "theme": "parchment"}, headers=_h(csrf_a))
        assert prev.status_code == 200 and "html" in prev.json(), prev.text

        # 5. Versions, Duplicate, Multi-format exports, Master Book, Revision Planner
        vers = ca.get(f"/api/projects/{pid}/versions", headers=_h(csrf_a))
        assert vers.status_code == 200 and len(vers.json()) >= 1, vers.text
        vid = vers.json()[0]["id"]
        assert ca.get(f"/api/versions/{vid}/diff", headers=_h(csrf_a)).status_code == 200
        dup = ca.post(f"/api/projects/{pid}/duplicate", headers=_h(csrf_a))
        assert dup.status_code == 200, dup.text
        for fmt in ("md", "html", "docx", "anki", "json"):
            ex = ca.get(f"/api/projects/{pid}/export/{fmt}", headers=_h(csrf_a))
            assert ex.status_code == 200, f"export {fmt} failed: {ex.status_code}"
        mb = ca.post("/api/library/master-book", json={"project_ids": [pid]}, headers=_h(csrf_a))
        assert mb.status_code == 200 and "Binary Search" in mb.json()["markdown"], mb.text
        rp = ca.post("/api/library/revision-planner", json={"project_ids": [pid], "days": 3}, headers=_h(csrf_a))
        assert rp.status_code == 200, rp.text

        # 6. Postgres FTS + pgvector + RRF Retrieval
        idx = ca.post(f"/api/retrieval/index/{pid}", headers=_h(csrf_a))
        assert idx.status_code == 200 and idx.json()["indexed_chunks"] >= 1, idx.text
        sr = ca.post("/api/retrieval/search", json={"project_id": pid, "query": "sorted intervals", "top_k": 3}, headers=_h(csrf_a))
        assert sr.status_code == 200 and len(sr.json()["hits"]) >= 1, sr.text
        ev = ca.post("/api/retrieval/evidence", json={"project_id": pid, "claim": "sorted array"}, headers=_h(csrf_a))
        assert ev.status_code == 200, ev.text

        # 7. Durable Jobs & Observability Runs
        gen = ca.post(f"/api/projects/{pid}/generate", json={"prompt": "Binary search invariants"}, headers=_h(csrf_a))
        assert gen.status_code == 200
        jid = gen.json()["job_id"]
        assert ca.get("/api/durable/jobs", headers=_h(csrf_a)).status_code == 200
        assert ca.get(f"/api/durable/jobs/{jid}/events", headers=_h(csrf_a)).status_code == 200
        assert ca.get("/api/observability/runs", headers=_h(csrf_a)).status_code == 200

        # 8. Cross-User IDOR matrix on ALL new studio routes (MUST return 404!)
        idor_cases = [
            ("GET", f"/api/projects/{pid}/export/md", {}),
            ("POST", f"/api/projects/{pid}/duplicate", {}),
            ("GET", f"/api/versions/{vid}/diff", {}),
            ("POST", f"/api/projects/{pid}/versions/{vid}/restore", {}),
            ("POST", "/api/retrieval/search", {"json": {"project_id": pid, "query": "sorted"}}),
            ("POST", "/api/retrieval/index/" + pid, {}),
            ("GET", f"/api/durable/jobs/{jid}/events", {}),
            ("POST", f"/api/durable/jobs/{jid}/cancel", {}),
            ("POST", "/api/advisor/analyze", {"json": {"project_id": pid, "text": "x"}}),
            ("POST", "/api/design/direct", {"json": {"project_id": pid}}),
            ("POST", "/api/verify/document", {"json": {"project_id": pid}}),
        ]
        for method, path, kw in idor_cases:
            resp = cb.request(method, path, headers=_h(csrf_b), **kw)
            assert resp.status_code == 404, f"STUDIO IDOR FAIL: {method} {path} -> {resp.status_code} {resp.text[:120]}"

        # 9. Clean up both synthetic users & their objects via API
        assert ca.post("/api/auth/delete-account", json={"confirm_username": ua}, headers=_h(csrf_a)).status_code == 200
        assert cb.post("/api/auth/delete-account", json={"confirm_username": ub}, headers=_h(csrf_b)).status_code == 200

        print(f"PASS: All Studio PG endpoints + {len(idor_cases)}/{len(idor_cases)} cross-user IDOR checks returned 404 + cleanup done!")
        return 0
    finally:
        ca.close()
        cb.close()


if __name__ == "__main__":
    raise SystemExit(main())
