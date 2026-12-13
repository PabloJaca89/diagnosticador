# Petición de Pablo (13-12-2026): como retro_cartera13.py, con ANTIFRÁGIL un 25 % peor (rentabilidad anual media de cada componente un 25 % menor).
# ¿y si las crisis de 2000-03 y 2007-09 hubieran sido como las de 2020 y 2022, sin señal de venta?
# Método: en cada activo (S&P 500 en euros, Tercio, market neutral, DBMFE) la caída del pico al suelo de la crisis original
# (S&P 500 en euros: 08-09-2000 → 07-03-2003 y 15-06-2007 → 06-03-2009) se sustituye por lo que hizo ese mismo activo en la crisis
# equivalente (14-02-2020 → 20-03-2020 y 31-12-2021 → 17-06-2022), repartido por igual entre las semanas (se conservan los vaivenes).
# La recuperación posterior (mismo número de semanas tras el suelo) se reduce en lo mismo, de modo que al final de ella cada activo
# vuelve a su valor real: el resto de la historia (y el final en 11-2026) no cambia. Sin señal de venta desde el pico hasta fin de 2003 y
# fin de 2009. ECY recalculado con el precio nuevo (rentabilidad CAPE estimada = ECY + tipo real de Shiller: bono a 10 años − inflación
# media de 10 años). La puntuación de compra se deja como fue.
import os, sys, json
os.environ["RECORTE"] = "0.5"; sys.argv = ["x"]
src = open("sonda/retro_cartera6.py").read(); src = src[:src.index('OUT = {"recorte"')]
ns = {}; exec(compile(src, "r6", "exec"), ns)
import numpy as np, pandas as pd
RECUPERA = os.environ.get('RECUPERA', '1') == '1'
sim, medir, f0, semw, PXW0, R0 = ns["sim"], ns["medir"], ns["f"], ns["semw"], ns["PXW"].copy(), {k: v.copy() for k, v in ns["R"].items()}
CRISIS = [("2000-09-08", "2003-03-07", "2020-02-14", "2020-03-20"), ("2007-06-15", "2009-03-06", "2021-12-31", "2022-06-17")]
def ts(x): return pd.Timestamp(x)
def transplantar(r, crisis):          # r: rentabilidades semanales (índice semw)
    lr = np.log1p(r.astype(float)).copy()
    for p, s, ap, as_ in crisis:
        p, s, ap, as_ = map(ts, (p, s, ap, as_))
        dec = (lr.index > p) & (lr.index <= s); n = dec.sum()
        rec_idx = lr.index[lr.index > s][:n]
        orig = lr[dec].sum(); ana = lr[(lr.index > ap) & (lr.index <= as_)].sum()
        d = ana - orig
        lr[dec] += d / n
        if RECUPERA: lr[rec_idx] -= d / len(rec_idx)
    return np.expm1(lr)
def escenario(crisis, sin_venta):
    rsp = PXW0.pct_change().fillna(0.0)
    rsp2 = transplantar(rsp, crisis)
    PX2 = PXW0.iloc[0] * (1 + rsp2).cumprod(); PX2.iloc[0] = PXW0.iloc[0]
    R2 = {k: transplantar(v.reindex(semw).fillna(0.0), crisis) for k, v in R0.items()}
    f2 = f0.copy()
    ratio = PX2 / PXW0
    gs = pd.read_csv("sonda/cartera/fred_GS10.csv", index_col=0, parse_dates=True).iloc[:, 0]
    cpi = pd.read_csv("sonda/cartera/fred_CPIAUCSL.csv", index_col=0, parse_dates=True).iloc[:, 0]
    real = (gs - 100 * ((cpi / cpi.shift(120)) ** (1 / 10) - 1)).dropna()
    real.index = real.index + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)
    real_w = real.resample("W-FRI").last().reindex(semw, method="ffill")
    ey = f2["ecy"] + real_w
    f2["ecy"] = f2["ecy"] + ey * (1 / ratio - 1)
    for a, b in sin_venta: f2.loc[ts(a):ts(b), "aviso_venta"] = 0
    return PX2, R2, f2, ratio
t_ini = 37.74 / 78.1
PE = {"sinGA": {"A": 0.5, "D": 0.5}, "GAletras": {"A": 1/3, "D": 1/3, "L": 1/3}}
LET0 = ns["LET"].copy()
def peor(r, x=0.25):
    g = float((1 + r).prod()) ** (52.18 / len(r)) - 1
    c = ((1 + (1 - x) * g) / (1 + g)) ** (1 / 52.18)
    return (1 + r) * c - 1
