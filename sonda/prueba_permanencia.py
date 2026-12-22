"""Prueba sin consultas: rehace la web con las copias de la última actualización (0 consultas a Tiingo, FRED, Yahoo…; solo un archivo público de GitHub)."""
import os, sys, pickle, re, html, glob, shutil
os.environ["PRUEBA_COPIA_DIAS"] = os.environ.get("DIAS", "-1")
sys.path.insert(0, ".")
import pandas as pd, requests, time
CASO = sys.argv[1]
_get = requests.get
hechas = []
def solo_github(url, *a, **k):
    if url.startswith("https://raw.githubusercontent.com/datasets/s-and-p-500/"):
        hechas.append(url); return _get(url, *a, **k)
    raise requests.exceptions.ConnectionError("prueba: red cortada")
requests.get = solo_github
requests.post = lambda *a, **k: (_ for _ in ()).throw(requests.exceptions.ConnectionError("prueba: red cortada"))
time.sleep = lambda s: None
import diagnosticador as g, archivo
g.tiingo_reciente = lambda t, f, viejo: (g.BRUTO.__setitem__(t, viejo[1].rename(t)), viejo[0].rename(t))[1]
g.tiingo_usadas_ultima_hora = lambda: -100
real = pickle.load(open(g._ruta_copia("CAPE / ECY (Shiller)"), "rb"))["r"]
if CASO == "comparar":
    a, b = g.shiller_github(), real
    print("web de Shiller, publicado por él:", not b.attrs.get("ecy_propio"), "| último mes", b.ECY.dropna().index[-1], a.ECY.dropna().index[-1])
    for c in ("CAPE", "ECY"):
        d = (a[c] - b[c]).dropna()
        print(c, "meses", len(d), "dif. media %.4f máx %.4f; desde 1995 máx %.4f" % (d.abs().mean(), d.abs().max(), d["1995":].abs().max()), "| últimos:", a[c].tail(3).round(3).tolist(), b[c].tail(3).round(3).tolist())
    ea, eb = a.ECY.dropna(), b.ECY.dropna(); ix = ea.index.intersection(eb.index)
    z = lambda s: pd.cut(s, [-99, 1.5, 2.5, 99], labels=False)
    print("misma zona:", (z(ea[ix]) == z(eb[ix])).mean())
    sys.exit()
if CASO in ("github", "propio"):
    os.remove(g._ruta_copia("CAPE / ECY (Shiller)"))
    if CASO == "propio":
        archivo.guardar("shiller", real[:"2026-09-01"])
        g.shiller_github = lambda: (_ for _ in ()).throw(RuntimeError("prueba"))
        ff = g.fred
        g.fred = lambda s: real["GS10"].dropna() if s == "DGS10" else ff(s)
g.main(); g.grabadora.cerrar(g._INI)
t = open("docs/index.html", encoding="utf-8").read()
r = open("docs/resumen.txt", encoding="utf-8").read()
v = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", t))))
print("=== CASO", CASO, "· consultas reales:", len(hechas), "· tamaño", len(t))
open("/tmp/r_"+CASO+".txt","w").write(r)
for l in r.split("\n"):
    if re.match(r"(Puntuación de compra|Qué toca|- Valoración|DETECTOR|Aviso de venta)", l): print("·", l[:1500])
for m in re.finditer(r"Cómo se calcula el ECY.{0,900}", v): print("ECY>", m.group(0)[:900]); break
print("PIE>", v[-420:])
print("ERRORES", [e for e in g.ERRORES][:12]); print("PROBLEMAS", open("prueba_problemas.txt").read()[:800] if os.path.exists("prueba_problemas.txt") else "")
