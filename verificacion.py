"""SEGUNDO CÁLCULO de todo lo que decide (22-12-2026; con el plan nuevo, 25-12-2026).

Vuelve a calcular, por otro camino y sin usar ninguna función del programa principal, el ECY, el CAPE, las tres alarmas (paro, inflación y curva de tipos), la media de 40 semanas, si hay tendencia bajista o suelo,
la señal de la Fed, cómo de cara está la bolsa, el peligro y la regla del dólar; y también las diez señales del panel y la puntuación. Está escrito a partir de las definiciones de la web, con listas y sumas, para que un error de un cálculo no esté también en el otro.
Si los dos no coinciden, el programa principal no da por buena esa señal: «NO SE PUEDE DECIDIR HOY». Lo comprueban pruebas/.
"""
import datetime as dt

SALIDAS, ESTRES, CERCA, CREDITO, LIQUIDEZ, CAPITULACION, CONTANGO, TENDENCIA, HUNDIMIENTO, RECUPERACION = (
    "Salidas de fondos (Fed)", "Estrés de crédito extremo", "Precio cerca de su media de 200 semanas", "Crédito girando a la baja desde un pico", "Liquidez",
    "Capitulación a largo", "VIX vuelve a contango", "Tendencia (S&P 500 sobre su media de 40 semanas)", "Hundimiento de la bolsa", "Recuperación tras el hundimiento")
MEMORIA = 13            # semanas que se mantiene una señal «reciente»
DESDE = dt.date(1993, 1, 1)            # desde cuándo cuentan los percentiles de la capitulación a largo: con ellos se comprobaron los puntos
# Un dato fuera de lo que ha pasado alguna vez no decide: es más fácil que sea un error de la fuente. (mínimo, máximo, mayor salto entre dos datos seguidos,
# ¿el salto en %?). Con todos los datos de 1993 a 2026 no salta ni una vez (sonda/op_senales.py).
CREIBLE = {"S&P 500": (20, 1e5, 25, True), "VIX": (5, 120, 400, True), "VIX a 3 meses": (5, 120, 400, True), "ECY": (-3, 15, 2, False), "bono a 10 años (Shiller)": (0.2, 17, 2, False), "IPC (Shiller)": (15, 5000, 2.5, True), "curva de tipos (T10Y3M)": (-5, 7, 1.5, False), "regla de Sahm": (-2, 15, 6, False), "IPC": (15, 5000, 2.5, True),
           "crédito (BAA10Y)": (0.5, 10, 1.5, False), "balance de la Fed": (4e5, 3e7, 40, True), "condiciones financieras (NFCI)": (-2, 8, 2.5, False), "dólar (DXY)": (60, 180, 12, True),
           "amplitud (empresas sobre su media de 50 sesiones)": (0.1, 100, 45, False)}


def _lista(serie):
    """[(día, valor)] ordenada y sin huecos, de una serie con fechas."""
    if serie is None:
        return []
    out = [(d.date() if hasattr(d, "date") else d, float(x)) for d, x in serie.items() if x is not None and float(x) == float(x)]
    return sorted(out)


def _viernes_de(d):
    """El viernes que cierra la semana de ese día (sábado y domingo cuentan para el viernes siguiente)."""
    return d + dt.timedelta(days=(4 - d.weekday()) % 7)


def por_semanas(serie, viernes):
    """[(viernes, último valor de esa semana)] hasta el viernes indicado, incluido."""
    sem = {}
    for d, x in _lista(serie):
        sem[_viernes_de(d)] = x
    return sorted((v, x) for v, x in sem.items() if v <= viernes)


def dudoso(que, xs, cuantos=60):
    """Por qué no es creíble alguno de los últimos valores de esa lista, o None."""
    lo, hi, salto, en_pct = CREIBLE[que]
    xs = xs[-cuantos:]
    for a, b in zip([None] + xs[:-1], xs):
        if not lo <= b <= hi:
            return f"{que}: valor imposible ({b:.6g})"
        if a is not None and abs(b - a) * (100 / abs(a) if en_pct and a else 1) > salto:
            return f"{que}: salto imposible (de {a:.6g} a {b:.6g})"
    return None


