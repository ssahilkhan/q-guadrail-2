import subprocess, re, sys
CL = sys.argv[1]
bc = re.compile(r"[$]2[aby][$]\d{2}[$][./A-Za-z0-9]{50,}"); jw = re.compile(r"eyJ[A-Za-z0-9_-]{10,}[.][A-Za-z0-9_-]{10,}[.][A-Za-z0-9_-]{10,}")
p = subprocess.Popen(["git", "-C", CL, "log", "--all", "-p", "--no-color", "--text", "-U0", "--format=COMMIT %h %s"], stdout=subprocess.PIPE)
cur = f = None
for raw in p.stdout:
    l = raw.decode("utf-8", "replace").rstrip("\n")
    if l.startswith("COMMIT "): cur = l[7:]; continue
    if l.startswith("+++ "): f = l[6:]; continue
    if l.startswith("+") and not l.startswith("+++"):
        for n, r in (("bcrypt", bc), ("jwt", jw)):
            m = r.search(l)
            if m: print(n, "|", cur[:58], "|", f, "| len", len(m.group(0)), "| ctx:", l[:80].replace(m.group(0), "<X>"))
