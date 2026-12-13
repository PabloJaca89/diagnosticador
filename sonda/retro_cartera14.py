# Petición de Pablo (13-12-2026): ANTIFRÁGIL un 25 % peor (rentabilidad anual media de cada componente un 25 % menor, misma cronología), historia real.
import os, sys, json
os.environ["RECORTE"] = "0.5"; sys.argv = ["x"]
src = open("sonda/retro_cartera6.py").read(); src = src[:src.index('OUT = {"recorte"')]
ns = {}; exec(compile(src, "r6", "exec"), ns)
import pandas as pd
sim, medir, f, semw = ns["sim"], ns["medir"], ns["f"], ns["semw"]
R0 = {k: v.copy() for k, v in ns["R"].items()}; LET0 = ns["LET"].copy()
def peor(r, x):          # rentabilidad anual media un x menor (p. ej. 8 % -> 6 %), restando lo mismo cada semana: se conserva la cronología
    if x == 0: return r
    g = float((1 + r).prod()) ** (52.18 / len(r)) - 1
    c = ((1 + (1 - x) * g) / (1 + g)) ** (1 / 52.18)
    return (1 + r) * c - 1
t_ini = 37.74 / 78.1
out = {}
for nv, pe in (("sinGA", {"A": 0.5, "D": 0.5}), ("GAletras", {"A": 1/3, "D": 1/3, "L": 1/3})):
    ini = {"T": t_ini, **{k: (1 - t_ini) * q for k, q in pe.items()}}
    for nom, x in (("Real", 0.0), ("ANTIFRAGIL 25% peor", 0.25)):
        ns["R"]["A"] = peor(R0["A"], x); ns["R"]["D"] = peor(R0["D"], x); ns["LET"] = peor(LET0, x)
        ev = []; reg = []
        s, fl = sim(True, 10000, ev=ev, registro=reg, minimo=1001, destino_venta="anti", peso=pe, inicial=ini)
        res, ix, v = medir(s, fl)
        an = {}
        for y in range(1998, 2027):
            m = ix[ix.index.year == y]; i0 = float(ix[ix.index.year == y - 1].iloc[-1]) if y > 1998 else 1.0
            an[y] = round(100 * (float(m.iloc[-1]) / i0 - 1), 1)
        # rentabilidad anual de ANTIFRÁGIL solo (pesos fijos)
        ra = sum(q * (ns["R"][k] if k != "L" else ns["LET"]) for k, q in pe.items())
        anti_anual = round(100 * (float((1 + ra).prod()) ** (52.18 / len(ra)) - 1), 2)
        out[f"{nv} | {nom}"] = {"final": res["valor_final"], "aportado": res["aportado"], "TIR": res["TIR_%"], "dd": res["peor_caida_%"], "fecha_dd": res["fecha_peor"],
                                "peores": sorted(an.items(), key=lambda t: t[1])[:3], "mov": len(ev), "anti_anual": anti_anual, "tramos": res["tramos_%"],
                                "serie": {str(d.date())[:7]: round(float(z)) for d, z in v.items()}}
        print(nv, nom, res["valor_final"], res["TIR_%"], res["peor_caida_%"], res["fecha_peor"], sorted(an.items(), key=lambda t: t[1])[:3], len(ev), "anti", anti_anual)
json.dump(out, open("sonda/cartera/resultado14_recorte0.5.json", "w"), ensure_ascii=False, indent=1)
for k in ("sinGA | Real", "sinGA | ANTIFRAGIL 25% peor"):
    s = out[k]["serie"]; print(k, [s[f"{y}-12"] if f"{y}-12" in s else s["2026-11"] for y in range(1998, 2027)])
