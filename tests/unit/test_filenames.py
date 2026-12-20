"""Tests for real-title PDF/export filenames and RFC 5987 headers."""

from __future__ import annotations

from backend.export.filenames import content_disposition_header, extract_doc_title, safe_real_filename


def test_safe_real_filename_preserves_real_title_and_cleans_illegal_chars() -> None:
    assert safe_real_filename("DSA Pattern Flowcharts (Mermaid)", ".pdf") == "DSA Pattern Flowcharts (Mermaid).pdf"
    assert safe_real_filename("Load Balancer: L4/L7 & Failover?", ".pdf") == "Load Balancer - L4 - L7 & Failover.pdf"
    assert safe_real_filename("Binary Search.pdf", ".pdf") == "Binary Search.pdf"
    assert safe_real_filename("CON", ".pdf") == "NoteForge Notes.pdf"
    assert safe_real_filename("  # **Deep Dive**  ", ".pdf") == "Deep Dive.pdf"


def test_content_disposition_supports_spaces_and_unicode() -> None:
    hdr = content_disposition_header("inline", "Load Balancer — Deep Dive.pdf")
    assert hdr.startswith("inline;")
    assert "filename*=UTF-8''" in hdr
    assert "Load%20Balancer" in hdr


def test_extract_doc_title() -> None:
    assert extract_doc_title("> intro\n\n# **System Design: TinyURL**\n\nbody", "Untitled") == "System Design: TinyURL"
    assert extract_doc_title("no heading", "Fallback Name") == "Fallback Name"
