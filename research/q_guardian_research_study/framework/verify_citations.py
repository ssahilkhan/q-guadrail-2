"""Independent metadata re-verification of citations against the arXiv API and Crossref (no summariser in the loop).
Scope: (1) the 35 references of research/PAPER_DRAFT.md, (2) every arXiv/DOI row in research/LITERATURE_REVIEW_DRAFT.md tables. Quantitative claims of the paper are
checked against the arXiv abstract text. Raw API responses are kept in research/citation_cache/. Writes research/CITATION_REVERIFICATION.md.
Only public identifiers (arXiv ids, DOIs) are sent; a generic User-Agent is used. Usage: python -I verify_citations.py"""
import difflib, json, re, sys, time, unicodedata, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]; RES = ROOT / "research"; CACHE = RES / "citation_cache"; CACHE.mkdir(exist_ok=True)
UA = {"User-Agent": "citation-check/1.0"}
NS = {"a": "http://www.w3.org/2005/Atom", "ax": "http://arxiv.org/schemas/atom"}


def get(url, tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r: return r.read().decode("utf-8", "replace")
        except Exception as e:
            err = str(e); time.sleep(3 * (k + 1))
    return "ERROR: " + err


def norm(s): return re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()).strip()
def surname(s): return norm(s.split(",")[0].split()[-1] if "," not in s else s.split(",")[0])


# ---------- parse sources ----------
paper = (RES / "PAPER_DRAFT.md").read_text(encoding="utf-8"); refsec = paper.split("## References", 1)[1].split("\n---", 1)[0]
P = []
for ln in refsec.splitlines():
    m = re.match(r"^\[([A-Z][A-Za-z]+\d{4}[a-z]?)\]\s+(.*)$", ln.strip())
    if not m: continue
    rest = m.group(2); t = re.search(r"\*([^*]+)\*", rest); au = rest[:t.start()].strip() if t else ""
    P.append(dict(src="paper", id=m.group(1), title=(t.group(1).strip() if t else ""), first=surname(au) if au else "", year=(re.search(r"\b(19|20)\d{2}\b", rest) or [None])[0],
                  arxiv=(re.search(r"arXiv:(\d{4}\.\d{4,5}|\d{7})", rest) or [None, None])[1], doi=(re.search(r"doi:\s*(10\.[^\s,;)]+)", rest) or [None, None])[1]))
L = []
for ln in (RES / "LITERATURE_REVIEW_DRAFT.md").read_text(encoding="utf-8").splitlines():
    c = [x.strip() for x in ln.strip().strip("|").split("|")]
    if not ln.startswith("|") or len(c) < 3 or not re.match(r"^[A-Z]\d+$", c[0]): continue
    cit, url = c[1], c[2]; t = re.search(r"\*([^*]+)\*", cit); ym = re.search(r"\((\d{4})", cit)
    ax = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5}|[a-z\-]+/\d{7})", url); dm = re.search(r"(10\.\d{4,9}/[^\s)\]|,;]+)", url)
    L.append(dict(src="litrev", id=c[0], title=(t.group(1).strip() if t else ""), first=surname(cit.split(".")[0] if "," in cit else cit), year=ym.group(1) if ym else None, arxiv=ax.group(1) if ax else None,
                  doi=(dm.group(1).rstrip(".") if dm and not (ax and "arXiv" in dm.group(1)) else None), tag=re.findall(r"\[(F|S)\]", cit)))
ALL = P + L
ids = sorted({e["arxiv"] for e in ALL if e["arxiv"]})
print(f"paper refs={len(P)} litrev rows={len(L)} unique arXiv ids={len(ids)} dois={len({e['doi'] for e in ALL if e['doi']})}")

