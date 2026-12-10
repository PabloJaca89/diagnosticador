"""Petición de Pablo (10-12-2026): con el aviso de venta, ¿mejor quedarse en DBMFE / AQR / GEAR que en letras?
Parte de retro_cartera.py (plan 9) y prueba variantes. Además, rentabilidad de cada pieza en los periodos en que la fórmula estuvo vendida."""
import os, json, runpy
import numpy as np, pandas as pd
os.environ.setdefault("RECORTE", "0.5")
ns = runpy.run_path("sonda/retro_cartera.py", run_name="x")
f, semw, M, COMP, PXW, COSTE = ns["f"], ns["semw"], ns["M"], ns["COMP"], ns["PXW"], ns["COSTE"]
sw, twr, tir, mfin, TRAMOS, r_sp = ns["semanal_de_mensual"], ns["twr"], ns["tir"], ns["mfin"], ns["TRAMOS"], ns["r_sp"]
LET = f["letras_semana"]
W_T, W_ALT = 51, {"style": 9.25, "gear": 9.25, "tendencia": 8.6}
def mezcla(p):
    w = pd.Series(p) / sum(p.values()); return (COMP[w.index] * w).sum(axis=1)
r_alt = mezcla(W_ALT); rw = {"tercio": sw(COMP["tercio"]), "alt": sw(r_alt), "tendencia": sw(COMP["tendencia"]),
                              "style": sw(COMP["style"]), "gear": sw(COMP["gear"])}
peso_t = W_T / (W_T + sum(W_ALT.values()))
def poner(ven, destino, x):
    if destino == "mitad":
        ven["letras"] += x / 2; ven["tendencia"] += x / 2
    else:
        ven[destino] += x
def plan(destino_venta, alt_se_queda):
    """destino_venta: dónde va lo vendido del S&P (y Tercio) con el aviso: 'letras', 'alt' o 'tendencia'.
    alt_se_queda: con el aviso, las alternativas (AQR, GEAR, DBMFE) de la anti-indexación se quedan donde están."""
    uds = 0.0; esp_t = esp_a = 0.0; ven = {"letras": 0.0, "alt": 0.0, "tendencia": 0.0}; fuera = False; serie = []
    for k, w in enumerate(semw):
        if k > 0:
            esp_t *= 1 + rw["tercio"][w]; esp_a *= 1 + rw["alt"][w]
            ven["letras"] *= 1 + LET[w]; ven["alt"] *= 1 + rw["alt"][w]; ven["tendencia"] *= 1 + rw["tendencia"][w]
        nuevo = k == 0 or w.month != semw[k - 1].month
        verde = f.at[w, "compra"] >= 40; ok = f.at[w, "ecy"] > 2.5
        aviso = bool(f.at[w, "aviso_venta"]) and not verde
        total_fuera = lambda: esp_t + esp_a + sum(ven.values())
        if fuera and not aviso and verde:
            uds += total_fuera() * (1 - COSTE) / PXW[w]; esp_t = esp_a = 0.0; ven = {x: 0.0 for x in ven}; fuera = False
        if nuevo:
            a = f.at[w, "aporte_formula"]
            if not fuera and (k == 0 or ok):
                uds += (a + total_fuera()) * (1 - COSTE) / PXW[w]; esp_t = esp_a = 0.0; ven = {x: 0.0 for x in ven}
            elif fuera:
                poner(ven, destino_venta, a)
            else:
                esp_t += a * peso_t; esp_a += a * (1 - peso_t)
        if aviso:
            if uds > 0:
                poner(ven, destino_venta, uds * PXW[w] * (1 - COSTE)); uds = 0.0; fuera = True
            if esp_t > 0:
                poner(ven, destino_venta, esp_t * (1 - COSTE)); esp_t = 0.0
            if esp_a > 0 and not alt_se_queda:
                ven["letras"] += esp_a * (1 - COSTE); esp_a = 0.0
        serie.append(uds * PXW[w] + total_fuera())
    return pd.Series(serie, index=semw)
def medir(s):
    v = mfin(s).reindex(M); r = twr(v); ix = (1 + r).cumprod()
    return {"valor_final": round(float(v.iloc[-1])), "TIR_%": round(100 * tir(v), 2), "peor_caida_%": round(100 * float((ix / ix.cummax() - 1).min()), 1),
            "tramos_%": {t: round(100 * float(ix[b] / ix[a] - 1), 1) for t, (a, b) in list(TRAMOS.items())[:4]}}
OUT = {"recorte": os.environ["RECORTE"], "variantes": {
    "A. Plan 9: con el aviso, todo a letras": medir(plan("letras", False)),
    "B. Con el aviso, AQR/GEAR/DBMFE se quedan; S&P y Tercio a letras": medir(plan("letras", True)),
    "C. Como B y lo vendido (S&P y Tercio) a AQR/GEAR/DBMFE": medir(plan("alt", True)),
    "D. Como B y lo vendido (S&P y Tercio) a DBMFE": medir(plan("tendencia", True)),
    "E. Como B y lo vendido (S&P y Tercio) 50 % DBMFE + 50 % letras": medir(plan("mitad", True)),
    "F. Lo vendido 50 % DBMFE + 50 % letras, pero AQR/GEAR/DBMFE de la espera a letras": medir(plan("mitad", False)),
}}
# Piezas en los periodos con la fórmula vendida (del aviso a la recompra)
VENTAS = [("2001-07-13", "2002-12-13"), ("2008-05-09", "2008-06-20"), ("2008-07-18", "2009-04-17"), ("2010-05-21", "2010-11-26"), ("2020-05-15", "2020-05-22")]
OUT["piezas_en_periodos_vendido_%"] = {}
for a, b in VENTAS:
    d = {}
    for n, s in (("S&P 500 (€)", PXW.pct_change().fillna(0)), ("letras", LET), ("DBMFE (tendencia)", rw["tendencia"]), ("AQR Style Premia", rw["style"]),
                 ("GEAR", rw["gear"]), ("Tercio (equivalente)", rw["tercio"])):
        x = s[(s.index > pd.Timestamp(a)) & (s.index <= pd.Timestamp(b))]
        d[n] = round(100 * float((1 + x).prod() - 1), 1)
    OUT["piezas_en_periodos_vendido_%"][f"{a} → {b}"] = d
json.dump(OUT, open(f"sonda/cartera/resultado2_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)

