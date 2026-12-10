"""Petición de Pablo (10-12-2026): regla simétrica por valoración. Con ECY < 1,5 (primer viernes del mes), el S&P 500 pasa a la
anti-indexación (AQR, GEAR y DBMFE; Tercio no se amplía) en 6 meses: cada mes una sexta parte de lo que había al empezar; se pausa si el ECY
vuelve a 1,5 o más. Con ECY > 2,5, la anti-indexación pasa al S&P 500 en 6 meses (Tercio se queda). Venta en mitades, recompra en tercios.
Se prueba sin capital inicial (solo aportaciones) y con 10.000 € iniciales repartidos como la cartera de Pablo tras recortar Tercio un 26 %:
Tercio 37,74 · AQR 9,25 · GEAR 9,25 · DBMFE 8,6 · letras 13,26 (Global Allocation y satélites, sin datos, fuera)."""
import os, json, runpy
import numpy as np, pandas as pd
os.environ.setdefault("RECORTE", "0.5")
ns = runpy.run_path("sonda/retro_cartera3.py", run_name="x")
R, f, semw, PXW, COSTE, LET, mfin, M, TRAMOS = (ns[k] for k in ("R", "f", "semw", "PXW", "COSTE", "LET", "mfin", "M", "TRAMOS"))
INDICE = os.environ.get("INDICE", "SP")
if INDICE == "MSCI":
    # MSCI World con dividendos netos en dólares (990100 NETR USD, app2.msci.com) desde 29-12-2000; antes, mercado de países desarrollados
    # de Kenneth French (Mkt-RF + RF, mensual, repartido por igual entre las semanas del mes). En euros con el mismo cambio que el S&P 500.
    import zipfile
    md = pd.read_csv("sonda/cartera/msci_world_daily.csv", index_col=0, parse_dates=True).iloc[:, 0]
    mw = md.resample("W-FRI").last().reindex(semw, method="ffill")
    z = zipfile.ZipFile("sonda/cartera/french_Developed_5_Factors_CSV.zip"); txt = z.read(z.namelist()[0]).decode("latin-1").splitlines()
    i0 = next(i for i, l in enumerate(txt) if l.strip().startswith(",Mkt-RF"))
    fr = {}
    for l in txt[i0 + 1:]:
        q = [c.strip() for c in l.split(",")]
        if len(q) < 2 or not q[0].isdigit() or len(q[0]) != 6: break
        fr[pd.Timestamp(q[0][:4] + "-" + q[0][4:] + "-01") + pd.offsets.MonthEnd(0)] = (float(q[1]) + float(q[-1])) / 100
    fr = pd.Series(fr)
    rw = pd.Series(0.0, index=semw)
    for m, g in pd.Series(semw, index=semw).groupby(semw.to_period("M")):
        rw[g.index] = (1 + fr.get(m.to_timestamp("M"), 0.0)) ** (1 / len(g)) - 1
    corte = pd.Timestamp("2000-12-29")
    usd = pd.Series(np.nan, index=semw)
    pos = semw.get_indexer([corte], method="bfill")[0]
    usd.iloc[pos:] = mw.iloc[pos:].values
    for k in range(pos - 1, -1, -1):
        usd.iloc[k] = usd.iloc[k + 1] / (1 + rw.iloc[k + 1])
    PXW = usd / f["eurusd"]
    # Validación: correlación mensual French desarrollados vs MSCI World donde se solapan
    mm = md.resample("ME").last().pct_change().dropna()
    x = pd.concat([mm, fr], axis=1).dropna()
    print("validacion_french_vs_msci", round(float(x.corr().iloc[0, 1]), 3), len(x),
          "anual msci", round(100 * ((1 + x.iloc[:, 0]).prod() ** (12 / len(x)) - 1), 2), "anual french", round(100 * ((1 + x.iloc[:, 1]).prod() ** (12 / len(x)) - 1), 2))
