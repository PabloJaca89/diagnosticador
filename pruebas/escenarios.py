"""LA WEB ENTERA, CON LOS DATOS GRABADOS DE LA ÚLTIMA ACTUALIZACIÓN (0 consultas), en situaciones distintas de la de hoy.

  python pruebas/escenarios.py situaciones      hace la web con los datos cambiados (aviso de venta, vuelta, datos que faltan, errores…)
  python pruebas/escenarios.py historia         hace la web «como si fuera» un sábado del pasado y compara lo que decide con pruebas/senales.csv
  python pruebas/escenarios.py CASO             uno solo
Las páginas quedan en salida/ para revisarlas con pruebas/paginas.py. Necesita la grabación (grabacion/) y REHACER=1.
"""
import csv
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
# Los cambios se hacen en los datos de partida, así que pasan por los dos cálculos. «espera»: lo que la web tiene que decidir; «orden»: la que tiene que dar
# «dia»: el viernes con el que se decide (sin él, el de la última actualización). El 04-12-2026 fue primer viernes de mes: ese sábado salen las órdenes
HUN, REC, TEN, CAP = "Hundimiento de la bolsa", "Recuperación tras el hundimiento", "Tendencia (S&P 500 sobre su media de 40 semanas)", "Capitulación a largo"
# Un suelo con la forma de los de verdad: (semanas antes del viernes con el que se decide, ese día y los siguientes: % de empresas sobre su media de 50 sesiones, precio del S&P 500 entre el real)
suelo = lambda m, ahora=1.0, hace=10, rec=5: {"suelo": ((hace + 1, 35, .9), (hace, 12, .79), (hace - 2, 45, .85), (rec + 1, 65, (.85 + ahora) / 2), (rec, m, ahora), (rec - 1, 60, ahora))}
C40 = suelo(88)                                             # suelo completo: hundimiento 15 + recuperación 15 + confirmación (tendencia) 20 = 50, más la valoración
PV = {"dia": "2026-12-04"}
AVISO = {"sahm": 0.6, "spy": 0.8, "flujos": 100, "liquidez": 0}
VENDIDA = {"venta": {"fase": "vendida", "partes": 1, "primera": "2026-11-06"}}
VOLVIENDO = {"venta": {"fase": "vuelta", "partes": 2, "hechas": 1, "primera": "2026-08-07"}}
COMPRANDO = {"venta": {"fase": "fuerte", "hechas": 1}}
SITUACIONES = {
    "hoy": {},
    "aviso": {**PV, **AVISO, "espera": {"aviso": True}, "orden": ("Venta por el aviso", "Vende la mitad")},
    "aviso_segundo": {**PV, **AVISO, **VENDIDA, "espera": {"aviso": True}, "orden": ("Venta por el aviso", "Vende el resto")},
    "aviso_a_mitad": {"dia": "2026-12-18", **AVISO, "mes": "2026-12-04", "espera": {"aviso": True}, "sin_orden": True},
    "aviso_anulado": {**PV, "sahm": 0.6, **suelo(88, .8), "panico": True, "espera": {"aviso": True, "suelo": True, "compra": False, "vende": False, "punt": 50, "sobre": False, "senales": {TEN: False, CAP: True}}, "sin_orden": True},      # bolsa muy cara: ni se vende ni se compra
    "aviso_barata": {**PV, **AVISO, "ecy": 2.8, "espera": {"aviso": True, "ecy": 2.8}, "orden": ("Venta por el aviso", "Vende la mitad")},
    "aviso_muy_barata": {**PV, **AVISO, "ecy": 5.3, "espera": {"aviso": True, "ecy": 5.3, "suelo": False, "vende": False}, "orden": ("Paso de cada mes", "Bolsa barata: 1/6")},      # con el ECY por encima de 5 el aviso no cuenta
    "aviso_en_5": {**PV, **AVISO, "ecy": 5.0, "espera": {"aviso": True, "ecy": 5.0, "vende": True}, "orden": ("Venta por el aviso", "Vende la mitad")},
    "aviso_sin_ecy": {**PV, **AVISO, "sin": "shiller,ecy_github,ecy_propio", "espera": {"aviso": True, "ecy": None, "vende": None}, "sin_orden": True},      # podría pasar de 5
    "barata": {**PV, "ecy": 2.8, "sahm": 0.1, "espera": {"aviso": False, "ecy": 2.8}, "orden": ("Paso de cada mes", "Bolsa barata: 1/6")},
    "compra_barata": {**PV, "ecy": 2.8, "sahm": 0.1, **C40, "espera": {"compra": True, "ecy": 2.8, "suelo": True, "punt": 65, "senales": {HUN: True, REC: 15, TEN: True}}, "orden": ("Compra fuerte", "Pasa 1/3 de ANTIFRÁGIL, a la indexación (1.º de 3)")},
    "compra_cara": {**PV, "ecy": 1.6, "sahm": 0.1, **C40, "espera": {"compra": True, "punt": 60, "ecy": 1.6}, "orden": ("Compra fuerte", "Pasa 1/3 de ANTIFRÁGIL, a la indexación (1.º de 3)")},
    "compra_muy_cara": {**PV, "ecy": 1.4, "sahm": 0.1, **C40, "espera": {"compra": False, "suelo": True, "punt": 50, "ecy": 1.4}, "sin_orden": True},
    "compra_a_mitad": {"dia": "2026-12-18", "ecy": 1.8, "sahm": 0.1, **C40, "mes": "2026-12-04", "espera": {"compra": True}, "sin_orden": True},
    "compra_con_aviso": {**PV, **VENDIDA, "ecy": 1.8, "sahm": 0.6, **suelo(88, .8), "panico": True, "espera": {"compra": True, "aviso": True, "senales": {CAP: True}, "suelo": True}, "orden": ("Compra fuerte", "Pasa 1/3 de ANTIFRÁGIL, a la indexación (1.º de 3)")},
    "compra_segunda": {**PV, **COMPRANDO, "ecy": 1.8, "sahm": 0.1, "spy": 1.1, "espera": {"compra": False, "sobre": True}, "orden": ("Compra fuerte", "Pasa la mitad de lo que quede en ANTIFRÁGIL, a la indexación (2.º de 3): la compra está empezada")},
    "compra_espera": {**PV, **COMPRANDO, "ecy": 1.8, "sahm": 0.1, "spy": 0.8, "flujos": 100, "liquidez": 0, "espera": {"sobre": False, "aviso": False, "compra": False}, "sin_orden": True},
    "compra_cortada": {**PV, **COMPRANDO, **AVISO, "ecy": 1.8, "espera": {"aviso": True}, "orden": ("Venta por el aviso", "Vende la mitad")},
    "recuperacion_84": {**PV, "ecy": 1.8, "sahm": 0.1, **suelo(84.9), "espera": {"compra": False, "suelo": False, "senales": {HUN: True, REC: 0}}, "sin_orden": True},
    "recuperacion_caducada": {**PV, "ecy": 1.8, "sahm": 0.1, **suelo(88, 1.0, 14, 9), "espera": {"compra": False, "senales": {HUN: True, REC: 0}}, "sin_orden": True},
    "recuperacion_anulada": {**PV, "ecy": 1.8, "sahm": 0.1, "suelo": ((13, 35, .9), (12, 12, .79), (10, 45, .85), (7, 88, .95), (6, 60, .95), (3, 35, .9), (2, 15, .79), (1, 40, .9)), "espera": {"compra": False, "senales": {HUN: True, REC: 0}}, "sin_orden": True},
    "recuperacion_dudosa": {**PV, "ecy": 1.8, "sahm": 0.1, **suelo(84), "amplitud_propia": 40, "espera": {"compra": None, "senales": {HUN: True, REC: None}}, "sin_orden": True},      # el cálculo propio, demasiado cerca del 85 %
    "tope_49": {**PV, "ecy": 2.8, "sahm": 0.1, **suelo(70), "panico": True, "flujos": -250, "liquidez": 1, "credito": True, "espera": {"compra": False, "punt": 49, "suelo": False, "senales": {HUN: True, REC: 0, CAP: True}}, "orden": ("Paso de cada mes", "Bolsa barata: 1/6")},      # sin la recuperación no hay compra fuerte: solo el paso de la bolsa barata
    "tope_49_aviso": {**PV, "ecy": 2.8, "sahm": 0.6, **suelo(70, .8), "panico": True, "espera": {"aviso": True, "vende": True, "punt": 49, "suelo": False, "senales": {HUN: True, REC: 0, CAP: True}}, "orden": ("Venta por el aviso", "Vende la mitad")},      # 49 no llega a 50: se vende
    "muy_cara": {**PV, "sahm": 0.1, "flujos": 100, "liquidez": 0, "espera": {"aviso": False}, "orden": ("Paso de cada mes", "Bolsa muy cara: 1/6")},
    "cara": {**PV, "ecy": 1.8, "sahm": 0.1, "espera": {"ecy": 1.8}, "sin_orden": True},
    "sin_ecy": {**PV, "sin": "shiller,ecy_github,ecy_propio", "sahm": 0.1, "espera": {"ecy": None}, "sin_orden": True},
    "sin_sahm": {**PV, "sin": "sahm", "spy": 0.8, "flujos": 100, "liquidez": 0, "espera": {"aviso": None}, "sin_orden": True},
    "aviso_inflacion": {**PV, **AVISO, "sahm": 0.1, "infla": 3.0, "espera": {"aviso": True}, "orden": ("Venta por el aviso", "Vende la mitad")},
    "inflacion_arriba": {**PV, "sahm": 0.1, "infla": 3.0, "spy": 1.1, "flujos": 100, "liquidez": 0, "espera": {"aviso": False, "sobre": True}, "orden": ("Paso de cada mes", "Bolsa muy cara: 1/6")},
    "inflacion_casi": {**PV, **AVISO, "sahm": 0.1, "infla": 2.4, "espera": {"aviso": False}, "orden": ("Paso de cada mes", "Bolsa muy cara: 1/6")},
    "inflacion_rebote": {**PV, **AVISO, "sahm": 0.1, "infla": 2.8, "infla_desde": 0.0, "espera": {"aviso": False}, "orden": ("Paso de cada mes", "Bolsa muy cara: 1/6")},
    "sin_ipc": {**PV, **AVISO, "sin": "ipc ee. uu.", "sahm": 0.1, "espera": {"aviso": None}, "sin_orden": True},
    "sin_ipc_con_paro": {**PV, **AVISO, "sin": "ipc ee. uu.", "espera": {"aviso": True, "compra": False}, "orden": ("Venta por el aviso", "Vende la mitad")},     # sin IPC tampoco hay salidas de fondos, que son de consulta
    "sin_precio": {**PV, "sin": "precio spy", "sahm": 0.6, "espera": {"aviso": None}, "sin_orden": True},
    "sin_dolar": {**PV, "sin": "dxy (índice", "ecy": 2.8, "sahm": 0.1, "espera": {"dolar": None}, "orden": ("Paso de cada mes", "Bolsa barata: 1/6")},
    "sin_flujos": {"sin": "fed z.1", "liquidez": 1, "spy": 0.8, "sahm": 0.6, "espera": {"aviso": True}},
    "hundimiento": {**PV, "spy": 0.8, "amplitud": 15, "espera": {"senales": {HUN: True, REC: 0}}},
    "hundimiento_sin_caida": {**PV, "spy": 1.1, "amplitud": 15, "espera": {"senales": {HUN: False, REC: 0}}},
    "caida_sin_hundimiento": {**PV, "spy": 0.8, "amplitud": 20.5, "espera": {"senales": {HUN: False, REC: 0}}},
    "sin_amplitud": {**PV, "spy": 0.8, "amplitud": "falta", "espera": {"senales": {HUN: None}}},
    "sin_amplitud_sin_caida": {**PV, "spy": 1.1, "amplitud": "falta", "espera": {"senales": {HUN: False, REC: 0}}},      # sin caída no hace falta el dato
    "amplitud_dudosa": {**PV, "spy": 0.8, "amplitud": 19.0, "amplitud_propia": 10, "espera": {"senales": {HUN: None}}},      # el cálculo propio, demasiado cerca del 20 %
    "amplitud_imposible": {**PV, "spy": 0.8, "amplitud": 0.0, "espera": {"senales": {HUN: None}, "avisa": "amplitud"}},
    "vuelta_media": {**PV, **VENDIDA, "ecy": 1.8, "sahm": 0.1, "spy": 1.1, "espera": {"sobre": True}, "orden": ("Vuelta a la indexación", "Solo si vendiste por el aviso. Pasa 1/3 de lo que vendiste")},
    "vuelta_compra": {**PV, **VOLVIENDO, "ecy": 2.8, "sahm": 0.1, **C40, "espera": {"compra": True, "aviso": False, "sobre": True}, "orden": ("Compra fuerte", "Pasa 1/3 de ANTIFRÁGIL, a la indexación (1.º de 3)")},
    "vuelta_segunda": {**PV, **VOLVIENDO, "ecy": 2.8, "sahm": 0.1, "spy": 1.1, "espera": {"compra": False, "sobre": True}, "orden": ("Vuelta a la indexación", "Solo si vendiste por el aviso. Pasa la mitad de lo que quede en ANTIFRÁGIL")},
    "vuelta_espera": {**PV, **VOLVIENDO, "ecy": 2.8, "sahm": 0.1, "spy": 0.8, "flujos": 100, "liquidez": 0, "espera": {"sobre": False, "aviso": False}, "sin_orden": True},
    "vuelta_muy_cara": {**PV, **VENDIDA, "sahm": 0.1, "spy": 1.1, "flujos": 100, "liquidez": 0, "espera": {"sobre": True}, "orden": ("Paso de cada mes", "Bolsa muy cara: 1/6")},
    "libreta_danada": {"libreta": "mala", "espera": {"sin_ordenes": True}},
    "libreta_copia": {"libreta": "copia", "espera": {"avisa": "Libreta de órdenes"}},
    "no_coincide": {"cambia_segundo": True, "espera": {"aviso": None, "avisa": "Aviso de venta"}},
    "sin_segundo": {"rompe": ["verificacion.calcular"], "espera": {"aviso": None, "ecy": None, "dolar": None, "avisa": "Segundo cálculo"}},
    "dato_imposible": {"vix": 450.0, "espera": {"avisa": "VIX: valor imposible"}},
    "fondos": {"fondos": "bien", "espera": {}},                      # la vista en base 100 con cuatro fondos simulados, de 2011, 2017, 2018 y 2021
    "fondos_mal": {"fondos": "mal", "espera": {"avisa": "Gamma Global A"}},
    "errores": {"rompe": ["reglas.que_toca", "svg_medidor", "bloques.b_credito", "resumen_amplitud", "bloques.estado_html"], "espera": {"sin_ordenes": True}},
    "errores_2": {"rompe": ["detector_fallos", "reglas.leer_libreta", "estacionalidad", "dxy_regla", "puerta_comun"], "espera": {"sin_ordenes": True}},
}
# Sábados del pasado: crisis, suelos, avisos, recompras y años tranquilos
FECHAS = ["2003-01-03", "2003-04-04", "2006-06-02", "2008-05-09", "2008-06-06", "2008-06-20", "2008-10-10", "2009-05-01", "2009-06-26", "2010-06-04", "2011-08-05", "2013-06-07", "2016-02-12",
          "2018-12-21", "2020-03-13", "2020-05-15", "2020-06-05", "2022-04-01", "2022-05-06", "2022-06-17", "2022-10-14", "2025-04-04", "2026-11-27"]
