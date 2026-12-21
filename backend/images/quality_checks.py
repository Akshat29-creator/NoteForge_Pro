"""Deterministic image QA (PIL + numpy) and optional Thorough-mode vision check."""

from __future__ import annotations

import base64
import io
import re
from typing import Any

import numpy as np
from PIL import Image


def _hex_to_rgb(hx: str) -> np.ndarray:
    h = (hx or "#FBF9F4").lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    try:
        return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float32)
    except Exception:
        return np.array([248.0, 246.0, 240.0], dtype=np.float32)


def compute_dhash(img: Image.Image, hash_size: int = 8) -> str:
    """Compute perceptual difference hash (dHash) hex string using pure PIL + numpy."""
    gray = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = "".join("1" if b else "0" for b in diff.flatten())
    return f"{int(bits, 2):0{(hash_size * hash_size) // 4}x}"


def hamming_distance(h1: str, h2: str) -> int:
    if not h1 or not h2 or len(h1) != len(h2):
        return 64
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count("1")
    except ValueError:
        return 64


def laplacian_variance(img: Image.Image) -> float:
    """Compute discrete 3x3 Laplacian variance on grayscale image (pure numpy)."""
    gray = np.asarray(img.convert("L").resize((512, 512), Image.Resampling.BILINEAR), dtype=np.float32)
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 0.0
    lap = (
        -4.0 * gray[1:-1, 1:-1]
        + gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
    )
    return float(np.var(lap))


def run_deterministic_checks(
    png_bytes: bytes,
    *,
    theme: dict[str, Any] | None = None,
    existing_dhashes: list[str] | None = None,
    qc_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run all deterministic quality checks on candidate PNG bytes."""
    cfg = qc_cfg or {}
    min_lap = float(cfg.get("min_laplacian_variance", 45.0))
    min_std = float(cfg.get("min_pixel_std", 8.0))
    max_blank = float(cfg.get("max_blank_ratio", 0.96))
    max_dup_dist = int(cfg.get("max_dhash_duplicate_dist", 8))
    max_col_dist = float(cfg.get("max_palette_color_distance", 155.0))
    edge_ratio = float(cfg.get("edge_margin_ratio", 0.04))
    max_edge_ratio = float(cfg.get("max_edge_high_contrast_ratio", 0.55))

    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    arr = np.asarray(img, dtype=np.float32)
    h, w, _ = arr.shape

    # 1. Not blank
    std_val = float(arr.std())
    mean_rgb = arr.mean(axis=(0, 1))
    bg_rgb = _hex_to_rgb(str((theme or {}).get("bg") or "#FBF9F4"))
    acc_rgb = _hex_to_rgb(str((theme or {}).get("accent") or "#2B3A67"))
    diff_bg = np.abs(arr - bg_rgb).max(axis=2)
    blank_ratio = float((diff_bg < 10.0).mean())
    not_blank = std_val >= min_std and blank_ratio <= max_blank

    # 2. Sharpness (Laplacian variance)
    lap_var = laplacian_variance(img)
    sharp = lap_var >= min_lap

    # 3. Perceptual hash uniqueness
    dhash = compute_dhash(img, int(cfg.get("dhash_size", 8)))
    min_dist = min((hamming_distance(dhash, eh) for eh in (existing_dhashes or [])), default=64)
    not_duplicate = min_dist > max_dup_dist

    # 4. Average color distance to theme palette (background + accent midpoint check)
    dist_bg = float(np.linalg.norm(mean_rgb - bg_rgb))
    dist_acc = float(np.linalg.norm(mean_rgb - acc_rgb))
    pal_dist = min(dist_bg, dist_acc)
    palette_ok = pal_dist <= max_col_dist

    # 5. Subject not touching edges
    bw = max(2, int(w * edge_ratio))
    bh = max(2, int(h * edge_ratio))
    border_mask = np.zeros((h, w), dtype=bool)
    border_mask[:bh, :] = True
    border_mask[-bh:, :] = True
    border_mask[:, :bw] = True
    border_mask[:, -bw:] = True
    border_pixels = arr[border_mask]
    border_med = np.median(border_pixels, axis=0)
    border_dev = np.linalg.norm(border_pixels - border_med, axis=1)
    edge_busy_ratio = float((border_dev > 48.0).mean())
    edges_clear = edge_busy_ratio <= max_edge_ratio

    checks: dict[str, dict[str, Any]] = {
        "not_blank": {"pass": not_blank, "std": round(std_val, 2), "blank_ratio": round(blank_ratio, 3)},
        "sharpness": {"pass": sharp, "laplacian_var": round(lap_var, 2), "min": min_lap},
        "not_duplicate": {"pass": not_duplicate, "min_dhash_dist": int(min_dist), "dhash": dhash},
        "palette_fit": {"pass": palette_ok, "distance": round(pal_dist, 2), "max": max_col_dist},
        "edges_clear": {"pass": edges_clear, "edge_busy_ratio": round(edge_busy_ratio, 3), "max": max_edge_ratio},
    }
    passed = all(c["pass"] for c in checks.values())
    # Weighted aesthetic score for ranking passing candidates
    score = (
        (50.0 if passed else 0.0)
        + min(25.0, lap_var / 20.0)
        + max(0.0, 15.0 - pal_dist * 0.1)
        + max(0.0, 10.0 - edge_busy_ratio * 20.0)
    )
    return {
        "passed": passed,
        "score": round(score, 2),
        "dhash": dhash,
        "width": w,
        "height": h,
        "checks": checks,
    }


async def run_vision_check(
    ollama_client: Any,
    model: str,
    png_bytes: bytes,
    concept: str,
    *,
    keep_alive: str = "2m",
) -> dict[str, Any]:
    """Thorough-speed weak vision filter (never treated as absolute proof)."""
    b64 = base64.b64encode(png_bytes).decode("ascii")
    prompt = (
        f"Answer strictly two lines with YES or NO only:\n"
        f"TEXT_OR_LOGO: Does this image contain any readable text, letters, numbers, or logos?\n"
        f"DEPICTS_CONCEPT: Does this image plausibly depict: {concept[:120]}?"
    )
    try:
        out = await ollama_client.chat_once(
            model=model,
            messages=[{"role": "user", "content": prompt, "images": [b64]}],
            options={"temperature": 0.4, "num_predict": 40},
            think=False,
            keep_alive=keep_alive,
        )
        txt = str(out or "").upper()
        has_text = bool(re.search(r"TEXT_OR_LOGO\s*:\s*YES", txt))
        depicts = bool(re.search(r"DEPICTS_CONCEPT\s*:\s*YES", txt))
        return {
            "checked": True,
            "has_text_or_logo": has_text,
            "depicts_concept": depicts,
            "pass": (not has_text) and depicts,
            "note": "weak_filter_only",
            "raw": txt[:140],
        }
    except Exception as exc:
        return {"checked": False, "pass": True, "note": f"vision_unavailable:{str(exc)[:60]}"}


def select_best_candidate(candidates: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the highest-scoring candidate that passed deterministic (and optional vision) checks."""
    passing = [
        c for c in candidates
        if (c.get("checks") or {}).get("passed") and (c.get("vision") or {}).get("pass", True)
    ]
    if not passing:
        return None
    passing.sort(key=lambda c: float((c.get("checks") or {}).get("score", 0.0)), reverse=True)
    return passing[0]
