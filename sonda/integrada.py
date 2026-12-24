"""Reglas de hoy con la compra fuerte integrada. Dos programas escritos aparte: `uno` parte de la simulación de referencia; `dos` no usa nada de ella."""
import sys
sys.path.insert(0, "pruebas")
import simulacion as Z
_t = open(Z.__file__, encoding="utf-8").read()
def _c(a, b):
    global _t
    assert _t.count(a) == 1, (_t.count(a), a); _t = _t.replace(a, b)
_c("pias=0.0, mensual=0.0):", "pias=0.0, mensual=0.0, previa=None, modo=None, ap=1000.0, partes=1):")
_c("    acwi = 0.0                                              # la parte", "    previa_hecha, sin_previa, quedan = False, 0, 0\n    acwi = 0.0                                              # la parte")
_c("            volviendo = False\n", "            volviendo = False\n            fuerte = compra and e >= 1.5\n")
_c("            elif veces:\n                # ---- 4. Vuelta", """            elif fuerte:
                quedan = quedan or partes
                m = c.anti() / quedan
                if m >= MINIMO:
                    c.anti_a_index(m)
                    h.append(("compra fuerte", m))
                quedan -= 1
                veces, fuera, meses_vuelta, paso = 0, 0.0, 0, None
            elif veces:
                # ---- 4. Vuelta""")
_c("elif sobre[t] or compra:", "elif sobre[t]:")
_c("cuenta = not aviso and not veces and not volviendo  ", "cuenta = not aviso and not veces and not volviendo and not fuerte  ")
_c("entra = e > 2.5 and (cuenta or volviendo)", "entra = fuerte or (e > 2.5 and (cuenta or volviendo))")
_t = _t.replace("APORTE * (1 - COSTE)", "ap * (1 - COSTE)").replace("c.al_bloque_menor(APORTE)", "c.al_bloque_menor(ap)").replace("flujos.append((v, APORTE))", "flujos.append((v, ap))").replace('"aportación a ANTIFRÁGIL", APORTE', '"aportación a ANTIFRÁGIL", ap')
_c("            # ---- 2. Paso de cada mes.", """            if modo:
                p75 = bool(previa[t]) and e >= 1.5
                sin_previa = 0 if p75 else sin_previa + 1
                if sin_previa >= 6:
                    previa_hecha = False
                if fuerte:
                    previa_hecha = True
                if p75 and cuenta and not previa_hecha and (modo == "siempre" or e <= 2.5):
                    m = c.anti() / 3
                    if m >= MINIMO:
                        c.anti_a_index(m)
                        h.append(("primer tercio", m))
                    previa_hecha, paso, cuenta = True, None, False
            # ---- 2. Paso de cada mes.""")
_c("self.x[min(BLOQUES, key=lambda z: self.x[z])] += dinero", "self.x[min(BLOQUES, key=lambda z: (round(self.x[z], 4), BLOQUES.index(z)))] += dinero")   # empate exacto: el primero de la lista
_t = _t.replace("sorted(BLOQUES, key=lambda z: self.x[z])", "sorted(BLOQUES, key=lambda z: (round(self.x[z], 4), BLOQUES.index(z)))").replace("sorted(BLOQUES, key=lambda z: -self.x[z])", "sorted(BLOQUES, key=lambda z: (-round(self.x[z], 4), BLOQUES.index(z)))")
S = {}; exec(compile(_t, "integrada", "exec"), S)
def uno(*a, **k): return S["simular"](*a, **k)