PESO = {"A": 18.5 / 27.1, "D": 8.6 / 27.1}
INICIAL = {"T": 37.74, "A": 18.5, "D": 8.6, "L": 13.26}
def sim(simetrica, capital=0.0, umbral_bajo=1.5, n=6, registro=None, ev=None, minimo=0.0, partes_venta=2, semanas_venta=4, peso=None, inicial=None, n_baja=None, modo="fijo", destino_venta="DL"):
    # destino_venta dict {"A": …, "D": …, "L": …}: reparto propio (Pablo, 10-12-2026, noche: 1/3 DBMFE, 1/3 Global Allocation, 1/3 market neutral).
    # destino_venta "DL": lo vendido y las aportaciones mientras está vendido, 50 % DBMFE y 50 % letras; "anti": a ANTIFRÁGIL con sus pesos (Pablo, 10-12-2026)
    # modo "fijo" (Pablo, 10-12-2026): se toma la cantidad del mes en que empieza el paso y, ese mismo mes y los siguientes, se pasa 1/n de
    # esa cantidad hasta vaciarlo (el último tramo, todo lo que quede); un tramo de menos del mínimo deja el mes sin efecto y se acumula al
    # siguiente. Si cambia la situación, el paso se pausa (sigue con la misma cantidad de partida). modo "resto": versión anterior (1/n, 1/(n−1)…
    # de lo que queda; un tramo por debajo del mínimo no se acumula).
    PESO_ = peso or PESO; INI_ = inicial or INICIAL; nb = n_baja or n
    log = (lambda w, txt, x: ev.append((w, txt, x))) if ev is not None else (lambda *a: None)
    W = [None]
    sp = 0.0; b = {"T": 0.0, "A": 0.0, "D": 0.0, "L": 0.0}
    tot0 = sum(INI_.values())
    for k, p in INI_.items(): b[k] = capital * p / tot0
    fuera = False; vp = None; rp = []; serie = []; flujos = []; quedan_v = 0
    sube = {"rest": n}; baja = {"rest": nb}
    PS = {"sube": {"base": None, "k": 0, "pend": 0.0}, "baja": {"base": None, "k": 0, "pend": 0.0}}
    def reini(d): PS[d].update(base=None, k=0, pend=0.0)
    def paso_fijo(d, total, ntr, mover):
        st = PS[d]
        if st["base"] is None: st["base"] = total
        st["k"] += 1; st["pend"] += st["base"] / ntr
        imp = total if st["k"] >= ntr else min(st["pend"], total)
        if total <= 1e-9 or imp < max(minimo, 1e-9): return False
        mover(imp / total)
        if imp >= total - 1e-6: reini(d)
        else: st["pend"] = 0.0
        return True
    def vender(fr):
        nonlocal sp
        if (sp + b["T"]) * fr < minimo: return False
        log(W[0], "vende S&P y Tercio (" + ("½" if fr < 1 else "lo que queda") + ") → 50 % DBMFE, 50 % letras", (sp + b["T"]) * fr)
        x = (sp + b["T"]) * fr * (1 - COSTE); sp -= sp * fr; b["T"] -= b["T"] * fr
        if isinstance(destino_venta, dict):
            for k, p in destino_venta.items(): b[k] += x * p
        elif destino_venta == "anti":
            for k, p in PESO_.items(): b[k] += x * p
        else:
            b["D"] += x / 2; b["L"] += x / 2
        return True
    def a_sp(fr, txt="pasa al S&P"):                     # Tercio no pasa al S&P: solo se vende con el aviso
        nonlocal sp
        if (b["A"] + b["D"] + b["L"]) * fr < minimo: return False
        log(W[0], txt, (b["A"] + b["D"] + b["L"]) * fr)
        for k in ("A", "D", "L"):
            x = b[k] * fr; b[k] -= x; sp += x * (1 - COSTE)
        return True
    def a_anti(fr):
        nonlocal sp
        if sp * fr < minimo: return False
        log(W[0], f"S&P → anti-indexación (tramo, ECY {f.at[W[0], 'ecy']:.2f})", sp * fr)
        x = sp * fr; sp -= x
        for k, p in PESO_.items(): b[k] += x * p * (1 - COSTE)
        return True
    for i, w in enumerate(semw):
        if i > 0:
            sp *= PXW[w] / PXW[semw[i - 1]]
            for k in ("T", "A", "D"): b[k] *= 1 + R[k][w]
            b["L"] *= 1 + LET[w]
        W[0] = w
        verde = f.at[w, "compra"] >= 40; ecy = f.at[w, "ecy"]
        aviso = bool(f.at[w, "aviso_venta"]) and not verde
        nuevo = i == 0 or w.month != semw[i - 1].month
        if aviso and not fuera and (sp + b["T"]) > 0:
            fuera = True; rp = []; reini("sube"); reini("baja"); vender(1 / partes_venta); quedan_v = partes_venta - 1; vp = (w + pd.Timedelta(weeks=semanas_venta)) if quedan_v else None
        elif vp is not None and w >= vp:
            if aviso:
                vender(1 / quedan_v); quedan_v -= 1
                vp = (w + pd.Timedelta(weeks=semanas_venta)) if quedan_v else None
            else:
                vp = None
        if fuera and not aviso and verde:
            fuera = False; vp = None; a_sp(1 / 3, "recompra 1.er tercio → S&P"); rp = [(w + pd.Timedelta(weeks=4), 0.5), (w + pd.Timedelta(weeks=8), 1.0)]
        if rp and w >= rp[0][0] and not aviso:
            a_sp(rp[0][1], "recompra " + ("2.º tercio" if rp[0][1] < 1 else "último tercio") + " → S&P"); rp.pop(0)
        if nuevo:
            a = f.at[w, "aporte_formula"] + (capital if i == 0 else 0.0)
            flujos.append((w, a))
            a -= capital if i == 0 else 0.0
            if fuera:
                if isinstance(destino_venta, dict):
                    for k, p in destino_venta.items(): b[k] += a * p
                elif destino_venta == "anti":
                    for k, p in PESO_.items(): b[k] += a * p
                else:
                    b["D"] += a / 2; b["L"] += a / 2
            elif (i == 0 and capital == 0) or ecy > 2.5:
                sp += a * (1 - COSTE); baja["rest"] = nb; reini("baja")
                if (b["A"] + b["D"] + b["L"]) > 1e-9 and not rp:
                    if modo == "fijo":
                        if paso_fijo("sube", b["A"] + b["D"] + b["L"], n, lambda fr: a_sp(fr, f"anti-indexación → S&P (tramo, ECY {ecy:.2f})")): reini("baja")
                    elif a_sp(1 / sube["rest"], f"anti-indexación → S&P (tramo, ECY {ecy:.2f})"): sube["rest"] = max(1, sube["rest"] - 1)
                else:
                    sube["rest"] = n; reini("sube")
            else:
                for k, p in PESO_.items(): b[k] += a * p
                if simetrica and ecy < umbral_bajo and sp > 1e-9 and not rp:
                    if modo == "fijo":
                        if paso_fijo("baja", sp, nb, a_anti): reini("sube")
                    elif a_anti(1 / baja["rest"]): baja["rest"] = max(1, baja["rest"] - 1)
                elif sp <= 1e-9:
                    baja["rest"] = nb; reini("baja")
        serie.append(sp + sum(b.values()))
        if registro is not None: registro.append({"fecha": w, "SP": sp, **b})
    return pd.Series(serie, index=semw), flujos