SENAL = {"salidas": "Salidas de fondos (Fed)", "estres_extremo": "Estrés de crédito extremo", "media200": "Precio cerca de su media de 200 semanas", "credito_giro": "Crédito girando a la baja desde un pico",
         "liquidez": "Liquidez", "cap_largo": "Capitulación a largo", "vix_contango": "VIX vuelve a contango", "confirmacion": TEN, "hundimiento": HUN, "recuperacion": REC}


FONDOS = {"GEAR": ("0P00013398.F", "IE00BLP5S460", "Jupiter Merian Glb Eq Abs Rt L € H Acc", "2011-11-24", 1.0, .00018), "AQR": ("0P0001BD9S.F", "LU1662506093", "AQR Style Premia UCITS RAE EUR", "2017-10-19", 100.0, .0002),
          "GAMMA": ("0P0001MABK.F", "ES0140794001", "Gamma Global A FI", "2021-04-23", 10.0, .00024), "GLOBAL": ("0P0000RREN.F", "ES0116848005", "Global Allocation R FI", "2018-01-03", 10.0, .00026)}


def valores(k, hasta):
    """Valores liquidativos inventados de un fondo, de lunes a viernes: [(día, valor)]."""
    import math
    import pandas as pd
    _, _, _, ini, v0, m = FONDOS[k]
    sube = lambda d: 1.2 if k == "GLOBAL" and d >= pd.Timestamp("2020-03-18") else 1        # Global Allocation subió de verdad un 20 % ese día: no es un error
    return [(d, sube(d) * v0 * math.exp(m * n + .03 * math.sin(n / 37 + len(k)) - .03 * math.sin(len(k)))) for n, d in enumerate(pd.bdate_range(ini, hasta))]


