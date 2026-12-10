# Petición de Pablo (10-12-2026): con el aviso de venta, ¿lo vendido (y las aportaciones mientras está vendido) a 50 % DBMFE + 50 % letras
# o a ANTIFRÁGIL con sus pesos? Misma estrategia final (simétrica 1,5, pasos de cantidad fija, mínimo de 1.001 €).
import os, json
os.environ["RECORTE"] = "0.5"
src = open("sonda/retro_cartera6.py").read()
ns = {}; exec(compile(src[:src.index('OUT = {"recorte"')], "r6", "exec"), ns)
sim, medir = ns["sim"], ns["medir"]
t_ini = 37.74 / 78.1
T = {"2000-03": "2000-03 a 2003-03 (estallido puntocom)", "2007-09": "2007-10 a 2009-02 (crisis financiera)", "2023-26": "2023-01 a 2026-11 (bolsa alcista reciente)"}
OUT = {}
for nv, pe in (("sin GA", {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3}), ("GA como letras", {"A": 0.25, "D": 0.25, "L": 0.5})):
    ini = {"T": t_ini, **{k: (1 - t_ini) * p for k, p in pe.items()}}
    for dv in ("DL", "anti"):
        for cap, sim_ in ((10000, True), (0, False)):
            ev = []
            r = medir(*sim(sim_, cap, minimo=1001, peso=pe, inicial=ini, destino_venta=dv, ev=ev))[0]
            OUT[f"{nv} · {dv} · {'10.000 € + aport.' if cap else 'solo aport.'}"] = {"valor": r["valor_final"], "TIR": r["TIR_%"], "caida": r["peor_caida_%"], "fecha_caida": r["fecha_peor"],
                **{k: r["tramos_%"][v] for k, v in T.items()}, "mov": len(ev)}
json.dump(OUT, open("sonda/cartera/resultado9_recorte0.5.json", "w"), indent=1, ensure_ascii=False)
for k, v in OUT.items(): print(k, v)
# Petición de Pablo (10-12-2026, noche): lo vendido y las aportaciones mientras está vendido, 1/3 DBMFE, 1/3 Global Allocation, 1/3 market neutral
# (GEAR + AQR). Global Allocation sin datos mensuales: variante 1, su tercio a partes iguales entre DBMFE y market neutral; prudente, como letras.
DEST_PABLO = {"sin GA": {"A": 0.5, "D": 0.5}, "GA como letras": {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3}}
for nv, pe in (("sin GA", {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3}), ("GA como letras", {"A": 0.25, "D": 0.25, "L": 0.5})):
    ini = {"T": t_ini, **{k: (1 - t_ini) * p for k, p in pe.items()}}
    for cap, sim_ in ((10000, True), (0, False)):
        ev = []
        r = medir(*sim(sim_, cap, minimo=1001, peso=pe, inicial=ini, destino_venta=DEST_PABLO[nv], ev=ev))[0]
        OUT[f"{nv} · tercios GA-MN-DBMFE · {'10.000 € + aport.' if cap else 'solo aport.'}"] = {"valor": r["valor_final"], "TIR": r["TIR_%"], "caida": r["peor_caida_%"],
            "fecha_caida": r["fecha_peor"], **{k: r["tramos_%"][v] for k, v in T.items()}, "mov": len(ev)}
json.dump(OUT, open("sonda/cartera/resultado9_recorte0.5.json", "w"), indent=1, ensure_ascii=False)
for k, v in OUT.items():
    if "tercios" in k: print(k, v)