def medir(s, flujos):
    flujos = [(d, c) for d, c in flujos if d <= M[-1]]
    v = mfin(s).reindex(M)
    fl = pd.Series(0.0, index=M)
    for d, c in flujos: fl[d.to_period("M").to_timestamp("M")] += c
    r = (v / (v.shift(1) + fl) - 1); r.iloc[0] = v.iloc[0] / fl.iloc[0] - 1; ix = (1 + r).cumprod()
    fl2 = [(d, -c) for d, c in flujos] + [(M[-1], float(v.iloc[-1]))]
    def vpn(t): return sum(c / (1 + t) ** ((d - fl2[0][0]).days / 365.25) for d, c in fl2)
    lo, hi = -0.9, 1.0
    for _ in range(200):
        mi = (lo + hi) / 2; lo, hi = (mi, hi) if vpn(mi) > 0 else (lo, mi)
    return {"aportado": round(sum(c for _, c in flujos)), "valor_final": round(float(v.iloc[-1])), "TIR_%": round(100 * mi, 2),
            "rentab_anual_%": round(100 * (float(ix.iloc[-1]) ** (12 / len(ix)) - 1), 2),
            "peor_caida_%": round(100 * float((ix / ix.cummax() - 1).min()), 1), "fecha_peor": str((ix / ix.cummax() - 1).idxmin().date())[:7],
            "tramos_%": {t: round(100 * float(ix[bb] / ix[aa] - 1), 1) for t, (aa, bb) in TRAMOS.items()}}, ix, v
OUT = {"recorte": os.environ["RECORTE"], "variantes": {}}
for nombre, kw in (("A. Solo aportaciones · reglas actuales", {"simetrica": False}),
                   ("B. Solo aportaciones · con regla simétrica (ECY < 1,5)", {"simetrica": True}),
                   ("C. 10.000 € como tu cartera · reglas actuales", {"simetrica": False, "capital": 10000}),
                   ("D. 10.000 € como tu cartera · con regla simétrica (ECY < 1,5)", {"simetrica": True, "capital": 10000}),
                   ("E. 10.000 € como tu cartera · simétrica con ECY < 2", {"simetrica": True, "capital": 10000, "umbral_bajo": 2.0}),
                   ("F. 10.000 € como tu cartera · simétrica con ECY < 1", {"simetrica": True, "capital": 10000, "umbral_bajo": 1.0})):
    s, fl = sim(**kw); OUT["variantes"][nombre] = medir(s, fl)[0]
