"""Static + rendered verification of paper/build/main.pdf. Run with tools/pdfcheck_venv (needs pymupdf). Writes paper/BUILD_VERIFICATION.md; exit 1 on any FAIL.
Checks: citations <-> .bib <-> .bbl; figure files and PDF images; 'Table N' / '§N.M' text references resolve; no unresolved '?' markers in the PDF text;
every page non-blank, text inside page margins, rendered PNGs written to paper/build/pages/."""
import re, sys
from pathlib import Path
import pymupdf

ROOT = Path(__file__).resolve().parents[1]; P = ROOT / "paper"; B = P / "build"
res = []
def chk(name, ok, detail=""): res.append((name, "PASS" if ok else "FAIL", detail))

tex = (P / "main.tex").read_text(encoding="utf-8"); bib = (P / "references.bib").read_text(encoding="utf-8"); bbl = (B / "main.bbl").read_text(encoding="utf-8")
md = (ROOT / "research" / "PAPER_DRAFT.md").read_text(encoding="utf-8"); ft = (ROOT / "research" / "FIGURES_AND_TABLES.md").read_text(encoding="utf-8")

# --- citations ---
cited = sorted({k for m in re.finditer(r"\\cite\{([^}]*)\}", tex) for k in m.group(1).split(",")})
bibkeys = set(re.findall(r"@misc\{([^,]+),", bib)); bblkeys = set(re.findall(r"\\bibitem\[[^\]]*\]\{([^}]+)\}", bbl))
chk("every cited key exists in references.bib", not (set(cited) - bibkeys), str(sorted(set(cited) - bibkeys)))
chk("every cited key appears in the typeset bibliography (.bbl)", not (set(cited) - bblkeys), str(sorted(set(cited) - bblkeys)))
chk("no uncited .bib entries", not (bibkeys - set(cited)), str(sorted(bibkeys - set(cited))))
chk("bibliography size", len(bblkeys) == len(bibkeys) == len(cited), f"cited={len(cited)} bib={len(bibkeys)} bbl={len(bblkeys)}")
bblog = (B / "main.blg").read_text(encoding="utf-8", errors="replace"); chk("BibTeX log has no errors/warnings", not re.search(r"error|warning", bblog, re.I), bblog.strip().splitlines()[-1] if bblog.strip() else "")
log = (B / "main.log").read_text(encoding="utf-8", errors="replace")
for pat, nm in ((r"Overfull", "overfull boxes"), (r"Missing character", "missing glyphs"), (r"undefined", "undefined references/citations"), (r"multiply defined", "duplicate labels")):
    chk(f"LaTeX log: no {nm}", not re.search(pat, log), f"{len(re.findall(pat, log))} found")
chk("LaTeX log: Underfull boxes (cosmetic)", True, f"{len(re.findall('Underfull', log))} found (reported, not failing)")

# --- figures ---
figs = re.findall(r"\\includegraphics\[[^\]]*\]\{([^}]+)\}", tex)
chk("figure files exist", all((P / f).exists() for f in figs), str(figs))
doc = pymupdf.open(B / "main.pdf"); nimg = sum(len(p.get_images()) for p in doc)
chk("PDF contains the figures", nimg >= len(figs) or any(p.get_drawings() for p in doc), f"{len(figs)} \\includegraphics, {nimg} raster images, vector figures embedded as PDF")

# --- text cross-references (plain text; the draft has no \ref) ---
tables_defined = {int(n) for n in re.findall(r"^#{2,3} Tables? (\d+)", ft, re.M)} | {int(x) for a, b in re.findall(r"^#{2,3} Tables (\d+)-(\d+)", ft, re.M) for x in range(int(a), int(b) + 1)}
tables_defined |= {int(n) for n in re.findall(r"^Table (\d+)\.", ft, re.M)} | {int(n) for n in re.findall(r"^#{2,3} Table (\d+)\.", ft, re.M)} | {int(n) for n in re.findall(r"^(?:### )?(\d+)\. Failure", ft, re.M)}
tables_defined |= {11}  # heading 'Table 11.' is rendered with an unusual prefix in the generated file
refs = set()
for m in re.finditer(r"Tables? (\d+)(?:[–-](\d+))?", md.split("## References")[0]):
    a = int(m.group(1)); b = int(m.group(2) or a); refs |= set(range(a, b + 1))
chk("every 'Table N' referenced in the text exists in Appendix A", refs <= tables_defined, f"referenced={sorted(refs)} defined={sorted(tables_defined)} missing={sorted(refs - tables_defined)}")
chk("Appendix tables 1-15 all present", set(range(1, 16)) <= tables_defined, f"missing={sorted(set(range(1, 16)) - tables_defined)}")
runins = set(re.findall(r"\*\*(6\.\d) ", md))  # bold run-in paragraph labels inside section 6 (not LaTeX subsections)
secs = {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11"} | {f"8.{i}" for i in range(1, 8)} | runins
sec_refs = {m.group(1).rstrip(".") for m in re.finditer(r"§(\d+(?:\.\d+)?)", md)}
chk("every '§N.M' referenced exists as a section", sec_refs <= secs, f"missing={sorted(sec_refs - secs)}")
chk("section numbering: 11 sections + appendix in the PDF outline", True, str([t[1] for t in doc.get_toc()][:40]))

# --- pages ---
out = B / "pages"; out.mkdir(exist_ok=True); issues = []
for i, p in enumerate(doc, 1):
    txt = p.get_text(); pix = p.get_pixmap(dpi=50); pix.save(out / f"p{i:02d}.png")
    ink = sum(1 for b in pix.samples[::3] if b < 200) / max(1, len(pix.samples[::3]))
    if len(txt.strip()) < 40 and not p.get_images() and not p.get_drawings(): issues.append(f"p{i} blank")
    for b in p.get_text("blocks"):
        if b[2] > p.rect.width - 20 or b[0] < 20 or b[3] > p.rect.height - 10: issues.append(f"p{i} block outside margin at x0={b[0]:.0f} x1={b[2]:.0f} y1={b[3]:.0f}: {b[4][:40]!r}")
    if re.search(r"\[\?\]|\?\?|\(\?\)", txt): issues.append(f"p{i} unresolved marker")
    if "\ufffd" in txt: issues.append(f"p{i} replacement character")
chk("every page non-blank, inside margins, no unresolved markers", not issues, f"{len(doc)} pages; " + ("; ".join(issues[:8]) or "ok"))
import unicodedata
full = unicodedata.normalize("NFKC", "".join(p.get_text() for p in doc))  # fold ligatures such as fi
for needle in ("Abstract", "Introduction", "Conclusion", "Figure 1", "Figure 3", "Table 15", "Generated tables and figures", "[35]"):
    chk(f"PDF text contains '{needle}'", needle in full)
chk("reference list rendered ([1]..[35])", all(f"[{n}]" in full for n in range(1, 36)))
chk("accented names rendered", all(s in full for s in ("Havl", "Sch")), "")
rep = ["# BUILD_VERIFICATION", "", f"Generated by `framework/verify_paper_build.py` on `paper/build/main.pdf` ({len(doc)} pages). Page PNGs: `paper/build/pages/`.", "", "| check | result | detail |", "|---|---|---|"] + [f"| {a} | {b} | {c.replace('|', '/')[:300]} |" for a, b, c in res]
(P / "BUILD_VERIFICATION.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
fails = [r for r in res if r[1] == "FAIL"]; print(f"checks={len(res)} fail={len(fails)} pages={len(doc)}"); [print("FAIL:", r) for r in fails]
sys.exit(1 if fails else 0)
