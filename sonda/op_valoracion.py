"""Tabla «Qué habría pasado» y sus notas con la puntuación aprobada el 25-12-2026 (desde 50 puntos no se vende; ECY por encima de 5, 50 puntos). 0 consultas; solo resultados agregados."""
import sys, types
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
t = open("sonda/op_tabla.py", encoding="utf-8").read()
i, j = t.index("; _d = [V.subida_inflacion("), t.index('; EC = S["ecy"].values'); t = t[:i] + t[j:]
exec(compile(t[:t.index("def corre(ini,")], "op_tabla", "exec"))
q = pd.read_csv("pruebas/senales.csv").set_index("viernes"); assert list(q.index) == [f"{w:%Y-%m-%d}" for w in sem]
E_, P_, SB = q["ecy"].values, q["puntos"].values, (q["bajo40"] == 0).values
AV = (((q["sahm"] >= .5) | (q["infla6"] >= 2.5) & (q["infla"] > 3)) & (q["bajo40"] == 1)).values; AVP_ = ((q["sahm"] >= .5) & (q["bajo40"] == 1)).values
src = open("pruebas/simulacion.py", encoding="utf-8").read()
def mod(*cs):
    s = src
    for a, b, k in cs: assert s.count(a) == k, (s.count(a), a); s = s.replace(a, b)
    m = types.ModuleType("v"); exec(compile(s, "v", "exec"), m.__dict__); return m
N = lambda n: (("(3 - tramos)", f"({n} - tramos)", 1), ("tramos == 3", f"tramos == {n}", 1))
VAR = {"3 meses (las reglas)": Z, "de una vez": mod(*N(1)), "sin el límite del ECY en 5": mod(("puntos[t] < 50      #", "(puntos[t] < 50 or ecy[t] > 5 and puntos[t] < 60)      #", 1))}
INI = ["1998-01-02", "2003-01-03", "2009-01-02", "2012-01-06", "2015-01-02"]
def corre(M, ini, k=0, fondo="dólar", av=AV):
    i = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(ini)); n = len(sem) - k; v = [w.date() for w in sem[i:n]]; rend = [{x: RD[x][t + k] for x in RD} for t in range(i, n)]
    r = M.simular(v, E_[i:n], P_[i:n], av[i:n], rend, 10000.0, 0.0, sobre=SB[i:n], fondo=FO[i:n] if fondo == "dólar" else [fondo] * (n - i)); return M.resultado(v, r), r, v
def nav(r, v):
    ap = {}
    for d, x in r["flujos"][1:]: ap[d] = ap.get(d, 0) + x
    ix = [1.0]
    for k in range(1, len(v)): ix.append(ix[-1] * (r["serie"][k] - ap.get(v[k], 0)) / r["serie"][k - 1])
    return pd.Series(ix, pd.to_datetime(v))
for nom, M in VAR.items():
    o_ = []
    for i in INI:
        z, r, v = corre(M, i); x = nav(r, v); vol = 100 * x.pct_change().std() * 52 ** .5; md = np.mean([corre(M, i, k)[0]["anual"] for k in range(4)])
        o_.append(f"{z['anual']:.2f} {z['caida']:.1f} m{z['mov']} {z['final']:.0f}€ vol {vol:.1f} r {z['anual']/vol:.2f} m4 {md:.2f}")
    print(f"VAR {nom:<38}", " | ".join(o_), flush=True)
    r, v = corre(M, "1998-01-02")[1:]; print("   ", [(f"{d:%m-%Y}", a) for d, h in zip(v, r["hechos"]) for a, _ in h if a in ("compra fuerte", "vuelta", "venta")])
