"""Revisión de la operativa (22-12-2026): simula las reglas publicadas hoy y versiones más simples. 0 consultas. Solo imprime resultados agregados."""
import sys, json
sys.path.insert(0, "sonda"); sys.path.insert(0, ".")
import numpy as np, pandas as pd
from op_datos import S, R, semw, SH, FR, dg, D
import zipfile

COSTE = 0.001
AP = {}
BL = ("D", "A", "GA", "O")
RR = {"I": (R["SP"] - 0.002 / 52).values, "T": (R["TS"]).values, "G": R["L"].values,
      "D": (R["D"] - 0.00363 / 52).values, "A": (R["A"] - 0.00363 / 52).values, "GA": (R["G"] - 0.00363 / 52).values, "O": (R["O"] - 0.00363 / 52).values,
      "L": R["L"].values}
COMPRA, ECY = S["compra"].values, S["ecy"].values
SAHM, BAJO = (S["sahm"] >= 0.5).values, S["bajo40"].values
AVISO0 = SAHM & BAJO
ANIO, MES = semw.year.values, semw.month.values
PRIMERO = np.array([k == 0 or MES[k] != MES[k - 1] for k in range(len(semw))])
FASES = [PRIMERO] + [np.array([k >= j and PRIMERO[k - j] for k in range(len(semw))]) for j in (1, 2, 3)]      # primer, segundo, tercer y cuarto viernes
BASE = dict(revision="semanal", retraso=0, pasos=6, partes_venta=2, partes_compra=3, venta=True, veto=True, recompra="puntuacion", adelanto=True,
            chollazo=True, fijo_t=.10, fijo_g=.10, tope=True, reparto="regla", alto=2.5, bajo=1.5, minimo=1001.0, aporte=1000.0, meses=(3, 10),
            segunda="una", capital=10000.0, valoracion=True, tras="ecy", espera=4, fase=0, sin_indice="nada")


