"""¿Puntúa el «20 % o menos de valores sobre su media de 50 sesiones»? 0 consultas. Solo resultados agregados, nunca precios.
Fijado antes de mirar: condición = algún cierre diario con 20 % o menos; memorias 1, 4, 13 y 26 semanas; mismo método de los puntos (resultado ideal);
filtro = eficacia >= 5, positiva en 1998-2011 y en 2012-2025, y 3 episodios o más."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
b_ = io.StringIO()
with contextlib.redirect_stdout(b_):
    import op_datos as o, op_corre as T
import pandas as pd, numpy as np, reglas, simulacion as Z
A = pd.read_csv("sonda/amplitud_hist.csv", parse_dates=["date"]).set_index("date"); A = A.above_50dma / A.members * 100
d = o.precio("SPY", "close").dropna(); d = d[d.index <= "2026-12-23"]; A = A.reindex(d.index); print("días sin amplitud", int(A["1996":].isna().sum()))
# ---- 1) la regla de Krinsky: caídas de más del 10 % (cierre) y mínimo de amplitud
def episodios(x, um):
    out, pico, ip, va, imi = [], x.iloc[0], x.index[0], False, None
    for f, v in x.items():
        if v >= pico:
            if va: out.append((ip, imi, x[imi] / pico - 1, f))
            pico, ip, va, imi = v, f, False, None
        else:
            if imi is None or v < x[imi]: imi = f
            if v / pico - 1 <= -um: va = True
    if va: out.append((ip, imi, x[imi] / pico - 1, None))
    return out
x = d["1996-03":]
print("EPISODIOS (máximo a máximo) de más del 10 %")
for ip, im, c, fin in episodios(x, .10):
    a = A[ip:im]; k = x.index.get_loc(im)
    print(f"{ip:%d-%m-%Y} suelo {im:%d-%m-%Y} {100*c:6.1f} % | amplitud el día del suelo {A[im]:5.1f} | mínimo en la caída {a.min():5.1f} el {a.idxmin():%d-%m-%Y} | mínimo ±10 sesiones del suelo {A.iloc[max(0,d.index.get_loc(im)-10):d.index.get_loc(im)+11].min():5.1f} | primer día <=20: {(a[a<=20].index[0].strftime('%d-%m-%Y') if (a<=20).any() else 'nunca')} días <=20: {int((a<=20).sum())}")
# suelos dentro de los mercados bajistas largos: mínimo local de 126 sesiones a cada lado tras caída >10 %
h = 63; mx = x.rolling(252, min_periods=1).max()
print("SUELOS LOCALES (mínimo de 3 meses antes y después, con caída > 10 % desde el máximo de 252 sesiones)")
for i in range(h, len(x) - 1):
    if x.iloc[i] == x.iloc[max(0, i-h):i+h+1].min() and x.iloc[i] / mx.iloc[i] - 1 <= -.10:
        f = x.index[i]; j = d.index.get_loc(f); print(f"{f:%d-%m-%Y} caída {100*(x.iloc[i]/mx.iloc[i]-1):5.1f} | amplitud ese día {A.iloc[j]:5.1f} | mínimo ±10 sesiones {A.iloc[max(0,j-10):j+11].min():5.1f} | después 3 meses {'—' if i+63>=len(x) else round(100*(x.iloc[i+63]/x.iloc[i]-1),1)}{' (sin 3 meses por delante)' if i+h>=len(x) else ''}")
for u in (17, 18, 20): print(f"días con {u} o menos desde 1998: {int((A['1998':]<=u).sum())} de {len(A['1998':])}")
# ---- 2) como señal con puntos
C = pd.read_csv("pruebas/senales.csv", parse_dates=["viernes"]).set_index("viernes"); S = o.S.reindex(C.index); print("semanas", len(C), "puntos iguales a los de reglas:", end=" ")
COL = {"salidas": "Salidas de fondos (Fed)", "estres_extremo": "Estrés de crédito extremo", "media200": "Precio cerca de su media de 200 semanas", "credito_giro": "Crédito girando a la baja desde un pico", "liquidez": "Liquidez", "cap_largo": "Capitulación a largo", "vix_contango": "VIX vuelve a contango", "confirmacion": "Confirmación (S&P 500 sobre su media de 40 sem.)"}
P = {k: reglas.PESOS[n] for k, n in COL.items()}; print(int((sum(C[k] * p for k, p in P.items()) == C.puntos).sum()))
adj = o.adj; r12 = (adj.shift(-52) / adj - 1).reindex(C.index); r36 = (adj.shift(-156) / adj - 1).reindex(C.index)
dd = (pd.Series([adj.iloc[i+1:i+53].min() if i + 52 < len(adj) else np.nan for i in range(len(adj))], index=adj.index) / adj - 1).reindex(C.index)
ideal = pd.Series(np.where(r36.notna(), ((r12 > 0) & (r36 > 0) & (dd > -.10)).astype(float), np.nan), C.index)
Aw = A.resample("W-FRI").min().reindex(C.index); caida = (d / d.rolling(252, min_periods=1).max() - 1).resample("W-FRI").min().reindex(C.index)
X = {}
for m in (1, 4, 13, 26): X[f"amp20_{m}s"] = (Aw.rolling(m, min_periods=1).min() <= 20)
X["amp20_1s_y_caida10"] = X["amp20_1s"] & (caida <= -.10); X["amp20_13s_y_caida10"] = X["amp20_13s"] & (caida.rolling(13, min_periods=1).min() <= -.10)
X["amp17_1s"] = Aw <= 17; X["amp18_1s"] = Aw <= 18; X["amp10_1s"] = Aw <= 10
DES = {"vix_contango": "2009-10-01", "estres_extremo": "2009-10-01", "liquidez": "2003-01-01"}
def ef(s, a, b):
    q = ideal[a:b].dropna(); z = s.reindex(q.index).astype(bool); return (100 * (q[z].mean() - q.mean()) if z.any() else np.nan, int(z.sum()), 100 * q[z].mean() if z.any() else np.nan, 100 * q.mean())
def eps(s): 
    v, out = -99, []
    for i, q in enumerate(s.astype(bool).values):
        if q:
            if i - v > 13: out.append(s.index[i].strftime("%m-%Y"))
            v = i
    return out
E = {}
for k, s in {**{k: C[k] for k in COL}, **X}.items():
    e, n, a, b = ef(s, DES.get(k, "1998"), "2026"); e1, n1, _, _ = ef(s, "1998", "2011"); e2, n2, _, _ = ef(s, "2012", "2026"); z = s.astype(bool); E[k] = e; ep = eps(s)
    print(f"{k:22s} eficacia {e:6.1f} ({n} sem., ideal {a:4.1f} frente a {b:4.1f}) | 1998-2011 {e1:6.1f} ({n1}) | 2012-2023 {e2:6.1f} ({n2}) | a 12 m {100*r12[z].mean():5.1f} (cualquiera {100*r12.mean():4.1f}) negativos {100*(r12[z].dropna()<0).mean():3.0f} % | cae >10 % después {100*(dd[z].dropna()<-.10).mean():3.0f} % | episodios {len(ep)}" + (" " + " ".join(ep) if k.startswith("amp20_1s") else ""))
# ---- 3) puntuaciones posibles
def fr(p):
    out = []
    for lo, hi in ((0, 20), (20, 30), (30, 40), (40, 60), (60, 999)):
        q = (p >= lo) & (p < hi) & r12.notna(); out.append(f"{lo}: {int(q.sum())} sem {100*r12[q].mean():.1f}% neg{100*(r12[q]<0).mean():.0f} c10 {100*(dd[q]<-.10).mean():.0f}" if q.any() else f"{lo}: 0")
    return " | ".join(out)
def corre_todo(nom, p):
    p = np.asarray(p, float); s_ = pd.Series(p, C.index); print(f"{nom}\n   franjas {fr(s_)}\n   semanas con 40 o más {int((p>=40).sum())}: episodios {' '.join(eps(s_>=40))}")
    AV = ((((C.sahm >= .5) | ((C.infla6 >= 2.5) & (C.infla > 3))) & (C.bajo40 == 1))).values
    print("   estrategia", " | ".join(f"{z['anual']:.2f} {z['caida']:.1f} m{z['mov']}" for z in (T.corre(i, punt=p, aviso=AV)[0] for i in T.INI)), flush=True)
    return AV
base = C.puntos.values
AV = corre_todo("HOY", base)
def pesos(extra):
    e = {k: max(E[k], 0) for k in COL}; e[extra] = max(E[extra], 0); t = sum(e.values()); return {k: int(round(100 * v / t)) for k, v in e.items()}
def pes_hoy():
    e = {k: max(E[k], 0) for k in COL}; t = sum(e.values()); return {k: int(round(100 * v / t)) for k, v in e.items()}
print("pesos de hoy", P, "· recalculados con los datos de hoy sin amplitud", pes_hoy())
for ex in ("amp20_1s", "amp20_4s", "amp20_13s", "amp20_1s_y_caida10", "amp20_13s_y_caida10"):
    # los pesos publicados se conservan entre sí y se hace sitio a la señal nueva según su eficacia frente a la suma de las demás
    t = sum(max(E[k], 0) for k in COL); w = max(E[ex], 0) / (t + max(E[ex], 0)); q = {k: p * (1 - w) for k, p in P.items()}; q[ex] = 100 * w; q = {k: int(round(v)) for k, v in q.items()}
    print("pesos con", ex, q, "suma", sum(q.values())); p = sum((X[k] if k in X else C[k]).astype(float).values * v for k, v in q.items()); corre_todo("CON PUNTOS " + ex, p)
for m in (1, 4, 13, 26, 52):
    z = (Aw.rolling(m, min_periods=1).min() <= 20).values; corre_todo(f"IMPRESCINDIBLE: 40 o más solo cuenta si hubo 20 % o menos en las últimas {m} semanas", np.where(z, base, np.minimum(base, 39)))
print("ÓRDENES HOY desde 1998"); r = T.corre("1998-01-02", punt=base.astype(float), aviso=AV); print([(f"{a:%m-%Y}", q) for a, h_ in zip(r[2], r[1]["hechos"]) for q, _ in h_ if not q.startswith("aportación")])
print("SEMANAS CON 40 O MÁS y amplitud mínima de 13 y 26 semanas"); v = eps(pd.Series(base >= 40, C.index)); 
for q in v:
    f = next(i for i in C.index if i.strftime("%m-%Y") == q and C.puntos[i] >= 40); print(q, "puntos", int(C.puntos[f]), "mín 13 s", round(float(Aw[:f].tail(13).min()), 1), "mín 26 s", round(float(Aw[:f].tail(26).min()), 1), "a 12 m", round(100 * float(r12[f]), 1))
