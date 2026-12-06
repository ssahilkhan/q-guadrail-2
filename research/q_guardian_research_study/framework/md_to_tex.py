"""Deterministic Markdown -> LaTeX conversion of research/PAPER_DRAFT.md (+ generated tables/figures from research/FIGURES_AND_TABLES.md as Appendix A).
Writes paper/main.tex, paper/references.bib, paper/figures/*.pdf, paper/CONVERSION_REPORT.md. Regenerate after any edit of the Markdown sources.
Usage: python -I md_to_tex.py
No LaTeX compiler is required to run this; the output has NOT been compiled unless CONVERSION_REPORT.md says so."""
import re, shutil, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]; RES = ROOT / "research"; OUT = ROOT / "paper"
warnings, unmapped = [], set()

SYM = {"≤": r"\ensuremath{\leq}", "≥": r"\ensuremath{\geq}", "≈": r"\ensuremath{\approx}", "−": r"\ensuremath{-}", "–": "--", "—": "---", "×": r"\ensuremath{\times}", "±": r"\ensuremath{\pm}",
       "→": r"\ensuremath{\rightarrow}", "←": r"\ensuremath{\leftarrow}", "≠": r"\ensuremath{\neq}", "∈": r"\ensuremath{\in}", "²": r"\ensuremath{^2}", "³": r"\ensuremath{^3}", "γ": r"\ensuremath{\gamma}",
       "ρ": r"\ensuremath{\rho}", "ψ": r"\ensuremath{\psi}", "⟨": r"\ensuremath{\langle}", "⟩": r"\ensuremath{\rangle}", "′": r"\ensuremath{'}", "°": r"\ensuremath{^\circ}", "…": r"\ldots{}",
       "‑": "-", "\u00a0": "~", "‘": "`", "’": "'", "“": "``", "”": "''", "§": r"\S{}", "Δ": r"\ensuremath{\Delta}", "τ": r"\ensuremath{\tau}", "σ": r"\ensuremath{\sigma}", "μ": r"\ensuremath{\mu}",
       "·": r"\ensuremath{\cdot}", "×": r"\ensuremath{\times}", "∼": r"\ensuremath{\sim}", "≥": r"\ensuremath{\geq}", "↔": r"\ensuremath{\leftrightarrow}", "✓": r"\ensuremath{\checkmark}"}
ACC = {"\u0301": "'", "\u0300": "`", "\u0308": '"', "\u0302": "^", "\u0303": "~", "\u0307": "."}
ESC = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "$": r"\$", "<": r"\textless{}", ">": r"\textgreater{}"}
CITE = re.compile(r"\[([A-Z][A-Za-z]+\d{4}[a-z]?(?:,\s*[A-Z][A-Za-z]+\d{4}[a-z]?)*)\]")


def uni(ch):
    if ch in SYM: return SYM[ch]
    d = unicodedata.normalize("NFD", ch)
    if len(d) == 2 and d[1] in ACC: return "\\" + ACC[d[1]] + "{" + d[0] + "}"
    if len(d) == 2 and d[1] == "\u030c": return "\\v{" + d[0] + "}"
    if len(d) == 2 and d[1] == "\u0327": return "\\c{" + d[0] + "}"
    unmapped.add(ch); return "?"


