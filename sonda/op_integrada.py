import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_compras3 as Q
import numpy as np, pandas as pd, random, datetime as dt, integrada as X
T, AV, sem, EC, N, G, n1, Z = Q.T, Q.AV, Q.sem, Q.EC, Q.N, Q.G, Q.M.n1, Q.Z
g75, g85 = G.g75.values, G.g85.values; hoy = pd.read_csv("sonda/puntos_sinergias.csv").hoy.values
def corre(ini, k=0, modo=None, cap=10000.0, partes=1, hasta=None):
    t = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(ini)); n = N - k; g = lambda s: s[t + k:n + k]; v = [w.date() for w in sem[t:n]]; rend = [{q: T.RD[q][j + k] for q in T.RD} for j in range(t, n)]
    a = (v, g(T.EC), g(n1), g(AV), rend, cap); r = X.uno(*a, 0.0, sobre=g(T.SO), fondo=g(T.FO), previa=g(g75), modo=modo, partes=partes); res = Z.resultado(v, r)
    if partes == 1:
        s2, o2 = X.dos(*a, sobre=g(T.SO), fondo=g(T.FO), previa=g(g75), modo=modo); res["dif"] = max(abs(x / y - 1) for x, y in zip(s2, r["serie"]))
    return res, r, v
def linea(nom, f):
    z = [[f(i, k)[0] for k in range(4)] for i in T.INI]; print(f"{nom:44s} " + " | ".join(f"{x[0]['anual']:.2f} {x[0]['caida']:.1f} m{x[0]['mov']} {x[0]['final']:.0f}€" for x in z) + " || media 4 viernes " + " ".join(f"{np.mean([y['anual'] for y in x]):.2f}" for x in z) + f" | dif. entre programas {100*max(y.get('dif', 0) for x in z for y in x):.6f} %", flush=True)
linea("REGLAS DE HOY", lambda i, k: T.corre(i, punt=hoy, aviso=AV, k=k)); 
linea("INTEGRADA, solo 40 puntos", lambda i, k: corre(i, k)); linea("  ídem, en 3 meses", lambda i, k: corre(i, k, partes=3))
linea("INTEGRADA + tercio al 75 % siempre", lambda i, k: corre(i, k, "siempre")); linea("INTEGRADA + tercio al 75 % solo bolsa cara", lambda i, k: corre(i, k, "hueco"))
for m in (None, "siempre", "hueco"):
    for ini in ("1998-01-02",):
        r = corre(ini, 0, m); print(m, [f"{v:%m-%Y} {q} {x:.0f}" for v, h in zip(r[2], r[1]["hechos"]) for q, x in h if not q.startswith("aportación") and "sexto" not in q]); print("   sextos:", [f"{v:%m-%Y} {'+' if 'indexación' in q else '-'}" for v, h in zip(r[2], r[1]["hechos"]) for q, _ in h if "sexto" in q])
def anual(r):
    v = pd.Series(r[1]["serie"], pd.to_datetime(r[2])); f = pd.Series(0.0, v.index)
    for d, m in r[1]["flujos"][1:]: f[pd.Timestamp(d)] += m
    k = ((v - f) / v.shift(1)).fillna(1); return k.groupby(k.index.year).prod()
b = anual(T.corre("1998-01-02", punt=hoy, aviso=AV)); D = pd.DataFrame({"hoy": 100 * (b - 1)})
for nom, m in (("integrada", None), ("+tercio siempre", "siempre"), ("+tercio cara", "hueco")): D[nom] = 100 * (anual(corre("1998-01-02", 0, m)) - 1)
D["sp500"] = [100 * (np.prod([1 + T.RD["index"][j] for j, w in enumerate(sem) if w.year == y and j]) - 1) for y in D.index]; print(D.round(1).to_string())
# las 6 compras discutidas: euros de más o de menos por cada 10.000 euros, frente a no comprar ese día (con todas las reglas después)
S3 = Q.S3
class Esp(Q.Completa):
    def __init__(self, c, i=0, p=0): self.x = {k: 0.0 for k in ("pias", "tercio", "gamma", "index")}; self.x.update({b: c / 4 for b in S3["BLOQUES"]})
