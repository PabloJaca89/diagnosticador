"""Comprobación 32 (la 31 calculando el IPC interanual por fechas, por el mes sin dato de oct-2025). 
«Malo» de una semana (fijado antes de mirar): el S&P 500 cae al menos un 20 % por debajo del precio de esa semana en los 12 meses siguientes.
Eficacia de cada candidata = probabilidad de «malo» cuando está activa − probabilidad en una semana cualquiera del mismo periodo.
Se queda (fijado antes de mirar) si: eficacia >= 5 puntos, positiva en 1998–2011 y en 2012–fin, al menos 3 episodios y rentabilidad a 12 m por debajo de la media.
Peso = eficacia normalizada a 100. Estrategia: compra con la puntuación de compra (>= 40), venta con la de salida (umbrales 40–80), frente a comprar y mantener,
DCA y fechas al azar con el mismo tiempo fuera. Comprobación fuera de muestra: pesos solo con 1998–2011 aplicados desde 2012."""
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

# ============================================================================
# PUNTUACIÓN DE COMPRA (idéntica a la de la web, comprobación 22)
# ============================================================================
PESOS_C = {"salidas": 29, "estres_extremo": 14, "media200": 14, "credito_giro": 12, "liquidez": 12, "cap_largo": 10, "vix_contango": 5, "confirmacion": 4, "rsi_sobreventa": 0}
S["compra"] = sum(S[k].astype(float) * p for k, p in PESOS_C.items())

# ============================================================================
# CANDIDATAS A SEÑAL DE TECHO (reglas fijadas antes de mirar resultados)
# ============================================================================
T = pd.DataFrame(index=W)
def semanal_con_retraso(s, dias):
    s = s.dropna().copy(); s.index = pd.to_datetime(s.index) + pd.Timedelta(days=dias)
    return s.resample("W-FRI").last().ffill().reindex(W, method="ffill")
# 1) Valoración extrema: ECY en el 10 % más bajo de toda su historia (Shiller desde 1881, con un mes de retraso)
ecy_m = sh["ECY"].dropna(); ecy_m_pct = ecy_m.expanding(min_periods=240).rank(pct=True) * 100
ecy_m_pct.index = pd.to_datetime(ecy_m_pct.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)
T["valoracion_extrema"] = (ecy_m_pct.resample("W-FRI").last().ffill().reindex(W, method="ffill") <= 10).fillna(False)
# 2) Euforia: el mismo sentimiento de la capitulación a largo, al revés (> 80)
T["euforia"] = (sent_ecy > 80).fillna(False)
# 3) y 4) Curva de tipos 10 años − 3 meses: invertida / vuelve a positivo tras haber estado invertida en las 52 semanas previas
curva = dg.fred("T10Y3M").resample("W-FRI").last().ffill().reindex(W, method="ffill")
T["curva_invertida"] = (curva < 0).fillna(False)
inv52 = (curva < 0).astype(float).rolling(52, min_periods=1).max().shift(1)
T["curva_desinversion"] = ((curva >= 0) & (inv52 == 1)).fillna(False)
# 5) Regla de Sahm en tiempo real >= 0,5 (dato mensual, conocido ~5 semanas después del inicio del mes)
try:
    T["sahm"] = (semanal_con_retraso(dg.fred("SAHMREALTIME"), 38) >= 0.5).fillna(False)
except Exception as ex:
    print("sahm", ex); T["sahm"] = False
# 6) Tendencia rota: S&P 500 bajo su media de 40 semanas y la media bajando (4 semanas)
m40 = clo.rolling(40).mean()
T["tendencia_rota"] = ((clo < m40) & (m40 < m40.shift(4))).fillna(False)
# 7) Crédito girando al alza: diferencial Baa >= 1,2 x su mínimo de 52 semanas y media de 4 sem. sobre la de 13
baa_r = baa_w.reindex(W, method="ffill")
T["credito_al_alza"] = ((baa_r >= 1.2 * baa_r.rolling(52).min()) & (baa_r.rolling(4).mean() > baa_r.rolling(13).mean())).fillna(False)
# 8) Liquidez desfavorable (la liquidez de la web, al revés)
try:
    nfr = nf.reindex(liq.index).ffill()
    desf = ((liq < liq.shift(13)) & (nfr > nfr.shift(13)))
    T["liquidez_desfavorable"] = desf.reindex(W, method="ffill").fillna(False).astype(bool)
