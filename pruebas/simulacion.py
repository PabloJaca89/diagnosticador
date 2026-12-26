"""SIMULACIÓN DE REFERENCIA: las reglas de la estrategia aplicadas a una cartera con dinero, semana a semana.

Está escrita a partir de las INSTRUCCIONES, sin usar reglas.py: es la vara con la que se mide la web. De aquí sale la tabla «Qué habría pasado» y con
ella se comparan las órdenes de la web (prueba_ordenes.py). Si cambia una regla hay que cambiarla en los dos sitios, y solo coinciden si los dos dicen
lo mismo.
"""
import datetime as dt
from collections import namedtuple

# Lo que se sabe cada viernes: ECY, CAPE, las tres alarmas (¿encendida?), ¿S&P 500 por debajo de su media de 40 semanas?, la fase («normal», «correccion», «superada», «bajista» o «suelo») y ¿da la Fed su señal?
Dia = namedtuple("Dia", "ecy cape paro inflacion curva bajo fase fed")
BLOQUES = ("ga", "tendencia", "neutral", "oro")          # los 4 de ANTIFRÁGIL, al 25 %
MINIMO, APORTE, COSTE = 1001.0, 1000.0, 0.001


def primer_viernes_de(anio, mes):
    d = dt.date(anio, mes, 1)
    return d + dt.timedelta(days=(4 - d.weekday()) % 7)


def primer_viernes(d):
    return d.weekday() == 4 and d.day <= 7


