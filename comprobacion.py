"""Comprobación histórica de las señales de la web, repetida con los datos de hoy (botón «Repetir la comprobación»).

Repite, con las mismas reglas que usa la web (las funciones salen de diagnosticador.py), la comprobación 22 de la puntuación
(eficacia de cada señal y resultado por franjas) y la del peligro (S&P 500 bajo su media de 40 semanas y las alarmas que hacen falta, según cómo de cara esté la bolsa).
No comprueba la estrategia completa de la cartera (eso es la tabla «Qué habría pasado» de las INSTRUCCIONES).

Consumo: los precios del S&P 500 salen del archivo privado (privado/precios_tiingo.csv: ninguna consulta a Tiingo ni a Yahoo), 13 series de FRED,
2 archivos de Cboe (VIX y VIX3M) y 1 de Shiller. Salida: docs/comprobacion.json, docs/comprobacion.html y docs/comprobacion.txt.
"""
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
import reglas  # noqa: E402
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py")
dg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dg)

AHORA = pd.Timestamp.now(tz="UTC").tz_convert("Europe/Madrid").tz_localize(None)
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def dia(t):
    return f"{DIAS[t.weekday()]} {t:%d-%m-%Y}"


def f1(x, dec=1, suf=""):
    return dg.fmt(x, dec, suf)


def sem(n):
    return f"{n} semana" + ("" if n == 1 else "s")


def caida(x):
    return "ninguna" if x is not None and x >= 0 else pc(x)


def pc(x):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x * 100:+.0f} %".replace(".", ",").replace("-", "−")


# ---------------------------------------------------------------- datos
df = pd.read_csv(dg.archivo.ruta("precios_tiingo.csv"), parse_dates=["fecha"])
g = df[df.ticker == "SPY"].set_index("fecha").sort_index()
spy_adj, spy_clo = g["adj"].astype(float), g["close"].astype(float)
ultimo = spy_adj.index[-1]
adj = spy_adj.resample("W-FRI").last().dropna()
clo = spy_clo.resample("W-FRI").last().dropna()
adj, clo = adj[adj.index <= ultimo], clo[clo.index <= ultimo]          # solo semanas cerradas
W = adj.index
FIN = W[-1]

vix_d = dg.cboe_indice("VIX")
vix3_d = dg.cboe_indice("VIX3M")
vix_w = vix_d.resample("W-FRI").last().reindex(W).ffill()
ratio_w = (vix_d.resample("W-FRI").last() / vix3_d.resample("W-FRI").last()).dropna()
baa_w = dg.fred("BAA10Y").resample("W-FRI").last().dropna()
sh = dg.shiller()
ecy_mes = sh["ECY"].dropna()
ecy_sale = pd.to_datetime(ecy_mes.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)      # cuándo se conoce
ecy = ecy_mes.copy()
ecy.index = ecy_sale                                                                          # un mes de retraso, como en la web
ecy_w = ecy.resample("W-FRI").last().reindex(W).ffill()


S = pd.DataFrame(index=W)
# Salidas de fondos (Fed Z.1): umbral 20 mil M$ de dic-2018 actualizado con el IPC, vigente desde la publicación (+72 días)
fq = dg.fred("BOGZ1FA653064100Q").add(dg.fred("BOGZ1FA563064100Q"), fill_value=0) / 4 / 1000
fq.index = fq.index + pd.offsets.QuarterEnd(0)
ipc_d = ipc_m = dg.fred("CPIAUCSL")                          # cada serie se pide una sola vez
ipc = ipc_m.resample("QE").mean()
um = (20 * ipc / float(ipc[ipc.index <= "2018-12-31"].iloc[-1])).reindex(fq.index).ffill()
sal = pd.Series(np.nan, index=W)
for q in fq.index:
    sal[W >= q + pd.Timedelta(days=72)] = float(fq[q] <= -um[q]) if pd.notna(um[q]) else np.nan
S["salidas"] = sal.fillna(0).astype(bool)
# Capitulación a largo
vix_sem = vix_d.resample("W-FRI").last().dropna()
def capitulacion(w):               # la misma función que usa la web, con lo que se sabía cada viernes
    r_ = dg.sentimiento_largo(ecy_mes[ecy_sale <= w], vix_sem[vix_sem.index <= w], clo[clo.index <= w])
    return None not in r_ and sum(r_) / 3 < 20
