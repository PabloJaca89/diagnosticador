"""Comprobación «índice (fórmula) frente a cartera anti-indexación» (petición de Pablo, 10-12-2026).
Mismos flujos para todas las carteras que en la fórmula: 1.000 € la primera semana de 1998 y 100 € el primer viernes de cada mes
(más los 100 € extra de los meses con puntuación >= 40 y ECY > 2,5). Euros. Datos mensuales (fin de mes).

Cartera anti-indexación (pesos de Pablo, sin los satélites: 51 / 18,5 / 11,1 / 8,6 sobre 89,2, reequilibrada cada mes):
  Tercio Capital   -> 50 % «grandes value» de Europa + 50 % «grandes value» de EE. UU. (Kenneth French, BIG HiBM, en euros sin cubrir) − 1,5 %/año
  AQR Style Premia -> AQR «Century of Factor Premia», All asset classes Multi-style (exceso sobre caja, escalado a 10 % de volatilidad) − 1,5 %/año,
                      y desde 2014 el fondo real AQR Style Premia Alternative (QSPIX); cubierto a euros
  Jupiter GEAR     -> AQR «Century of Factor Premia», All Stock Selection Multi-style (escalado a 6 % de volatilidad) − 1,5 %/año,
                      y desde 2015 el fondo real AQR Equity Market Neutral (QMNIX); cubierto a euros
  Global Allocation-> TIPS largos: LTPZ desde 2009-09, TIP desde 2004; antes, bono del Tesoro a 10 años sintético (GS10, duración 8); −1,3 %/año; cubierto
  DBMFE            -> AQR TSMOM (exceso, 80 % tras comisiones de éxito, −1 %/año) hasta 2009; AQR Managed Futures (AQMIX) 2010–2019-05; DBMF desde 2019-06; cubierto
Cubierto a euros = rentabilidad en dólares − tipo a 3 meses de EE. UU. + tipo a 3 meses en euros (DEM antes de 1999)."""
import io, json, zipfile
import os
import numpy as np, pandas as pd
RECORTE = float(os.environ.get("RECORTE", "0.5"))   # parte que se conserva de la prima de los factores «de papel» antes de que existan los fondos reales

D = "sonda/cartera/"
f = pd.read_csv(D + "formula_semanal.csv", index_col=0, parse_dates=True)
FIN_M = pd.Timestamp("2026-11-30")

def fred(sid):
    s = pd.read_csv(D + f"fred_{sid}.csv", index_col=0, parse_dates=True).iloc[:, 0]
    return s.dropna()
def mfin(s):
    return s.resample("ME").last()
def tiingo_m(t):
    s = pd.read_csv(D + f"tiingo_{t}.csv", index_col=0, parse_dates=True).iloc[:, 0]
    return mfin(s).pct_change()
def french(z, col="BIG HiBM"):
    txt = zipfile.ZipFile(D + z).read(zipfile.ZipFile(D + z).namelist()[0]).decode("latin-1").splitlines()
    i0 = next(i for i, l in enumerate(txt) if "Average Value Weighted Returns -- Monthly" in l)
    cab = [c.strip() for c in txt[i0 + 1].split(",")]
    filas = []
    for l in txt[i0 + 2:]:
        p = [c.strip() for c in l.split(",")]
        if len(p) < 2 or not p[0].isdigit() or len(p[0]) != 6: break
        filas.append(p)
    df = pd.DataFrame(filas, columns=cab).set_index(cab[0])
    s = pd.to_numeric(df[col]) / 100
    s.index = pd.to_datetime(s.index, format="%Y%m") + pd.offsets.MonthEnd(0)
    return s.where(s > -0.99)
def aqr(fich, hoja_cab, col):
    d = pd.read_excel(D + fich, header=hoja_cab)
    d = d.dropna(subset=[d.columns[0]])
    idx = pd.to_datetime(d.iloc[:, 0], errors="coerce")
    s = pd.Series(pd.to_numeric(d[col], errors="coerce").values, index=idx)
    s = s[s.index.notna()]; s.index = s.index + pd.offsets.MonthEnd(0)
    return s.dropna()

