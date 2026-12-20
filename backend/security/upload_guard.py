"""Upload hardening: size/page limits, magic-byte sniffing, zip-bomb expansion limits, safe filenames."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

DEFAULT_MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB
DEFAULT_MAX_PDF_PAGES = 150
MAX_ARCHIVE_FILES = 500
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 200 * 1024 * 1024  # 200 MB
MAX_ARCHIVE_RATIO = 50.0

_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

_ZIP_BASED_EXTS = {".docx", ".pptx", ".xlsx", ".epub", ".zip"}


class UploadRejectedError(ValueError):
    """Raised when an uploaded file fails security validation."""


def safe_upload_filename(raw: str) -> str:
    """Strip directory traversal, control chars, unsafe characters, and Windows reserved device names."""
    name = (raw or "upload.bin").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f\x7f<>:\"|?*]", "", name).strip().strip(".")
    if not name:
        name = "upload.bin"
    p = Path(name)
    stem = p.stem.upper()
    if stem in _WINDOWS_RESERVED:
        name = f"file_{name}"
    if len(name) > 160:
        name = p.stem[:140] + p.suffix[:20]
    return name


def check_upload_size(num_bytes: int, max_bytes: int = DEFAULT_MAX_UPLOAD_BYTES) -> None:
    if num_bytes <= 0:
        raise UploadRejectedError("Uploaded file is empty.")
    if num_bytes > max_bytes:
        raise UploadRejectedError(f"File exceeds {max_bytes // (1024 * 1024)} MB upload limit.")


def sniff_magic_bytes(data: bytes, filename: str) -> str:
    """Verify file header matches claimed extension; block executables disguised as documents/images."""
    ext = Path(filename).suffix.lower()
    head = data[:16]
    # Hard-block PE/Windows EXE, ELF, Mach-O regardless of extension!
    if head.startswith(b"MZ") or head.startswith(b"\x7fELF") or head.startswith(b"\xfe\xed\xfa\xce") or head.startswith(b"\xfe\xed\xfa\xcf"):
        raise UploadRejectedError("Executable binaries are not permitted.")
    if ext == ".pdf" and not head.startswith(b"%PDF-"):
        raise UploadRejectedError("File claims to be PDF but lacks %PDF- magic header.")
    if ext == ".png" and not head.startswith(b"\x89PNG\r\n\x1a\n"):
        raise UploadRejectedError("File claims to be PNG but lacks PNG magic header.")
    if ext in {".jpg", ".jpeg"} and not head.startswith(b"\xff\xd8\xff"):
        raise UploadRejectedError("File claims to be JPEG but lacks JPEG magic header.")
    if ext == ".gif" and not head.startswith((b"GIF87a", b"GIF89a")):
        raise UploadRejectedError("File claims to be GIF but lacks GIF magic header.")
    if ext == ".webp" and not (head.startswith(b"RIFF") and head[8:12] == b"WEBP"):
        raise UploadRejectedError("File claims to be WebP but lacks WebP magic header.")
    if ext in _ZIP_BASED_EXTS and not head.startswith(b"PK\x03\x04"):
        raise UploadRejectedError(f"File claims to be {ext} archive but lacks ZIP magic header.")
    return ext


def check_zip_bomb(
    path: Path,
    *,
    max_files: int = MAX_ARCHIVE_FILES,
    max_uncompressed_bytes: int = MAX_ARCHIVE_UNCOMPRESSED_BYTES,
    max_ratio: float = MAX_ARCHIVE_RATIO,
) -> None:
    """Reject zip bombs, excessive file counts, and archive path traversal entries (`../`)."""
    with zipfile.ZipFile(str(path), "r") as zf:
        infos = zf.infolist()
        if len(infos) > max_files:
            raise UploadRejectedError(f"Archive contains {len(infos)} files (limit {max_files}).")
        total_uncomp = 0
        total_comp = 0
        for info in infos:
            nm = info.filename.replace("\\", "/")
            if nm.startswith("/") or ".." in nm.split("/"):
                raise UploadRejectedError(f"Archive contains unsafe path entry: {info.filename!r}")
            total_uncomp += max(0, info.file_size)
            total_comp += max(1, info.compress_size)
            if total_uncomp > max_uncompressed_bytes:
                raise UploadRejectedError("Archive exceeds maximum uncompressed size limit.")
        if total_uncomp > 10 * 1024 * 1024 and (total_uncomp / max(total_comp, 1)) > max_ratio:
            raise UploadRejectedError("Archive compression ratio exceeds safety limit (possible zip bomb).")


def check_pdf_page_limit(path: Path, max_pages: int = DEFAULT_MAX_PDF_PAGES) -> int:
    import pymupdf
    doc = pymupdf.open(str(path))
    try:
        n = len(doc)
        if n > max_pages:
            raise UploadRejectedError(f"PDF has {n} pages (limit {max_pages}).")
        return n
    finally:
        doc.close()
