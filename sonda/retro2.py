"""Comprobación 2 (06-12-2026): filtros de tendencia, crédito/estrés, ciclo, liquidez y régimen macro. Reglas fijadas de antemano."""
import importlib.util, json, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py")
dg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dg)
T0 = time.time()
OUT = {}


def log(*a):
    print(f"[{time.time() - T0:5.0f}s]", *a, flush=True)


df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
ADJ = {t: g.set_index("fecha").sort_index()["adj"].astype(float).resample("W-FRI").last().dropna() for t, g in df.groupby("ticker")}
FIN = ADJ["SPY"].index[-1] - pd.Timedelta(days=7)
ADJ = {t: s[s.index <= FIN] for t, s in ADJ.items()}
F = {k: dg.fred(k) for k in ("DTB3", "BAA10Y", "GACDFSA066MSFRBPHI", "GACDISA066MSFRBNY", "CPIAUCSL", "ICSA", "SAHMREALTIME",
                             "NFCI", "WALCL", "WTREGEN", "RRPONTSYD")}
vix = dg.cboe_indice("VIX"); vix3 = dg.cboe_indice("VIX3M")
log("datos")
tb = F["DTB3"].resample("W-FRI").last().ffill()
caja_tb = (1 + tb / 100 * 7 / 360).cumprod()
bil = ADJ["BIL"]
caja = pd.concat([caja_tb[caja_tb.index < bil.index[0]] / caja_tb.asof(bil.index[0]) * bil.iloc[0], bil]).sort_index()
caja = caja[~caja.index.duplicated()]
r_caja_w = caja.pct_change()


def met(r, rc, per=52.18):
    r = r.dropna()
    v = (1 + r).cumprod()
    a = len(r) / per
    ex = r - rc.reindex(r.index).fillna(0)
    return {"desde": str(r.index[0].date()), "cagr": round(100 * (v.iloc[-1] ** (1 / a) - 1), 2), "vol": round(100 * r.std() * np.sqrt(per), 2),
            "sharpe": round(float(ex.mean() / ex.std() * np.sqrt(per)), 2), "max_caida": round(100 * (v / v.cummax() - 1).min(), 1)}


def per(r, a, b):
    x = r[(r.index > pd.Timestamp(a)) & (r.index <= pd.Timestamp(b))].dropna()
    return round(100 * ((1 + x).prod() - 1), 1)


PER = {"2008": ("2007-10-31", "2009-02-28"), "2020": ("2020-01-31", "2020-03-31"), "2022": ("2021-12-31", "2022-12-31"),
       "2009-2019": ("2009-02-28", "2020-01-31")}

# ---------- 1) Filtros de tendencia publicados (mensuales), mismos motores que la web
M = {t: s.resample("ME").last() for t, s in ADJ.items()}
caja_m = caja.resample("ME").last()
r_caja_m = caja_m.pct_change()
mot = [t for t, _ in dg.MOTORES if t in M and dg.GRUPO.get(t) not in dg.EXCLUIR_TOP]
meses = [m for m in caja_m.index if m >= pd.Timestamp("2003-12-31")]
res_t = {}
for nombre, regla in (("Sin filtro (todos a partes iguales)", lambda s, m: True),
                      ("Faber: precio sobre su media de 10 meses", lambda s, m: s.loc[:m].iloc[-1] > s.loc[:m].iloc[-10:].mean()),
                      ("Momentum 12 meses frente a liquidez (Moskowitz)", lambda s, m: (s.loc[:m].iloc[-1] / s.loc[:m].iloc[-13] - 1) >
                       (caja_m.loc[:m].iloc[-1] / caja_m.loc[:m].iloc[-13] - 1))):
    out = {}
    for i, m in enumerate(meses[:-1]):
        sig = meses[i + 1]
        disp = [t for t in mot if len(M[t].loc[:m]) >= 13]
        if not disp:
            continue
        w = 1 / len(disp)
        r = 0.0
        for t in disp:
            rt = M[t].get(sig) / M[t].loc[:m].iloc[-1] - 1 if sig in M[t].index else 0.0
            r += w * (rt if regla(M[t], m) else r_caja_m.get(sig, 0.0))
        out[sig] = r
    s = pd.Series(out)
    res_t[nombre] = {**met(s, r_caja_m, 12), **{k: per(s, *v) for k, v in PER.items()}}