# Tipos y divisa
idx = pd.date_range("1996-01-31", FIN_M, freq="ME")
rusd = (mfin(fred("DTB3")).reindex(idx).ffill() / 100 / 12)
reur = (mfin(fred("IR3TIB01DEM156N")).reindex(idx).ffill() / 100 / 12)
eur = fred("DEXUSEU"); dem = fred("EXGEUS")
eurusd = pd.concat([mfin(1.95583 / dem[dem.index < eur.index[0]]), mfin(eur)]).sort_index()
eurusd = eurusd[~eurusd.index.duplicated(keep="last")].reindex(idx).ffill()
fx = eurusd.pct_change()                      # subida = el euro se aprecia
def a_eur(r_usd):                            # sin cubrir
    return (1 + r_usd) / (1 + fx) - 1
def cubierto(r_usd):
    return r_usd - rusd + reur
FEE = lambda x: x / 12

# S&P 500 en euros (la misma serie de la fórmula), a fin de mes
px = mfin(f["px_sp_eur"]).reindex(idx); r_sp = px.pct_change()
r_sp[pd.Timestamp("1998-01-31")] = px[pd.Timestamp("1998-01-31")] / f["px_sp_eur"].iloc[0] - 1   # primera compra: 02-01-1998

# 1) Tercio (proxy)
eu_v = french("french_Europe_6_Portfolios_ME_BE-ME_CSV.zip").reindex(idx)
us_v = french("french_6_Portfolios_2x3_CSV.zip").reindex(idx)
vtv, efv = tiingo_m("VTV").reindex(idx), tiingo_m("EFV").reindex(idx)
us_v = us_v.fillna(vtv); eu_v = eu_v.fillna(efv)          # últimos meses sin dato de French
r_tercio = 0.5 * a_eur(eu_v) + 0.5 * a_eur(us_v) - FEE(0.015)

# 2) Style Premia
cfp = "aqr_Century-of-Factor-Premia-Monthly.xlsx"
ms = aqr(cfp, 18, "All asset classes Multi-style").reindex(idx)
ms = ms * (0.10 / (ms["1990":"2013"].std() * 12 ** 0.5))
sp_proxy = rusd + RECORTE * ms - FEE(0.015)
qspix = tiingo_m("QSPIX").reindex(idx)
r_sp_usd = sp_proxy.where(qspix.isna(), qspix)
r_style = cubierto(r_sp_usd)

# 3) GEAR
ss = aqr(cfp, 18, "All Stock Selection Multi-style").reindex(idx)
ss = ss * (0.06 / (ss["1990":"2014"].std() * 12 ** 0.5))
g_proxy = rusd + RECORTE * ss - FEE(0.015)
qmnix = tiingo_m("QMNIX").reindex(idx)
r_gear = cubierto(g_proxy.where(qmnix.isna(), qmnix))

# 4) Global Allocation (núcleo TIPS largos)
gs10 = mfin(fred("GS10")).reindex(idx).ffill() / 100
bono10 = gs10.shift(1) / 12 - 8 * (gs10 - gs10.shift(1))
ltpz, tip = tiingo_m("LTPZ").reindex(idx), tiingo_m("TIP").reindex(idx)
r_ga_usd = ltpz.copy()
r_ga_usd = r_ga_usd.fillna(tip).fillna(bono10)
r_ga = cubierto(r_ga_usd) - FEE(0.013)

# 5) DBMFE (tendencia)
ts = aqr("aqr_Time-Series-Momentum-Factors-Monthly.xlsx", 17, "TSMOM").reindex(idx)
ts_net = rusd + 0.8 * ts - FEE(0.01)
aqmix, dbmf = tiingo_m("AQMIX").reindex(idx), tiingo_m("DBMF").reindex(idx)
r_tr_usd = ts_net.copy()
r_tr_usd[aqmix.notna()] = aqmix[aqmix.notna()]
r_tr_usd[idx >= "2019-06-30"] = dbmf[idx >= "2019-06-30"]
r_tr = cubierto(r_tr_usd)

# Letras en euros (mensual)
r_let = reur

COMP = pd.DataFrame({"tercio": r_tercio, "style": r_style, "gear": r_gear, "ga": r_ga, "tendencia": r_tr, "letras": r_let, "sp": r_sp})
P0 = {"tercio": 51, "style": 9.25, "gear": 9.25, "tendencia": 8.6}          # Global Allocation y satélites fuera (ver doc)
P1 = {"tercio": 51 * 0.74, "style": 9.25, "gear": 9.25, "tendencia": 8.6, "letras": 51 * 0.26}
def nav(pesos):
    w = pd.Series(pesos) / sum(pesos.values())
    return (COMP[w.index] * w).sum(axis=1, min_count=len(w))