M = Z
print("todo al S&P 500", [f"{corre(M, i, fondo='barato')[0]['anual']:.2f}" for i in INI], "sin aviso inflación", [f"{corre(M, i, av=AVP_)[0]['anual']:.2f}" for i in INI])
for nom, M_ in (("de una vez", VAR["de una vez"]), ("3 meses", M), ("sin límite", VAR["sin el límite del ECY en 5"])):
    r, v = corre(M_, "1998-01-02")[1:]; x = nav(r, v); y = x.groupby(x.index.year).last(); y = y / y.shift(1).fillna(1) - 1; print("AÑOS", nom, {a: round(100 * b, 1) for a, b in y.items()})
    r, v = corre(M_, "1998-01-02", av=AVP_)[1:]; x = nav(r, v); y = x.groupby(x.index.year).last(); print("   2022 sin aviso de inflación", round(100 * (y[2022] / y[2021] - 1), 1))
# el dinero de cada compra, siguiendo después las reglas: sin Tercio, Gamma Global ni aportaciones
PV = [k for k, w in enumerate(sem) if Z.primer_viernes(w.date())]; cas, ult = [], -99
for k in PV:
    if P_[k] >= 60:
        if k - ult > 26: cas.append(k)
        ult = k
for nom, M_ in (("de una vez", VAR["de una vez"]), ("3 meses", M), ("sin límite", VAR["sin el límite del ECY en 5"])):
    M_.APORTE = 0.0; C0 = M_.Cartera
    class So(C0):
        def __init__(s, c, i=0, p=0): s.x = {a: 0.0 for a in ("index", "pias", "tercio", "gamma")}; s.x.update({b: c / 4 for b in M_.BLOQUES})
    M_.Cartera = So; g = {52: [], 156: [], 260: [], 520: []}
    for k in cas:
        v = [w.date() for w in sem[k:]]; s = M_.simular(v, E_[k:], P_[k:], AV[k:], [{x: RD[x][t] for x in RD} for t in range(k, len(sem))], 10000.0, 0.0, sobre=SB[k:], fondo=FO[k:])["serie"]
        for h in g:
            if len(s) > h: g[h].append((f"{sem[k]:%m-%Y}", round(100 * (s[h] / 1e4 - 1), 1)))
    print("COMPRAS", nom, {h // 52: (len(l), round(np.mean([b for _, b in l]), 1), "en pérdidas", sum(b < 0 for _, b in l)) for h, l in g.items()}, g[52])
    M_.Cartera = C0; M_.APORTE = 1000.0
# fila «Aviso de venta» del panel: solo S&P 500 y letras, dólares
us = o.adj.reindex(S.index).ffill().pct_change().fillna(0).values; let = (o.csv1("DTB3").resample("W-FRI").last().ffill().reindex(S.index).ffill() / 5200).values
def solo(ini, tr):
    k = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(ini)); x, y, pp, hh, ff, hecha, ser = 1.0, 0.0, 0, 0, 0, False, []
    for t in range(k, len(sem)):
        if t > k: x *= 1 + us[t]; y *= 1 + let[t]
        if Z.primer_viernes(sem[t].date()):
            c_ = P_[t] >= 60; hecha = hecha and c_; muy = E_[t] < 1.5
            if AV[t] and P_[t] < 50:
                ff = 0
                if hh: pp = hh = 0
                if pp < 2: m = x / (2 - pp); x -= m; y += m * .999; pp += 1
            elif (ff or c_ and not hecha) and not muy:
                pp = hh = 0
                if c_ or SB[t]:
                    m = y / (tr - ff); y -= m; x += m * .999; ff += 1
                    if ff == tr: ff, hecha = 0, c_
            else:
                ff = 0
                if pp and SB[t]:
                    m = y / (3 - hh); y -= m; x += m * .999; hh += 1
                    if hh == 3: pp = hh = 0
        ser.append(x + y)
    s = pd.Series(ser); return f"{100 * (s.iloc[-1]) ** (365.25 / (sem[-1] - sem[k]).days) - 100:.2f} {100 * (s / s.cummax() - 1).min():.1f}"
for ini in ("1998-01-02", "2012-01-06"): print("AVISO", ini[:4], "de una vez", solo(ini, 1), "| 3 meses", solo(ini, 3))

import prueba_ordenes as Q
for i in INI:
    k = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(i)); v = [w.date() for w in sem[k:]]
    x = pd.Series(1 + np.r_[0.0, RD["index"][k + 1:]], index=S.index[k:]).cumprod(); print("SP500", i[:4], f"{100 * (x.iloc[-1] ** (365.25 / (x.index[-1] - x.index[0]).days) - 1):.3f} {100 * (x / x.cummax() - 1).min():.3f}")
    z = corre(Z, i)[0]; print("TABLA", i[:4], f"{z['anual']:.3f} {z['caida']:.3f}")
    for cap in (10000.0, 100000.0):
        n, mal, _ = Q.seguir(reglas, v, [float(a) for a in E_[k:]], [int(a) for a in P_[k:]], [bool(a) for a in AV[k:]], [bool(a) for a in SB[k:]], cap, 1, r=[{a: RD[a][t] for a in RD} for t in range(k, len(sem))]); print("WEB", i[:4], cap, "órdenes", n, "distintas", len(mal))
    print("MOV", i[:4], [(f"{d:%m-%Y}", a) for d, h in zip(v, corre(Z, i)[1]["hechos"]) for a, _ in h if not a.startswith("aport")])
