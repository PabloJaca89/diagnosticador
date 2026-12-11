# Prueba de Pablo (11-12-2026): en lugar de oscilar entre 100 % S&P 500 y 100 % ANTIFRÁGIL, moverse como mucho hasta 80/20 en los
# dos sentidos: el S&P 500 nunca baja del 20 % ni pasa del 80 % de (S&P 500 + ANTIFRÁGIL). Tercio va aparte (no cuenta en el reparto).
# Mismas reglas que la estrategia final (pasos de 6 meses con cantidad fija, mínimo de 1.001 €, venta en mitades, recompra en tercios,
# lo vendido a ANTIFRÁGIL). Con tope:
#  - paso por valoración: se pasa 1/6 de lo que sobra por encima del tope (no de todo);
#  - aportaciones: si el lado al que tocan ya está en el tope, van al otro;
#  - venta (variante A): también se queda en el 20 % de S&P 500; (variante B): la venta sigue vendiendo todo el S&P 500.
#  - recompra: en tercios hasta el 80 %.
#  - de partida (01-1998), el 20 % de (S&P 500 + ANTIFRÁGIL) ya está en el S&P 500.
import os, json
import pandas as pd
os.environ["RECORTE"] = "0.5"
src = open("sonda/retro_cartera6.py").read()
ns = {}; exec(compile(src[:src.index('OUT = {"recorte"')], "r6", "exec"), ns)
sim, medir, f, R, LET, COSTE, semw, PXW = (ns[k] for k in ("sim", "medir", "f", "R", "LET", "COSTE", "semw", "PXW"))
t_ini = 37.74 / 78.1
T = {"2000-03": "2000-03 a 2003-03 (estallido puntocom)", "2007-09": "2007-10 a 2009-02 (crisis financiera)",
     "2020": "2020-02 a 2020-03 (covid)", "2022": "2022 (inflación y subida de tipos)", "2023-26": "2023-01 a 2026-11 (bolsa alcista reciente)"}