S["cap_largo"] = pd.Series([capitulacion(w) for w in W], index=W).astype(float).rolling(reglas.CAP_SEMANAS, min_periods=1).max().values > 0          # en alguna de las 13 últimas semanas
# Las cuatro señales de la entrada y la confirmación
comp = []
for w in W:
    rv = ratio_w.loc[:w]
    com = dg.puerta_comun(baa_w.loc[:w], rv if len(rv) > 40 else None)
    pu = dg.puerta_indice(clo.loc[:w])
    comp.append((bool(pu["ma200"]), bool(com["credito"]), bool(com["vix"])))
S["media200"] = [x[0] for x in comp]
S["credito_giro"] = [x[1] for x in comp]
S["vix_contango"] = [x[2] for x in comp]
S["confirmacion"] = (clo > clo.rolling(40).mean()).values
# Liquidez favorable
a = walcl_w = dg.fred("WALCL").resample("W-FRI").last()
b = dg.fred("WTREGEN").resample("W-FRI").last()
c = dg.fred("RRPONTSYD").resample("W-FRI").last() * 1000
liq = pd.concat([a, b, c], axis=1).ffill().dropna()
liq = liq.iloc[:, 0] - liq.iloc[:, 1] - liq.iloc[:, 2]
nf = dg.fred("NFCI").resample("W-FRI").last().reindex(liq.index).ffill()
S["liquidez"] = ((liq > liq.shift(13)) & (nf < nf.shift(13))).reindex(W).fillna(False).astype(bool)
liq_desde = liq.index[13]
# Estrés de crédito extremo
S["estres_extremo"] = ((baa_w > baa_w.shift(13)) & (ratio_w.reindex(baa_w.index) > 1)).reindex(W).fillna(False).astype(bool)
# Hundimiento y recuperación, con la misma función que usa la web y lo que se sabía cada viernes
am, propias = dg.amplitud_que_decide(dg.leer_hist("amplitud.csv"))
def amplitud(w):
    r_ = dg.senales_amplitud(am[am.index <= w], propias, spy_clo, w) or {}
    return bool(r_.get("hundimiento")), int(r_.get("recuperacion") or 0)
_am = [amplitud(w) for w in W]
S["hundimiento"], S["recuperacion"] = [x[0] for x in _am], [x[1] for x in _am]
# Peligro, con las funciones de la web y lo que se sabía cada viernes: Sahm en tiempo real, ~38 días después del inicio del mes; IPC, ~48 días; Shiller, un mes de retraso
sahm_d = dg.fred("SAHMREALTIME").dropna()
sahm = sahm_d.copy()
sahm.index = pd.to_datetime(sahm.index) + pd.Timedelta(days=38)
sahm_w = sahm.resample("W-FRI").last().ffill().reindex(W, method="ffill")
ipc_m = ipc_m.dropna().resample("MS").last().interpolate(limit_area="inside")
infla = (ipc_m / ipc_m.shift(12) - 1) * 100
infla = ((infla - infla.shift(reglas.INFLA_MESES) >= reglas.INFLA) & (infla > reglas.INFLA_MIN))[18:]
infla.index = infla.index + pd.Timedelta(days=48)
nivel_w = ((ipc_m / ipc_m.shift(12) - 1) * 100).rename(lambda x: x + pd.Timedelta(days=48)).resample("W-FRI").last().ffill().reindex(W, method="ffill")
infla_w = infla.resample("W-FRI").last().ffill().reindex(W, method="ffill").astype(bool)
curva_d, m40 = dg.fred("T10Y3M"), clo.rolling(reglas.MEDIA).mean()
sh_sale = sh.index + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)
fase_w = dict(zip(clo.index, (reglas._unico(e_[0] for e_ in x) for x in reglas.fases(clo, dg.alarmas_por_semana(clo.index, sahm_d, ipc_d, curva_d, sh["GS10"]), dg.panel_por_semana(am, propias, spy_clo, clo.index)))))
fed_w = (walcl_w / walcl_w.shift(reglas.FED_SEMANAS) - 1) * 100
def lo_que_decide(w):
    """reglas.DATOS, con lo que se sabía ese viernes."""
    crece = fed_w.get(w)
    return {"ecy": float(ecy_w[w]), "cape": dg.cape_al_viernes(sh[sh_sale <= w], spy_clo, w)[0], "paro": bool(sahm_w[w] >= reglas.SAHM), "inflacion": bool(infla_w[w]),
            "curva": dg.curva_minima(curva_d, sh["GS10"], w) < 0, "bajo": bool(clo[w] <= m40[w]), "fase": fase_w[w], "fed": bool(crece is not None and crece >= reglas.FED and nivel_w[w] < reglas.FED_INFLA)}