# Referencias con los mismos flujos (10.000 € + aportaciones)
def ref(r_w):
    v = 0.0; serie = []; flujos = []
    for i, w in enumerate(semw):
        if i > 0: v *= 1 + r_w[w]
        if i == 0 or w.month != semw[i - 1].month:
            a = f.at[w, "aporte_formula"] + (10000 if i == 0 else 0); flujos.append((w, a)); v += a * (1 - COSTE)
        serie.append(v)
    return pd.Series(serie, index=semw), flujos
r_sp = PXW.pct_change().fillna(0)
tot0 = sum(INICIAL.values())
r_anti = sum(INICIAL[k] / tot0 * (R[k] if k != "L" else LET) for k in INICIAL)
OUT["variantes"]["Ref. S&P 500 siempre, sin vender"] = medir(*ref(r_sp))[0]
OUT["variantes"]["Ref. tu cartera anti-indexación siempre, sin reglas"] = medir(*ref(r_anti))[0]
# Año a año de D
reg = []; s, fl = sim(True, 10000, registro=reg); B = pd.DataFrame(reg).set_index("fecha"); _, ix, v = medir(s, fl)
anios = []
for y in range(1998, 2027):
    m = ix[ix.index.year == y]; ini = float(ix[ix.index.year == y - 1].iloc[-1]) if y > 1998 else 1.0
    dd = float((m / np.maximum.accumulate(np.r_[ini, m.values])[1:] - 1).min())
    fin = B[B.index.year == y].iloc[-1]; tot = fin.sum()
    anios.append({"año": y, "rentab_%": round(100 * (float(m.iloc[-1]) / ini - 1), 1), "acumulado_%": round(100 * (float(m.iloc[-1]) - 1), 1),
                  "peor_caida_año_%": round(100 * dd, 1), "valor_fin": round(float(v[v.index.year == y].iloc[-1])),
                  "SP": round(100 * fin["SP"] / tot, 1), "Tercio": round(100 * fin["T"] / tot, 1), "AQR": round(50 * fin["A"] / tot, 1),
                  "GEAR": round(50 * fin["A"] / tot, 1), "DBMFE": round(100 * fin["D"] / tot, 1), "letras": round(100 * fin["L"] / tot, 1),
                  "ECY_fin": round(float(f["ecy"][f.index.year == y].iloc[-1]), 2)})
