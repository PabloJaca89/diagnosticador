"""Rentabilidad, volatilidad y sus ratios de TODAS las versiones de la estrategia, con los mismos datos. 0 consultas; solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_integrada as I
import numpy as np, pandas as pd, datetime as dt
T, AV, sem, EC, N, G, X, Z = I.T, I.AV, I.sem, np.asarray(I.EC, float), I.N, I.G, I.X, I.Z
C = pd.read_csv("pruebas/senales.csv", parse_dates=["viernes"]).set_index("viernes"); K = ["salidas", "estres_extremo", "media200", "credito_giro", "liquidez", "cap_largo", "vix_contango", "confirmacion"]
vieja = sum(C[k].astype(int) * p for k, p in zip(K, (29, 14, 14, 12, 12, 10, 5, 4))).values; hoy, n1 = I.hoy, I.n1; SO = np.asarray(T.SO); cero = np.zeros(N, int)
px = T.o.clo.reindex(sem); dist = (T.o.clo / T.o.clo.rolling(40).mean() - 1).reindex(sem).ffill().fillna(0).values
P = pd.read_csv("sonda/puntos_sinergias.csv"); ns = P.ns.values; import op_sinergias as Si
def trozo(ini, k): t = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(ini)); n = N - k; return t, n, [w.date() for w in sem[t:n]], [{q: T.RD[q][j + k] for q in T.RD} for j in range(t, n)], (lambda s: s[t + k:n + k])
def base(p, av=AV, ec=EC):
    def f(i, k): t, n, v, R, g = trozo(i, k); r = Z.simular(v, g(ec), g(p), g(av), R, 10000.0, 0.0, sobre=g(SO), fondo=g(T.FO)); return r["serie"], r["flujos"], v
    return f
def integ(p, modo=None, partes=1, ec=EC):
    def f(i, k): t, n, v, R, g = trozo(i, k); r = X.uno(v, g(ec), g(p), g(AV), R, 10000.0, 0.0, sobre=g(SO), fondo=g(T.FO), previa=g(G.g75.values), modo=modo, partes=partes); return r["serie"], r["flujos"], v
    return f
def mitades(i, k): r = Si.corre(i, n1, parte=np.where(ns == 2, 1.0, np.where(ns == 1, .5, 0.0)), k=k); return r[1]["serie"], r[1]["flujos"], r[2]
def pesos(regla, n_pasos):
    """Peso objetivo de la indexación (sobre el total) y pasos para llegar; Tercio y Gamma Global fijos."""
    def f(i, k):
        t, n, v, R, g = trozo(i, k); c = Z.Cartera(10000.0); s, fl, est = [], [(v[0], 10000.0)], {}; e, d_ = g(EC), g(dist)
        for j, d in enumerate(v):
            if j: c.crece(R[j])
            if Z.primer_viernes(d):
                o = regla(e[j], d_[j], c, est)
                if d.month in (3, 10):
                    if o and o > c.x["index"] / c.total(): c.x["index"] += 999.0
                    else: c.al_bloque_menor(1000.0)
                    fl.append((d, 1000.0))
                if o is None: est["n"] = 0
                else:
                    dif = min(o, .999) * c.total() - c.x["index"]
                    if est.get("o") != o: est.update(o=o, n=0)
                    if abs(dif) > (.1 * c.total() if est["n"] >= n_pasos else 0):
                        m = abs(dif) / max(1, n_pasos - est["n"]); m = min(m, c.anti() if dif > 0 else c.x["index"])
                        if m >= 1001: (c.anti_a_index(m) if dif > 0 else c.index_a_anti(m))
                    est["n"] += 1
            s.append(c.total())
        return s, fl, v
    return f
def tend(e, d, c, est): est["d"] = "f" if d <= -.05 else "d" if d >= .05 else est.get("d", "d"); return .8 if est["d"] == "d" else .3
def quieto(pieza):
    def f(i, k): t, n, v, R, g = trozo(i, k); x = [0.0 if not j else (R[j][pieza] if pieza != "anti" else np.mean([R[j][b] for b in Z.BLOQUES])) for j in range(len(v))]; return list(10000 * np.cumprod(1 + np.array(x))), [(v[0], 10000.0)], v
    return f
def mide(s, fl, v, i, k):
    f = {}
    for d, a in fl[1:]: f[d] = f.get(d, 0) + a
    r = np.array([(s[j] - f.get(v[j], 0)) / s[j - 1] - 1 for j in range(1, len(s))]); t = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(i)); L = np.array([T.RD["gamma"][t + j + k] for j in range(1, len(s))])
    an = (v[-1] - v[0]).days / 365.25; ix = np.cumprod(1 + r); a = 100 * (ix[-1] ** (1 / an) - 1); vol = 100 * r.std(ddof=1) * 52 ** .5; m4 = np.array([ix[j] / ix[j - 4] - 1 for j in range(4, len(ix), 4)]); vm = 100 * m4.std(ddof=1) * 13 ** .5
    ix0 = np.concatenate([[1], ix]); dd = 100 * (ix0 / np.maximum.accumulate(ix0) - 1).min(); x = r - L; sh = x.mean() / x.std(ddof=1) * 52 ** .5; return a, vol, a / vol, sh, dd, a / -dd, a / vm
V = {"PROPUESTA (integrada, 40 puntos)": integ(n1), "Reglas de hoy": base(hoy), "Reglas del 23-12 (tabla antigua)": base(vieja), "Hoy + compra fuerte con la tabla de hoy": integ(hoy), "Propuesta en 3 meses": integ(n1, partes=3), "Tabla nueva sin compra fuerte": base(n1), "Mitad con 1 sinergia, resto con 2": mitades,
     "Propuesta + tercio al 75 %": integ(n1, "siempre"), "Propuesta + tercio 75 % solo cara": integ(n1, "hueco"), "Todo al 80 %": integ(G.g80.values * 40), "Todo al 75 %": integ(G.g75.values * 40), "Sin puntuación (sencilla)": base(cero), "Sin aviso de inflación": base(hoy, np.asarray(T.AVP)),
     "Hoy sin salir por muy cara": base(hoy, ec=np.maximum(EC, 1.5)), "Hoy sin aviso de venta": base(hoy, np.zeros(N, bool)), "Valoración + munición 70/0": pesos(lambda e, d, c, est: .7 if e > 2.5 else 0.0 if e < 1.5 else None, 6), "Tendencia con colchón 80/30": pesos(tend, 1), "S&P 500 sin vender": quieto("index"), "Solo ANTIFRÁGIL": quieto("anti")}
print("cada celda: anual / volatilidad / anual÷volatilidad / Sharpe / peor caída / anual÷caída / anual÷volatilidad de 4 semanas; media de 4 viernes")
tab = {}
for nom, f in V.items():
    z = np.array([np.mean([mide(*f(i, k), i, k) for k in range(4)], axis=0) for i in T.INI]); tab[nom] = z
    print(f"{nom:40s} " + " | ".join(f"{a:.1f} {b:.1f} {c:.3f} {d:.3f} {e:.0f} {g:.2f} {h:.3f}" for a, b, c, d, e, g, h in z) + f" || medias {z[:,2].mean():.3f} {z[:,3].mean():.3f} {z[:,5].mean():.3f} {z[:,6].mean():.3f}", flush=True)
for q, nom in ((2, "anual/volatilidad"), (3, "Sharpe"), (5, "anual/caída"), (6, "anual/volat. 4 semanas")):
    print(nom, "orden por inicio:", [[a[:26] for a in sorted(tab, key=lambda z: -tab[z][i][q])[:6]] for i in (0, 1, 2, 3, 4)])
