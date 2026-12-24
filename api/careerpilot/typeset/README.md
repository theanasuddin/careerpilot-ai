# How CVs and letters get set

`fit.py` turns someone's CV or letter into LaTeX, sets it with pdfTeX, and tries again with less space when a page can be saved. That takes 0.1 to 0.3 seconds. `word.py` makes a Word file of the same design, for the forms that want one.

- `design.py`: the five styles, the typefaces, and everything someone can change.
- `paper.py`: what goes on paper, whatever it will look like. `points.py` ends all points the same way.
- `tex.py`, `words.py` and `styles/`: the LaTeX for it. `shared.tex` belongs to every style.
- `engine.py`, `fit.py` and `pages.py`: running pdfTeX, fitting pages, and pictures of them for the preview.
- `ink.py`: a signature, as the outlines of its ink.
- `reading.py` and `plain.py`: what software finds in the PDF, and the same words as plain text.
- `advice.py`: how many pages we'd suggest to someone.
- `example.py`: a made-up person's CV and letter, for people who don't have their own yet.
- `tex/`: pdfTeX and the 400 files our documents need.

## The folder `tex/`

Vercel's servers have no TeX, and a whole TeX Live is several gigabytes. `careerpilot/scripts/tex_folder.py` picks out what our documents use, 27 MB of it, and nobody edits the folder by hand. Make it again when a style or a typeface needs a file that isn't there, and whenever `HEAD` in `tex.py` changes, because LaTeX and the packages are preloaded in `careerpilot.fmt` (a test notices when that's forgotten):

```
cd api
uv run --with zstandard python -m careerpilot.scripts.tex_folder /tmp/tex
```

It runs on Debian or Ubuntu (x86-64), downloads 800 MB the first time, and checks each package's SHA-256. The program in the folder only runs on Linux. On other systems CareerPilot uses the `pdflatex` it finds, so install TeX Live there.

Each document gets an empty folder and 20 seconds at most. pdfTeX can't start other programs, and it can't write anywhere else.

## Where it comes from

The LaTeX packages, the typefaces and their metrics are unchanged. They come from TeX Live 2026, by way of Ubuntu's packages, whose exact addresses stand in the script. pdfTeX comes from conda-forge.

| What | Who made it | Licence |
|---|---|---|
| pdfTeX 1.40.29 | Hàn Thế Thành and others | GPL 2 or later: `licences/gpl-2.txt`, `licences/texlive.txt` |
| libpng, zlib | their authors | `licences/libpng.txt`, `licences/libzlib.txt` |
| libstdc++, libgcc | the Free Software Foundation | GPL 3 with the GCC Runtime Library Exception: `licences/gpl-3.txt` |
| LaTeX and its packages (`inputs/`) | the LaTeX Project and the authors named in each file | LaTeX Project Public License 1.3c |
| Latin Modern, TeX Gyre Pagella | B. Jackowski and J. M. Nowacki | GUST Font License: `licences/latin-modern.txt`, `licences/tex-gyre.txt` |
| Source Serif 4, Source Sans 3 | Adobe. "Source" is their trademark | SIL Open Font License 1.1: `licences/open-font-licence.txt` |
| EB Garamond | The EB Garamond Project Authors | SIL Open Font License 1.1 |
| Libertinus Serif | The Libertinus Project Authors | SIL Open Font License 1.1 |
| Inter | Rasmus Andersson | SIL Open Font License 1.1 |
| IBM Plex Sans | IBM Corp. | SIL Open Font License 1.1 |
| Fira Sans | The Mozilla Foundation, Telefonica S.A., bBox Type and Carrois Corporate | SIL Open Font License 1.1 |
| XCharter | Michael Sharpe, from Bitstream Charter | Bitstream's own: `licences/charter.txt`. BITSTREAM CHARTER is a registered trademark of Bitstream Inc. |
| CM-Super (bold small capitals for Latin Modern) | Vladimir Volovich | GPL with an exception for documents: `licences/cm-super.txt` |

The sources of the programs: pdfTeX comes from [TeX Live's source of 1 March 2026](https://ftp.math.utah.edu/pub/tex/historic/systems/texlive/2026/texlive-20260301-source.tar.xz), built with conda-forge's [recipe](https://github.com/conda-forge/texlive-core-feedstock), and the two libraries of the compiler belong to [GCC 16.2](https://gcc.gnu.org/releases.html). The complete packages and typefaces are on [CTAN](https://ctan.org/).
