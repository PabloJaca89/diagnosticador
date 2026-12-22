"""¿Las señales de la simulación (1998-2026) son las mismas que daría la web? 0 consultas. Solo salen señales y puntos, nunca precios."""
import sys, io, contextlib, base64, lzma, collections
sys.path.insert(0, "sonda"); sys.path.insert(0, ".")
with contextlib.redirect_stdout(io.StringIO()):
    import op_datos as o
import pandas as pd, numpy as np, verificacion as V, reglas
S, dg = o.S, o.dg
spy = o.precio("SPY", "close"); FR = o.FR
ecy_pub = o.SH["ECY"].dropna().copy(); ecy_pub.index = pd.to_datetime(ecy_pub.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)
sah = FR["SAHMREALTIME"].dropna().copy(); sah.index = pd.to_datetime(sah.index) + pd.Timedelta(days=38)
def z(k, w):
    s = o.Z[k].dropna(); return s[(s.index + pd.offsets.QuarterEnd(0) + pd.Timedelta(days=72)) <= w]
C = {"salidas": V.SALIDAS, "estres_extremo": V.ESTRES, "media200": V.CERCA, "credito_giro": V.CREDITO, "liquidez": V.LIQUIDEZ, "cap_largo": V.CAPITULACION, "vix_contango": V.CONTANGO, "confirmacion": V.CONFIRMACION}
filas = []
for w in S.index:
    fr = {k: s[s.index <= w] for k, s in FR.items() if k not in ("SAHMREALTIME", "CPIAUCSL")}
    fr["SAHMREALTIME"], fr["CPIAUCSL"] = sah[sah.index <= w], FR["CPIAUCSL"]
    r = V.calcular(w, spy[spy.index <= w], o.vix_d[o.vix_d.index <= w], o.vix3_d[o.vix3_d.index <= w], fr, ecy_pub[ecy_pub.index <= w], z("BOGZ1FA563064100Q", w), z("BOGZ1FA653064100Q", w), pesos=reglas.PESOS)
    filas.append((w, r))
print("semanas", len(filas))
T = pd.DataFrame({k: [r["senales"][n] for _, r in filas] for k, n in C.items()}, index=S.index)
for k in C:
    a, b = S[k].astype(bool), T[k].fillna(False).astype(bool)
    print(f"{k:16s} simulación {int(a.sum()):4d} · web {int(b.sum()):4d} · distintas {int((a != b).sum()):4d} · sin dato en la web {int(T[k].isna().sum())}")
punt = pd.Series([r["puntos"] for _, r in filas], index=S.index)
d = (S["compra"] >= 40) != (punt >= 40)
print("semanas con 40 o más: simulación", int((S["compra"] >= 40).sum()), "web", int((punt >= 40).sum()), "distintas", int(d.sum()), [f"{x:%d-%m-%Y}" for x in S.index[d]][:60])
d = (S["compra"] >= 50) != (punt >= 50)
print("semanas con 50 o más: simulación", int((S["compra"] >= 50).sum()), "web", int((punt >= 50).sum()), "distintas", int(d.sum()))
av = pd.Series([r["aviso"] for _, r in filas], index=S.index)
print("aviso distinto:", int((av.fillna(False).astype(bool) != S["aviso"]).sum()), "ecy distinto:", int((pd.Series([r["ecy"] for _, r in filas], index=S.index) - S["ecy"]).abs().gt(1e-9).sum()))
rac = lambda s: [(f"{g.index[0]:%d-%m-%Y}", f"{g.index[-1]:%d-%m-%Y}", len(g)) for _, g in s[s].groupby((~s).cumsum()[s])]
print("capitulación, simulación:", rac(S["cap_largo"].astype(bool))); print("capitulación, web:", rac(T["cap_largo"].fillna(False).astype(bool)))
print("40+, simulación:", rac(S["compra"] >= 40)); print("40+, web:", rac(punt >= 40))
out = pd.DataFrame({"ecy": S["ecy"].round(4), "punt_sim": S["compra"].astype(int), "punt_web": punt.astype(int), "aviso": S["aviso"].astype(int), "sahm": S["sahm"].round(2), "bajo40": S["bajo40"].astype(int), **{k: T[k].map({True: 1, False: 0}).fillna(-1).astype(int) for k in C}, **{"s_" + k: S[k].astype(int) for k in C}})
print("=====CSV====="); print(base64.b64encode(lzma.compress(out.to_csv().encode())).decode()); print("=====FINCSV=====")
