"""Getting files out of packages of Ubuntu and conda-forge, for the scripts that make folders of
other people's work. Unpacking most of them needs zstandard: `uv run --with zstandard`."""

import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

import httpx

UBUNTU = "https://archive.ubuntu.com/ubuntu/pool/universe"


def fetch(address: str, digest: str, work: Path) -> Path:
    """The package in `work`, downloaded when it isn't there yet. It has to be the one we know."""
    file = work / address.rpartition("/")[2]
    if not file.exists():
        print("Downloading", file.name)
        with httpx.stream("GET", address, timeout=600, follow_redirects=True) as answer:
            answer.raise_for_status()
            with file.open("wb") as out:
                for piece in answer.iter_bytes():
                    out.write(piece)
    with file.open("rb") as stored:
        found = hashlib.file_digest(stored, "sha256").hexdigest()
    if found != digest:
        raise SystemExit(f"{file.name} isn't the file we know: its SHA-256 is {found}")
    return file


def files_in(package: Path, conda_part: str = "pkg-") -> tarfile.TarFile:
    """The files in a package. A .conda is a zip with two archives in it, and a .deb has its
    parts one after another, each with 60 bytes that say what it is."""
    if package.suffix == ".conda":
        with zipfile.ZipFile(package) as parts:
            name = next(name for name in parts.namelist() if name.startswith(conda_part))
            return _opened(name, parts.read(name))
    at, size = 8, package.stat().st_size
    with package.open("rb") as stored:
        while at < size:
            stored.seek(at)
            head = stored.read(60)
            length = int(head[48:58])
            if head.startswith(b"data.tar."):
                return _opened(head[:16].decode().strip(), stored.read(length))
            at += 60 + length + length % 2
    raise SystemExit(f"There's no data.tar in {package.name}")


def _opened(name: str, data: bytes) -> tarfile.TarFile:
    if name.endswith(".zst"):
        import zstandard  # pyright: ignore[reportMissingImports]

        unpacked = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data))
        return tarfile.open(fileobj=unpacked, mode="r|")
    return tarfile.open(fileobj=io.BytesIO(data), mode="r|*")