def dolar(cierres, umbral=0.05):
    """Punto 9: [(mes, estado)] del dólar desde que hay 10 años. cierres: {(año, mes): último cierre del DXY}. Caro, un 5 % o más sobre la media de sus 120 cierres; barato, un 5 % o más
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

    # ---- punto 8: reparto dentro de ANTIFRÁGIL. Si dos bloques pesan lo mismo (vacíos, después de una compra fuerte), el orden de siempre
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


def nivel(ecy, cape, curva):
    """Punto 2: cómo de cara está la bolsa. curva: ¿se ha invertido la curva de tipos en los 12 últimos meses?"""
    if ecy < 1.5:
        return "burbuja" if cape >= 30 or curva else "muy cara"
    if cape >= 35:
        return "muy cara"
    if cape >= 30:
        return "cara"
    return "muy barata" if ecy > 5 else "barata" if ecy > 2.5 else "intermedia"


def alarmas(d):
    """Cuántas de las tres están encendidas: paro, inflación y curva de tipos."""
    return int(d.paro) + int(d.inflacion) + int(d.curva)


def fases(cierres, alarma, recupera=None):
    """«Qué es cada cosa»: la fase de cada semana: «normal» (a menos de un 10 % del máximo), «correccion», «superada», «bajista», «suelo» o «confirmado» (suelo por las dos señales). cierres: los semanales; alarma: cuántas de las tres había encendidas cada semana.
    recupera: si esa semana hay hundimiento, la semana (número) del último día de recuperación que cuenta; si no, None."""
    recupera = recupera or [None] * len(cierres)
    sale, fase = [], "normal"
    cuenta, caida, techo = [], [], None         # cierres desde el último suelo; desde que empezó la tendencia bajista; y el máximo de antes de ella
    senales = set()                             # las que se han dado desde el cierre más bajo: la subida del 15 % («sube») y el panel
    corr = []                                   # cierres desde el máximo de antes de la corrección
    for t, (c, a, r) in enumerate(zip(cierres, alarma, recupera)):
        cuenta.append(c)
        if fase in ("bajista", "suelo"):
            caida.append(c)
            bajo = caida.index(min(caida))                                  # el cierre más bajo, y cuántas semanas hace
            hace = len(caida) - 1 - bajo
            if hace == 0 and c < min(caida[:-1]):                           # cierra por debajo del mínimo: si había suelo, era falso, y las dos señales empiezan de cero
                fase, senales = "bajista", set()
            if round(c / caida[bajo] - 1, 9) >= 0.15:                       # ha subido un 15 %
                senales.add("sube")
            if r is not None and r > t - hace and a <= 1 and t >= 39 and c > sum(cierres[t - 39:t + 1]) / 40:       # lo confirma el panel
                senales.add("panel")
            if fase == "bajista" and senales:
                fase, cuenta = "suelo", caida[bajo:]
            if fase == "suelo" and (c >= techo or hace >= 52):              # ha recuperado el máximo, o han pasado 12 meses desde el mínimo
                fase = "normal"
        baja = round(1 - c / max(cuenta), 9)
        if fase != "bajista" and (baja >= 0.20 or baja >= 0.15 and a):
            fase, techo, caida, senales = "bajista", max(cuenta), [c], set()
        if fase in ("bajista", "suelo"):
            sale.append("confirmado" if fase == "suelo" and len(senales) == 2 else fase)
            continue
        # sin tendencia bajista: ¿hay una corrección?
        if fase != "normal":
            corr.append(c)
            if c >= corr[0]:                                                # ha recuperado el máximo
                fase = "normal"
            elif c < min(corr[:-1]):                                        # cierra por debajo del mínimo de la corrección
                fase = "correccion"
        if fase == "normal" and baja >= 0.10:                               # empieza una corrección
            fase, corr = "correccion", cuenta[len(cuenta) - 1 - cuenta[::-1].index(max(cuenta)):]
        if fase == "correccion" and round(c - (corr[0] + min(corr)) / 2, 9) >= 0:                    # ha recuperado la mitad
            fase = "superada"
        sale.append(fase)
    return sale


def hay_suelo(d):
    return d.fase in ("suelo", "confirmado")


def peligro(d):
    """Punto 3: la bolsa bajo su media de 40 semanas y las alarmas que hacen falta: una con la bolsa cara, muy cara o en burbuja; dos con la intermedia, o con la barata sin suelo;
    con la barata y con suelo, o con la muy barata, nunca."""
    n = nivel(d.ecy, d.cape, d.curva)
    if n == "muy barata" or n == "barata" and hay_suelo(d):
        return False
    return bool(d.bajo) and alarmas(d) >= (2 if n in ("intermedia", "barata") else 1)


def puede_comprar(d, barata, compras):
    """Punto 6, con la bolsa ya abaratada: ¿toca comprar este mes? compras: por dónde va (0, sin empezar; 1, va un tercio; 2, falta una sola orden; 3, hecha)."""
    if hay_suelo(d):
        return True
    if d.fase == "bajista":                                 # con tendencia bajista, solo el primer tercio
        return barata and compras == 0 and (alarmas(d) == 0 or bool(d.fed))
    if compras >= 3:
        return False
    return alarmas(d) == 0 or compras in (1, 2)             # sin alarmas no hay nada que esperar; y la compra empezada se termina


def se_ha_abaratado(dias, antes=False):
    """¿Ha estado barata algún primer viernes desde la última vez que estuvo muy cara o en burbuja? dias: [(viernes, Dia)]."""
    for v, d in dias:
        if primer_viernes(v):
            n = nivel(d.ecy, d.cape, d.curva)
            antes = True if n in ("barata", "muy barata") else False if n in ("muy cara", "burbuja") else antes
    return antes


def simular(viernes, dias, rend, capital=10000.0, indexacion=0.0, dentro=None, *, abaratada=False, fondo=None, pias=0.0, mensual=0.0):
    """viernes: fechas; dias: lo que se sabe cada viernes (Dia); rend[k]: rentabilidades de cada pieza por fecha (dict pieza -> valor). dentro(t, cartera, hecho): para mirar cada semana.
    abaratada: antes de empezar, ¿había estado barata desde la última vez muy cara o en burbuja?
    fondo: «caro» o «barato» cada viernes (punto 9); entonces la indexación son dos fondos: rend trae «index» (S&P 500) y «acwi», lo que entra va al que toca, lo que sale se toma de los
    dos en proporción y nada se cambia de uno a otro. Las órdenes no dependen de ello. Sin fondo, todo es el mismo.
    pias: parte del capital que está en el PIAS; mensual: su aportación fija, que entra siempre (el primer viernes de cada mes, antes de mirar nada)."""
    c = Cartera(capital, indexacion, pias)
    ventas = sextos = bajadas = 0                           # órdenes dadas: de peligro (2), de burbuja (6) y de bolsa muy cara (4)
    compras = 0                                             # por dónde va la compra: con 1 se ha pasado un tercio; con 2, queda lo de una sola orden; con 3, todo
    todo_dentro = False                                     # ¿se han dado todas las órdenes de compra sin ninguna venta después?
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
        if primer_viernes(v):                               # 1. Un solo día al mes, y solo lo primero que se cumpla
            d = dias[t]
            n = nivel(d.ecy, d.cape, d.curva)
            barata = n in ("barata", "muy barata")
            if barata:
                abaratada, bajadas = True, 0
            elif n in ("muy cara", "burbuja"):
                abaratada = False
            que = None
            if peligro(d):                                  # 3. Peligro: dos ventas. La compra y la salida de la burbuja, si estaban a medias, empezarán de cero
                que, compras, sextos, todo_dentro = "peligro", 0, 0, False
                ventas += 1
            elif n == "burbuja":                            # 4. Burbuja: seis meses. Si se interrumpe, después sigue por donde iba
                que, ventas, compras, bajadas, todo_dentro = "burbuja", 0, 0, 0, False
                sextos += 1
            elif n == "muy cara":                           # 5. Muy cara: cuatro meses hasta un tercio. Si ya se ha vendido por peligro, nada
                compras, todo_dentro = 0, False
                if not ventas:
                    que = "muy cara"
                    bajadas += 1
            elif abaratada and puede_comprar(d, barata, compras):                           # 6. Compra
                que, ventas, sextos = "compra", 0, 0
                compras += 2 if d.fase == "confirmado" and compras < 2 else 1       # con las dos señales, en 2 meses: la mitad y el resto; o el resto, si ya iba un tercio
                todo_dentro = todo_dentro or compras >= 3
            elif compras >= 3 and d.fase == "bajista":      # la compra está terminada y hay otra tendencia bajista: la próxima será otra
                compras = 0
            # ---- 7. Aportación
            if v.month in (3, 10):
                if que == "compra" or barata and que is None and todo_dentro:
                    c.x["index"] += APORTE * (1 - COSTE)
                    h.append(("aportación a la indexación", APORTE))
                else:
                    c.al_bloque_menor(APORTE)
                    h.append(("aportación a ANTIFRÁGIL", APORTE))
                flujos.append((v, APORTE))
            fondos, hay, mueve = c.x["index"], c.indexacion(), c.indexacion() + c.anti()
            if que == "peligro" and ventas <= 2 and hay >= MINIMO:
                m = min(fondos, mueve / 2)
                if ventas == 2 or hay <= mueve / 2:
                    h.append(("peligro", c.toda_a_anti()))                     # el PIAS sale entero, con lo último
                elif m >= MINIMO:
                    c.index_a_anti(m)
                    h.append(("peligro", m))
            elif que == "burbuja":
                m = hay if sextos >= 6 else fondos / (7 - sextos)
                if m >= MINIMO:
                    c.toda_a_anti() if sextos >= 6 else c.index_a_anti(m)
                    h.append(("burbuja", m))
            elif que == "muy cara" and bajadas <= 4:
                m = min(fondos, (hay - mueve / 3) / (5 - bajadas))
                if m >= MINIMO:
                    c.index_a_anti(m)
                    h.append(("muy cara", m))
            elif que == "compra":
                m = c.anti() / max(1, 4 - compras)
                if m >= MINIMO:
                    c.anti_a_index(m)
                    h.append(("compra", m))
            # ---- 10. Tope de Tercio
            if c.x["tercio"] >= 0.20 * c.total():
                m = c.x["tercio"] - 0.15 * c.total()
                if m >= MINIMO:
                    c.x["tercio"] -= m
                    if que == "compra":
                        c.x["index"] += m * (1 - COSTE)
                    else:
                        c.entra_en_anti(m * (1 - COSTE))
                    h.append(("tope de Tercio", m))
        if fondo and c.x["index"] > antes:                  # 9. Solo el dinero que entra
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
