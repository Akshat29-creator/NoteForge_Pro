"""Synthesize realistic M2 test fixtures & run end-to-end verification (upload, vision OCR, GPU auto-offload, colorful PDFs, screenshots)."""

from __future__ import annotations

import shutil
from pathlib import Path

import httpx
import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
SAMPLES = ROOT / "samples"
ARTIFACT_DIR = Path(r"C:\Users\aksha\.gemini\antigravity\brain\b28389b2-5be5-4902-851a-2a206dddce95")
BASE = "http://127.0.0.1:8000"


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\consola.ttf",
    ):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def build_fixtures() -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)

    # 1. Lecture text
    (FIXTURES / "lecture_binary_search.txt").write_text(
        "# Binary Search Lecture Notes\n\n"
        "Binary search finds a target inside a sorted array in O(log n) time and O(1) space.\n"
        "Key invariant: if target exists, it is inside [low, high].\n"
        "Common bug: integer overflow with (low + high) / 2 in C++/Java; use low + (high - low) // 2.\n"
        "Edge cases: empty array, single element, target absent, duplicate boundaries.\n",
        encoding="utf-8",
    )

    # 2. CSV data
    (FIXTURES / "search_benchmarks.csv").write_text(
        "ArraySize,LinearSteps,BinarySteps,JumpSteps\n"
        "100,100,7,20\n"
        "1000,1000,10,63\n"
        "10000,10000,14,200\n"
        "100000,100000,17,632\n"
        "1000000,1000000,20,2000\n",
        encoding="utf-8",
    )

    # 3. Sample 2-page PDF
    def _esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    writer = PdfWriter()
    font_dict = DictionaryObject(
        {NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")}
    )
    for pno, title, body in [
        (1, "Divide and Conquer Fundamentals", "Binary search cuts the search interval in half at every comparison step.\nRecurrence: T(n) = T(n/2) + O(1) -> O(log n)."),
        (2, "Boundary Search Variants", "Lower bound finds the first index >= target.\nUpper bound finds the first index > target.\nUseful for count = upper - lower."),
    ]:
        page = writer.add_blank_page(width=595, height=842)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_dict})})
        ops = [f"BT /F1 18 Tf 50 770 Td ({_esc(f'Page {pno}: {title}')}) Tj ET"]
        y = 722
        for line in body.splitlines():
            ops.append(f"BT /F1 12 Tf 50 {y} Td ({_esc(line)}) Tj ET")
            y -= 17
        stream = DecodedStreamObject()
        stream.set_data("\n".join(ops).encode("latin-1", "replace"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    with (FIXTURES / "sample_dsa.pdf").open("wb") as fh:
        writer.write(fh)

    # 4. Crisp Binary Search diagram image
    img = Image.new("RGB", (920, 340), "#f8fafc")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((16, 16, 904, 324), radius=18, fill="#eef2ff", outline="#6366f1", width=3)
    d.text((38, 34), "Binary Search Array Halving — Target = 23", fill="#1e1b4b", font=_font(24))
    nums = [2, 5, 8, 12, 16, 23, 38, 56, 72]
    for i, val in enumerate(nums):
        x0 = 56 + i * 90
        y0 = 110
        fill = "#10b981" if i == 5 else ("#6366f1" if i in (0, 4, 8) else "#ffffff")
        txt_col = "#ffffff" if i in (0, 4, 5, 8) else "#1e293b"
        d.rounded_rectangle((x0, y0, x0 + 74, y0 + 74), radius=12, fill=fill, outline="#4338ca", width=2)
        d.text((x0 + 22, y0 + 22), str(val), fill=txt_col, font=_font(24))
        d.text((x0 + 28, y0 + 82), f"[{i}]", fill="#475569", font=_font(15))
    d.text((58, 230), "L=0", fill="#4338ca", font=_font(18))
    d.text((415, 230), "mid=4 (16 < 23 -> go right)", fill="#4338ca", font=_font(18))
    d.text((776, 230), "R=8", fill="#4338ca", font=_font(18))
    d.rounded_rectangle((496, 268, 868, 304), radius=10, fill="#dcfce7", outline="#16a34a", width=2)
    d.text((514, 276), "Next step: L=5, mid=6 -> Found 23 at [5]", fill="#166534", font=_font(16))
    img.save(FIXTURES / "diagram_bs.png")

    # 5. Handwritten-style note image (for OCR test!)
    hw = Image.new("RGB", (900, 420), "#fefce8")
    hd = ImageDraw.Draw(hw)
    for y in range(60, 400, 42):
        hd.line((20, y, 880, y), fill="#e5e7eb", width=1)
    hd.line((90, 0, 90, 420), fill="#fca5a5", width=2)
    hd.text((112, 34), "Binary Search Quick Formula", fill="#1e3a8a", font=_font(28))
    hd.text((112, 96), "mid = low + (high - low) // 2", fill="#1f2937", font=_font(26))
    hd.text((112, 152), "Time: O(log n)   Space: O(1)", fill="#0f766e", font=_font(24))
    hd.text((112, 210), "Rule: Array MUST be sorted or monotonic!", fill="#9a3412", font=_font(23))
    hd.text((112, 268), "Avoid infinite loop when high = mid.", fill="#374151", font=_font(22))
    hw.rotate(-1.2, fillcolor="#fefce8").save(FIXTURES / "handwritten_note.png")

    # 6. Whiteboard HLD mini-diagram
    wb = Image.new("RGB", (920, 320), "#ffffff")
    wd = ImageDraw.Draw(wb)
    wd.rectangle((10, 10, 910, 310), outline="#334155", width=3)
    wd.text((32, 24), "Whiteboard: API Rate Limiter Flow", fill="#0f172a", font=_font(22))
    boxes = [(40, 120, 190, 200, "Client"), (260, 120, 430, 200, "API Gateway"), (500, 80, 680, 150, "Redis Counter"), (500, 180, 680, 250, "App Servers"), (740, 180, 880, 250, "Postgres DB")]
    for x0, y0, x1, y1, lbl in boxes:
        wd.rounded_rectangle((x0, y0, x1, y1), radius=12, fill="#e0f2fe", outline="#0284c7", width=2)
        wd.text((x0 + 18, y0 + 26), lbl, fill="#0c4a6e", font=_font(18))
    wd.line((190, 160, 260, 160), fill="#0f172a", width=3)
    wd.line((430, 145, 500, 115), fill="#0f172a", width=3)
    wd.line((430, 175, 500, 215), fill="#0f172a", width=3)
    wd.line((680, 215, 740, 215), fill="#0f172a", width=3)
    wb.save(FIXTURES / "whiteboard_hld.png")


RICH_DEMO_MD = """# Binary Search Mastery Guide

> **TL;DR:** Binary search slashes a **sorted** or **monotonic** search space in half each iteration, achieving **O(log n)** time and **O(1)** space. Always verify the loop invariant and boundary update before coding.

## Core Intuition

Think of opening a dictionary right in the middle: if your word comes alphabetically *after* the page you opened, you immediately discard the entire left half. That single comparison removes **50% of remaining candidates**.

::: definition
**Monotonic Predicate:** A boolean function `ok(x)` that switches from `False` to `True` (or `True` to `False`) **at most once** over the search range. Whenever you see a monotonic predicate, Binary Search applies.
:::

![[img:diagram_bs.png|Binary Search halving a sorted array to find target 23 at index 5|size=full|align=center]]

## Clean Python Implementation (Key Lines Highlighted)

Use `low + (high - low) // 2` as an overflow-safe habit across Python, C++, and Java.

```python hl="4,6,8,10"
def binary_search(nums: list[int], target: int) -> int:
    low, high = 0, len(nums) - 1
    while low <= high:
        mid = low + (high - low) // 2
        if nums[mid] == target:
            return mid
        elif nums[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    return -1
```

## Complexity & Benchmark Comparison

| Algorithm | Best Time | Worst Time | Space | Steps (N = 1,000,000) |
| --- | --- | --- | --- | --- |
| **Binary Search** | O(1) | O(log n) | O(1) | 20 |
| **Jump Search** | O(1) | O(n) | O(1) | 2,000 |
| **Linear Search** | O(1) | O(n) | O(1) | 1,000,000 |
| **Naive Nested Scan** | O(n) | O(n^2) | O(1) | 1,000,000,000,000 |

## Dry-Run Trace Table (`target = 23`)

| Step | low | mid | high | nums[mid] | Decision |
| --- | --- | --- | --- | --- | --- |
| 1 | 0 | 4 | 8 | 16 | `16 < 23` -> move `low = 5` |
| 2 | 5 | 6 | 8 | 38 | `38 > 23` -> move `high = 5` |
| 3 | 5 | 5 | 5 | 23 | Match! Return index `5` |

::: exam-alert
**Classic Interview Trap:** Returning `mid` blindly when **duplicates** exist gives an arbitrary occurrence. Store `ans = mid` and continue shrinking `high = mid - 1` for the **first** occurrence, or `low = mid + 1` for the **last**.
:::

::: tip
**One-Line Interview Tip:** If the problem asks to *"minimize the maximum"* or *"maximize the minimum"*, test **Binary Search on Answer** right away!
:::

## Handwritten Cheat Formula Reference

![[img:handwritten_note.png|Handwritten quick formula card for Binary Search invariants|size=half|align=center]]
"""


def main() -> None:
    SAMPLES.mkdir(parents=True, exist_ok=True)
    build_fixtures()
    print("Built all M2 fixtures in tests/fixtures/")

    with httpx.Client(timeout=180.0) as client:
        # 1. Create a fresh M2 showcase project
        proj = client.post(
            f"{BASE}/api/projects",
            json={"title": "Binary Search Mastery Guide", "cs_domain": "dsa"},
        ).json()
        pid = proj["id"]

        # 2. Upload all 5 fixture files (text, CSV, PDF, diagram, handwritten note)
        uploaded = {}
        for fname in (
            "lecture_binary_search.txt",
            "search_benchmarks.csv",
            "sample_dsa.pdf",
            "diagram_bs.png",
            "handwritten_note.png",
            "whiteboard_hld.png",
        ):
            fpath = FIXTURES / fname
            with fpath.open("rb") as fh:
                r = client.post(
                    f"{BASE}/api/projects/{pid}/upload",
                    files={"file": (fname, fh)},
                    data={"run_vision": "false"},
                )
                r.raise_for_status()
                src = r.json()["source"]
                uploaded[fname] = src
                print(f"UPLOADED {fname}: type={src['source_type']} lang={src['language']} tok={src['est_tokens']} warns={src['warnings']}")

        # 3. Run real Vision OCR + Captioning on handwritten_note.png (verifies GPU auto-offload!)
        hw_id = uploaded["handwritten_note.png"]["id"]
        v_resp = client.post(f"{BASE}/api/sources/{hw_id}/vision").json()
        print("VISION CAPTION:", v_resp["source"]["caption"])
        print("VISION OCR:", v_resp["source"]["extracted_text"][:200].replace("\n", " | "))
        print("VISION GPU OFFLOADED:", v_resp["gpu_offloaded"])
        loaded_after = client.get(f"{BASE}/api/system/status").json().get("loaded_models", [])
        print("LOADED MODELS IN VRAM AFTER VISION OFFLOAD:", loaded_after)

        # 4. Save rich demo Markdown & export 3 colorful PDFs directly (NO AI — Direct PDF mode!)
        exports = []
        for theme_id in ("modern_gradient", "bold_magazine", "pastel_study"):
            er = client.post(
                f"{BASE}/api/export/pdf",
                json={
                    "project_id": pid,
                    "markdown": RICH_DEMO_MD,
                    "title": "Binary Search Mastery Guide",
                    "subtitle": "Intuition, key-line Python code, trace tables, Big-O chips & handwritten formula card.",
                    "author": "NoteForge Pro Demo",
                    "subject_badge": "DSA · Algorithms",
                    "theme": theme_id,
                    "layout": "flowing",
                    "code_theme": "dark",
                    "include_cover": True,
                    "include_toc": True,
                    "include_glossary": True,
                },
            ).json()
            exports.append(er)
            print(f"EXPORTED PDF ({theme_id}): {er['filename']} | {er['page_count']} pages exact | {er['size_kb']} KB | warns={er['warnings']}")

            # Copy PDF to samples/ for user!
            src_pdf = Path(er["pdf_path"])
            dst_pdf = SAMPLES / f"m2_{theme_id}.pdf"
            shutil.copy2(src_pdf, dst_pdf)

            # Render pages 1 & 2 to PNG for visual inspection!
            doc = pdfium.PdfDocument(str(dst_pdf))
            for i in range(min(3, len(doc))):
                png_name = f"m2_pdf_{theme_id}_p{i+1}.png"
                doc[i].render(scale=130 / 72.0).to_pil().save(str(SAMPLES / png_name))
                shutil.copy2(SAMPLES / png_name, ARTIFACT_DIR / png_name)
            doc.close()

    # 5. Capture UI screenshots (Inputs tab, PDF Design Preview tab, Direct PDF mode)
    args = ["--disable-gpu", "--disable-gpu-compositing", "--disable-gpu-rasterization", "--disable-software-rasterizer", "--use-gl=disabled", "--no-sandbox"]
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=args)
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        pg.goto(BASE, wait_until="networkidle")
        pg.wait_for_selector("text=Ollama Online", timeout=10000)
        # Switch to our showcase project
        pg.locator("select[aria-label='Active project']").select_option(label="Binary Search Mastery Guide")
        pg.wait_for_timeout(600)

        # Inputs tab screenshot
        pg.screenshot(path=str(SAMPLES / "m2_inputs.png"))
        shutil.copy2(SAMPLES / "m2_inputs.png", ARTIFACT_DIR / "m2_inputs.png")

        # Click PDF Design tab + Preview Themed Magazine Layout
        pg.get_by_role("button", name="PDF Design", exact=True).click()
        pg.wait_for_timeout(300)
        pg.get_by_role("button", name="PDF Design Preview").click()
        pg.wait_for_timeout(1200)
        pg.screenshot(path=str(SAMPLES / "m2_pdf_design.png"))
        shutil.copy2(SAMPLES / "m2_pdf_design.png", ARTIFACT_DIR / "m2_pdf_design.png")

        # Switch to Direct PDF (No AI) mode screenshot
        pg.get_by_role("button", name="Direct PDF (No AI)").click()
        pg.wait_for_timeout(500)
        pg.screenshot(path=str(SAMPLES / "m2_direct_pdf.png"))
        shutil.copy2(SAMPLES / "m2_direct_pdf.png", ARTIFACT_DIR / "m2_direct_pdf.png")
        b.close()

    print("M2 FULL VERIFICATION COMPLETE!")


if __name__ == "__main__":
    main()