def _media(xs):
    return sum(xs) / len(xs)


def _parte_por_debajo(xs, x):
    """% de los valores iguales o menores que x."""
    return 100.0 * sum(1 for y in xs if y <= x) / len(xs)


def salidas_de_fondos(etf, fondos, ipc):
    """¿Salió en el último trimestre más dinero que el umbral? 20 mil M$ de diciembre de 2018 actualizados con el IPC medio de cada trimestre."""
    a, b = dict(_lista(etf)), dict(_lista(fondos))
    if not a or not b:
        return None
    tri = lambda d: (d.year, (d.month - 1) // 3)
    flujo = {}
    for s in (a, b):
        for d, x in s.items():
            flujo[tri(d)] = flujo.get(tri(d), 0.0) + x / 4000.0        # millones al año -> miles de millones en el trimestre
    precios = {}
    for d, x in _lista(ipc):
        precios.setdefault(tri(d), []).append(x)
    base = precios.get((2018, 3))
    ult = max(flujo)
    con_ipc = [q for q in precios if q <= ult]
    if not base or not con_ipc:
        return None
    return flujo[ult] <= -20.0 * _media(precios[max(con_ipc)]) / _media(base)


def credito_girando(baa):
    """baa: lista semanal. En alguna de las 13 últimas semanas: pico de medio año un 40 % sobre el mínimo del año anterior a ese pico, ya un 15 % por debajo
    de él y con la media de 4 semanas bajo la de 13."""
    if len(baa) <= 120:
        return None
    for k in range(len(baa) - MEMORIA, len(baa)):
        ventana = baa[max(0, k - 25):k + 1]
        pico = max(ventana)
        j = max(0, k - 25) + ventana.index(pico)
        antes = baa[max(0, j - 52):j]
        if antes and pico >= 1.4 * min(antes) and baa[k] <= 0.85 * pico and _media(baa[k - 3:k + 1]) < _media(baa[k - 12:k + 1]):
            return True
    return False


def vuelve_contango(ratio):
    """ratio: VIX entre VIX a 3 meses, semanal. En alguna de las 13 últimas semanas: dos seguidas por debajo de 0,95 después de haber pasado de 1."""
    if len(ratio) <= 40:
        return None
    for k in range(len(ratio) - MEMORIA, len(ratio)):
        if k >= 15 and ratio[k] < 0.95 and ratio[k - 1] < 0.95 and max(ratio[k - 14:k - 1]) > 1:
            return True
    return False


def _escalon(x):
    """Puntos que da la recuperación con ese % de empresas sobre su media de 50 sesiones."""
    return 15 if x >= 85 else 0


def hundimiento_y_recuperacion(amplitud, aproximados, spy, viernes, desde=None):
    """(¿hundimiento?, (puntos seguros de la recuperación, puntos que podría dar)).
    Hundimiento: en algún cierre de las 26 últimas semanas, a la vez, 20 % o menos de las empresas sobre su media de 50 sesiones y el S&P 500 un 10 % o más por debajo de su cierre más alto
    de las 252 últimas sesiones. Recuperación: en las 8 últimas semanas, y no más de 130 sesiones después del último hundimiento, el % más alto de empresas sobre su media de 50 sesiones.
    amplitud: [(día, %)]; aproximados: los días cuya cifra puede variar 1,5 puntos. Un día sin dato puede ser cualquier cosa.
    desde: si se da, solo cuentan las recuperaciones de después de ese día."""
    px = [(d, x) for d, x in spy if d <= viernes]
    ult = len(px) - 1
    if ult < 0 or (viernes - px[ult][0]).days >= 7 or ult < 251 + 185:
        return None, (None, None)
    am, dias = dict(amplitud), []                           # dias: (posición, antigüedad en días, ¿caída del 10 %?, % mínimo, % máximo)
    for k in range(ult - 185, ult + 1):
        d, x = px[k]
        a = am.get(d)
        m = 1.5 if d in aproximados else 0
        dias.append((k, (viernes - d).days, x <= 0.9 * max(y for _, y in px[k - 251:k + 1]) + 1e-9, 0 if a is None else a - m, 100 if a is None else a + m))
    seguros = [k for k, _, cae, _, hi in dias if cae and hi <= 20]
    posibles = [k for k, _, cae, lo, _ in dias if cae and lo <= 20]
    reciente = {k for k, dd, *_ in dias if dd < 26 * 7}
    hundido = True if reciente & set(seguros) else None if reciente & set(posibles) else False
    # el último hundimiento pudo ser cualquiera de los posibles desde el último seguro; sin ninguno seguro, también pudo no haberlo
    finales = [k for k in posibles if not seguros or k >= seguros[-1]] + ([] if seguros else [None])
    pocos, muchos = [], []
    for h in finales:
        despues = [] if h is None else [z for z in dias if h < z[0] <= h + 130 and z[1] < 8 * 7 and (desde is None or px[z[0]][0] > desde)]
        pocos.append(max([_escalon(z[3]) for z in despues] or [0]))
        muchos.append(max([_escalon(z[4]) for z in despues] or [0]))
    return hundido, (min(pocos), max(muchos))


def puntuar(s, ecy, techo=None):
    """(puntos, puntos que podría haber con los datos que faltan, ¿suelo completo?: sí, no o None) con las señales de la semana. techo: lo más que podría dar la recuperación si no se sabe.
    El ECY da 0 puntos por debajo de 1,5; 10 hasta 2,5; 15 hasta 5; y 50 por encima. Hundimiento, 15; recuperación del 85 %, 15; tendencia o capitulación a largo (una basta), 20.
    Sin las tres cosas (suelo completo), 49 como mucho; 59 si el ECY pasa de 5."""
    r = s.get(RECUPERACION)
    rs = [r] if r is not None else [0, 15 if techo is None else techo]
    vs = [0, 10, 15, 50] if ecy is None else [50] if ecy > 5 else [15] if ecy > 2.5 else [0] if ecy < 1.5 else [10]
    salen, suelos = [], set()
    for v in vs:                                                    # todos los valores que podría tener lo que falta
        for h in {s.get(HUNDIMIENTO)} if s.get(HUNDIMIENTO) is not None else {True, False}:
            for c in {True} if s.get(TENDENCIA) or s.get(CAPITULACION) else {False} if s.get(TENDENCIA) is False and s.get(CAPITULACION) is False else {True, False}:
                for x in rs:
                    if h and c and x == 15:
                        salen.append(v + 50)
                        suelos.add(True)
                    else:
                        salen.append(min(v + x + (15 if h else 0) + (20 if c else 0), 59 if v == 50 else 49))
                        suelos.add(False)
    return min(salen), max(salen), suelos.pop() if len(suelos) == 1 else None


def dolar(serie, hoy_ny):
    """«caro» o «barato»: cierres de mes terminados frente a la media de los últimos 120; solo cambia al pasar el 5 % por el otro lado."""
    meses = {}
    for d, x in _lista(serie):
        if (d.year, d.month) < (hoy_ny.year, hoy_ny.month):
            meses[(d.year, d.month)] = x
    c = [meses[m] for m in sorted(meses)]
    estado = None
    for k in range(119, len(c)):
        dist = c[k] / _media(c[k - 119:k + 1]) - 1
        if estado is None:
            estado = "caro" if dist > 0 else "barato"
        elif dist >= 0.05:
            estado = "caro"
        elif dist <= -0.05:
            estado = "barato"
    return estado


def subida_inflacion(ipc):
    """(puntos que ha subido en 6 meses la inflación interanual, la inflación interanual en %), con los últimos IPC publicados. Un mes que no se publicó (10-2025) se pone a medio camino entre sus vecinos."""
    m = {12 * d.year + d.month: x for d, x in ipc}
    if not m:
        return None, None
    u = max(m)

    def vale(k):
        if k in m:
            return m[k]
        a, b = [q for q in m if q < k], [q for q in m if q > k]
        return m[max(a)] + (m[min(b)] - m[max(a)]) * (k - max(a)) / (min(b) - max(a)) if a and b else None
    q = [vale(u - k) for k in (0, 12, 6, 18)]
    return (None, None) if None in q else (100 * (q[0] / q[1] - q[2] / q[3]), 100 * (q[0] / q[1] - 1))


def cape_del_viernes(ecy, gs10, ipc, spy, viernes):
    """El CAPE del último mes terminado, despejado del ECY publicado (ECY = 100/CAPE - bono + inflación media de 10 años), llevado al precio del viernes."""
    e, g, p = ({(d.year, d.month): x for d, x in s} for s in (ecy, gs10, ipc))
    m = max((k for k in e if k < (viernes.year, viernes.month) and k in g and k in p and (k[0] - 10, k[1]) in p), default=None)
    del_mes = [x for d, x in spy if (d.year, d.month) == m]
    if m is None or not del_mes or (viernes.year - m[0]) * 12 + viernes.month - m[1] > 3:
        return None
    real = g[m] - 100 * ((p[m] / p[(m[0] - 10, m[1])]) ** 0.1 - 1)
    ult = [x for d, x in spy if d <= viernes][-1]
    return 100 / (e[m] + real) * ult / _media(del_mes) if e[m] + real > 0 else None


def curva_por_meses(t10y3m, gs10):
    """{mes: la curva de tipos (bono a 10 años menos letra a 3 meses), media de ese mes, o None si falta el bono}.
    La letra de FRED viene como rentabilidad: se pasa a su tipo al descuento, que es como se comprobó la regla desde 1929."""
    por_mes, g, sale = {}, {(d.year, d.month): x for d, x in gs10}, {}
    for d, x in t10y3m:
        por_mes.setdefault((d.year, d.month), []).append(x)
    for m, xs in por_mes.items():
        bono = g.get(m, g[max(k for k in g if k < m)] if any(k < m for k in g) else None)
        if bono is not None:
            letra = (bono - _media(xs)) / 100
            sale[m] = bono - 100 * (letra / (1 + letra * 91 / 365)) * 360 / 365
    return sale


def curva_mas_baja(por_mes, viernes):
    """Lo más baja que se ha visto la curva de tipos (curva_por_meses) en los 52 últimos viernes, mirando cada uno la del último mes terminado. None si falta alguno."""
    vistos = set()
    for k in range(52):
        d = viernes - dt.timedelta(days=7 * k) + dt.timedelta(days=1)            # el mes que acaba ese mismo viernes ya cuenta
        vistos.add((d.year - (d.month == 1), 12 if d.month == 1 else d.month - 1))
    return min(por_mes[m] for m in vistos) if all(m in por_mes for m in vistos) else None


def alguna(xs):
    """¿Hay alguna que sí? None si las que se saben son todas que no y falta alguna."""
    return True if True in xs else None if None in xs else False


def alarmas_de_entonces(viernes, sahm, ipc, curva):
    """[¿estaba encendida ese viernes la del paro?, ¿la de la inflación?, ¿la de la curva?], con lo que ya se había publicado; None, no se sabe. El paro de un mes, desde el primer viernes del siguiente; los precios, desde el viernes que cae en su día 10 o después
    (nunca han salido antes); la curva, al acabar el mes. curva: lo de curva_por_meses."""
    sig = lambda d: dt.date(d.year + d.month // 12, d.month % 12 + 1, 1)                      # el día 1 del mes siguiente
    p = [x for d, x in sahm if sig(d) + dt.timedelta(days=(4 - sig(d).weekday()) % 7) <= viernes]
    sube, nivel = subida_inflacion([(d, x) for d, x in ipc if sig(d) + dt.timedelta(days=9) <= viernes])
    baja = curva_mas_baja(curva, viernes)
    return [None if not p else p[-1] >= 0.5, None if sube is None else sube >= 2.5 and nivel > 3, None if baja is None else baja < 0]


def correccion(p, desde, k):
    """(«normal», «correccion» o «superada», el cierre más alto que cuenta, el más bajo de la corrección o None) de la última semana, sin tendencia bajista desde la semana k. desde: donde empieza a contar el máximo."""
    techo = max(p[desde:])
    ini = len(p) - 1 - p[::-1].index(techo)                                               # la última semana en que se tocó ese máximo
    k = next((j for j in range(max(ini, k), len(p)) if 100 - 100 * p[j] / techo >= 10 - 1e-7), None)          # el día en que ha caído un 10 %
    if k is None:
        return "normal", techo, None
    while True:
        bajo = min(p[ini:k + 1])                                                          # desde ahí, hasta que recupera la mitad…
        while k < len(p) and p[k] < (techo + bajo) / 2 - 1e-9:
            k += 1
            bajo = min([bajo] + p[k:k + 1])
        if k == len(p):
            return "correccion", techo, bajo
        k = next((j for j in range(k, len(p)) if p[j] < bajo), None)                      # … y mientras no pierda el mínimo
        if k is None:
            return "superada", techo, bajo


def lo_confirma(p, k, m, encendidas, panel):
    """¿Confirma el panel, la semana k, que el cierre de la semana m fue el suelo?: recuperación tras un hundimiento, posterior a m, con el S&P 500 sobre la media de sus 40 últimas semanas y una alarma como mucho."""
    if k < 39 or m >= k or 40 * p[k] <= sum(p[k - 39:k + 1]) or encendidas(k).count(True) > 1:
        return False
    x = panel(k, m)
    return None if x and encendidas(k).count(True) + encendidas(k).count(None) > 1 else x


def fase_de_la_bolsa(p, encendidas, panel=lambda k, m: False):
    """{(fase, el cierre más alto que cuenta, el más bajo de la caída o None)} de la última semana («confirmado»: suelo por las dos señales): más de una si no se sabe algún dato del que depende. p: cierres semanales; encendidas(k): las tres alarmas de esa semana;
    panel(k, m): ¿hay esa semana hundimiento y recuperación de después de la semana m?
    Se va de caída en caída, buscando el día en que empieza cada una, su mínimo, la subida del 15 % o la confirmación del panel que hacen suelo y cómo acaba ese suelo."""
    fin, vistas, salen, cola = len(p) - 1, set(), set(), [("busca", 0, 0, None, None)]
    while cola:
        parte = cola.pop()
        if parte in vistas:
            continue
        vistas.add(parte)
        if parte[0] == "cae":                                       # tendencia bajista desde esa semana: hasta que suba un 15 % desde su mínimo o lo confirme el panel
            _, k, techo = parte
            m, ya = k, False
            while not ya and k < fin:
                k += 1
                m = k if p[k] < p[m] else m
                ya = p[k] >= 1.15 * p[m] - 1e-9 or lo_confirma(p, k, m, encendidas, panel)
                if ya is None:                                      # no se sabe si lo confirma: se siguen los dos caminos
                    cola.append(("busca", m, k, m, techo))
            if ya:
                cola.append(("busca", m, k, m, techo))
            else:
                salen.add(("bajista", techo, p[m]))
            continue
        _, desde, k, suelo, techo = parte                           # sin tendencia bajista, o con el suelo de la última: hasta la próxima caída. El máximo se cuenta desde el suelo
        acaba = fin + 1 if suelo is not None else -1                # la semana en que ese suelo deja de contar: recupera el máximo de antes o pasan 52 semanas
        if suelo is not None:
            acaba = min([j for j in range(k, fin + 1) if p[j] >= techo][:1] + [max(k, suelo + 52)])
        alto = max(p[desde:k + 1])
        while k <= fin:
            alto = max(alto, p[k])
            if suelo is not None and k <= acaba and p[k] < p[suelo]:              # el suelo era falso: es la misma caída
                cola.append(("cae", k, techo))
                break
            cae = 100 - 100 * p[k] / alto
            hay = True if cae >= 20 - 1e-7 else alguna(encendidas(k)) if cae >= 15 - 1e-7 else False
            if hay is not False:
                cola.append(("cae", k, alto))
            if hay:
                break
            k += 1
        else:
            if acaba > fin:                                         # sigue el suelo: ¿lo dan las dos señales?
                sube = max(p[suelo:]) >= 1.15 * p[suelo] - 1e-9
                dos = sube and alguna([lo_confirma(p, j, suelo, encendidas, panel) for j in range(suelo + 1, fin + 1)])
                salen.update((x, techo, p[suelo]) for x in {True: ["confirmado"], False: ["suelo"], None: ["suelo", "confirmado"]}[dos])
            else:
                salen.add(correccion(p, desde, max(acaba, 0)))
    return salen


def crece_el_balance(semanas, viernes):
    """% que ha crecido el balance de la Fed en 4 semanas, con el último dato (de esa semana o de la anterior). semanas: {viernes: balance}."""
    u = max(semanas, default=None)
    if u is None or (viernes - u).days > 7 or u - dt.timedelta(weeks=4) not in semanas:
        return None
    return 100 * (semanas[u] / semanas[u - dt.timedelta(weeks=4)] - 1)


def situacion(d):
    """(cómo de cara está la bolsa, ¿hay peligro?) con lo que se sabe hoy; None, lo que no se puede saber. d: ecy, cape, paro, inflacion, curva, bajo y fase."""
    def tramo(e, c, cu):
        if c >= 35 or e < 1.5:
            return "burbuja" if e < 1.5 and (cu or c >= 30) else "muy cara"
        if c >= 30:
            return "cara"
        return "intermedia" if e <= 2.5 else "barata" if e <= 5 else "muy barata"
    sn = lambda x: [x] if x is not None else [False, True]
    niveles, hay = set(), set()
    for e in ([0, 2, 4, 9] if d["ecy"] is None else [d["ecy"]]):
        for c in ([10, 32, 50] if d["cape"] is None else [d["cape"]]):
            for cu in sn(d["curva"]):
                z = tramo(e, c, cu)
                niveles.add(z)
                for s in ([False, True] if d["fase"] is None else [d["fase"] in ("suelo", "confirmado")]):
                    minimo = {"muy barata": 9, "barata": 9 if s else 2, "intermedia": 2}.get(z, 1)          # 9: no se vende ni con las tres
                    for b in sn(d["bajo"]):
                        for p in sn(d["paro"]):
                            for i in sn(d["inflacion"]):
                                hay.add(b and [p, i, cu].count(True) >= minimo)
    return niveles.pop() if len(niveles) == 1 else None, hay.pop() if len(hay) == 1 else None


def calcular(viernes, spy=None, vix=None, vix3m=None, fred=None, ecy=None, etf=None, fondos=None, dxy=None, hoy_ny=None, amplitud=None, aproximados=(), gs10=None, ipc_shiller=None):
    """Todo con los datos hasta el viernes indicado (el último cerrado). Lo que no se puede calcular sale como None (nunca como «no»).
    spy: S&P 500 (SPY) sin ajustar; ecy, gs10 e ipc_shiller: series mensuales de Shiller (ECY en %, bono a 10 años e IPC); etf y fondos: flujos Z.1 de la Fed; fred: series por su código; amplitud: % de empresas del S&P 500 sobre su media de 50 sesiones,
    y aproximados, los días en que esa cifra es un cálculo propio."""
    viernes = viernes.date() if hasattr(viernes, "date") else viernes
    fred = fred or {}
    r = {"senales": {}, "ecy": None, "sahm": None, "infla": None, "nivel": None, "dist40": None, "dist200": None, "sentimiento": None, "minimo": None, "cape": None, "curva": None, "caida": None, "subida": None, "fed": None, "dolar": None, "dudosos": []}
    s = r["senales"]

    def creible(que, filas, cuantos=60):
        """Los mismos datos, o ninguno si alguno de los últimos no es creíble."""
        por_que = dudoso(que, [x for _, x in filas], cuantos)
        if por_que:
            r["dudosos"].append(por_que)
        return [] if por_que else filas

    sem = creible("S&P 500", por_semanas(spy, viernes))
    px = [x for _, x in sem]
    con_dia = creible("ECY", _lista(ecy))
    e, e93 = [x for _, x in con_dia], [x for d, x in con_dia if d >= DESDE]
    if e:
        r["ecy"] = e[-1]
    sahm, precios = creible("regla de Sahm", _lista(fred.get("SAHMREALTIME"))), creible("IPC", _lista(fred.get("CPIAUCSL")))
    if sahm:
        r["sahm"] = sahm[-1][1]
    r["infla"], r["nivel"] = subida_inflacion(precios)
    # --- precio del S&P 500 y sus medias
    if len(px) > 41:
        r["dist40"] = 100 * (px[-1] / _media(px[-40:]) - 1)
    s[TENDENCIA] = None if r["dist40"] is None else r["dist40"] > 0
    d200 = []
    if len(px) > 210:
        suma = sum(px[:200])
        for k in range(199, len(px)):
            if k > 199:
                suma += px[k] - px[k - 200]
            d200.append(px[k] / (suma / 200) - 1)
        r["dist200"] = 100 * d200[-1]
    s[CERCA] = None if not d200 else min(d200[-MEMORIA:]) <= 0.05
    # --- el CAPE con el precio del viernes, y la curva de tipos. Se miran todos los datos que cuentan: 14 meses de curva y 10 años de IPC
    bono = creible("bono a 10 años (Shiller)", _lista(gs10))
    if px and con_dia:
        r["cape"] = cape_del_viernes(con_dia, bono, creible("IPC (Shiller)", _lista(ipc_shiller), 130), _lista(spy), viernes)
    curva = curva_por_meses(creible("curva de tipos (T10Y3M)", [(d, x) for d, x in _lista(fred.get("T10Y3M")) if d <= viernes], 300), bono)
    r["curva"] = curva_mas_baja(curva, viernes)
    # --- VIX y crédito
    v, v3 = creible("VIX", por_semanas(vix, viernes)), dict(creible("VIX a 3 meses", por_semanas(vix3m, viernes)))
    ratio = [x / v3[d] for d, x in v if d in v3]
    baa = [x for _, x in creible("crédito (BAA10Y)", por_semanas(fred.get("BAA10Y"), viernes))]
    s[CONTANGO] = vuelve_contango(ratio)
    s[CREDITO] = credito_girando(baa)
    s[ESTRES] = None if len(baa) <= 45 or not ratio else baa[-1] > baa[-14] and ratio[-1] > 1
    # --- capitulación a largo: media de tres percentiles, desde 1993, por debajo de 20 en alguna de las 13 últimas semanas, con lo que se sabía en cada una (el ECY de un mes, 31 días después)
    v93 = [(d, x) for d, x in v if d >= DESDE]
    if v93 and d200 and e93 and len(d200) >= MEMORIA:
        m31 = lambda d: dt.date(d.year + d.month // 12, d.month % 12 + 1, 1) + dt.timedelta(days=30)
        cierres = [d for d, _ in por_semanas(spy, viernes)]
        cada = []
        for k in range(MEMORIA):
            w, dd = cierres[len(cierres) - 1 - k], d200[:len(d200) - k]
            es, vs = [x for d, x in con_dia if d >= DESDE and (not k or m31(d) <= w)], [x for d, x in v93 if d <= w]
            cada.append(_media([100 - _parte_por_debajo(es, es[-1]), 100 - _parte_por_debajo(vs, vs[-1]), _parte_por_debajo(dd, dd[-1])]))
        r["sentimiento"], r["minimo"] = cada[0], min(cada)
    s[CAPITULACION] = None if r["minimo"] is None else r["minimo"] < 20
    # --- liquidez neta de la Fed y condiciones financieras
    tres = [dict(por_semanas(fred.get(k), viernes)) for k in ("WALCL", "WTREGEN", "RRPONTSYD")]
    tres[0] = dict(creible("balance de la Fed", sorted(tres[0].items())))
    r["fed"] = crece_el_balance(tres[0], viernes)
    nfci = [x for _, x in creible("condiciones financieras (NFCI)", por_semanas(fred.get("NFCI"), viernes))]
    s[LIQUIDEZ] = None
    if all(tres) and len(nfci) >= 14:
        ult, liq = [None] * 3, []
        for d in sorted(set().union(*tres)):
            ult = [t.get(d, u) for t, u in zip(tres, ult)]
            if None not in ult:
                liq.append(ult[0] - ult[1] - 1000 * ult[2])
        if len(liq) >= 14:
            s[LIQUIDEZ] = liq[-1] > liq[-14] and nfci[-1] < nfci[-14]
    diario = [(d, x) for d, x in _lista(spy) if d <= viernes]
    raro = dudoso("S&P 500", [x for _, x in diario], 260)
    if raro and raro not in r["dudosos"]:
        r["dudosos"].append(raro)
    am = [(d, x) for d, x in _lista(amplitud) if d <= viernes]
    por_que = dudoso("amplitud (empresas sobre su media de 50 sesiones)", [x for _, x in am], 190)
    if por_que:
        r["dudosos"].append(por_que)
    dias_aprox = {d.date() if hasattr(d, "date") else d for d in aproximados}
    s[HUNDIMIENTO], (lo, r["techo"]) = (None, (None, None)) if raro else hundimiento_y_recuperacion([] if por_que else am, dias_aprox, diario, viernes)
    s[RECUPERACION] = lo if lo == r["techo"] else None
    s[SALIDAS] = salidas_de_fondos(etf, fondos, fred.get("CPIAUCSL"))
    if dxy is not None and hoy_ny is not None and creible("dólar (DXY)", _lista(dxy)):
        r["dolar"] = dolar(dxy, hoy_ny)
    r["puntos"], r["puntos_max"], r["suelo"] = puntuar(s, r["ecy"], r["techo"])
    # --- lo que decide, en sí o no
    q = r["decide"] = {"ecy": r["ecy"], "cape": r["cape"], "paro": None if r["sahm"] is None else r["sahm"] >= 0.5, "inflacion": None if r["infla"] is None else r["infla"] >= 2.5 and r["nivel"] > 3,
                       "curva": None if r["curva"] is None else r["curva"] < 0, "bajo": None if r["dist40"] is None else r["dist40"] <= 0, "fase": None}
    con_fed = [None if r["fed"] is None else r["fed"] >= 5, None if r["nivel"] is None else r["nivel"] < 3]
    q["fed"] = False if False in con_fed else None if None in con_fed else True
    # --- tendencia bajista y suelo: desde el principio de la serie, y con todos sus cierres creíbles. La alarma de esta semana es la de hoy; las de antes, las de entonces
    if len(sem) >= 208 and creible("S&P 500", sem, len(sem)):
        mirado = {}

        def panel(k, m):
            if (k, m) not in mirado:
                hay, (menos, _) = (None, (None, None)) if raro or por_que or not am else hundimiento_y_recuperacion(am, dias_aprox, diario, sem[k][0], sem[m][0])
                mirado[k, m] = None if menos is None else hay is True and menos == 15               # solo cuenta si es seguro
            return mirado[k, m]
        salen = fase_de_la_bolsa(px, lambda k: [q["paro"], q["inflacion"], q["curva"]] if k == len(px) - 1 else alarmas_de_entonces(sem[k][0], sahm, precios, curva), panel)
        q["fase"] = next(iter(salen))[0] if len({x[0] for x in salen}) == 1 else None
        if q["fase"]:                                       # de cada cifra, solo si sale la misma por todos los caminos
            for k, xs in (("caida", {x[1] for x in salen}), ("subida", {x[2] for x in salen})):
                x = xs.pop() if len(xs) == 1 else None
                r[k] = None if x is None else 100 * (px[-1] / x - 1)
    return r
