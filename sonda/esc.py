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
 "chollazo": {"ecy": 3.0, "puerta": True, "flujos": -200},
 "cara": {"ecy": 1.8},
 "cara22": {"ecy": 2.2},
 "sin_ecy": {"sin": "shiller,ecy_github,ecy_propio"},
 "sin_sahm": {"sin": "sahm"},
 "sin_precio": {"sin": "precio spy"},
 "sin_dxy": {"sin": "dxy (índice"},
 "aviso_vendida": {"sahm": 0.6, "venta": {"fase": "vendida", "primera": "2026-11-27", "segunda": "2026-12-25", "hecha": None, "anulada": False}},
 "danado": {"danado": 1},
 "roto": {"rompe": ["reglas.que_toca", "svg_medidor", "bloques.b_credito", "resumen_amplitud", "bloques.estado_html"]},
 "roto2": {"rompe": ["detector_fallos", "reglas.leer_estado", "estacionalidad", "dxy_regla", "puerta_comun"]},
 "recompra": {"ecy": 1.8, "venta": {"fase": "recompra", "tramos": ["2026-11-27", "2026-12-25", "2027-01-22"], "hechos": 1, "ultimo": "2026-11-27"}},
}[CASO]
if C.get("sin"):
    os.environ["PRUEBA_SIN"], os.environ["PRUEBA_SIN_COPIA"], os.environ["PRUEBA_SIN_SEGUNDA"] = C["sin"], "1", "" if "ecy_" in C["sin"] else "1"
sys.path.insert(0, ".")
import diagnosticador as g
for r_ in C.get("rompe", ()):
    def _roto(*a, _n=r_, **k): raise ValueError("fallo provocado en " + _n)
    m_, n_ = (r_.split(".") if "." in r_ else (None, r_)); setattr(getattr(g, m_) if m_ else g, n_, _roto)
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
        if sid in ("BOGZ1FA653064100Q", "BOGZ1FA563064100Q") and "flujos" in C: s.iloc[-1] = C["flujos"] * 4000
        return s
    g.fred = fred
if C.get("puerta"):
    _pc, _pi = g.puerta_comun, g.puerta_indice
    def pc(*a, **k):
        r = _pc(*a, **k); r["credito"] = True; r["vix"] = True; return r
    def pi(*a, **k):
        r = _pi(*a, **k); r["ma200"] = True; return r
    g.puerta_comun, g.puerta_indice = pc, pi
    if "aviso" not in CASO:                      # además, liquidez favorable y confirmación no: 14+12+5 = 31; se sube con flujos o liquidez
        pass
    _nf = g.fred
    def fred2(sid):
        s = _nf(sid).copy()
        if sid == "NFCI": s.iloc[-1] = s.iloc[-20:].min() - 1
        return s
    g.fred = fred2
if "venta" in C:
    import reglas
    est = json.loads(json.dumps(reglas.NUEVO)); est["venta"] = C["venta"]; est["semana"] = "2026-12-11"; est["desde"] = "2026-11-27"
    os.makedirs("datos", exist_ok=True); json.dump(est, open("datos/estrategia.json", "w"))
if C.get("danado"):
    os.makedirs("datos", exist_ok=True); open("datos/estrategia.json", "w").write('{"desde": "2026-12-18", "venta": {"fa')
g.main()
g.grabadora.cerrar(g._INI)
os.makedirs("salida", exist_ok=True)
shutil.copy("docs/index.html", f"salida/{CASO}.html"); shutil.copy("docs/resumen.txt", f"salida/{CASO}.txt"); shutil.copy("docs/manual.html", f"salida/{CASO}_manual.html")
if os.path.exists("datos/estrategia.json"): shutil.copy("datos/estrategia.json", f"salida/{CASO}_estado.json")
