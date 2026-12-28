# Python Verification Sandbox

> **UI label (mandatory):** `restricted sandbox, for your own notes only`

NoteForge Pro runs Python code blocks extracted from generated study notes solely to verify syntax, undefined names, library keyword arguments, and claimed `# Output:` results. It is **not** a multi-tenant untrusted-code execution service.

---

## Current Isolation Layers (`backend/verify/sandbox.py`)

Every snippet passes through five defense-in-depth layers:

1. **Pre-spawn AST safety check (`_ast_safety_check`):**
   - Blocks dangerous imports: `os`, `sys`, `socket`, `_socket`, `subprocess`, `_posixsubprocess`, `shutil`, `ctypes`, `_ctypes`, `urllib`, `http`, `requests`, `httpx`, `pathlib`, `pickle`, `marshal`, `importlib`, `multiprocessing`, `threading`, `concurrent`, `asyncio`, `signal`, `webbrowser`, `ftplib`, `smtplib`, `ssl`, `tempfile`, `glob`, `winreg`, `msvcrt`, `pty`, `resource`, `io`, `_io`, `codecs`, `gc`, `inspect`, `posix`, `nt`, `runpy`, `site`, `sysconfig`, `zipimport`, `pdb`, `bdb`, `code`, `codeop`, `sqlite3`, `ctypeslib`, `f2py`, `distutils`.
   - Blocks submodule escapes: `numpy.ctypeslib`, `numpy.f2py`, `numpy.distutils`, `numpy.testing`, `numpy.lib.npyio`.
   - Blocks calls: `open`, `eval`, `exec`, `__import__`, `compile`, `input`, `breakpoint`.
   - Blocks attributes: `__subclasses__`, `__globals__`, `__builtins__`, `__code__`, `__closure__`, `__loader__`, `__spec__`, `__import__`, `fromfile`, `loadtxt`, `load`, `genfromtxt`, `savetxt`, `tofile`, `memmap`, `DataSource`, `ctypeslib`, `f2py`, `system`, `popen`, `environ`, `getenv`.