except Exception as ex:
    print("liq desf", ex); T["liquidez_desfavorable"] = False
# 9) Entradas fuertes en fondos de bolsa (Fed Z.1): el umbral de las salidas, al revés
ent = pd.Series(np.nan, index=W)
for q in fq.index:
    pub = q + pd.Timedelta(days=72)
    ent[(W >= pub)] = float(fq[q] >= um[q]) if pd.notna(um[q]) else np.nan
T["entradas_fondos"] = ent.fillna(0).astype(bool)
# 10) Fed subiendo deprisa: tipo oficial (DFF) +1 punto o más en 52 semanas
dff = dg.fred("DFF").resample("W-FRI").last().ffill().reindex(W, method="ffill")
T["fed_subiendo"] = ((dff - dff.shift(52)) >= 1.0).fillna(False)
# 11) Complacencia: VIX en el 10 % más bajo de su historia (desde 1990)
vpw = vix_d.resample("W-FRI").last().expanding(min_periods=104).rank(pct=True) * 100
T["vix_complacencia"] = (vpw.ffill().reindex(W, method="ffill") <= 10).fillna(False)
# 12) RSI semanal en sobrecompra (> 70)
T["rsi_sobrecompra"] = (dg.rsi(clo) > 70).fillna(False)
# 13) Precio muy lejos de su media de 200 semanas (distancia en el 10 % más alto de su historia)
T["lejos_media200"] = (exp_pct(dist200) >= 90).fillna(False)
# 14) Amplitud divergente: S&P 500 a menos de un 3 % de su máximo de 52 semanas y 4 o menos de los 9 sectores clásicos sobre su media de 40 semanas
sect = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
cs = pd.DataFrame({t: df[df.ticker == t].set_index("fecha")["close"].astype(float).resample("W-FRI").last() for t in sect}).reindex(W)
sobre = (cs > cs.rolling(40).mean()).sum(axis=1).where(cs.rolling(40).mean().notna().all(axis=1))
T["amplitud_divergente"] = ((clo >= 0.97 * clo.rolling(52).max()) & (sobre <= 4)).fillna(False)
# 15) Inflación alta y subiendo: IPC interanual >= 4 % y por encima de hace 6 meses (dato conocido ~45 días después)
ipc_m = dg.fred("CPIAUCSL").asfreq("MS"); infl = ((ipc_m / ipc_m.shift(12) - 1) * 100).ffill()   # por fechas: el mes sin dato (oct-2025, cierre del Gobierno) no desplaza la comparación
T["inflacion"] = ((semanal_con_retraso(infl, 45) >= 4) & (semanal_con_retraso(infl - infl.shift(6), 45) > 0)).fillna(False)
# 16)–18) Doble confirmación (economía + precio), reglas de la literatura fijadas antes de mirar:
# paro sobre su media de 12 meses Y S&P 500 bajo su media de 40 semanas («Growth-Trend Timing», Philosophical Economics, 2016)
un = dg.fred("UNRATE").asfreq("MS").ffill(); paro_sube = semanal_con_retraso((un > un.rolling(12).mean()).astype(float), 36) == 1
bajo40 = (clo < m40)
T["paro_y_tendencia"] = (paro_sube & bajo40).fillna(False)
T["curva_y_tendencia"] = (T["curva_desinversion"] & bajo40).fillna(False)
T["sahm_y_tendencia"] = (T["sahm"] & bajo40).fillna(False)
CAND = list(T.columns)
DESDE_T = {k: "1998-01-02" for k in CAND}
DESDE_T["liquidez_desfavorable"] = DESDE["liquidez"]; DESDE_T["amplitud_divergente"] = "1999-11-05"

