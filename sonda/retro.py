"""Comprobación en retrospectiva del diagnosticador (06-12-2026). Sin optimizar nada: reglas tal cual están."""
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


# ---------------- Datos
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
ADJ, CLO = {}, {}
for t, g in df.groupby("ticker"):
    g = g.set_index("fecha").sort_index()
    ADJ[t] = g["adj"].astype(float).resample("W-FRI").last().dropna()
    CLO[t] = g["close"].astype(float).resample("W-FRI").last().dropna()
FIN = ADJ["SPY"].index[-1] - pd.Timedelta(days=7)        # solo semanas cerradas
for d in (ADJ, CLO):
    for t in d:
        d[t] = d[t][d[t].index <= FIN]
dtb3 = dg.fred("DTB3")
baa = dg.fred("BAA10Y")
vix = dg.cboe_indice("VIX")
vix3 = dg.cboe_indice("VIX3M")
sh = dg.shiller()
log("datos cargados")
# Liquidez: BIL empalmado con letras a 3 meses (DTB3) antes de 2007
tb = dtb3.resample("W-FRI").last().ffill()
caja_tb = (1 + tb / 100 * 7 / 360).cumprod()
bil = ADJ["BIL"]
f0 = bil.index[0]
caja = pd.concat([caja_tb[caja_tb.index < f0] / caja_tb.asof(f0) * bil.iloc[0], bil]).sort_index()
caja = caja[~caja.index.duplicated()]
r_caja = caja.pct_change()
baa_w = baa.resample("W-FRI").last().dropna()
ratio_w = (vix.resample("W-FRI").last() / vix3.resample("W-FRI").last()).dropna()
ecy_m = sh["ECY"].dropna()
ecy_m.index = pd.to_datetime(ecy_m.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)   # un mes de retraso de publicación


def metricas(r, nombre):
    r = r.dropna()
    if len(r) < 52:
        return None
    v = (1 + r).cumprod()
    años = len(r) / 52.18
    cagr = v.iloc[-1] ** (1 / años) - 1
    vol = r.std() * np.sqrt(52)
    rc = r_caja.reindex(r.index).fillna(0)
    sharpe = (r - rc).mean() / (r - rc).std() * np.sqrt(52) if (r - rc).std() > 0 else np.nan
    dd = (v / v.cummax() - 1).min()
    return {"nombre": nombre, "desde": str(r.index[0].date()), "cagr": round(100 * cagr, 2), "vol": round(100 * vol, 2),
            "sharpe": round(float(sharpe), 2), "max_caida": round(100 * dd, 1)}


def tramo(r, a, b):
    x = r[(r.index > pd.Timestamp(a)) & (r.index <= pd.Timestamp(b))].dropna()
    return round(100 * ((1 + x).prod() - 1), 1) if len(x) else None


PERIODOS = {"2003-2007 subida": ("2003-12-31", "2007-10-12"), "2008 crisis (oct07-mar09)": ("2007-10-12", "2009-03-06"),
            "2009-2019 subida": ("2009-03-06", "2020-02-21"), "2020 covid (feb-mar)": ("2020-02-21", "2020-03-27"),
            "2022 (año)": ("2021-12-31", "2022-12-30"), "2023-2026": ("2022-12-30", "2026-12-31")}


# ---------------- A) Rotación de motores con las reglas de fase
def fases_semanales(imp_sem):
    dg.IMPULSO_SEM = imp_sem
    motores = [t for t, _ in dg.MOTORES if t in ADJ]
    F = {}
    for t in motores:
        rs, X, Y = dg.rrg(ADJ[t], caja.reindex(ADJ[t].index).ffill())
        XY = pd.concat([X, Y], axis=1).dropna()
        if len(XY) < 30:
            continue
        X, Y = XY.iloc[:, 0], XY.iloc[:, 1]
        pr = CLO[t]
        fs, y4 = {}, {}
        for w in XY.index[12:]:
            f, ex = dg.fase_motor(pr.loc[:w], rs.loc[:w], X.loc[:w], Y.loc[:w], t)
            fs[w] = (f, bool(ex["c_alc"]), float(Y.loc[w]), float(Y.loc[w] - Y.shift(4).loc[w]) if pd.notna(Y.shift(4).loc[w]) else 0.0)
        F[t] = fs
    return F


