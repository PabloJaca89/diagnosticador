"""La tabla de puntos propuesta, en la estrategia completa. 0 consultas; solo resultados agregados."""
import sys, io, contextlib, re
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_corre as T
import numpy as np, pandas as pd, simulacion as Z
t = open("pruebas/simulacion.py", encoding="utf-8").read()
def cambia(a, b):
    global t
    assert t.count(a) == 1, (t.count(a), a); t = t.replace(a, b)
cambia("*, sobre, fondo=None, pias=0.0, mensual=0.0):", "*, sobre, fondo=None, pias=0.0, mensual=0.0, freno=None, fuerte=None):")
cambia("aviso = bool(aviso0[t]) and not compra", "aviso = bool(aviso0[t]) and not (compra if freno is None else freno[t])")
# compra fuerte: con la señal y sin aviso, todo ANTIFRÁGIL a la indexación (en 1 o 3 meses), si el ECY no es menor que el que se diga
cambia("            volviendo = False\n", """            volviendo = False
            if fuerte and not aviso and (compra or fuerte.get("quedan")) and e >= fuerte["ecy"]:
                n_ = fuerte.get("quedan") or fuerte["partes"]
                m = c.anti() / n_
                if m >= MINIMO:
                    c.anti_a_index(m)
                    h.append(("compra fuerte", m))
                fuerte["quedan"] = n_ - 1
                veces, fuera, meses_vuelta = 0, 0.0, 0
                paso = {"dir": "sube", "base": 0.0, "van": 6, "pend": 0.0} if e > 2.5 else None
                volviendo = True
            elif fuerte:
                fuerte["quedan"] = 0
""")
cambia("            elif veces:\n                # ---- 4. Vuelta", "            elif veces and not volviendo:\n                # ---- 4. Vuelta")
S2 = {}; exec(compile(t, "simu2", "exec"), S2)
N = pd.read_csv("sonda/puntos_nuevos.csv", parse_dates=["viernes"]).set_index("viernes"); assert list(N.index) == list(T.sem)
C = pd.read_csv("pruebas/senales.csv", parse_dates=["viernes"]).set_index("viernes"); AV = ((((C.sahm >= .5) | ((C.infla6 >= 2.5) & (C.infla > 3))) & (C.bajo40 == 1))).values
def corre(ini, punt, freno=None, fuerte=None, capital=10000.0):
    i = next(j for j, w in enumerate(T.sem) if w >= pd.Timestamp(ini)); n = len(T.sem); v = [w.date() for w in T.sem[i:n]]; rend = [{q: T.RD[q][k] for q in T.RD} for k in range(i, n)]
    r = S2["simular"](v, T.EC[i:n], punt[i:n], AV[i:n], rend, capital, 0.0, sobre=T.SO[i:n], fondo=T.FO[i:n], freno=None if freno is None else freno[i:n], fuerte=dict(fuerte) if fuerte else None); return Z.resultado(v, r), r, v
def linea(nom, *a, **k): print(f"{nom:62s} " + " | ".join(f"{z['anual']:.2f} {z['caida']:.1f} m{z['mov']}" for z in (corre(i, *a, **k)[0] for i in T.INI)), flush=True)
hoy, new = N.hoy.values, N.nuevo.values
print("control: igual que la tabla publicada", [round(T.corre(i, punt=hoy, aviso=AV)[0]["anual"], 3) for i in T.INI], [round(corre(i, hoy)[0]["anual"], 3) for i in T.INI])
linea("HOY (tabla del 24-12, freno con 40 puntos)", hoy); linea("tabla nueva, sin más", new)
for q in ("h1", "h4", "h8"): linea(f"tabla nueva; no se vende si hay hundimiento ({q})", new, freno=N[q].values.astype(bool))
linea("tabla de hoy; no se vende con 40 puntos ni con hundimiento (h4)", hoy, freno=(hoy >= 40) | N.h4.values.astype(bool))
fr = N.h4.values.astype(bool)
for e in (1.5, 2.5):
    for p in (1, 3): linea(f"tabla nueva + h4 + COMPRA FUERTE en {p} mes(es), ECY desde {e}", new, freno=fr, fuerte={"ecy": e, "partes": p})
linea("tabla nueva + h4 + COMPRA FUERTE en 1 mes, con cualquier ECY", new, freno=fr, fuerte={"ecy": -99, "partes": 1})
for p in (1, 3): linea(f"tabla de HOY + COMPRA FUERTE en {p} mes(es), ECY desde 1.5", hoy, fuerte={"ecy": 1.5, "partes": p})
for nom, a in (("HOY", dict(punt=hoy)), ("NUEVA + h4", dict(punt=new, freno=fr)), ("NUEVA + h4 + FUERTE 1 mes ECY 1.5", dict(punt=new, freno=fr, fuerte={"ecy": 1.5, "partes": 1}))):
    r = corre("1998-01-02", **a); print(nom, [f"{v:%m-%Y} {q}" for v, h in zip(r[2], r[1]["hechos"]) for q, _ in h if not q.startswith("aportación")])
