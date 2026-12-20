"""M1 live verification: boot UI via Playwright (--disable-gpu), test live Ollama streaming, capture screenshots."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"
BASE_URL = "http://127.0.0.1:8000"


def main() -> None:
    SAMPLES.mkdir(parents=True, exist_ok=True)

    # 1. Verify backend & Ollama status + missing-model error payload
    status = httpx.get(f"{BASE_URL}/api/system/status", timeout=15.0).json()
    print("OLLAMA ONLINE:", status["ollama"]["online"])
    print("MODELS COUNT:", len(status["ollama"]["models"]))
    print("SANDBOX NOTICE:", status["sandbox_notice"])

    with httpx.Client(timeout=30.0) as client:
        projs = client.get(f"{BASE_URL}/api/projects").json()
        pid = projs[0]["id"]
        # Verify missing-model error using a temporary project so default project stays clean
        temp_proj = client.post(
            f"{BASE_URL}/api/projects",
            json={"title": "M1 Test Missing Model", "cs_domain": "dsa"},
        ).json()
        with client.stream(
            "POST",
            f"{BASE_URL}/api/chat/stream",
            json={
                "project_id": temp_proj["id"],
                "content": "hi",
                "model": "does-not-exist:99b",
                "document_mode": False,
                "request_id": "test_missing",
            },
        ) as resp:
            text = resp.read().decode("utf-8")
            assert "ollama pull does-not-exist:99b" in text, f"Missing pull cmd in: {text}"
            print("MISSING-MODEL CHECK PASSED")
        client.delete(f"{BASE_URL}/api/projects/{temp_proj['id']}")

    # 2. Launch Playwright Chromium with --disable-gpu (0 MB VRAM!)
    launch_args = [
        "--disable-gpu",
        "--disable-gpu-compositing",
        "--disable-gpu-rasterization",
        "--disable-software-rasterizer",
        "--use-gl=disabled",
        "--no-sandbox",
    ]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=launch_args)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(BASE_URL, wait_until="networkidle")
        page.wait_for_selector("text=Ollama Online", timeout=10000)
        page.wait_for_timeout(800)

        # Create a clean project in UI so starter prompts are guaranteed visible
        page.get_by_role("button", name="New").click()
        page.wait_for_selector("button:has-text('Binary Search (DSA)')", timeout=5000)

        # Screenshot 1: initial empty 3-pane studio
        page.screenshot(path=str(SAMPLES / "m1_home.png"), full_page=False)
        print("Saved samples/m1_home.png")

        # Click the Binary Search starter prompt to stream live from qwen3.5:9b!
        page.locator("button:has-text('Binary Search (DSA)')").click()

        # Wait until live streaming tokens appear in preview, capture mid-stream screenshot
        page.wait_for_selector("text=Streaming into preview", timeout=90000)
        page.wait_for_timeout(3500)
        page.screenshot(path=str(SAMPLES / "m1_streaming.png"), full_page=False)
        print("Saved samples/m1_streaming.png")

        # Wait for stream completion (Stop button replaced by Generate button)
        page.wait_for_selector("button:has-text('Generate')", timeout=180000)
        page.wait_for_timeout(800)
        page.screenshot(path=str(SAMPLES / "m1_done.png"), full_page=False)
        print("Saved samples/m1_done.png")

        # Switch right Inspector tab to System to verify env vars + sandbox label
        page.get_by_role("button", name="system", exact=True).click()
        page.wait_for_timeout(400)
        page.screenshot(path=str(SAMPLES / "m1_system.png"), full_page=False)
        print("Saved samples/m1_system.png")

        browser.close()

    # Check persisted document word count on the newly created project
    latest_projs = httpx.get(f"{BASE_URL}/api/projects", timeout=10.0).json()
    new_pid = latest_projs[0]["id"]
    bundle = httpx.get(f"{BASE_URL}/api/projects/{new_pid}", timeout=10.0).json()
    print("PERSISTED PROJECT:", bundle["project"]["title"])
    print("PERSISTED WORD COUNT:", bundle["document"]["word_count"])
    print("PERSISTED MESSAGES:", len(bundle["messages"]))
    assert bundle["document"]["word_count"] > 50, "Expected substantial generated DSA notes!"
    print("M1 VERIFICATION PASSED!")


if __name__ == "__main__":
    main()