def estrategias(F, nombre):
    semanas = sorted(set().union(*[set(v) for v in F.values()]))
    semanas = [w for w in semanas if w >= pd.Timestamp("2003-12-31")]
    R = {t: ADJ[t].pct_change() for t in F}
    pesos_fase, pesos_top, pesos_eq = {}, {}, {}
    for w in semanas:
        cand = {t: F[t][w] for t in F if w in F[t] and dg.GRUPO.get(t) not in dg.EXCLUIR_TOP}
        if not cand:
            continue
        sel = [t for t, v in cand.items() if v[0] in ("ARRANQUE", "ACELERACIÓN")]
        pesos_fase[w] = {t: 1 / len(sel) for t in sel} if sel else {}
        amp = sorted([t for t, v in cand.items() if v[0] == "ACELERACIÓN" and not v[1]], key=lambda t: -cand[t][2])[:3]
        con = sorted([t for t, v in cand.items() if v[0] == "ARRANQUE"], key=lambda t: -cand[t][2])[:3]
        top = amp + con
        pesos_top[w] = {t: 1 / len(top) for t in top} if top else {}
        pesos_eq[w] = {t: 1 / len(cand) for t in cand}

    def rentab(pesos, coste=0.001, mensual=False):
        ws = sorted(pesos)
        out, prev, cartera_actual = {}, {}, {}
        for i, w in enumerate(ws[:-1]):
            sig = ws[i + 1]
            if (not mensual) or (sig.month != w.month) or not cartera_actual:
                nuevo = pesos[w]
            else:
                nuevo = cartera_actual
            giro = sum(abs(nuevo.get(t, 0) - prev.get(t, 0)) for t in set(nuevo) | set(prev))
            p_caja = 1 - sum(nuevo.values())
            r = sum(p * R[t].get(sig, 0.0) for t, p in nuevo.items() if pd.notna(R[t].get(sig, np.nan))) + p_caja * r_caja.get(sig, 0.0)
            out[sig] = r - coste * giro
            prev = cartera_actual = nuevo
        return pd.Series(out)

    res = {}
    for k, (pes, mens) in {"Fases (semanal)": (pesos_fase, False), "Fases (mensual)": (pesos_fase, True),
                           "TOP 3 ampliar+construir (semanal)": (pesos_top, False), "TOP 3 (mensual)": (pesos_top, True),
                           "Todos los motores a partes iguales (mensual)": (pesos_eq, True)}.items():
        r = rentab(pes, mensual=mens)
        m = metricas(r, f"{k} [{nombre}]")
        m["periodos"] = {p: tramo(r, *ab) for p, ab in PERIODOS.items()}
        m["en_liquidez_%"] = round(100 * np.mean([1 - sum(pes[w].values()) for w in pes]), 0)
        res[k] = m
    return res


ref = {}
spy_r = ADJ["SPY"].pct_change()
sesenta = (0.6 * ADJ["SPY"].pct_change() + 0.4 * ADJ["IEF"].pct_change())
for nom, r in (("S&P 500 (SPY) comprar y mantener", spy_r), ("60/40 SPY/IEF (rebalanceo semanal)", sesenta), ("Liquidez", r_caja)):
    r = r[r.index > pd.Timestamp("2003-12-31")]
    m = metricas(r, nom)
    m["periodos"] = {p: tramo(r, *ab) for p, ab in PERIODOS.items()}
    ref[nom] = m
OUT["referencias"] = ref
for imp in (8, 4):
    F = fases_semanales(imp)
    log("fases calculadas", imp)
    OUT[f"rotacion_{imp}sem"] = estrategias(F, f"corto plazo {imp} sem.")
    log("estrategias", imp)
dg.IMPULSO_SEM = 8