# Resultados futuros (S&P 500 con dividendos)
r12 = adj.shift(-52) / adj - 1
r36 = adj.shift(-156) / adj - 1
dd12 = pd.Series([adj.iloc[i + 1:i + 53].min() if i + 52 < len(adj) else np.nan for i in range(len(adj))], index=W) / adj - 1
S["r12"], S["r36"], S["dd12"] = r12, r36, dd12
S = S[S.index >= "1998-01-02"]
S["ideal"] = np.where(S["r36"].notna(), ((S["r12"] > 0) & (S["r36"] > 0) & (S["dd12"] > -0.10)).astype(float), np.nan)

NOMBRES = {"salidas": "Salidas de fondos (Fed)", "estres_extremo": "Estrés de crédito extremo",
           "media200": "Precio cerca de su media de 200 semanas", "credito_giro": "Crédito girando a la baja desde un pico",
           "liquidez": "Liquidez", "cap_largo": "Capitulación a largo", "vix_contango": "VIX vuelve a contango",
           "confirmacion": reglas.TENDENCIA, "hundimiento": reglas.HUNDIMIENTO, "recuperacion": reglas.RECUPERACION}
PESOS = {k: reglas.PESOS.get(n, 0) for k, n in NOMBRES.items()}          # los mismos puntos que usa la web; 0: de consulta, o cuenta dentro de la confirmación
DESDE = {k: "1998-01-02" for k in PESOS}
DESDE.update({"vix_contango": "2009-10-01", "estres_extremo": "2009-10-01", "liquidez": str(liq_desde.date())})
S["ecy"] = ecy_w
_p = [reglas.puntuar({NOMBRES[k]: int(x[k]) if k == "recuperacion" else bool(x[k]) for k in PESOS}, float(x["ecy"])) for _, x in S[[*PESOS, "ecy"]].iterrows()]
S["puntos"] = [x["puntos"] for x in _p]
S["confirma"], NOMBRES["confirma"], PESOS["confirma"], DESDE["confirma"] = S["confirmacion"] | S["cap_largo"], reglas.CONFIRMACION, reglas.PESOS[reglas.CONFIRMACION], "1998-01-02"
S["muy_barata"], NOMBRES["muy_barata"], PESOS["muy_barata"], DESDE["muy_barata"] = S["ecy"] > reglas.ECY_NO_VENDER, f"ECY por encima de {reglas.u(reglas.ECY_NO_VENDER)}", reglas.VALOR[3], "1998-01-02"
S["suelo"], NOMBRES["suelo"], PESOS["suelo"], DESDE["suelo"] = [bool(x["suelo"]) for x in _p], "Suelo completo (hundimiento, recuperación y confirmación)", 50, "1998-01-02"
S["recuperacion"] = S["recuperacion"] > 0
S["tramo"], S["peligro"] = "", False
for w in S.index:
    d_ = lo_que_decide(w)
    S.loc[w, "tramo"], S.loc[w, "peligro"] = reglas.nivel(d_), reglas.peligro(d_)

# ---------------------------------------------------------------- 1) cada señal
senales, avisos = [], []
for k, p in PESOS.items():
    d = S[S.index >= DESDE[k]]
    d = d[d["ideal"].notna()]
    act = d[d[k]]
    base = float(d["ideal"].mean())
    ef = float(act["ideal"].mean() - base) * 100 if len(act) else np.nan
    senales.append({"clave": k, "nombre": NOMBRES[k], "peso": p, "desde": DESDE[k][:4], "semanas": int(len(act)),
                    "ideal_activa": float(act["ideal"].mean()) if len(act) else None, "ideal_base": base,
                    "eficacia": None if np.isnan(ef) else ef,
                    "r12_activa": float(act["r12"].mean()) if len(act) else None})
