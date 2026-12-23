"""COPIA de pruebas/simulacion.py (main, 23-12-2026) con dos mandos: muy (umbral de «bolsa muy cara») y fase (qué viernes del mes).
SIMULACIÓN DE REFERENCIA: las reglas de la estrategia aplicadas a una cartera con dinero, semana a semana.

Está escrita a partir de las INSTRUCCIONES, sin usar reglas.py: es la vara con la que se mide la web. De aquí sale la tabla «Qué habría pasado» y con
ella se comparan las órdenes de la web (prueba_ordenes.py). Si cambia una regla hay que cambiarla en los dos sitios, y solo coinciden si los dos dicen
lo mismo.
"""
import datetime as dt

BLOQUES = ("ga", "tendencia", "neutral", "oro")          # los 4 de ANTIFRÁGIL, al 25 %
MINIMO, APORTE, COSTE = 1001.0, 1000.0, 0.001


def primer_viernes_de(anio, mes):
    d = dt.date(anio, mes, 1)
    return d + dt.timedelta(days=(4 - d.weekday()) % 7)


def primer_viernes(d):
    return d.weekday() == 4 and d.day <= 7


class Cartera:
    """indexación, Tercio, Gamma Global y los 4 bloques de ANTIFRÁGIL."""
    def __init__(self, capital, indexacion=0.0):
        self.x = {"index": capital * indexacion, "tercio": capital * 0.15, "gamma": capital * 0.05}
        resto = capital * (0.80 - indexacion)
        for b in BLOQUES:
            self.x[b] = resto / 4

    def anti(self):
        return sum(self.x[b] for b in BLOQUES)

    def total(self):
        return sum(self.x.values())

    def crece(self, r):
        for k in self.x:
            self.x[k] *= 1 + r[k]

    # ---- punto 6: reparto dentro de ANTIFRÁGIL
    def entra_en_anti(self, dinero):
        meta = (self.anti() + dinero) / 4
        for b in sorted(BLOQUES, key=lambda z: self.x[z]):
            m = min(max(0.0, meta - self.x[b]), dinero)
            self.x[b] += m
            dinero -= m
        for b in BLOQUES:
            self.x[b] += dinero / 4

    def sale_de_anti(self, dinero):
        dinero = min(dinero, self.anti())
        meta, falta = (self.anti() - dinero) / 4, dinero
        for b in sorted(BLOQUES, key=lambda z: -self.x[z]):
            m = min(max(0.0, self.x[b] - meta), falta)
            self.x[b] -= m
            falta -= m
        a = self.anti()
        if falta > 1e-9 and a > 0:
            for b in BLOQUES:
                self.x[b] -= self.x[b] * falta / a
        return dinero

    def al_bloque_menor(self, dinero):
        self.x[min(BLOQUES, key=lambda z: self.x[z])] += dinero

    # ---- movimientos entre bloques
    def anti_a_index(self, dinero):
        self.x["index"] += self.sale_de_anti(dinero) * (1 - COSTE)

    def index_a_anti(self, dinero, completar_gamma):
        self.x["index"] -= dinero
        dinero *= 1 - COSTE
        if completar_gamma:                                 # punto 8: lo que sale de la indexación completa primero Gamma Global
            m = min(max(0.0, 0.05 * (self.total() + dinero) - self.x["gamma"]), dinero)
            self.x["gamma"] += m
            dinero -= m
        self.entra_en_anti(dinero)