def sim(ini, **k):
    c = {**BASE, **k}
    i0 = int(np.argmax(semw >= pd.Timestamp(ini)))
    n = len(semw); PRI = FASES[c["fase"]]
    x = {"I": 0.0, "T": c["capital"] * c["fijo_t"], "G": c["capital"] * c["fijo_g"], "D": 0.0, "A": 0.0, "GA": 0.0, "O": 0.0}
    for b in BL:
        x[b] = c["capital"] * (1 - c["fijo_t"] - c["fijo_g"]) / 4
    flujos, serie, ops = [(semw[i0], c["capital"])], [], []
    ix, previo = [1.0], sum(x.values())
    fuera, v2, rp = False, None, []            # v2: semana de la 2.ª mitad; rp: [(semana, fracción)]
    paso = {"sube": None, "baja": None, "gamma": None}      # {base, k, pend}
    adelantada = False
    g_vend, g2 = False, None                    # Gamma vendida en un chollazo; 2.ª mitad pendiente
    pend2 = False

    def anti():
        return sum(x[b] for b in BL)

    def mete(imp, aporte=False):
        if c["reparto"] != "regla":
            if aporte:
                b = min(BL, key=lambda z: x[z]); x[b] += imp; return
            for b in BL: x[b] += imp / 4
            return
        if aporte:
            b = min(BL, key=lambda z: x[z]); x[b] += imp; return
        tot = anti() + imp
        for b in sorted(BL, key=lambda z: x[z]):
            m = min(max(0.0, tot / 4 - x[b]), imp); x[b] += m; imp -= m
        for b in BL: x[b] += imp / 4

    def saca(imp):
        a = anti(); imp = min(imp, a)
        if a <= 0: return 0.0
        if c["reparto"] != "regla":
            f = imp / a
            for b in BL: x[b] -= x[b] * f
            return imp
        tot, y = a - imp, imp
        for b in sorted(BL, key=lambda z: -x[z]):
            m = min(max(0.0, x[b] - tot / 4), y); x[b] -= m; y -= m
        r_ = anti()
        if y > 1e-9 and r_ > 0:
            for b in BL: x[b] -= x[b] * y / r_
        return imp

    def de_indice(imp):                          # lo que sale de la indexación: primero Gamma si se vendió en un chollazo; el resto, a ANTIFRÁGIL
        x["I"] -= imp; y = imp * (1 - COSTE)
        if g_vend:
            falta = max(0.0, c["fijo_g"] * sum(x.values()) - x["G"]); m = min(falta, y); x["G"] += m; y -= m
        mete(y)

    def tramo(d, total, partes, mover, etq, w):
        """1/n de lo que había al empezar; por debajo del mínimo se acumula."""
        st = paso[d]
        if st is None: st = paso[d] = {"base": total, "k": 0, "pend": 0.0}
        st["k"] += 1; st["pend"] += st["base"] / partes
        imp = total if st["k"] >= partes else min(st["pend"], total)
        if imp < c["minimo"]: return
        mover(imp); ops.append((w, etq, imp)); st["pend"] = 0.0
        if imp >= total - 1e-6: paso[d] = None

    for t in range(i0, n):
        w = semw[t]
        if t > i0:
            for b in x: x[b] *= 1 + RR[b][t]
            v = sum(x.values()); ix.append(ix[-1] * v / previo)
        s = t - c["retraso"]
        if s < 0: s = 0
        mes1 = PRI[t] and t > i0 or t == i0
        mira = c["revision"] == "semanal" or mes1
        punt, ecy = COMPRA[s], ECY[s]
        verde = punt >= 40
        aviso = c["venta"] and AVISO0[s] and not (c["veto"] and verde)
        # ---------- señales de cada revisión
        if mira:
            if aviso and not fuera and c["sin_indice"] == "cuenta" and x["I"] / c["partes_venta"] < c["minimo"]:
                fuera, rp = True, []; paso["sube"] = paso["baja"] = None; v2 = None
            elif aviso and not fuera and x["I"] > 0:
                if x["I"] / c["partes_venta"] >= c["minimo"]:
                    fuera, rp = True, []; paso["sube"] = paso["baja"] = None
                    imp = x["I"] / c["partes_venta"]; de_indice(imp); ops.append((w, "venta", imp))
                    v2 = t + (c["espera"] if c["revision"] == "semanal" else 1) if c["partes_venta"] == 2 else None
            elif fuera and v2 is not None and t >= v2:
                if aviso:
                    imp = x["I"]; de_indice(imp); ops.append((w, "venta 2.ª mitad", imp)); v2 = None
                elif c["segunda"] == "una": v2 = None
            if fuera and not aviso:
                sobre = not BAJO[s]
                ok = {"puntuacion": verde, "media": sobre, "fin": not AVISO0[s], "cualquiera": verde or sobre, "sahm": not SAHM[s],
                      "cual_ecy": verde or (sobre and ecy >= c["bajo"])}[c["recompra"]]
                if ok:
                    fuera, v2 = False, None
                    np_ = c["partes_compra"]; a = anti()
                    if a > 0:
                        imp = a / np_
                        if imp >= c["minimo"]:
                            x["I"] += saca(imp) * (1 - COSTE); ops.append((w, "recompra", imp))
                        esp = 4 if c["revision"] == "semanal" else 1
                        rp = [(t + esp * j, 1 / (np_ - j)) for j in range(1, np_)]
            if rp and t >= rp[0][0]:
                if aviso: pass
                else:
                    imp = anti() * rp[0][1]
                    if imp >= c["minimo"]:
                        x["I"] += saca(imp) * (1 - COSTE); ops.append((w, "recompra", imp))
                    rp.pop(0)
            if aviso and rp: rp = []
            # chollazo
            if c["chollazo"] and x["G"] > 0:
                if g2 is not None and t >= g2:
                    if ecy >= c["alto"] and punt >= 40:
                        imp = x["G"]; x["G"] = 0.0; x["I"] += imp * (1 - COSTE); ops.append((w, "chollazo 2.ª", imp))
                    g2 = None
                elif g2 is None and not g_vend and ecy > c["alto"] and punt >= 50 and not fuera:
                    imp = x["G"] / 2
                    if imp >= c["minimo"]:
                        x["G"] -= imp; x["I"] += imp * (1 - COSTE); ops.append((w, "chollazo", imp)); g_vend = True
                        g2 = t + (4 if c["revision"] == "semanal" else 1)
        # ---------- primer viernes de mes
        if mes1:
            barata = ecy > c["alto"] and not (c["sin_indice"] == "bloquea" and aviso)
            # aportación
            ap = False
            if MES[t] in c["meses"] and t > i0:
                if adelantada: adelantada = False
                else: ap = True
            elif c["adelanto"] and barata and verde and not adelantada and not fuera and t > i0:
                ap = adelantada = True
            if ap:
                a = c["aporte"]; flujos.append((w, a)); AP[w] = bool(barata and not fuera)
                if barata and not fuera: x["I"] += a * (1 - COSTE)
                else: mete(a, True)
                ops.append((w, "aportación", a))
            if c["valoracion"] and not fuera and not rp:
                if barata:
                    paso["baja"] = paso["gamma"] = None
                    if anti() > 1: tramo("sube", anti(), c["pasos"], lambda m: x.__setitem__("I", x["I"] + saca(m) * (1 - COSTE)), "sexto a índice", w)
                elif ecy < c["bajo"]:
                    paso["sube"] = None
                    if x["I"] > 1: tramo("baja", x["I"], c["pasos"], de_indice, "sexto a ANTIFRÁGIL", w)
                if g_vend and ecy < 2.0 and x["I"] > 1:
                    falta = max(0.0, c["fijo_g"] * sum(x.values()) - x["G"])
                    if falta < 1: g_vend = False
                    else:
                        def mg(m):
                            m = min(m, x["I"]); x["I"] -= m; x["G"] += m * (1 - COSTE)
                        tramo("gamma", falta, 6, mg, "recupera Gamma", w)
                if g_vend and x["G"] >= c["fijo_g"] * sum(x.values()) - 1: g_vend = False
            if c["tope"] and x["T"] > 0.20 * sum(x.values()):
                imp = x["T"] - 0.10 * sum(x.values()); x["T"] -= imp
                if barata and not fuera: x["I"] += imp * (1 - COSTE)
                else: mete(imp * (1 - COSTE))
                ops.append((w, "tope Tercio", imp))
        previo = sum(x.values()); serie.append(previo)
    ix = pd.Series(ix, index=semw[i0:]); fin = serie[-1]
    anios = (semw[-1] - semw[i0]).days / 365.25
    fl = [(d, -a) for d, a in flujos] + [(semw[-1], fin)]
    lo, hi = -0.9, 1.0
    for _ in range(100):
        m = (lo + hi) / 2
        if sum(a / (1 + m) ** ((d - fl[0][0]).days / 365.25) for d, a in fl) > 0: lo = m
        else: hi = m
    dd = ix / ix.cummax() - 1
    mov = [o for o in ops if o[1] != "aportación"]
    return {"final": round(fin), "aportado": round(sum(a for _, a in flujos)), "anual": round(100 * (ix.iloc[-1] ** (1 / anios) - 1), 3), "tir": round(100 * m, 2),
            "caida": round(100 * dd.min(), 2), "f_caida": str(dd.idxmin().date()), "mov": len(mov), "dias": len({o[0] for o in mov}), "ops": ops, "ix": ix,
            "I_fin": round(100 * x["I"] / fin, 1), "G_fin": round(100 * x["G"] / fin, 1), "fuera_fin": fuera}


