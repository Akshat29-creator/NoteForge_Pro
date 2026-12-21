"""Restricted local Python code sandbox (temp dir, 5s timeout, Windows Job Object memory cap, no network).
Always labeled in UI as: 'restricted sandbox, for your own notes only'.
"""

from __future__ import annotations

import ast
import ctypes
import ctypes.wintypes as wt
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path
from typing import Any

SANDBOX_UI_LABEL = "restricted sandbox, for your own notes only"

BLOCKED_IMPORTS = {
    "os", "sys", "socket", "subprocess", "shutil", "ctypes", "urllib",
    "http", "requests", "httpx", "pathlib", "pickle", "marshal", "importlib",
    "multiprocessing", "threading", "signal", "webbrowser", "ftplib", "smtplib",
    "ssl", "tempfile", "glob", "winreg", "msvcrt", "pty", "resource",
}
BLOCKED_CALLS = {"eval", "exec", "__import__", "compile", "input", "breakpoint"}


def _ast_safety_check(code: str) -> str | None:
    """Reject obviously dangerous imports/calls before even spawning the subprocess."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"SyntaxError (line {exc.lineno}): {exc.msg}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in BLOCKED_IMPORTS:
                    return f"Blocked import '{root}' in {SANDBOX_UI_LABEL}."
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in BLOCKED_IMPORTS:
                return f"Blocked import '{root}' in {SANDBOX_UI_LABEL}."
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in BLOCKED_CALLS:
                return f"Blocked call '{node.func.id}()' in {SANDBOX_UI_LABEL}."
        elif isinstance(node, ast.Attribute) and node.attr in {"__subclasses__", "__globals__", "__builtins__", "__code__"}:
            return f"Blocked attribute '{node.attr}' in {SANDBOX_UI_LABEL}."
    return None


def _create_windows_job(memory_limit_bytes: int = 256 * 1024 * 1024) -> int | None:
    """Create a Windows Job Object enforcing process memory limit, single-process cap, and kill-on-close."""
    if os.name != "nt":
        return None
    try:
        kernel32 = getattr(ctypes, "windll").kernel32
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None

        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wt.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wt.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wt.DWORD),
                ("SchedulingClass", wt.DWORD),
            ]

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
        JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
        JobObjectExtendedLimitInformation = 9

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = (
            JOB_OBJECT_LIMIT_PROCESS_MEMORY
            | JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        )
        info.BasicLimitInformation.ActiveProcessLimit = 1
        info.ProcessMemoryLimit = memory_limit_bytes
        kernel32.SetInformationJobObject(
            job, JobObjectExtendedLimitInformation, ctypes.byref(info), ctypes.sizeof(info)
        )
        return int(job)
    except Exception:
        return None


def _assign_and_close_job(job_handle: int | None, proc: subprocess.Popen[str]) -> None:
    if not job_handle or os.name != "nt":
        return
    try:
        getattr(ctypes, "windll").kernel32.AssignProcessToJobObject(job_handle, int(getattr(proc, "_handle")))
    except Exception:
        pass


def run_python_sandbox(
    code: str,
    *,
    expected_output: str | None = None,
    timeout_s: float = 5.0,
    memory_limit_mb: int = 256,
) -> dict[str, Any]:
    """Execute a Python snippet inside the restricted local sandbox and compare stdout if claimed."""
    safety_err = _ast_safety_check(code)
    if safety_err:
        return {
            "status": "blocked",
            "verified": False,
            "stdout": "",
            "stderr": safety_err,
            "elapsed_ms": 0,
            "sandbox_label": SANDBOX_UI_LABEL,
        }

    # Bootstrap script disables file access while allowing pure stdlib imports (random, math, heapq, collections, etc.)
    with tempfile.TemporaryDirectory(prefix="nf_sbx_") as tmpdir:
        runner_path = Path(tmpdir) / "_nf_runner.py"
        bootstrap = textwrap.dedent(
            """
            import builtins as _b
            def _blocked_open(*args, **kwargs):
                raise PermissionError("Filesystem access disabled in restricted sandbox.")
            _b.open = _blocked_open
            """
        )
        runner_path.write_text(bootstrap + "\n" + code, encoding="utf-8")

        clean_env = {"PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
        job = _create_windows_job(memory_limit_mb * 1024 * 1024)
        start = time.perf_counter()
        try:
            proc = subprocess.Popen(
                [sys.executable, "-I", "-S", str(runner_path)],
                cwd=tmpdir,
                env=clean_env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            _assign_and_close_job(job, proc)
            try:
                stdout, stderr = proc.communicate(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                return {
                    "status": "timeout",
                    "verified": False,
                    "stdout": "",
                    "stderr": f"Execution exceeded {timeout_s:.0f}s timeout.",
                    "elapsed_ms": int((time.perf_counter() - start) * 1000),
                    "sandbox_label": SANDBOX_UI_LABEL,
                }
        finally:
            if job and os.name == "nt":
                try:
                    getattr(ctypes, "windll").kernel32.CloseHandle(job)
                except Exception:
                    pass

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        stdout_clean = (stdout or "").strip()
        stderr_clean = (stderr or "").strip()

        if proc.returncode != 0:
            return {
                "status": "failed",
                "verified": False,
                "stdout": stdout_clean[:1000],
                "stderr": (stderr_clean or f"Exited with code {proc.returncode}")[:1000],
                "elapsed_ms": elapsed_ms,
                "sandbox_label": SANDBOX_UI_LABEL,
            }

        if expected_output is not None and expected_output.strip():
            exp = expected_output.strip()
            matched = stdout_clean == exp or exp in stdout_clean
            return {
                "status": "verified" if matched else "mismatch",
                "verified": matched,
                "stdout": stdout_clean[:1000],
                "expected": exp[:1000],
                "stderr": "" if matched else f"Expected '{exp}' but got '{stdout_clean}'.",
                "elapsed_ms": elapsed_ms,
                "sandbox_label": SANDBOX_UI_LABEL,
            }

        return {
            "status": "verified",
            "verified": True,
            "stdout": stdout_clean[:1000],
            "stderr": "",
            "elapsed_ms": elapsed_ms,
            "sandbox_label": SANDBOX_UI_LABEL,
        }


def extract_expected_output(code: str) -> str | None:
    """Parse same-line or next-line `# Expected Output:` comment, stripping leading `# ` markers."""
    same_m = re.search(r"^[ \t]*#[ \t]*(?:Expected[ \t]+)?Output:[ \t]*([^\r\n]+)$", code, flags=re.MULTILINE | re.IGNORECASE)
    if same_m:
        val = same_m.group(1).strip()
        return val if val else None
    hdr_m = re.search(r"^[ \t]*#[ \t]*(?:Expected[ \t]+)?Output:[ \t]*\r?\n((?:[ \t]*#[^\r\n]*(?:\r?\n|$))+)", code, flags=re.MULTILINE | re.IGNORECASE)
    if hdr_m:
        lines = [re.sub(r"^[ \t]*#[ \t]?", "", ln).rstrip() for ln in hdr_m.group(1).splitlines()]
        joined = "\n".join(ln for ln in lines if ln != "").strip()
        return joined if joined else None
    return None


def verify_python_snippets_in_markdown(markdown_text: str) -> list[dict[str, Any]]:
    """Extract Python fenced code blocks + optional claimed `# Output:` lines and verify each in sandbox."""
    results: list[dict[str, Any]] = []
    pattern = re.compile(r"```python[^\n]*\n([\s\S]*?)```", flags=re.IGNORECASE)
    for idx, m in enumerate(pattern.finditer(markdown_text), start=1):
        code = m.group(1)
        expected = extract_expected_output(code)
        res = run_python_sandbox(code, expected_output=expected)
        res["snippet_index"] = idx
        res["preview_line"] = code.strip().splitlines()[0][:60] if code.strip() else ""
        results.append(res)
    return results