def simular(viernes, ecy, puntos, aviso0, rend, capital=10000.0, indexacion=0.0, dentro=None, muy=1.5, fase=0):
    """viernes: fechas; ecy, puntos y aviso0 (Sahm ≥ 0,5 y S&P 500 bajo su media, sin mirar la puntuación): lo de cada viernes;
    rend[k]: rentabilidades de cada pieza por fecha (dict pieza -> valor). dentro(t, cartera, hecho): para mirar cada semana."""
    c = Cartera(capital, indexacion)
    vendido, segunda, tramos = False, None, []
    paso = recupera = None                                  # {"dir", "base", "van", "pend"}
    g_segunda, g_bajo2 = None, True                         # g_bajo2: puede haber otro chollazo (el ECY ha bajado de 2 desde el último)
    le_falta = False                                        # a Gamma Global le falta lo vendido en un chollazo
    adelantada = False
    hechos, serie, flujos = [], [], [(viernes[0], capital)]

    def a_anti(m):
        nonlocal le_falta
        c.index_a_anti(m, le_falta)
        if le_falta and 0.05 * c.total() - c.x["gamma"] < 1:
            le_falta = False                                # completa: ya no se reajusta

    def sexto(p, total):
        """Un sexto de lo que había al empezar; el sexto mes, todo lo que quede. Por debajo del mínimo se acumula. Si al empezar no había nada, de lo primero que haya."""
        p["van"] = min(6, p["van"] + 1)
        if p["base"] < 1:
            p["base"] = total
        p["pend"] += p["base"] / 6
        imp = total if p["van"] == 6 else min(p["pend"], total)
        if imp < MINIMO:
            return 0.0
        p["pend"] = 0.0
        return imp

    for t, v in enumerate(viernes):
        if t:
            c.crece(rend[t])
        h = []                                              # lo que se hace hoy: (qué, importe)
        e, p = ecy[t], puntos[t]
        compra = p >= 40
        aviso = bool(aviso0[t]) and not compra
        fin_hoy = False
        # ---- 3. Venta por el aviso
        if aviso:
            tramos = []
            if not vendido and c.x["index"] / 2 >= MINIMO:
                m = c.x["index"] / 2
                a_anti(m)
                h.append(("venta", m))
                vendido, segunda, paso = True, t + 4, None
            elif vendido and segunda is not None and t >= segunda:
                if c.x["index"] >= MINIMO:
                    m = c.x["index"]
                    a_anti(m)
                    h.append(("venta 2", m))
                segunda = None
        elif vendido and segunda is not None and t >= segunda:
            segunda = None
        # ---- 4. Recompra
        if vendido and compra:
            vendido, segunda, tramos = False, None, [(t, 3), (t + 4, 2), (t + 8, 1)]
        if tramos and t >= tramos[0][0]:
            m = c.anti() / tramos.pop(0)[1]
            fin_hoy = not tramos
            if fin_hoy:                                      # todo está ya en la indexación
                paso = {"dir": "sube", "base": 0.0, "van": 6, "pend": 0.0}
            if m >= MINIMO:
                c.anti_a_index(m)
                h.append(("recompra", m))
        # ---- 8. Chollazo
        if e < 2.0:
            g_bajo2 = True
        if g_segunda is not None and t >= g_segunda:
            if e > 2.5 and compra and c.x["gamma"] >= MINIMO:
                m = c.x["gamma"]
                c.x["gamma"] = 0.0
                c.x["index"] += m * (1 - COSTE)
                h.append(("chollazo 2", m))
                le_falta = True
            g_segunda = None
        elif g_segunda is None and e > 2.5 and p >= 50 and g_bajo2:
            m = c.x["gamma"] / 2
            if m >= MINIMO:                                  # si no llega al mínimo, se deja para la segunda mitad
                c.x["gamma"] -= m
                c.x["index"] += m * (1 - COSTE)
                h.append(("chollazo", m))
                le_falta = True
            g_bajo2, g_segunda, recupera = False, t + 4, None
            if paso and paso["dir"] == "baja":              # ha entrado dinero en la indexación: la próxima salida empieza de cero
                paso = None
        # ---- primer viernes de mes
        if v.weekday() == 4 and (v.day - 1) // 7 == fase:
            cuenta = not aviso and not vendido and not tramos and not fin_hoy
            entra = cuenta and e > 2.5
            # 5. Aportación
            if v.month in (3, 10):
                if not adelantada:
                    if entra:
                        c.x["index"] += APORTE * (1 - COSTE)
                    else:
                        c.al_bloque_menor(APORTE)
                    flujos.append((v, APORTE))
                    h.append(("aportación a la indexación" if entra else "aportación a ANTIFRÁGIL", APORTE))
                adelantada = False
            elif entra and compra and not adelantada:
                c.x["index"] += APORTE * (1 - COSTE)
                adelantada = True
                flujos.append((v, APORTE))
                h.append(("adelanto", APORTE))
            # 2. Paso de cada mes. Un paso completo se cierra cuando el ECY sale de su tramo; uno a medias se pausa
            if paso and paso["van"] == 6 and not (e > 2.5 if paso["dir"] == "sube" else e < muy):
                paso = None
            if cuenta and e > 2.5:
                recupera = None
                if paso is None or paso["dir"] == "baja":
                    paso = {"dir": "sube", "base": c.anti(), "van": 0, "pend": 0.0}
                m = sexto(paso, c.anti())
                if m:
                    c.anti_a_index(m)
                    h.append(("sexto a la indexación", m))
            elif cuenta and e < muy and not compra:         # 9. con señal de compra no se vende indexación
                if paso is None or paso["dir"] == "sube":
                    paso = {"dir": "baja", "base": c.x["index"], "van": 0, "pend": 0.0}
                m = sexto(paso, c.x["index"])
                if m:
                    a_anti(m)
                    h.append(("sexto a ANTIFRÁGIL", m))
            # 8. Recuperar Gamma Global
            falta = max(0.0, 0.05 * c.total() - c.x["gamma"])
            if le_falta and g_segunda is None and cuenta and e < 2.0 and not compra:                  # los meses cuentan aunque no haya de dónde sacarlo
                if recupera is None:
                    recupera = {"dir": "gamma", "base": falta, "van": 0, "pend": 0.0}
                m = min(sexto(recupera, falta), c.x["index"])
                if m >= MINIMO:
                    c.x["index"] -= m
                    c.x["gamma"] += m * (1 - COSTE)
                    h.append(("recupera Gamma", m))
                if recupera["van"] == 6:
                    le_falta, recupera = False, None
            # 8. Tope de Tercio
            if c.x["tercio"] >= 0.20 * c.total():
                m = c.x["tercio"] - 0.15 * c.total()
                if m >= MINIMO:
                    c.x["tercio"] -= m
                    if entra:
                        c.x["index"] += m * (1 - COSTE)
                    else:
                        c.entra_en_anti(m * (1 - COSTE))
                    h.append(("tope de Tercio", m))
        hechos.append(h)
        serie.append(c.total())
        if dentro:
            dentro(t, c, h)
    return {"cartera": c, "hechos": hechos, "serie": serie, "flujos": flujos}


