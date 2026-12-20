"""Image processing, vision-model downscaling, quality checks, OCR & captioning."""

from __future__ import annotations

import base64
import io
import logging
from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageFilter, ImageOps, ImageStat

from backend.llm.ollama_client import OllamaClient, OllamaError

logger = logging.getLogger("noteforge.images")


def downscale_image_bytes(
    image_path: Path, max_edge_px: int = 1536, jpeg_quality: int = 85
) -> tuple[bytes, int, int, bool]:
    """Downscale large images before sending to vision model to protect VRAM & speed."""
    with Image.open(image_path) as raw:
        img = ImageOps.exif_transpose(raw)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        elif img.mode == "L":
            img = img.convert("RGB")
        w, h = img.size
        resized = False
        if max(w, h) > max_edge_px:
            scale = max_edge_px / float(max(w, h))
            new_w = max(1, int(round(w * scale)))
            new_h = max(1, int(round(h * scale)))
            img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
            w, h = img.size
            resized = True
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
        return buf.getvalue(), w, h, resized


def inspect_image_quality(image_path: Path) -> tuple[dict[str, Any], list[str]]:
    """Compute basic resolution, sharpness (edge variance), and exposure warnings."""
    warnings: list[str] = []
    with Image.open(image_path) as raw:
        img = ImageOps.exif_transpose(raw)
        w, h = img.size
        gray = img.convert("L")
        stat = ImageStat.Stat(gray)
        mean_luma = float(stat.mean[0])
        contrast_std = float(stat.stddev[0])
        # Edge magnitude proxy for blurriness (no OpenCV dependency needed!)
        edges = gray.filter(ImageFilter.FIND_EDGES)
        edge_var = float(ImageStat.Stat(edges).var[0])

    if min(w, h) < 400:
        warnings.append(f"Low resolution ({w}x{h}px) — text OCR may lose accuracy.")
    if edge_var < 120:
        warnings.append("Image looks blurry or low-detail (soft focus / faint handwriting).")
    if mean_luma < 45:
        warnings.append("Image is dark/underexposed — try Enhance before OCR.")
    if mean_luma > 235 and contrast_std < 20:
        warnings.append("Image looks washed out / overexposed.")

    meta = {
        "width": w,
        "height": h,
        "edge_sharpness": round(edge_var, 1),
        "brightness": round(mean_luma, 1),
        "contrast": round(contrast_std, 1),
    }
    return meta, warnings


def transform_image(
    image_path: Path,
    *,
    rotate_deg: int = 0,
    enhance: bool = False,
    crop_box: tuple[int, int, int, int] | None = None,
) -> dict[str, Any]:
    """Rotate, crop, or enhance scan contrast in-place on the stored copy."""
    with Image.open(image_path) as raw:
        img = ImageOps.exif_transpose(raw)
        if crop_box:
            left, top, right, bottom = crop_box
            left, top = max(0, left), max(0, top)
            right, bottom = min(img.width, right), min(img.height, bottom)
            if right > left and bottom > top:
                img = img.crop((left, top, right, bottom))
        if rotate_deg % 360 != 0:
            # PIL rotates counter-clockwise for positive angles
            img = img.rotate(-rotate_deg, expand=True)
        if enhance:
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            img = ImageOps.autocontrast(img, cutoff=1)
            img = ImageEnhance.Sharpness(img).enhance(1.35)
            img = ImageEnhance.Contrast(img).enhance(1.18)
        img.save(image_path)
    meta, warns = inspect_image_quality(image_path)
    return {"metadata": meta, "warnings": warns}


async def run_vision_ocr_and_caption(
    ollama: OllamaClient,
    model: str,
    image_path: Path,
    *,
    max_edge_px: int = 1536,
    keep_alive: str = "2m",
    offload_after: bool = False,
) -> dict[str, Any]:
    """Run separate OCR and captioning passes via Ollama multimodal model."""
    img_bytes, w, h, was_resized = downscale_image_bytes(image_path, max_edge_px=max_edge_px)
    b64 = base64.b64encode(img_bytes).decode("ascii")

    ocr_text = ""
    caption = ""
    warnings: list[str] = []
    if was_resized:
        warnings.append(f"Downscaled to {w}x{h}px for vision model VRAM efficiency.")

    try:
        # Pass 1: OCR / structured reading
        ocr_text = await ollama.chat_once(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Transcribe ALL readable text, math equations (LaTeX), table rows, "
                        "labels, and diagram node text from this image accurately. "
                        "Preserve structure using clean Markdown. Do not invent illegible words; "
                        "mark unclear text as [unclear]. Output only the transcription."
                    ),
                    "images": [b64],
                }
            ],
            options={"temperature": 0.4, "num_ctx": 4096, "top_p": 0.8},
            think=False,
            keep_alive=keep_alive,
        )
        # Pass 2: Separate concise caption for study notes & alt text
        caption = await ollama.chat_once(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Write one crisp descriptive caption (max 22 words) explaining what this "
                        "image, diagram, chart, or handwritten note shows. Output ONLY the caption sentence."
                    ),
                    "images": [b64],
                }
            ],
            options={"temperature": 0.5, "num_ctx": 4096, "top_p": 0.8},
            think=False,
            keep_alive=keep_alive,
        )
        if "[unclear]" in ocr_text.lower():
            warnings.append("Vision OCR marked some text as [unclear] — verify manually.")
    except OllamaError as err:
        warnings.append(f"Vision analysis skipped: {err.message}")
        caption = image_path.stem.replace("_", " ").replace("-", " ").title()
    finally:
        if offload_after:
            await ollama.unload_model(model)

    return {
        "ocr_text": ocr_text,
        "caption": caption.strip().strip('"'),
        "vision_width": w,
        "vision_height": h,
        "was_resized": was_resized,
        "warnings": warnings,
    }