def ref(ini, clave="I"):
    i0 = int(np.argmax(semw >= pd.Timestamp(ini))); v = 10000.0; ix = [1.0]; fl = [(semw[i0], 10000.0)]
    for t in range(i0 + 1, len(semw)):
        v *= 1 + RR[clave][t]; ix.append(ix[-1] * (1 + RR[clave][t]))
        if PRIMERO[t] and MES[t] in (3, 10): v += 1000; fl.append((semw[t], 1000.0))
    ix = pd.Series(ix, index=semw[i0:]); dd = ix / ix.cummax() - 1; anios = (semw[-1] - semw[i0]).days / 365.25
    return {"final": round(v), "aportado": round(sum(a for _, a in fl)), "anual": round(100 * (ix.iloc[-1] ** (1 / anios) - 1), 3), "caida": round(100 * dd.min(), 2), "f_caida": str(dd.idxmin().date())}


def f(r):
    return f"{r['final']:>8} € · {r['anual']:>5} % · TIR {r.get('tir', '')} · caída {r['caida']} % ({r['f_caida']}) · mov {r.get('mov', '')}"


INI = ["1998-01-02", "2003-01-03", "2009-01-02", "2012-01-06", "2015-01-02"]
B = {"sin_indice": "bloquea"}
SINP = {**B, "veto": False, "recompra": "media", "adelanto": False, "chollazo": False}
MENS = {"revision": "mensual"}
UNA = {"partes_venta": 1, "partes_compra": 1}
V = {
    "0 reglas publicadas": B,
    "1 recompra: 40 puntos O S&P sobre su media": {**B, "recompra": "cualquiera"},
    "2 recompra: solo S&P sobre su media": {**B, "recompra": "media"},
    "3 publicadas, todo una vez al mes": {**B, **MENS},
    "4 sin chollazo ni adelanto": {**B, "chollazo": False, "adelanto": False},
    "5 sin puntuación, semanal": SINP,
    "6 sin puntuación, mensual, mitades y tercios": {**SINP, **MENS},
    "7 SENCILLA: sin puntuación, mensual, venta y recompra de una vez": {**SINP, **MENS, **UNA},
    "8 publicadas con venta y recompra de una vez": {**B, **UNA},
    "9 publicadas sin la salida por muy cara": {**B, "bajo": -99},
    "10 SENCILLA sin la salida por muy cara": {**SINP, **MENS, **UNA, "bajo": -99},
    "11 publicadas sin aviso de venta": {**B, "venta": False},
    "12 publicadas, sexto cada mes pero en 3 pasos": {**B, "pasos": 3},
    "13 SENCILLA con 0,5 % por movimiento": {**SINP, **MENS, **UNA, "coste": .005},
    "14 publicadas con 0,5 % por movimiento": {**B, "coste": .005},
}
print("PRIMER VIERNES (anual con 3 decimales)")
for i_ in INI:
    z = sim(i_, **B); r = ref(i_); print(i_[:4], z["final"], z["aportado"], z["anual"], z["caida"], z["f_caida"], z["mov"], "| S&P", r["final"], r["anual"], r["caida"], r["f_caida"])
