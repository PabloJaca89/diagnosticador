"""SIMULACIÓN DE REFERENCIA: las reglas de la estrategia aplicadas a una cartera con dinero, semana a semana.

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


def dolar(cierres, umbral=0.05):
    """Punto 7: [(mes, estado)] del dólar desde que hay 10 años. cierres: {(año, mes): último cierre del DXY}. Caro, un 5 % o más sobre la media de sus 120 cierres; barato, un 5 % o más
    por debajo; entre medias, como estaba."""
    m, estado, sale = sorted(cierres), None, []
    for k in range(119, len(m)):
        x = cierres[m[k]] / (sum(cierres[q] for q in m[k - 119:k + 1]) / 120) - 1
        estado = "caro" if x >= umbral else "barato" if x <= -umbral else estado or ("caro" if x > 0 else "barato")
        sale.append((m[k], estado))
    return sale


class Cartera:
    """Los fondos de indexación, el PIAS (también es indexación), Tercio, Gamma Global y los 4 bloques de ANTIFRÁGIL."""
    def __init__(self, capital, indexacion=0.0, pias=0.0):
        self.x = {"index": capital * indexacion, "pias": capital * pias, "tercio": capital * 0.15, "gamma": capital * 0.05}
        resto = capital * (0.80 - indexacion - pias)
        for b in BLOQUES:
            self.x[b] = resto / 4

    def anti(self):
        return sum(self.x[b] for b in BLOQUES)

    def total(self):
        return sum(self.x.values())

    def crece(self, r):
        for k in self.x:
            self.x[k] *= 1 + (r.get("pias", r["index"]) if k == "pias" else r[k])        # sin datos del PIAS: como los fondos

    # ---- punto 6: reparto dentro de ANTIFRÁGIL. Si dos bloques pesan lo mismo (vacíos, después de una compra fuerte), el orden de siempre
    def _de_menos_a_mas(self):
        return sorted(BLOQUES, key=lambda z: (round(self.x[z], 4), BLOQUES.index(z)))

    def entra_en_anti(self, dinero):
        meta = (self.anti() + dinero) / 4
        for b in self._de_menos_a_mas():
            m = min(max(0.0, meta - self.x[b]), dinero)
            self.x[b] += m
            dinero -= m
        for b in BLOQUES:
            self.x[b] += dinero / 4

    def sale_de_anti(self, dinero):
        dinero = min(dinero, self.anti())
        meta, falta = (self.anti() - dinero) / 4, dinero
        for b in sorted(BLOQUES, key=lambda z: (-round(self.x[z], 4), BLOQUES.index(z))):
            m = min(max(0.0, self.x[b] - meta), falta)
            self.x[b] -= m
            falta -= m
        a = self.anti()
        if falta > 1e-9 and a > 0:
            for b in BLOQUES:
                self.x[b] -= self.x[b] * falta / a
        return dinero

    def al_bloque_menor(self, dinero):
        self.x[self._de_menos_a_mas()[0]] += dinero

    # ---- movimientos entre bloques
    def anti_a_index(self, dinero):
        self.x["index"] += self.sale_de_anti(dinero) * (1 - COSTE)

    def index_a_anti(self, dinero):
        self.x["index"] -= dinero
        self.entra_en_anti(dinero * (1 - COSTE))

    def indexacion(self):
        return self.x["index"] + self.x["pias"]

    def toda_a_anti(self):
        """Lo que queda en los fondos y, con ello, el PIAS entero."""
        m = self.indexacion()
        self.x["index"] = self.x["pias"] = 0.0
        self.entra_en_anti(m * (1 - COSTE))
        return m


def simular(viernes, ecy, puntos, aviso0, rend, capital=10000.0, indexacion=0.0, dentro=None, *, sobre, fondo=None, pias=0.0, mensual=0.0):
    """viernes: fechas; ecy, puntos, aviso0 (Sahm ≥ 0,5, o la inflación interanual 2,5 puntos más alta que 6 meses antes y por encima del 3 %, y S&P 500 bajo su media, sin mirar la puntuación) y sobre (S&P 500 por encima de su media de 40 semanas): lo de cada
    viernes; rend[k]: rentabilidades de cada pieza por fecha (dict pieza -> valor). dentro(t, cartera, hecho): para mirar cada semana.
    fondo: «caro» o «barato» cada viernes (punto 7); entonces la indexación son dos fondos: rend trae «index» (S&P 500) y «acwi», lo que entra va al que toca, lo que sale se toma de los
    dos en proporción y nada se cambia de uno a otro. Las órdenes no dependen de ello. Sin fondo, todo es el mismo.
    pias: parte del capital que está en el PIAS; mensual: su aportación fija, que entra siempre (el primer viernes de cada mes, antes de mirar nada)."""
    c = Cartera(capital, indexacion, pias)
    veces = 0                                               # partes vendidas por el aviso (0: no hay nada por volver; 1: la mitad; 2: todo)
    fuera = 0.0                                             # lo vendido por el aviso que aún no ha vuelto
    meses_vuelta = 0
    tramos, comprada = 0, False                             # compra fuerte: tramos hechos (0: no hay ninguna empezada) y si ya se ha hecho entera con esta misma señal
    paso = None                                             # punto 2: {"dir", "base", "van", "pend"}
    hechos, serie, flujos = [], [], [(viernes[0], capital)]
    acwi = 0.0                                              # la parte de la indexación que está en el ACWI

    for t, v in enumerate(viernes):
        if t:
            r, i = rend[t], c.x["index"]
            if fondo and i > 0:
                r = {**r, "index": ((i - acwi) * r["index"] + acwi * r["acwi"]) / i}
                acwi *= 1 + rend[t]["acwi"]
            c.crece(r)
        antes = c.x["index"]
        if mensual and primer_viernes(v):
            c.x["pias"] += mensual
            flujos.append((v, mensual))
        h = []                                              # lo que se hace hoy: (qué, importe)
        if primer_viernes(v):                               # 1. Un solo día al mes
            e, compra = ecy[t], puntos[t] >= 40
            aviso = bool(aviso0[t]) and not compra
            senal = compra and e >= 1.5                     # 4. señal de compra y bolsa que no está muy cara
            comprada = comprada and compra                  # al apagarse la señal, la próxima vez es otra compra
            volviendo = tramo = False
            if tramos and not aviso and e < 1.5:            # con bolsa muy cara la compra empezada se termina y manda el ECY
                tramos = 0
            if aviso:
                # ---- 3. Venta: la mitad y, el segundo mes con aviso, el resto
                tramos = 0                                  # corta la compra fuerte empezada
                if meses_vuelta:                            # corta la vuelta: se empieza desde el principio
                    veces, fuera, meses_vuelta = 0, 0.0, 0
                if veces < 2 and c.indexacion() >= MINIMO:
                    if veces == 0 and c.x["index"] / 2 >= MINIMO:                  # la mitad de los fondos; el PIAS, con el resto
                        m = c.x["index"] / 2
                        c.index_a_anti(m)
                    else:
                        m = c.toda_a_anti()
                    h.append(("venta", m))
                    veces, fuera, paso = veces + 1, fuera + m, None
                elif veces == 1:
                    veces = 2                               # no quedaba nada que vender
            elif tramos or senal and not comprada:
                # ---- 4. Compra fuerte, en 3 meses. No queda venta por volver ni paso empezado. Para seguir, 40 puntos o S&P 500 sobre su media; si no, se espera
                veces, fuera, meses_vuelta, paso = 0, 0.0, 0, None
                if compra or sobre[t]:
                    tramo = True
                    m = c.anti() / (3 - tramos)
                    if m >= MINIMO:
                        c.anti_a_index(m)
                        h.append(("compra fuerte", m))
                    tramos += 1
                    if tramos == 3:
                        tramos, comprada = 0, compra
                        paso = {"dir": "sube", "base": 0.0, "van": 6, "pend": 0.0} if e > 2.5 else None       # todo está ya en la indexación
            elif veces:
                # ---- 4. Vuelta
                if e < 1.5:
                    veces, fuera, meses_vuelta = 0, 0.0, 0  # con bolsa muy cara no se vuelve
                elif sobre[t]:
                    volviendo = True
                    todo = c.anti() if e > 2.5 else min(fuera, c.anti())
                    m = todo / (3 - meses_vuelta)
                    if m >= MINIMO:
                        c.anti_a_index(m)
                        h.append(("vuelta", m))
                        fuera = max(0.0, fuera - m)
                    meses_vuelta += 1
                    if meses_vuelta == 3:
                        veces, fuera, meses_vuelta = 0, 0.0, 0
                        paso = {"dir": "sube", "base": 0.0, "van": 6, "pend": 0.0} if e > 2.5 else None       # todo está ya en la indexación
            cuenta = not aviso and not tramos and not tramo and not veces and not volviendo      # el ECY cuenta
            entra = tramo or senal or e > 2.5 and (cuenta or volviendo)
            # ---- 5. Aportación
            if v.month in (3, 10):
                if entra:
                    c.x["index"] += APORTE * (1 - COSTE)
                else:
                    c.al_bloque_menor(APORTE)
                flujos.append((v, APORTE))
                h.append(("aportación a la indexación" if entra else "aportación a ANTIFRÁGIL", APORTE))
            # ---- 2. Paso de cada mes. Uno completo se cierra cuando el ECY sale de su tramo; uno a medias se pausa
            if cuenta and paso and paso["van"] == 6 and not (e > 2.5 if paso["dir"] == "sube" else e < 1.5):
                paso = None
            d = "sube" if e > 2.5 else "baja" if e < 1.5 and not compra else None    # 9. con señal de compra no se vende indexación
            if cuenta and d:
                hay = c.anti() if d == "sube" else c.x["index"]
                if paso is None or paso["dir"] != d:
                    paso = {"dir": d, "base": hay, "van": 0, "pend": 0.0}
                paso["van"] = min(6, paso["van"] + 1)
                if paso["base"] < 1:                        # si al empezar no había nada, de lo primero que haya
                    paso["base"] = hay
                paso["pend"] += paso["base"] / 6
                if paso["van"] == 6:
                    m = hay if d == "sube" else c.indexacion()             # con el último 1/6, el PIAS entero
                else:
                    m = min(paso["pend"], hay)
                if m >= MINIMO:                             # si no llega, se acumula
                    paso["pend"] = 0.0
                    if d == "sube":
                        c.anti_a_index(m)
                        h.append(("sexto a la indexación", m))
                    else:
                        c.toda_a_anti() if paso["van"] == 6 else c.index_a_anti(m)
                        h.append(("sexto a ANTIFRÁGIL", m))
            # ---- 8. Tope de Tercio
            if c.x["tercio"] >= 0.20 * c.total():
                m = c.x["tercio"] - 0.15 * c.total()
                if m >= MINIMO:
                    c.x["tercio"] -= m
                    if entra:
                        c.x["index"] += m * (1 - COSTE)
                    else:
                        c.entra_en_anti(m * (1 - COSTE))
                    h.append(("tope de Tercio", m))
        if fondo and c.x["index"] > antes:                  # 7. solo el dinero que entra
            acwi += c.x["index"] - antes if fondo[t] == "caro" else 0.0
        elif fondo and antes > 0:
            acwi *= c.x["index"] / antes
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
    mov = sum(1 for h in r["hechos"] for q, _ in h if not q.startswith("aportación"))
    return {"final": r["serie"][-1], "aportado": sum(a for _, a in r["flujos"]), "anual": 100 * (ix ** (1 / anios) - 1), "caida": 100 * peor, "mov": mov}
