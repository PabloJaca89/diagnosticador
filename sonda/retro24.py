"""Comprobación 24 (herramienta frente a aportaciones periódicas, sin vender nunca) (pesos enteros definitivos y franjas de color de Pablo) (la entrada separada en sus 4 señales, sin capitulación a corto): puntuación sobre 100 con todas las señales vinculantes (idea de Pablo, 07-12-2026).
Resultado «ideal» de una semana (definición de Pablo): S&P 500 positivo a 12 meses Y a 3 años, y sin caídas de más del 10 % en los 12 meses
siguientes (incluye los 6). Eficacia de cada señal = probabilidad de resultado ideal cuando está activa − probabilidad en una semana cualquiera
del mismo periodo. Peso = eficacia positiva, normalizada a 100. Todo con datos conocidos en cada semana (percentiles con la historia hasta esa fecha)."""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
g = df[df.ticker == "SPY"].set_index("fecha").sort_index()
spy_d_adj, spy_d = g["adj"].astype(float), g["close"].astype(float)
adj = spy_d_adj.resample("W-FRI").last().dropna(); clo = spy_d.resample("W-FRI").last().dropna()
FIN = adj.index[-1] - pd.Timedelta(days=7); adj, clo = adj[adj.index <= FIN], clo[clo.index <= FIN]
W = adj.index
vix_d = dg.cboe_indice("VIX"); vix3_d = dg.cboe_indice("VIX3M")
vix_w = vix_d.resample("W-FRI").last().reindex(W).ffill()
ratio_w = (vix_d.resample("W-FRI").last() / vix3_d.resample("W-FRI").last()).dropna()
baa_w = dg.fred("BAA10Y").resample("W-FRI").last().dropna()
sh = dg.shiller(); ecy = sh["ECY"].dropna(); ecy.index = pd.to_datetime(ecy.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)
ecy_w = ecy.resample("W-FRI").last().reindex(W).ffill()
def exp_pct(s):
    return s.expanding(min_periods=104).rank(pct=True) * 100
S = pd.DataFrame(index=W)
# 1) Salidas de fondos (Fed Z.1), umbral 20 mil M$ de dic-2018 + inflación, vigente desde la publicación hasta la siguiente
fq = (dg.fred("BOGZ1FA653064100Q").add(dg.fred("BOGZ1FA563064100Q"), fill_value=0) / 4 / 1000); fq.index = fq.index + pd.offsets.QuarterEnd(0)
ipc = dg.fred("CPIAUCSL").resample("QE").mean(); um = (20 * ipc / float(ipc[ipc.index <= "2018-12-31"].iloc[-1])).reindex(fq.index).ffill()
sal = pd.Series(np.nan, index=W)
for q in fq.index:
    pub = q + pd.Timedelta(days=72)
    sal[(W >= pub)] = float(fq[q] <= -um[q]) if pd.notna(um[q]) else np.nan
S["salidas"] = sal.fillna(0).astype(bool)
# 2) Capitulación a largo: media de (100 − pct ECY), (100 − pct VIX), pct distancia a la media de 200 semanas < 20
dist200 = (clo / clo.rolling(200).mean() - 1)
sent_ecy = ((100 - exp_pct(ecy_w)) + (100 - exp_pct(vix_w)) + exp_pct(dist200)) / 3
S["cap_largo"] = (sent_ecy < 20).fillna(False)
# 3) Entrada (tramos) y 4) confirmación
tr, pts, comp = [], [], []
for w in W:
    rv = ratio_w.loc[:w]
    com = dg.puerta_comun(baa_w.loc[:w], rv if len(rv) > 40 else None)
    pu = dg.puerta_indice(clo.loc[:w], com)
    tr.append(pu["tramo"]); pts.append(pu["puntos"])
    comp.append((bool(pu["ma200"]), bool(com["credito"]), bool(com["vix"]), bool(pu["rsi"])))
S["tramo"] = tr; S["entrada"] = S["tramo"] >= 1
S["media200"] = [x[0] for x in comp]; S["credito_giro"] = [x[1] for x in comp]; S["vix_contango"] = [x[2] for x in comp]; S["rsi_sobreventa"] = [x[3] for x in comp]
S["confirmacion"] = (clo > clo.rolling(40).mean()).values
# 5) Liquidez favorable
try:
    a = dg.fred("WALCL").resample("W-FRI").last(); b = dg.fred("WTREGEN").resample("W-FRI").last(); c = dg.fred("RRPONTSYD").resample("W-FRI").last() * 1000
    liq = pd.concat([a, b, c], axis=1).ffill().dropna(); liq = liq.iloc[:, 0] - liq.iloc[:, 1] - liq.iloc[:, 2]
    nf = dg.fred("NFCI").resample("W-FRI").last()
    fav = ((liq > liq.shift(13)) & (nf.reindex(liq.index).ffill() < nf.reindex(liq.index).ffill().shift(13)))
    S["liquidez"] = fav.reindex(W).fillna(False).astype(bool); liq_desde = liq.index[13]
