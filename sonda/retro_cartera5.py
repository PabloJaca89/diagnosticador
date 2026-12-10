"""Petición de Pablo (10-12-2026): tabla año a año de la estrategia elegida (progresiva, sin aportar a Tercio) con rentabilidad,
acumulado, caídas y peso de cada componente a fin de año. AQR y GEAR van juntos en la simulación (50/50 reequilibrado cada mes)."""
import os, json, runpy
import numpy as np, pandas as pd
os.environ.setdefault("RECORTE", "0.5")
ns = runpy.run_path("sonda/retro_cartera3.py", run_name="x")
sim, PESO, f, mfin, M, twr = (ns[k] for k in ("sim", "PESO", "f", "mfin", "M", "twr"))
PESO.clear(); PESO.update({"T": 0.0, "A": 18.5 / 27.1, "D": 8.6 / 27.1})
reg = []
s = sim(n_paso=6, venta_mitades=True, recompra_tercios=True, registro=reg)
B = pd.DataFrame(reg).set_index("fecha")
v = mfin(s).reindex(M); r = twr(v); ix = (1 + r).cumprod()
ap = f["aporte_formula"]
filas = []
pico = 1.0
for y in range(1998, 2027):
    m = ix[ix.index.year == y]; rm = r[r.index.year == y]
    ini = float(ix[ix.index.year == y - 1].iloc[-1]) if y > 1998 else 1.0
    dd_anio = float(((m / np.maximum.accumulate(np.r_[ini, m.values])[1:]) - 1).min())
    pico_prev = pico; pico = max(pico, float(m.max()))
    dd_hist = float((ix[ix.index.year <= y] / ix[ix.index.year <= y].cummax() - 1).min())
    fin = B[B.index.year == y].iloc[-1]; tot = fin.sum()
    sem = f[f.index.year == y]
    ev = []
    if (sem["aviso_venta"].astype(bool) & (sem["compra"] < 40)).any(): ev.append("aviso de venta")
    if ((sem["compra"] >= 40)).any(): ev.append(f"puntuación ≥ 40 ({int((sem['compra'] >= 40).sum())} sem.)")
    ev.append("ECY > 2,5" if (sem["ecy"] > 2.5).mean() > 0.5 else ("ECY > 2,5 parte del año" if (sem["ecy"] > 2.5).any() else "ECY ≤ 2,5"))
    filas.append({"año": y, "rentab_%": round(100 * (float(m.iloc[-1]) / ini - 1), 1), "acumulado_%": round(100 * (float(m.iloc[-1]) - 1), 1),
                  "peor_caida_año_%": round(100 * dd_anio, 1), "peor_caida_desde_1998_%": round(100 * dd_hist, 1),
                  "valor_fin_€": round(float(v[v.index.year == y].iloc[-1])), "aportado_acum_€": round(float(ap[ap.index.year <= y].sum())),
                  "peso_SP_%": round(100 * fin["SP"] / tot, 1), "peso_AQR_%": round(50 * fin["A"] / tot, 1), "peso_GEAR_%": round(50 * fin["A"] / tot, 1),
                  "peso_DBMFE_%": round(100 * fin["D"] / tot, 1), "peso_letras_%": round(100 * fin["L"] / tot, 1), "peso_Tercio_%": round(100 * fin["T"] / tot, 1),
                  "hechos": ", ".join(ev)})
json.dump(filas, open(f"sonda/cartera/anio_a_anio_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)
print(pd.DataFrame(filas).drop(columns=["hechos"]).to_string(index=False))
print(pd.DataFrame(filas)[["año", "hechos"]].to_string(index=False))
