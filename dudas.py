"""DUDAS DE HOY (petición de Pablo, 10-12-2026).

Dudas razonables según la situación del día, con la respuesta que dan las reglas de «INSTRUCCIONES»,
y un texto listo para copiar y pegar a Claude. Sin IA: todo sale de las mismas reglas y datos de la web.
"""
import html
import json
import os

import pandas as pd

# Composición de ANTIFRÁGIL (Pablo, 14-12-2026; descripción, 15-12-2026). Única fuente del texto: la usan la web, INSTRUCCIONES, DUDAS y el resumen.
COMPOSICION = ("4 bloques del 25 %: Global Allocation R FI (fondo de inversión macro, contrarian), DBMFE (CTA: sigue tendencias), "
               "market neutral (Jupiter Merian GEAR EUR y AQR Style Premia UCITS EUR acc, 12,5 % cada uno) y ETF de oro en euros")
PESOS = (("Global Allocation", 1 / 4), ("DBMFE", 1 / 4), ("market neutral (GEAR + AQR, a medias)", 1 / 4), ("ETF de oro", 1 / 4))   # ANTIFRÁGIL (Pablo, 14-12-2026)
# Regla de reparto dentro de ANTIFRÁGIL (Pablo, 14-12-2026). Comprobada en sonda/retro_cartera20.py (rama pruebas-amplitud).
REPARTO = ("Regla de reparto de ANTIFRÁGIL (" + COMPOSICION + "; "
           "peso de un bloque = su valor entre el total de ANTIFRÁGIL): "
           "1) cada aportación de 1.000 €, entera al bloque que menos pese; "
           "2) lo que entra de golpe (tramo del S&P 500 o lo vendido con el aviso), primero a los bloques que pesan menos del 25 %, empezando por "
           "el que menos pese, hasta dejarlos en el 25 %; si sobra, 25 % a cada bloque; "
           "3) lo que sale (paso al S&P 500 o recompra), primero de lo que sobra en los bloques que pesan más del 25 %, empezando por el que más "
           "pese; si hace falta más, de cada bloque en proporción a lo que tenga; "
           "4) nunca se vende un bloque solo para cuadrar los pesos. El mínimo de 1.001 € cuenta para el total del movimiento, no para cada bloque.")
# APORTACIONES (Pablo, 22-12-2026): 1.000 € dos veces al año, en vez de 100 € al mes y 100 € extra. Única fuente: web, INSTRUCCIONES, DUDAS y resumen.
MESES_APORTACION = (3, 10)
APORTACIONES = ("APORTACIONES: 1.000 € el primer viernes de marzo y otros 1.000 € el primer viernes de octubre. Destino: con bolsa barata (ECY por encima "
                "de 2,5), enteros a la indexación (al fondo que diga la regla del dólar); con bolsa cara o muy cara, enteros al bloque de ANTIFRÁGIL que "
                "menos pese; con la indexación vendida por el aviso de venta, siempre a ANTIFRÁGIL. ADELANTO: si un primer viernes de mes hay bolsa barata "
                "y puntuación de compra de 40 o más, se adelanta la siguiente aportación a ese día, y en su fecha normal ya no se hace (solo una "
                "adelantada cada vez). Las aportaciones no cuentan para el mínimo de 1.001 €")
REPARTO_CORTO = "con la regla de reparto (primero al bloque que menos pese)"
# BLOQUE FIJO (Pablo, 21-12-2026): Tercio Capital A 10 % + Gamma Global 10 %. Única fuente del texto: web, INSTRUCCIONES, DUDAS y resumen.
FIJO = ("BLOQUE FIJO (20 % de la cartera, fuera de las reglas de valoración y de venta): Tercio Capital A (ES0174115040) el 10 % y "
        "Gamma Global FI A (ES0140794001) el 10 %. El 10 % es el tamaño inicial: no se reajusta, cada uno sube o baja con su valor. Ninguno recibe "
        "aportaciones, ninguno se vende con el aviso de venta ni se mueve con el ECY. TOPE DE TERCIO: si llega al 20 % del total (ha doblado), se "
        "vende hasta volver al 10 %, de una vez; lo vendido va a la indexación con bolsa barata (ECY por encima de 2,5) y a ANTIFRÁGIL con bolsa cara o muy "
        "cara. CLÁUSULA DEL GESTOR: si sale el gestor, cambia la gestora o el fondo cambia de estilo, Tercio deja el bloque fijo y se traspasa entero, en "
        "sextos, con ese mismo destino. Gamma Global solo se vende con un CHOLLAZO EN BOLSA (ECY por encima de 2,5 y puntuación de compra de 50 o más): la "
        "mitad esa semana y la otra mitad 4 semanas después si sigue el ECY en 2,5 o más y la puntuación en 40 o más; lo vendido va a la indexación. "
        "Se recupera solo con el ECY por debajo de 2,0 (punto medio de la bolsa cara, margen para no vender y recomprar con oscilaciones cerca de 2,5), "
        "pasando dinero de la indexación en sextos; con el ECY entre 2,0 y 2,5 no se vende ni se recupera Gamma Global")