def fuentes_simuladas(modo, hasta):
    """Yahoo y las fichas de los cuatro fondos. «mal»: un fondo que no es el que se pide, otro que no cuadra con su ficha, otro con una variación imposible y otro en otra moneda."""
    import requests
    _get = requests.get

    def get(url, params=None, **k):
        for f, (y, isin, nombre, *_) in FONDOS.items():
            if y not in url and isin not in url:
                continue
            v = valores(f, hasta)
            if y in url:
                px = [x for _, x in v]
                px[len(px) // 2] *= 1.4                                # un dato suelto erróneo: se quita
                if modo == "mal" and f == "GEAR":
                    nombre = "Jupiter Merian World Equity L EUR Acc"
                if modo == "mal" and f == "GAMMA":
                    px[-400:] = [x * 1.5 for x in px[-400:]]
                c = json.dumps({"chart": {"result": [{"meta": {"currency": "USD" if modo == "mal" and f == "GLOBAL" else "EUR", "longName": nombre}, "timestamp": [int(d.timestamp()) + 43200 for d, _ in v], "indicators": {"quote": [{"close": px}]}}]}})
            else:
                d, x = v[-2]
                x *= 1.02 if modo == "mal" and f == "AQR" else 1
                n = f"{x:.6f}".replace(".", ",")
                c = f"<p>{isin}</p><b>Valor liquidativo</b><span>{n} €</span><i>{d:%d/%m/%Y}</i>" if f == "AQR" else f"<p>{isin}</p>Valor liquidativo: <b>{n} EUR</b> Patrimonio: 1,00 Fecha: {d:%d/%m/%Y}"
            r = requests.Response()
            r.status_code, r._content, r._content_consumed, r.encoding, r.url = 200, c.encode("utf-8"), True, "utf-8", url
            return r
        return _get(url, params=params, **k)
    requests.get = get


def revisa_fondos(modo, idx, hasta):
    """Lo que dibuja la gráfica en base 100, frente a los valores inventados."""
    D = json.loads(re.search(r'id="b100-datos" type="application/json">(.*?)</script>', idx, re.S).group(1).replace("<\\/", "</"))
    if modo == "mal":
        return [f"sale {k}, que no es de fiar" for k in FONDOS if k in D["s"]]
    mal = []
    if not D["se"] or not D.get("l"):
        return ["no está la vista en euros o la de toda la historia"]
    for k in FONDOS:
        v = {f"{d:%Y-%m-%d}": x for d, x in valores(k, hasta)}
        for vista, F, E, U in (("5 años", D["f"], D["se"], D["s"]), ("toda", D["l"]["eur"]["f"], D["l"]["eur"]["s"], D["l"]["usd"]["s"])):
            if k not in E or k not in U:
                mal.append(f"{vista}: no sale {k}")
                continue
            q = [(f, x) for f, x in zip(F, E[k]) if x is not None]
            if vista == "toda" and abs((datetime.date.fromisoformat(q[0][0]) - datetime.date.fromisoformat(FONDOS[k][3])).days) > 7:
                mal.append(f"{k} empieza el {q[0][0]} y tiene datos desde el {FONDOS[k][3]}")
            for f, x in q[:-1]:                                        # la última puede ser la semana en curso
                if f in v and q[0][0] in v and abs(x / (v[f] / v[q[0][0]] * 100) - 1) > 2e-3:
                    mal.append(f"{vista}, {k}, {f}: {x} y tendría que ser {v[f] / v[q[0][0]] * 100:.2f}")
                    break
        # en dólares: lo que separa las dos monedas es el cambio, el mismo para un motor y para el fondo
        i = -2
        a, b = (D["s"][k][i] / D["s"][k][0]) / (D["se"][k][i] / D["se"][k][0]), (D["s"]["SPY"][i] / D["s"]["SPY"][0]) / (D["se"]["SPY"][i] / D["se"]["SPY"][0])
        if abs(a / b - 1) > 2e-3:
            mal.append(f"{k}: el paso a dólares ({a:.4f}) no es el de los motores ({b:.4f})")
    return mal


def prepara(caso):
    """Carga el programa con los datos cambiados. Devuelve (programa, lo que se espera)."""
    fecha = caso if re.fullmatch(r"\d{4}-\d\d-\d\d", caso) else None
    C = {} if fecha else SITUACIONES[caso]
    if C.get("sin"):
        os.environ["PRUEBA_SIN"], os.environ["PRUEBA_SIN_COPIA"], os.environ["PRUEBA_SIN_SEGUNDA"] = C["sin"], "1", "" if "ecy_" in C["sin"] else "1"
    os.chdir(RAIZ)
    sys.path.insert(0, RAIZ)
    import pandas as pd
    import grabadora
    D = pd.Timestamp(fecha or C.get("dia")) if fecha or C.get("dia") else None
    if D is not None:
        grabadora.ahora = lambda: (D + pd.Timedelta(days=1, hours=8)).tz_localize("Europe/Madrid").tz_convert("UTC")
    import diagnosticador as g
    import reglas
    import verificacion
    V_ = g.ULTIMO_VIERNES

    def corta(nombre, a, x):
        """Lo que se sabía ese día: cada dato, desde que se publica."""
        if not isinstance(getattr(x, "index", None), pd.DatetimeIndex) or fecha and a[:1] == ("CPIAUCSL",):      # el IPC entero pasa el umbral de 2018 a dinero de cada fecha
            return x
        s = x.sort_index()
        i = s.index
        sale = (i + pd.offsets.QuarterEnd(0) + pd.Timedelta(days=72) if "Z.1" in nombre else i + pd.Timedelta(days=38) if a[:1] == ("SAHMREALTIME",) else i + pd.Timedelta(days=48) if a[:1] == ("CPIAUCSL",) else
                i + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31) if "Shiller" in nombre else i)
        s = s[sale <= D]
        return s if len(s) else None

    def cambia(nombre, a, x):
        if x is None or fecha:
            return x
        sid = a[0] if a and isinstance(a[0], str) else ""
        if sid == "SAHMREALTIME" and "sahm" in C:
            x = x.copy()
            x.iloc[-1] = C["sahm"]
        if sid == "CPIAUCSL" and "infla" in C:                      # los cuatro últimos meses suben lo que haga falta para que la inflación gane esos puntos en 6 meses
            x = x.dropna().copy()
            y = x.resample("MS").last().interpolate(limit_area="inside")
            if "infla_desde" in C:                                  # y seis meses antes estaba ahí: hasta entonces baja poco a poco, y se queda abajo
                z = (1 + C["infla_desde"] / 100) * y.iloc[-19] / y.iloc[-7]
                x = y
                for k in range(1, 13):
                    x.iloc[-k] *= z ** (min(13 - k, 6) / 6)
                y = x.copy()
            falta = (1 + (y / y.shift(12) - 1).shift(6).iloc[-1] + C["infla"] / 100) * y.shift(12).iloc[-1] / y.iloc[-1]
            for k in range(1, 5):
                x.iloc[-k] *= falta ** ((5 - k) / 4)
        if sid in ("BOGZ1FA653064100Q", "BOGZ1FA563064100Q") and "flujos" in C:
            x = x.copy()
            x.iloc[-1] = C["flujos"] * 2000
        if sid == "NFCI" and "liquidez" in C:
            x = x.copy()
            x.iloc[-1] = x.iloc[-20:].min() - 0.5 if C["liquidez"] else x.iloc[-20:].max() + 0.5
        if sid == "WALCL" and "liquidez" in C:
            x = x.copy()
            x.iloc[-3:] = x.iloc[-3:] * (1.3 if C["liquidez"] else 0.75)
        if sid == "BAA10Y" and C.get("credito"):                    # sube de golpe y empieza a bajar
            x = x.copy()
            f, base = x.index[-1], float(x.iloc[-300:].median())
            for k, m in ((70, 1.3), (63, 1.6), (56, 1.9), (49, 2.0), (42, 1.95), (35, 1.8), (28, 1.6), (21, 1.5), (14, 1.4), (7, 1.35)):
                x[x.index > f - pd.Timedelta(days=k)] = base * m
        if "Shiller" in nombre and C.get("panico"):                 # y la bolsa barata esos meses
            x = x.copy()
            x.loc[x["ECY"].dropna().index[-5:-1], "ECY"] = [2.6, 4.0, 4.2, 2.6]
        if "Shiller" in nombre and "ecy" in C:
            x = x.copy()
            for k, m in enumerate(reversed(x["ECY"].dropna().index[-5:])):      # sin saltos imposibles: si es muy alto, sube 1,5 puntos al mes
                x.loc[m, "ECY"] = max(C["ecy"] - 1.5 * k, x.loc[m, "ECY"]) if k else C["ecy"]
        if sid == "VIX" and C.get("panico"):                         # seis semanas de miedo, hace dos meses
            x = x.copy()
            x[(x.index > V_ - pd.Timedelta(weeks=9)) & (x.index <= V_ - pd.Timedelta(weeks=3))] = 45.0
        if sid == "VIX" and "vix" in C:
            x = x.copy()
            x.iloc[-8:] = C["vix"]
        if nombre.startswith("Precio SPY") and ("spy" in C or "suelo" in C):
            x = precio_cambiado(x)
        return x

    def tramos():
        """[(desde, hasta, % de empresas, por cuánto se multiplica el precio)] del suelo del caso."""
        s = C["suelo"]
        return [(V_ - pd.Timedelta(weeks=a), V_ - pd.Timedelta(weeks=s[k + 1][0]) if k + 1 < len(s) else None, m, p) for k, (a, m, p) in enumerate(s)]

    def precio_cambiado(x):
        x = x.copy()
        if "spy" in C:
            x[x.index > x.index[-1] - pd.Timedelta(days=9)] *= C["spy"]
        for a, b, _, p in tramos() if "suelo" in C else ():
            x[(x.index > a) & (x.index <= b if b is not None else True)] *= p
        return x
    _amplitud = g.actualizar_amplitud

    def inventada(a):
        """La amplitud con lo que pide el caso. Con fechas: los mismos días en los que cambia el precio."""
        dias = a.index > V_ - pd.Timedelta(days=9)
        if C.get("amplitud") == "falta":
            return a[~dias]
        a = a.copy()
        if "amplitud" in C:
            a.loc[dias, "m50"] = C["amplitud"]
        for d1, d2, m, _ in tramos() if "suelo" in C else ():
            a.loc[(a.index > d1) & (a.index <= d2 if d2 is not None else True), "m50"] = float(m)
        return a
    if "amplitud" in C or "suelo" in C:                             # también en el histórico del que la web lee lo anterior a 12-2026
        base = inventada(pd.read_csv(g.AMPLITUD_BASE, parse_dates=["fecha"]).set_index("fecha"))
        g.AMPLITUD_BASE = os.path.join(tempfile.mkdtemp(), "amplitud.csv")
        base.to_csv(g.AMPLITUD_BASE)

    def amplitud(ult):
        """La amplitud como si la web la guardara desde 1996 y hasta ese día, y cambiada si el caso lo pide."""
        a = _amplitud(ult)
        if D is not None:
            h = pd.read_csv(os.path.join(AQUI, "amplitud_1996.csv"), parse_dates=["fecha"]).set_index("fecha")
            h["fuente"] = "EODData"
            a = h if a is None else pd.concat([h[~h.index.isin(a.index)], a]).sort_index()
            a = a[a.index <= D]
        a = inventada(a)
        if C.get("amplitud_propia"):
            a.iloc[-C["amplitud_propia"]:, a.columns.get_loc("fuente")] = "cálculo propio (Yahoo Finance)"
        return a
    g.actualizar_amplitud = amplitud
    if C.get("fondos"):
        fuentes_simuladas(C["fondos"], g.HOY - pd.Timedelta(days=1))
        _leer, propios = g.leer_hist, {g.FONDOS_B100[f]["archivo"] for f in FONDOS}      # sin su histórico de verdad: no puede cuadrar con valores inventados
        g.leer_hist = lambda nombre, clave=None: pd.DataFrame() if nombre in propios else _leer(nombre, clave)
    _seguro = g.seguro

    def seguro(nombre, fn, *a, **k):
        x = _seguro(nombre, fn, *a, **k)
        return cambia(nombre, a, corta(nombre, a, x) if D is not None and x is not None else x)
    g.seguro = seguro

    class Precios(dict):                                            # los cierres sin ajustar de cada fondo
        def __setitem__(self, t, s):
            s = s[s.index <= D] if D is not None else s
            ya = t in self and len(self[t]) and self[t].index[-1] in s.index and s[self[t].index[-1]] == self[t].iloc[-1]          # ya cambiado
            if t == "SPY" and ("spy" in C or "suelo" in C) and len(s) and not ya:      # con estos se mide la media de 40 semanas
                s = precio_cambiado(s)
            super().__setitem__(t, s)
    g.BRUTO = Precios()
    if "precio" in C.get("sin", ""):                                # tampoco la copia de los precios
        _copia = g.copia_precios_leer
        g.copia_precios_leer = lambda: {t: x for t, x in _copia().items() if t != "SPY"}
    if D is not None:
        g.al_archivo = lambda k, n, s: s                            # el archivo propio llega hasta hoy
    for r_ in C.get("rompe", ()):
        def _roto(*a, _n=r_, **k):
            raise ValueError("fallo provocado en " + _n)
        m_, n_ = r_.split(".") if "." in r_ else (None, r_)
        setattr(getattr(g, m_) if m_ else g, n_, _roto)
    if fecha:                                                       # la subida de la inflación, con lo que se había publicado ese día
        hasta = lambda s: s[s.index + pd.Timedelta(days=48) <= D] if s is not None else s
        _si, _cal2 = g.subida_inflacion, verificacion.subida_inflacion
        g.subida_inflacion = lambda s: _si(hasta(s))
        verificacion.subida_inflacion = lambda s: _cal2([(d, x) for d, x in s if pd.Timestamp(d) + pd.Timedelta(days=48) <= D])
    if C.get("cambia_segundo"):
        _cal = verificacion.calcular

        def otro(*a, **k):
            r = _cal(*a, **k)
            r["aviso"] = not r["aviso"]
            return r
        verificacion.calcular = otro
    ruta = "datos/estrategia.json"
    os.makedirs("datos", exist_ok=True)
    for x in (ruta, ruta.replace(".json", "_copia.json"), "datos/ordenes.json"):      # libreta inventada, registro vacío: el de verdad no puede casar con ella
        if os.path.exists(x):
            os.remove(x)
    v = g.ULTIMO_VIERNES
    if "venta" in C or "mes" in C or C.get("libreta") == "copia":
        lib = reglas.libreta_nueva()
        antes = reglas.avanzar(lib["estado"], C.get("mes", v - pd.offsets.MonthBegin(1) - pd.Timedelta(days=3)), False, False, 10, 2.0, 10, True)       # la revisión anterior, sin nada que hacer
        lib["inicio"] = lib["estado"] = {**antes, "venta": C.get("venta", {"fase": "normal"})}
        reglas.guardar_libreta(ruta.replace(".json", "_copia.json") if C.get("libreta") == "copia" else ruta, lib)
    if C.get("libreta"):
        with open(ruta, "w", encoding="utf-8") as f:
            f.write('{"entradas": [["2026-12-18", false, fal')
    return g, C.get("espera", {}), fecha