# ---------- arXiv (batched) ----------
AX = {}
for k in range(0, len(ids), 40):
    batch = ids[k:k + 40]; url = "https://export.arxiv.org/api/query?max_results=100&id_list=" + ",".join(batch); xml = get(url)
    (CACHE / f"arxiv_batch_{k // 40:02d}.xml").write_text(xml, encoding="utf-8")
    if xml.startswith("ERROR"): print("arXiv error", xml[:120]); continue
    for e in ET.fromstring(xml).findall("a:entry", NS):
        eid = re.sub(r"v\d+$", "", e.find("a:id", NS).text.split("/abs/")[-1]); title = " ".join(e.find("a:title", NS).text.split())
        if title.lower() == "error": continue
        AX[eid] = dict(title=title, authors=[a.find("a:name", NS).text for a in e.findall("a:author", NS)], published=e.find("a:published", NS).text[:10], updated=e.find("a:updated", NS).text[:10],
                       summary=" ".join(e.find("a:summary", NS).text.split()), journal=(e.find("ax:journal_ref", NS).text if e.find("ax:journal_ref", NS) is not None else ""),
                       comment=(e.find("ax:comment", NS).text if e.find("ax:comment", NS) is not None else ""))
    time.sleep(3)
# ---------- Crossref ----------
CR = {}
for d in sorted({e["doi"] for e in ALL if e["doi"]}):
    txt = get("https://api.crossref.org/works/" + urllib.parse.quote(d)); (CACHE / ("crossref_" + re.sub(r"[^A-Za-z0-9]+", "_", d) + ".json")).write_text(txt, encoding="utf-8")
    if txt.startswith("ERROR") or not txt.lstrip().startswith("{"): CR[d] = None; continue
    m = json.loads(txt)["message"]; CR[d] = dict(title=" ".join(m.get("title", [""])), container=" ".join(m.get("container-title", [""])), year=str((m.get("issued", {}).get("date-parts") or [[None]])[0][0]),
                                                  first=norm((m.get("author") or [{}])[0].get("family", "")), volume=m.get("volume", ""), page=m.get("page", ""))
    time.sleep(0.3)


def tmatch(a, b):
    a, b = norm(a), norm(b)
    if not a or not b: return None
    return a in b or b in a or difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


rows, problems = [], []
for e in ALL:
    st, notes, how = "OK", [], []
    if e["arxiv"]:
        r = AX.get(e["arxiv"]); how.append(f"arXiv:{e['arxiv']}")
        if not r: st = "NOT FOUND"; notes.append("arXiv id did not resolve")
        else:
            if tmatch(e["title"], r["title"]) is False: st = "CHECK"; notes.append(f"title differs: '{r['title'][:70]}'")
            if e["first"] and e["first"] not in norm(r["authors"][0]): st = "CHECK"; notes.append(f"first author on arXiv: {r['authors'][0]}")
            if e["year"] and e["year"] != r["published"][:4]: notes.append(f"year {e['year']} vs arXiv v1 {r['published'][:4]}"); st = "CHECK" if abs(int(e['year']) - int(r['published'][:4])) > 1 else st
            if re.search(r"withdraw", r["summary"] + " " + r["comment"], re.I): st = "WITHDRAWN"; notes.append("arXiv page marks the paper withdrawn")
    if e["doi"]:
        r = CR.get(e["doi"]); how.append(f"doi:{e['doi']}")
        if not r: st = "NOT FOUND" if st == "OK" else st; notes.append("Crossref did not resolve")
        else:
            if tmatch(e["title"], r["title"]) is False: st = "CHECK"; notes.append(f"Crossref title: '{r['title'][:70]}'")
            if e["first"] and r["first"] and e["first"] != r["first"] and e["first"] not in r["first"]: st = "CHECK"; notes.append(f"Crossref first author: {r['first']}")
            if e["year"] and r["year"] != "None" and abs(int(e["year"]) - int(r["year"])) > 1: st = "CHECK"; notes.append(f"Crossref year {r['year']}")
    if not how: st = "NOT MACHINE-CHECKED"; notes.append("no arXiv id or DOI in the entry")
    rows.append((e["src"], e["id"], e["title"][:60], ", ".join(how), st, "; ".join(notes)))
    if st not in ("OK", "NOT MACHINE-CHECKED") or (st == "OK" and notes): problems.append(rows[-1])