# ---------------- B) Condiciones de indexación del S&P 500 y puerta: rentabilidad posterior
spy_c, spy_a = CLO["SPY"], ADJ["SPY"]
fwd = {h: spy_a.shift(-h) / spy_a - 1 for h in (26, 52, 156)}
filas = []
for w in spy_a.index:
    if w < pd.Timestamp("1997-12-31"):
        continue
    b, rv = baa_w.loc[:w], ratio_w.loc[:w]
    comun = dg.puerta_comun(b, rv if len(rv) > 40 else None)
    e = ecy_m[ecy_m.index <= w]
    ecy = float(e.iloc[-1]) if len(e) else None
    c = dg.condicion_indice(spy_a.loc[:w], caja.reindex(spy_a.index).ffill().loc[:w], comun, ecy, True, spy_c.loc[:w], "SPY")
    if not c:
        continue
    filas.append({"w": w, "nivel": c["nivel"], "tramo": c["tramo"], "puntos": c["puntos"], "ecy": ecy,
                  **{f"f{h}": fwd[h].get(w, np.nan) for h in fwd}})
C = pd.DataFrame(filas).set_index("w")
log("condiciones calculadas", len(C))
base = {f"f{h}": round(100 * C[f"f{h}"].mean(), 1) for h in fwd}
por_nivel = {}
for n in dg.NIVELES:
    x = C[C["nivel"] == n]
    if len(x):
        por_nivel[n] = {"semanas": int(len(x)), "%": round(100 * len(x) / len(C), 1),
                        **{f"f{h}": round(100 * x[f"f{h}"].mean(), 1) for h in fwd},
                        "f52_neg_%": round(100 * (x["f52"] < 0).mean(), 0)}
por_tramo = {}
for k in range(4):
    x = C[C["tramo"] == k]
    if len(x):
        por_tramo[k] = {"semanas": int(len(x)), **{f"f{h}": round(100 * x[f"f{h}"].mean(), 1) for h in fwd},
                        "f52_neg_%": round(100 * (x["f52"] < 0).mean(), 0)}
# episodios: primera semana de cada tramo >= 1 tras 13 semanas sin tramo
ep = []
act = C["tramo"] >= 1
prev_off = 99
for w, a in act.items():
    if a and prev_off >= 13:
        x = C.loc[w]
        ep.append({"fecha": str(w.date()), "tramo": int(x["tramo"]), "puntos": int(x["puntos"]), "ecy": None if pd.isna(x["ecy"]) else round(x["ecy"], 2),
                   **{f"f{h}": None if pd.isna(x[f"f{h}"]) else round(100 * x[f"f{h}"], 1) for h in fwd}})
    prev_off = 0 if a else prev_off + 1
# techo de valoración: invertido = techo(ECY) × tramo / 3, sin vender nunca (como dice el plan)
techo = lambda e: 0 if e is None or e < 1.5 else 1 / 3 if e < 3 else 2 / 3 if e < 4.5 else 1   # noqa
inv, serie = 0.0, {}
for w, x in C.iterrows():
    inv = max(inv, techo(x["ecy"]) * x["tramo"] / 3)
    serie[w] = inv
inv_s = pd.Series(serie)
r_p = (inv_s.shift(1) * spy_a.pct_change().reindex(inv_s.index) + (1 - inv_s.shift(1)) * r_caja.reindex(inv_s.index).fillna(0)).dropna()
OUT["indexacion"] = {"desde": str(C.index[0].date()), "base_media": base, "por_nivel": por_nivel, "por_tramo": por_tramo, "episodios_tramo": ep,
                     "plan_puerta_techo": metricas(r_p, "Plan de entrada (puerta × techo ECY, sin vender)"),
                     "plan_invertido_final": round(float(inv_s.iloc[-1]), 2),
                     "plan_fechas_subida": {str(k.date()): round(float(v), 2) for k, v in inv_s[inv_s.diff() > 0].items()},
                     "spy_mismo_periodo": metricas(spy_a.pct_change().reindex(inv_s.index).dropna(), "S&P 500 mismo periodo")}
json.dump(OUT, open("sonda/retro.json", "w"), ensure_ascii=False, indent=1, default=str)
log("FIN")
print(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
