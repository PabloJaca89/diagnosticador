# Petición de Pablo (13-12-2026): parte del saldo final debida a la inflación (IPC España, INE; tasas dic/dic y mensuales de 2026, nov-2026 adelantado).
import os, sys, json
os.environ["RECORTE"] = "0.5"; sys.argv = ["x"]
src = open("sonda/retro_cartera6.py").read(); src = src[:src.index('OUT = {"recorte"')]
src = src.replace('a = f.at[w, "aporte_formula"] + (capital if i == 0 else 0.0)', 'a = APORTE(w, fuera, ecy) + (capital if i == 0 else 0.0)')
ns = {}; exec(compile(src, "r6", "exec"), ns)
sim, medir, f, M = ns["sim"], ns["medir"], ns["f"], ns["M"]
import pandas as pd
DEC = {1998:1.41,1999:2.92,2000:3.96,2001:2.71,2002:4.00,2003:2.6,2004:3.2,2005:3.7,2006:2.7,2007:4.2,2008:1.4,2009:0.8,2010:3.0,2011:2.4,2012:2.9,2013:0.3,
       2014:-1.0,2015:0.0,2016:1.6,2017:1.1,2018:1.2,2019:0.8,2020:-0.5,2021:6.5,2022:5.7,2023:3.1,2024:2.8,2025:2.92}
M26 = [-0.45,0.42,1.16,0.43,0.07,0.63,0.29,0.71,0.32,0.64,-0.6]
P = {}; p = 1.0; P[pd.Timestamp("1997-12-31")] = p
for y in range(1998, 2026):
    for m in range(1, 13):
        p *= (1 + DEC[y] / 100) ** (1 / 12); P[pd.Timestamp(y, m, 1) + pd.offsets.MonthEnd(0)] = p
for m, r in enumerate(M26, 1):
    p *= 1 + r / 100; P[pd.Timestamp(2026, m, 1) + pd.offsets.MonthEnd(0)] = p
P = pd.Series(P); PT = P[M[-1]]
print("precios 01-1998 -> 11-2026 x", round(PT, 3))
t_ini = 37.74 / 78.1
VAR = {"1. Tal cual": lambda w, fu, e: f.at[w, "aporte_formula"], "2. Sin aportaciones": lambda w, fu, e: 0.0,
       "3. S&P solo ECY>2,5": lambda w, fu, e: 100.0 if (e > 2.5 and not fu) else 0.0, "4. Solo ANTIFRAGIL": lambda w, fu, e: 100.0 if (fu or e <= 2.5) else 0.0}
out = {}
for nv, pe in (("sinGA", {"A": 0.5, "D": 0.5}), ("GAletras", {"A": 1/3, "D": 1/3, "L": 1/3})):
    ini = {"T": t_ini, **{k: (1 - t_ini) * q for k, q in pe.items()}}
    for nom, fn in VAR.items():
        ns["APORTE"] = fn
        s, fl = sim(True, 10000, minimo=1001, destino_venta="anti", peso=pe, inicial=ini)
        res, ix, v = medir(s, fl)
        fin = float(v.iloc[-1]); ixT = float(ix.iloc[-1])
        nom_rec = 0.0; sin_inf = 0.0; ap_hoy = 0.0
        for d, c in fl:
            me = d.to_period("M").to_timestamp("M"); prev = me - pd.offsets.MonthEnd(1)
            g = ixT / float(ix[prev]) if prev in ix.index else ixT
            pt = P[prev]                                   # precios al hacer la aportación (inicio de mes)
            nom_rec += c * g; sin_inf += c * g * pt / PT; ap_hoy += c * PT / pt
        k = fin / nom_rec
        sin_inf *= k
        out[f"{nv} | {nom}"] = dict(final=round(fin), aportado=res["aportado"], aportado_euros_hoy=round(ap_hoy), sin_inflacion=round(sin_inf),
                                    por_inflacion=round(fin - sin_inf), pct_inflacion=round(100 * (fin - sin_inf) / fin, 1),
                                    final_euros_1998=round(fin / PT), TIR=res["TIR_%"], check=round(k, 4))
        print(nv, nom, out[f"{nv} | {nom}"])
json.dump(out, open("sonda/cartera/resultado12_recorte0.5.json", "w"), ensure_ascii=False, indent=1)