# Resultados futuros (salida): «malo» = el S&P 500 cae al menos un 20 % por debajo del precio de esa semana en los 12 meses siguientes
S = S.join(T.astype(bool))
S["malo"] = np.where(S["dd12"].notna(), (S["dd12"] <= -0.20).astype(float), np.nan)
FIN_DATOS = S["dd12"].dropna().index[-1]
MITAD = pd.Timestamp("2012-01-01")
def res_s(x):
    x = x.dropna(subset=["malo"])
    if not len(x): return None
    return {"semanas": int(len(x)), "p_malo": round(100 * x["malo"].mean(), 1), "r12": round(100 * x["r12"].mean(), 1),
            "neg12_%": round(100 * (x["r12"] < 0).mean(), 0), "caida15_12m_%": round(100 * (x["dd12"] <= -0.15).mean(), 0),
            "caida_media_12m": round(100 * x["dd12"].mean(), 1)}
def ep_s(col):
    ep, prev = [], 99
    for w, a in S[col].items():
        if a and prev >= 13: ep.append(str(w.date())[:7])
        prev = 0 if a else prev + 1
    return ep
def eficacia(sub, col):
    b, a = res_s(sub), res_s(sub[sub[col]])
    return (round(a["p_malo"] - b["p_malo"], 1) if a else None), b, a
OUT = {"definicion_malo": "el S&P 500 cae al menos un 20 % por debajo del precio de esa semana en los 12 meses siguientes",
       "datos_hasta": str(FIN_DATOS.date()), "candidatas": {}}
efic_tot, efic_1a = {}, {}
for col in CAND:
    sub = S[S.index >= DESDE_T[col]]
    e_t, b_t, a_t = eficacia(sub, col)
    e_1, _, a_1 = eficacia(sub[sub.index < MITAD], col)
    e_2, _, a_2 = eficacia(sub[sub.index >= MITAD], col)
    eps = ep_s(col)
    queda = bool(e_t is not None and e_t >= 5 and (e_1 or 0) > 0 and (e_2 or 0) > 0 and len(eps) >= 3 and a_t["r12"] < b_t["r12"])
    queda_1a = bool(e_1 is not None and e_1 >= 5 and len([x for x in eps if x < "2012"]) >= 2)
    efic_tot[col] = e_t if queda else 0; efic_1a[col] = e_1 if queda_1a else 0
    OUT["candidatas"][col] = {"desde": DESDE_T[col], "base": b_t, "activa": a_t, "eficacia_puntos": e_t,
                              "eficacia_1998_2011": e_1, "eficacia_2012_fin": e_2, "semanas_1a_mitad": a_1["semanas"] if a_1 else 0,
                              "semanas_2a_mitad": a_2["semanas"] if a_2 else 0, "episodios": eps, "se_queda": queda}
def pesos_100(ef):
    ef = {k: v for k, v in ef.items() if v and v > 0}
    if not ef: return {}
    tot = sum(ef.values()); bruto = {k: 100 * v / tot for k, v in ef.items()}
    ent = {k: int(np.floor(v)) for k, v in bruto.items()}; falta = 100 - sum(ent.values())
    for k in sorted(bruto, key=lambda k: bruto[k] - ent[k], reverse=True)[:falta]: ent[k] += 1
    return dict(sorted(ent.items(), key=lambda kv: -kv[1]))
PESOS_S = pesos_100(efic_tot); PESOS_S1 = pesos_100(efic_1a)
OUT["pesos_salida"] = PESOS_S
OUT["pesos_salida_solo_con_1998_2011"] = PESOS_S1
S["salida"] = sum(S[k].astype(float) * p for k, p in PESOS_S.items()) if PESOS_S else 0.0
S["salida_1a"] = sum(S[k].astype(float) * p for k, p in PESOS_S1.items()) if PESOS_S1 else 0.0
OUT["por_puntuacion_salida"] = {}
for lo, hi in ((0, 0.01), (0.01, 20), (20, 40), (40, 60), (60, 80), (80, 101)):
    OUT["por_puntuacion_salida"][f"{lo:g}-{hi:g}"] = res_s(S[(S["salida"] >= lo) & (S["salida"] < hi)])
