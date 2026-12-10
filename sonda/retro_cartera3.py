"""Petición de Pablo (10-12-2026): paso progresivo entre carteras, con GEAR y AQR reales donde hay datos.
GEAR real: Jupiter Merian GEAR L EUR Hedged (IE00BLP5S460), rentabilidades anuales 2018–2025 (r4.com) y 2026 hasta la fecha (+2,75 %, finect),
repartidas por igual entre los meses del año. AQR real: AQR Style Premia UCITS B EUR, 2021–2025 (boursorama) y 2026 +14,54 % (clase E EUR, finect).
Antes de esas fechas, lo de retro_cartera.py (QSPIX / QMNIX / factores AQR con recorte)."""
import os, json, runpy
import numpy as np, pandas as pd
os.environ.setdefault("RECORTE", "0.5")
ns = runpy.run_path("sonda/retro_cartera.py", run_name="x")
f, semw, M, COMP, PXW, COSTE = ns["f"], ns["semw"], ns["M"], ns["COMP"].copy(), ns["PXW"], ns["COSTE"]
sw, twr, tir, mfin, TRAMOS = ns["semanal_de_mensual"], ns["twr"], ns["tir"], ns["mfin"], ns["TRAMOS"]
LET = f["letras_semana"]
def anual_a_mensual(serie, anuales, ultimo_mes=11):
    for y, a in anuales.items():
        meses = [m for m in serie.index if m.year == y]
        n = len(meses) if y < 2026 else min(ultimo_mes, len(meses))
        for m in meses[:n]:
            serie[m] = (1 + a / 100) ** (1 / n) - 1
    return serie
COMP["gear"] = anual_a_mensual(COMP["gear"].copy(), {2018: -4.60, 2019: -14.93, 2020: -4.02, 2021: 17.02, 2022: 7.61, 2023: 7.69, 2024: 8.75, 2025: 13.67, 2026: 2.75})
COMP["style"] = anual_a_mensual(COMP["style"].copy(), {2021: 16.71, 2022: 23.08, 2023: 7.79, 2024: 23.00, 2025: 15.58, 2026: 14.54})
R = {"T": sw(COMP["tercio"]), "A": sw(0.5 * COMP["style"] + 0.5 * COMP["gear"]), "D": sw(COMP["tendencia"])}
PESO = {"T": 51 / 78.1, "A": 18.5 / 78.1, "D": 8.6 / 78.1}
def sim(n_paso=1, venta_mitades=False, recompra_tercios=False, registro=None, eventos=None):
    """n_paso: en cuántos meses (con ECY > 2,5) pasa la anti-indexación al S&P (1 = de golpe).
    venta_mitades: con el aviso se vende la mitad de S&P y Tercio; la otra mitad si 4 semanas después sigue el aviso.
    recompra_tercios: en la recompra, 1/3 al S&P; otro tercio a las 4 semanas y el resto a las 8, si no hay aviso.
    Lo vendido, 50 % DBMFE y 50 % letras. AQR, GEAR y DBMFE no se venden con el aviso."""
    sp = 0.0; b = {"T": 0.0, "A": 0.0, "D": 0.0, "L": 0.0}; fuera = False
    paso_rest = n_paso; venta_pend = None; rec_pend = []; serie = []
    def vender(frac):
        nonlocal sp
        x = (sp * frac + b["T"] * frac) * (1 - COSTE); sp *= (1 - frac); b["T"] *= (1 - frac)
        b["D"] += x / 2; b["L"] += x / 2
    def a_sp(frac):
        nonlocal sp
        for k in b:
            x = b[k] * frac; b[k] -= x; sp += x * (1 - COSTE)
    for i, w in enumerate(semw):
        if i > 0:
            sp *= PXW[w] / PXW[semw[i - 1]]
            for k in ("T", "A", "D"): b[k] *= 1 + R[k][w]
            b["L"] *= 1 + LET[w]
        verde = f.at[w, "compra"] >= 40; ok = f.at[w, "ecy"] > 2.5
        aviso = bool(f.at[w, "aviso_venta"]) and not verde
        nuevo = i == 0 or w.month != semw[i - 1].month
        # venta
        if aviso and not fuera and (sp > 0 or b["T"] > 0):
            fuera = True; rec_pend = []
            if venta_mitades:
                vender(0.5); venta_pend = w + pd.Timedelta(weeks=4)
            else:
                vender(1.0)
        elif venta_pend is not None and w >= venta_pend:
            if aviso: vender(1.0)
            venta_pend = None
        # recompra
        if fuera and not aviso and verde:
            fuera = False; venta_pend = None
            if recompra_tercios:
                a_sp(1 / 3); rec_pend = [(w + pd.Timedelta(weeks=4), 0.5), (w + pd.Timedelta(weeks=8), 1.0)]
            else:
                a_sp(1.0)
        if rec_pend and w >= rec_pend[0][0]:
            if not aviso:
                a_sp(rec_pend[0][1]); rec_pend.pop(0)
            # con aviso, el tramo espera
        # aportación y paso progresivo (primer viernes del mes)
        if nuevo:
            a = f.at[w, "aporte_formula"]
            if fuera:
                b["D"] += a / 2; b["L"] += a / 2
            elif i == 0 or ok:
                sp += a * (1 - COSTE)
                if sum(b.values()) > 0 and not rec_pend:
                    a_sp(1 / paso_rest); paso_rest = max(1, paso_rest - 1)
                if sum(b.values()) < 1e-9: paso_rest = n_paso
            else:
                for k in PESO: b[k] += a * PESO[k]
                paso_rest = n_paso if n_paso == 1 else paso_rest
        serie.append(sp + sum(b.values()))
        if registro is not None: registro.append({"fecha": w, "SP": sp, **b})
    return pd.Series(serie, index=semw)
def medir(s):
    v = mfin(s).reindex(M); r = twr(v); ix = (1 + r).cumprod()
    return {"valor_final": round(float(v.iloc[-1])), "TIR_%": round(100 * tir(v), 2), "peor_caida_%": round(100 * float((ix / ix.cummax() - 1).min()), 1),
            "tramos_%": {t: round(100 * float(ix[b] / ix[a] - 1), 1) for t, (a, b) in list(TRAMOS.items())[:4]}}
OUT = {"recorte": os.environ["RECORTE"], "variantes": {}}
for nombre, kw in (("1. De golpe (reglas actuales)", {}),
                   ("2. Paso a S&P en 3 meses", {"n_paso": 3}),
                   ("3. Paso a S&P en 6 meses", {"n_paso": 6}),
                   ("4. Venta en 2 mitades (4 semanas)", {"venta_mitades": True}),
                   ("5. Recompra en 3 tercios (0, 4, 8 semanas)", {"recompra_tercios": True}),
                   ("6. Todo progresivo: paso en 6 meses + venta en mitades + recompra en tercios", {"n_paso": 6, "venta_mitades": True, "recompra_tercios": True}),
                   ("7. Todo progresivo con paso en 3 meses", {"n_paso": 3, "venta_mitades": True, "recompra_tercios": True})):
    OUT["variantes"][nombre] = medir(sim(**kw))
OUT["gear_real_vs_usado_2022_%"] = round(100 * float((1 + COMP["gear"]["2022"]).prod() - 1), 1)
OUT["aqr_real_vs_usado_2022_%"] = round(100 * float((1 + COMP["style"]["2022"]).prod() - 1), 1)
json.dump(OUT, open(f"sonda/cartera/resultado3_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(OUT, indent=1, ensure_ascii=False))
