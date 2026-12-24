"""Make careerpilot/typeset/tex: pdfTeX with the few packages and typefaces our documents use.

The program comes from conda-forge, the rest from Ubuntu's packages of TeX Live. That's 800 MB to
download, and the folder keeps the 400 files that our styles and typefaces open. Run it on Debian
or Ubuntu (x86-64) when a style or a new typeface needs something that isn't there yet:

    uv run --with zstandard python -m careerpilot.scripts.tex_folder /tmp/tex
"""

import gzip
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import httpx

from careerpilot.typeset import engine
from careerpilot.typeset.design import STYLES, TYPEFACES, TypefaceName
from careerpilot.typeset.tex import HEAD, preamble
from careerpilot.typeset.words import EVERY_SIGN, latex

CONDA = "https://conda.anaconda.org/conda-forge/linux-64"
UBUNTU = "https://archive.ubuntu.com/ubuntu/pool/universe"
# Where each part comes from, and the SHA-256 it has to have.
SOURCES = {
    f"{CONDA}/texlive-core-20260301-hd7d9674_5.conda": (
        "8cd699d5670912a0c5ca523bf0ad5e1b1f6312676b9f94e4c3b6649dbd681d89"
    ),
    f"{CONDA}/libpng-1.6.59-h922cc85_0.conda": (
        "c7381be8ef713501f6cd2f5ad473e401f2edeaec3c46788296b8dbf0de165e15"
    ),
    f"{CONDA}/libzlib-1.3.2-hc0fcb76_4.conda": (
        "0b0ff174da9faea7d76cbb844cc6bc566a1bb2ab7a03d1d4d2959ea984d247c3"
    ),
    f"{CONDA}/libstdcxx-16.2.0-h934c35e_10.conda": (
        "e1f2d7ab4cbb175629a609b0386d20db4ef0b7da3dcf2775c130fd0a994ddb44"
    ),
    f"{CONDA}/libgcc-16.2.0-ha9f2e26_10.conda": (
        "33ebbb8512f7df4586553b20f8b3639cb7c317eff04f77157a24d5c5d9b7f108"
    ),
    f"{UBUNTU}/t/texlive-base/texlive-base_2026.20260711-2_all.deb": (
        "fc9d7cfccac279e32eab67b1e05b82d7abae5ce9d6a1cbb5a41f51e49614b4e7"
    ),
    f"{UBUNTU}/t/texlive-base/texlive-latex-base_2026.20260711-2_all.deb": (
        "08d4c14bcb4f66349078d19b62fc05b290ee391bd8410e70a64d193f69c9aeb1"
    ),
    f"{UBUNTU}/t/texlive-base/texlive-latex-recommended_2026.20260711-2_all.deb": (
        "090a1c5b444ed62d599f4a6624ff061f08044ff15044ba9c015d0283eb70987b"
    ),
    f"{UBUNTU}/t/texlive-extra/texlive-latex-extra_2026.20260711-2_all.deb": (
        "f5e69cf672ebf647a6ffc4fb7b92d5ccc1126a6b238ffc7644fd1ae4b71abd15"
    ),
    f"{UBUNTU}/t/texlive-extra/texlive-fonts-extra_2026.20260711-2_all.deb": (
        "ac16b3b9b26432a0d03c4e3b27460f8888be86b87f837db5e566bde936506423"
    ),
    f"{UBUNTU}/t/texlive-base/texlive-fonts-recommended-doc_2026.20260711-2_all.deb": (
        "0de6de8f03362641ecf9ad493a8c89f2b85e89593331cec4c76976f02cb5ed9d"
    ),
    f"{UBUNTU}/l/lmodern/lmodern_2.005-2_all.deb": (
        "4adc2eb39ecd9b4e073470c3b33f234f4608bed18e5a1ffdbc1e0a872b0d3dd7"
    ),
    f"{UBUNTU}/t/tex-gyre/tex-gyre_20180621-8_all.deb": (
        "17533c29b538580e9fb3c856efe6ef39471ada3c8e41b71ab780a0bdbcb15238"
    ),
    f"{UBUNTU}/c/cm-super/cm-super-minimal_0.3.4-17build1_all.deb": (
        "22d6032b2374015e6c2a1c32f5a22203c12e1dfd08a2442f0db7223e3ab84d72"
    ),
}
# Most of what's in the packages: manuals, and typefaces in the formats of other programs.
NOT_NEEDED = ("/doc/", "/man/", "/source/", "/fonts/opentype/", "/fonts/truetype/", "/fonts/afm/")
LICENCES = {
    "usr/share/doc/lmodern/copyright": "latin-modern.txt",
    "usr/share/doc/tex-gyre/copyright": "tex-gyre.txt",
    "usr/share/doc/cm-super-minimal/copyright": "cm-super.txt",
    "usr/share/doc/texlive-doc/fonts/amsfonts/OFL.txt.gz": "open-font-licence.txt",
    "usr/share/doc/texlive-doc/fonts/charter/readme.charter": "charter.txt",
}
# For pdfTeX, and for the two libraries that come with the compiler.
SYSTEM_LICENCES = {
    "/usr/share/common-licenses/GPL-2": "gpl-2.txt",
    "/usr/share/common-licenses/GPL-3": "gpl-3.txt",
}
# Which file each font is in.
MAPS = (
    "texlive/texmf-dist/fonts/map/dvips/ebgaramond/EBGaramond.map",
    "texlive/texmf-dist/fonts/map/dvips/fira/fira.map",
    "texlive/texmf-dist/fonts/map/dvips/inter/Inter.map",
    "texlive/texmf-dist/fonts/map/dvips/libertinus-type1/libertinus.map",
    "texlive/texmf-dist/fonts/map/dvips/plex/plex.map",
    "texlive/texmf-dist/fonts/map/dvips/sourcesans/SourceSansThree.map",
    "texlive/texmf-dist/fonts/map/dvips/sourceserif/SourceSerifFour.map",
    "texlive/texmf-dist/fonts/map/dvips/xcharter/XCharter.map",
    "texmf/fonts/map/dvips/lm/lm.map",
    "texmf/fonts/map/dvips/tex-gyre/qpl.map",
)
LIBRARIES = ("libpng16.so.16", "libz.so.1", "libstdc++.so.6", "libgcc_s.so.1")
# Which folder each kind of file goes to. The rest are LaTeX's own files.
FOLDERS = {".tfm": "tfm", ".vf": "vf", ".pfb": "type1", ".enc": "enc"}
# How big things may get. A CV needs a small part of what TeX could use.
LIMITS = """\
main_memory = 3000000
font_mem_size = 3000000
font_max = 2000
hash_extra = 100000
pool_size = 4000000
string_vacancies = 50000
max_strings = 200000
buf_size = 200000
trie_size = 100000
hyph_size = 8191
nest_size = 500
max_in_open = 15
param_size = 10000
save_size = 100000
stack_size = 5000
"""
# It never makes fonts, starts other programs, or writes outside its own folder.
RULES = """\
MKTEXTFM = 0
MKTEXPK = 0
MKTEXTEX = 0
MKTEXFMT = 0
shell_escape = f
openin_any = a
openout_any = p
"""
SMALL = f"""\
% Made by careerpilot/scripts/tex_folder.py. $TEXDIR is this folder.
TEXINPUTS = .;$TEXDIR/inputs
TEXFORMATS = $TEXDIR
TFMFONTS = $TEXDIR/tfm
VFFONTS = $TEXDIR/vf
T1FONTS = $TEXDIR/type1
ENCFONTS = $TEXDIR/enc
TEXFONTMAPS = $TEXDIR
PKFONTS = .
{RULES}{LIMITS}"""
LARGE = f"""\
TEXMF = {{$TEXDIR/usr/share/texlive/texmf-dist,$TEXDIR/usr/share/texmf}}
TEXINPUTS = .;$TEXMF/tex/latex//;$TEXMF/tex/generic//;$TEXMF/tex//
TEXFORMATS = $TEXMFCNF
TFMFONTS = $TEXMF/fonts/tfm//
VFFONTS = $TEXMF/fonts/vf//
T1FONTS = $TEXMF/fonts/type1//
ENCFONTS = $TEXMF/fonts/enc//
TEXFONTMAPS = $TEXMFCNF
PKFONTS = .
{RULES}{LIMITS.replace("font_mem_size = 3", "font_mem_size = 8")}"""
# The bold small capitals to go with Latin Modern. Ubuntu's package has them, but no map.
BOLD_SMALL_CAPS = 'ecxc1000 SFXC1000 " T1Encoding ReEncodeFont " <cm-super-t1.enc <sfxc1000.pfb'


