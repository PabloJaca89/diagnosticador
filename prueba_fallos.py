"""PRUEBA: ¿puede un error en UN sitio dejar la web sin publicar, o cambiar una orden sin decirlo? (22-12-2026)

Rehace la web con lo que descargó la última actualización (0 consultas) y, en CADA instrucción del programa principal, provoca un error en una copia del
proceso. En todas, la web tiene que salir igual, decir qué parte ha fallado y no dar ninguna orden distinta: o la misma, o «no se puede decidir».
La lanza sola .github/workflows/prueba-fallos.yml al subir código a main. A mano: REHACER=1 python prueba_fallos.py (con la carpeta grabacion/).
No enseña precios. Termina con error si algo no cumple.
"""
import ast, json, os, re, shutil, sys, time
os.environ.setdefault("REHACER", "1")
sys.path.insert(0, ".")
BASE = os.getcwd()
if os.environ.get("PREPARA"):              # situación simulada (rama prueba-supervision, sonda/esc.py)
    exec(open(os.environ["PREPARA"], encoding="utf-8").read().split("\ng.main()")[0])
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
# Instrucciones que no pueden fallar por un dato: cabeceras, valores por defecto y montaje de textos ya hechos. El resto tiene que ir dentro de un «parte».
SEGURAS = {"list", "parte", "intento", "completa", "tarjeta_rota", "detector_minimo", "len", "bool", "min", "max", "sum", "e", "i", "fd", "con_fechas", "format", "append", "extend", "update", "join", "get",
           "replace", "index", "rindex", "upper", "fromkeys", "path", "makedirs", "globals", "iniciar", "nota", "DataFrame", "Timestamp", "Timedelta", "open", "write", "items", "situacion", "sort"}
nodos = {}
for x in ast.walk(prin):
    if isinstance(x, ast.stmt): nodos.setdefault(x.lineno, x)
def arriesgada(l):
    x = nodos[l]
    if isinstance(x, (ast.FunctionDef, ast.Try)): return False
    y = [z.context_expr for z in x.items] if isinstance(x, ast.With) else [x.iter] if isinstance(x, ast.For) else [x.test] if isinstance(x, (ast.If, ast.While)) else [x]
    return any(isinstance(c, ast.Call) and (getattr(c.func, "id", None) or getattr(c.func, "attr", "")) not in SEGURAS for z in y for c in ast.walk(z))
hechas, hijos, t0 = set(), {}, time.time()
os.makedirs("/tmp/fallos", exist_ok=True)
MAX = int(os.environ.get("HIJOS", "5"))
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
            if os.path.exists(f_) and os.path.getmtime(f_) < t0: os.utime(f_, (1, 1))
        fd = os.open("salida.log", os.O_WRONLY | os.O_CREAT); os.dup2(fd, 1); os.dup2(fd, 2)
        global SOY; SOY = l
        raise RuntimeError("error provocado")
    return local
SOY, BASE_TXT = None, ""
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
        r["dicho"] = bool(re.search(r"sin calcular|no se pudo|no se pudieron|error provocado|NO SE PUDO", t)) or t != BASE_TXT and bool(g.AVISOS)
    json.dump(r, open(f"/tmp/fallos/{SOY}.json", "w"), ensure_ascii=False)
    os.chdir("/"); shutil.rmtree(f"/tmp/fallos/{SOY}", ignore_errors=True)
    os._exit(0)
recoge(True)
L = src.split("\n"); R = []
def leer(t):
    return {"punt": (re.findall(r"^PUNTUACIÓN DE COMPRA: [^.]*", t, re.M) or [""])[0], "toca": [x[:140] for x in re.search(r"QUÉ TOCA AHORA.*?(?=\nPUNTU|\n  · sin dato)", t, re.S).group(0).split("\n")]}
# De una orden se compara el texto entero; de un «NO», solo que siga siendo «NO»
estado = lambda x: re.sub(r"\d+ puntos", "N puntos", x) if not re.search(r": NO\.(?: |$)", x) else re.split(r"\.(?: |$)", x, maxsplit=1)[0]
b = leer(open("docs/resumen.txt", encoding="utf-8").read())
for l in sorted(hechas):
    f_ = f"/tmp/fallos/{l}.json"
    r = json.load(open(f_)) if os.path.exists(f_) else {"l": l, "ok": False, "err": "sin resultado"}
    r["src"], r["arriesgada"] = L[l - 1].strip()[:110], arriesgada(l)
    r["orden"] = [x for x in (r.get("toca") or [])[1:] if estado(x) not in {estado(y) for y in b["toca"]}]      # cambia qué hacer, no solo la explicación
    R.append(r)
paran = [r for r in R if not r["ok"] and r["arriesgada"]]
callan = [r for r in R if r["ok"] and not r["dicho"]]
cambian = [r for r in R if r["ok"] and any(not re.search(r"NO SE PUEDE DECIDIR|OJO", x) for x in r["orden"])]
json.dump(R, open("fallos.json", "w"), ensure_ascii=False)
print(f"RESULTADO: base {err or 'bien'} · {len(R)} instrucciones · sin web por un dato: {len(paran)} (de montaje, sin riesgo: {sum(not r['ok'] for r in R) - len(paran)}) · "
      f"fallo no dicho: {len(callan)} · orden distinta: {len(cambian)} · {time.time() - t0:.0f} s")
for tit, rs in (("SIN WEB", paran), ("NO DICHO", callan), ("ORDEN DISTINTA", cambian)):
    for r in rs:
        print(f"{tit} · línea {r['l']}: {r['src'][:90]} · {r['err'][:120]} {' / '.join(r['orden'])[:400] if rs is cambian else ''}")
sys.exit(1 if err or paran or cambian or callan else 0)