except Exception as ex:
    S["liquidez"] = False; liq_desde = None; print("liquidez", ex)
# 6) Estrés de crédito extremo
ext = ((baa_w > baa_w.shift(13)) & (ratio_w.reindex(baa_w.index) > 1)).reindex(W).fillna(False)
S["estres_extremo"] = ext.astype(bool)
# 7) Capitulación a corto (8 indicios diarios, ≥ 6 en algún día de la semana)
c = spy_d[spy_d.index <= FIN].dropna(); v = vix_d.reindex(c.index).ffill().dropna(); c = c.loc[v.index]
v_pct = v.expanding().rank(pct=True) * 100; d1000 = (c / c.rolling(1000).mean() - 1)
sent = ((100 - v_pct) + d1000.expanding().rank(pct=True) * 100) / 2
d20 = sent.diff(20); z20 = d20 / d20.expanding(250).std()
rd = dg.rsi(c); rw = dg.rsi(c.resample("W-FRI").last()).reindex(c.index, method="ffill")
n = ((v >= 30).astype(int) + (v / v.rolling(50).mean() >= 1.5).astype(int) + (rd < 30).astype(int) + (rw < 30).astype(int)
     + ((c / c.shift(20) - 1) <= -0.10).astype(int) + ((c / c.rolling(50).mean() - 1) <= -0.08).astype(int) + (sent < 20).astype(int) + (z20 <= -1.5).astype(int))
n[c.index < c.index[1300]] = 0
S["cap_corto"] = (n.resample("W-FRI").max().reindex(W).fillna(0) >= 6).values
# Resultados futuros
r12 = adj.shift(-52) / adj - 1; r36 = adj.shift(-156) / adj - 1
fut_min12 = pd.Series([adj.iloc[i + 1:i + 53].min() if i + 52 < len(adj) else np.nan for i in range(len(adj))], index=W) / adj - 1
fut_min6 = pd.Series([adj.iloc[i + 1:i + 27].min() if i + 26 < len(adj) else np.nan for i in range(len(adj))], index=W) / adj - 1
S["r12"], S["r36"], S["dd12"], S["dd6"] = r12, r36, fut_min12, fut_min6
S = S[S.index >= "1998-01-02"]
S["ideal"] = np.where(S["r36"].notna(), ((S["r12"] > 0) & (S["r36"] > 0) & (S["dd12"] > -0.10)).astype(float), np.nan)
DESDE = {"salidas": "1998-01-02", "cap_largo": "1998-01-02", "media200": "1998-01-02", "credito_giro": "1998-01-02",
         "vix_contango": "2009-10-01", "rsi_sobreventa": "1998-01-02", "confirmacion": "1998-01-02",
         "liquidez": str(liq_desde.date()) if liq_desde is not None else "2003-01-01", "estres_extremo": "2009-10-01"}
def resumen(x):
    x = x.dropna(subset=["ideal"])
    if not len(x): return None
    return {"semanas": int(len(x)), "p_ideal": round(100 * x["ideal"].mean(), 1), "r12": round(100 * x["r12"].mean(), 1),
            "r36": round(100 * x["r36"].mean(), 1), "neg12_%": round(100 * (x["r12"] < 0).mean(), 0),
            "caida10_12m_%": round(100 * (x["dd12"] <= -0.10).mean(), 0), "caida10_6m_%": round(100 * (x["dd6"] <= -0.10).mean(), 0)}
def episodios(col):
    ep, prev = [], 99
    for w, a in S[col].items():
        if a and prev >= 13: ep.append(str(w.date())[:7])
        prev = 0 if a else prev + 1
    return ep
OUT = {"definicion_ideal": "r12>0 y r36>0 y sin caída >10 % en 12 meses", "señales": {}}
lifts = {}
for col, d in DESDE.items():
    sub = S[S.index >= d]
    base, act = resumen(sub), resumen(sub[sub[col]])
    lift = round(act["p_ideal"] - base["p_ideal"], 1) if act else None
    lifts[col] = max(lift or 0, 0)
    OUT["señales"][col] = {"desde": d, "base": base, "activa": act, "eficacia_puntos": lift, "episodios": episodios(col)}
