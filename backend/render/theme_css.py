"""Local OFL @font-face loader, bespoke cover SVGs, and structurally distinct CSS overrides for all 10 PDF themes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.config import ROOT_DIR

FONTS_ROOT = ROOT_DIR / "frontend" / "node_modules" / "@fontsource"

FONT_SPECS: list[tuple[str, str, str, str]] = [
    ("Fraunces", "fraunces", "*latin-600-normal.woff2", "600"),
    ("Fraunces", "fraunces", "*latin-700-normal.woff2", "700"),
    ("Source Serif 4", "source-serif-4", "*latin-400-normal.woff2", "400"),
    ("Source Serif 4", "source-serif-4", "*latin-600-normal.woff2", "600"),
    ("Source Serif 4", "source-serif-4", "*latin-700-normal.woff2", "700"),
    ("Space Grotesk", "space-grotesk", "*latin-500-normal.woff2", "500"),
    ("Space Grotesk", "space-grotesk", "*latin-700-normal.woff2", "700"),
    ("IBM Plex Sans", "ibm-plex-sans", "*latin-400-normal.woff2", "400"),
    ("IBM Plex Sans", "ibm-plex-sans", "*latin-600-normal.woff2", "600"),
    ("IBM Plex Sans", "ibm-plex-sans", "*latin-700-normal.woff2", "700"),
    ("IBM Plex Mono", "ibm-plex-mono", "*latin-400-normal.woff2", "400"),
    ("IBM Plex Mono", "ibm-plex-mono", "*latin-600-normal.woff2", "600"),
    ("Poppins", "poppins", "*latin-500-normal.woff2", "500"),
    ("Poppins", "poppins", "*latin-700-normal.woff2", "700"),
    ("Inter", "inter", "*latin-400-normal.woff2", "400"),
    ("Inter", "inter", "*latin-600-normal.woff2", "600"),
    ("Inter", "inter", "*latin-700-normal.woff2", "700"),
    ("JetBrains Mono", "jetbrains-mono", "*latin-400-normal.woff2", "400"),
    ("JetBrains Mono", "jetbrains-mono", "*latin-700-normal.woff2", "700"),
    ("Noto Sans Devanagari", "noto-sans-devanagari", "*devanagari-400-normal.woff2", "400"),
    ("Noto Sans Devanagari", "noto-sans-devanagari", "*devanagari-700-normal.woff2", "700"),
]


def local_font_faces_css(asset_mode: str = "file") -> str:
    rules: list[str] = []
    for fam, pkg, pattern, weight in FONT_SPECS:
        files_dir = FONTS_ROOT / pkg / "files"
        if not files_dir.exists():
            continue
        matches = sorted(files_dir.glob(pattern))
        if not matches:
            continue
        f = matches[0]
        src = f.resolve().as_uri() if asset_mode == "file" else f"/vendor/fonts/{pkg}/files/{f.name}"
        rules.append(
            f"@font-face{{font-family:'{fam}';font-weight:{weight};font-style:normal;font-display:swap;src:url('{src}') format('woff2');}}"
        )
    return "\n  ".join(rules)


def cover_svg_motif(motif: str, accent: str, accent2: str, *, seed_title: str = "NoteForge", domain: str = "dsa") -> str:
    if motif == "codex_gen":
        import hashlib, math
        h = int(hashlib.sha256((seed_title or "codex").encode("utf-8")).hexdigest()[:12], 16)
        # Left vertical indigo band + deterministic title-seeded nodes/edges (DSA/HLD) or waveforms (ML)
        if any(k in (domain or "").lower() for k in ("ml", "ai", "math", "neural")):
            waves = []
            for wi in range(4):
                amp = 16 + ((h >> (wi * 3)) % 24)
                freq = 0.014 + wi * 0.004
                pts = " ".join(f"{int(48 + amp * math.sin(y * freq + wi * 1.4))},{y}" for y in range(60, 1080, 18))
                waves.append(f'<polyline points="{pts}" fill="none" stroke="rgba(201,168,106,{0.22 + wi*0.10:.2f})" stroke-width="1.4"/>')
            gen_art = "".join(waves)
        else:
            nodes = [(18 + ((h >> (i * 5)) % 98), 80 + i * 74 + ((h >> (i * 3)) % 22)) for i in range(13)]
            edges = "".join(
                f'<line x1="{nodes[i][0]}" y1="{nodes[i][1]}" x2="{nodes[j][0]}" y2="{nodes[j][1]}" stroke="rgba(255,255,255,0.20)" stroke-width="1.1"/>'
                for i in range(len(nodes)) for j in (i + 1, i + 2) if j < len(nodes) and ((h + i + j) % 2 == 0)
            )
            dots = "".join(
                f'<circle cx="{x}" cy="{y}" r="{3 + ((h >> i) % 4)}" fill="{"#C9A86A" if i % 3 == 0 else "#FBF9F4"}" opacity="0.72"/>'
                for i, (x, y) in enumerate(nodes)
            )
            gen_art = edges + dots
        return (
            '<svg class="cover-art" viewBox="0 0 800 1131" preserveAspectRatio="xMidYMid slice">'
            '<rect x="0" y="0" width="136" height="1131" fill="#2B3A67"/>'
            + gen_art
            + '<line x1="176" y1="210" x2="736" y2="210" stroke="#C9A86A" stroke-width="1.4"/>'
            '<line x1="176" y1="216" x2="736" y2="216" stroke="#C9A86A" stroke-width="0.6"/>'
            '<line x1="176" y1="965" x2="736" y2="965" stroke="#C9A86A" stroke-width="1.2"/>'
            '</svg>'
        )
    if motif == "rules":  # Parchment
        return (
            '<svg class="cover-art" viewBox="0 0 800 1131" preserveAspectRatio="xMidYMid slice">'
            '<rect x="44" y="44" width="712" height="1043" fill="none" stroke="rgba(194,83,45,0.28)" stroke-width="1.5"/>'
            '<rect x="54" y="54" width="692" height="1023" fill="none" stroke="rgba(43,38,34,0.16)" stroke-width="0.8"/>'
            '<line x1="88" y1="360" x2="260" y2="360" stroke="#C2532D" stroke-width="3"/>'
            '<circle cx="670" cy="180" r="110" fill="rgba(62,107,90,0.08)"/>'
            '</svg>'
        )
    if motif == "blueprint_grid":  # Blueprint
        return (
            '<svg class="cover-art" viewBox="0 0 800 1131" preserveAspectRatio="xMidYMid slice">'
            '<defs><pattern id="bpG" width="32" height="32" patternUnits="userSpaceOnUse">'
            '<path d="M 32 0 L 0 0 0 32" fill="none" stroke="rgba(255,255,255,0.10)" stroke-width="0.8"/>'
            '</pattern></defs>'
            '<rect width="800" height="1131" fill="url(#bpG)"/>'
            '<line x1="56" y1="90" x2="744" y2="90" stroke="rgba(0,220,220,0.35)" stroke-width="1" stroke-dasharray="6 4"/>'
            '<line x1="56" y1="1040" x2="744" y2="1040" stroke="rgba(0,220,220,0.35)" stroke-width="1" stroke-dasharray="6 4"/>'
            '<rect x="500" y="160" width="220" height="220" fill="none" stroke="rgba(255,255,255,0.2)" stroke-width="1.5"/>'
            '<circle cx="610" cy="270" r="85" fill="none" stroke="rgba(0,220,220,0.28)" stroke-width="1.5"/>'
            '</svg>'
        )
    if motif == "network":  # Neural & Midnight
        return (
            '<svg class="cover-art" viewBox="0 0 800 1131" preserveAspectRatio="xMidYMid slice">'
            '<g stroke="rgba(255,255,255,0.16)" stroke-width="1.5">'
            '<line x1="120" y1="180" x2="310" y2="120"/><line x1="310" y1="120" x2="540" y2="210"/>'
            '<line x1="540" y1="210" x2="690" y2="140"/><line x1="310" y1="120" x2="430" y2="330"/>'
            '<line x1="540" y1="210" x2="660" y2="360"/><line x1="120" y1="180" x2="220" y2="360"/>'
            '<line x1="430" y1="330" x2="660" y2="360"/><line x1="220" y1="360" x2="430" y2="330"/>'
            '<line x1="80" y1="860" x2="260" y2="790"/><line x1="260" y1="790" x2="520" y2="880"/>'
            '<line x1="520" y1="880" x2="720" y2="810"/>'
            '</g>'
            '<g fill="rgba(255,255,255,0.30)">'
            '<circle cx="120" cy="180" r="6"/><circle cx="310" cy="120" r="9"/><circle cx="540" cy="210" r="8"/>'
            '<circle cx="690" cy="140" r="6"/><circle cx="430" cy="330" r="10"/><circle cx="660" cy="360" r="7"/>'
            '<circle cx="220" cy="360" r="6"/><circle cx="260" cy="790" r="8"/><circle cx="520" cy="880" r="9"/>'
            '</g></svg>'
        )
    if motif == "terminal_lines":  # Terminal
        lines = "".join(
            f'<rect x="64" y="{88 + i*18}" width="{160 + (i*53)%320}" height="5" rx="2.5" fill="rgba(74,222,128,0.12)"/>'
            for i in range(10)
        )
        return f'<svg class="cover-art" viewBox="0 0 800 1131" preserveAspectRatio="xMidYMid slice">{lines}<rect x="520" y="720" width="240" height="320" rx="16" fill="none" stroke="rgba(245,158,11,0.22)" stroke-width="2"/></svg>'
    if motif == "hatch":  # Mono Press
        return (
            '<svg class="cover-art" viewBox="0 0 800 1131" preserveAspectRatio="xMidYMid slice">'
            '<defs><pattern id="mpH" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            '<line x1="0" y1="0" x2="0" y2="12" stroke="rgba(0,0,0,0.09)" stroke-width="1.4"/></pattern></defs>'
            '<rect x="0" y="760" width="800" height="371" fill="url(#mpH)"/>'
            '<line x1="56" y1="120" x2="744" y2="120" stroke="#111" stroke-width="3"/>'
            '<line x1="56" y1="128" x2="744" y2="128" stroke="#111" stroke-width="1"/>'
            '</svg>'
        )
    if motif == "blocks":  # Bold Magazine
        return (
            '<svg class="cover-art" viewBox="0 0 800 1131" preserveAspectRatio="xMidYMid slice">'
            '<rect x="490" y="0" width="310" height="290" fill="rgba(255,212,0,0.22)"/>'
            '<rect x="560" y="610" width="260" height="320" fill="rgba(255,77,46,0.34)" transform="rotate(-8 690 770)"/>'
            '<circle cx="110" cy="960" r="120" fill="rgba(255,255,255,0.07)"/>'
            '</svg>'
        )
    if motif == "dots":  # Pastel Notebook
        dots = "".join(
            f'<circle cx="{x}" cy="{y}" r="3.5" fill="{accent if (x+y)%4==0 else accent2}" opacity="0.22"/>'
            for x in range(36, 780, 48)
            for y in range(36, 1110, 48)
        )
        return f'<svg class="cover-art" viewBox="0 0 800 1131" preserveAspectRatio="xMidYMid slice">{dots}</svg>'
    if motif == "grid":  # Academic Ink
        return (
            '<svg class="cover-art" viewBox="0 0 800 1131" preserveAspectRatio="xMidYMid slice">'
            '<defs><pattern id="acG" width="44" height="44" patternUnits="userSpaceOnUse">'
            '<path d="M 44 0 L 0 0 0 44" fill="none" stroke="rgba(255,255,255,0.07)" stroke-width="1"/></pattern></defs>'
            '<rect width="800" height="1131" fill="url(#acG)"/>'
            '<line x1="60" y1="900" x2="740" y2="900" stroke="rgba(14,165,233,0.4)" stroke-width="2"/>'
            '</svg>'
        )
    return ""


def structural_theme_css(theme: dict[str, Any], density_level: int = 0) -> str:
    """Return theme-SPECIFIC component structure CSS so every theme feels like a genuinely different publication."""
    tid = theme["id"]
    accent = theme["accent"]
    accent2 = theme["accent2"]
    border = theme["border"]
    surface = theme["surface"]
    ink = theme["ink"]

    if tid == "parchment":
        return f"""
        .cover-badge {{ color: {accent}; border-color: rgba(194,83,45,0.35); }}
        h2.nf-chapter {{ border-bottom: 1px solid {border}; padding-bottom: 6px; margin-top: 22px; }}
        .nf-sec-num {{ background: transparent !important; color: {accent} !important; font-family: 'Fraunces', serif; font-size: 20pt; font-weight: 700; min-width: auto; padding: 0 8px 0 0; border-right: 2px solid {accent}; border-radius: 0; height: auto; }}
        blockquote {{ border-left: 3px solid {accent}; background: #F4EDE0; font-style: italic; }}
        .nf-callout {{ border-radius: 4px; border-left-width: 3px; }}
        .nf-toc {{ background: transparent; border: 1px solid {border}; border-top: 3px solid {ink}; border-radius: 2px; }}
        """
    if tid == "blueprint":
        return f"""
        body {{ background-image: radial-gradient(rgba(21,101,192,0.08) 1px, transparent 1px); background-size: 18px 18px; }}
        h2.nf-chapter {{ border-bottom: 1px dashed {accent}; }}
        .nf-sec-num {{ background: {ink} !important; color: #7DD3FC !important; font-family: 'IBM Plex Mono', monospace; border-radius: 2px; }}
        .nf-mermaid-wrap, .nf-svg-wrap {{ border: 1.5px solid {accent} !important; background: #fff !important; border-radius: 2px !important; box-shadow: 4px 4px 0 rgba(21,101,192,0.12); }}
        .nf-callout {{ border-radius: 2px; border: 1px solid {border}; border-left: 4px solid {accent}; }}
        table {{ border-radius: 2px; }}
        """
    if tid == "neural":
        return f"""
        .nf-math-block {{ background: linear-gradient(135deg, #F5F3FF 0%, #F0FDFA 100%); border: 1px solid #C4B5FD; border-left: 4px solid {accent}; border-radius: 12px; padding: 11px 16px; }}
        .nf-sec-num {{ border-radius: 999px; background: linear-gradient(135deg, {accent}, {accent2}) !important; }}
        h2.nf-chapter {{ border-bottom: 2px solid #DDD6FE; }}
        """
    if tid == "terminal":
        return f"""
        h2.nf-chapter {{ border-bottom: 2px solid {ink}; }}
        .nf-sec-num {{ background: #0B1020 !important; color: #4ADE80 !important; font-family: 'JetBrains Mono', monospace; border-radius: 4px; }}
        .nf-sec-num::before {{ content: '#'; opacity: 0.65; margin-right: 1px; }}
        .nf-code {{ border: 1px solid #1E293B; box-shadow: 0 6px 20px rgba(11,16,32,0.16); }}
        table.nf-dryrun thead th {{ font-family: 'JetBrains Mono', monospace; color: #4ADE80; }}
        .dr-changed {{ background: #FEF3C7 !important; color: #92400E !important; font-family: 'JetBrains Mono', monospace; }}
        """
    if tid == "pastel_notebook":
        return f"""
        body {{ background-image: radial-gradient(rgba(147,197,253,0.45) 1.2px, transparent 1.2px); background-size: 16px 16px; }}
        .nf-callout {{ border-radius: 16px; border: 1.5px solid rgba(0,0,0,0.06); box-shadow: 0 4px 12px rgba(59,59,79,0.06); transform: rotate(-0.2deg); }}
        .nf-toc {{ border-radius: 18px; background: #FFF7ED; border: 2px dashed #F9A8D4; }}
        h2.nf-chapter {{ border-bottom: 2px dotted #93C5FD; }}
        """
    if tid == "bold_magazine":
        return f"""
        .cover-badge {{ color: #0A0A0A !important; background: #FFD400 !important; border: none !important; }}
        h2.nf-chapter {{ background: #0A0A0A; color: #FFFFFF !important; padding: 8px 12px; border-bottom: 4px solid #FF4D2E; border-radius: 2px; }}
        .nf-sec-num {{ background: #FFD400 !important; color: #0A0A0A !important; border-radius: 2px; font-weight: 900; }}
        blockquote {{ border-left: 6px solid #FF4D2E; background: #FFF8E1; font-size: 10.6pt; font-weight: 600; }}
        table {{ border-radius: 0; border: 2px solid #0A0A0A; }}
        """
    if tid == "mono_press":
        return f"""
        .nf-cover {{ border: 2px solid #111; }}
        h2.nf-chapter {{ border-bottom: 2px solid #111; }}
        .nf-sec-num {{ background: #FFFFFF !important; color: #111 !important; border: 2px solid #111; border-radius: 0; }}
        .nf-callout {{ background: #F5F5F5 !important; border: 1px solid #111; border-left: 5px solid #111 !important; border-radius: 0; }}
        .bigo {{ background: #FFFFFF !important; color: #111 !important; border: 1.5px solid #111 !important; border-radius: 2px; }}
        table {{ border-radius: 0; border: 1.5px solid #111; }}
        blockquote {{ border-left: 4px solid #111; background: #F7F7F7; border-radius: 0; }}
        """
    if tid == "midnight":
        return f"""
        html, body {{ background: #0E1424 !important; color: #E6EAF2; }}
        .nf-callout {{ border: 1px solid {border}; border-left-width: 4px; }}
        .nf-callout-head {{ filter: brightness(1.48) saturate(1.12); }}
        .nf-sec-num {{ background: {accent} !important; color: #0E1424 !important; font-weight: 900; }}
        .nf-mermaid-wrap {{ background: #162038 !important; border-color: #2B3A5C !important; }}
        .nf-chart-wrap {{ background: #162038 !important; border-color: #2B3A5C !important; }}
        .nf-math-block {{ background: #162038 !important; border-color: #2B3A5C !important; color: #E6EAF2; }}
        """
    if tid == "minimal_notion":
        return f"""
        h2.nf-chapter {{ border-bottom: 1px solid {border}; }}
        .nf-sec-num {{ background: {surface} !important; color: #787774 !important; border: 1px solid {border}; border-radius: 5px; font-weight: 600; }}
        .nf-callout {{ background: {surface} !important; border: 1px solid {border}; border-left-width: 3px; border-radius: 6px; }}
        .nf-toc {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; }}
        table {{ border-radius: 6px; }}
        """
    if tid in {"codex", "codex_print", "codex_dark"}:
        is_print = tid == "codex_print"
        is_dark = tid == "codex_dark"
        gold = theme.get("gold", "#C9A86A")
        t_ind = theme.get("tint_indigo", "#EEF1F8")
        t_cop = theme.get("tint_copper", "#FBEFE8")
        t_tea = theme.get("tint_teal", "#E7F3F0")
        copper = theme.get("accent2", "#B8552B")
        teal = theme.get("accent3", "#1F7A6D")
        code_css = (
            ".nf-code.code-light { background: #F1F2F4 !important; color: #1B2433 !important; border: 1px solid #CBD3DF !important; border-radius: 6px; }"
            ".nf-code.code-light .nf-code-bar { background: #E3E7EE !important; color: #1B2433 !important; border-bottom: 1px solid #CBD3DF !important; }"
            ".nf-code.code-light .ln { color: #526074 !important; opacity: 0.78 !important; }"
            if is_print
            else ".nf-code { border: 1px solid #2C3952; border-radius: 6px; box-shadow: 0 4px 14px rgba(17,23,34,0.12); }"
        )
        dark_css = (
            f"html, body {{ background: {theme['bg']} !important; color: {ink}; }}"
            ".nf-callout-head { filter: brightness(1.42) saturate(1.1); }"
            ".dr-changed { background: #3D3118 !important; color: #FDE68A !important; border-bottom: 2px solid #F59E0B !important; }"
            ".nf-mermaid-wrap, .nf-chart-wrap { background: #161E2C !important; border-color: #2C3952 !important; }"
            ".bigo-green { background: #133827 !important; color: #86EFAC !important; border-color: #22C55E !important; }"
            ".bigo-amber { background: #3B2B10 !important; color: #FDE68A !important; border-color: #F59E0B !important; }"
            ".bigo-red { background: #3F1622 !important; color: #FDA4AF !important; border-color: #F43F5E !important; }"
            if is_dark
            else ""
        )
        hatch_css = (
            "background-image: repeating-linear-gradient(45deg, rgba(43,58,103,0.03), rgba(43,58,103,0.03) 4px, transparent 4px, transparent 9px) !important;"
            if is_print
            else ""
        )
        codex_page_and_body_css = (
            f"@page {{ margin: 18mm 20mm 18mm 20mm; }}\n        body {{ font-family: 'Source Serif 4', Georgia, serif; font-size: 10.5pt; line-height: 1.55; color: {ink}; }}"
            if density_level <= 0
            else f"body {{ font-family: 'Source Serif 4', Georgia, serif; color: {ink}; }}"
        )
        return f"""
        {codex_page_and_body_css}
        .nf-cover {{ padding-left: 165px !important; position: relative; border: 1px solid {border}; }}
        .nf-cover .cover-hero {{ margin-top: 22mm !important; padding-top: 6mm !important; }}
        .nf-cover h1 {{ font-family: 'Fraunces', serif; font-size: 31pt; line-height: 1.12; color: {theme['cover_text']}; }}
        .nf-cover .cover-meta-grid .cover-stat:nth-child(1) {{ background: {t_ind} !important; border: 1px solid {border} !important; border-top: 3px solid {accent} !important; }}
        .nf-cover .cover-meta-grid .cover-stat:nth-child(2) {{ background: {t_cop} !important; border: 1px solid {border} !important; border-top: 3px solid {copper} !important; }}
        .nf-cover .cover-meta-grid .cover-stat:nth-child(3) {{ background: {t_tea} !important; border: 1px solid {border} !important; border-top: 3px solid {teal} !important; }}
        .nf-cover .cover-meta-grid .cover-stat:nth-child(4) {{ background: {"#FFFBEB" if not is_dark else "#2B2518"} !important; border: 1px solid {border} !important; border-top: 3px solid {gold} !important; }}
        .cover-badge {{ font-family: 'IBM Plex Sans', sans-serif; font-variant: all-small-caps; letter-spacing: 0.12em; color: {copper}; border-color: {gold}; }}
        .nf-running-head {{ font-family: 'IBM Plex Sans', sans-serif; font-variant: all-small-caps; letter-spacing: 0.08em; font-size: 8pt; color: {theme['muted']}; border-bottom: 0.75pt solid {gold}; }}
        .nf-folio {{ display: inline-flex; width: 22px; height: 22px; border-radius: 999px; border: 1pt solid {gold}; align-items: center; justify-content: center; font-family: 'IBM Plex Sans', sans-serif; font-size: 8pt; }}
        h2.nf-chapter {{ font-family: 'Fraunces', serif; border-bottom: 1px solid {gold}; padding-bottom: 6px; margin-top: 24px; display: flex; align-items: baseline; gap: 10px; }}
        .nf-sec-num {{ background: transparent !important; color: {copper} !important; font-family: 'Fraunces', serif; font-size: 26pt; font-weight: 700; line-height: 0.9; padding: 0 8px 0 0; min-width: auto; height: auto; }}
        .nf-codex-glance {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 8px 0 12px; }}
        .nf-codex-glance div {{ border: 1px solid {border}; border-top: 2px solid {accent}; padding: 6px 10px; background: {t_ind}; {hatch_css} font-family: 'IBM Plex Sans', sans-serif; font-size: 8.5pt; }}
        .nf-callout-definition {{ background: {t_ind} !important; border-left: 4px solid {accent} !important; {hatch_css} }}
        .nf-callout-definition .nf-callout-head {{ font-variant: all-small-caps; letter-spacing: 0.08em; color: {accent} !important; }}
        .nf-callout-remember {{ background: {"#FFFBEB" if not is_dark else "#2B2518"} !important; border: 1px solid {gold}; border-left: 4px solid {gold} !important; box-shadow: 0 4px 10px rgba(27,36,51,0.08); {hatch_css} }}
        .nf-callout-remember .nf-callout-head {{ color: {"#8A651A" if not is_dark else "#E6C77F"} !important; }}
        .nf-callout-example {{ background: {t_tea} !important; border: 1.5px solid {teal} !important; border-left: 4px solid {teal} !important; {hatch_css} }}
        .nf-callout-example .nf-callout-head {{ color: {teal} !important; }}
        .nf-callout-warning {{ background: {t_cop} !important; border-left: 4px solid {copper} !important; {hatch_css} }}
        .nf-callout-warning .nf-callout-head {{ color: {copper} !important; }}
        .nf-callout-exam-alert {{ background: {t_cop} !important; border: 1px solid {copper}; border-left: 4px solid {copper} !important; position: relative; overflow: hidden; {hatch_css} }}
        .nf-callout-exam-alert .nf-callout-head {{ color: {copper} !important; }}
        .nf-callout-exam-alert::after {{ content: 'HIGH YIELD'; position: absolute; top: 0; right: 0; background: {copper}; color: #FFFFFF; font-family: 'IBM Plex Sans', sans-serif; font-size: 6.5pt; font-weight: 700; padding: 2px 8px; letter-spacing: 0.08em; border-bottom-left-radius: 4px; }}
        .nf-callout-ai-added {{ border-left: 4px dashed {gold} !important; background: {"rgba(201,168,106,0.08)" if not is_dark else "rgba(201,168,106,0.12)"} !important; }}
        table {{ border: 1px solid {border}; border-radius: 4px; break-inside: avoid; }}
        table thead th {{ background: {theme['table_head_bg']} !important; color: {theme['table_head_ink']} !important; font-family: 'IBM Plex Sans', sans-serif; }}
        table tbody tr:nth-child(even) {{ background: {theme['zebra_bg']}; }}
        table td.num, table th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
        .nf-math-block {{ background: {t_ind}; border: 1px solid {border}; border-left: 3px solid {accent}; border-radius: 4px; {hatch_css} }}
        .nf-glossary-grid {{ column-count: 2; column-gap: 18px; }}
        .nf-layout-codex_margin .nf-body {{ display: grid; grid-template-columns: 1fr 38mm; gap: 6mm; }}
        .nf-margin-note {{ font-family: 'IBM Plex Sans', sans-serif; font-size: 8pt; color: {theme['muted']}; border-left: 2px solid {gold}; padding-left: 6px; }}
        .nf-check-yourself {{ border: 1.5px dashed {teal}; background: {t_tea}; padding: 10px 14px; border-radius: 4px; margin-top: 10px; {hatch_css} }}
        {code_css}
        {dark_css}
        """
    # academic_ink
    return f"""
    h2.nf-chapter {{ border-bottom: 2px solid #14213D; }}
    .nf-sec-num {{ background: #14213D !important; color: #FFFFFF !important; border-radius: 4px; }}
    blockquote {{ border-left: 3px solid {accent}; background: #F4F6FB; }}
    """
