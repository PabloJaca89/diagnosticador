"""Comprobación 4: ¿qué evita comprar demasiado pronto (2001, 2008)? + amplitud a corto."""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
G = {t: g.set_index("fecha").sort_index() for t, g in df.groupby("ticker")}
ADJ = {t: g["adj"].astype(float).resample("W-FRI").last().dropna() for t, g in G.items()}
CLO = {t: g["close"].astype(float).resample("W-FRI").last().dropna() for t, g in G.items()}
FIN = ADJ["SPY"].index[-1] - pd.Timedelta(days=7)
ADJ = {t: s[s.index <= FIN] for t, s in ADJ.items()}; CLO = {t: s[s.index <= FIN] for t, s in CLO.items()}
tb = dg.fred("DTB3").resample("W-FRI").last().ffill(); caja_tb = (1 + tb / 100 * 7 / 360).cumprod()
bil = ADJ["BIL"]; caja = pd.concat([caja_tb[caja_tb.index < bil.index[0]] / caja_tb.asof(bil.index[0]) * bil.iloc[0], bil]).sort_index()
caja = caja[~caja.index.duplicated()]; r_caja = caja.pct_change()
baa = dg.fred("BAA10Y").resample("W-FRI").last().dropna()
sahm = dg.fred("SAHMREALTIME"); sahm.index = sahm.index + pd.offsets.MonthEnd(0) + pd.Timedelta(days=7); sahm_w = sahm.resample("W-FRI").last().ffill()
t10y3m = dg.fred("T10Y3M").resample("W-FRI").last()
vix = dg.cboe_indice("VIX"); vix3 = dg.cboe_indice("VIX3M"); rv = (vix.resample("W-FRI").last() / vix3.resample("W-FRI").last()).dropna()
sh = dg.shiller(); ecy_m = sh["ECY"].dropna(); ecy_m.index = pd.to_datetime(ecy_m.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)
spy_a, spy_c = ADJ["SPY"], CLO["SPY"]
OUT = {}
# señales de entrada semanales (sin veto)
filas = []
for w in spy_a.index:
    if w < pd.Timestamp("1997-12-31"):
        continue
    comun = dg.puerta_comun(baa.loc[:w], rv.loc[:w] if len(rv.loc[:w]) > 40 else None)
    comun["veto"] = False
    pu = dg.puerta_indice(spy_c.loc[:w], comun)
    e = ecy_m[ecy_m.index <= w]
    filas.append({"w": w, "tramo": pu["tramo"], "ecy": float(e.iloc[-1]) if len(e) else None})
C = pd.DataFrame(filas).set_index("w")
ma40 = spy_c.rolling(40).mean()
filtros = {
    "Sin filtro (como ahora)": pd.Series(True, index=C.index),
    "Crédito mejorando (Baa bajo su media de 40 sem.)": (baa < baa.rolling(40).mean()).reindex(C.index).ffill().fillna(False),
    "Tendencia recuperada (S&P 500 sobre su media de 40 sem.)": (spy_c > ma40).reindex(C.index).fillna(False),
    "Sin recesión (regla de Sahm < 0,5)": (sahm_w < 0.5).reindex(C.index).ffill().fillna(True),
    "Crédito o tendencia (uno de los dos)": ((baa < baa.rolling(40).mean()).reindex(C.index).ffill().fillna(False) | (spy_c > ma40).reindex(C.index).fillna(False)),
}
techo = lambda e: 0 if e is None or e < 1.5 else 1 / 3 if e < 3 else 2 / 3 if e < 4.5 else 1  # noqa
plan = {}
for nom, f in filtros.items():
    inv, ser, entradas = 0.0, {}, []
    for w, x in C.iterrows():
        obj = techo(x["ecy"]) * x["tramo"] / 3 if f.get(w, False) else 0
        if obj > inv:
            entradas.append((str(w.date()), round(obj, 2)))
            inv = obj
        ser[w] = inv
    s = pd.Series(ser)
    r = (s.shift(1) * spy_a.pct_change().reindex(s.index) + (1 - s.shift(1)) * r_caja.reindex(s.index).fillna(0)).dropna()
    v = (1 + r).cumprod(); a = len(r) / 52.18; ex = r - r_caja.reindex(r.index).fillna(0)
    # rentabilidad del dinero metido: S&P 500 desde cada entrada hasta hoy y a 1 año
    plan[nom] = {"cagr": round(100 * (v.iloc[-1] ** (1 / a) - 1), 2), "vol": round(100 * r.std() * np.sqrt(52), 2),
                 "sharpe": round(float(ex.mean() / ex.std() * np.sqrt(52)), 2), "max_caida": round(100 * (v / v.cummax() - 1).min(), 1),
                 "entradas": [(d, o, round(100 * (spy_a.asof(pd.Timestamp(d) + pd.Timedelta(days=364)) / spy_a.asof(pd.Timestamp(d)) - 1), 1)) for d, o in entradas]}
OUT["plan_filtros"] = plan
# rentabilidad a 1 año de cada semana con entrada abierta, según filtro
fwd52 = spy_a.shift(-52) / spy_a - 1
tab = {}
for nom, f in filtros.items():
    msk = (C["tramo"] >= 1) & f.reindex(C.index).fillna(False)
    x = fwd52.reindex(C.index)[msk].dropna()
    tab[nom] = {"semanas": int(msk.sum()), "f52": round(100 * x.mean(), 1) if len(x) else None,
                "f52_neg_%": round(100 * (x < 0).mean(), 0) if len(x) else None,
                "peor_f52": round(100 * x.min(), 1) if len(x) else None}
OUT["entrada_semanas"] = tab

# ---- Amplitud a corto: rentabilidad posterior del S&P 500
D = {t: G[t]["close"].astype(float) for t in dg.SECTORES_DIARIO_T if t in G} if hasattr(dg, "SECTORES_DIARIO_T") else None
import bloques
dd = {t: G[t]["close"].astype(float) for t in bloques.SECTORES if t in G}
serie, _ = bloques.amplitud_sectores_50(dd)
spy_d = G["SPY"]["adj"].astype(float)
f = {h: spy_d.shift(-h) / spy_d - 1 for h in (21, 63, 252)}
sen = serie <= 2 / 11 * 100 + 0.01
sen = sen.reindex(spy_d.index).fillna(False)
# primer día de cada aviso tras 20 sesiones sin aviso
ep = sen & ~sen.rolling(20, min_periods=1).max().shift(1).fillna(0).astype(bool)
am = {}
for nom, m in (("todos los días en zona de suelo", sen), ("primer día de cada aviso", ep), ("todos los días", pd.Series(True, index=spy_d.index))):
    am[nom] = {"dias": int(m.sum()), **{f"f{h}": round(100 * f[h][m].dropna().mean(), 1) for h in f},
               **{f"neg{h}_%": round(100 * (f[h][m].dropna() < 0).mean(), 0) for h in f}}
OUT["amplitud_corto"] = am
OUT["amplitud_avisos"] = [str(d.date()) for d in ep[ep].index]
json.dump(OUT, open("sonda/retro4.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