A = o.adj.reindex(o.W).ffill(); T = pd.DataFrame({"r12": A.shift(-52) / A - 1, "r36": A.shift(-156) / A - 1, "ca": [A.iloc[k + 1:k + 53].min() / A.iloc[k] - 1 if k + 52 < len(A) else np.nan for k in range(len(A))]}).reindex(S.index)
T["ideal"] = ((T.r12 > 0) & (T.r36 > 0) & (T.ca > -.10)).where(T.r36.notna()).astype(float); z_ = q.set_index(S.index); c_ = (z_.confirmacion > 0) | (z_.cap_largo > 0); su = (z_.hundimiento > 0) & (z_.recuperacion == 15) & c_
def l(nom, m):
    z = T[m]; print(f"PANEL {nom:<22} semanas {int((m & T.r12.notna()).sum())} | 12 m {100*z.r12.mean():+.1f} | negativos {100*(z.r12.dropna()<0).mean():.1f} | caen >10 {100*(z.ca.dropna()<-.10).mean():.1f} | ideal {100*z.ideal.mean():.1f}")
for a, b in ((60, 100), (50, 59), (35, 49), (15, 34), (0, 14)): l(f"{a}-{b}", pd.Series((P_ >= a) & (P_ <= b), S.index))
for nom, m in (("todas", c_ | True), ("ECY < 1,5", z_.ecy < 1.5), ("1,5-2,5", (z_.ecy >= 1.5) & (z_.ecy <= 2.5)), ("2,5-5", (z_.ecy > 2.5) & (z_.ecy <= 5)), ("> 5", z_.ecy > 5), ("hundimiento", z_.hundimiento > 0), ("recuperación", z_.recuperacion == 15), ("suelo", su), ("suelo y tendencia", su & (z_.confirmacion > 0)), ("suelo y capitulación", su & (z_.cap_largo > 0))): l(nom, m)
# 1960-1997, con el límite del ECY en 5 (sin suelo completo: no hay amplitud)
u = open("sonda/op_tabla.py", encoding="utf-8").read(); u = u[u.index("# --- 1960-1997"):]
exec(compile("AV0 = AV\n" + u, "larga", "exec"), globals()); print("LARGA con límite 5:")
assert u.count("av = sh.get(p2, 0) >= .5 and not so;") == 1; exec(compile(u.replace("av = sh.get(p2, 0) >= .5 and not so;", "av = sh.get(p2, 0) >= .5 and not so and not e > 5;"), "larga5", "exec"), globals())