def resultado(viernes, r):
    """% anual sin contar las aportaciones, peor caída y número de movimientos."""
    ap = {}
    for d, a in r["flujos"][1:]:
        ap[d] = ap.get(d, 0.0) + a
    ix, pico, peor, previo = 1.0, 1.0, 0.0, None
    for v, valor in zip(viernes, r["serie"]):
        if previo is not None:
            ix *= (valor - ap.get(v, 0.0)) / previo
        previo = valor
        pico = max(pico, ix)
        peor = min(peor, ix / pico - 1)
    anios = (viernes[-1] - viernes[0]).days / 365.25
    mov = sum(1 for h in r["hechos"] for q, _ in h if not q.startswith(("aportación", "adelanto")))
    return {"final": r["serie"][-1], "aportado": sum(a for _, a in r["flujos"]), "anual": 100 * (ix ** (1 / anios) - 1), "caida": 100 * peor, "mov": mov}


def sencilla(viernes, ecy, sahm, bajo, rend, capital=10000.0, muy=1.5, fase=0, volver="media", dentro=None):
    """Versión SENCILLA (claude/revision-operativa-22-12-2026.md, apartado 4): un día al mes y tres datos. volver: «media» (S&P 500 sobre su media)
    o «media y no muy cara» (además, ECY de 1,5 o más)."""
    c = Cartera(capital)
    fuera, paso = False, None
    hechos, serie, flujos = [], [], [(viernes[0], capital)]
    for t, v in enumerate(viernes):
        if t:
            c.crece(rend[t])
        h = []
        if (v.day - 1) // 7 == fase:
            e, aviso, vuelve = ecy[t], bool(sahm[t]) and bool(bajo[t]), False
            if aviso and not fuera and c.x["index"] >= MINIMO:
                m = c.x["index"]; c.index_a_anti(m, False); h.append(("venta", m)); fuera, paso = True, None
            elif fuera and not bajo[t] and (volver == "media" or e >= 1.5):
                m = c.anti(); c.anti_a_index(m); h.append(("recompra", m)); fuera, vuelve = False, True
                paso = {"dir": "sube", "base": 0.0, "van": 6, "pend": 0.0}
            cuenta = not aviso and not fuera
            entra = cuenta and e > 2.5
            if v.month in (3, 10):
                if entra: c.x["index"] += APORTE * (1 - COSTE)
                else: c.al_bloque_menor(APORTE)
                flujos.append((v, APORTE)); h.append(("aportación", APORTE))
            if paso and paso["van"] == 6 and not (e > 2.5 if paso["dir"] == "sube" else e < muy): paso = None
            d = "sube" if e > 2.5 else "baja" if e < muy else None
            if cuenta and not vuelve and d:
                hay = c.anti() if d == "sube" else c.x["index"]
                if paso is None or paso["dir"] != d: paso = {"dir": d, "base": hay, "van": 0, "pend": 0.0}
                paso["van"] = min(6, paso["van"] + 1)
                if paso["base"] < 1: paso["base"] = hay
                paso["pend"] += paso["base"] / 6
                m = hay if paso["van"] == 6 else min(paso["pend"], hay)
                if m >= MINIMO:
                    paso["pend"] = 0.0
                    if d == "sube": c.anti_a_index(m); h.append(("sexto a la indexación", m))
                    else: c.index_a_anti(m, False); h.append(("sexto a ANTIFRÁGIL", m))
            if c.x["tercio"] >= 0.20 * c.total():
                m = c.x["tercio"] - 0.15 * c.total()
                if m >= MINIMO:
                    c.x["tercio"] -= m
                    if entra: c.x["index"] += m * (1 - COSTE)
                    else: c.entra_en_anti(m * (1 - COSTE))
                    h.append(("tope de Tercio", m))
        hechos.append(h); serie.append(c.total())
        if dentro: dentro(t, c, h)
    return {"cartera": c, "hechos": hechos, "serie": serie, "flujos": flujos}
