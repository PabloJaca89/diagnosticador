# Petición de Pablo (14-12-2026, 2.ª): prueba 1 = ANTIFRÁGIL en tercios DBMFE · market neutral · oro (GA sustituido por oro);
# prueba 2 = 4 cuartos DBMFE · MN · GA · oro (GA sin datos: normal = igual que prueba 1; prudente = GA como letras).
# Base: retro_cartera17.py. Petición anterior (14-12-2026): estrategia final (simétrica, mínimo 1.001 €, lo vendido a ANTIFRÁGIL) 01-1998 a 11-2026 con
# ANTIFRÁGIL en 4 bloques del 25 %: DBMFE · market neutral (GEAR + AQR) · Global Allocation · ETF de oro.
# Oro en euros sin cubrir: GLD (Tiingo, cierres semanales, ya neto de su comisión) desde 19-11-2004; antes, precio mensual del oro
# (github.com/datasets/gold-prices, data/monthly.csv) repartido entre las semanas del mes, con 0,25 %/año de comisión.
# Global Allocation sin datos: «normal» = su cuarto repartido a partes iguales entre los otros tres; «prudente» = su cuarto como letras.
# Variante «GA sustituido por oro»: DBMFE 25 · market neutral 25 · oro 50.
import os, sys, json
os.environ["RECORTE"] = "0.5"; sys.argv = ["x"]
import numpy as np, pandas as pd
src = open("sonda/retro_cartera6.py").read(); src = src[:src.index('OUT = {"recorte"')]
rep = [('b = {"T": 0.0, "A": 0.0, "D": 0.0, "L": 0.0}', 'b = {"T": 0.0, "A": 0.0, "D": 0.0, "L": 0.0, "O": 0.0, "G": 0.0}', 1),
       ('for k in ("A", "D", "L"):', 'for k in ("A", "D", "L", "O", "G"):', 1),
       ('for k in ("T", "A", "D"): b[k] *= 1 + R[k][w]', 'for k in ("T", "A", "D", "O", "G"): b[k] *= 1 + R[k][w]', 1),
       ('b["A"] + b["D"] + b["L"]', 'b["A"] + b["D"] + b["L"] + b["O"] + b["G"]', 4)]
rep += [('''        st["k"] += 1; st["pend"] += st["base"] / ntr
        imp = total if st["k"] >= ntr else min(st["pend"], total)''', '''        if d == "baja" and TOPE[0] == "tope" and st["k"] >= ntr - 1: return False
        st["k"] += 1
        if d == "baja" and TOPE[0] == "espera" and st["k"] >= ntr:      # último sexto: 3 meses después del quinto
            if st["k"] < ntr + 2: return False
            imp = total
        else:
            st["pend"] += st["base"] / ntr
            imp = total if (st["k"] >= ntr and not (d == "baja" and TOPE[0] == "tope")) else min(st["pend"], total)''', 1),
        ('''        for k in ("A", "D", "L", "O", "G"):
            x = b[k] * fr; b[k] -= x; sp += x * (1 - COSTE)''', '''        sp += SACA(b, PESO_, (b["A"] + b["D"] + b["L"] + b["O"] + b["G"]) * fr) * (1 - COSTE)''', 1),
        ('for k, p in PESO_.items(): b[k] += x * p * (1 - COSTE)', 'REPARTE(b, PESO_, x * (1 - COSTE), False)', 1),
        ('for k, p in PESO_.items(): b[k] += x * p', 'REPARTE(b, PESO_, x, False)', 1),
        ('for k, p in PESO_.items(): b[k] += a * p', 'REPARTE(b, PESO_, a, True)', 2)]
for a, b_, n in rep:
    assert src.count(a) == n, a
    src = src.replace(a, b_)
MODO = {"r": "fijo"}
def REPARTE(b, pe, x, aporte):
    if MODO["r"] == "fijo" or len(pe) < 2:
        for k, p in pe.items(): b[k] += x * p
        return
    tot = sum(b[k] for k in pe) + x
    falta = {k: max(0.0, pe[k] * tot - b[k]) for k in pe}
    if aporte:                                   # aportación del mes: entera al bloque más por debajo de su peso
        k = max(pe, key=lambda k: falta[k] / (pe[k] * tot)); b[k] += x; return
    for k in sorted(pe, key=lambda k: -falta[k] / (pe[k] * tot)):   # dinero grande: rellena huecos, del más bajo al menos bajo
        m = min(falta[k], x); b[k] += m; x -= m
    for k, p in pe.items(): b[k] += x * p
def SACA(b, pe, x):
    if MODO["r"] != "regla2" or len(pe) < 2:
        tot = sum(b.values()) - b["T"]
        if tot <= 0: return 0.0
        fr = x / tot
        for k in ("A", "D", "L", "O", "G"): b[k] -= b[k] * fr
        return x
    tot = sum(b[k] for k in pe) - x; y = x
    for k in sorted(pe, key=lambda k: -(b[k] - pe[k] * tot)):     # primero de lo que sobra, del bloque que más pesa
        m = min(max(0.0, b[k] - pe[k] * tot), y); b[k] -= m; y -= m
    rest = sum(b[k] for k in pe)
    if y > 0 and rest > 0:
        for k in pe: b[k] -= b[k] * y / rest
    return x
TOPE = [False]
ns = {"REPARTE": REPARTE, "SACA": SACA, "TOPE": TOPE}; exec(compile(src, "r6", "exec"), ns)
sim, medir, f, semw = ns["sim"], ns["medir"], ns["f"], ns["semw"]

