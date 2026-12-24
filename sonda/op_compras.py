"""Qué habría sido del dinero de cada compra con 40 puntos o más SIGUIENDO LAS REGLAS (con los pasos a ANTIFRÁGIL), frente a no vender nunca. 0 consultas; solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_sinergias as M
import numpy as np, pandas as pd
T, S3, AV, P = M.T, M.S3, M.AV, M.P
n1 = P.n1.values; parte = (n1 >= 40).astype(float); EC = np.asarray(T.EC, float); sem = list(T.sem); N = len(sem)
Completa = S3["Cartera"]
class Solo(Completa):
    """Solo el dinero de la compra: empieza entero en la indexación; sin Tercio ni Gamma Global."""
    def __init__(self, capital, indexacion=0.0, pias=0.0):
        self.x = {k: 0.0 for k in ("pias", "tercio", "gamma") + S3["BLOQUES"]}; self.x["index"] = capital
S3["APORTE"] = 0.0                                           # sin aportaciones: se sigue solo el dinero de ese día
def sigue(t, solo=True, anios=10, reglas=True):
    S3["Cartera"] = Solo if solo else Completa; n = min(N, t + 52 * anios + 1); v = [w.date() for w in sem[t:n]]; rend = [{q: T.RD[q][j] for q in T.RD} for j in range(t, n)]; g = lambda s: s[t:n]
    r = S3["simular"](v, g(T.EC), g(n1), g(AV), rend, 10000.0, 0.0, sobre=g(T.SO), fondo=g(T.FO), parte=g(parte), ecymin=1.5); return np.array(r["serie"]) / 10000 - 1, [f"{d:%m-%Y} {q}" for d, h in zip(v, r["hechos"]) for q, _ in h if not q.startswith("aportación")]
def quieto(t, anios=10):
    n = min(N, t + 52 * anios + 1); r = np.array([T.RD["index"][j] for j in range(t + 1, n)]); return np.concatenate([[0.0], np.cumprod(1 + r) - 1])
pv = [t for t, w in enumerate(sem) if w.day <= 7]
comp, ult = [], -99
for t in pv:
    if n1[t] >= 40 and EC[t] >= 1.5:
        if t - ult > 26: comp.append(t)
        ult = t
print("moneda y piezas:", list(T.RD.keys()))
def en(s, a): return s[52 * a] if len(s) > 52 * a else np.nan
filas = []
for t in comp:
    a, mov = sigue(t); b, _ = sigue(t, solo=False); q = quieto(t); filas.append((sem[t], EC[t], n1[t], a, b, q, mov))
    print(f"{sem[t]:%d-%m-%Y} ECY {EC[t]:.2f} puntos {n1[t]} | SIN VENDER 1/3/5/10 años: " + " ".join(f"{100*en(q, k):+.0f}" for k in (1, 3, 5, 10)) + " | CON REGLAS (solo ese dinero): " + " ".join(f"{100*en(a, k):+.0f}" for k in (1, 3, 5, 10)) + " | cartera completa: " + " ".join(f"{100*en(b, k):+.0f}" for k in (1, 3, 5, 10)) + f" | peor momento bajo el precio de compra: sin vender {100*q.min():.0f}, con reglas {100*a.min():.0f}")
print("\nMOVIMIENTOS del dinero de diciembre de 1998:", filas[0][6])
print("\nRESUMEN 1998-2026, compras con 40 o más y ECY >= 1,5")
for nom, i in (("sin vender", 5), ("con reglas, solo ese dinero", 3), ("con reglas, cartera completa", 4)):
    print(f"  {nom:30s}", " | ".join(f"{k} a: {100*np.nanmean([en(f[i], k) for f in filas]):+.0f} % ({sum(en(f[i], k) < 0 for f in filas)} de {sum(en(f[i], k) == en(f[i], k) for f in filas)} en pérdidas)" for k in (1, 3, 5, 10)))
print("\nCUALQUIER primer viernes, entrando entero en la indexación")
A, Q, B = [], [], []
for t in pv: A.append(sigue(t)[0]); Q.append(quieto(t)); B.append(sigue(t, solo=False)[0])
for nom, L in (("sin vender", Q), ("con reglas, solo ese dinero", A), ("con reglas, cartera completa", B)):
    o = []
    for k in (1, 3, 5, 10): x = np.array([en(s, k) for s in L]); x = x[~np.isnan(x)]; o.append(f"{k} a: {100*x.mean():+.0f} % ({100*(x<0).mean():.0f} % en pérdidas; {len(x)})")
    print(f"  {nom:30s}", " | ".join(o))
# noviembre de 1998: la regla no compraba (ECY por debajo de 1,5)
t = next(j for j, w in enumerate(sem) if w == pd.Timestamp("1998-11-06")); print("\n06-11-1998: ECY", round(EC[t], 2), "| sin vender 1/3/5/10:", [f"{100*en(quieto(t), k):+.0f}" for k in (1, 3, 5, 10)], "| entrando ese día y siguiendo las reglas:", [f"{100*en(sigue(t)[0], k):+.0f}" for k in (1, 3, 5, 10)])
