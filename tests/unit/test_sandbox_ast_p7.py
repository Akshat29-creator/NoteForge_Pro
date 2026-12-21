"""Unit tests for config-driven sandbox, AST undefined-name detection, needs_library classification & density CSS."""

from __future__ import annotations

from backend.render.pdf_html import build_pdf_html
from backend.verify.sandbox import (
    check_undefined_names,
    load_sandbox_config,
    run_python_sandbox,
)


def test_sandbox_config_loads() -> None:
    cfg = load_sandbox_config()
    assert float(cfg["timeout_s"]) > 0
    assert "sklearn" in cfg["optional_ml_libs"]


def test_check_undefined_names_catches_free_vars_not_valid_defs() -> None:
    bad = (
        "def select_components(C, k):\n"
        "    return C[:k]\n"
        "top = select_components(C, 2)\n"
        "print(top)\n"
    )
    assert check_undefined_names(bad) == ["C"]

    good = (
        "import numpy as np\n"
        "def f(a):\n"
        "    return [x * 2 for x in a if x > 0]\n"
        "arr = np.array([1, -2, 3])\n"
        "print(f(arr.tolist()))\n"
    )
    assert check_undefined_names(good) == []


def test_missing_optional_ml_library_marked_needs_library_not_verified() -> None:
    r = run_python_sandbox("from sklearn.linear_model import LogisticRegression\nprint(LogisticRegression)\n")
    assert r["status"] == "needs_library"
    assert r["verified"] is False
    assert r["missing_library"] == "sklearn"


def test_installed_numpy_runs_inside_isolated_sandbox() -> None:
    r = run_python_sandbox(
        "import numpy as np\n"
        "C = np.array([[2.0, 0.0], [0.0, 1.0]])\n"
        "vals, _ = np.linalg.eig(C)\n"
        "print(int(round(float(np.max(vals.real)))))\n",
        expected_output="2",
    )
    assert r["status"] == "verified" and r["verified"] is True


def test_density_levels_preserve_8pt_floor_and_support_spacious() -> None:
    spacious = build_pdf_html(markdown_text="# T\n\n## S\nHello world.", theme_id="codex", include_cover=False, include_toc=False, density_level=-1)
    assert "line-height: 1.72" in spacious["html"]
    compact = build_pdf_html(markdown_text="# T\n\n## S\nHello world.", theme_id="codex", include_cover=False, include_toc=False, density_level=2)
    assert "table { margin: 5px 0 !important; font-size: 8.0pt !important; }" in compact["html"]
    assert ".nf-code-body { padding: 4px 0 !important; line-height: 1.28 !important; font-size: 8.0pt !important; }" in compact["html"]
