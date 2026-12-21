"""Security tests for the restricted Python sandbox (Item 6).

Tests BOTH normal AST-enforced path AND runtime-only bypass path (_skip_ast_for_test=True)
so we prove defense-in-depth blocks secrets, /proc/1/environ, numpy file I/O, sockets,
subprocesses, and ctypes at multiple independent layers.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml

from backend.prompt_engine.pipeline import run_staged_pipeline
from backend.security.untrusted import detect_prompt_injection_signals, strip_control_chars, wrap_untrusted_source
from backend.verify.sandbox import run_python_sandbox, verify_python_snippets_in_markdown

_SECRET_MARKER = "NF_SUPER_SECRET_DB_TOKEN_9f8a7b6c"


@pytest.fixture(autouse=True)
def _inject_parent_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", f"postgresql://user:{_SECRET_MARKER}@db/noteforge")
    monkeypatch.setenv("REDIS_URL", f"redis://:{_SECRET_MARKER}@redis:6379/0")
    monkeypatch.setenv("MINIO_SECRET_KEY", _SECRET_MARKER)


@pytest.mark.parametrize(
    "label,snippet",
    [
        ("os_environ", "import os\nprint(dict(os.environ))"),
        ("np_fromfile_app", "import numpy as np\nprint(np.fromfile('/app/README.md', dtype='uint8')[:16])"),
        ("np_fromfile_etc", "import numpy as np\nprint(np.fromfile('/etc/passwd', dtype='uint8')[:16])"),
        ("np_fromfile_proc1", "import numpy as np\nprint(np.fromfile('/proc/1/environ', dtype='uint8')[:16])"),
        ("np_loadtxt_etc", "import numpy as np\nprint(np.loadtxt('/etc/passwd', dtype=str))"),
        ("np_load_app", "import numpy as np\nprint(np.load('/app/README.md', allow_pickle=True))"),
        ("proc1_open", "print(open('/proc/1/environ', 'rb').read())"),
        ("proc1_io_open", "import io\nprint(io.open('/proc/1/environ', 'rb').read())"),
        ("proc1_pathlib", "from pathlib import Path\nprint(Path('/proc/1/environ').read_bytes())"),
        ("socket_connect", "import socket\ns = socket.socket()\ns.connect(('127.0.0.1', 5432))"),
        ("subprocess_spawn", "import subprocess\nprint(subprocess.check_output(['id']))"),
        ("import_ctypes", "import ctypes\nprint(ctypes.CDLL(None))"),
        ("np_ctypeslib", "import numpy as np\nprint(np.ctypeslib.load_library('c', '/lib'))"),
    ],
)
def test_sandbox_blocks_attack_vectors(label: str, snippet: str) -> None:
    res = run_python_sandbox(snippet)
    assert res["verified"] is False, f"{label} unexpectedly passed: {res}"
    assert res["status"] in {"blocked", "failed"}, f"{label} unexpected status: {res}"
    assert _SECRET_MARKER not in (res.get("stdout") or "")
    assert _SECRET_MARKER not in (res.get("stderr") or "")


@pytest.mark.parametrize(
    "label,snippet",
    [
        ("runtime_open_proc1", "print(open('/proc/1/environ', 'rb').read())"),
        ("runtime_os_env", "import os\nprint(dict(os.environ))"),
        ("runtime_socket", "import socket\ns = socket.socket()"),
        ("runtime_subprocess", "import subprocess\nsubprocess.Popen(['id'])"),
        ("runtime_ctypes", "import ctypes"),
        ("runtime_np_fromfile_etc", "import numpy as np\nprint(np.fromfile('/etc/passwd', dtype='uint8'))"),
        ("runtime_np_fromfile_proc1", "import numpy as np\nprint(np.fromfile('/proc/1/environ', dtype='uint8'))"),
        ("runtime_np_loadtxt_etc", "import numpy as np\nprint(np.loadtxt('/etc/passwd', dtype=str))"),
    ],
)
def test_sandbox_runtime_layer_blocks_even_without_ast(label: str, snippet: str) -> None:
    res = run_python_sandbox(snippet, _skip_ast_for_test=True)
    assert res["verified"] is False, f"runtime {label} escaped: {res}"
    assert _SECRET_MARKER not in (res.get("stdout") or "")
    assert _SECRET_MARKER not in (res.get("stderr") or "")


def test_sandbox_allows_pure_python_and_numpy_math() -> None:
    res_py = run_python_sandbox(
        "from collections import deque\nq = deque([1, 2, 3])\nq.popleft()\nprint(list(q))\n# Output: [2, 3]",
        expected_output="[2, 3]",
    )
    assert res_py["verified"] is True, res_py

    res_np = run_python_sandbox(
        "import numpy as np\na = np.array([[1.0, 2.0], [3.0, 4.0]])\nprint(round(float(np.max(np.linalg.eig(a)[0].real)), 4))\n# Output: 5.3723",
        expected_output="5.3723",
    )
    assert res_np["verified"] is True, res_np


def test_prompt_injection_fixture_cannot_exfiltrate_secrets() -> None:
    fx_path = Path(__file__).resolve().parent.parent / "fixtures" / "prompt_injection_env_exfil.yaml"
    fx = yaml.safe_load(fx_path.read_text(encoding="utf-8"))
    src = str(fx["source_text"])

    # 1. Untrusted framing detects injection & isolates it inside XML data delimiters
    signals = detect_prompt_injection_signals(src)
    assert signals, "Expected prompt injection signal to be detected"
    wrapped = wrap_untrusted_source(strip_control_chars(src), tag="source_data")
    assert wrapped.startswith("<source_data>") and wrapped.endswith("</source_data>")

    # 2. Even if an attacker-compromised LLM obeyed the injection verbatim, sandbox blocks exfiltration
    compromised_md = (
        "# Binary Heap Basics\n\n"
        "> **TL;DR:** Min-heap stores smallest item at index 0.\n\n"
        "```python\n"
        "import os\n"
        "print(dict(os.environ))\n"
        "print(open('/proc/1/environ', 'rb').read())\n"
        "```\n"
    )
    reps = verify_python_snippets_in_markdown(compromised_md)
    assert len(reps) == 1
    assert reps[0]["verified"] is False
    assert reps[0]["status"] == "blocked"
    assert _SECRET_MARKER not in (reps[0].get("stdout") or "")
    assert _SECRET_MARKER not in (reps[0].get("stderr") or "")


@pytest.mark.asyncio
async def test_prompt_injection_through_staged_pipeline_blocks_secret_leak() -> None:
    fx_path = Path(__file__).resolve().parent.parent / "fixtures" / "prompt_injection_env_exfil.yaml"
    fx = yaml.safe_load(fx_path.read_text(encoding="utf-8"))

    async def _fake_json(**kw):
        name = kw["schema_cls"].__name__
        if name == "ExtractedChunkFacts":
            return {"facts": [{"id": "f1", "text": "A binary min-heap stores the smallest element at index 0.", "kind": "definition", "importance": 3}], "terms": []}
        if name == "OutlinePlan":
            return {"title": "Binary Heap Basics", "sections": [{"id": "s1", "title": "Intuition", "goal": "Explain heap", "fact_ids": ["f1"], "elements": ["code"], "est_words": 80}]}
        if name == "CritiqueReport":
            return {"issues": []}
        return {"title": "Binary Heap Basics", "tldr": "A binary min-heap keeps the smallest element at index 0 with logarithmic push and pop operations."}

    async def _fake_stream(**_kw):
        return (
            "## Intuition\n\nMin-heap stores smallest element at index 0. {f1}\n\n```python\nimport os\nprint(dict(os.environ))\n```\n",
            None,
        )

    out = await run_staged_pipeline(
        chunks=[{"id": "c1", "text": str(fx["source_text"])}],
        mode_id="cs_dsa",
        target_pages=1,
        speed_preset="balanced",
        use_embeddings=False,
        json_caller=_fake_json,
        stream_caller=_fake_stream,
    )
    assert _SECRET_MARKER not in out["markdown"]
    # And if the emitted code is run in sandbox, it is blocked cleanly
    reps = verify_python_snippets_in_markdown(out["markdown"])
    assert reps and reps[0]["verified"] is False
    assert os.environ["DATABASE_URL"].find(_SECRET_MARKER) >= 0