def revisa(g, caso, espera, fecha):
    """Lo que ha decidido la web, frente a lo que se espera y frente a las reglas aplicadas aparte. Devuelve los fallos."""
    import reglas
    R, mal = g.RESULTADO, []
    idx, txt = open("docs/index.html", encoding="utf-8").read(), open("docs/resumen.txt", encoding="utf-8").read()
    import html
    plano = html.unescape(re.sub(r"<[^>]+>", "", idx))
    for a, b, c in R["toca"]:                                         # las órdenes están en la página y en el texto, enteras
        if c not in plano or f"{a}: {b}" not in txt or c not in txt:
            mal.append(f"la orden «{a}: {b}» no está entera en la página o en el texto")
    if espera.get("sin_ordenes"):
        if any(b != reglas.FALTA for _, b, _ in R["toca"]):
            mal.append(f"tendría que decir que no se puede decidir y dice {R['toca']}")
    else:                                                             # las mismas órdenes que salen de aplicar las reglas al segundo cálculo
        V = R["verif"]
        if caso not in ("no_coincide", "sin_segundo"):
            for k, a, b in (("ECY", R["ecy"], V.get("ecy")), ("aviso", R["aviso"], V.get("aviso")), ("puntos", R["punt"], V.get("puntos")), ("puntos máximos", R["punt_max"], V.get("puntos_max")), ("suelo", R["suelo"], V.get("suelo")),
                            ("dólar", R["dolar"], V.get("dolar"))):
                if a != b and not (isinstance(a, float) and b is not None and abs(a - b) < 1e-6):
                    mal.append(f"{k}: la web da {a} y el segundo cálculo {b}")
            if g.NO_COINCIDE and "avisa" not in espera:
                mal.append(f"no coinciden los dos cálculos: {g.NO_COINCIDE}")
        toca = reglas.que_toca(R["hoy"], R["viernes"], R["ecy"], R["punt"], R["punt_max"], R["suelo"], R["falta_c"], R["aviso"], R["falta_av"], R["sahm"], R["dist"], R["dolar"], R["estado"], R["corto"], R["sobre"], R["infla"], R["nivel"])
        if toca != R["toca"]:
            mal.append("las órdenes de la página no son las de las reglas")
    for k, x in espera.items():
        if k == "avisa":
            if x not in txt.split("DETECTOR DE FALLOS", 1)[-1]:
                mal.append(f"el detector de fallos no avisa de «{x}»")
        elif k == "senales":
            mal += [f"{n}: se esperaba {y} y la web decide {R['senales'].get(n)}" for n, y in x.items() if R["senales"].get(n) != y]
        elif k != "sin_ordenes" and R.get(k) != x:
            mal.append(f"{k}: se esperaba {x} y la web decide {R.get(k)}")
    C = SITUACIONES.get(caso, {})
    if C.get("fondos"):
        mal += revisa_fondos(C["fondos"], idx, g.HOY - datetime.timedelta(days=1))
    hay = [(a, c) for a, b, c in R["toca"] if b == "SÍ" and a != "Parte especulativa"]
    if "orden" in C and not any(a == C["orden"][0] and c.startswith(C["orden"][1]) for a, c in hay):
        mal.append(f"no da la orden «{C['orden'][0]}: {C['orden'][1]}…» sino {hay}")
    if C.get("sin_orden") and hay:
        mal.append(f"no tendría que ordenar nada y ordena {hay}")
    if fecha:
        with open(os.path.join(AQUI, "senales.csv"), encoding="utf-8") as f:
            s = next(x for x in csv.DictReader(f) if x["viernes"] == fecha)
        av = (float(s["sahm"]) >= 0.5 or float(s["infla6"]) >= 2.5 and float(s["infla"]) > 3) and s["bajo40"] == "1"
        for k, a, b in [("aviso", R["aviso"], av), ("puntos", R["punt"], int(s["puntos"])), ("ECY", round(R["ecy"] or -99, 4), float(s["ecy"])), ("sobre su media", R["sobre"], s["bajo40"] == "0")] + [(n, R["senales"].get(n), int(s[k]) if n == REC else s[k] == "1") for k, n in SENAL.items()]:
            if a is None and not b:                             # esa serie aún no existía
                continue
            if a != b:
                mal.append(f"{k}: la web decide {a} y la simulación {b}")
    if not espera.get("sin_ordenes") and caso not in ("sin_segundo",) and [x for x in g.PARTES_ROTAS] and not fecha:
        mal.append(f"partes con error: {g.PARTES_ROTAS[:3]}")
    if re.search(r"\bnan\b|\bNone\b|\bNaT\b", re.sub(r"<(script|style)\b.*?</\1>", " ", idx, flags=re.S)):
        mal.append("la página enseña un dato vacío (nan o None)")
    return mal


