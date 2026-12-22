"""Prueba sin consultas: ¿puede un error en UN sitio dejar la web sin publicar?
Rehace la web con lo grabado y, en CADA instrucción del programa principal, provoca un error (en una copia del proceso) y mira si la web sale igual.
Uso: python sonda/fallos.py [CASO]   Escribe fallos.json: instrucción -> resultado. Nunca enseña precios."""
import ast, json, os, re, shutil, sys, time, html
os.environ.setdefault("REHACER", "1")
sys.path.insert(0, ".")
BASE = os.getcwd()
import diagnosticador as g
FN = os.environ.get("FN", "main")
src = open("diagnosticador.py", encoding="utf-8").read(); arbol = ast.parse(src)
prin = next(x for x in arbol.body if isinstance(x, ast.FunctionDef) and x.name == FN)
due = {}                                   # línea -> primera línea de la instrucción más interna que la contiene
def baja(cuerpo):
    for s in cuerpo:
        fin = s.end_lineno
        for l in range(s.lineno, fin + 1): due[l] = s.lineno
        if isinstance(s, (ast.FunctionDef, ast.ClassDef)): continue
        for c in ("body", "orelse", "finalbody"): baja(getattr(s, c, []) or [])
        for h in getattr(s, "handlers", []) or []: baja(h.body)
baja(prin.body)
hechas, hijos, t0 = set(), {}, time.time()
os.makedirs("/tmp/fallos", exist_ok=True)
MAX = int(os.environ.get("HIJOS", "4"))
cod = getattr(g, FN).__code__
def recoge(espera):
    while hijos and (len(hijos) >= MAX or espera):
        pid, _ = os.wait(); hijos.pop(pid, None)
def traza(fr, ev, arg):
    if fr.f_code is not cod: return None
    def local(fr, ev, arg):
        if ev != "line": return local
        l = due.get(fr.f_lineno)
        if l is None or l in hechas: return local
        hechas.add(l); recoge(False); sys.stdout.flush()
        pid = os.fork()
        if pid: hijos[pid] = l; return local
        d = f"/tmp/fallos/{l}"; shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
        for c in ("docs", "datos", "privado", "copias"):
            if os.path.isdir(c): shutil.copytree(c, f"{d}/{c}")
        os.symlink(f"{BASE}/grabacion", f"{d}/grabacion"); os.chdir(d)
        for f_ in ("docs/index.html", "docs/resumen.txt"):
            if os.path.exists(f_): os.utime(f_, (1, 1))
        fd = os.open("salida.log", os.O_WRONLY | os.O_CREAT); os.dup2(fd, 1); os.dup2(fd, 2)
        global SOY; SOY = l
        raise RuntimeError("error provocado")
    return local
SOY = None
sys.settrace(traza)
err = ""
try:
    getattr(g, FN)()
except BaseException as ex:
    import traceback; err = f"{type(ex).__name__}: {ex}"; tb = traceback.extract_tb(ex.__traceback__); err += " @ " + " < ".join(f"{os.path.basename(x.filename)}:{x.lineno}" for x in tb[-3:])
sys.settrace(None)
if SOY is not None:
    ok = os.path.getmtime("docs/index.html") > 1 and os.path.getmtime("docs/resumen.txt") > 1
    r = {"l": SOY, "ok": ok and not err, "err": err}
    if ok:
        t = open("docs/resumen.txt", encoding="utf-8").read()
        r["hueco"] = (re.findall(r"^COMPROBACIÓN AUTOMÁTICA:.*", t, re.M) or [""])[0][:300]
        r["punt"] = (re.findall(r"^PUNTUACIÓN DE COMPRA: [^.]*", t, re.M) or [""])[0]
        r["toca"] = [x[:140] for x in re.search(r"QUÉ TOCA AHORA.*?(?=\nPUNTU)", t, re.S).group(0).split("\n")] if "QUÉ TOCA AHORA" in t and "\nPUNTU" in t else None
        r["det"] = [x[:200] for x in re.findall(r"[^;.]*provocado[^;.]*", t)][:4]
        r["lineas"] = t.count("\n")
    json.dump(r, open(f"/tmp/fallos/{SOY}.json", "w"), ensure_ascii=False)
    os.chdir("/"); shutil.rmtree(f"/tmp/fallos/{SOY}", ignore_errors=True)
    os._exit(0)
recoge(True)
L = src.split("\n"); R = []
for l in sorted(hechas):
    f_ = f"/tmp/fallos/{l}.json"
    r = json.load(open(f_)) if os.path.exists(f_) else {"l": l, "ok": False, "err": "sin resultado"}
    r["src"] = L[l - 1].strip()[:110]; R.append(r)
json.dump(R, open("fallos.json", "w"), ensure_ascii=False)
print(f"base: {err or 'bien'} · {len(R)} instrucciones · la web NO sale en {sum(not r['ok'] for r in R)} · {time.time() - t0:.0f} s")
