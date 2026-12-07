"""Comprobación 34 (estrategia sencilla de Pablo: S&P a ≤ 5 % de su media de 200 semanas Y ECY ≥ 3, frente a la puntuación y al DCA) (la 27 + caídas máximas) (la 26 + control con fechas al azar en la misma ventana) (planteamiento de Pablo: 1.000 el primer día; luego 9 x 1.000 en señales o 9.000 repartidos cada mes) (herramienta frente a aportaciones periódicas, sin vender nunca) (pesos enteros definitivos y franjas de color de Pablo) (la entrada separada en sus 4 señales, sin capitulación a corto): puntuación sobre 100 con todas las señales vinculantes (idea de Pablo, 07-12-2026).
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
S["sencilla"] = ((clo <= 1.05 * clo.rolling(200).mean()) & (ecy_w >= 3)).values
S["ecy"] = ecy_w.values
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


tb = dg.fred("DTB3").resample("W-FRI").last().ffill().reindex(adj.index).ffill()
r_caja = (tb / 100 * 7 / 360).reindex(S.index).fillna(0)
precio = adj.reindex(S.index)
def valorar(compras, inicio):
    """compras: lista de (semana, importe). El dinero aún no invertido espera en letras del Tesoro."""
    sem = S.index[S.index >= inicio]; pend = 10000.0; acc = 0.0; serie = []
    cmp = {}
    for w, x in compras: cmp[w] = cmp.get(w, 0) + x
    for w in sem:
        pend *= (1 + r_caja[w])
        if w in cmp:
            x = min(cmp[w], pend) if w != sem[-1] else pend
            acc += x / precio[w]; pend -= x
        serie.append((acc * precio[w], acc * precio[w] + pend))
    final = acc * precio[sem[-1]] + pend
    tot = pd.Series([b for _, b in serie], index=sem); invd = pd.Series([a for a, _ in serie], index=sem)
    dd_tot = float((tot / tot.cummax() - 1).min())
    # caída de la parte invertida medida por el precio (sin contar las compras nuevas): peor pérdida de lo invertido desde su máximo
    pr = precio.reindex(sem); unidades = invd / pr
    v_ajust = (unidades.shift(1) * pr).fillna(0)
    r = (v_ajust / invd.shift(1) - 1).where(invd.shift(1) > 0)
    idx = (1 + r.fillna(0)).cumprod(); dd_inv = float((idx / idx.cummax() - 1).min())
    fdd = (tot / tot.cummax() - 1).idxmin()
    return {"final": round(final), "sin_invertir_al_final": round(pend), "caida_max_patrimonio_%": round(100 * dd_tot, 1),
            "fecha_peor": str(fdd.date()), "caida_max_parte_invertida_%": round(100 * dd_inv, 1),
            "compras": [(str(w.date()), round(x)) for w, x in compras]}

# ---- Señal sencilla: estadística semanal y episodios
S_ = S[S.index >= "1998-01-02"]
OUT["sencilla_semanal"] = {"activa": resumen(S_[S_["sencilla"]]), "base": resumen(S_), "puntuacion_40": resumen(S_[S_["punt"] >= 40])}
ep, ult = [], None
for w in S_.index:
    if S_.at[w, "sencilla"] and (ult is None or (w - ult).days > 91): ep.append(str(w.date()))
    if S_.at[w, "sencilla"]: ult = w
OUT["sencilla_episodios"] = ep
OUT["sencilla_semanas_activas"] = int(S_["sencilla"].sum())
OUT["ecy_rango"] = [round(float(S_["ecy"].min()), 2), round(float(S_["ecy"].max()), 2)]
OUT["plan_pablo"] = {}
for ini in ("2000-01-07", "2001-11-23", "2007-01-05"):
    t0 = pd.Timestamp(ini); sem = S.index[S.index >= t0]
    # DCA: 1.000 el primer día y 9.000 en partes iguales el primer viernes de cada mes siguiente
    prim_mes = [w for k, w in enumerate(sem) if k > 0 and (w.month != sem[k - 1].month)]
    dca = [(sem[0], 1000.0)] + [(w, 9000.0 / len(prim_mes)) for w in prim_mes]
    # A) las 9 semanas con mejor puntuación del periodo (una por episodio: separadas al menos 13 semanas) -> mirando el futuro
    p = S.loc[sem, "punt"].iloc[1:]; elegidas = []
    for w in p.sort_values(ascending=False).index:
        if all(abs((w - x).days) > 91 for x in elegidas): elegidas.append(w)
        if len(elegidas) == 9: break
    a = [(sem[0], 1000.0)] + [(w, 1000.0) for w in sorted(elegidas)]
    # B) sin mirar el futuro: 1.000 cada vez que la puntuación entra en verde (40 o más) tras 13 semanas sin verde, hasta agotar
    b, ult = [(sem[0], 1000.0)], None
    for w in sem[1:]:
        if S.at[w, "punt"] >= 40 and (ult is None or (w - ult).days > 91) and len(b) < 10:
            b.append((w, 1000.0))
        if S.at[w, "punt"] >= 40: ult = w
    # C) igual que B pero con amarillo (30 o más)
    c, ult = [(sem[0], 1000.0)], None
    for w in sem[1:]:
        if S.at[w, "punt"] >= 30 and (ult is None or (w - ult).days > 91) and len(c) < 10:
            c.append((w, 1000.0))
        if S.at[w, "punt"] >= 30: ult = w
    d, ult = [(sem[0], 1000.0)], None
    for w in sem[1:]:
        if S.at[w, "sencilla"] and (ult is None or (w - ult).days > 91) and len(d) < 10:
            d.append((w, 1000.0))
        if S.at[w, "sencilla"]: ult = w
    OUT["plan_pablo"][ini] = {"D_sencilla_200s_y_ecy3": valorar(d, t0), "dca": valorar(dca, t0), "A_9_mejores_puntuaciones_mirando_el_futuro": valorar(a, t0),
                              "B_entradas_en_verde": valorar(b, t0), "C_entradas_en_amarillo": valorar(c, t0),
                              "precio_spy_inicio_fin": [round(float(precio[sem[0]]), 1), round(float(precio[sem[-1]]), 1)]}
    OUT["plan_pablo"][ini]["dca"]["compras"] = f"{len(dca)} compras"
    rng = np.random.default_rng(1)
    for nom, lst in (("B_entradas_en_verde", b), ("C_entradas_en_amarillo", c), ("D_sencilla_200s_y_ecy3", d)):
        fin_v = lst[-1][0]; cand = [w for w in sem[1:] if w <= fin_v]; k = len(lst) - 1
        res = []
        for _ in range(100):
            fechas = sorted(rng.choice(len(cand), size=k, replace=False))
            res.append(valorar([(sem[0], 1000.0)] + [(cand[j], 1000.0) for j in fechas], t0)["final"])
        res = np.array(res)
        OUT["plan_pablo"][ini][nom]["azar_misma_ventana"] = {"mediana": int(np.median(res)), "p_supera_senal_%": round(100 * float((res >= OUT["plan_pablo"][ini][nom]["final"]).mean()), 1)}
json.dump(OUT, open("sonda/retro34.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(OUT, indent=1, ensure_ascii=False, default=float))