spy_m = M["SPY"].pct_change()
res_t["S&P 500"] = {**met(spy_m[spy_m.index > meses[0]], r_caja_m, 12), **{k: per(spy_m, *v) for k, v in PER.items()}}
OUT["tendencia"] = res_t
log("tendencia")

# ---------- 2) Señales de la web frente a la rentabilidad posterior del S&P 500 (semanal)
spy = ADJ["SPY"]
fwd = {h: spy.shift(-h) / spy - 1 for h in (13, 26, 52)}
baa_w = F["BAA10Y"].resample("W-FRI").last().dropna()
rv_w = (vix.resample("W-FRI").last() / vix3.resample("W-FRI").last()).dropna()


def tabla(cond, nombre):
    o = {}
    for k, msk in cond.items():
        msk = msk.reindex(spy.index).fillna(False).astype(bool)
        x = {h: fwd[h][msk].dropna() for h in fwd}
        o[k] = {"semanas": int(msk.sum()), **{f"f{h}": round(100 * x[h].mean(), 1) if len(x[h]) else None for h in fwd},
                "f52_neg_%": round(100 * (x[52] < 0).mean(), 0) if len(x[52]) else None}
    o["todas"] = {"semanas": int(len(spy)), **{f"f{h}": round(100 * fwd[h].dropna().mean(), 1) for h in fwd},
                  "f52_neg_%": round(100 * (fwd[52].dropna() < 0).mean(), 0)}
    OUT[nombre] = o


# B · Estrés (voto de la convicción)
sube = baa_w > baa_w.shift(13)
idx = baa_w.index.intersection(rv_w.index)
votoB = pd.Series(0, index=idx)
votoB[(~sube.reindex(idx)) & (rv_w.reindex(idx) < 1)] = 1
votoB[(sube.reindex(idx)) & (rv_w.reindex(idx) > 1)] = -1
tabla({"+1 (crédito bajando y VIX en contango)": votoB == 1, "0": votoB == 0, "−1 (crédito subiendo y VIX invertido)": votoB == -1}, "voto_B_estres")
# Veto por crédito (regla de la puerta)
veto = (baa_w / baa_w.shift(13) - 1 >= 0.30) & ((baa_w - baa_w.shift(4)) > (baa_w.shift(4) - baa_w.shift(8)))
tabla({"veto activo": veto, "sin veto": ~veto}, "veto_credito")
# Diferencial Baa en tendencia (sobre su media de 40 semanas) – contraste simple
tabla({"Baa sobre su media de 40 sem.": baa_w > baa_w.rolling(40).mean(), "Baa bajo su media": baa_w <= baa_w.rolling(40).mean()}, "baa_tendencia")
# A · Ciclo económico (voto): encuestas Fed (media 3 meses) y peticiones de subsidio (media 4 sem.), cambio a 6 meses / 13 sem.; Sahm
enc = pd.concat([F["GACDFSA066MSFRBPHI"], F["GACDISA066MSFRBNY"]], axis=1).mean(axis=1).rolling(3).mean().dropna()
enc.index = enc.index + pd.offsets.MonthEnd(0) + pd.Timedelta(days=21)          # publicación a mediados del mes siguiente
mejora_c = (enc > enc.shift(6)).resample("W-FRI").last().ffill()
icsa = F["ICSA"].resample("W-FRI").last().rolling(4).mean()
mejora_s = icsa < icsa.shift(13)
sahm = F["SAHMREALTIME"].copy(); sahm.index = sahm.index + pd.offsets.MonthEnd(0) + pd.Timedelta(days=7)
sahm_w = (sahm >= 0.5).resample("W-FRI").last().ffill()
ix = mejora_c.index.intersection(mejora_s.index).intersection(sahm_w.index)
votoA = pd.Series(0, index=ix)
votoA[(mejora_c.reindex(ix).astype(bool)) & (mejora_s.reindex(ix).astype(bool))] = 1
votoA[(sahm_w.reindex(ix).astype(bool)) | ((~mejora_c.reindex(ix).astype(bool)) & (~mejora_s.reindex(ix).astype(bool)))] = -1
tabla({"+1": votoA == 1, "0": votoA == 0, "−1": votoA == -1}, "voto_A_ciclo")
# C · Liquidez (voto): liquidez neta de la Fed (13 sem.) y NFCI
a = F["WALCL"].resample("W-FRI").last(); b = F["WTREGEN"].resample("W-FRI").last(); c = F["RRPONTSYD"].resample("W-FRI").last() * 1000
liq = pd.concat([a, b, c], axis=1).ffill().dropna()
liq = liq.iloc[:, 0] - liq.iloc[:, 1] - liq.iloc[:, 2]
nf = F["NFCI"].resample("W-FRI").last()
ix = liq.index.intersection(nf.index)
l_sube = (liq > liq.shift(13)).reindex(ix); n_baja = (nf < nf.shift(13)).reindex(ix)
votoC = pd.Series(0, index=ix)
votoC[l_sube & n_baja] = 1
votoC[(~l_sube) & (~n_baja)] = -1
tabla({"+1": votoC == 1, "0": votoC == 0, "−1": votoC == -1}, "voto_C_liquidez")
log("votos")