# por tramo de entrada
OUT["entrada_por_tramo"] = {k: resumen(S[S["tramo"] == k]) for k in range(4)}
# todas a la vez y simultaneidad
cols = list(DESDE)
S["n_activas"] = S[cols].sum(axis=1)
OUT["todas_a_la_vez_semanas"] = int((S["n_activas"] == len(cols)).sum())
OUT["max_simultaneas"] = int(S["n_activas"].max())
OUT["semanas_con_max"] = [str(w.date()) for w in S.index[S["n_activas"] == S["n_activas"].max()]][:20]
OUT["por_n_activas"] = {int(k): resumen(S[S["n_activas"] == k]) for k in sorted(S["n_activas"].unique())}
# pesos y puntuación
tot = sum(lifts.values())
pesos = {"salidas": 29, "estres_extremo": 14, "media200": 14, "credito_giro": 12, "liquidez": 12, "cap_largo": 10, "vix_contango": 5, "confirmacion": 4, "rsi_sobreventa": 0}
OUT["eficacias"] = lifts
OUT["pesos"] = pesos
punt = sum(S[k].astype(float) * p for k, p in pesos.items())
S["punt"] = punt
OUT["puntuacion_hoy"] = None
OUT["por_puntuacion"] = {}
for lo, hi in ((0, 0.01), (0, 20), (20, 30), (30, 40), (40, 60), (60, 101)):
    OUT["por_puntuacion"][f"{lo:g}-{hi:g}"] = resumen(S[(S["punt"] >= lo) & (S["punt"] < hi)])
OUT["max_puntuacion"] = round(float(S["punt"].max()), 1); OUT["fecha_max"] = str(S["punt"].idxmax().date())
OUT["ultima_semana"] = {"fecha": str(S.index[-1].date()), "activas": [k for k in cols if bool(S[k].iloc[-1])], "puntuacion": round(float(S["punt"].iloc[-1]), 1)}

# ---- Ahorro: 10.000 en total, repartido en aportaciones mensuales iguales desde la primera señal hasta el final.
# Herramienta: el ahorro se acumula en liquidez (letras del Tesoro) y cada semana con puntuación en amarillo o más se invierte una parte
# del dinero disponible (amarillo 1/3, verde 2/3, verde intenso todo). Periódica: cada aportación mensual se invierte al llegar.
tb = dg.fred("DTB3").resample("W-FRI").last().ffill().reindex(adj.index).ffill()
r_caja = (tb / 100 * 7 / 360).reindex(S.index).fillna(0)
precio = adj.reindex(S.index)
frac = lambda p: 1.0 if p >= 60 else 2/3 if p >= 40 else 1/3 if p >= 30 else 0.0
inicio = S.index[S["punt"] >= 30][0]
sem = S.index[S.index >= inicio]
meses = sorted({(w.year, w.month) for w in sem}); cuota = 10000 / len(meses)
def simular(modo):
    caja = acc = aportado = 0.0; vistos = set(); serie = []; prev_banda = 0; flujos = []
    for w in sem:
        caja *= (1 + r_caja[w])
        ym = (w.year, w.month)
        if ym not in vistos:
            vistos.add(ym); caja += cuota; aportado += cuota; flujos.append((w, -cuota))
        p = S.at[w, "punt"]
        if modo == "periodica":
            inv = caja
        elif modo == "herramienta_semanal":
            inv = caja * frac(p)
        else:   # una vez por cada subida de franja dentro de un episodio (o al volver tras 4 semanas sin señal)
            banda = 3 if p >= 60 else 2 if p >= 40 else 1 if p >= 30 else 0
            inv = caja * frac(p) if banda > prev_banda else 0.0
            prev_banda = banda if banda > 0 else (prev_banda if p >= 20 else 0)
        if inv > 0:
            acc += inv / precio[w]; caja -= inv
        serie.append(acc * precio[w] + caja)
    v = pd.Series(serie, index=sem)
    final = float(v.iloc[-1]); flujos.append((sem[-1], final))
    # rentabilidad anual del dinero aportado (TIR)
    t = np.array([(f - flujos[0][0]).days / 365.25 for f, _ in flujos]); c = np.array([x for _, x in flujos])
    lo, hi = -0.5, 1.0
    for _ in range(200):
        m = (lo + hi) / 2
        if (c / (1 + m) ** t).sum() > 0: lo = m
        else: hi = m
    inv_val = pd.Series([acc_ for acc_ in serie], index=sem)
    return {"final": round(final, 0), "aportado": round(aportado, 0), "tir_%": round(100 * m, 2),
            "liquidez_sin_invertir_al_final": round(caja, 0), "peor_caida_cartera_%": round(100 * float((v / v.cummax() - 1).min()), 1)}
OUT["ahorro"] = {"inicio": str(inicio.date()), "fin": str(sem[-1].date()), "meses": len(meses), "cuota_mensual": round(cuota, 2),
                 "periodica": simular("periodica"), "herramienta_semanal": simular("herramienta_semanal"), "herramienta_por_subida": simular("subida")}
json.dump(OUT, open("sonda/retro24.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(OUT, indent=1, ensure_ascii=False, default=float))
