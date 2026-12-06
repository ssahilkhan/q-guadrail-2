# paper/ build notes

`main.tex`, `references.bib` and `figures/` are GENERATED from `research/PAPER_DRAFT.md` and `research/FIGURES_AND_TABLES.md` by `framework/md_to_tex.py`. Edit the Markdown, not the `.tex`.

## Toolchain (research workspace only; nothing installed elsewhere, release worktree untouched)

| item | value |
|---|---|
| compiler | Tectonic 0.17.0 (XeTeX engine, BibTeX run automatically) |
| binary | `tools\tectonic\tectonic.exe` (release `tectonic@0.17.0`, asset `tectonic-0.17.0-x86_64-pc-windows-msvc.zip`) |
| zip sha256 | `f61ce51f0b0ade1015b7de7ef368541c5424e9756ecbd0d7af97d6d48030845f` (matches the digest published by GitHub for the asset); archive kept in `tools\_download_tectonic\` |
| package cache | `tools\tectonic_cache` (set `TECTONIC_CACHE_DIR`; the first compile downloads the TeX bundle from the network, later compiles are offline-cached) |
| PDF checker | `tools\pdfcheck_venv` (own venv, PyMuPDF 2.2). The locked research env `envs\py313` was NOT modified |
| bibliography | BibTeX, `unsrtnat` + natbib (numeric) |

## Build

    # 1. regenerate sources after any Markdown edit
    envs\py313\Scripts\python.exe -I framework\md_to_tex.py
    # 2. compile (from paper\)
    $env:TECTONIC_CACHE_DIR = 'D:\Projects\Quantum\Q_Gaudrail_research\tools\tectonic_cache'
    ..\tools\tectonic\tectonic.exe -X compile main.tex --outdir build --keep-logs --keep-intermediates
    # 3. verify citations/figures/tables/cross-references/pages -> BUILD_VERIFICATION.md
    cd ..; tools\pdfcheck_venv\Scripts\python.exe framework\verify_paper_build.py
    # numbers and citations
    envs\py313\Scripts\python.exe -I framework\audit_numbers.py
    envs\py313\Scripts\python.exe -I framework\verify_citations.py

Output: `paper\build\main.pdf` (25 pages at the last build). Expected harmless console notice: `Fontconfig error: Cannot load default config file` (no fontconfig on Windows). Two cosmetic underfull-heading warnings remain.

## Before submission

Set `\draftfalse` in the preamble (hides status banners), fill the author block, convert `@misc` entries in `references.bib` to proper types (volume/pages), place figures next to §8.3/§8.4 (currently in Appendix A), and remove "PENDING" wording only after verified E7 results are in. `build/` is a derived directory and may be deleted and regenerated.
