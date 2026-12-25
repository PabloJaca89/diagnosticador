"""Compra fuerte por tramos (petición del autor, 25-12-2026) frente a la compra de una vez. 0 consultas; solo resultados agregados."""
import sys, types
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
t = open("sonda/op_tabla.py", encoding="utf-8").read()
i, j = t.index("; _d = [V.subida_inflacion("), t.index('; EC = S["ecy"].values'); t = t[:i] + t[j:]
exec(compile(t[:t.index("def corre(ini,")], "op_tabla", "exec"))
q = pd.read_csv("pruebas/senales.csv").set_index("viernes"); assert list(q.index) == [f"{w:%Y-%m-%d}" for w in sem]
E_, P_, SB = q["ecy"].values, q["puntos"].values, (q["bajo40"] == 0).values
AV = (((q["sahm"] >= .5) | (q["infla6"] >= 2.5) & (q["infla"] > 3)) & (q["bajo40"] == 1)).values; AVP_ = ((q["sahm"] >= .5) & (q["bajo40"] == 1)).values
src = open("sonda/tramos_simulacion.py", encoding="utf-8").read()
def mod(*cs):
    s = src
    for a, b, k in cs: assert s.count(a) == k, (s.count(a), a); s = s.replace(a, b)
    m = types.ModuleType("v"); exec(compile(s, "v", "exec"), m.__dict__); return m
SI = "if compra or sobre[t]:"; N = lambda n: (("(3 - tramos)", f"({n} - tramos)", 1), ("tramos == 3", f"tramos == {n}", 1))
VAR = {"de una vez (publicada)": Z, "3 meses, 40 puntos o sobre su media": mod(), "3 meses seguidos": mod((SI, "if True:", 1)), "3 meses, solo con 40 puntos": mod((SI, "if compra:", 1)),
       "2 meses, 40 o media": mod(*N(2)), "6 meses, 40 o media": mod(*N(6))}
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
M = VAR["3 meses, 40 puntos o sobre su media"]
print("todo al S&P 500", [f"{corre(M, i, fondo='barato')[0]['anual']:.2f}" for i in INI], "sin aviso inflación", [f"{corre(M, i, av=AVP_)[0]['anual']:.2f}" for i in INI])
for nom, M_ in (("de una vez", Z), ("3 meses", M)):
    r, v = corre(M_, "1998-01-02")[1:]; x = nav(r, v); y = x.groupby(x.index.year).last(); y = y / y.shift(1).fillna(1) - 1; print("AÑOS", nom, {a: round(100 * b, 1) for a, b in y.items()})
    r, v = corre(M_, "1998-01-02", av=AVP_)[1:]; x = nav(r, v); y = x.groupby(x.index.year).last(); print("   2022 sin aviso de inflación", round(100 * (y[2022] / y[2021] - 1), 1))
# el dinero de cada compra, siguiendo después las reglas: sin Tercio, Gamma Global ni aportaciones
PV = [k for k, w in enumerate(sem) if Z.primer_viernes(w.date())]; cas, ult = [], -99
for k in PV:
    if P_[k] >= 40 and E_[k] >= 1.5:
        if k - ult > 26: cas.append(k)
        ult = k
for nom, M_ in (("de una vez", Z), ("3 meses", M)):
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
            c_ = P_[t] >= 40; hecha = hecha and c_; muy = E_[t] < 1.5
            if AV[t] and not c_:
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