OUT["base_todo"] = res_s(S)
OUT["episodios_salida"] = {}
for u in (40, 50, 60, 70, 80):
    S["_t"] = S["salida"] >= u; OUT["episodios_salida"][str(u)] = {"semanas": int(S["_t"].sum()), "inicios": ep_s("_t")}
OUT["max_salida"] = round(float(S["salida"].max()), 1); OUT["fecha_max_salida"] = str(S["salida"].idxmax().date())
OUT["ultima_semana"] = {"fecha": str(S.index[-1].date()), "salida": round(float(S["salida"].iloc[-1]), 1), "compra": round(float(S["compra"].iloc[-1]), 1),
                        "activas_salida": [k for k in CAND if bool(S[k].iloc[-1])]}

# ============================================================================
# PRUEBA DE LA ESTRATEGIA: comprar con la puntuación de compra, vender con la de salida
# Decisión con el cierre del viernes, operación al cierre del viernes siguiente. Coste 0,1 % por operación. Liquidez en letras a 3 meses.
# ============================================================================
tb = dg.fred("DTB3").resample("W-FRI").last().ffill().reindex(adj.index).ffill()
rc = (tb / 100 * 7 / 360).reindex(S.index).fillna(0)
P = adj.reindex(S.index)
COSTE = 0.001
def posiciones(col_s, u, modo, ini, fin=None):
    """1 = invertido, 0 = fuera. modo A: recompra solo con compra >= 40. modo B: también si la salida baja de 20 y el S&P 500 está sobre su media de 40 semanas.
    La decisión del viernes k se ejecuta al cierre del viernes k+1 y rige desde entonces."""
    sem = S.index[(S.index >= ini) & ((S.index <= fin) if fin is not None else True)]
    dec, dentro = [], True
    for w in sem:
        sal, com = S.at[w, col_s], S.at[w, "compra"]
        if dentro and sal >= u: dentro = False
        elif not dentro and sal < u and (com >= 40 or (modo == "B" and sal < 20 and bool(S.at[w, "confirmacion"]))): dentro = True
        dec.append(1 if dentro else 0)
    return pd.Series(dec, index=sem).shift(2).fillna(1).astype(int)
RS = P.pct_change().fillna(0)
def evaluar(pos):
    sem = pos.index; pv = pos.values
    r = np.where(pv == 1, RS.reindex(sem).values, rc.reindex(sem).values); r[0] = 0.0
    cambio = np.r_[False, pv[1:] != pv[:-1]]
    s = pd.Series(np.cumprod((1 + r) * (1 - COSTE * cambio)), index=sem); anios = (sem[-1] - sem[0]).days / 365.25
    return {"final_10000": round(10000 * s.iloc[-1]), "anual_%": round(100 * (s.iloc[-1] ** (1 / anios) - 1), 2),
            "caida_max_%": round(100 * float((s / s.cummax() - 1).min()), 1), "operaciones": int(cambio.sum()),
            "tiempo_fuera_%": round(100 * float((pv == 0).mean()), 1)}
def tramos_fuera(pos):
    out, k0 = [], None
    for k, (w, p) in enumerate(pos.items()):
        if p == 0 and k0 is None: k0 = k
        if p == 1 and k0 is not None: out.append((k0, k)); k0 = None
    if k0 is not None: out.append((k0, len(pos)))
    return out
def azar(pos, n=500, semilla=1):
    rng = np.random.default_rng(semilla); tr = tramos_fuera(pos); N = len(pos)
    if not tr: return None
    L = [b - a for a, b in tr]; libres = N - 1 - sum(L); res = []
    for _ in range(n):
        Ls = list(rng.permutation(L)); cortes = np.sort(rng.integers(0, libres + 1, size=len(Ls)))
        p = np.ones(N, dtype=int); x = 1; prev = 0
        for c, l in zip(cortes, Ls):
            x += c - prev; p[x:x + l] = 0; x += l; prev = c
        res.append(evaluar(pd.Series(p, index=pos.index)))
    fin = np.array([r["final_10000"] for r in res]); dd = np.array([r["caida_max_%"] for r in res])
    return {"mediana_final": int(np.median(fin)), "mediana_caida_max_%": round(float(np.median(dd)), 1), "fin_azar_arr": fin}
