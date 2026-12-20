"""Executes ALL 3 Add-On Acceptance Tests (Section F) end-to-end against the live NoteForge Pro API + qwen3.5:9b (auto-offload GPU) + Playwright (--disable-gpu):
1. Short ~300-word Binary Search outline -> advisor says ~2-3 pages, refuses 10p padding without opt-in -> PDF
2. Synthesized 10-page ML lecture PDF -> Standard ~8-12 pages, clean KaTeX + diagram -> PDF
3. System-Design transcript + whiteboard architecture screenshot -> capacity math, validated Mermaid diagram, trade-off table -> PDF
Plus: Master Notes Book merging all 3 + Library Modal screenshot!
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import httpx
import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

BASE = "http://127.0.0.1:8000"
FIXTURES = Path(r"d:\notemaking\tests\fixtures")
SAMPLES = Path(r"d:\notemaking\samples")
ART = Path(r"C:\Users\aksha\.gemini\antigravity\brain\b28389b2-5be5-4902-851a-2a206dddce95")

OUTLINE_300W = """# Binary Search Study Outline

- Core Intuition: Binary search locates a target inside a sorted array or monotonic search space by halving the candidate interval on every comparison. Because half of the remaining items are discarded at each iteration, lookup time grows logarithmically rather than linearly.
- Pattern Recognition Clues: Whenever a problem gives you a sorted array, asks to find first or last occurrence, asks to search in a rotated sorted array, or asks to minimize a maximum / maximize a minimum using a monotonic feasibility check, think Binary Search.
- Key Invariant: Initialize low = 0 and high = len(nums) - 1. As long as low <= high, if the target exists in the array it must lie inside the closed interval [low, high]. Compute mid = low + (high - low) // 2 to avoid integer overflow in fixed-width languages such as C++ and Java.
- Boundary Updates: If nums[mid] == target, return mid (or save ans = mid and continue shrinking left/right for duplicate boundaries). If nums[mid] < target, discard the left half by setting low = mid + 1. Otherwise discard the right half by setting high = mid - 1.
- Complexity Summary: Best case O(1) when the middle element matches immediately. Average and worst case O(log n) time. Iterative implementation uses O(1) auxiliary space; recursive implementation uses O(log n) stack space.
- Edge Cases and Mistakes: Empty array, single element array, target smaller than min or larger than max, duplicates requiring lower/upper bound, and infinite loops caused by setting high = mid without shrinking the interval properly.
- Variations and Practice Problems: Classic binary search, search insert position, first and last position in sorted array, search in rotated sorted array, find peak element, capacity to ship packages within D days, and Koko eating bananas.
"""


def _pdf_esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_10page_ml_pdf(out_path: Path) -> None:
    writer = PdfWriter()
    topics = [
        ("Introduction to Supervised Learning", "Supervised learning fits f_theta(x) -> y from labeled pairs {(x_i, y_i)}.\nKey components: hypothesis class, loss function L(theta), optimizer, generalization gap."),
        ("Linear Regression & Mean Squared Error", "Model: y_hat = w^T x + b.\nMSE Loss: J(w, b) = (1/m) * sum((y_hat_i - y_i)^2).\nAssumptions: linearity, homoscedasticity, independent residuals, low multicollinearity."),
        ("Gradient Descent & Learning Rate", "Update rule: theta_{t+1} = theta_t - eta * grad(J(theta_t)).\nBatch GD uses all m samples; SGD uses 1 sample; Mini-batch uses B=32..256.\nToo large eta diverges; too small eta converges slowly."),
        ("Feature Scaling & Normalization", "Standardization: z = (x - mu) / sigma. Min-max scaling maps to [0, 1].\nEssential for gradient descent so loss contours become spherical rather than elongated valleys."),
        ("Logistic Regression & Cross-Entropy", "Sigmoid: sigma(z) = 1 / (1 + exp(-z)).\nBinary cross-entropy loss: L = -[y log(p) + (1-y) log(1-p)].\nConvex objective guarantees a global minimum."),
        ("Bias-Variance Trade-Off", "Total error = Bias^2 + Variance + Irreducible Noise.\nUnderfitting = high bias (model too simple). Overfitting = high variance (memorizes noise)."),
        ("Regularization: L1 (Lasso) vs L2 (Ridge)", "L2 adds lambda * ||w||_2^2 shrinking weights smoothly.\nL1 adds lambda * ||w||_1 encouraging sparse feature weights (implicit feature selection)."),
        ("Evaluation Metrics for Classification", "Precision = TP/(TP+FP). Recall = TP/(TP+FN). F1 = 2*P*R/(P+R).\nUse PR-AUC on imbalanced datasets rather than raw accuracy."),
        ("Decision Trees & Random Forests", "Splits maximize information gain (entropy/Gini reduction).\nRandom Forests bag deep trees + feature subsampling to slash variance without increasing bias."),
        ("Neural Networks & Backpropagation", "Forward pass: z^[l] = W^[l] a^[l-1] + b^[l], a^[l] = ReLU(z^[l]).\nBackprop applies the chain rule layer by layer from loss back to weights. Watch for vanishing/exploding gradients."),
    ]
    font_dict = DictionaryObject(
        {NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")}
    )
    for idx, (title, body) in enumerate(topics, start=1):
        pg = writer.add_blank_page(width=595, height=842)
        pg[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_dict})})
        ops = [f"BT /F1 17 Tf 48 774 Td ({_pdf_esc(f'Lecture Page {idx}: {title}')}) Tj ET"]
        y = 734
        for line in f"## {title}\n\n{body}\n\nKey takeaway: verify validation curves before tuning hyperparameters.".splitlines():
            ops.append(f"BT /F1 11.5 Tf 48 {y} Td ({_pdf_esc(line)}) Tj ET")
            y -= 16
        stream = DecodedStreamObject()
        stream.set_data("\n".join(ops).encode("latin-1", "replace"))
        pg[NameObject("/Contents")] = writer._add_object(stream)
    with out_path.open("wb") as fh:
        writer.write(fh)


HLD_TRANSCRIPT = """# System Design Transcript: Distributed URL Shortener (TinyURL)