for s_ in senales:
    if s_["peso"] > 0 and (s_["eficacia"] is None or s_["eficacia"] <= 0):
        avisos.append(f"«{s_['nombre']}» suma {s_['peso']} puntos, pero con los datos de hoy ya no mejora el resultado ideal "
                      f"(eficacia {f1(s_['eficacia'], 1)} puntos): ha dejado de funcionar en la comprobación.")

# ---------------------------------------------------------------- 2) franjas de la puntuación
REF = {n_: (g_ / 100, p_ / 100, c_ / 100) for n_, (_, _, g_, p_, c_, _) in zip(("60 o más", "50–59", "35–49", "15–34", "0–14"), dg.FRANJAS)}
franjas = []
d12 = S[S["r12"].notna()]
for nom, lo, hi in [("0–14", 0, 15), ("15–34", 15, 35), ("35–49", 35, 50), ("50–59", 50, 60), ("60 o más", 60, 1000)]:
    d = d12[(d12["puntos"] >= lo) & (d12["puntos"] < hi)]
    fr_ = {"franja": nom, "semanas": int(len(d)),
           "r12": float(d["r12"].mean()) if len(d) else None,
           "neg": float((d["r12"] < 0).mean()) if len(d) else None,
           "caida10": float((d["dd12"] < -0.10).mean()) if len(d) else None,
           "ref_r12": REF[nom][0], "ref_neg": REF[nom][1], "ref_caida10": REF[nom][2]}
    franjas.append(fr_)
# Comprobación de orden: las franjas altas deben seguir rindiendo más que las bajas
f50 = [x for x in franjas if x["franja"] in ("50–59", "60 o más") and x["semanas"]]
f0 = [x for x in franjas if x["franja"] == "0–14" and x["semanas"]]
if f50 and f0 and min(x["r12"] for x in f50) <= f0[0]["r12"]:
    avisos.append("La puntuación de 50 o más ya no rinde más a 12 meses que la de 0–14: la puntuación ha dejado de distinguir.")
base_r12 = float(d12["r12"].mean())

# ---------------------------------------------------------------- 3) peligro: episodios
epis = []
av = S["peligro"].astype(bool)
ini = av & ~av.shift(1, fill_value=False)
for w in S.index[ini]:
    fin = av[w:][~av[w:]].index
    fin = fin[0] if len(fin) else None
    r12w = S.loc[w, "r12"]
    epis.append({"inicio": f"{w:%d-%m-%Y}", "fin": f"{fin:%d-%m-%Y}" if fin is not None else "sigue", "tramo": S.loc[w, "tramo"],
                 "semanas": int(av[w:fin].sum()) if fin is not None else int(av[w:].sum()),
                 "r12": None if pd.isna(r12w) else float(r12w), "dd12": None if pd.isna(S.loc[w, "dd12"]) else float(S.loc[w, "dd12"])})
for e_ in epis:
    e_["lectura"] = ("sin resultado aún" if e_["r12"] is None else
                     "acierto (el S&P 500 cayó más de un 20 % o acabó el año en negativo)" if (e_["r12"] < 0 or (e_["dd12"] or 0) < -0.20) else
                     "falsa alarma (el S&P 500 subió en los 12 meses siguientes)")

# ---------------------------------------------------------------- salida
OUT = {"hecha": f"{AHORA:%Y-%m-%d %H:%M}", "hecha_txt": f"{dia(AHORA)} a las {AHORA:%H:%M} (hora peninsular)",
       "datos_hasta": f"{FIN:%Y-%m-%d}", "datos_hasta_txt": dia(FIN), "desde": "1998", "avisos": avisos,
       "senales": senales, "franjas": franjas, "base_r12": base_r12, "peligro": epis, "semanas_peligro": int(av[:pd.Timestamp("2026-12-04")].sum()),
       "base_ideal": float(S["ideal"].mean())}