def fechas_ops(pos):
    o = []
    for k in range(1, len(pos)):
        if pos.iloc[k] != pos.iloc[k - 1]: o.append(("vende " if pos.iloc[k] == 0 else "compra ") + str(pos.index[k].date()))
    return o
OUT["estrategia"] = {}
for ini in ("1998-01-02", "2000-01-07", "2007-01-05"):
    t0 = pd.Timestamp(ini); bh = pd.Series(1, index=S.index[S.index >= t0])
    d = {"comprar_y_mantener": evaluar(bh)}
    for modo in ("A", "B"):
        for u in (40, 50, 60, 70, 80):
            pos = posiciones("salida", u, modo, t0)
            if (pos == 0).sum() == 0:
                d[f"{modo}_salida{u}"] = "nunca vende"; continue
            r = evaluar(pos); az = azar(pos)
            r["azar"] = {"mediana_final": az["mediana_final"], "mediana_caida_max_%": az["mediana_caida_max_%"],
                         "p_azar_supera_%": round(100 * float((az["fin_azar_arr"] >= r["final_10000"]).mean()), 1)}
            r["operaciones_fechas"] = fechas_ops(pos)
            d[f"{modo}_salida{u}"] = r
    OUT["estrategia"][ini] = d
# Fuera de muestra: pesos fijados solo con 1998-2011 y aplicados desde 2012
d = {"comprar_y_mantener": evaluar(pd.Series(1, index=S.index[S.index >= MITAD]))}
for modo in ("A", "B"):
    for u in (40, 50, 60, 70, 80):
        pos = posiciones("salida_1a", u, modo, MITAD)
        if (pos == 0).sum() == 0:
            d[f"{modo}_salida{u}"] = "nunca vende"; continue
        r = evaluar(pos); r["operaciones_fechas"] = fechas_ops(pos); d[f"{modo}_salida{u}"] = r
OUT["fuera_de_muestra_2012"] = d

# Reglas dobles por sí solas: vender cuando la regla está activa; recomprar con compra >= 40 (A) o cuando la regla se apaga (C)
def pos_regla(col, modo, ini):
    sem = S.index[S.index >= ini]; dec, dentro = [], True
    for w in sem:
        act = bool(S.at[w, col])
        if dentro and act: dentro = False
        elif not dentro and not act and (modo == "C" or S.at[w, "compra"] >= 40): dentro = True
        dec.append(1 if dentro else 0)
    return pd.Series(dec, index=sem).shift(2).fillna(1).astype(int)
OUT["reglas_dobles"] = {}
for ini in ("1998-01-02", "2000-01-07", "2007-01-05", "2012-01-06"):
    t0 = pd.Timestamp(ini); d = {"comprar_y_mantener": evaluar(pd.Series(1, index=S.index[S.index >= t0]))}
    for col in ("paro_y_tendencia", "curva_y_tendencia", "sahm_y_tendencia", "tendencia_rota"):
        for modo in ("A", "C"):
            pos = pos_regla(col, modo, t0)
            if (pos == 0).sum() == 0: d[f"{col}_{modo}"] = "nunca vende"; continue
            r = evaluar(pos); az = azar(pos)
            r["azar"] = {"mediana_final": az["mediana_final"], "p_azar_supera_%": round(100 * float((az["fin_azar_arr"] >= r["final_10000"]).mean()), 1)}
            r["operaciones_fechas"] = fechas_ops(pos); d[f"{col}_{modo}"] = r
    OUT["reglas_dobles"][ini] = d