def sigue(t, p, clase):
    S3["Cartera"] = clase; S3["APORTE"] = 0.0; v = [w.date() for w in sem[t:]]; g = lambda s: s[t:]; return np.array(S3["simular"](v, g(T.EC), g(p * 40), g(AV), [{q: T.RD[q][j] for q in T.RD} for j in range(t, N)], 10000.0, 0.0, sobre=g(T.SO), fondo=g(T.FO), parte=g(p.astype(float)), ecymin=1.5)["serie"])
for u, g in ((75, g75), (85, g85)):
    comp, ult = [], -99
    for t in Q.M.pv:
        if g[t] and EC[t] >= 1.5:
            if t - ult > 26: comp.append(t)
            ult = t
    tot = {52: [], 156: [], 260: []}; print(f"\n{u} %: euros frente a no comprar, por 10.000 €")
    for t in comp:
        a, e = sigue(t, g, Q.Solo), sigue(t, g85, Esp) if u == 75 else sigue(t, g * 0, Esp); z = {k: a[k] - e[k] if len(a) > k else None for k in tot}
        for k in tot: tot[k] += [z[k]] if z[k] is not None else []
        print(f"   {sem[t]:%m-%Y} ECY {EC[t]:.2f}: 1 año {z[52] if z[52] is None else round(z[52])} | 3 años {z[156] if z[156] is None else round(z[156])} | 5 años {z[260] if z[260] is None else round(z[260])} | hasta hoy {a[-1]-e[-1]:.0f}")
    for k, l in tot.items(): print(f"   a {k//52} años: a favor {sum(x for x in l if x > 0):.0f} ({sum(x > 0 for x in l)}), en contra {sum(x for x in l if x < 0):.0f} ({sum(x < 0 for x in l)}), balance {sum(l):.0f}")
# historias inventadas: los dos programas tienen que coincidir
rnd = random.Random(5); peor = 0; n_ = 0
for h in range(3000):
    m = rnd.randint(150, 700); d0 = dt.date(2000, 1, 7) + dt.timedelta(weeks=rnd.randint(0, 200)); v = [d0 + dt.timedelta(weeks=j) for j in range(m)]; e = rnd.uniform(0, 4); ec, pu, av, so, fo, pr = [], [], [], [], [], []; P, A_, O, F, R7 = 0, 0, 1, "barato", 0
    for j in range(m):
        e = min(6, max(-1, e + rnd.gauss(0, .15))); P = rnd.choice((0, 45, 80, 20)) if rnd.random() < .06 else P; A_ = rnd.random() < .4 if rnd.random() < .05 else A_; O = rnd.random() < .6 if rnd.random() < .05 else O; F = rnd.choice(("caro", "barato")) if rnd.random() < .01 else F; R7 = rnd.random() < .5 if rnd.random() < .07 else R7
        ec.append(e); pu.append(P); av.append(A_ and not O); so.append(bool(O)); fo.append(F); pr.append(R7)
    rr = [{q: rnd.gauss(.001, .02) for q in ("index", "acwi", "tercio", "gamma") + X.BL} for _ in range(m)]; modo = rnd.choice((None, "siempre", "hueco")); cap = rnd.choice((6000., 10000., 80000.))
    a = X.uno(v, ec, pu, av, rr, cap, 0.0, sobre=so, fondo=fo, previa=pr, modo=modo)["serie"]; b2, _ = X.dos(v, ec, pu, av, rr, cap, sobre=so, fondo=fo, previa=pr, modo=modo); q = max(abs(x / y - 1) for x, y in zip(a, b2)); n_ += q > 1e-9; peor = max(peor, q)
print("\n3000 historias inventadas: distintas", n_, "peor diferencia", peor)

# cuándo actúa el tercio del 75 % si solo se usa con bolsa cara, en todos los inicios y viernes
vis = {}
for i in T.INI:
    for k in range(4):
        r = corre(i, k, "hueco")
        for v, h in zip(r[2], r[1]["hechos"]):
            for q_, _ in h:
                if q_ == "primer tercio": vis.setdefault(f"{v:%m-%Y}", set()).add((i[:4], k))
print("tercio con bolsa cara:", {a: len(b) for a, b in vis.items()}, "de 20 pruebas")
