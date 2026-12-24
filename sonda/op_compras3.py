"""¿Cambia la decisión del 75, 80 u 85 % cuando se siguen las reglas (con los pasos a ANTIFRÁGIL)? 0 consultas; solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_compras as M
import numpy as np, pandas as pd
T, S3, AV, sem, EC, N, Solo, Completa, Z = M.T, M.S3, M.AV, M.sem, M.EC, M.N, M.Solo, M.Completa, M.M.Z
G = pd.read_csv("sonda/puertas.csv", parse_dates=["viernes"]).set_index("viernes"); assert list(G.index) == sem
def corre(t, p, solo, anios=None, k=0):
    S3["Cartera"] = Solo if solo else Completa; S3["APORTE"] = 0.0 if solo else 1000.0; n = N - k if anios is None else min(N, t + 52 * anios + 1)
    v = [w.date() for w in sem[t:n]]; rend = [{q: T.RD[q][j + k] for q in T.RD} for j in range(t, n)]; g = lambda s: s[t + k:n + k]; r = S3["simular"](v, g(T.EC), g(p * 40), g(AV), rend, 10000.0, 0.0, sobre=g(T.SO), fondo=g(T.FO), parte=g(p.astype(float)), ecymin=1.5); return r, v
en = lambda s, a: s[52 * a] if len(s) > 52 * a else np.nan
for u in (75, 80, 85):
    p = G[f"g{u}"].values; comp, ult = [], -99
    for t in M.pv:
        if p[t] and EC[t] >= 1.5:
            if t - ult > 26: comp.append(t)
            ult = t
    A = [np.array(corre(t, p, True, 10)[0]["serie"]) / 10000 - 1 for t in comp]; Q = [M.quieto(t) for t in comp]
    print(f"\nRECUPERACIÓN {u} %: {len(comp)} compras", [f"{sem[t]:%m-%Y} {100*en(q,1):+.0f}/{100*en(a,1):+.0f}" for t, q, a in zip(comp, Q, A)], "(un año después: sin vender / con reglas)")
    for nom, L in (("sin vender", Q), ("con reglas", A)): print(f"   {nom:11s}", " | ".join(f"{k} a: {100*np.nanmean([en(s, k) for s in L]):+.0f} % ({sum(en(s, k) < 0 for s in L)} de {sum(en(s, k) == en(s, k) for s in L)} en pérdidas)" for k in (1, 3, 5, 10)), "| caen > 10 % en el año:", sum(s[1:53].min() < -.10 for s in L))
    o = []
    for ini in T.INI:
        t = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(ini)); z = [Z.resultado(v, r) for r, v in (corre(t, p, False, None, k) for k in range(4))]; o.append(f"{z[0]['anual']:.2f} (media {np.mean([x['anual'] for x in z]):.2f}, caída {z[0]['caida']:.1f})")
    print("   ESTRATEGIA COMPLETA, inicio 1998/2003/2009/2012/2015:", " | ".join(o))