def main() -> None:
    work = Path(sys.argv[1])
    large, build = work / "large", work / "build"
    for folder in (large, build):
        folder.mkdir(parents=True, exist_ok=True)
    for address, digest in SOURCES.items():
        _unpack(_fetch(address, digest, work), large)
    env = {
        "TEXMFCNF": str(build),
        "TEXDIR": str(large),
        "LD_LIBRARY_PATH": str(large / "lib"),
        "PATH": "/usr/bin",
    }
    program = [str(large / "bin" / "pdftex"), "-interaction=nonstopmode", "-halt-on-error"]
    maps = _maps(large)
    (build / "texmf.cnf").write_text(LARGE)
    (build / "pdftex.map").write_text("\n".join(maps))
    # Nothing is cut in two at the end of a line, so one language will do.
    (build / "language.dat").write_text("english hyphen.tex\n")
    _run([*program, "-ini", "-etex", "-jobname=pdflatex", "*pdflatex.ini"], build, env)

    with ThreadPoolExecutor() as pool:
        used = set().union(*pool.map(lambda name: _files_of(name, program, build, env), TYPEFACES))
    folder = engine.FOLDER
    shutil.rmtree(folder, ignore_errors=True)
    for name in ("bin", "lib", "inputs", *FOLDERS.values()):
        (folder / name).mkdir(parents=True)
    for file in sorted(used):
        shutil.copyfile(file, folder / FOLDERS.get(file.suffix, "inputs") / file.name)
    shutil.copy(large / "bin" / "pdftex", folder / "bin")
    for name in LIBRARIES:
        shutil.copyfile((large / "lib" / name).resolve(), folder / "lib" / name)
        _run(["/usr/bin/strip", "--strip-unneeded", name], folder / "lib", {})
    _write_lines(folder / "pdftex.map", _maps_of(maps, folder))
    (folder / "texmf.cnf").write_text(SMALL)

    (build / "careerpilot.ini").write_text(f"{HEAD}\\dump\n")
    _run([*program, "-ini", "-jobname=careerpilot", "&pdflatex", "careerpilot.ini"], build, env)
    # The .ini isn't read again. It says what the .fmt was made from.
    for name in ("careerpilot.fmt", "careerpilot.ini"):
        shutil.copyfile(build / name, folder / name)
    _copy_licences(folder / "licences", large, work)
    size = sum(file.stat().st_size for file in folder.rglob("*") if file.is_file())
    print(f"{len(used)} files and the program, {size / 1e6:.1f} MB in {folder}")