FIJO_CORTO = "bloque fijo (Tercio Capital A ≥ 10 % + Gamma Global 10 %): no se vende con el aviso ni se mueve con el ECY"


def _e(t):
    return html.escape(str(t), quote=False)


def _f(d):
    return f"{pd.Timestamp(d):%d-%m-%Y}"


def _n(x, dec=2):
    s = f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s


def _eur(x):
    return _n(x, 0) + " €"


def _primer_viernes(y, m):
    d = pd.Timestamp(year=y, month=m, day=1)
    return d + pd.Timedelta(days=(4 - d.weekday()) % 7)


def proxima_aportacion(hoy, despues=False):
    """Primer viernes de marzo u octubre: el de hoy o el siguiente (despues=True: siempre posterior a hoy)."""
    hoy = pd.Timestamp(hoy).normalize()
    f = [_primer_viernes(y, m) for y in (hoy.year, hoy.year + 1) for m in MESES_APORTACION]
    return next(d for d in f if (d > hoy if despues else d >= hoy))


def aportacion_hoy(hoy, ecy, ecy_t, punt, extra_si):
    """Las dos filas de «ESTE MES» sobre aportaciones: [(nombre, qué toca), ...]. Con ecy=None, el destino no se decide."""
    hoy = pd.Timestamp(hoy).normalize()
    toca = hoy.month in MESES_APORTACION
    pv = _primer_viernes(hoy.year, hoy.month)
    if ecy is None:
        destino = "destino sin decidir: falta el ECY (valoración de Shiller)"
    elif ecy > 2.5:
        destino = (f"enteros a la indexación, al fondo que diga la regla del dólar (bolsa barata: ECY {ecy_t}, por encima de 2,5); si la tienes vendida "
                   "por un aviso de venta, a ANTIFRÁGIL")
    else:
        destino = ("enteros al bloque de ANTIFRÁGIL que menos pese ("
                   + (f"bolsa muy cara: ECY {ecy_t}, por debajo de 1,5" if ecy < 1.5 else f"bolsa cara: ECY {ecy_t}, entre 1,5 y 2,5")
                   + "). El bloque fijo (Tercio y Gamma Global) no recibe nada")
    if toca and ecy is None:
        t1 = f"NO SE PUEDE DECIDIR HOY: toca aportar este mes (primer viernes: {_f(pv)}), pero falta el ECY. Espera a que vuelva el dato (ver el detector de fallos)."
    elif toca:
        t1 = f"SÍ, este mes (primer viernes: {_f(pv)}), si no la adelantaste ni la has hecho ya: {destino}."
    else:
        t1 = f"no: la próxima es el {_f(proxima_aportacion(hoy))}. Con los datos de hoy iría: {destino}."
    sig = proxima_aportacion(max(hoy, pv), despues=True) if toca else proxima_aportacion(hoy)
    t2 = (f"SÍ, el primer viernes de mes: bolsa barata (ECY {ecy_t}) y señal de compra (puntuación {punt}). Adelanta los 1.000 € del {_f(sig)}, a la "
          "indexación; en esa fecha ya no se aporta. Si ya la adelantaste, no adelantes otra." if extra_si else
          f"no: solo con bolsa barata (ECY por encima de 2,5) y puntuación de 40 o más; ahora ECY {ecy_t} y puntuación {punt}.")
    return [("Aportación de 1.000 € (primer viernes de marzo y de octubre)", t1), ("Adelantar la siguiente aportación", t2)]


def _reparto(total):
    return ", ".join(f"{n} {_eur(total * p)}" for n, p in PESOS)


