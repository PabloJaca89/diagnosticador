"""La regla de compra fuerte con la tabla propuesta: en cuántas veces, con qué ECY y cuánto. 0 consultas; solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_nueva_tabla3 as M
import numpy as np, pandas as pd
hoy, B, BI, corre, linea = M.hoy, M.B, M.BI, M.corre, M.linea
linea("HOY", hoy); linea("B", B)
for p in (1, 2, 3, 6): linea(f"B + fuerte en {p} veces, ECY 1,5", B, fuerte={"ecy": 1.5, "partes": p})
for e in (-99, 1.0, 1.25, 2.0, 2.5): linea(f"B + fuerte en 1 vez, ECY {e}", B, fuerte={"ecy": e, "partes": 1})
def anual(r):
    v = pd.Series(r[1]["serie"], pd.to_datetime(r[2])); f = pd.Series(0.0, v.index)
    for d, m in r[1]["flujos"][1:]: f[pd.Timestamp(d)] += m
    k = ((v - f) / v.shift(1)).fillna(1); return k.groupby(k.index.year).prod()
b = anual(corre("1998-01-02", hoy)); F1 = {"ecy": 1.5, "partes": 1}; T = pd.DataFrame({"hoy": (b - 1) * 100})
for nom, a in (("hoy+fuerte", dict(punt=hoy, fuerte=F1)), ("B", dict(punt=B)), ("B+fuerte", dict(punt=B, fuerte=F1)), ("B+imp+fuerte", dict(punt=BI, fuerte=F1))): T[nom] = (anual(corre("1998-01-02", **a)) / b - 1) * 100
print(T.round(1).to_string())