r_anti, r_anti2 = nav(P0), nav(P1)

INI = pd.Timestamp("1998-01-31")
M = idx[(idx >= INI) & (idx <= FIN_M)]
falta = COMP.loc[M].isna().sum()
assert falta.sum() == 0, falta

# Flujos (los de la fórmula, por meses)
ap = f["aporte_formula"].copy(); ap_m = ap.groupby(ap.index.to_period("M")).sum()
flujo = pd.Series([ap_m.get(m.to_period("M"), 0.0) for m in M], index=M)
def dca(r):
    """aportación al principio del mes (se toma el valor de cierre del mes anterior)"""
    v, out = 0.0, []
    for m in M:
        v = (v + flujo[m]) * (1 + r[m])
        out.append(v)
    return pd.Series(out, index=M)
form = mfin(f["formula"]).reindex(M)
CART = {
    "1. Fórmula del S&P 500 (100 %)": form,
    "2. Anti-indexación actual (100 %)": dca(r_anti),
    "3. Anti-indexación con Tercio −26 % a letras (100 %)": dca(r_anti2),
    "4. 50 % fórmula + 50 % anti-indexación actual": 0.5 * form + 0.5 * dca(r_anti),
    "5. 80 % fórmula + 20 % Tercio": 0.8 * form + 0.2 * dca(r_tercio),
    "Ref. S&P 500 comprado cada mes, sin vender (100 %)": dca(r_sp),
    "Ref. letras (100 %)": dca(r_let),
}
def tir(v):
    fl = [(m, -flujo[m]) for m in M] + [(M[-1], float(v.iloc[-1]))]
    def vpn(t): return sum(c / (1 + t) ** ((d - fl[0][0]).days / 365.25) for d, c in fl)
    lo, hi = -0.9, 1.0
    for _ in range(200):
        mi = (lo + hi) / 2
        lo, hi = (mi, hi) if vpn(mi) > 0 else (lo, mi)
    return mi
def twr(v):
    fl = flujo.reindex(v.index).fillna(0)
    r = (v / (v.shift(1) + fl) - 1); r.iloc[0] = 0
    return r
TRAMOS = {"2000-03 a 2003-03 (estallido puntocom)": ("2000-03-31", "2003-03-31"), "2007-10 a 2009-02 (crisis financiera)": ("2007-10-31", "2009-02-28"),
          "2020-02 a 2020-03 (covid)": ("2020-02-29", "2020-03-31"), "2022 (inflación y subida de tipos)": ("2021-12-31", "2022-12-31"),
          "2003-03 a 2007-10 (bolsa alcista)": ("2003-03-31", "2007-10-31"), "2009-02 a 2021-12 (bolsa alcista larga)": ("2009-02-28", "2021-12-31"),
          "2023-01 a 2026-11 (bolsa alcista reciente)": ("2022-12-31", "2026-11-30")}
OUT = {"hasta": str(M[-1].date()), "aportado": round(float(flujo.sum())), "carteras": {}}
for k, v in CART.items():
    r = twr(v); ix = (1 + r).cumprod()
    d = {"valor_final": round(float(v.iloc[-1])), "TIR_%": round(100 * tir(v), 2),
         "rentab_anual_sin_aportaciones_%": round(100 * (float(ix.iloc[-1]) ** (12 / (len(ix) - 1)) - 1), 2),
         "volatilidad_%": round(100 * float(r.iloc[1:].std() * 12 ** 0.5), 1),
         "peor_caida_%": round(100 * float((ix / ix.cummax() - 1).min()), 1),
         "fecha_peor_caida": str((ix / ix.cummax() - 1).idxmin().date())[:7],
         "corr_con_S&P": round(float(r.iloc[1:].corr(r_sp.reindex(M).iloc[1:])), 2), "tramos_%": {}}
    for t, (a, b) in TRAMOS.items():
        d["tramos_%"][t] = round(100 * float(ix[b] / ix[a] - 1), 1)
    OUT["carteras"][k] = d