OUT["anio_a_anio_D"] = anios
json.dump(OUT, open(f"sonda/cartera/resultado6{'_msci' if INDICE == 'MSCI' else ''}_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)

ev = []; reg = []; s, fl = sim(True, 10000, registro=reg, ev=ev)
EV = [{"fecha": str(w.date()), "mov": txt, "importe": round(x)} for w, txt, x in ev if x > 1]
json.dump(EV, open(f"sonda/cartera/movimientos6{'_msci' if INDICE == 'MSCI' else ''}_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)

# Regla de Pablo (10-12-2026): ningún movimiento de menos de 1.001 € (se acumula y se mueve con el siguiente)
ev2 = []; reg2 = []; s2, fl2 = sim(True, 10000, registro=reg2, ev=ev2, minimo=1001)
res2, ix2, v2 = medir(s2, fl2)
B2 = pd.DataFrame(reg2).set_index("fecha"); tot2 = B2.sum(axis=1)
ap = f["aporte_formula"].cumsum() + 10000
anios2 = []
for y in range(1998, 2027):
    m = ix2[ix2.index.year == y]; ini = float(ix2[ix2.index.year == y - 1].iloc[-1]) if y > 1998 else 1.0
    dd = float((m / np.maximum.accumulate(np.r_[ini, m.values])[1:] - 1).min())
    fin = B2[B2.index.year == y].iloc[-1]; tot = fin.sum()
    lim = M[-1] if y == 2026 else pd.Timestamp(f"{y}-12-31")
    anios2.append({"año": y, "rentab_%": round(100 * (float(m.iloc[-1]) / ini - 1), 1), "peor_caida_año_%": round(100 * dd, 1),
                   "valor_fin": round(float(v2[v2.index.year == y].iloc[-1])), "aportado": round(float(ap[ap.index <= lim].iloc[-1])),
                   "SP": round(100 * fin["SP"] / tot, 1), "Tercio": round(100 * fin["T"] / tot, 1), "AyG": round(100 * fin["A"] / tot, 1),
                   "DBMFE": round(100 * fin["D"] / tot, 1), "letras": round(100 * fin["L"] / tot, 1), "ECY_fin": round(float(f["ecy"][f.index.year == y].iloc[-1]), 2)})
MOV2 = [{"fecha": str(w.date()), "mov": txt, "importe": round(x), "aportado": round(float(ap[w])), "valor": round(float(tot2[w]))} for w, txt, x in ev2]
json.dump({"resumen": res2, "anio_a_anio": anios2, "movimientos": MOV2}, open(f"sonda/cartera/resultado6_min1001{'_msci' if INDICE == 'MSCI' else ''}_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)

# Petición de Pablo (10-12-2026): ¿vender el S&P 500 y Tercio en mitades, tercios, cuartos o de golpe? (con regla simétrica y mínimo de 1.001 €)
OUTV = {}
for nombre, pv, sv in (("De golpe", 1, 4), ("Mitades cada 4 semanas (actual)", 2, 4), ("Tercios cada 4 semanas", 3, 4), ("Cuartos cada 4 semanas", 4, 4),
                       ("Tercios cada 2 semanas", 3, 2), ("Cuartos cada 2 semanas", 4, 2)):
    evv = []; sv_, flv = sim(True, 10000, ev=evv, minimo=1001, partes_venta=pv, semanas_venta=sv)
    r_, ix_, v_ = medir(sv_, flv)
    OUTV[nombre] = {"valor_final": r_["valor_final"], "TIR_%": r_["TIR_%"], "peor_caida_%": r_["peor_caida_%"], "fecha_peor": r_["fecha_peor"],
                    "2000-03": r_["tramos_%"]["2000-03 a 2003-03 (estallido puntocom)"], "2007-09": r_["tramos_%"]["2007-10 a 2009-02 (crisis financiera)"],
                    "movimientos": len(evv), "mov_2008": sum(1 for w, _, _ in evv if w.year == 2008),
                    "ventas": [str(w.date()) + " " + str(round(x)) for w, t_, x in evv if t_.startswith("vende")]}
json.dump(OUTV, open(f"sonda/cartera/resultado6_ventas{'_msci' if INDICE == 'MSCI' else ''}_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)

# Petición de Pablo (10-12-2026): ANTIFRÁGIL = 25 % Global Allocation, 25 % DBMFE, 12,5 % GEAR, 12,5 % AQR, 25 % letras.
# Global Allocation no tiene datos mensuales: variante 1, fuera y el resto a partes iguales (1/3 DBMFE, 1/3 AQR+GEAR, 1/3 letras);
# variante 2, su 25 % como letras (lo más prudente). Cartera de partida: Tercio 48,3 % (como antes) y el resto ANTIFRÁGIL.
# Umbral de la regla simétrica: ECY < 1,5 frente a ECY < 1,25 (y 1,0 de referencia).
OUTA = {}
t_ini = 37.74 / 78.1
for nv, pe in (("sin Global Allocation (1/3 cada uno)", {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3}), ("Global Allocation como letras", {"A": 0.25, "D": 0.25, "L": 0.5})):
    ini = {"T": t_ini, **{k: (1 - t_ini) * p for k, p in pe.items()}}
    for u in (1.5, 1.25, 1.0):
        eva = []; rega = []; sa, fla = sim(True, 10000, umbral_bajo=u, ev=eva, minimo=1001, peso=pe, inicial=ini, registro=rega)
        ra, ixa, va = medir(sa, fla)
        Ba = pd.DataFrame(rega).set_index("fecha")
        pesos_fin = {y: {k: round(100 * float(Ba[Ba.index.year == y].iloc[-1][k] / Ba[Ba.index.year == y].iloc[-1].sum()), 1) for k in ("SP", "T", "A", "D", "L")} for y in (2007, 2008, 2023, 2024, 2025, 2026)}
        OUTA[f"{nv} · ECY < {u}"] = {"valor_final": ra["valor_final"], "TIR_%": ra["TIR_%"], "peor_caida_%": ra["peor_caida_%"], "fecha_peor": ra["fecha_peor"],
            "tramos_%": ra["tramos_%"], "movimientos": len(eva), "pasos_SP_a_antifragil": [str(w.date()) for w, t_, x in eva if t_.startswith("S&P →")], "pesos_fin": pesos_fin}
json.dump(OUTA, open(f"sonda/cartera/resultado6_antifragil{'_msci' if INDICE == 'MSCI' else ''}_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)

# Petición de Pablo (10-12-2026): traspasar en décimos (10 meses) en lugar de sextos (6 meses). Umbral simétrico 1,5, ANTIFRÁGIL.
OUTD = {}
for nv, pe in (("sin Global Allocation", {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3}), ("Global Allocation como letras", {"A": 0.25, "D": 0.25, "L": 0.5})):
    ini = {"T": t_ini, **{k: (1 - t_ini) * p for k, p in pe.items()}}
    for nom, n_s, n_b in (("sextos en los dos sentidos (actual)", 6, 6), ("décimos en los dos sentidos", 10, 10),
                          ("décimos solo del S&P a ANTIFRÁGIL", 6, 10), ("décimos solo de ANTIFRÁGIL al S&P", 10, 6)):
        evd = []; sd, fld = sim(True, 10000, n=n_s, n_baja=n_b, ev=evd, minimo=1001, peso=pe, inicial=ini)
        rd, ixd, vd = medir(sd, fld)
        OUTD[f"{nv} · {nom}"] = {"valor_final": rd["valor_final"], "TIR_%": rd["TIR_%"], "peor_caida_%": rd["peor_caida_%"], "fecha_peor": rd["fecha_peor"],
                                 "tramos_%": rd["tramos_%"], "movimientos": len(evd)}
json.dump(OUTD, open(f"sonda/cartera/resultado6_decimos{'_msci' if INDICE == 'MSCI' else ''}_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)

# Petición de Pablo (10-12-2026): traspasar en cuartos (4 meses) frente a sextos. Umbral simétrico 1,5, ANTIFRÁGIL.
OUTC = {}
for nv, pe in (("sin Global Allocation", {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3}), ("Global Allocation como letras", {"A": 0.25, "D": 0.25, "L": 0.5})):
    ini = {"T": t_ini, **{k: (1 - t_ini) * p for k, p in pe.items()}}
    for nom, n_s, n_b in (("sextos en los dos sentidos (actual)", 6, 6), ("cuartos en los dos sentidos", 4, 4),
                          ("cuartos solo del S&P a ANTIFRÁGIL", 6, 4), ("cuartos solo de ANTIFRÁGIL al S&P", 4, 6), ("tercios en los dos sentidos", 3, 3)):
        evc = []; sc_, flc = sim(True, 10000, n=n_s, n_baja=n_b, ev=evc, minimo=1001, peso=pe, inicial=ini)
        rc_, ixc, vc_ = medir(sc_, flc)
        OUTC[f"{nv} · {nom}"] = {"valor_final": rc_["valor_final"], "TIR_%": rc_["TIR_%"], "peor_caida_%": rc_["peor_caida_%"], "fecha_peor": rc_["fecha_peor"],
                                 "tramos_%": rc_["tramos_%"], "movimientos": len(evc)}
json.dump(OUTC, open(f"sonda/cartera/resultado6_cuartos{'_msci' if INDICE == 'MSCI' else ''}_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)

# Petición de Pablo (10-12-2026): traspasar en quintos (5 meses) frente a sextos. Umbral simétrico 1,5, ANTIFRÁGIL.
OUTQ = {}
for nv, pe in (("sin Global Allocation", {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3}), ("Global Allocation como letras", {"A": 0.25, "D": 0.25, "L": 0.5})):
    ini = {"T": t_ini, **{k: (1 - t_ini) * p for k, p in pe.items()}}
    for nom, n_s, n_b in (("sextos en los dos sentidos (actual)", 6, 6), ("quintos en los dos sentidos", 5, 5),
                          ("quintos solo del S&P a ANTIFRÁGIL", 6, 5), ("quintos solo de ANTIFRÁGIL al S&P", 5, 6)):
        evq = []; sq, flq = sim(True, 10000, n=n_s, n_baja=n_b, ev=evq, minimo=1001, peso=pe, inicial=ini)
        rq, ixq, vq = medir(sq, flq)
        OUTQ[f"{nv} · {nom}"] = {"valor_final": rq["valor_final"], "TIR_%": rq["TIR_%"], "peor_caida_%": rq["peor_caida_%"], "tramos_%": rq["tramos_%"], "movimientos": len(evq)}
json.dump(OUTQ, open(f"sonda/cartera/resultado6_quintos{'_msci' if INDICE == 'MSCI' else ''}_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)
