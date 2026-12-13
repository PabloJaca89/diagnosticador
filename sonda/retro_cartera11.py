# Petición de Pablo (13-12-2026): estrategia final (simétrica) 01-1998 a 11-2026 en cuatro situaciones de aportación:
#  1) tal cual (100 €/mes según ECY + 100 € extra con puntuación ≥ 40);
#  2) sin aportaciones (solo los 10.000 € iniciales);
#  3) 100 € al S&P 500 solo los meses con ECY > 2,5 (y S&P no vendido); el resto, nada;
#  4) 100 € a ANTIFRÁGIL cuando toca (ECY ≤ 2,5 o S&P y Tercio vendidos); nunca al S&P 500.
import os, json, sys
os.environ["RECORTE"] = "0.5"; sys.argv = ["x"]
src = open("sonda/retro_cartera6.py").read()
src = src[:src.index('OUT = {"recorte"')]
src = src.replace('a = f.at[w, "aporte_formula"] + (capital if i == 0 else 0.0)', 'a = APORTE(w, fuera, ecy) + (capital if i == 0 else 0.0)')
assert "APORTE(w" in src
ns = {}
exec(compile(src, "r6", "exec"), ns)
sim, medir, f = ns["sim"], ns["medir"], ns["f"]
import numpy as np
t_ini = 37.74 / 78.1
VAR = {
    "1. Estrategia tal cual": lambda w, fu, e: f.at[w, "aporte_formula"],
    "2. Sin aportaciones": lambda w, fu, e: 0.0,
    "3. 100 € al S&P 500 solo con ECY > 2,5": lambda w, fu, e: 100.0 if (e > 2.5 and not fu) else 0.0,
    "4. 100 € solo a ANTIFRÁGIL cuando toca": lambda w, fu, e: 100.0 if (fu or e <= 2.5) else 0.0,
}
out = {}
for nv, pe in (("sinGA", {"A": 0.5, "D": 0.5}), ("GAletras", {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3})):
    ini = {"T": t_ini, **{k: (1 - t_ini) * p for k, p in pe.items()}}
    for nom, fn in VAR.items():
        ns["APORTE"] = fn
        ev = []
        s, fl = sim(True, 10000, ev=ev, minimo=1001, destino_venta="anti", peso=pe, inicial=ini)
        res, ix, v = medir(s, fl)
        anios = {}
        for y in range(1998, 2027):
            m = ix[ix.index.year == y]; i0 = float(ix[ix.index.year == y - 1].iloc[-1]) if y > 1998 else 1.0
            anios[y] = round(100 * (float(m.iloc[-1]) / i0 - 1), 1)
        peores = sorted(anios.items(), key=lambda t: t[1])[:3]
        out[f"{nv} | {nom}"] = {"final": res["valor_final"], "aportado": res["aportado"], "TIR": res["TIR_%"], "anual": res["rentab_anual_%"],
                                "dd": res["peor_caida_%"], "fecha_dd": res["fecha_peor"], "peores": peores, "mov": len(ev),
                                "serie": {str(d.date())[:7]: round(float(x)) for d, x in v.items()}}
        print(nv, nom, res["valor_final"], res["aportado"], res["TIR_%"], res["rentab_anual_%"], res["peor_caida_%"], res["fecha_peor"], peores, len(ev))
json.dump(out, open("sonda/cartera/resultado11_recorte0.5.json", "w"), ensure_ascii=False, indent=1)