# Planteamiento de Pablo (1.000 el primer día y 9 x 1.000 en entradas en verde) con y sin ventas, frente a DCA
def plan(ini, u=None, modo="A"):
    sem = S.index[S.index >= ini]; pend = 10000.0; uds = 0.0; vendido = 0.0; ult = None; n_ap = 0; serie = []; ops = []
    for k, w in enumerate(sem):
        if k > 0:
            pend *= (1 + rc[w]); vendido *= (1 + rc[w])
        verde = S.at[w, "compra"] >= 40
        nueva = (k == 0) or (verde and (ult is None or (w - ult).days > 91))
        if verde: ult = w
        inv = 0.0
        if nueva and n_ap < 10:
            x = min(1000.0, pend); pend -= x; n_ap += 1; inv += x
        if k > 0 and vendido > 0 and not (u is not None and S.at[w, "salida"] >= u) and (nueva or (modo == "B" and S.at[w, "salida"] < 20 and bool(S.at[w, "confirmacion"]))):
            inv += vendido; vendido = 0.0; ops.append("recompra " + str(w.date()))
        if inv > 0 and u is not None and S.at[w, "salida"] >= u:
            vendido += inv; inv = 0.0          # con la salida activa, lo nuevo espera en liquidez
        if inv > 0:
            uds += inv * (1 - (COSTE if k > 0 else 0)) / P[w]
        if u is not None and uds > 0 and S.at[w, "salida"] >= u:
            vendido += uds * P[w] * (1 - COSTE); uds = 0.0; ops.append("vende " + str(w.date()))
        serie.append(uds * P[w] + pend + vendido)
    s = pd.Series(serie, index=sem)
    return {"final": round(s.iloc[-1]), "caida_max_patrimonio_%": round(100 * float((s / s.cummax() - 1).min()), 1), "operaciones": ops}
OUT["plan_pablo"] = {}
for ini in ("2000-01-07", "2001-11-23", "2007-01-05"):
    t0 = pd.Timestamp(ini); d = {"verde_sin_vender": plan(t0)}
    for modo in ("A", "B"):
        for u in (50, 60, 70):
            d[f"verde_y_vende_{modo}{u}"] = plan(t0, u, modo)
    OUT["plan_pablo"][ini] = d
