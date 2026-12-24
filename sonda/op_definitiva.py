"""Tabla «Qué habría pasado» y cifras del panel con las reglas y los puntos aprobados el 24-12-2026. 0 consultas. Solo resultados agregados."""
import sys, os
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
t = open("sonda/op_tabla.py", encoding="utf-8").read()
a = 'otras = S["compra"].values - 10 * S["cap_largo"].astype(int).values\npunt_n = otras + 10 * CAP\n'
assert t.count(a) == 1
t = t.replace(a, '_q = pd.read_csv("pruebas/senales.csv").set_index("viernes"); assert list(_q.index) == [f"{w:%Y-%m-%d}" for w in sem]; punt_n = _q["puntos"].values\n')
t = t[:t.index("# --- la fila «Aviso de venta»")]
i, j = t.index("; _d = [V.subida_inflacion("), t.index('; EC = S["ecy"].values')
t = t[:i] + t[j:] + ""
b = 'def corre(ini,'
t = t.replace(b, 'AV0 = (((_q["sahm"] >= .5) | (_q["infla6"] >= 2.5) & (_q["infla"] > 3)) & (_q["bajo40"] == 1)).values; print("aviso: semanas", int(AV0.sum()), "| ECY, máxima diferencia con senales.csv", float(np.abs(_q["ecy"].values - EC).max()), "| sobre su media, distintas", int((SO != (_q["bajo40"].values == 0)).sum()))\n' + b, 1)
exec(compile(t, "op_tabla", "exec"))
def anio(y, **k):
    _, r, v = corre("1998-01-02", **k); ap = {}
    for d, x in r["flujos"][1:]: ap[d] = ap.get(d, 0) + x
    i0 = max(j for j, d in enumerate(v) if d.year < y); i1 = max(j for j, d in enumerate(v) if d.year == y); z = 1.0
    for j in range(i0 + 1, i1 + 1): z *= (r["serie"][j] - ap.get(v[j], 0)) / r["serie"][j - 1]
    return f"{100 * (z - 1):+.1f} %"
for y in (2002, 2008, 2009, 2020, 2022): print("AÑO", y, "con las reglas", anio(y), "| sin el aviso por la inflación", anio(y, aviso=AVP))
cd = np.maximum.accumulate(np.array(corre("1998-01-02")[1]["serie"]))
_, r, v = corre("1998-01-02"); ix = [1.0]; ap = dict()
for d, x in r["flujos"][1:]: ap[d] = ap.get(d, 0) + x
for j in range(1, len(v)): ix.append(ix[-1] * (r["serie"][j] - ap.get(v[j], 0)) / r["serie"][j - 1])
ix = np.array(ix); dd = ix / np.maximum.accumulate(ix) - 1; j = int(dd.argmin()); print("PEOR CAÍDA el", v[j], f"{100 * dd[j]:.1f}")
# --- cifras del panel, con el S&P 500 con dividendos (solo agregados)
A = o.adj.reindex(o.W).ffill(); r12, r36 = A.shift(-52) / A - 1, A.shift(-156) / A - 1
ca = pd.Series([A.iloc[k + 1:k + 53].min() / A.iloc[k] - 1 if k + 52 < len(A) else np.nan for k in range(len(A))], index=A.index)
T = pd.DataFrame({"r12": r12, "r36": r36, "ca": ca}).reindex(S.index); T["bien"] = ((T.r12 > 0) & (T.ca > -.10)).where(T.r12.notna()).astype(float); T["ideal"] = ((T.r12 > 0) & (T.r36 > 0) & (T.ca > -.10)).where(T.r36.notna()).astype(float)
def l(nom, m):
    z = T[m]; print(f"{nom:<34} semanas {int(m.sum()):4d} | bien a 12 m {100*z.bien.mean():.0f} | ideal {100*z.ideal.mean():.0f} | 12 m {100*z.r12.mean():+.1f} | negativos {100*(z.r12.dropna()<0).mean():.0f} | caen >10 {100*(z.ca.dropna()<-.10).mean():.0f} | 3 a {100*z.r36.mean():+.0f}")
p = punt_n; T0 = pd.Series(True, S.index); l("todas", T0)
for a_, b_ in ((0, 0), (0, 19), (20, 29), (30, 39), (40, 54), (55, 69), (70, 100), (40, 100)): l(f"{a_}-{b_}", pd.Series((p >= a_) & (p <= b_), S.index))
q = _q.set_index(S.index)
for k in ("hundimiento", "salidas", "estres_extremo", "media200", "credito_giro", "liquidez", "cap_largo", "vix_contango", "confirmacion"): l(k, q[k] > 0)
for u in (5, 10, 15): l(f"recuperacion {u}", q.recuperacion >= u)
h, c, k = q.hundimiento > 0, q.confirmacion > 0, q.cap_largo > 0; l("sinergia tendencia", h & c & (q.recuperacion == 15)); l("sinergia capitulacion", h & k & (q.recuperacion == 15))
# --- la fila «Aviso de venta»: solo S&P 500 y letras (dólares, con dividendos): vender y volver como dicen las reglas
us = o.adj.reindex(S.index).ffill().pct_change().fillna(0).values; let = (o.csv1("DTB3").resample("W-FRI").last().ffill().reindex(S.index).ffill() / 5200).values
def solo(ini, r, liq, sinfla=False, fuerte=True):
    k = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(ini)); x, y, pp, hh, ser, ven = 1.0, 0.0, 0, 0, [], []
    for t in range(k, len(sem)):
        if t > k: x *= 1 + r[t]; y *= 1 + liq[t]
        if Z.primer_viernes(sem[t].date()):
            c_ = punt_n[t] >= 40; av = (AVP if sinfla else AV0)[t] and not c_
            if av:
                if hh: pp = hh = 0
                if pp < 2: m = x / (2 - pp); x -= m; y += m * .999; pp += 1; ven.append(f"{sem[t]:%m-%Y} venta")
            elif c_ and EC[t] >= 1.5 and fuerte:
                if y > 1e-9: x += y * .999; y = 0.0; ven.append(f"{sem[t]:%m-%Y} compra fuerte")
                pp = hh = 0
            elif pp and SO[t]:
                m = y / (3 - hh); y -= m; x += m * .999; hh += 1; ven.append(f"{sem[t]:%m-%Y} vuelta")
                if hh == 3: pp = hh = 0
        ser.append(x + y)
    s = pd.Series(ser); an = (sem[-1] - sem[k]).days / 365.25; return f"{100 * (s.iloc[-1] / s.iloc[0]) ** (1 / an) - 100:.2f} {100 * (s / s.cummax() - 1).min():.1f}", ven
for ini in ("1998-01-02", "2012-01-06"):
    q_ = pd.Series(1 + us, index=S.index)[ini:].cumprod(); q_ = q_ / q_.iloc[0]
    print("AVISO", ini[:4], "sin vender", f"{100 * q_.iloc[-1] ** (365.25 / (q_.index[-1] - q_.index[0]).days) - 100:.2f} {100 * (q_ / q_.cummax() - 1).min():.1f}", "· con la regla", solo(ini, us, let), "· sin el aviso por la inflación", solo(ini, us, let, True)[0])