# ---------- 3) Régimen macro: ¿le va mejor a lo que la web dice que «favorece»?
cpi = F["CPIAUCSL"]; infl = (cpi / cpi.shift(12) - 1).dropna() * 100
crec = pd.concat([F["GACDFSA066MSFRBPHI"], F["GACDISA066MSFRBNY"]], axis=1).mean(axis=1).rolling(3).mean().dropna()
regm = pd.DataFrame({"c": crec > crec.shift(6), "i": infl > infl.shift(6)}).dropna()
regm.index = regm.index + pd.offsets.MonthEnd(0) + pd.offsets.MonthEnd(1)       # un mes de retraso
nombre_reg = {(True, False): "RECUPERACIÓN", (True, True): "SOBRECALENTAMIENTO", (False, True): "ESTANFLACIÓN", (False, False): "DESACELERACIÓN"}
regm["reg"] = [nombre_reg[(bool(c), bool(i))] for c, i in zip(regm["c"], regm["i"])]
activos = {"Bolsa EE. UU. (SPY)": "SPY", "Bonos 7-10 (IEF)": "IEF", "Bonos largos (TLT)": "TLT", "Materias primas (DBC)": "DBC",
           "Energía (XLE)": "XLE", "Oro (GLD)": "GLD", "Value (VTV)": "VTV"}
reg_tab = {}
for nom, t in activos.items():
    s = M[t]
    f12 = (s.shift(-12) / s - 1) * 100 - (caja_m.shift(-12) / caja_m - 1).reindex(s.index) * 100
    x = pd.DataFrame({"f": f12, "reg": regm["reg"].reindex(s.index)}).dropna()
    reg_tab[nom] = {r: {"meses": int((x["reg"] == r).sum()), "exceso_12m": round(float(x[x["reg"] == r]["f"].mean()), 1)} for r in nombre_reg.values()}
    reg_tab[nom]["todas"] = round(float(x["f"].mean()), 1)
OUT["regimen"] = reg_tab
OUT["regimen_meses"] = regm["reg"].value_counts().to_dict()
log("regimen")
json.dump(OUT, open("sonda/retro2.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