os.makedirs("docs", exist_ok=True)
json.dump(OUT, open(os.path.join("docs", "comprobacion.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)

# Texto llano (para personas y para la IA)
T = [f"COMPROBACIÓN HISTÓRICA DE LAS SEÑALES DE LA WEB — hecha el {OUT['hecha_txt']}, con datos del S&P 500 desde 1998 hasta el cierre del "
     f"{OUT['datos_hasta_txt']}.",
     "Qué es: se repite, con las mismas reglas de la web y los datos de hoy, la comprobación de la puntuación y del peligro. "
     "«Resultado ideal» de una semana = el S&P 500 (con dividendos) está más alto 12 meses y 3 años después y en esos 12 meses nunca cae más de un 10 %. "
     "No comprueba la estrategia completa de la cartera: eso es la tabla «Qué habría pasado» de las INSTRUCCIONES. La puntuación ya no decide nada: solo informa.",
     ("RESULTADO: " + " ".join(avisos)) if avisos else
     "RESULTADO: todo en orden. Todas las señales que suman puntos siguen mejorando el resultado ideal y la puntuación alta sigue rindiendo más que la baja.",
     "Cada señal (eficacia = cuántos puntos sube la probabilidad de resultado ideal cuando está activa, frente a una semana cualquiera del mismo periodo):"]
for s_ in senales:
    T.append(f"  · {s_['nombre']} (desde {s_['desde']}; {sem(s_['semanas'])} activa): resultado ideal {pc(s_['ideal_activa'])[1:] if s_['ideal_activa'] is not None else '—'}"
             f" frente a {pc(s_['ideal_base'])[1:]}; eficacia {f1(s_['eficacia'], 1)} puntos. Puntos en la web: {s_['peso']}.")
T.append(f"Puntuación por franjas (S&P 500 a 12 meses; cualquier semana: {pc(base_r12)}):")
for x in franjas:
    T.append(f"  · {x['franja']}: {x['semanas']} semanas · {pc(x['r12'])} a 12 meses (referencia {pc(x['ref_r12'])}) · años negativos "
             f"{pc(x['neg'])[1:] if x['neg'] is not None else '—'} (ref. {pc(x['ref_neg'])[1:]}) · caídas de más del 10 % en 12 meses "
             f"{pc(x['caida10'])[1:] if x['caida10'] is not None else '—'} (ref. {pc(x['ref_caida10'])[1:]}).")
T.append("Peligro (S&P 500 bajo su media de 40 semanas y las alarmas que hacen falta: una con la bolsa cara, muy cara o en burbuja; dos con la intermedia, o con la barata sin suelo; con la barata y con suelo, o con la muy barata, no se vende), cada vez que se encendió, cualquier viernes. Solo se vende si sigue encendido el primer viernes de mes:")
for e_ in epis:
    T.append(f"  · {e_['inicio']} a {e_['fin']} ({sem(e_['semanas'])}; bolsa {'en burbuja' if e_['tramo'] == 'burbuja' else e_['tramo']}): S&P 500 {pc(e_['r12'])} a 12 meses, peor caída {caida(e_['dd12'])} → {e_['lectura']}.")
T.append("Aviso: los puntos se fijaron en diciembre de 2026 mirando estos mismos años; repetir la comprobación sirve para ver si una señal deja de "
         "funcionar claramente, no para retocar umbrales (eso sería ajustar al pasado).")
open(os.path.join("docs", "comprobacion.txt"), "w", encoding="utf-8").write("\n".join(T) + "\n")

# Página
H = ['<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="robots" content="noindex, nofollow, noarchive, nosnippet"><meta name="viewport" content="width=device-width,initial-scale=1">',
     '<title>Comprobación histórica de las señales</title><style>',
     'body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;padding:14px;color:#1d2a3a;'
     'background:linear-gradient(160deg,#eaf2fb 0%,#dce9f7 55%,#cfe0f3 100%);min-height:100vh}',
     'main{max-width:960px;margin:0 auto}h1{font-size:1.3em}h2{font-size:1.05em;margin-top:22px}',
     'table{border-collapse:collapse;width:100%;background:rgba(255,255,255,.6);font-size:.88em}th,td{border-bottom:1px solid #c9d6e4;'
     'padding:5px 6px;text-align:left;vertical-align:top}th{background:rgba(255,255,255,.7)}.ok{border-left:4px solid #2e7d32;padding:8px 12px;'
     'background:rgba(255,255,255,.6)}.mal{border-left:4px solid #c0392b;padding:8px 12px;background:#fdf1ef}.nota{color:#55657a;font-size:.85em}'
     'a{color:#1f5fa8}</style></head><body><main>',
     '<p><a href="index.html">← Volver al diagnosticador</a></p>',
     '<h1>Comprobación histórica de las señales</h1>',
     f'<p>Hecha el <b>{OUT["hecha_txt"]}</b>, con datos del S&amp;P 500 desde 1998 hasta el cierre del <b>{OUT["datos_hasta_txt"]}</b>.</p>',
     f'<div class="{"mal" if avisos else "ok"}">' + ("<b>Atención:</b><ul>" + "".join(f"<li>{dg.e(x)}</li>" for x in avisos) + "</ul>" if avisos else
     "<b>Todo en orden.</b> Todas las señales que suman puntos siguen mejorando el resultado ideal y la puntuación alta sigue rindiendo más que la baja.")
     + '</div>',
     '<p class="nota">Se repite, con las mismas reglas que usa la web y los datos de hoy, la comprobación de la puntuación y del peligro. '
     '«Resultado ideal» de una semana: el S&amp;P 500 (con dividendos) está más alto 12 meses y 3 años después, y en esos 12 meses nunca cae más de un 10 %. '
     'No comprueba la estrategia completa de la cartera: eso es la tabla «Qué habría pasado» de las INSTRUCCIONES. La puntuación ya no decide nada: solo informa.</p>',
     '<h2>Cada señal de la puntuación</h2><table><tr><th>Señal</th><th>Desde</th><th>Semanas activa</th><th>Resultado ideal activa</th>'
     '<th>Semana cualquiera</th><th>Eficacia (puntos)</th><th>Puntos en la web</th></tr>']
for s_ in senales:
    H.append(f'<tr><td>{dg.e(s_["nombre"])}</td><td>{s_["desde"]}</td><td>{s_["semanas"]}</td>'
             f'<td>{pc(s_["ideal_activa"])[1:] if s_["ideal_activa"] is not None else "—"}</td><td>{pc(s_["ideal_base"])[1:]}</td>'
             f'<td>{f1(s_["eficacia"], 1)}</td><td>{s_["peso"]}</td></tr>')
H.append('</table><p class="nota">Eficacia: cuántos puntos sube la probabilidad de resultado ideal cuando la señal está activa, frente a una semana '
         'cualquiera del mismo periodo. Con 0 puntos: es de consulta o, si es la tendencia o la capitulación, cuenta dentro de la confirmación. Los puntos los fijó el autor el 25-12-2026: no se calculan con la eficacia.</p>')
H.append(f'<h2>Puntuación por franjas</h2><p class="nota">S&amp;P 500 a 12 meses en una semana cualquiera: {pc(base_r12)}. '
         'Entre paréntesis, la referencia de la comprobación de diciembre de 2026.</p><table><tr><th>Puntuación</th><th>Semanas</th>'
         '<th>S&amp;P 500 a 12 meses</th><th>Años negativos</th><th>Caídas de más del 10 % en 12 meses</th></tr>')
for x in franjas:
    H.append(f'<tr><td>{x["franja"]}</td><td>{x["semanas"]}</td><td>{pc(x["r12"])} ({pc(x["ref_r12"])})</td>'
             f'<td>{pc(x["neg"])[1:] if x["neg"] is not None else "—"} ({pc(x["ref_neg"])[1:]})</td>'
             f'<td>{pc(x["caida10"])[1:] if x["caida10"] is not None else "—"} ({pc(x["ref_caida10"])[1:]})</td></tr>')
H.append('</table><h2>Peligro: cada vez que se encendió</h2><p class="nota">Cualquier viernes. Solo se vende si está encendido el primer viernes de mes. Con la bolsa muy barata, o barata y con suelo, no se enciende aunque haya alarmas.</p><table><tr><th>Desde</th><th>Hasta</th><th>La bolsa estaba</th><th>Semanas</th><th>S&amp;P 500 a 12 meses</th>'
         '<th>Peor caída en 12 meses</th><th>Lectura</th></tr>')
for e_ in epis:
    H.append(f'<tr><td>{e_["inicio"]}</td><td>{e_["fin"]}</td><td>{e_["tramo"]}</td><td>{e_["semanas"]}</td><td>{pc(e_["r12"])}</td><td>{caida(e_["dd12"])}</td>'
             f'<td>{dg.e(e_["lectura"])}</td></tr>')
H.append('</table><p class="nota">Los pesos y umbrales se fijaron en diciembre de 2026 mirando estos mismos años. Repetir la comprobación sirve para ver si '
         'una señal deja de funcionar claramente, no para retocar umbrales: eso sería ajustar la web al pasado.</p></main></body></html>')
open(os.path.join("docs", "comprobacion.html"), "w", encoding="utf-8").write("\n".join(H))
print("\n".join(T))