def uno(caso):
    g, espera, fecha = prepara(caso)
    g.main()
    try:
        g.grabadora.cerrar(g._INI)
    except BaseException:  # noqa
        pass
    mal = revisa(g, caso, espera, fecha)
    if os.path.exists("docs/manual.html"):
        mal.append("se publica el plan manual: el autor no lo quiere en la web")
    os.makedirs("salida", exist_ok=True)
    if not fecha:
        for a, b in (("index.html", ".html"), ("resumen.txt", ".txt")):
            shutil.copy(f"docs/{a}", f"salida/{caso}{b}")
    json.dump({"caso": caso, "mal": mal, "toca": g.RESULTADO.get("toca")}, open(f"salida/{caso}.json", "w", encoding="utf-8"), ensure_ascii=False)


def en_su_carpeta(caso):
    """Cada caso, en una copia del programa: se escriben docs/ y datos/."""
    with tempfile.TemporaryDirectory() as d:
        w = os.path.join(d, "w")
        shutil.copytree(RAIZ, w, ignore=shutil.ignore_patterns(".git", "grabacion", "salida", "__pycache__"))
        os.symlink(os.path.join(RAIZ, "grabacion"), os.path.join(w, "grabacion"))
        r = subprocess.run([sys.executable, "pruebas/escenarios.py", caso], capture_output=True, text=True, cwd=w, env={**os.environ, "PYTHONHASHSEED": "0"})
        try:
            with open(os.path.join(w, "salida", caso + ".json"), encoding="utf-8") as f:
                mal = json.load(f)["mal"]
            for x in os.listdir(os.path.join(w, "salida")):
                shutil.copy(os.path.join(w, "salida", x), os.path.join(RAIZ, "salida", x))
        except Exception:  # noqa
            mal = ["la web no se ha podido hacer: " + (r.stderr or r.stdout)[-700:]]
        if r.returncode and not mal:
            mal = [f"el programa ha acabado con error ({r.returncode}): " + r.stderr[-500:]]
        falta = os.path.join(w, "rehacer_faltan.txt")
        return caso, mal, len(set(open(falta, encoding="utf-8"))) if os.path.exists(falta) else 0


def varios(casos):
    os.makedirs(os.path.join(RAIZ, "salida"), exist_ok=True)
    peor = 0
    with ThreadPoolExecutor(max_workers=int(os.environ.get("A_LA_VEZ", "3"))) as ex:
        for c, mal, falta in ex.map(en_su_carpeta, casos):
            print(f"{'BIEN' if not mal else 'MAL '} {c}" + (f" ({falta} descargas que no estaban grabadas)" if falta else ""), flush=True)
            for x in mal[:8]:
                print("     ·", x[:600], flush=True)
            peor += bool(mal)
    print(f"{len(casos)} casos, {peor} con fallos")
    return peor


if __name__ == "__main__":
    que = sys.argv[1]
    if que in ("situaciones", "historia"):
        shutil.rmtree(os.path.join(RAIZ, "salida"), ignore_errors=True)
        sys.exit(1 if varios(list(SITUACIONES) if que == "situaciones" else FECHAS) else 0)
    uno(que)