def correr(nv, PX, R, f):
    ns["PXW"] = PX; ns["f"] = f
    for k in R: ns["R"][k] = peor(R[k]) if k in ("A", "D") else R[k]
    ns["LET"] = peor(LET0)
    pe = PE[nv]; ini = {"T": t_ini, **{k: (1 - t_ini) * q for k, q in pe.items()}}
    ev = []; reg = []
    s, fl = sim(True, 10000, ev=ev, registro=reg, minimo=1001, destino_venta="anti", peso=pe, inicial=ini)
    res, ix, v = medir(s, fl)
    an = {}
    for y in range(1998, 2027):
        m = ix[ix.index.year == y]; i0 = float(ix[ix.index.year == y - 1].iloc[-1]) if y > 1998 else 1.0
        an[y] = round(100 * (float(m.iloc[-1]) / i0 - 1), 1)
    B = pd.DataFrame(reg).set_index("fecha")
    return res, ix, v, an, ev, B
def ref_sp(PX, f):
    v = 0.0; serie = []; fl = []
    for i, w in enumerate(semw):
        if i > 0: v *= PX[w] / PX[semw[i - 1]]
        if i == 0 or w.month != semw[i - 1].month:
            a = f0.at[w, "aporte_formula"] + (10000 if i == 0 else 0); fl.append((w, a)); v += a
        serie.append(v)
    return medir(pd.Series(serie, index=semw), fl)
PX2, R2, f2, ratio = escenario(CRISIS, [("2000-09-08", "2003-12-31"), ("2007-06-15", "2009-12-31")])
out = {"comprobacion": {}}
for nombre, px in (("orig", PXW0), ("esc", PX2)):
    for p, s, *_ in CRISIS:
        out["comprobacion"][f"{nombre} S&P {p}->{s}"] = round(100 * (px[ts(s)] / px[ts(p)] - 1), 1)
    out["comprobacion"][f"{nombre} S&P final/inicio"] = round(float(px.iloc[-1] / px.iloc[0]), 3)
out["comprobacion"]["ECY esc min/max 2000-2010"] = [round(float(f2.ecy["2000":"2010"].min()), 2), round(float(f2.ecy["2000":"2010"].max()), 2)]
out["comprobacion"]["ECY esc trimestral"] = {str(k.date()): round(float(x), 2) for k, x in f2.ecy.resample("QE").last()["2000":"2010"].items()}
for nv in ("sinGA", "GAletras"):
    for nombre, (PX, R, f) in (("Real", (PXW0, R0, f0)), ("Escenario", (PX2, R2, f2))):
        res, ix, v, an, ev, B = correr(nv, PX, R, f)
        tot = B.sum(axis=1)
        pesos = {str(d.date()): {"SP": round(100 * B.loc[d, "SP"] / tot[d]), "T": round(100 * B.loc[d, "T"] / tot[d]), "anti": round(100 * (tot[d] - B.loc[d, "SP"] - B.loc[d, "T"]) / tot[d])}
                 for d in [B.index[B.index <= ts(x)][-1] for x in ("2000-09-08", "2003-03-07", "2007-06-15", "2009-03-06")]}
        out[f"{nv} | {nombre}"] = {"final": res["valor_final"], "aportado": res["aportado"], "TIR": res["TIR_%"], "dd": res["peor_caida_%"], "fecha_dd": res["fecha_peor"],
            "tramos": res["tramos_%"], "peores": sorted(an.items(), key=lambda t: t[1])[:3], "anios": an, "mov": len(ev),
            "mov_crisis": [(str(w.date()), t, round(x)) for w, t, x in ev if ts("2000-01-01") <= w <= ts("2004-12-31") or ts("2007-01-01") <= w <= ts("2010-12-31")],
            "pesos": pesos, "serie": {str(d.date())[:7]: round(float(x)) for d, x in v.items()}}
        print(nv, nombre, res["valor_final"], res["TIR_%"], res["peor_caida_%"], res["fecha_peor"], sorted(an.items(), key=lambda t: t[1])[:3], len(ev))
for nombre, (PX, f) in (("Real", (PXW0, f0)), ("Escenario", (PX2, f2))):
    res, ix, v = ref_sp(PX, f)
    out[f"S&P sin vender | {nombre}"] = {"final": res["valor_final"], "TIR": res["TIR_%"], "dd": res["peor_caida_%"], "fecha_dd": res["fecha_peor"], "serie": {str(d.date())[:7]: round(float(x)) for d, x in v.items()}}
    print("S&P sin vender", nombre, res["valor_final"], res["TIR_%"], res["peor_caida_%"], res["fecha_peor"])
json.dump(out, open(f"sonda/cartera/resultado15{'' if RECUPERA else '_permanente'}_recorte0.5.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out["comprobacion"], indent=0)[:3000])
