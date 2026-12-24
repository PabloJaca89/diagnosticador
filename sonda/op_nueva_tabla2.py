"""La tabla de puntos propuesta, en la estrategia completa (2): qué compras hacen la diferencia. 0 consultas; solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_nueva_tabla as N
import numpy as np, pandas as pd
hoy, new, fr = N.hoy, N.new, N.fr
def movs(r): return [f"{v:%m-%Y} {q}" for v, h in zip(r[2], r[1]["hechos"]) for q, _ in h if not q.startswith("aportación")]
for nom, a in (("HOY + FUERTE 1 mes ECY 1.5", dict(punt=hoy, fuerte={"ecy": 1.5, "partes": 1})),):
    for ini in ("1998-01-02", "2015-01-02"):
        print(nom, ini, movs(N.corre(ini, **a)))
print("NUEVA + h4 + FUERTE 2015", movs(N.corre("2015-01-02", punt=new, freno=fr, fuerte={"ecy": 1.5, "partes": 1})))
# por años: cuánto gana cada una respecto de la de hoy (100 = igual)
base = N.corre("1998-01-02", punt=hoy)
def anual(r):
    v = pd.Series(r[1]["serie"], pd.to_datetime(r[2])); f = pd.Series(0.0, v.index)
    for d, m in r[1]["flujos"][1:]: f[pd.Timestamp(d)] += m
    k = ((v - f) / v.shift(1)).fillna(1); return k.groupby(k.index.year).prod()
b = anual(base); T = pd.DataFrame({"hoy": (b - 1) * 100})
for nom, a in (("hoy+fuerte", dict(punt=hoy, fuerte={"ecy": 1.5, "partes": 1})), ("nueva", dict(punt=new)), ("nueva+h4", dict(punt=new, freno=fr)), ("nueva+h4+fuerte", dict(punt=new, freno=fr, fuerte={"ecy": 1.5, "partes": 1}))):
    T[nom] = (anual(N.corre("1998-01-02", **a)) / b - 1) * 100
print(T.round(1).to_string())
