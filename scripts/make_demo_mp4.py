"""Generate a crisp 1280x720 H.264 demo.mp4 walkthrough from real NoteForge Pro screenshots in docs/assets/."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "docs" / "assets"
OUT_MP4 = ASSETS / "demo.mp4"

W, H = 1280, 720
FPS = 30
BG = (28, 27, 25)        # NoteForge warm charcoal
BAR_BG = (22, 21, 19)
FG = (236, 233, 225)     # Warm off-white
MUTED = (165, 160, 150)
ACCENT = (224, 122, 85)  # Codex copper

SCENES: list[tuple[str, str, float]] = [
    ("landing-light.webp", "NoteForge Pro — Local, offline AI study-notes studio", 2.0),
    ("auth-pair.webp", "Separate user accounts, recovery codes & onboarding", 1.8),
    ("hero-light.webp", "Studio (Light) — Chat left, live A4 Codex preview right", 2.4),
    ("hero-dark.webp", "Studio (Dark) — Bundled KaTeX, Mermaid & syntax-highlighted code", 2.0),
    ("themes-contact-sheet.webp", "10 PDF themes generated from the same Markdown source", 2.2),
    ("layouts-strip.webp", "Layouts — Flowing, 2-Column Cheat Sheet, Cornell & Interview Card", 2.0),
    ("samples-preview.webp", "Generated sample PDFs — DSA (Codex), AI/ML (Neural) & HLD (Blueprint)", 2.2),
    ("admin-overview.webp", "Admin Console — metadata-only operations & audit log", 2.0),
]
FADE_S = 0.35


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-SemiBold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(p).is_file():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _compose_scene(img_path: Path, caption: str, idx: int, total: int) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)

    # Top subtle hairline accent
    draw.rectangle((0, 0, W, 3), fill=ACCENT)

    # Image frame area (leave 56px bottom caption bar, 22px padding)
    area_w = W - 44
    area_h = H - 56 - 28
    im = Image.open(img_path).convert("RGB")
    im.thumbnail((area_w, area_h), Image.Resampling.LANCZOS)
    ox = (W - im.width) // 2
    oy = 16 + (area_h - im.height) // 2
    # Subtle border around screenshot
    draw.rectangle((ox - 1, oy - 1, ox + im.width, oy + im.height), outline=(58, 55, 50), width=1)
    canvas.paste(im, (ox, oy))

    # Bottom caption bar
    bar_y = H - 52
    draw.rectangle((0, bar_y, W, H), fill=BAR_BG)
    draw.line((0, bar_y, W, bar_y), fill=(52, 50, 46), width=1)

    font_cap = _load_font(18)
    font_num = _load_font(14)
    draw.ellipse((24, bar_y + 21, 32, bar_y + 29), fill=ACCENT)
    draw.text((42, bar_y + 15), caption, fill=FG, font=font_cap)

    step_txt = f"{idx} / {total}"
    bbox = draw.textbbox((0, 0), step_txt, font=font_num)
    tw = bbox[2] - bbox[0]
    draw.text((W - 24 - tw, bar_y + 18), step_txt, fill=MUTED, font=font_num)
    return canvas


def _ffmpeg_bin() -> str:
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return sys_ff
    import imageio_ffmpeg  # type: ignore

    return imageio_ffmpeg.get_ffmpeg_exe()


def main() -> None:
    frames_data: list[tuple[Image.Image, float]] = []
    valid = [(ASSETS / fn, cap, dur) for fn, cap, dur in SCENES if (ASSETS / fn).is_file()]
    if not valid:
        raise SystemExit("No source screenshots found in docs/assets/")

    total = len(valid)
    for i, (fp, cap, dur) in enumerate(valid, start=1):
        frames_data.append((_compose_scene(fp, cap, i, total), dur))

    ff = _ffmpeg_bin()
    fade_frames = max(1, int(round(FADE_S * FPS)))

    with tempfile.TemporaryDirectory(prefix="nf_mp4_") as td:
        tmp_dir = Path(td)
        fidx = 0

        def _write(im: Image.Image) -> None:
            nonlocal fidx
            im.save(tmp_dir / f"f_{fidx:05d}.png", compress_level=1)
            fidx += 1

        for s_idx, (img, dur) in enumerate(frames_data):
            hold = max(1, int(round(dur * FPS))) - (fade_frames if s_idx > 0 else 0)
            for _ in range(max(1, hold)):
                _write(img)
            if s_idx + 1 < len(frames_data):
                nxt = frames_data[s_idx + 1][0]
                for k in range(1, fade_frames + 1):
                    alpha = k / (fade_frames + 1)
                    _write(Image.blend(img, nxt, alpha))

        cmd = [
            ff, "-y",
            "-framerate", str(FPS),
            "-i", str(tmp_dir / "f_%05d.png"),
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(OUT_MP4),
        ]
        subprocess.run(cmd, check=True)

    sz_kb = OUT_MP4.stat().st_size / 1024
    print(f"OK {OUT_MP4.relative_to(ROOT)} ({sz_kb:.1f} KB, {fidx} frames, {fidx / FPS:.1f}s @ {FPS}fps)")


if __name__ == "__main__":
    main()