# Piezas sueltas (rentabilidad sin aportaciones)
OUT["piezas"] = {}
for c in ["tercio", "style", "gear", "ga", "tendencia", "letras", "sp"]:
    r = COMP[c].reindex(M); r.iloc[0] = 0; ix = (1 + r).cumprod()
    OUT["piezas"][c] = {"anual_%": round(100 * (float(ix.iloc[-1]) ** (12 / (len(ix) - 1)) - 1), 2), "vol_%": round(100 * float(r.std() * 12 ** 0.5), 1),
                        "peor_caida_%": round(100 * float((ix / ix.cummax() - 1).min()), 1), "corr_S&P": round(float(r.corr(r_sp.reindex(M))), 2),
                        "tramos_%": {t: round(100 * float(ix[b] / ix[a] - 1), 1) for t, (a, b) in TRAMOS.items()}}
# Comprobación de los equivalentes: correlación del equivalente con el fondo real donde se solapan
def corr_val(a, b):
    x = pd.concat([a, b], axis=1).dropna(); return (round(float(x.corr().iloc[0, 1]), 2), len(x))
OUT["validacion_equivalentes"] = {"Style Premia: factores AQR vs QSPIX": corr_val(sp_proxy, qspix),
                                  "GEAR: factores AQR vs QMNIX": corr_val(g_proxy, qmnix),
                                  "Tendencia: TSMOM vs AQMIX": corr_val(ts_net, aqmix), "Tendencia: TSMOM vs DBMF": corr_val(ts_net, dbmf)}
