"""Saca de lo ya descargado (0 consultas) las series públicas (Fed, Tesoro, BLS, OFR) y, de las que son de terceros, solo síes, noes y décimas de percentil: nunca el dato."""
import sys, io, contextlib, base64, lzma
sys.path.insert(0, "sonda"); sys.path.insert(0, ".")
b_ = io.StringIO()
with contextlib.redirect_stdout(b_):
    import op_datos as o
import numpy as np, pandas as pd
dg = o.dg
def saca(nombre, df):
    t = base64.b64encode(lzma.compress(df.to_csv().encode())).decode()
    for i in range(0, len(t), 8000): print(f"@@{nombre}@@{t[i:i+8000]}")
def intenta(f, *a):
    try: return f(*a)
    except BaseException as e: print("no disponible:", f, a, str(e)[:90]); return None
dg.bloques.iniciar(vars(dg))
def serie(k):
    s = o.FR.get(k)
    if s is None: s = o.Z.get(k)
    return s if s is not None else dg.fred(k)
sem = lambda s: s.dropna().resample("W-FRI").last()
D = {}
for k in ("NFCI", "WALCL", "WTREGEN", "RRPONTSYD", "T10Y3M", "DGS10"):
    s = intenta(serie, k)
    if s is not None: D[k] = sem(s); print(k, s.dropna().index[0].date(), s.dropna().index[-1].date())
ofr = intenta(dg.bloques.ofr_fsi)
if ofr is not None:
    q = ofr["OFR FSI"] if isinstance(ofr, pd.DataFrame) else ofr
    D["OFR"] = sem(q); print("OFR", q.dropna().index[0].date())
saca("semanal", pd.DataFrame(D).round(5))
D = {}
for k in ("CPIAUCSL", "SAHMREALTIME", "M2SL", "BOGZ1FA653064100Q", "BOGZ1FA563064100Q", "BOGZ1LM653064100Q", "BOGZ1LM563064100Q", "DRTSCILM"):
    s = intenta(serie, k)
    if s is not None: D[k] = s.dropna(); print(k, D[k].index[0].date(), D[k].index[-1].date())
saca("mensual", pd.DataFrame(D))
dec = lambda s, m=104: np.ceil(s.expanding(min_periods=m).rank(pct=True) * 10)
G = {}
def credito(n, w):
    b = w.values; r = pd.DataFrame(index=w.index)
    M = np.array([b[max(0, k-25):k+1].max() for k in range(len(b))]); jm = [max(0, k-25) + int(np.argmax(b[max(0, k-25):k+1])) for k in range(len(b))]
    pr = np.array([b[max(0, j-52):j].min() if j > 0 else np.nan for j in jm])
    r[n+"_sube"] = np.floor((M / pr - 1) * 20) / 20                    # cuánto subió hasta el pico, en escalones de 5 %
    r[n+"_baja"] = np.floor((1 - b / M) * 20) / 20                     # cuánto ha bajado desde el pico, en escalones de 5 %
    r[n+"_4b13"] = (w.rolling(4).mean() < w.rolling(13).mean()).astype(int)
    r[n+"_up13"] = (w > w.shift(13)).astype(int); r[n+"_up26"] = (w > w.shift(26)).astype(int); r[n+"_dec"] = dec(w)
    return r
G["baa"] = credito("baa", sem(o.FR["BAA10Y"]))
hy = intenta(dg.bloques.serie_hy, {"BAMLH0A0HYM2": intenta(serie, "BAMLH0A0HYM2")})
if hy is not None and len(hy) > 300: G["hy"] = credito("hy", sem(hy)); print("HY", hy.index[0].date(), len(hy))
r = o.ratio_w; G["vix3m"] = pd.DataFrame({"r_mas1": (r > 1).astype(int), "r_men95": (r < .95).astype(int), "r_men90": (r < .90).astype(int)}); print("VIX3M", r.index[0].date())
for k in ("COR3M", "DSPX", "SKEW"):
    s = intenta(dg.cboe_indice, k)
    if s is not None: G[k] = pd.DataFrame({k + "_dec": dec(sem(s))}); print(k, s.index[0].date())
try:
    d_ = pd.read_csv(io.BytesIO(dg.get("https://squeezemetrics.com/monitor/static/DIX.csv", timeout=(10, 60)).content), parse_dates=["date"]).set_index("date").sort_index()
    G["sq"] = pd.DataFrame({"gex_neg": (sem(d_["gex"]) < 0).astype(int), "gex_dias_neg": (d_["gex"] < 0).astype(int).resample("W-FRI").sum(), "dix_dec": dec(sem(d_["dix"]))}); print("SqueezeMetrics", d_.index[0].date())
except BaseException as e: print("no disponible: SqueezeMetrics", str(e)[:90])
saca("derivadas", pd.concat(G.values(), axis=1))
ec = o.SH["ECY"].dropna(); cp = o.SH["CAPE"].dropna() if "CAPE" in o.SH else None
print("Shiller", list(o.SH.columns), ec.index[0], ec.index[-1]); saca("shiller", pd.DataFrame({"ECY": ec}).round(5))