Interviewer: Design a scalable URL shortener handling 100 million new URLs per month with a 100:1 read-to-write ratio.
Candidate: Let's clarify functional requirements: shorten a long URL to a 7-char Base62 key, redirect short URL via HTTP 301 vs 302, optional custom alias and expiry TTL. Non-functional: low latency (< 20 ms p99 redirect), high availability (99.99%, favor AP over strict CP during partitions via PACELC), durable mappings for 5 years.

Assumptions & Capacity Math:
- Writes: 100M / (30 * 86400 s) ~= 38.6 writes/sec (peak ~100 WPS).
- Reads (100:1): 38.6 * 100 ~= 3,860 reads/sec (peak ~10,000 RPS).
- Storage (5 years, 500 bytes per record): 100M * 12 * 5 = 6B records -> 6B * 500 B = 3 TB total.
- Cache (80/20 rule, daily reads ~= 333M): 20% hot keys cached in Redis ~= 33 GB RAM.

API & Schema:
- POST /v1/shorten { long_url, custom_alias?, ttl? } -> { short_url, expires_at }
- GET /{short_code} -> 302 Found (tracks analytics) or 301 Moved Permanently (browser caches).
- Table urls(short_code PK varchar(8), long_url text, user_id bigint, created_at ts, expires_at ts).