print("MEDIA DE LAS 4 SEMANAS DEL MES: anual, peor caída, movimientos, final (miles)")
for nom, k in V.items():
    k = dict(k); co = k.pop("coste", None); COSTE = co or 0.001
    out = []
    for i_ in INI:
        r = [sim(i_, **{**k, "fase": j}) for j in range(4)]
        out.append(f"{np.mean([z['anual'] for z in r]):6.2f} {np.mean([z['caida'] for z in r]):6.1f} m{np.mean([z['mov'] for z in r]):4.1f} {np.mean([z['final'] for z in r]) / 1000:5.0f}k")
    print(f"{nom:<66}", " | ".join(out), flush=True)
COSTE = 0.001
print("PRIMER VIERNES, mismas versiones")
for nom, k in V.items():
    k = dict(k); co = k.pop("coste", None); COSTE = co or 0.001
    print(f"{nom:<66}", " | ".join(f"{z['anual']:6.2f} {z['caida']:6.1f} m{z['mov']:3d}" for z in (sim(i_, **k) for i_ in INI)), flush=True)
COSTE = 0.001
ixsp = pd.Series((1 + pd.Series(RR["I"], index=semw)).cumprod(), index=semw)
for nom, k in {"publicadas": B, "recompra con la media": {**B, "recompra": "media"}, "SENCILLA": {**SINP, **MENS, **UNA}}.items():
    r = sim("1998-01-02", **k); ev = [(o[0], o[1]) for o in r["ops"] if o[1].startswith(("venta", "recompra"))]
    print("EPISODIOS", nom)
    for d_, q in ev: print("   ", d_.date(), q, f"S&P en euros, base 100 en 1998: {100 * ixsp[d_] / ixsp.iloc[0]:.0f}")
