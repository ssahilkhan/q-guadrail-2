import ast, json, os, re, sys, importlib
from pathlib import Path
ROOT = Path(sys.argv[1]); OUT = Path(sys.argv[2])
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:1"); os.environ.setdefault("MONGODB_DATABASE", "q_guardian_test_audit"); os.environ.setdefault("SECRET_KEY", "audit-only")
STATIC = ROOT / "src/q_guardian/ui/static"
res = {}

# 1. index.html references
html = (STATIC / "index.html").read_text(encoding="utf-8")
refs = re.findall(r'(?:src|href)="([^"]+)"', html)
local = [r for r in refs if not r.startswith(("http", "//", "#", "data:"))]
def resolve(r):
    p = r.split("?")[0].lstrip("/")
    for base in (STATIC, STATIC.parent):
        for cand in (base / p, base / p.replace("static/", "", 1)):
            if cand.is_file(): return cand
    return None
missing = [r for r in local if resolve(r) is None]
referenced = {resolve(r).relative_to(STATIC).as_posix() for r in local if resolve(r)}
all_js = {p.relative_to(STATIC).as_posix() for p in STATIC.rglob("*.js")}
res["html_refs"] = {"count": len(local), "missing_files": missing, "js_on_disk_not_referenced_by_index_html": sorted(all_js - referenced)}

# 2. view registration / who loads unreferenced js
reg = {}
for js in sorted(all_js):
    t = (STATIC / js).read_text(encoding="utf-8", errors="ignore")
    reg[js] = {"registers": re.findall(r'(?:registerView|Views\.register|views\[[\'"]([\w-]+)[\'"]\])', t)[:6], "bytes": len(t)}
res["js_files"] = reg

# 3. API route table vs JS API literals
from q_guardian.main import app
routes = {}
for path, ops in app.openapi()["paths"].items():
    routes[path] = {"methods": sorted(m.upper() for m in ops), "module": "(openapi)", "fn": ",".join(sorted(o.get("operationId", "")[:40] for o in ops.values()))}
res["routes"] = routes
norm = lambda p: re.sub(r"\{[^}]+\}", "{}", p)
route_set = {norm(p) for p in routes}
calls = {}
for js in all_js:
    t = (STATIC / js).read_text(encoding="utf-8", errors="ignore")
    for m in re.finditer(r'["\'`](/api/v1/[A-Za-z0-9_\-/{}$.\' +]*)', t):
        raw = m.group(1)
        raw = re.sub(r"\$\{[^}]*\}", "{}", raw).split("?")[0]
        if "'" in raw or " +" in raw: raw = re.split(r"['\"] ?\+", raw)[0]
        calls.setdefault(raw.rstrip("/") or "/", set()).add(js)
def matches(c):
    cn = norm(c)
    return any(cn == rs or rs.startswith(cn + "/") or cn.startswith(rs + "/") or rs == cn.rstrip("/") for rs in route_set) or any(re.fullmatch(re.escape(rs).replace(r"\{\}", r"[^/]+"), cn) for rs in route_set)
res["js_api_calls"] = {c: {"files": sorted(f), "matches_a_route": matches(c)} for c, f in sorted(calls.items())}
res["js_api_calls_without_route"] = [c for c in calls if not matches(c)]
used = {norm(c) for c in calls}
res["routes_not_called_by_ui"] = sorted(p for p in routes if p.startswith("/api/v1") and not any(norm(p) == u or u.startswith(norm(p)) or norm(p).startswith(u + "/") for u in used))

# 4. module graph (static) for q_guardian
pkg = ROOT / "src/q_guardian"
mods = {}
for p in pkg.rglob("*.py"):
    name = ".".join(p.relative_to(ROOT / "src").with_suffix("").parts)
    if name.endswith(".__init__"): name = name[: -9]
    mods[name] = p
imports = {m: set() for m in mods}
broken = []
for name, p in mods.items():
    try: tree = ast.parse(p.read_text(encoding="utf-8"))
    except SyntaxError as e: broken.append((name, str(e))); continue
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            base = node.module if node.level == 0 else ".".join(name.split(".")[: -node.level] + [node.module])
            imports[name].add(base)
            for a in node.names: imports[name].add(f"{base}.{a.name}")
        elif isinstance(node, ast.Import):
            for a in node.names: imports[name].add(a.name)
imported = set().union(*imports.values())
text_all = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in list(pkg.rglob("*.py")) + [ROOT / "pyproject.toml"])
orphans = []
for name in mods:
    if name == "q_guardian" or name.endswith(("__main__",)): continue
    leaf = name.split(".")[-1]
    if name not in imported and not any(i.startswith(name + ".") for i in imported) and f".{leaf}" not in text_all.replace(f"{name}", "") :
        orphans.append(name)
res["syntax_errors"] = broken
res["python_modules"] = len(mods)
res["possibly_orphaned_modules"] = sorted(orphans)

# 5. import every module (catches stale references)
bad = []
for name in sorted(mods):
    try: importlib.import_module(name)
    except Exception as e: bad.append((name, f"{type(e).__name__}: {str(e)[:120]}"))
res["modules_failing_import"] = bad

# 6. quantum-path module map (explicit chain)
chain = ["q_guardian.api.v1.endpoints.analysis", "q_guardian.api.services.analysis", "q_guardian.ml.plugin", "q_guardian.security.pipeline",
         "q_guardian.ml.detectors.hybrid_evaluator", "q_guardian.evaluation.pipeline", "q_guardian.quantum.preprocessing", "q_guardian.quantum.models.qsvm",
         "q_guardian.quantum.kernels.quantum_kernel", "q_guardian.quantum.feature_maps.angle_encoding", "q_guardian.quantum.backends.simulator",
         "q_guardian.quantum.fusion.adapters", "q_guardian.security.inference_contract", "q_guardian.evaluation.scan_backends"]
res["chain_exists"] = {m: (m in mods) for m in chain}
res["chain_imports"] = {m: sorted(i for i in imports.get(m, []) if i in mods or any(i.startswith(x + ".") for x in mods) and i in chain)[:0] or sorted(i for i in imports.get(m, []) if i in chain) for m in chain}
OUT.write_text(json.dumps(res, indent=1, default=list), encoding="utf-8")
print("html refs", len(local), "missing", missing); print("js not referenced:", res["html_refs"]["js_on_disk_not_referenced_by_index_html"])
print("api calls", len(calls), "without route:", res["js_api_calls_without_route"]); print("routes", len(routes), "not called by UI:", len(res["routes_not_called_by_ui"]))
print("modules", len(mods), "syntax errs", broken, "import failures", len(bad), bad[:6]); print("orphans", len(orphans))