json.dump(OUT, open(f"sonda/cartera/resultado_recorte{RECORTE:g}.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(OUT, indent=1, ensure_ascii=False))

# ============================================================================
# Plan real: la fórmula, pero el dinero que la fórmula deja en letras (ECY <= 2,5 o tras el aviso de venta) va a la cartera anti-indexación.
# Mismas reglas que sim() de retro_extra.py (semanal). La rentabilidad mensual de la anti-indexación se reparte por igual entre las semanas del mes.
# ============================================================================
semw = f.index
def semanal_de_mensual(r_m):
    out = pd.Series(0.0, index=semw)
    for m, g in pd.Series(semw, index=semw).groupby(semw.to_period("M")):
        rm = r_m.get(m.to_timestamp("M"), np.nan)
        if pd.isna(rm): rm = 0.0
        out[g.index] = (1 + rm) ** (1 / len(g)) - 1
    return out
PXW = f["px_sp_eur"]; COSTE = 0.001
def plan(r_refugio_w):
    uds = caja = 0.0; serie = []; fuera = False; ops = []
    for k, w in enumerate(semw):
        if k > 0: caja *= (1 + r_refugio_w[w])
        nuevo_mes = k == 0 or w.month != semw[k - 1].month
        verde = f.at[w, "compra"] >= 40
        ok_ecy = f.at[w, "ecy"] > 2.5
        aviso = bool(f.at[w, "aviso_venta"]) and not verde
        if fuera and not aviso and verde:
            fuera = False; uds += caja * (1 - COSTE) / PXW[w]; ops.append(f"{w.date()} recompra"); caja = 0.0
        if nuevo_mes:
            a = f.at[w, "aporte_formula"]
            if not fuera and (k == 0 or ok_ecy):
                uds += (a + caja) * (1 - COSTE) / PXW[w]; caja = 0.0
            else:
                caja += a
        if aviso and uds > 0:
            caja += uds * PXW[w] * (1 - COSTE); uds = 0.0; fuera = True; ops.append(f"{w.date()} vende")
        serie.append(uds * PXW[w] + caja)
    return pd.Series(serie, index=semw), ops
chk, _ = plan(f["letras_semana"])
OUT["control_plan_con_letras_igual_a_formula"] = [round(float(chk.iloc[-1])), round(float(f["formula"].iloc[-1]))]
for nombre, r_m in (("6. Plan real: fórmula + lo que espera va a la anti-indexación actual", r_anti),
                    ("7. Plan real con Tercio −26 % a letras", r_anti2)):
    s, ops = plan(semanal_de_mensual(r_m))
    v = mfin(s).reindex(M)
    r = twr(v); ix = (1 + r).cumprod()
    OUT["carteras"][nombre] = {"valor_final": round(float(v.iloc[-1])), "TIR_%": round(100 * tir(v), 2),
        "rentab_anual_sin_aportaciones_%": round(100 * (float(ix.iloc[-1]) ** (12 / (len(ix) - 1)) - 1), 2),
        "volatilidad_%": round(100 * float(r.iloc[1:].std() * 12 ** 0.5), 1), "peor_caida_%": round(100 * float((ix / ix.cummax() - 1).min()), 1),
        "fecha_peor_caida": str((ix / ix.cummax() - 1).idxmin().date())[:7], "corr_con_S&P": round(float(r.iloc[1:].corr(r_sp.reindex(M).iloc[1:])), 2),
        "tramos_%": {t: round(100 * float(ix[b] / ix[a] - 1), 1) for t, (a, b) in TRAMOS.items()}}
# % del tiempo que la fórmula está fuera del S&P (todo o parte en letras)
OUT["semanas_con_ECY_bajo_2,5_%"] = round(100 * float((f["ecy"] <= 2.5).mean()), 1)
json.dump(OUT, open(f"sonda/cartera/resultado_recorte{RECORTE:g}.json", "w"), indent=1, ensure_ascii=False)

# Variantes: lo que espera por ECY bajo va a la anti-indexación, pero lo vendido por el aviso de venta va a letras
# (8) y además, con el aviso activo, también la anti-indexación pasa a letras (9). Todo vuelve al S&P en la recompra.
def plan2(r_espera_w, mover_anti):
    uds = espera = venta = 0.0; serie = []; fuera = False; let = f["letras_semana"]
    for k, w in enumerate(semw):
        if k > 0:
            espera *= (1 + r_espera_w[w]); venta *= (1 + let[w])
        nuevo_mes = k == 0 or w.month != semw[k - 1].month
        verde = f.at[w, "compra"] >= 40
        ok_ecy = f.at[w, "ecy"] > 2.5
        aviso = bool(f.at[w, "aviso_venta"]) and not verde
        if fuera and not aviso and verde:
            fuera = False; uds += (espera + venta) * (1 - COSTE) / PXW[w]; espera = venta = 0.0
        if nuevo_mes:
            a = f.at[w, "aporte_formula"]
            if not fuera and (k == 0 or ok_ecy):
                uds += (a + espera + venta) * (1 - COSTE) / PXW[w]; espera = venta = 0.0
            elif fuera:
                venta += a
            else:
                espera += a
        if aviso and uds > 0:
            venta += uds * PXW[w] * (1 - COSTE); uds = 0.0; fuera = True
        if aviso and mover_anti and espera > 0:
            venta += espera * (1 - COSTE); espera = 0.0
        serie.append(uds * PXW[w] + espera + venta)
    return pd.Series(serie, index=semw)
for nombre, r_m, mv in (("8. Plan: espera en anti-indexación, lo vendido a letras", r_anti, False),
                        ("9. Plan: como 8 y con el aviso de venta también la anti-indexación a letras", r_anti, True),
                        ("10. Como 9 con Tercio −26 % a letras", r_anti2, True)):
    v = mfin(plan2(semanal_de_mensual(r_m), mv)).reindex(M)
    r = twr(v); ix = (1 + r).cumprod()
    OUT["carteras"][nombre] = {"valor_final": round(float(v.iloc[-1])), "TIR_%": round(100 * tir(v), 2),
        "rentab_anual_sin_aportaciones_%": round(100 * (float(ix.iloc[-1]) ** (12 / (len(ix) - 1)) - 1), 2),
        "volatilidad_%": round(100 * float(r.iloc[1:].std() * 12 ** 0.5), 1), "peor_caida_%": round(100 * float((ix / ix.cummax() - 1).min()), 1),
        "fecha_peor_caida": str((ix / ix.cummax() - 1).idxmin().date())[:7], "corr_con_S&P": round(float(r.iloc[1:].corr(r_sp.reindex(M).iloc[1:])), 2),
        "tramos_%": {t: round(100 * float(ix[b] / ix[a] - 1), 1) for t, (a, b) in TRAMOS.items()}}
json.dump(OUT, open(f"sonda/cartera/resultado_recorte{RECORTE:g}.json", "w"), indent=1, ensure_ascii=False)