z = sim("1998-01-02", **{**SINP, **MENS, **UNA}); print("SENCILLA, movimientos:", [(str(o[0].date()), o[1], round(o[2])) for o in z["ops"] if o[1] != "aportación"], z["I_fin"])
# ¿cuántas semanas de aviso hay y cuántas veces se apaga y vuelve en menos de 8 semanas?
av = pd.Series(AVISO0, index=semw); cam = av.astype(int).diff().fillna(0); on = list(av.index[cam == 1]); off = list(av.index[cam == -1])
print("AVISOS (sin anular):", [(str(a.date()), str(next((b_ for b_ in off if b_ > a), semw[-1]).date())) for a in on])
# ---------------------------------------------------------------- 1960-2026, mensual, dólares: ¿cuándo volver a comprar tras el aviso?
txt = zipfile.ZipFile(D + "french_F-F_Research_Data_Factors_CSV.zip"); L = txt.read(txt.namelist()[0]).decode("latin-1").splitlines()
i0 = next(i for i, l in enumerate(L) if "Mkt-RF" in l); fr = {}
for l in L[i0 + 1:]:
    q = [z.strip() for z in l.split(",")]
    if len(q) < 5 or not q[0].isdigit() or len(q[0]) != 6: break
    fr[pd.Timestamp(q[0][:4] + "-" + q[0][4:] + "-01")] = ((float(q[1]) + float(q[4])) / 100, float(q[4]) / 100)
fr = pd.DataFrame(fr, index=["m", "rf"]).T
P = SH["P"].dropna(); m10 = P.rolling(10).mean()
sa = FR["SAHMREALTIME"].dropna()
idx = fr.index[(fr.index >= "1960-01-01")]
print("1960-", idx[-1].date())


def larga(modo, ini="1960-01-01", fin="2026-12-01", partes=1, veto_ecy=None):
    v = 1.0; dentro = 1.0; ser = []; ven = []; ec = SH["ECY"]
    for m in idx[(idx >= ini) & (idx <= fin)]:
        p1 = m - pd.DateOffset(months=1); p2 = m - pd.DateOffset(months=2)      # precio medio del mes anterior; paro de hace dos meses (publicado el mes anterior)
        s_ = float(sa.get(p2, np.nan)); bajo = P.get(p1, np.nan) < m10.get(p1, np.nan)
        av = (s_ >= 0.5 or modo == "tendencia") and bajo
        if modo != "nunca":
            if av and dentro == 1.0: dentro = 0.0; ven.append(f"{m:%m-%Y}"); v *= 1 - COSTE
            elif dentro < 1.0:
                ok = {"fin": not av, "media": not bajo, "tendencia": not bajo, "sahm": not s_ >= 0.5, "media_ecy": (not bajo) and ec.get(p1, 0) >= 1.5}[modo]
                if ok: dentro = 1.0; v *= 1 - COSTE
        v *= 1 + dentro * fr.at[m, "m"] + (1 - dentro) * fr.at[m, "rf"]; ser.append(v)
    s = pd.Series(ser); n = len(s) / 12
    return round(100 * (s.iloc[-1] ** (1 / n) - 1), 2), round(100 * (s / s.cummax() - 1).min(), 1), len(ven), ven


for a, b_ in (("1960-01-01", "1979-12-01"), ("1980-01-01", "1997-12-01"), ("1960-01-01", "1997-12-01"), ("1998-01-01", "2011-12-01"), ("2012-01-01", "2026-12-01"), ("1960-01-01", "2026-12-01")):
    for modo in ("nunca", "fin", "media", "tendencia"):
        r = larga(modo, a, b_); print("LARGA", a[:4], b_[:4], modo, r[0], r[1], r[2], r[3] if modo == "media" else "")