def texto_cape(sh):
    """« (CAPE 38,3, percentil 98 desde 1881 · CAPE total return 41,0, percentil 97 desde 1881)» del mismo mes que el ECY.
    Percentil = % de los meses de toda la historia de Shiller con un valor igual o inferior al de ese mes. Petición de Pablo (13-12-2026)."""
    if sh is None or "ECY" not in sh or not sh["ECY"].notna().any():
        return ""
    mes = sh["ECY"].dropna().index[-1]
    partes = []
    for col, nombre in (("CAPE", "CAPE"), ("CAPE_TR", "CAPE total return")):
        if col not in sh:
            partes.append(f"{nombre} sin dato")
            continue
        s = sh[col].dropna()
        s = s[s.index <= mes]
        if s.empty:
            partes.append(f"{nombre} sin dato")
            continue
        v = float(s.iloc[-1])
        p = float((s <= v).mean() * 100)
        partes.append(f"{nombre} {_n(v, 1)}, percentil {_n(p, 0)} desde {s.index[0]:%Y}"
                      + (f" (dato de {s.index[-1]:%m-%Y})" if s.index[-1] != mes else ""))
    return " (" + " · ".join(partes) + ")"


def _situacion(x):
    if x is None:
        return None, "sin dato"
    return (2, "bolsa barata") if x > 2.5 else (1, "bolsa cara") if x >= 1.5 else (0, "bolsa muy cara")


def _racha_ecy(sh):
    """Desde qué mes el ECY está en la misma situación que hoy (barata / cara / muy cara)."""
    try:
        s = sh["ECY"].dropna()
        cat = [_situacion(float(x))[0] for x in s]
        k = 0
        while k < len(cat) and cat[-1 - k] == cat[-1]:
            k += 1
        return s.index[-k], k, k == len(cat)
    except Exception:  # noqa
        return None


def _racha_aviso(sahm_s, spy_pr):
    """Semanas seguidas con aviso de venta (Sahm ≥ 0,5 y S&P 500 bajo su media de 40 semanas), contando la actual.
    La regla de Sahm de un mes se publica a primeros del mes siguiente: se toma como conocida 7 días después de empezar ese mes."""
    try:
        sa = sahm_s.dropna().copy()
        sa.index = sa.index + pd.offsets.MonthBegin(1) + pd.Timedelta(days=7)
        p = spy_pr.dropna()
        bajo = p < p.rolling(40).mean()
        sw = sa.reindex(p.index.union(sa.index)).ffill().reindex(p.index)
        av = ((sw >= 0.5) & bajo).tolist()
        k = 1
        while k < len(av) and av[-1 - k]:
            k += 1
        return p.index[-k], k
    except Exception:  # noqa
        return None