def sim_tope(tope, venta_con_tope, capital=10000.0, PESO_=None, minimo=1001.0, n=6, ev=None):
    log = (lambda w, txt, x: ev.append((w, txt, x))) if ev is not None else (lambda *a: None)
    lo, hi = tope, 1 - tope
    sp = 0.0; b = {"T": 0.0, "A": 0.0, "D": 0.0, "L": 0.0}
    b["T"] = capital * t_ini; resto = capital - b["T"]
    sp = resto * lo
    for k, p in PESO_.items(): b[k] = (resto - sp) * p
    anti = lambda: b["A"] + b["D"] + b["L"]
    fuera = False; vp = None; rp = []; quedan_v = 0; serie = []; flujos = []; W = [None]
    PS = {"sube": {"base": None, "k": 0, "pend": 0.0}, "baja": {"base": None, "k": 0, "pend": 0.0}}
    def reini(d): PS[d].update(base=None, k=0, pend=0.0)
    def exc_sp(): return max(0.0, sp - lo * (sp + anti()))          # S&P que sobra por encima del 20 %
    def exc_anti(): return max(0.0, anti() - lo * (sp + anti()))    # ANTIFRÁGIL que sobra por encima del 20 %
    def mover_a_anti(x, txt):
        nonlocal sp
        if x < minimo or x <= 0: return False
        log(W[0], txt, x); sp -= x
        for k, p in PESO_.items(): b[k] += x * p * (1 - COSTE)
        return True
    def mover_a_sp(x, txt):
        nonlocal sp
        tot = anti()
        if x < minimo or tot <= 0: return False
        log(W[0], txt, x); fr = min(1.0, x / tot)
        for k in ("A", "D", "L"):
            y = b[k] * fr; b[k] -= y; sp += y * (1 - COSTE)
        return True
    def paso(d, total, mover):
        st = PS[d]
        if st["base"] is None: st["base"] = total
        st["k"] += 1; st["pend"] += st["base"] / n
        imp = total if st["k"] >= n else min(st["pend"], total)
        if total <= 1e-9 or imp < minimo: return False
        mover(imp)
        if imp >= total - 1e-6: reini(d)
        else: st["pend"] = 0.0
        return True
    def vender(fr):
        nonlocal sp
        x_sp = (exc_sp() if venta_con_tope else sp) * fr
        x_t = b["T"] * fr
        if x_sp + x_t < minimo: return False
        log(W[0], "vende S&P y Tercio", x_sp + x_t)
        sp -= x_sp; b["T"] -= x_t
        for k, p in PESO_.items(): b[k] += (x_sp + x_t) * p * (1 - COSTE)
        return True
    rp_base = [0.0]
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
            fuera = True; rp = []; reini("sube"); reini("baja"); vender(0.5); quedan_v = 1; vp = w + pd.Timedelta(weeks=4)
        elif vp is not None and w >= vp:
            if aviso: vender(1.0)
            vp = None
        if fuera and not aviso and verde:
            fuera = False; vp = None
            rp_base[0] = max(0.0, anti() - lo * (sp + anti()))       # lo que se puede recomprar hasta el 80 %
            mover_a_sp(min(rp_base[0] / 3, exc_anti()), "recompra 1/3")
            rp = [(w + pd.Timedelta(weeks=4), 2 / 3), (w + pd.Timedelta(weeks=8), 1.0)]
        if rp and w >= rp[0][0] and not aviso:
            objetivo_fuera = rp_base[0] * (1 - rp[0][1])            # lo que debería quedar por recomprar
            ya = rp_base[0] - objetivo_fuera
            mover_a_sp(min(rp_base[0] / 3 if rp[0][1] < 1 else exc_anti(), exc_anti()), "recompra"); rp.pop(0)
        if nuevo:
            a = f.at[w, "aporte_formula"] + (capital if i == 0 else 0.0)
            flujos.append((w, a))
            a -= capital if i == 0 else 0.0
            quiere_sp = (not fuera) and ecy > 2.5
            s_ratio = sp / (sp + anti()) if (sp + anti()) > 0 else 0
            if quiere_sp and s_ratio >= hi: quiere_sp = False          # S&P ya en el 80 %: la aportación va a ANTIFRÁGIL
            if (not quiere_sp) and (not fuera) and ecy <= 2.5 and s_ratio < lo: quiere_sp = True   # S&P en el 20 %
            if quiere_sp:
                sp += a * (1 - COSTE)
            else:
                for k, p in PESO_.items(): b[k] += a * p
            if fuera:
                pass
            elif ecy > 2.5:
                reini("baja")
                if exc_anti() > 1e-9 and not rp:
                    if paso("sube", exc_anti(), lambda x: mover_a_sp(x, f"ANTIFRÁGIL → S&P (ECY {ecy:.2f})")): reini("baja")
                else:
                    reini("sube")
            elif ecy < 1.5 and not rp:
                if exc_sp() > 1e-9:
                    if paso("baja", exc_sp(), lambda x: mover_a_anti(x, f"S&P → ANTIFRÁGIL (ECY {ecy:.2f})")): reini("sube")
                else:
                    reini("baja")
        serie.append(sp + sum(b.values()))
    return pd.Series(serie, index=semw), flujos


def fila(r, nmov):
    return {"valor": r["valor_final"], "TIR": r["TIR_%"], "caida": r["peor_caida_%"], "fecha_caida": r["fecha_peor"],
            **{k: r["tramos_%"][v] for k, v in T.items()}, "mov": nmov}


OUT = {}
for nv, pe in (("sin GA", {"A": 0.5, "D": 0.5}), ("GA como letras", {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3})):
    ini = {"T": t_ini, **{k: (1 - t_ini) * p for k, p in pe.items()}}
    ev = []
    OUT[f"{nv} · estrategia actual (0–100 %)"] = fila(medir(*sim(True, 10000, minimo=1001, peso=pe, inicial=ini, destino_venta="anti", ev=ev))[0], len(ev))
    for tope, vct, nom in ((0.2, True, "tope 80/20, también en la venta"), (0.2, False, "tope 80/20 en la valoración; la venta vende todo")):
        ev = []
        OUT[f"{nv} · {nom}"] = fila(medir(*sim_tope(tope, vct, PESO_=pe, ev=ev))[0], len(ev))
json.dump(OUT, open("sonda/cartera/resultado10_recorte0.5.json", "w"), indent=1, ensure_ascii=False)
for k, v in OUT.items(): print(k, v)
