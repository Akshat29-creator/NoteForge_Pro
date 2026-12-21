"""Restricted local Python code sandbox (temp dir, 5s timeout, Windows Job Object memory cap, no network).
Always labeled in UI as: 'restricted sandbox, for your own notes only'.
"""

from __future__ import annotations

import ast
import base64
import builtins
import ctypes
import ctypes.wintypes as wt
import json
import math
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import yaml

SANDBOX_UI_LABEL = "restricted sandbox, for your own notes only"
SANDBOX_CONFIG_PATH = Path(__file__).resolve().parent.parent.parent / "config" / "sandbox.yaml"


def load_sandbox_config(path: Path | None = None) -> dict[str, Any]:
    fp = path or SANDBOX_CONFIG_PATH
    if fp.is_file():
        return yaml.safe_load(fp.read_text(encoding="utf-8")) or {}
    return {"timeout_s": 5.0, "memory_limit_mb": 256, "optional_ml_libs": []}


def check_undefined_names(code: str) -> list[str]:
    """Deterministic AST undefined-name check (pyflakes-style, zero external deps)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []

    builtin_names = set(dir(builtins))

    def _collect_target_names(node: ast.AST, dest: set[str]) -> None:
        if isinstance(node, ast.Name):
            dest.add(node.id)
        elif isinstance(node, (ast.Tuple, ast.List)):
            for elt in node.elts:
                _collect_target_names(elt, dest)
        elif isinstance(node, ast.Starred):
            _collect_target_names(node.value, dest)

    def _collect_scope_defs(stmts: list[ast.stmt]) -> set[str]:
        defs: set[str] = set()
        for node in stmts:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                defs.add(node.name)
            elif isinstance(node, ast.Import):
                for a in node.names:
                    defs.add(a.asname or a.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                for a in node.names:
                    defs.add(a.asname or a.name)
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    _collect_target_names(t, defs)
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                _collect_target_names(node.target, defs)
            elif isinstance(node, ast.AugAssign):
                _collect_target_names(node.target, defs)
            elif isinstance(node, (ast.For, ast.AsyncFor)):
                _collect_target_names(node.target, defs)
                defs.update(_collect_scope_defs(node.body + node.orelse))
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    if item.optional_vars is not None:
                        _collect_target_names(item.optional_vars, defs)
                defs.update(_collect_scope_defs(node.body))
            elif isinstance(node, ast.If):
                defs.update(_collect_scope_defs(node.body + node.orelse))
            elif isinstance(node, ast.While):
                defs.update(_collect_scope_defs(node.body + node.orelse))
            elif isinstance(node, ast.Try):
                defs.update(_collect_scope_defs(node.body + node.orelse + node.finalbody))
                for h in node.handlers:
                    if h.name:
                        defs.add(h.name)
                    defs.update(_collect_scope_defs(h.body))
            elif hasattr(ast, "TryStar") and isinstance(node, getattr(ast, "TryStar")):
                defs.update(_collect_scope_defs(node.body + node.orelse + node.finalbody))
                for h in node.handlers:
                    if h.name:
                        defs.add(h.name)
                    defs.update(_collect_scope_defs(h.body))
            elif isinstance(node, ast.NamedExpr):
                _collect_target_names(node.target, defs)
        return defs

    undefined: list[str] = []

    def _walk(node: ast.AST, env: set[str], in_class: bool = False) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                _walk(dec, env)
            for d in list(node.args.defaults) + [x for x in node.args.kw_defaults if x is not None]:
                _walk(d, env)
            params: set[str] = set()
            for a in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs):
                params.add(a.arg)
            if node.args.vararg:
                params.add(node.args.vararg.arg)
            if node.args.kwarg:
                params.add(node.args.kwarg.arg)
            local_env = env | params | _collect_scope_defs(node.body)
            for stmt in node.body:
                _walk(stmt, local_env)
            return
        if isinstance(node, ast.Lambda):
            params = {a.arg for a in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)}
            if node.args.vararg:
                params.add(node.args.vararg.arg)
            if node.args.kwarg:
                params.add(node.args.kwarg.arg)
            _walk(node.body, env | params)
            return
        if isinstance(node, ast.ClassDef):
            for base in node.bases:
                _walk(base, env)
            class_env = env | _collect_scope_defs(node.body)
            for stmt in node.body:
                _walk(stmt, class_env, in_class=True)
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            comp_env = set(env)
            for gen in node.generators:
                _walk(gen.iter, comp_env)
                _collect_target_names(gen.target, comp_env)
                for cond in gen.ifs:
                    _walk(cond, comp_env)
            if isinstance(node, ast.DictComp):
                _walk(node.key, comp_env)
                _walk(node.value, comp_env)
            else:
                _walk(node.elt, comp_env)
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id not in env and node.id not in builtin_names and node.id not in undefined:
                if not (in_class and node.id == "__class__"):
                    undefined.append(node.id)
            return
        for child in ast.iter_child_nodes(node):
            _walk(child, env, in_class=in_class)

    top_env = builtin_names | _collect_scope_defs(tree.body)
    for stmt in tree.body:
        _walk(stmt, top_env)
    return undefined

BLOCKED_IMPORTS = {
    "os", "sys", "socket", "_socket", "subprocess", "_posixsubprocess", "shutil", "ctypes", "_ctypes",
    "urllib", "http", "requests", "httpx", "pathlib", "pickle", "marshal", "importlib",
    "multiprocessing", "threading", "concurrent", "asyncio", "signal", "webbrowser", "ftplib",
    "smtplib", "ssl", "tempfile", "glob", "winreg", "msvcrt", "pty", "resource", "io", "_io",
    "codecs", "gc", "inspect", "posix", "nt", "runpy", "site", "sysconfig", "zipimport",
    "pdb", "bdb", "code", "codeop", "sqlite3", "ctypeslib", "f2py", "distutils",
}
BLOCKED_SUBMODULES = {
    "numpy.ctypeslib", "numpy.f2py", "numpy.distutils", "numpy.testing", "numpy.lib.npyio",
}
BLOCKED_CALLS = {"open", "eval", "exec", "__import__", "compile", "input", "breakpoint"}
BLOCKED_ATTRS = {
    "__subclasses__", "__globals__", "__builtins__", "__code__", "__closure__",
    "__loader__", "__spec__", "__import__", "fromfile", "loadtxt", "load", "genfromtxt",
    "savetxt", "tofile", "memmap", "DataSource", "ctypeslib", "f2py", "system", "popen",
    "environ", "getenv",
}
NUMPY_BLOCKED_ATTRS = (
    "fromfile", "loadtxt", "load", "genfromtxt", "savetxt", "tofile",
    "memmap", "DataSource", "ctypeslib", "f2py", "distutils", "testing",
)


def _extract_safe_import_names(code: str) -> list[str]:
    """Return top-level/explicit module names requested by AST imports (only called after safety check)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    mods: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.name
                root = name.split(".")[0]
                if root not in BLOCKED_IMPORTS and name not in BLOCKED_SUBMODULES and name not in mods:
                    mods.append(name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            name = node.module
            root = name.split(".")[0]
            if root not in BLOCKED_IMPORTS and name not in BLOCKED_SUBMODULES and name not in mods:
                mods.append(name)
    return mods


def _ast_safety_check(code: str) -> str | None:
    """Reject dangerous imports, submodule escapes, calls, and file/secret attributes pre-spawn."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"SyntaxError (line {exc.lineno}): {exc.msg}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in BLOCKED_IMPORTS or any(alias.name == s or alias.name.startswith(s + ".") for s in BLOCKED_SUBMODULES):
                    return f"Blocked import '{alias.name}' in {SANDBOX_UI_LABEL}."
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root = mod.split(".")[0]
            if root in BLOCKED_IMPORTS or any(mod == s or mod.startswith(s + ".") for s in BLOCKED_SUBMODULES):
                return f"Blocked import '{mod}' in {SANDBOX_UI_LABEL}."
            for alias in node.names:
                if alias.name in BLOCKED_ATTRS:
                    return f"Blocked import '{mod}.{alias.name}' in {SANDBOX_UI_LABEL}."
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in BLOCKED_CALLS:
                return f"Blocked call '{node.func.id}()' in {SANDBOX_UI_LABEL}."
        elif isinstance(node, ast.Attribute) and node.attr in BLOCKED_ATTRS:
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
    timeout_s: float | None = None,
    memory_limit_mb: int | None = None,
    _skip_ast_for_test: bool = False,
) -> dict[str, Any]:
    """Execute a Python snippet inside the restricted local sandbox and compare stdout if claimed.

    Defense-in-depth layers:
      1. AST blocklist (imports, blocked calls, dunder escapes, file/ctypes attributes).
      2. Sanitized subprocess env (zero DB/MinIO/Redis/app secrets).
      3. Isolated Python (-I), pre-imported safe modules, stripped numpy file I/O & ctypeslib.
      4. sys.addaudithook() denying open/os/socket/subprocess/ctypes/non-approved imports.
      5. OS limits: Linux RLIMIT_NOFILE=(0,0) + RLIMIT_FSIZE=0 + RLIMIT_CORE=0 + RLIMIT_CPU + RLIMIT_DATA;
         Windows Job Object memory/single-process/kill-on-close cap.
    """
    cfg = load_sandbox_config()
    eff_timeout = float(timeout_s if timeout_s is not None else cfg.get("timeout_s", 5.0))
    eff_mem_mb = int(memory_limit_mb if memory_limit_mb is not None else cfg.get("memory_limit_mb", 256))
    optional_libs = {str(x).lower() for x in (cfg.get("optional_ml_libs") or [])}

    if not _skip_ast_for_test:
        safety_err = _ast_safety_check(code)
        if safety_err:
            return {
                "status": "blocked",
                "verified": False,
                "undefined_names": [],
                "stdout": "",
                "stderr": safety_err,
                "elapsed_ms": 0,
                "sandbox_label": SANDBOX_UI_LABEL,
            }

    undef_names = check_undefined_names(code)
    preload_mods = [] if _skip_ast_for_test else _extract_safe_import_names(code)
    code_b64 = base64.b64encode(code.encode("utf-8")).decode("ascii")
    preload_json = json.dumps(preload_mods)
    blocked_imports_json = json.dumps(sorted(BLOCKED_IMPORTS))
    np_blocked_json = json.dumps(list(NUMPY_BLOCKED_ATTRS))
    cpu_limit_s = max(1, int(math.ceil(eff_timeout)))
    mem_limit_bytes = eff_mem_mb * 1024 * 1024

    # Bootstrap locks down numpy I/O, builtins, audit hooks, and Linux kernel resource limits
    # BEFORE compiling/executing user code (and deletes privileged handles prior to exec).
    bootstrap = f"""
import base64 as _b64, builtins as _bi, json as _json, os as _os, sys as _sys

_BLOCKED_IMPORTS = set(_json.loads({blocked_imports_json!r}))
_NP_BLOCKED = _json.loads({np_blocked_json!r})
_PRELOAD = _json.loads({preload_json!r})
_USER_SRC = _b64.b64decode({code_b64!r}).decode("utf-8")

def _deny(*_a, **_kw):
    raise PermissionError("Operation disabled in restricted sandbox.")

# Pre-import only AST-approved non-blocked modules before RLIMIT_NOFILE=(0,0) closes disk access
_missing_err = None
for _m in _PRELOAD:
    try:
        __import__(_m)
    except ModuleNotFoundError as _exc:
        _missing_err = _exc
        break

if _missing_err is not None:
    _sys.stderr.write(f"ModuleNotFoundError: {{_missing_err}}\\n")
    raise SystemExit(1)

# Strip dangerous file-I/O and ctypes bridges from numpy (if loaded)
_np = _sys.modules.get("numpy")
if _np is not None:
    for _mod_name in ("numpy", "numpy.lib", "numpy.lib.npyio", "numpy.ma"):
        _mod = _sys.modules.get(_mod_name)
        if _mod is None:
            continue
        for _attr in _NP_BLOCKED:
            if hasattr(_mod, _attr):
                try:
                    setattr(_mod, _attr, _deny)
                except Exception:
                    pass
    for _sub in ("numpy.ctypeslib", "numpy.f2py", "numpy.distutils", "numpy.testing"):
        _sys.modules.pop(_sub, None)

# Compile user code BEFORE locking exec/compile audit events
try:
    _USER_CODE = compile(_USER_SRC, "<sandbox>", "exec")
except SyntaxError as _se:
    _sys.stderr.write(f"SyntaxError: {{_se}}\\n")
    raise SystemExit(1)

# Guarded __import__ only allows already-preloaded non-blocked modules
_orig_import = _bi.__import__
def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    _root = (name or "").split(".")[0]
    if _root in _BLOCKED_IMPORTS or any(name == s or name.startswith(s + ".") for s in ("numpy.ctypeslib", "numpy.f2py", "numpy.distutils", "numpy.testing", "numpy.lib.npyio")):
        raise PermissionError(f"Blocked import '{{name}}' in restricted sandbox.")
    if name not in _sys.modules and _root not in _sys.modules:
        raise PermissionError(f"Module '{{name}}' is not available in restricted sandbox.")
    return _orig_import(name, globals, locals, fromlist, level)

# Build restricted builtins dict (keep pure computation builtins; lock open/eval/exec/compile)
_safe_bi = dict(_bi.__dict__)
for _k in ("open", "eval", "exec", "compile", "input", "breakpoint"):
    _safe_bi[_k] = _deny
_safe_bi["__import__"] = _safe_import
_bi.open = _deny

# Audit hook: kernel-independent Python-level block on files, env, net, subprocess, ctypes, frames
_ARMED = False
_DENY_PREFIXES = ("os.", "socket.", "subprocess.", "ctypes.", "urllib.", "http.", "shutil.", "ftplib.", "smtplib.", "sqlite3.", "tempfile.")
def _nf_audit(event, args):
    if not _ARMED:
        return
    if event == "open":
        raise PermissionError("Filesystem access disabled in restricted sandbox.")
    if event.startswith(_DENY_PREFIXES):
        raise PermissionError(f"Blocked syscall/event '{{event}}' in restricted sandbox.")
    if event == "import" and args:
        _iname = str(args[0])
        if _iname.split(".")[0] in _BLOCKED_IMPORTS:
            raise PermissionError(f"Blocked import '{{_iname}}' in restricted sandbox.")
    if event in ("exec", "compile", "code.__new__", "sys._getframe"):
        if event == "exec" and args and args[0] is _USER_CODE:
            return
        raise PermissionError(f"Blocked event '{{event}}' in restricted sandbox.")

_sys.addaudithook(_nf_audit)

# Linux kernel resource limits: RLIMIT_NOFILE=(0,0) blocks C-level fopen / np.fromfile / sockets / /proc/1/environ
if _os.name == "posix":
    import resource as _res
    for _lim, _val in (
        (_res.RLIMIT_CORE, (0, 0)),
        (_res.RLIMIT_FSIZE, (0, 0)),
        (_res.RLIMIT_CPU, ({cpu_limit_s}, {cpu_limit_s + 1})),
        (_res.RLIMIT_DATA, ({mem_limit_bytes}, {mem_limit_bytes})),
        (_res.RLIMIT_NOFILE, (0, 0)),
    ):
        try:
            _res.setrlimit(_lim, _val)
        except Exception:
            pass

_SAFE_GLOBALS = {{"__name__": "__main__", "__builtins__": _safe_bi}}
_ARMED = True
exec(_USER_CODE, _SAFE_GLOBALS)
"""

    with tempfile.TemporaryDirectory(prefix="nf_sbx_") as tmpdir:
        runner_path = Path(tmpdir) / "_nf_runner.py"
        runner_path.write_text(bootstrap, encoding="utf-8")

        clean_env = {
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8",
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
        }
        job = _create_windows_job(mem_limit_bytes)
        start = time.perf_counter()
        try:
            proc = subprocess.Popen(
                [sys.executable, "-I", str(runner_path)],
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
                stdout, stderr = proc.communicate(timeout=eff_timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                return {
                    "status": "timeout",
                    "verified": False,
                    "undefined_names": undef_names,
                    "stdout": "",
                    "stderr": f"Execution exceeded {eff_timeout:.0f}s timeout.",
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
            # Linux RLIMIT_CPU sends SIGXCPU (-24) before wall-clock communicate() timeout fires
            if proc.returncode in (-getattr(signal, "SIGXCPU", 24), -24, 152):
                return {
                    "status": "timeout",
                    "verified": False,
                    "undefined_names": undef_names,
                    "stdout": "",
                    "stderr": f"Execution exceeded {eff_timeout:.0f}s CPU timeout (RLIMIT_CPU).",
                    "elapsed_ms": elapsed_ms,
                    "sandbox_label": SANDBOX_UI_LABEL,
                }
            # Classify missing optional third-party library separately (verified remains False!)
            m_mod = re.search(r"ModuleNotFoundError:\s*No module named ['\"]([^'\"]+)['\"]", stderr_clean)
            if m_mod:
                mod_root = m_mod.group(1).split(".")[0].lower()
                if mod_root in optional_libs:
                    return {
                        "status": "needs_library",
                        "verified": False,
                        "missing_library": mod_root,
                        "undefined_names": undef_names,
                        "stdout": stdout_clean[:1000],
                        "stderr": stderr_clean[:1000],
                        "elapsed_ms": elapsed_ms,
                        "sandbox_label": SANDBOX_UI_LABEL,
                    }
            return {
                "status": "failed",
                "verified": False,
                "undefined_names": undef_names,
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
                "undefined_names": undef_names,
                "stdout": stdout_clean[:1000],
                "expected": exp[:1000],
                "stderr": "" if matched else f"Expected '{exp}' but got '{stdout_clean}'.",
                "elapsed_ms": elapsed_ms,
                "sandbox_label": SANDBOX_UI_LABEL,
            }

        return {
            "status": "verified",
            "verified": True,
            "undefined_names": undef_names,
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