def _historial(carpeta, hoy, punt, aviso, ecy):
    """Guarda cada día la puntuación y el aviso (para saber desde cuándo hay señal de compra). Devuelve el historial."""
    ruta = os.path.join(carpeta, "dudas_historial.json")
    try:
        h = json.load(open(ruta, encoding="utf-8")) if os.path.exists(ruta) else {}
    except Exception:  # noqa
        h = {}
    h[f"{hoy:%Y-%m-%d}"] = {"punt": punt, "aviso": bool(aviso), "ecy": ecy}
    h = {k: h[k] for k in sorted(h)[-500:]}
    try:
        os.makedirs(carpeta, exist_ok=True)
        json.dump(h, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    except Exception:  # noqa
        pass
    return h


def _racha_compra(h):
    """Primer día de la racha actual con puntuación ≥ 40 y sin aviso de venta. Devuelve (fecha, ¿racha desde el inicio del historial?)."""
    dias = sorted(h)
    k = 0
    while k < len(dias) and h[dias[-1 - k]]["punt"] >= 40 and not h[dias[-1 - k]]["aviso"]:
        k += 1
    if k == 0:
        return None
    return pd.Timestamp(dias[-k]), k == len(dias)


def construir(hoy, ecy, fecha_ecy, sh, punt, aviso_v, sahm_v, sahm_s, dist40, spy_pr, est_hoy, carpeta, faltan=None):
    """Devuelve (html, preguntas, texto_para_claude)."""
    cod, situ = _situacion(ecy)
    ecy_t = (_n(ecy) + texto_cape(sh)) if ecy is not None else "sin dato"
    sahm_t = _n(sahm_v) if sahm_v is not None else "sin dato"
    sahm_mes = f"{sahm_s.dropna().index[-1]:%m-%Y}" if sahm_s is not None and len(sahm_s.dropna()) else "sin fecha"
    d40_t = (_n(abs(dist40), 1) + " % " + ("por encima" if dist40 >= 0 else "por debajo")) if dist40 is not None else "sin dato"
    vende_hoy = bool(aviso_v and punt < 40)
    hist = _historial(carpeta, hoy, punt, aviso_v, ecy)

    pv = _primer_viernes(hoy.year, hoy.month)
    prox = pv if pv >= hoy else _primer_viernes((hoy + pd.offsets.MonthBegin(1)).year, (hoy + pd.offsets.MonthBegin(1)).month)
    racha = _racha_ecy(sh) if sh is not None else None
    r_av = _racha_aviso(sahm_s, spy_pr) if (aviso_v and sahm_s is not None and spy_pr is not None) else None
    r_co = _racha_compra(hist) if (punt >= 40 and not aviso_v) else None

    D = []      # (pregunta, respuesta)

    # --- Calendario
    if pv == hoy:
        D.append(("¿Hago hoy lo de «ESTE MES»?",
                  "Sí: hoy es el primer viernes del mes, el día de revisar la valoración, hacer el tramo del mes y, en marzo y octubre, la aportación de 1.000 €."))
    elif pv < hoy:
        D.append((f"El primer viernes de este mes fue el {_f(pv)}: si no lo hice, ¿lo hago ahora?",
                  "Las reglas dicen el primer viernes; la comprobación histórica lo hace la primera semana del mes. Si se te pasó, lo más "
                  "parecido a lo comprobado es hacerlo cuanto antes, con lo que dice «ESTE MES». Lo siguiente toca el " + _f(prox)
                  + (" (día festivo con los mercados cerrados: la orden se ejecutará el primer día hábil siguiente)"
                     if (prox.month, prox.day) in ((1, 1), (12, 25)) else "") + "."))

    # --- Valoración
    if cod == 0:
        D.append(("¿Cuánto paso este mes del S&P 500 a ANTIFRÁGIL?",
                  "Se toma lo que había en el S&P 500 el mes en que empieza el paso y, ese mismo mes y los siguientes, se pasa 1/6 de esa "
                  "cantidad hasta vaciarlo, mientras siga la bolsa muy cara. Ejemplo: con 12.000 € al empezar, 2.000 € al mes durante 6 meses "
                  "(no un sexto de lo que vaya quedando). El último tramo pasa todo lo que quede."))
        D.append(("¿Y si esa sexta parte sale por menos de 1.001 €?",
                  "Ese mes queda sin efecto y el tramo se acumula: se pasa junto con el del mes siguiente cuando sumen 1.001 € o más. Ejemplo: con "
                  "4.800 € en el S&P 500, el sexto es 800 €; este mes nada y el mes siguiente 1.600 €. El mínimo cuenta para el total del tramo, "
                  "no para cada fondo de ANTIFRÁGIL."))
        D.append(("¿Cómo reparto lo que pasa a ANTIFRÁGIL?",
                  "Primero a los bloques que pesan menos del 25 %, empezando por el que menos pese, hasta dejarlos en el 25 %; si sobra, 25 % a cada bloque. Ejemplo: ANTIFRÁGIL con 10.000 € (oro 3.100, Global Allocation 1.800, DBMFE 2.500, market neutral 2.600) y entran 2.000 €: el nuevo total es 12.000 € y el 25 % son 3.000 €; Global Allocation recibe 1.200 €, DBMFE 500 € y market neutral los 300 € restantes. El oro no recibe nada."))
        if racha and racha[1] > 1:
            D.append((f"La bolsa está muy cara desde {racha[0]:%m-%Y} ({racha[1]} meses seguidos" + (" o más" if racha[2] else "")
                      + "): ¿llego tarde para empezar el paso?",
                      "No. La regla mira el dato de cada mes: mientras el ECY siga por debajo de 1,5, toca el tramo del mes. Si aún no lo habías "
                      "empezado, este es tu primer sexto."))
        D.append(("¿Y si el mes que viene el ECY sube a 1,5 o más?",
                  "El paso se pausa: lo ya pasado no se deshace, y se sigue cuando vuelva a bajar de 1,5. Con el ECY entre 1,5 y 2,5 el S&P 500 "
                  "que quede se mantiene."))
        D.append(("¿Sigo aportando algo al S&P 500?", "No: con la bolsa muy cara, la aportación de marzo y la de octubre (1.000 € cada una) van a ANTIFRÁGIL, enteras al bloque que menos pese. El bloque fijo (Tercio y Gamma Global) tampoco recibe nada."))
        D.append(("Vendí Gamma Global en un chollazo y aún no está en su 10 %: ¿qué hago con el paso a ANTIFRÁGIL?",
                  "Lo que salga de la indexación (sextos por valoración o venta por el aviso) rellena primero Gamma Global hasta su 10 % del "
                  "total; el resto, a ANTIFRÁGIL. Si no vendiste Gamma Global, esto no te afecta."))
    elif cod == 1:
        D.append(("¿Vendo algo del S&P 500?",
                  f"No. Con la bolsa cara (ECY {ecy_t}, entre 1,5 y 2,5) el S&P 500 se mantiene; solo se vende con el aviso de venta."))
        D.append(("¿Dónde van los 1.000 € de marzo y de octubre?", "A ANTIFRÁGIL, enteros al bloque que menos pese (Global Allocation, DBMFE, market neutral o ETF de oro). El bloque fijo (Tercio y Gamma Global) no recibe nada."))
        D.append(("Estaba pasando dinero entre el S&P 500 y ANTIFRÁGIL: ¿sigo?",
                  "No: con la bolsa cara los dos pasos se pausan. Lo ya pasado no se deshace."))
    elif cod == 2:
        D.append(("¿Cuánto paso este mes de ANTIFRÁGIL al S&P 500?",
                  "Se toma lo que había en ANTIFRÁGIL (todas sus partes) el mes en que empieza el paso y, ese mismo mes y los "
                  "siguientes, se pasa 1/6 de esa cantidad hasta vaciarlo, mientras siga la bolsa barata. El bloque fijo (Tercio y Gamma Global) no entra en este paso. Si un tramo sale por "
                  "menos de 1.001 €, ese mes queda sin efecto y se acumula al siguiente."))
        D.append(("¿Adelanto la siguiente aportación?",
                  ("Sí, el primer viernes de mes: bolsa barata y señal de compra (puntuación " + str(punt) + "). Los 1.000 €, a la indexación; en su fecha normal ya no se aporta. Solo una adelantada cada vez.") if punt >= 40 else
                  ("No: la puntuación es " + str(punt) + " y hace falta 40 o más. Se aporta en su fecha.")))
        D.append(("¿Y si el mes que viene el ECY baja a 2,5 o menos?",
                  "El paso se pausa (lo ya pasado no se deshace) y las aportaciones vuelven a ir a ANTIFRÁGIL."))
    if ecy is not None:
        for umbral in (1.5, 2.5):
            if abs(ecy - umbral) <= 0.2:
                D.append((f"El ECY, {ecy_t}, está cerca de {_n(umbral, 1)}: ¿me adelanto?",
                          "No. Se decide con el dato del primer viernes de cada mes (próximo: " + _f(prox) + ")."))
    if fecha_ecy is not None and (pd.Timestamp(fecha_ecy).year, pd.Timestamp(fecha_ecy).month) != (hoy.year, hoy.month):
        D.append(("¿El ECY está al día?",
                  f"Es el último publicado (de {pd.Timestamp(fecha_ecy):%m-%Y}); el de este mes aún no ha salido. Se usa el último disponible."))

    # --- Venta
    if not aviso_v:
        if dist40 is not None and dist40 < 0:
            D.append(("El S&P 500 está por debajo de su media de 40 semanas: ¿vendo?",
                      f"No. El aviso de venta necesita las dos cosas a la vez: eso y la regla de Sahm en 0,5 o más (ahora {sahm_t}"
                      + (f", dato de {sahm_mes}" if sahm_mes != "sin fecha" else "") + "). Con una sola no se vende."))
        if sahm_v is not None and sahm_v >= 0.5:
            D.append(("La regla de Sahm ya pasa de 0,5: ¿vendo?",
                      f"No mientras el S&P 500 siga por encima de su media de 40 semanas (ahora {d40_t}). Hacen falta las dos cosas a la vez."))
        elif sahm_v is not None and sahm_v >= 0.3:
            D.append((f"La regla de Sahm ({sahm_t}) se acerca a 0,5: ¿me preparo para vender?",
                      "No se hace nada por adelantado. Solo cuenta cuando llegue a 0,5 y, a la vez, el S&P 500 cierre la semana bajo su media de 40 semanas."))
    elif not vende_hoy:
        D.append(("Hay aviso de venta: ¿por qué no vendo?",
                  f"Porque coincide con señal de compra (puntuación {punt}) y nunca se vende con señal de compra. Si otra semana sigue el aviso y la "
                  "puntuación baja de 40, entonces sí."))
    else:
        desde = (f" El aviso está activo desde la semana del {_f(r_av[0])} ({r_av[1]} semana" + ("s" if r_av[1] != 1 else "") + ").") if r_av else ""
        D.append(("¿Vendo ya?",
                  "Sí, si aún no has vendido la primera mitad: la mitad de la indexación (S&P 500 y ACWI), y lo vendido a ANTIFRÁGIL, " + REPARTO_CORTO + "."
                  " Tercio y Gamma Global (bloque fijo) NO se venden. Si vendiste Gamma Global en un chollazo y aún no está en su 10 %, lo"
                  " vendido completa primero Gamma Global."
                  " El mínimo de 1.001 € cuenta para el total vendido." + desde))
        D.append(("¿Cuándo vendo la otra mitad?",
                  "4 semanas después de vender la primera, si el aviso sigue activo ese día. Si ya no está activo, la segunda mitad no se vende."
                  + (f" Ejemplo: si vendiste la primera mitad la semana del {_f(r_av[0])}, la segunda tocaría la del "
                     f"{_f(r_av[0] + pd.Timedelta(weeks=4))}." if r_av else "")))
        D.append(("¿Vendo también ANTIFRÁGIL?", "No: ANTIFRÁGIL no se vende nunca con el aviso."))
        D.append(("¿Qué hago con las aportaciones de marzo y octubre mientras la indexación está vendida?",
                  "A ANTIFRÁGIL, enteras al bloque que menos pese. Mientras estén vendidos la valoración no cuenta: ni aportación al S&P 500 ni pasos entre el "
                  "S&P 500 y ANTIFRÁGIL."))

    # --- Compra
    if punt >= 40 and not aviso_v:
        if r_co:
            ini = r_co[0]
            D.append(("Vendí con un aviso de venta: ¿cuándo recompro?",
                      ("Hay señal de compra " + ("al menos " if r_co[1] else "") + f"desde el {_f(ini)}. Compra S&P hasta 33 % esa semana; hasta "
                       f"66 % la del {_f(ini + pd.Timedelta(weeks=4))}; hasta 100 % la del {_f(ini + pd.Timedelta(weeks=8))}. Si en la semana de "
                       "un tramo hay aviso de venta, ese tramo espera. Si no vendiste, esto no te afecta.")))
        D.append(("¿Qué significa «Compra S&P hasta 33 %»?",
                  "Que un tercio de todo lo que está fuera del S&P 500 (ANTIFRÁGIL y lo vendido) pasa al S&P 500. El bloque fijo (Tercio y Gamma Global) no "
                  "entra. Ejemplo: con 30.000 € fuera, 10.000 €; a las 4 semanas, otros 10.000 €; a las 8, el resto."))
        if cod in (0, 1):
            D.append(("Hay señal de compra pero la bolsa está cara: ¿compro S&P 500?",
                      "Según las INSTRUCCIONES, no: con la bolsa cara o muy cara la señal de compra solo sirve para no vender con el aviso y para "
                      "recomprar después de una venta. La aportación solo se adelanta con bolsa barata."))

    # --- Gamma Global (bloque fijo; Pablo, 21-12-2026)
    if cod == 2 and punt >= 50:
        D.append(("¿Vendo Gamma Global?",
                  f"Sí: hay chollazo en bolsa (ECY {ecy_t}, por encima de 2,5, y puntuación {punt}, de 50 o más). Si aún no lo has hecho, vende la MITAD de "
                  "Gamma Global y pásala a la indexación (al fondo que diga la regla del dólar). La otra mitad, 4 semanas después, si entonces el ECY "
                  "sigue en 2,5 o más y la puntuación en 40 o más."))
    elif cod == 2 and punt >= 40:
        D.append(("¿Toca vender Gamma Global?",
                  f"La primera mitad, no: hace falta puntuación de 50 o más (ahora {punt}). Si ya vendiste la primera mitad hace 4 semanas o más, "
                  "la segunda sí: el ECY sigue por encima de 2,5 y la puntuación en 40 o más."))
    elif cod == 2:
        D.append(("¿Vendo Gamma Global ahora que la bolsa está barata?",
                  f"No: además de la bolsa barata hace falta puntuación de compra de 50 o más (ahora {punt}). Gamma Global se queda."))
    elif ecy is not None and ecy < 2.0:
        D.append(("Vendí Gamma Global en un chollazo: ¿cómo lo recupero?",
                  f"Ahora toca (ECY {ecy_t}, por debajo de 2,0): pasando dinero de la indexación a Gamma Global en sextos. Se toma lo que falta para "
                  "que Gamma Global sea el 10 % del total el mes en que empieza y, ese mes y los siguientes, se pasa 1/6 de esa cantidad. Se pausa si "
                  "el ECY sube a 2,0 o más. Mínimo 1.001 € por movimiento. Si no vendiste Gamma Global, no hay nada que hacer."))
    else:
        D.append(("Vendí Gamma Global en un chollazo: ¿lo recupero ya?",
                  f"Todavía no: con el ECY entre 2,0 y 2,5 (ahora {ecy_t}) no se vende ni se recupera Gamma Global. Es el margen para no vender y "
                  "recomprar cuando el ECY oscila cerca de 2,5. Se recupera cuando baje de 2,0."))

    # --- Siempre
    if faltan:      # con datos que faltan, las dudas que dependen de ellos no se responden (no se responde con un supuesto)
        D = [("¿Puedo hacer hoy lo que dice «ESTE MES»?",
              "Solo lo que no dependa de los datos que faltan hoy: " + "; ".join(faltan) + ". Lo que dependa de ellos no se puede decidir "
              "hoy: espera a que vuelvan (ver el detector de fallos).")]
    D.append(("¿Es lo mismo pasar el S&P 500 a ANTIFRÁGIL que venderlo?",
              "No. El paso a ANTIFRÁGIL es solo por valoración (ECY por debajo de 1,5): de 1/6 en 1/6, un tramo al mes, solo el S&P 500, y va a "
              "ANTIFRÁGIL " + REPARTO_CORTO + ". La venta es solo por la señal de venta (regla de Sahm de 0,5 o más y S&P 500 bajo su media de 40 semanas, a "
              "la vez): se vende toda la indexación (S&P 500 y ACWI) en 2 movimientos de 1/2, separados 4 semanas, y va a ANTIFRÁGIL, " + REPARTO_CORTO + ". "
              "El bloque fijo (Tercio y Gamma Global) no se toca en ninguno de los dos."))
    D.append(("¿Y Tercio?", "Está en el bloque fijo: empieza en el 10 % de la cartera, sin aportaciones, y no se vende con el aviso de venta. El Tercio "
                           "que haya hoy por encima de ese 10 %: primero completa el 10 % inicial de Gamma Global y lo que sobre pasa a ANTIFRÁGIL en "
                           "sextos, una sola vez."))
    D.append(("Tercio ya pesa el 20 % o más del total: ¿qué hago?",
              "Venderlo hasta que vuelva a ser el 10 %, de una vez (traspaso, sin impuestos). Lo vendido: con bolsa barata (ECY por encima de 2,5), "
              "a la indexación (al fondo que diga la regla del dólar); con bolsa cara o muy cara, a ANTIFRÁGIL " + REPARTO_CORTO + ". "
              "Ejemplo: cartera de 100.000 € con Tercio en 20.000 €: se venden 10.000 €. Se revisa el primer viernes de cada mes."))
    D.append(("¿Y si sale el gestor de Tercio o cambia el fondo?",
              "Cláusula del gestor: si sale el gestor, cambia la gestora o el fondo cambia de estilo, Tercio deja el bloque fijo y se traspasa entero, "
              "en sextos (1/6 al mes), a la indexación con bolsa barata o a ANTIFRÁGIL con bolsa cara."))
    D.append(("¿Y Gamma Global?", FIJO + "."))
    D.append(("¿Reajusto Tercio o Gamma Global al 10 % si se apartan?", "No. El 10 % es el tamaño inicial: cada uno sube o baja con su valor y no se "
              "hacen movimientos para cuadrarlo. Excepciones: Tercio al llegar al 20 % (vuelve al 10 %) y recuperar Gamma Global tras un chollazo."))
    D.append(("¿Cómo reparto el dinero dentro de ANTIFRÁGIL?", REPARTO))
    D.append(("¿Cuándo aporto y dónde?", APORTACIONES + ". Próxima fecha: " + _f(proxima_aportacion(hoy)) + "."))
    D.append(("¿Vendo oro (o el bloque que más haya subido) para volver al 25 %?",
              "No. Nunca se vende un bloque solo para cuadrar los pesos: se corrige con lo que entra (va primero al bloque que menos pesa) y "
              "con lo que sale (sale primero del que más pesa)."))
    D.append(("¿Las aportaciones de 1.000 € cuentan para el mínimo de 1.001 €?", "No: el mínimo es solo para los movimientos entre fondos."))

    # --- Texto para Claude
    ctx = [f"Hola Claude. Tengo dudas sobre mi estrategia de cartera (proyecto NOTION / diagnosticador). Datos de la web a {_f(hoy)}:",
           f"- Situación: {situ} (ECY {ecy_t}" + (f", dato de {pd.Timestamp(fecha_ecy):%m-%Y}" if fecha_ecy is not None else "") + ")"
           + (f"; en esta situación desde {racha[0]:%m-%Y} ({racha[1]} meses seguidos" + (" o más" if racha[2] else "") + ")" if racha else "") + ".",
           f"- Puntuación de compra: {punt}/100" + (f" (faltan datos: {'; '.join(faltan)})" if faltan else "") + ".",
           f"- Aviso de venta: {'SÍ' if aviso_v else 'NO SE PUEDE COMPROBAR' if aviso_v is None else 'no'} (Sahm {sahm_t}" + (f", dato de {sahm_mes}" if sahm_mes != "sin fecha" else "") + f"; S&P 500 {d40_t} de su media de 40 semanas)"
           + (f"; activo desde la semana del {_f(r_av[0])}" if r_av else "") + ".",
           f"- Próxima revisión mensual (primer viernes): {_f(prox)}.",
           "- Qué toca este mes según la web:"] + [f"  · {a}: {b}" for a, b in est_hoy]
    ctx += ["Dudas que me surgen (con la respuesta de la web):"] + [f"{k}. {p} → {r}" for k, (p, r) in enumerate(D, 1)]
    ctx += ["", "Mi situación: indexación ___ € · Tercio ___ € · Gamma Global ___ € · ANTIFRÁGIL ___ € · ¿He hecho ya algún tramo, venta o recompra? ___",
            "Mi duda: ___"]
    texto = "\n".join(ctx)

    h = ('<details class="instr dudas"><summary>DUDAS DE HOY</summary>'
         '<p class="nota">Dudas que pueden surgir con la situación de hoy y lo que dicen las reglas de «INSTRUCCIONES». Si no se resuelve, '
         'rellena tu situación al final del texto y cópialo para Claude.</p><ol>'
         + "".join(f'<li><b>{_e(p)}</b><br>{_e(r)}</li>' for p, r in D) + '</ol>'
         '<p><b>Texto para Claude</b> (puedes escribir en él antes de copiar)</p>'
         f'<textarea id="dudas-txt" rows="14">{_e(texto)}</textarea>'
         '<p><button type="button" id="dudas-copiar" onclick="(function(b){var t=document.getElementById(\'dudas-txt\');'
         'function ok(){b.textContent=\'Copiado\';setTimeout(function(){b.textContent=\'Copiar texto\';},2000);}'
         'if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t.value).then(ok,function(){t.select();'
         'document.execCommand(\'copy\');ok();});}else{t.select();document.execCommand(\'copy\');ok();}})(this)">Copiar texto</button></p>'
         '</details>')
    return h, [p for p, _ in D], texto


CSS = ("details.dudas ol{padding-left:22px}details.dudas li{margin:6px 0;text-align:left}"
       "details.dudas textarea{width:100%;box-sizing:border-box;font:inherit;font-size:.85em;background:var(--panel);color:inherit;"
       "border:1px solid var(--b);border-radius:6px;padding:6px}"
       "details.dudas button{cursor:pointer;padding:5px 14px;border:1px solid var(--b);border-radius:6px;background:rgba(47,111,219,.12);"
       "color:inherit;font-weight:600}")
