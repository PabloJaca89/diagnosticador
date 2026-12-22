"""Prueba sin consultas: rehace la web con lo grabado en la última actualización (REHACER=1) y, opcionalmente, con una situación simulada.
Uso: python sonda/esc.py NOMBRE  (la situación se define en CASOS). Deja la web en docs/ y copia index/resumen en salida/."""
import json, os, re, shutil, sys, html
CASO = sys.argv[1]
C = {
 "base": {},
 "aviso": {"sahm": 0.6},
 "aviso_compra": {"sahm": 0.6, "puerta": True},
 "aviso_barata": {"sahm": 0.6, "ecy": 3.0},
 "aviso_dudoso": {"sahm": 0.6, "sin": "fed z.1,liquidez,balance"},
 "aviso_dudoso_barata": {"sahm": 0.6, "ecy": 3.0, "sin": "fed z.1", "puerta": True},
 "barata": {"ecy": 3.0},
 "barata40": {"ecy": 3.0, "puerta": True},
 "chollazo": {"ecy": 3.0, "puerta": True, "flujos": -60},
 "cara": {"ecy": 1.8},
 "cara22": {"ecy": 2.2},
 "sin_ecy": {"sin": "shiller,ecy_github,ecy_propio"},
 "sin_sahm": {"sin": "sahm"},
 "sin_precio": {"sin": "precio spy"},
 "sin_dxy": {"sin": "dxy (índice"},
}[CASO]
if C.get("sin"):
    os.environ["PRUEBA_SIN"], os.environ["PRUEBA_SIN_COPIA"], os.environ["PRUEBA_SIN_SEGUNDA"] = C["sin"], "1", "" if "ecy_" in C["sin"] else "1"
sys.path.insert(0, ".")
import diagnosticador as g
if "ecy" in C:
    _sh = g.shiller
    def shiller():
        s = _sh(); f = s["ECY"].dropna().index[-1]; s.loc[f, "ECY"] = C["ecy"]; return s
    g.shiller = shiller
if "sahm" in C or "flujos" in C:
    _fr = g.fred
    def fred(sid):
        s = _fr(sid).copy()
        if sid == "SAHMREALTIME" and "sahm" in C: s.iloc[-1] = C["sahm"]
        if sid == "BOGZ1FA653064100Q" and "flujos" in C: s.iloc[-1] = C["flujos"] * 4000
        return s
    g.fred = fred
if C.get("puerta"):
    _pc, _pi = g.puerta_comun, g.puerta_indice
    def pc(*a, **k):
        r = _pc(*a, **k); r["credito"] = True; r["vix"] = True; return r
    def pi(*a, **k):
        r = _pi(*a, **k); r["ma200"] = True; r["rsi"] = True; return r
    g.puerta_comun, g.puerta_indice = pc, pi
    if "aviso" not in CASO:                      # además, liquidez favorable y confirmación no: 14+12+5 = 31; se sube con flujos o liquidez
        pass
    _nf = g.fred
    def fred2(sid):
        s = _nf(sid).copy()
        if sid == "NFCI": s.iloc[-1] = s.iloc[-20:].min() - 1
        return s
    g.fred = fred2
g.main()
g.grabadora.cerrar(g._INI)
os.makedirs("salida", exist_ok=True)
shutil.copy("docs/index.html", f"salida/{CASO}.html"); shutil.copy("docs/resumen.txt", f"salida/{CASO}.txt")