# Oro en euros, semanal
gm = pd.read_csv(sys.argv_oro if hasattr(sys, "argv_oro") else os.environ["ORO_MENSUAL"], index_col=0)
gm.index = pd.to_datetime(gm.index) + pd.offsets.MonthEnd(0); gm = gm.iloc[:, 0].astype(float)
eur_w = f["eurusd"].astype(float)
eur_m = eur_w.resample("ME").last()
r_m = (gm / gm.shift(1)) / (eur_m.reindex(gm.index) / eur_m.reindex(gm.index).shift(1)) - 1
r_m = (1 + r_m) * (1 - 0.0025) ** (1 / 12) - 1
r_pre = ns["semanal_de_mensual"](r_m) if "semanal_de_mensual" in ns else None
if r_pre is None:
    r_pre = pd.Series(0.0, index=semw)
    for m, g in pd.Series(semw, index=semw).groupby(semw.to_period("M")):
        rm = r_m.get(m.to_timestamp("M"), np.nan); rm = 0.0 if pd.isna(rm) else rm
        r_pre[g.index] = (1 + rm) ** (1 / len(g)) - 1
gld = pd.read_csv("sonda/cartera/tiingo_GLD.csv", index_col=0, parse_dates=True).iloc[:, 0].astype(float)
gld_eur = (gld.resample("W-FRI").last().reindex(semw, method="ffill") / eur_w)
r_gld = gld_eur.pct_change()
corte = semw[semw.get_indexer([pd.Timestamp("2004-11-26")], method="bfill")[0]]
RO = r_pre.copy(); RO[semw > corte] = r_gld[semw > corte]; RO = RO.fillna(0.0)
ns["R"]["O"] = RO
# Comprobación: precio mensual frente a GLD donde se solapan (rentabilidad anual en dólares)
gl_m = gld.resample("ME").last(); x = pd.concat([gm.pct_change(), gl_m.pct_change()], axis=1).dropna()
print("validacion oro mensual vs GLD: correlacion", round(float(x.corr().iloc[0, 1]), 3),
      "anual", [round(100 * ((1 + x.iloc[:, k]).prod() ** (12 / len(x)) - 1), 2) for k in (0, 1)])
oro_anual = {}
for y in range(1998, 2027):
    q = RO[semw.year == y]; oro_anual[y] = round(100 * float((1 + q).prod() - 1), 1)
print("oro en euros por año", oro_anual)

# Global Allocation R FI (ES0116848005), rentabilidades anuales reales (Renta 4 / quefondos; 2026 hasta 10-12-2026), repartidas por igual
# entre las semanas de cada año. Antes de 2018, letras.
GA = {2018: 0.74, 2019: -0.63, 2020: -3.10, 2021: 32.41, 2022: 74.91, 2023: -1.13, 2024: -6.81, 2025: 1.84, 2026: -11.06}
LET = ns["LET"]; RG = LET.copy()
for y, r in GA.items():
    m = (semw.year == y) & (semw <= pd.Timestamp("2026-12-11"))
    RG[m] = (1 + r / 100) ** (1 / m.sum()) - 1
ns["R"]["G"] = RG
t_ini = 37.74 / 78.1
VAR = {"Actual (6 meses seguidos)": {"D": .25, "A": .25, "G": .25, "O": .25}, "Último sexto 3 meses después": {"D": .25, "A": .25, "G": .25, "O": .25}}
TR = {"2000-03": ("2000-03-31", "2003-03-31"), "2007-09": ("2007-10-31", "2009-02-28"), "2022": ("2021-12-31", "2022-12-31"),
      "2023-26": ("2022-12-31", "2026-11-30")}
OUT = {"oro_anual_eur": oro_anual}
for nom, pe in VAR.items():
    MODO['r'] = 'regla2'; TOPE[0] = 'espera' if '3 meses' in nom else ''
    ini = {"T": t_ini, **{k: (1 - t_ini) * p for k, p in pe.items()}}
    ev = []; reg = []
    s, fl = sim(True, 10000, ev=ev, registro=reg, minimo=1001, destino_venta="anti", peso=pe, inicial=ini)
    res, ix, v = medir(s, fl)
    import pickle; pickle.dump((s, fl, reg), open('/tmp/oro/w22_' + ('esp' if TOPE[0] else 'base') + '.pkl', 'wb'))
    an = {}
    for y in range(1998, 2027):
        m = ix[ix.index.year == y]; i0 = float(ix[ix.index.year == y - 1].iloc[-1]) if y > 1998 else 1.0
        an[y] = round(100 * (float(m.iloc[-1]) / i0 - 1), 1)
    tr = {k: round(100 * float(ix[pd.Timestamp(b)] / ix[pd.Timestamp(a)] - 1), 1) for k, (a, b) in TR.items()}
    B = pd.DataFrame(reg).set_index("fecha"); fin = B.iloc[-1]; tot = fin.sum()
    OUT[nom + '_ev'] = [(str(w.date()), t, round(x)) for w, t, x in ev]
    OUT[nom] = {"final": res["valor_final"], "aportado": res["aportado"], "TIR": res["TIR_%"], "dd": res["peor_caida_%"], "fecha_dd": res["fecha_peor"],
                "peores": sorted(an.items(), key=lambda t: t[1])[:3], "tramos": tr, "mov": len(ev), "anios": an,
                "pesos_fin": {k: round(100 * float(fin[k] / tot), 1) for k in fin.index}}
    print(nom, OUT[nom]["final"], OUT[nom]["TIR"], OUT[nom]["dd"], OUT[nom]["fecha_dd"], OUT[nom]["peores"], tr, len(ev), flush=True)
json.dump(OUT, open("sonda/cartera/resultado22_recorte0.5.json", "w"), ensure_ascii=False, indent=1)