BL = ("ga", "tendencia", "neutral", "oro"); C = 0.001; MIN = 1001.0
def dos(fechas, ecy, puntos, aviso0, rend, capital=10000.0, *, sobre, fondo=None, previa=None, modo=None, ap=1000.0, tercio=.15, gamma=.05, bolsa=0.0):
    """Segundo programa, escrito desde el enunciado de las reglas."""
    sp, ac, te, gg = capital * bolsa, 0.0, capital * tercio, capital * gamma; an = {b: (capital - sp - te - gg) / 4 for b in BL}
    est = {"vend": 0, "falta": 0.0, "mes": 0}; paso = {"d": 0, "base": 0.0, "n": 0, "debe": 0.0}; previa_ok = True; off = 0; val, orden = [], []
    A = lambda: sum(an.values()); I = lambda: sp + ac
    def mete_anti(q):
        meta = (A() + q) / 4
        for b in sorted(BL, key=lambda z: (round(an[z], 4), BL.index(z))): x = min(max(0.0, meta - an[b]), q); an[b] += x; q -= x
        for b in BL: an[b] += q / 4
    def mete_bolsa(q, t):
        nonlocal sp, ac
        if fondo and fondo[t] == "caro": ac += q
        else: sp += q
    def compra_(m, t):
        m = min(m, A()); meta, q = (A() - m) / 4, m
        for b in sorted(BL, key=lambda z: (-round(an[z], 4), BL.index(z))): x = min(max(0.0, an[b] - meta), q); an[b] -= x; q -= x
        s = A()
        if q > 1e-9 and s > 0:
            for b in BL: an[b] *= 1 - q / s
        mete_bolsa(m * (1 - C), t)
    def vende_(m):
        nonlocal sp, ac
        f = m / I(); sp *= 1 - f; ac *= 1 - f; mete_anti(m * (1 - C))
    for t, d in enumerate(fechas):
        if t:
            r = rend[t]; sp *= 1 + r["index"]; ac *= 1 + r["acwi"]; te *= 1 + r["tercio"]; gg *= 1 + r["gamma"]
            for b in BL: an[b] *= 1 + r[b]
        hoy = []
        if d.weekday() == 4 and d.day <= 7:
            e, senal = ecy[t], puntos[t] >= 40; av = bool(aviso0[t]) and not senal; ecy_manda = False; a_bolsa = False
            if av:                                                     # 1.º el aviso
                if est["mes"]: est = {"vend": 0, "falta": 0.0, "mes": 0}
                if est["vend"] < 2 and I() >= MIN:
                    m = I() / 2 if est["vend"] == 0 and I() / 2 >= MIN else I(); vende_(m); est["vend"] += 1; est["falta"] += m; paso["d"] = 0; hoy.append("venta")
                elif est["vend"] == 1: est["vend"] = 2
            elif senal and e >= 1.5:                                   # 2.º la compra fuerte
                m = A()
                if m >= MIN: compra_(m, t); hoy.append("compra fuerte")
                est = {"vend": 0, "falta": 0.0, "mes": 0}; paso["d"] = 0; a_bolsa = True
            elif est["vend"] and e >= 1.5:                             # 3.º la vuelta
                if sobre[t]:
                    m = (A() if e > 2.5 else min(est["falta"], A())) / (3 - est["mes"]); a_bolsa = e > 2.5
                    if m >= MIN: compra_(m, t); est["falta"] = max(0.0, est["falta"] - m); hoy.append("vuelta")
                    est["mes"] += 1
                    if est["mes"] == 3: est = {"vend": 0, "falta": 0.0, "mes": 0}; paso = {"d": 1, "base": 0.0, "n": 6, "debe": 0.0} if e > 2.5 else {"d": 0, "base": 0.0, "n": 0, "debe": 0.0}
            else:
                est = {"vend": 0, "falta": 0.0, "mes": 0}; ecy_manda = True; a_bolsa = e > 2.5
            if d.month in (3, 10):                                     # aportación
                if a_bolsa: mete_bolsa(ap * (1 - C), t)
                else: an[min(BL, key=lambda z: (round(an[z], 4), BL.index(z)))] += ap
            if modo:                                                   # el primer tercio, una vez por hundimiento
                p = bool(previa[t]) and e >= 1.5; off = 0 if p else off + 1
                if off >= 6: previa_ok = True
                if senal and e >= 1.5: previa_ok = False
                if p and ecy_manda and previa_ok and (modo == "siempre" or e <= 2.5):
                    if A() / 3 >= MIN: compra_(A() / 3, t); hoy.append("primer tercio")
                    previa_ok, ecy_manda = False, False; paso["d"] = 0
            if ecy_manda:                                              # 4.º el paso del ECY
                if paso["d"] and paso["n"] == 6 and not (e > 2.5 if paso["d"] == 1 else e < 1.5): paso["d"] = 0
                q = 1 if e > 2.5 else -1 if e < 1.5 and not senal else 0
                if q:
                    hay = A() if q == 1 else I()
                    if paso["d"] != q: paso = {"d": q, "base": hay, "n": 0, "debe": 0.0}
                    paso["n"] = min(6, paso["n"] + 1); paso["base"] = paso["base"] if paso["base"] >= 1 else hay; paso["debe"] += paso["base"] / 6; m = hay if paso["n"] == 6 else min(paso["debe"], hay)
                    if m >= MIN: paso["debe"] = 0.0; (compra_(m, t) if q == 1 else vende_(m)); hoy.append("sube" if q == 1 else "baja")
            tot = I() + te + gg + A()
            if te >= .20 * tot and te - .15 * tot >= MIN:
                m = te - .15 * tot; te -= m; (mete_bolsa(m * (1 - C), t) if a_bolsa else mete_anti(m * (1 - C))); hoy.append("tope")
        val.append(I() + te + gg + A()); orden.append(hoy)
    return val, orden