json.dump(OUT, open("sonda/retro_muerte_base.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(OUT, indent=1, ensure_ascii=False, default=float))

# ============================================================================
# Comprobación 33 (petición de Pablo, 07-12-2026): DCA desde el 01-12-2021 frente a la estrategia (compra con la puntuación en verde,
# venta con el aviso de venta Sahm + tendencia rota). Mismos flujos de dinero: 1.000 el primer viernes desde el 01-12-2021 y 100 el primer
# viernes de cada mes siguiente. DCA: se invierte cada aportación al momento. Estrategia: el dinero espera en liquidez (tipo de depósito del BCE)
# y la primera compra es en la primera semana con puntuación >= 40; después invierte todo lo acumulado en cada nueva entrada en verde
# (tras 13 semanas sin verde) y vende todo si salta el aviso de venta (recompra en la siguiente entrada en verde). S&P 500 con dividendos (SPY ajustado).
# ============================================================================
# Comprobación «ECY > 3» (petición de Pablo, 09-12-2026). En euros desde el 02-01-1998.
# Estrategia: 1.000 € al S&P 500 (SPY con dividendos) la primera semana de 1998. Cada mes (primer viernes) 100 €: si el ECY de ese momento es > 3,
# se invierten junto con todo lo acumulado en letras; si no, van a letras. DCA: 1.000 € + 100 € cada mes, siempre invertidos.
# Euro antes de 1999: marco alemán (FRED DEXGEUS o, si no existe, EXGEUS mensual) al cambio fijo 1,95583. Letras: tipo interbancario a 3 meses de la zona euro (FRED IR3TIB01EZM156N, mensual).
# ECY de Shiller con un mes de retraso. Coste 0,1 % por compra.
eur = dg.fred("DEXUSEU")
try:
    dem = dg.fred("DEXGEUS")
except Exception:
    dem = dg.fred("EXGEUS")          # mensual (marcos por dólar), si no hay serie diaria
eur_pre = 1.95583 / dem[dem.index < eur.index[0]]
eur_all = pd.concat([eur_pre, eur]).sort_index()
EURW = eur_all.resample("W-FRI").last().ffill().reindex(S.index).ffill()
let = dg.fred("IR3TIB01EZM156N").resample("W-FRI").last().ffill().reindex(S.index).ffill()
RL = (let / 100 * 7 / 365).fillna(0)
ECYS = ecy_w.reindex(S.index).ffill()
SAHMW = semanal_con_retraso(dg.fred("SAHMREALTIME"), 38).reindex(S.index).ffill()
sem = S.index[S.index >= "1998-01-01"]
PX = P.reindex(sem) / EURW.reindex(sem)
# ============================================================================
# Comprobación «cruce de la muerte» (petición de Pablo, 09-12-2026). Reglas fijadas antes de mirar:
#  - Cruce de la muerte: media de 50 sesiones (cierres diarios del S&P 500 sin ajustar, SPY) cruza por debajo de la de 200.
#  - Cruce + pérdida del mínimo: con la media de 50 bajo la de 200, primer cierre por debajo del mínimo de cierre de las 126 sesiones
#    anteriores (6 meses); una sola señal por cada episodio (hasta el siguiente cruce dorado).
#  - Las señales diarias se aplican el viernes de esa semana (la simulación es semanal) y se ejecutan el viernes siguiente.
#  - Recompra: cruce dorado (50 sobre 200), puntuación de compra >= 40, o lo primero de los dos.
# ============================================================================
d50 = spy_d.rolling(50).mean(); d200 = spy_d.rolling(200).mean()
bajo = d50 < d200
cruce_m = bajo & ~bajo.shift(1, fill_value=False)
cruce_o = (~bajo) & bajo.shift(1, fill_value=False) & d200.notna()
min126 = spy_d.rolling(126).min().shift(1)
ev_min = pd.Series(False, index=spy_d.index); usado = False
for t in spy_d.index:
    if not bajo[t]: usado = False; continue
    if not usado and spy_d[t] < min126[t]:
        ev_min[t] = True; usado = True
def semanal(ev): return ev.astype(int).resample("W-FRI").max().reindex(S.index).fillna(0).astype(bool)
S["cruce_muerte"] = semanal(cruce_m & d200.notna()); S["cruce_min"] = semanal(ev_min); S["cruce_oro"] = semanal(cruce_o)
S["bajo_200"] = bajo.astype(int).resample("W-FRI").last().reindex(S.index).ffill().fillna(0).astype(bool)

# Estadística de cada señal: qué hizo el S&P 500 después (precio con dividendos, dólares)
spa = spy_d_adj
def tras(ev):
    out = []
    for t in spa.index[ev.reindex(spa.index).fillna(False).values]:
        p0 = spa[t]; fut = spa[(spa.index > t)]
        def r(m):
            f = fut[fut.index <= t + pd.DateOffset(months=m)]
            return round(100 * (f.iloc[-1] / p0 - 1), 1) if len(f) and fut.index[-1] >= t + pd.DateOffset(months=m) else None
        f12 = fut[fut.index <= t + pd.DateOffset(months=12)]
        pico = spa[spa.index <= t].tail(252).max()
        out.append({"fecha": str(t.date()), "caida_desde_maximo_previo_%": round(100 * (p0 / pico - 1), 1),
                    "r3m_%": r(3), "r6m_%": r(6), "r12m_%": r(12),
                    "peor_caida_siguiente_12m_%": round(100 * (f12.min() / p0 - 1), 1) if len(f12) else None})
    return out
OUT = {"señales": {"cruce_muerte": tras(cruce_m & d200.notna()), "cruce_y_minimo": tras(ev_min)}}

def sim(base, umbral, venta_sahm, extra, venta_tec=None, recompra="verde", sem_=None):
    uds = caja = 0.0; serie = []; flujos = []; ops = []; fuera = False
    for k, w in enumerate(sem_):
        if k > 0: caja *= (1 + RL[w])
        nuevo_mes = k == 0 or w.month != sem_[k - 1].month
        verde = S.at[w, "compra"] >= 40
        ok_ecy = base == "dca" or ECYS[w] > umbral
        v_sahm = venta_sahm and bool(S.at[w, "sahm_y_tendencia"])
        v_tec = bool(venta_tec and S.at[w, venta_tec])
        aviso = (v_sahm or v_tec) and not verde
        if fuera and not aviso:
            oro = bool(S.at[w, "cruce_oro"]) or not bool(S.at[w, "bajo_200"])
            ok = verde if recompra == "verde" else (oro if recompra == "oro" else (verde or oro))
            if recompra == "oro" and v_sahm_activo_fuera[0]: ok = ok and not bool(S.at[w, "sahm_y_tendencia"])
            if ok:
                fuera = False; ops.append(f"{w.date()}: recompra")
                uds += caja * (1 - COSTE) / PX[w]; caja = 0.0
        if nuevo_mes:
            a = 1000.0 if k == 0 else 100.0
            if extra and k > 0 and verde and ok_ecy: a += float(extra)
            flujos.append((w, -a))
            if not fuera and (k == 0 or ok_ecy):
                uds += (a + caja) * (1 - COSTE) / PX[w]; caja = 0.0
            else:
                caja += a
        if aviso and uds > 0:
            caja += uds * PX[w] * (1 - COSTE); uds = 0.0; fuera = True
            v_sahm_activo_fuera[0] = v_sahm
            ops.append(f"{w.date()}: VENDE ({'Sahm' if v_sahm else ''}{' + ' if v_sahm and v_tec else ''}{venta_tec if v_tec else ''})")
        serie.append(uds * PX[w] + caja)
    return pd.Series(serie, index=sem_), flujos, ops, caja
v_sahm_activo_fuera = [False]
sem = S.index[S.index >= "1998-01-01"]
PX = P.reindex(sem) / EURW.reindex(sem)
def medir(s, fl):
    fl2 = fl + [(s.index[-1], float(s.iloc[-1]))]
    def vpn(t): return sum(c / (1 + t) ** ((d - fl2[0][0]).days / 365.25) for d, c in fl2)
    lo, hi = -0.99, 1.0
    for _ in range(200):
        m = (lo + hi) / 2
        if vpn(m) > 0: lo = m
        else: hi = m
    ap = -sum(c for _, c in fl)
    return {"aportado": round(ap), "valor_final": round(float(s.iloc[-1])), "TIR_%": round(100 * m, 2),
            "caida_max_%": round(100 * float((s / s.cummax() - 1).min()), 1), "fecha_peor": str((s / s.cummax() - 1).idxmin().date())}
CASOS = [("DCA sin venta", "dca", 0, False, False, None, "verde"),
         ("Solo cruce, recompra cruce dorado (DCA)", "dca", 0, False, False, "cruce_muerte", "oro"),
         ("Solo cruce + mínimo, recompra cruce dorado (DCA)", "dca", 0, False, False, "cruce_min", "oro"),
         ("Fórmula actual (Sahm)", "ecy", 2.5, True, 100, None, "verde"),
         ("Fórmula + cruce, recompra verde", "ecy", 2.5, True, 100, "cruce_muerte", "verde"),
         ("Fórmula + cruce, recompra verde o cruce dorado", "ecy", 2.5, True, 100, "cruce_muerte", "verde_o_oro"),
         ("Fórmula + cruce+mínimo, recompra verde", "ecy", 2.5, True, 100, "cruce_min", "verde"),
         ("Fórmula + cruce+mínimo, recompra verde o cruce dorado", "ecy", 2.5, True, 100, "cruce_min", "verde_o_oro")]
OUT["estrategias"] = {}
for nombre, base_, u, vs, ex, vt, rc_ in CASOS:
    v_sahm_activo_fuera[0] = False
    s, fl, ops, caja = sim(base_, u, vs, ex, vt, rc_, sem)
    f = pd.Series(0.0, index=sem)
    for d, c in fl: f[d] += -c
    r = ((s - f) / s.shift(1) - 1).fillna(0)
    OUT["estrategias"][nombre] = {**medir(s, fl), "letras_al_final": round(caja), "operaciones": ops,
                                  "años": {int(y): round(100 * float((1 + r[sem.year == y]).prod() - 1), 1) for y in sorted(set(sem.year))}}
json.dump(OUT, open("sonda/retro_muerte.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps({k: v for k, v in OUT.items() if k != "estrategias"}, indent=1, ensure_ascii=False, default=float))
for k, v in OUT["estrategias"].items(): print(k, {x: y for x, y in v.items() if x not in ("años", "operaciones")}, v["operaciones"])
