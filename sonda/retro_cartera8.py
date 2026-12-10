# Petición de Pablo (10-12-2026): rehacer las tablas «Por qué» de la web con ANTIFRÁGIL (25 % GA, 25 % DBMFE, 12,5 % GEAR, 12,5 % AQR,
# 25 % letras). Global Allocation sin datos mensuales: su parte se reparte por igual (1/3 AQR+GEAR, 1/3 DBMFE, 1/3 letras); variante
# prudente, su parte como letras. Todas con la regla de ningún movimiento de menos de 1.001 €.
import os, json
os.environ["RECORTE"] = "0.5"
src = open("sonda/retro_cartera6.py").read()
ns = {}; exec(compile(src[:src.index('OUT = {"recorte"')], "r6", "exec"), ns)
sim, medir, f, R, LET, COSTE, semw, PXW = (ns[k] for k in ("sim", "medir", "f", "R", "LET", "COSTE", "semw", "PXW"))
DEST_PABLO = {"sin GA": {"A": 0.5, "D": 0.5}, "sinGA": {"A": 0.5, "D": 0.5}, "GA como letras": {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3}, "GAletras": {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3}}  # Pablo, 10-12-2026, noche: lo vendido 1/3 DBMFE, 1/3 GA, 1/3 market neutral
import pandas as pd
t_ini = 37.74 / 78.1
T1, T2, T3 = "2000-03 a 2003-03 (estallido puntocom)", "2007-10 a 2009-02 (crisis financiera)", "2023-01 a 2026-11 (bolsa alcista reciente)"
def fila(r): return {"valor_final": r["valor_final"], "TIR_%": r["TIR_%"], "peor_caida_%": r["peor_caida_%"], "2000-03": r["tramos_%"][T1], "2007-09": r["tramos_%"][T2], "2023-26": r["tramos_%"][T3], "aportado": r["aportado"]}
def serie_fija(r_w, capital):
    v = 0.0; serie = []; flujos = []
    for i, w in enumerate(semw):
        if i > 0: v *= 1 + r_w[w]
        if i == 0 or w.month != semw[i - 1].month:
            a = f.at[w, "aporte_formula"] + (capital if i == 0 else 0); flujos.append((w, a)); v += a * (1 - COSTE)
        serie.append(v)
    return pd.Series(serie, index=semw), flujos
OUT = {}
# Pablo, 10-12-2026, noche: ANTIFRÁGIL = 1/3 Global Allocation, 1/3 DBMFE, 1/3 market neutral (sin letras)
for nv, pe in (("sin GA", {"A": 0.5, "D": 0.5}), ("GA como letras", {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3})):
    ini = {"T": t_ini, **{k: (1 - t_ini) * p for k, p in pe.items()}}
    r_anti = sum(pe[k] * (R[k] if k != "L" else LET) for k in pe)
    r_cart = t_ini * R["T"] + (1 - t_ini) * r_anti
    o = {}
    # Tabla 1: solo aportaciones (38.900 €)
    o["S&P siempre (solo aportaciones)"] = fila(medir(*serie_fija(PXW.pct_change().fillna(0), 0))[0])
    sa, fa = serie_fija(r_anti, 0); sf = f["formula"].reindex(semw).ffill()
    o["50 % fórmula + 50 % ANTIFRÁGIL fijo"] = fila(medir(sf / 2 + sa / 2, fa)[0])
    o["Todo de golpe (paso en 1 mes, venta de una vez)"] = fila(medir(*sim(False, 0, n=1, partes_venta=1, minimo=1001, destino_venta=DEST_PABLO[nv], peso=pe, inicial=ini))[0])
    o["ELEGIDA progresiva (solo aportaciones)"] = fila(medir(*sim(False, 0, minimo=1001, destino_venta=DEST_PABLO[nv], peso=pe, inicial=ini))[0])
    # Tabla 2: con 10.000 € como la cartera de Pablo
    o["S&P siempre (10.000 €)"] = fila(medir(*serie_fija(PXW.pct_change().fillna(0), 10000))[0])
    o["Cartera Tercio + ANTIFRÁGIL sin reglas"] = fila(medir(*serie_fija(r_cart, 10000))[0])
    o["Reglas sin la simétrica"] = fila(medir(*sim(False, 10000, minimo=1001, destino_venta=DEST_PABLO[nv], peso=pe, inicial=ini))[0])
    o["ELEGIDA simétrica 1,5"] = fila(medir(*sim(True, 10000, minimo=1001, destino_venta=DEST_PABLO[nv], peso=pe, inicial=ini))[0])
    o["Simétrica 2"] = fila(medir(*sim(True, 10000, umbral_bajo=2.0, minimo=1001, destino_venta=DEST_PABLO[nv], peso=pe, inicial=ini))[0])
    OUT[nv] = o
json.dump(OUT, open("sonda/cartera/resultado8_recorte0.5.json", "w"), indent=1, ensure_ascii=False)
for nv, o in OUT.items():
    print(nv)
    for k, v in o.items(): print("  ", k, v)