def inline(s, code_break=True):
    ph = []
    def keep(x): ph.append(x); return f"\x00{len(ph) - 1}\x00"
    s = re.sub(r"`([^`]+)`", lambda m: keep(r"\texttt{" + "".join(ESC.get(c, c) if ord(c) < 128 else uni(c) for c in re.sub(r"([/_.\-])", "\\1\x01", m.group(1))).replace("\x01", r"\allowbreak{}") + "}"), s)
    s = re.sub(r"(?<!\\)\$([^$\n]+?)\$", lambda m: keep("$" + m.group(1) + "$"), s)
    s = CITE.sub(lambda m: keep(r"\cite{" + re.sub(r"\s+", "", m.group(1)) + "}"), s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", lambda m: keep(r"\href{" + m.group(2) + "}{" + inline(m.group(1)) + "}"), s)
    s = "".join(ESC.get(c, c) for c in s)
    s = re.sub(r"\*\*(.+?)\*\*", lambda m: keep(r"\textbf{" + m.group(1) + "}"), s)
    s = re.sub(r"(?<![*\w])\*(?![\s*])(.+?)(?<![\s*])\*(?![*\w])", lambda m: keep(r"\emph{" + m.group(1) + "}"), s)
    s = re.sub(r'"([^"]*)"', r"``\1''", s)
    for _ in range(4):  # restore placeholders (they may nest: bold/emph around other placeholders)
        s = re.sub(r"\x00(\d+)\x00", lambda m: ph[int(m.group(1))], s)
    return "".join(c if ord(c) < 128 else uni(c) for c in s)  # map Unicode last so text inside bold/emph is covered (math/code placeholders are ASCII or already mapped)


def split_row(line): return [c.strip() for c in line.strip().strip("|").split("|")]


def table(lines, appendix):
    hdr = split_row(lines[0]); rows = [split_row(l) for l in lines[2:]]; n = len(hdr)
    size = r"\scriptsize" if (appendix and n >= 5) else (r"\footnotesize" if n >= 4 else r"\small")
    spec = "l" + "".join(r">{\raggedright\arraybackslash}X" for _ in range(n - 1)) if n > 1 else "X"
    o = [r"\begingroup" + size + r"\setlength{\tabcolsep}{3pt}", r"\begin{xltabular}{\linewidth}{" + spec + "}", r"\toprule", " & ".join(r"\textbf{" + inline(h) + "}" for h in hdr) + r" \\", r"\midrule", r"\endhead", r"\bottomrule", r"\endfoot"]
    for r in rows:
        r = (r + [""] * n)[:n]; o.append(" & ".join(inline(c) for c in r) + r" \\")
    return o + [r"\end{xltabular}", r"\endgroup", r"\medskip"]


def convert(md, appendix=False, heading_base=0):
    """returns (tex_lines, meta) ; meta has title/abstract handling for the main paper"""
    out, L, i = [], md.splitlines(), 0
    sec, sub = 0, 0; title = None; para = []; in_abs = False
    def flush():
        nonlocal para
        if para:
            txt = " ".join(p.strip() for p in para)
            if not (txt.startswith("*Figure ") and out and out[-1].startswith(r"\end{figure}")): out.append(inline(txt) + "\n")
            para = []
    while i < len(L):
        ln = L[i]
        if not ln.strip(): flush(); i += 1; continue
        if ln.strip() == "---": flush(); i += 1; continue
        m = re.match(r"^(#{1,3})\s+(.*)$", ln)
        if m:
            flush(); lvl, txt = len(m.group(1)), m.group(2).strip()
            if in_abs: out.append(r"\end{abstract}"); in_abs = False
            if lvl == 1:
                if not appendix: title = txt
                i += 1; continue
            if not appendix:
                if re.match(r"(Claim.evidence map|References)\b", txt): break  # working notes / references handled separately
                if txt.startswith("Abstract"): out.append(r"\begin{abstract}"); in_abs = True; i += 1; continue
                mm = re.match(r"^(\d+)\.\s+(.*)$", txt) if lvl == 2 else re.match(r"^(\d+)\.(\d+)\s+(.*)$", txt)
                if lvl == 2 and mm:
                    sec += 1; sub = 0
                    if int(mm.group(1)) != sec: warnings.append(f"section numbering mismatch: '{txt}' vs auto {sec}")
                    out.append(r"\section{" + inline(mm.group(2)) + "}")
                elif lvl == 3 and mm:
                    sub += 1
                    if (int(mm.group(1)), int(mm.group(2))) != (sec, sub): warnings.append(f"subsection numbering mismatch: '{txt}' vs auto {sec}.{sub}")
                    out.append(r"\subsection{" + inline(mm.group(3)) + "}")
                else: out.append((r"\section*{" if lvl == 2 else r"\subsection*{") + inline(txt) + "}"); warnings.append(f"unnumbered heading kept: {txt}")
            else: out.append((r"\subsection*{" if lvl == 2 else r"\subsubsection*{") + inline(txt) + "}")
            i += 1; continue
        if ln.lstrip().startswith("|"):
            flush(); j = i
            while j < len(L) and L[j].lstrip().startswith("|"): j += 1
            out += table(L[i:j], appendix); i = j; continue
        im = re.match(r"^!\[(.*?)\]\((.*?)\)\s*$", ln)
        if im:
            flush(); cap = im.group(1); src = Path(im.group(2)).with_suffix(".pdf").name
            out += [r"\begin{figure}[htbp]", r"\centering", r"\includegraphics[width=\linewidth]{figures/" + src + "}", r"\caption{" + inline(re.sub(r"^Figure \d+\.\s*", "", cap)) + "}", r"\end{figure}"]; i += 1; continue
        lm = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", ln)
        if lm and not ln.startswith("**"):
            flush(); ordered = lm.group(2)[0].isdigit(); items = []
            while i < len(L) and (re.match(r"^\s*([-*]|\d+\.)\s+", L[i]) or (L[i].startswith("  ") and L[i].strip() and items)):
                if re.match(r"^\s*([-*]|\d+\.)\s+", L[i]): items.append(re.sub(r"^\s*([-*]|\d+\.)\s+", "", L[i]))
                else: items[-1] += " " + L[i].strip()
                i += 1
            env = "enumerate" if ordered else "itemize"
            out += [r"\begin{" + env + r"}[nosep]"] + [r"\item " + inline(t) for t in items] + [r"\end{" + env + "}"]; continue
        if not appendix and not in_abs and (ln.startswith("*Working title.") or ln.startswith("**Evidence labels used")):
            flush(); out.append(r"\draftnote{" + inline(ln.strip()) + "}"); i += 1; continue
        if ln.startswith("**Keywords:**"):
            flush()
            if in_abs: out.append(r"\end{abstract}"); in_abs = False
            out.append(r"\noindent" + inline(ln.strip()) + "\n"); i += 1; continue
        para.append(ln); i += 1
    flush()
    if in_abs: out.append(r"\end{abstract}")
    return out, title


# ---------------- bibliography ----------------
def bib_from_refs(md):
    sec = md.split("## References", 1)[1].split("\n---", 1)[0] if "## References" in md else ""
    entries, keys = [], []
    for ln in sec.splitlines():
        m = re.match(r"^\[([A-Z][A-Za-z]+\d{4}[a-z]?)\]\s+(.*)$", ln.strip())
        if not m: continue
        key, rest = m.group(1), m.group(2); keys.append(key)
        rest = re.sub(r"\s*\((?:[^()]*?(?:agent|\*\*self\*\*|search-record|Crossref|bibliographic)[^()]*)\)\.?\s*$", "", rest).strip()
        t = re.search(r"\*([^*]+)\*", rest); title = t.group(1).strip() if t else ""
        authors = rest[:t.start()].strip() if t else ""; venue = rest[t.end():].strip(" .") if t else rest
        au = []
        for a in re.finditer(r"([^\W\d_][^,.]*?),\s*((?:[^\W\d_]\.[-\s]*)+)", authors): au.append(f"{a.group(1).strip()}, {a.group(2).strip()}")
        author = " and ".join(au) + (" and others" if "et al" in authors else "") if au else "{" + authors + "}"
        year = re.search(r"\b(19|20)\d{2}\b", venue); doi = re.search(r"doi:\s*(10\.[^\s,;)]+)", venue); ax = re.search(r"arXiv:(\d{4}\.\d{4,5})", venue)
        f = [f"  author = {{{author}}}" if au else f"  author = {{{authors}}}", f"  title = {{{{{title.replace('…', '...')}}}}}"]
        yr = year.group(0) if year else (str(2000 + int(ax.group(1)[:2])) if ax else "")
        if yr: f.append(f"  year = {{{yr}}}")
        note = re.sub(r"doi:\s*10\.[^\s,;)]+[,;]?", "", venue); note = re.sub(r"arXiv:\d{4}\.\d{4,5}( v\d)?[,;]?", "", note).strip(" ,;.")
        if note: f.append("  note = {" + re.sub(r"([&%#_$])", r"\\\1", note.replace("`", "")) + "}")
        if doi: f.append(f"  doi = {{{doi.group(1).rstrip('.,;')}}}")
        if ax: f.append(f"  eprint = {{{ax.group(1)}}},\n  archiveprefix = {{arXiv}}")
        entries.append("".join(c if ord(c) < 128 else uni(c) for c in f"@misc{{{key},\n" + ",\n".join(f) + "\n}\n"))  # BibTeX is 8-bit: emit accents/dashes as TeX macros
    return "Text outside entries is ignored by BibTeX. AUTO-GENERATED by framework/md_to_tex.py from the Markdown reference list. All entries are misc-type with the venue in the note field; convert to proper entry types (and fill volume/pages) before submission.\n\n" + "\n".join(entries), keys


PRE = r"""\documentclass[11pt]{article}
\usepackage[T1]{fontenc}
\usepackage{iftex}
\ifPDFTeX\usepackage[utf8]{inputenc}\fi
\usepackage{lmodern}
\usepackage[margin=1in]{geometry}
\usepackage{amsmath,amssymb}
\usepackage{microtype}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{array}
\usepackage{tabularx}
\usepackage{xltabular}
\usepackage{enumitem}
\usepackage{xcolor}
\usepackage[numbers,sort&compress]{natbib}
\usepackage[hidelinks]{hyperref}
\usepackage{xurl}
\newif\ifdraft \drafttrue   % set \draftfalse to hide status banners before submission
\newcommand{\draftnote}[1]{\ifdraft\par\begingroup\small\itshape\color{gray}#1\par\endgroup\fi}
\setlength{\parskip}{0.4em}\setlength{\parindent}{0pt}
\emergencystretch=2em
"""


def main():
    md = (RES / "PAPER_DRAFT.md").read_text(encoding="utf-8"); body, title = convert(md)
    ft = (RES / "FIGURES_AND_TABLES.md").read_text(encoding="utf-8"); app, _ = convert(ft, appendix=True)
    bib, keys = bib_from_refs(md)
    cited = set(k for m in CITE.finditer(md.split("## References")[0]) for k in re.split(r",\s*", m.group(1)))
    missing = sorted(cited - set(keys)); unused = sorted(set(keys) - cited)
    if missing: warnings.append(f"cited but not in reference list: {missing}")
    if unused: warnings.append(f"in reference list but never cited: {unused}")
    OUT.mkdir(exist_ok=True); (OUT / "figures").mkdir(exist_ok=True)
    for f in (RES / "figures").glob("*.pdf"): shutil.copy2(f, OUT / "figures" / f.name)
    tex = PRE + "\n\\title{" + inline(title or "Untitled") + "}\n\\author{Anonymous authors \\\\ \\small{(author block to be completed)}}\n\\date{}\n\\begin{document}\n\\maketitle\n\n" + "\n".join(body) + \
        "\n\n\\bibliographystyle{unsrtnat}\n\\bibliography{references}\n\n\\appendix\n\\section{Generated tables and figures}\n\\label{app:tables}\n" + inline("All numbers in this appendix are generated by `framework/make_tables.py` from `runs/*/metrics.json` and the analysis CSV files in `runs/`.") + "\n\n" + "\n".join(app) + "\n\\end{document}\n"
    (OUT / "main.tex").write_text(tex, encoding="utf-8", newline="\n"); (OUT / "references.bib").write_text(bib, encoding="utf-8", newline="\n")
    # static sanity checks (not a substitute for compiling)
    b = [m.group(1) for m in re.finditer(r"\\begin\{(\w+\*?)\}", tex)]; e = [m.group(1) for m in re.finditer(r"\\end\{(\w+\*?)\}", tex)]
    if sorted(b) != sorted(e): warnings.append(f"unbalanced environments: begin={len(b)} end={len(e)}")
    depth = 0; bad = None
    for k, ch in enumerate(re.sub(r"\\[\\{}$%&#_^~]", "", tex)):
        depth += (ch == "{") - (ch == "}")
        if depth < 0: bad = k; break
    if depth != 0 or bad is not None: warnings.append(f"brace imbalance (final depth {depth})")
    if "?" in "".join(sorted(unmapped)): pass
    rep = ["# CONVERSION_REPORT", "", "Generated by `framework/md_to_tex.py`. The checks below are static; compilation and PDF checks are recorded in `BUILD_VERIFICATION.md` (Tectonic 0.17.0, see `README_BUILD.md`).", "",
           f"- main.tex: {len(tex.splitlines())} lines; references.bib: {len(keys)} entries; cited keys: {len(cited)}",
           f"- unmapped Unicode characters (rendered as `?`): {sorted(unmapped) or 'none'}", f"- environments balanced: {sorted(b) == sorted(e)}; braces balanced: {depth == 0 and bad is None}", "", "## Warnings", ""] + ([f"- {w}" for w in warnings] or ["- none"])
    (OUT / "CONVERSION_REPORT.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep))
    return 1 if (sorted(b) != sorted(e) or depth != 0 or unmapped) else 0


if __name__ == "__main__": sys.exit(main())