# ---------- quantitative claims in the paper vs abstract text ----------
CL = [("Fomin2026", "2602.14161", [r"8\.0", r"16\.5"], "LODO AUC 8.0-16.5 points below CV"), ("Fomin2026", "2602.14161", [r"96\.6"], "96.6% source identification (paper says body text; abstract may not state it)"),
      ("Shire2026", "2609.15017", [r"0\.98|98"], "F1 above 0.98"), ("Li2024", "2410.22770", [r"60"], "about 60% accuracy"), ("Turgut2026", "2604.17125", [r"1\.51", r"11\.70"], "FPR 1.51% to 11.70%"),
      ("Lan2026", "2610.20907", [r"91\.8"], "escalate over 91.8%"), ("Zhou2026", "2606.14517", [r"148"], "latency up to 148x"), ("Liu2023", "2306.05499", [r"\b31\b", r"\b36\b"], "31 of 36 applications"),
      ("Nasr2025", "2510.09023", [r"\b12\b|twelve"], "12 defenses bypassed"), ("Hackett2025", "2504.11168", [r"100\s?%", r"six|\b6\b"], "six systems, up to 100% evasion"),
      ("Bowles2024", "2403.07059", [r"\b12\b", r"\b160\b"], "12 models, 160 datasets"), ("Kakavand2026", "2604.18837", [r"\b29\b"], "29 comparisons")]
claim_rows = []
for key, aid, pats, what in CL:
    r = AX.get(aid)
    if not r: claim_rows.append((key, what, "arXiv entry not retrieved", "UNCHECKED")); continue
    hit = [bool(re.search(p, r["summary"])) for p in pats]; claim_rows.append((key, what, ", ".join(f"{p}:{'found' if h else 'ABSENT'}" for p, h in zip(pats, hit)), "OK" if all(hit) else "NOT IN ABSTRACT"))
# withdrawn / unverified-section items
out = ["# CITATION_REVERIFICATION", "", "Independent re-check by `framework/verify_citations.py` (arXiv API + Crossref API; raw responses in `research/citation_cache/`). This is a metadata check (title, first author, year, DOI/arXiv resolution, withdrawn status) plus a number-in-abstract check; it does not read full texts, so claim-level support beyond the listed numbers still rests on `CITATION_VERIFICATION.md`.", "",
       f"Entries checked: paper {len(P)}, literature review {len(L)}; arXiv ids resolved {len(AX)}/{len(ids)}; DOIs resolved {sum(v is not None for v in CR.values())}/{len(CR)}.", "",
       "Status counts: " + ", ".join(f"{s}={sum(r[4] == s for r in rows)}" for s in ("OK", "CHECK", "NOT FOUND", "WITHDRAWN", "NOT MACHINE-CHECKED")), "", "## Entries needing attention", "", "| source | id | title | identifiers | status | notes |", "|---|---|---|---|---|---|"] + \
      [f"| {a} | {b} | {c.replace('|', '/')} | {d} | {e} | {f.replace('|', '/')} |" for a, b, c, d, e, f in problems] + ["", "## Quantitative claims in the paper vs arXiv abstract text", "", "| key | claim | pattern result | status |", "|---|---|---|---|"] + [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in claim_rows] + \
      ["", "## All entries", "", "| source | id | title | identifiers | status | notes |", "|---|---|---|---|---|---|"] + [f"| {a} | {b} | {c.replace('|', '/')} | {d} | {e} | {f.replace('|', '/')} |" for a, b, c, d, e, f in rows]
(RES / "CITATION_REVERIFICATION.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print("\n".join(out[:12])); print("problems:", len(problems))