2. **Sanitized environment:**
   - Spawns `python -I` with `cwd=<ephemeral tempdir>` and only `PYTHONNOUSERSITE=1`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONIOENCODING=utf-8`, `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`.
   - No `DATABASE_URL`, `REDIS_URL`, `MINIO_*`, Fernet, or CSRF secrets are passed to the child process.
3. **Module & `numpy` hardening:**
   - Pre-imports only AST-approved non-blocked modules before locking disk access.
   - Replaces `numpy` file-I/O and C-bridge attributes (`fromfile`, `loadtxt`, `load`, `genfromtxt`, `savetxt`, `tofile`, `memmap`, `DataSource`, `ctypeslib`, `f2py`, `distutils`, `testing`) with a raising `PermissionError` stub and removes `numpy.ctypeslib`/`numpy.f2py`/`numpy.distutils`/`numpy.testing` from `sys.modules`.
   - Replaces `builtins.open` and installs a guarded `__import__` restricting imports to already-preloaded safe modules.
4. **Python runtime audit hook (`sys.addaudithook`):**
   - Denies `open`, any event starting with `os.`, `socket.`, `subprocess.`, `ctypes.`, `urllib.`, `http.`, `shutil.`, `ftplib.`, `smtplib.`, `sqlite3.`, `tempfile.`, imports of blocked roots, and `exec`/`compile`/`code.__new__`/`sys._getframe` (allowing only the pre-compiled user code object).
5. **OS resource limits:**
   - **Linux (Docker):** `RLIMIT_CORE=(0,0)`, `RLIMIT_FSIZE=(0,0)`, `RLIMIT_CPU=ceil(timeout_s)`, `RLIMIT_DATA=memory_limit_mb`, and **`RLIMIT_NOFILE=(0,0)`** so even C-level `fopen()` calls (e.g., `numpy.fromfile('/proc/1/environ')` or `/etc/passwd`) and new sockets fail at the kernel syscall layer with `EMFILE: Too many open files`.
   - **Windows (host):** Windows Job Object with `ProcessMemoryLimit`, `ActiveProcessLimit=1`, and `KILL_ON_JOB_CLOSE`.

Configurable limits live in [`config/sandbox.yaml`](../config/sandbox.yaml) (`timeout_s: 5.0`, `memory_limit_mb: 256`, `optional_ml_libs`).

Missing optional third-party ML libraries (e.g., `sklearn`, `torch`) return `status="needs_library"` with **`verified=False`** — never silently marked passed.

---

## Security Verification Tests

Verified by **`24` tests** in [`tests/unit/test_sandbox_security.py`](../tests/unit/test_sandbox_security.py):
- **Normal AST path (13 cases):** `os.environ`, `numpy.fromfile` on `/app/README.md`, `/etc/passwd`, `/proc/1/environ`, `numpy.loadtxt('/etc/passwd')`, `numpy.load('/app/README.md')`, `open('/proc/1/environ')`, `io.open`, `pathlib.Path.read_bytes`, `socket.connect`, `subprocess.check_output`, `import ctypes`, `numpy.ctypeslib.load_library`.
- **Runtime-only bypass path (`_skip_ast_for_test=True`, 8 cases):** proves layers 2–5 independently block `open('/proc/1/environ')`, `os.environ`, `socket`, `subprocess`, `ctypes`, `numpy.fromfile('/etc/passwd')`, `numpy.fromfile('/proc/1/environ')`, and `numpy.loadtxt('/etc/passwd')` even if AST checking were bypassed.
- **Legitimate computation (1 test):** verifies `collections.deque` and `numpy.linalg.eig` still execute cleanly inside the locked runtime.
- **Prompt-injection fixture (2 tests):** [`tests/fixtures/prompt_injection_env_exfil.yaml`](../tests/fixtures/prompt_injection_env_exfil.yaml) verifies `detect_prompt_injection_signals()` + `wrap_untrusted_source()` delimiter framing and confirms an attacker-compromised writer emitting `os.environ` / `/proc/1/environ` cannot exfiltrate injected parent secrets (`DATABASE_URL`, `REDIS_URL`, `MINIO_SECRET_KEY`).

---

## Planned Upgrade (Not Yet Implemented): Dedicated Sandbox Container

Because the current subprocess shares PID namespace, container UID (`10001`), and host kernel with the `worker`/`app` process, a zero-day CPython or C-extension memory-corruption exploit could theoretically break out of Python-level isolation. Before exposing NoteForge Pro to untrusted multi-user code snippets, move execution to a dedicated sidecar container:

| Property | Planned Configuration |
| --- | --- |
| Network | `network_mode: "none"` (no loopback, no LAN, no internet) |
| Secrets | Zero env vars (`DATABASE_URL`, `REDIS_URL`, `MINIO_*`, Fernet/CSRF omitted completely) |
| Filesystem | `read_only: true`, ephemeral `--tmpfs /tmp:rw,noexec,nosuid,size=64m`, no app/data/volume mounts |
| Identity | Dedicated non-root UID/GID (`65534:65534` `nobody`), separate from `app`/`worker` (`10001`) |
| Capabilities | `cap_drop: ["ALL"]`, `security_opt: ["no-new-privileges:true"]`, custom restrictive seccomp profile (deny `execve`/`fork`/`clone`/`socket`/`connect`/`ptrace`) |
| Cgroups | `--memory=256m --memory-swap=256m --cpus=1 --pids-limit=32`, hard wall-clock kill at `timeout_s` |
| Transport | Unix domain socket or stdin/stdout JSON RPC from `worker` to an ephemeral container (`docker run --rm` or pooled gVisor/Kata worker) |
| Fallback | Disabled cleanly with explicit UI notice if container runtime is unavailable |

This upgrade is intentionally **documented only** in `fix/quality-round2` and is **not yet implemented**.