def _fetch(address: str, digest: str, work: Path) -> Path:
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


def _unpack(package: Path, into: Path) -> None:
    done = into / f".{package.name}"
    if done.exists():
        return
    print("Unpacking", package.name)
    with _archive(package) as files:
        for file in files:
            wanted = not any(part in file.name for part in NOT_NEEDED)
            outside = file.issym() and file.linkname.startswith("/")
            if file.name.removeprefix("./") in LICENCES or (wanted and not outside):
                files.extract(file, into, filter="tar")
    done.touch()


def _archive(package: Path, conda_part: str = "pkg-") -> tarfile.TarFile:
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


def _maps(large: Path) -> list[str]:
    lines = [BOLD_SMALL_CAPS]
    for name in MAPS:
        text = (large / "usr" / "share" / name).read_text(encoding="latin-1")
        lines += [line.strip() for line in text.splitlines() if ".pfb" in line]
    # pdfTeX complains when a font is named twice.
    return list({line.split()[0]: line for line in lines}.values())


def _maps_of(maps: list[str], folder: Path) -> Iterator[str]:
    """The lines for the fonts we keep."""
    for line in sorted(maps):
        file = re.search(r"([^\s<\[]+\.pfb)", line)
        metrics = folder / "tfm" / f"{line.split()[0]}.tfm"
        if file and metrics.exists() and (folder / "type1" / file[1]).exists():
            yield line


def _files_of(
    name: TypefaceName, program: list[str], build: Path, env: dict[str, str]
) -> set[Path]:
    """Every file that's opened for a typeface, at any size we may set it in."""
    face = TYPEFACES[name]
    folder = build / name
    folder.mkdir(exist_ok=True)
    design = replace(STYLES["classic"], typeface=name)
    small_caps = r"\textsc{Aa}" if face.small_caps else ""
    letters = [
        rf"{{\fontsize{{{half / 2}}}{{{half / 2}}}\selectfont a\textbullet\textit{{a}}"
        rf"\textbf{{a{small_caps}\textls{{A}}}}}}"
        for half in range(12, 70)
    ]
    signs = latex(" ".join(EVERY_SIGN))
    body = [*letters, signs, rf"\textit{{{signs}}}", rf"\textbf{{{signs}}}", r"\cvdot{2pt}"]
    text = "\n".join([HEAD, preamble(design), r"\begin{document}", *body, r"\end{document}"])
    (folder / "all.tex").write_text(text, encoding="utf-8")
    _run([*program, "-recorder", "-fmt=pdflatex", "all.tex"], folder, env)
    opened = (folder / "all.fls").read_text().splitlines()
    files = {Path(line.removeprefix("INPUT ")) for line in opened if line.startswith("INPUT /")}
    return {file for file in files if not file.is_relative_to(build)}


def _run(command: list[str], folder: Path, env: dict[str, str]) -> None:
    done = subprocess.run(  # noqa: S603
        command, cwd=folder, env=env, capture_output=True, check=False
    )
    said = done.stdout.decode("latin-1")
    if done.returncode or "Missing character" in said:
        raise SystemExit(f"{' '.join(command)}\n{said[-3000:]}")


def _write_lines(file: Path, lines: Iterator[str]) -> None:
    file.write_text("".join(f"{line}\n" for line in lines), encoding="latin-1")


def _copy_licences(folder: Path, large: Path, work: Path) -> None:
    """The texts behind README.md. Who made a typeface stands in its own files."""
    folder.mkdir()
    for name, called in LICENCES.items():
        text = (large / name).read_bytes()
        (folder / called).write_bytes(gzip.decompress(text) if name.endswith(".gz") else text)
    for name, called in SYSTEM_LICENCES.items():
        shutil.copyfile(name, folder / called)
    for package in work.glob("*.conda"):
        with _archive(package, "info-") as files:
            for file in files:
                text = files.extractfile(file) if "/licenses/" in file.name else None
                if text:
                    called = f"{package.name.split('-')[0]}.txt"
                    (folder / called).write_bytes(text.read())


if __name__ == "__main__":
    os.umask(0o022)
    main()