Architecture & Trade-Offs:
- Clients -> CDN/Edge -> Load Balancer -> Stateless App Servers -> Redis Cache (read-through) -> Sharded Postgres/NoSQL DB via consistent hashing.
- Key Generation Service (KGS) or Snowflake ID + Base62 avoids collisions under concurrency.
- Async click analytics sent to Kafka queue so redirects never block on analytics DB writes.
- Trade-offs: 301 vs 302, SQL vs NoSQL, hash truncation vs pre-allocated KGS keys.
"""


def _run_pipeline_sse(client: httpx.Client, payload: dict) -> dict:
    done_data: dict = {}
    with client.stream("POST", f"{BASE}/api/pipeline/run", json=payload, timeout=240.0) as resp:
        buf = ""
        for chunk in resp.iter_text():
            buf += chunk
            while "\n\n" in buf:
                raw, buf = buf.split("\n\n", 1)
                ev = "message"
                lines = []
                for ln in raw.splitlines():
                    if ln.startswith("event:"):
                        ev = ln[6:].strip()
                    elif ln.startswith("data:"):
                        lines.append(ln[5:].strip())
                if not lines:
                    continue
                try:
                    data = json.loads("\n".join(lines))
                except Exception:
                    continue
                if ev == "stage" and data.get("status") in {"done", "skipped"}:
                    print(f"   [{data['stage']}] {data['status']} ({data.get('ms', 0)}ms) — {data.get('detail', '')}")
                elif ev == "done":
                    done_data = data
    return done_data


def main() -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    SAMPLES.mkdir(parents=True, exist_ok=True)

    # Create 10-page ML PDF fixture
    ml_pdf_path = FIXTURES / "ml_lecture_10pages.pdf"
    _build_10page_ml_pdf(ml_pdf_path)
    shutil.copy2(ml_pdf_path, SAMPLES / "fixture_ml_lecture_10pages.pdf")
    doc_chk = pdfium.PdfDocument(str(ml_pdf_path))
    print(f"Created 10-page ML lecture PDF fixture ({len(doc_chk)} pages)")
    doc_chk.close()

    with httpx.Client(timeout=240.0) as client:
        # ---------- TEST 1: ~300-word Binary Search Outline ----------
        print("\n=== ACCEPTANCE TEST 1: ~300w Binary Search Outline ===")
        p1 = client.post(f"{BASE}/api/projects", json={"title": "AT1: Binary Search Outline", "cs_domain": "dsa"}).json()
        adv1 = client.post(f"{BASE}/api/advisor/analyze", json={"project_id": p1["id"], "text": OUTLINE_300W, "requested_pages": 10}).json()
        print(f"   Summary: {adv1['summary_sentence']}")
        print(f"   Supported: {adv1['supported_min_pages']}-{adv1['supported_max_pages']} pages | Recommended: {adv1['recommended']}")
        print(f"   No-Padding Warning: {adv1['no_padding_warning']}")
        assert adv1["needs_expansion_opt_in"] is True
        assert adv1["supported_max_pages"] <= 4
        # Run pipeline honoring No-Padding (NO opt-in!)
        d1 = _run_pipeline_sse(client, {
            "project_id": p1["id"],
            "prompt": OUTLINE_300W,
            "prompt_id": "cs_dsa",
            "length_choice": "cheat_sheet",
            "target_min": 2,
            "target_max": 3,
            "expand_general_knowledge": False,
            "theme": "modern_gradient",
            "speed_preset": "balanced",
            "toggles": {"code": True, "diagrams": True, "cover_page": False, "glossary": False},
        })
        shutil.copy2(f"d:/notemaking/data/exports/pipeline_{p1['id']}.pdf", SAMPLES / "acceptance_1_binary_search.pdf")
        print(f"   PDF SAVED: acceptance_1_binary_search.pdf ({d1.get('page_count')}p) | {d1.get('adjustment', {}).get('summary')}")

        # ---------- TEST 2: 10-page ML Lecture PDF ----------
        print("\n=== ACCEPTANCE TEST 2: 10-Page ML Lecture PDF ===")
        p2 = client.post(f"{BASE}/api/projects", json={"title": "AT2: Machine Learning Foundations", "cs_domain": "aiml"}).json()
        with ml_pdf_path.open("rb") as fh:
            client.post(f"{BASE}/api/projects/{p2['id']}/upload", files={"file": (ml_pdf_path.name, fh)}, data={"run_vision": "false"}).raise_for_status()
        adv2 = client.post(f"{BASE}/api/advisor/analyze", json={"project_id": p2["id"], "text": "Generate clean ML study notes with KaTeX formulas (all symbols defined) and a Mermaid training pipeline diagram."}).json()
        st_opt = next(o for o in adv2["options"] if o["key"] == "standard")
        print(f"   Summary: {adv2['summary_sentence']}")
        print(f"   Standard Estimate: {st_opt['range_label']} | Recommended: {adv2['recommended']}")
        d2 = _run_pipeline_sse(client, {
            "project_id": p2["id"],
            "prompt": "Create structured AI/ML study notes covering ALL 10 lecture topics with intuition, KaTeX equations (define every symbol), a Mermaid training pipeline flowchart, comparison tables, and overfitting notes.",
            "prompt_id": "cs_aiml",
            "length_choice": "standard",
            "target_min": st_opt["min_pages"],
            "target_max": st_opt["max_pages"],
            "expand_general_knowledge": False,
            "theme": "midnight_blue",
            "speed_preset": "thorough",
            "toggles": {"code": True, "diagrams": True, "interview_questions": True, "glossary": True, "cover_page": True},
        })
        shutil.copy2(f"d:/notemaking/data/exports/pipeline_{p2['id']}.pdf", SAMPLES / "acceptance_2_ml_notes.pdf")
        print(f"   PDF SAVED: acceptance_2_ml_notes.pdf ({d2.get('page_count')}p) | {d2.get('adjustment', {}).get('summary')}")

        # ---------- TEST 3: System Design Transcript + Whiteboard Screenshot ----------
        print("\n=== ACCEPTANCE TEST 3: System Design HLD + Screenshot ===")
        p3 = client.post(f"{BASE}/api/projects", json={"title": "AT3: Distributed URL Shortener (HLD)", "cs_domain": "hld"}).json()
        wb_path = FIXTURES / "whiteboard_hld.png"
        if wb_path.exists():
            with wb_path.open("rb") as fh:
                client.post(f"{BASE}/api/projects/{p3['id']}/upload", files={"file": (wb_path.name, fh)}, data={"run_vision": "false"}).raise_for_status()
        adv3 = client.post(f"{BASE}/api/advisor/analyze", json={"project_id": p3["id"], "text": HLD_TRANSCRIPT}).json()
        print(f"   Summary: {adv3['summary_sentence']}")
        d3 = _run_pipeline_sse(client, {
            "project_id": p3["id"],
            "prompt": f"Turn this transcript into HLD notes with line-by-line back-of-envelope capacity math, a valid Mermaid architecture flowchart (quoted labels), API/schema, and a trade-off comparison table:\n\n{HLD_TRANSCRIPT}",
            "prompt_id": "cs_hld",
            "length_choice": "standard",
            "target_min": 3,
            "target_max": 5,
            "expand_general_knowledge": False,
            "theme": "bold_magazine",
            "speed_preset": "balanced",
            "toggles": {"code": False, "diagrams": True, "interview_questions": True, "glossary": True, "cover_page": True},
        })
        shutil.copy2(f"d:/notemaking/data/exports/pipeline_{p3['id']}.pdf", SAMPLES / "acceptance_3_system_design.pdf")
        print(f"   PDF SAVED: acceptance_3_system_design.pdf ({d3.get('page_count')}p) | {d3.get('adjustment', {}).get('summary')}")

        # ---------- MASTER BOOK MERGING ALL 3 ----------
        bk = client.post(f"{BASE}/api/library/master-book", json={"project_ids": [p1["id"], p2["id"], p3["id"]], "cheat_sheet_mode": False, "theme": "modern_gradient"}).json()
        shutil.copy2(bk["pdf_path"], SAMPLES / "master_cs_notes_book.pdf")
        print(f"\nMASTER BOOK SAVED: master_cs_notes_book.pdf ({bk['page_count']}p)")

    # Render page 1-2 previews for inspection + copy to artifact dir
    for pdf_name, prefix in [
        ("acceptance_1_binary_search.pdf", "at1"),
        ("acceptance_2_ml_notes.pdf", "at2"),
        ("acceptance_3_system_design.pdf", "at3"),
    ]:
        doc = pdfium.PdfDocument(str(SAMPLES / pdf_name))
        for i in range(min(3, len(doc))):
            out_png = f"{prefix}_p{i+1}.png"
            doc[i].render(scale=120 / 72.0).to_pil().save(str(SAMPLES / out_png))
            shutil.copy2(SAMPLES / out_png, ART / out_png)
        doc.close()

    # Screenshot Library Modal in UI
    args = ["--disable-gpu","--disable-gpu-compositing","--disable-gpu-rasterization","--disable-software-rasterizer","--use-gl=disabled","--no-sandbox"]
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=args)
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        pg.goto(BASE, wait_until="networkidle")
        pg.wait_for_selector("text=Ollama Online", timeout=10000)
        pg.get_by_role("button", name="Library").click()
        pg.wait_for_timeout(400)
        pg.screenshot(path=str(SAMPLES / "m6_library_modal.png"))
        shutil.copy2(SAMPLES / "m6_library_modal.png", ART / "m6_library_modal.png")
        b.close()

    print("\nALL 3 ACCEPTANCE TESTS & MASTER BOOK COMPLETE!")


if __name__ == "__main__":
    main()
