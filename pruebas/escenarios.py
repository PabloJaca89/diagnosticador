"""LA WEB ENTERA, CON LOS DATOS GRABADOS DE LA ÚLTIMA ACTUALIZACIÓN (0 consultas), en situaciones distintas de la de hoy.

  python pruebas/escenarios.py situaciones      hace la web con los datos cambiados (peligro, burbuja, compra, datos que faltan, errores…)
  python pruebas/escenarios.py historia         hace la web «como si fuera» un sábado del pasado y compara lo que decide con pruebas/senales.csv
  python pruebas/escenarios.py CASO             uno solo
Las páginas quedan en salida/ para revisarlas con pruebas/paginas.py. Necesita la grabación (grabacion/) y REHACER=1.
"""
import csv
import datetime
import itertools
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
# «cape»: el que tiene que salir ese viernes, más o menos · «curva»: (hace cuántos meses, cuánto): la curva de tipos de ese mes entero · «cuentas»: los meses que ya iban ordenados · «mes»: la última revisión, sin nada que hacer
# «datos»: lo que decide (reglas.DATOS), en «espera»
HUN, REC, TEN, CAP = "Hundimiento de la bolsa", "Recuperación tras el hundimiento", "Tendencia (S&P 500 sobre su media de 40 semanas)", "Capitulación a largo"
# Un suelo con la forma de los de verdad: (semanas antes del viernes con el que se decide, ese día y los siguientes: % de empresas sobre su media de 50 sesiones, precio del S&P 500 entre el real)
suelo = lambda m, ahora=1.0, hace=10, rec=5: {"suelo": ((hace + 1, 35, .9), (hace, 12, .79), (hace - 2, 45, .85), (rec + 1, 65, (.85 + ahora) / 2), (rec, m, ahora), (rec - 1, 60, ahora))}
# Como en mayo de 2020: ha subido más de un 15 % desde su mínimo y sigue por debajo de su media. El precio ya no cambia en el último mes de Shiller: si no, el bono que casa con ese CAPE daría un salto imposible
BAJO_SU_MEDIA = {"suelo": ((15, 35, .78), (14, 12, .60), (12, 45, .66), (10, 65, .74), (9, 70, .80))}
FED_ = {"fed": 8, "infla": 0.0, "infla_desde": 1.0}          # la Fed aumenta su balance un 8 % en 4 semanas, con la inflación en el 1 %
C40 = suelo(88)                                             # suelo completo (hundimiento, recuperación y tendencia); y, además, el S&P 500 ha subido más de un 15 % desde su mínimo: el suelo, con las dos señales
# Muchos meses de caída y un suelo que solo ve el panel: desde el mínimo, el S&P 500 no llega a subir un 15 %. m: el % de empresas sobre su media de 50 sesiones cuando más se recupera
solo_panel = lambda m: {"suelo": ((46, 40, .86), (38, 40, .87), (33, 40, .78), (29, 40, .77), (18, 40, .75), (11, 30, .74), (10, 12, .70), (8, 45, .75), (6, 65, .77), (5, m, .815), (4, 60, .815))}
PV = {"dia": "2026-12-04"}
NADA = {"sahm": 0.1}                                         # ninguna alarma
PARO, INFLA, CURVA, BAJA, SUBE = {"sahm": 0.6}, {"infla": 3.0}, {"curva": (2, -0.2)}, {"spy": 0.8}, {"spy": 1.1}      # las tres alarmas, y el S&P 500 por debajo o por encima de su media de 40 semanas
BARATA, INTERMEDIA, CARA, MUY_CARA = {"ecy": 2.8, "cape": 27}, {"ecy": 1.8, "cape": 27.5}, {"ecy": 1.8, "cape": 32}, {"ecy": 1.2, "cape": 27.5}      # con los datos de ese día, burbuja: ECY 0,75 y CAPE 38
SIN_SHILLER = "shiller,ecy_github,ecy_propio"
VENDE1, VENDE2 = "Vende indexación por la mitad de lo que suman la indexación y ANTIFRÁGIL", "Vende toda la indexación que te quede y pásala a ANTIFRÁGIL (2.º de 2)"
SEXTO, COMPRA1 = "Pasa un sexto de tus fondos de indexación a ANTIFRÁGIL (mes 1 de 6)", "Pasa un tercio de ANTIFRÁGIL a la indexación (mes 1 de 3)"
MITAD, RESTO = "Pasa la mitad de ANTIFRÁGIL a la indexación (mes 1 de 2)", "Pasa todo lo que quede en ANTIFRÁGIL a la indexación (mes 2 de 2)"
SOBRA = "Pasa a ANTIFRÁGIL un cuarto de lo que sobra en la indexación (mes 1 de 4)"
SITUACIONES = {
    "hoy": {},
    # --- la señal de Zweig, solo consulta: no cambia los 8 indicios ni ninguna orden
    "zweig_salta": {"zweig": "salta"},
    "zweig_plazo": {"zweig": "plazo"},
    "zweig_falta": {"zweig": "falta"},
    # --- peligro
    "peligro_paro": {**PV, **PARO, **BAJA, "zweig": "salta", "espera": {"tramo": "burbuja", "peligro": True, "datos": {"paro": True, "inflacion": False, "curva": False, "bajo": True}}, "orden": VENDE1},
    "peligro_inflacion": {**PV, **NADA, **INFLA, **BAJA, "espera": {"peligro": True, "datos": {"paro": False, "inflacion": True, "curva": False}}, "orden": VENDE1},
    "peligro_curva": {**PV, **NADA, **CURVA, **BAJA, "espera": {"peligro": True, "datos": {"paro": False, "inflacion": False, "curva": True}}, "orden": VENDE1},
    "peligro_curva_antigua": {**PV, **NADA, "curva": (12, -0.5), **BAJA, "espera": {"peligro": True, "datos": {"curva": True}}, "orden": VENDE1},      # noviembre-diciembre de 2025: aún cuenta
    "curva_caducada": {**PV, **NADA, "curva": (14, -0.5), **BAJA, "espera": {"peligro": False, "datos": {"curva": False}}, "orden": SEXTO},      # más de 12 meses: ya no
    "peligro_segundo": {**PV, **PARO, **BAJA, "cuentas": {"ventas": 1}, "espera": {"peligro": True}, "orden": VENDE2},
    "peligro_tercero": {**PV, **PARO, **BAJA, "cuentas": {"ventas": 2}, "espera": {"peligro": True}, "sin_orden": True},
    "peligro_a_mitad": {"dia": "2026-12-18", **PARO, **BAJA, "mes": "2026-12-04", "espera": {"peligro": True}, "sin_orden": True},
    "peligro_cara": {**PV, **CARA, **PARO, **BAJA, "espera": {"tramo": "cara", "peligro": True, "ecy": 1.8}, "orden": VENDE1},
    "peligro_intermedia_una": {**PV, **INTERMEDIA, **PARO, **BAJA, "espera": {"tramo": "intermedia", "peligro": False}, "sin_orden": True},      # con la bolsa intermedia o barata hacen falta dos
    "peligro_intermedia_dos": {**PV, **INTERMEDIA, **PARO, **INFLA, **BAJA, "espera": {"tramo": "intermedia", "peligro": True}, "orden": VENDE1},
    "peligro_barata_una": {**PV, **BARATA, **PARO, **BAJA, "espera": {"tramo": "barata", "peligro": False, "ecy": 2.8, "datos": {"fase": "bajista", "fed": False}}, "sin_orden": True},      # y con una alarma no se adelanta la compra
    "peligro_barata_dos": {**PV, **BARATA, **PARO, **CURVA, **BAJA, "espera": {"tramo": "barata", "peligro": True, "datos": {"fase": "bajista"}}, "orden": VENDE1},
    "peligro_barata_suelo": {**PV, **BARATA, **PARO, **CURVA, **BAJO_SU_MEDIA, "espera": {"tramo": "barata", "peligro": False, "datos": {"paro": True, "curva": True, "bajo": True, "fase": "suelo"},
                             "dice": "Con la bolsa barata y con suelo no se vende: es justo lo que hace falta para comprar."}, "orden": COMPRA1},      # con suelo no se vende: se compra
    "peligro_barata_suelo_segundo": {**PV, **BARATA, **PARO, **CURVA, **BAJO_SU_MEDIA, "cuentas": {"ventas": 1, "abaratada": True}, "espera": {"peligro": False, "datos": {"bajo": True, "fase": "suelo"}}, "orden": COMPRA1},      # vendida la mitad, el resto ya no se vende
    "peligro_barata_fase_dudosa": {**PV, **BARATA, **INFLA, **CURVA, "sin": "sahm", "suelo": ((11, 35, .90), (10, 25, .82), (9, 35, .86), (8, 60, .93), (7, 65, .96), (5, 60, .97), (4, 60, .96), (3, 60, 1.0), (2, 60, .97), (1, 55, .95)),
                                   "espera": {"tramo": "barata", "peligro": None, "datos": {"paro": None, "bajo": True, "fase": None}}, "sin_orden": True},      # cayó un 19 % sin que se sepa si había alguna alarma: puede haber suelo o solo una corrección superada
    "peligro_intermedia_suelo": {**PV, **INTERMEDIA, **PARO, **CURVA, **BAJO_SU_MEDIA, "cuentas": {"compras": 1, "abaratada": True}, "espera": {"tramo": "intermedia", "peligro": True, "datos": {"bajo": True, "fase": "suelo"}}, "orden": VENDE1},      # si ya no está barata, con suelo también se vende
    "peligro_en_5": {**PV, "ecy": 5.0, "cape": 27, **PARO, **INFLA, **BAJA, "espera": {"tramo": "barata", "peligro": True, "ecy": 5.0}, "orden": VENDE1},
    "peligro_muy_barata": {**PV, "ecy": 5.3, "cape": 27, **PARO, **INFLA, **CURVA, **BAJA, "espera": {"tramo": "muy barata", "peligro": False, "ecy": 5.3}, "sin_orden": True},      # con el ECY por encima de 5 no se vende nunca
    "peligro_corta_compra": {**PV, **INTERMEDIA, **PARO, **INFLA, **BAJA, "cuentas": {"compras": 1, "abaratada": True}, "espera": {"peligro": True}, "orden": VENDE1},
    "peligro_sin_ecy": {**PV, **PARO, **BAJA, "sin": SIN_SHILLER, "espera": {"peligro": None, "tramo": None, "ecy": None, "datos": {"cape": None}}, "sin_orden": True},      # podría estar muy barata
    # --- las alarmas, en sus límites
    "inflacion_casi": {**PV, **NADA, **BAJA, "infla": 2.4, "espera": {"peligro": False, "datos": {"inflacion": False}}, "orden": SEXTO},
    "inflacion_poca": {**PV, **NADA, **BAJA, "infla": 2.8, "infla_desde": 0.0, "espera": {"peligro": False, "datos": {"inflacion": False}}, "orden": SEXTO},      # sube mucho, pero no pasa del 3 %
    "alarmas_arriba": {**PV, **PARO, **INFLA, **CURVA, **SUBE, "espera": {"peligro": False, "datos": {"bajo": False}}, "orden": SEXTO},      # las tres encendidas, pero el S&P 500 está por encima de su media
    # --- burbuja y bolsa muy cara
    "burbuja": {**PV, **NADA, "espera": {"tramo": "burbuja", "peligro": False}, "orden": SEXTO},
    "burbuja_quinto": {**PV, **NADA, "cuentas": {"sextos": 4}, "espera": {"tramo": "burbuja"}, "orden": "Pasa la mitad de lo que te quede en tus fondos de indexación a ANTIFRÁGIL (mes 5 de 6)"},
    "burbuja_ultimo": {**PV, **NADA, "cuentas": {"sextos": 5}, "espera": {"tramo": "burbuja"}, "orden": "Pasa toda la indexación que te quede a ANTIFRÁGIL (mes 6 de 6)"},
    "burbuja_terminada": {**PV, **NADA, "cuentas": {"sextos": 6}, "espera": {"tramo": "burbuja"}, "sin_orden": True},
    "burbuja_curva": {**PV, **NADA, **MUY_CARA, "curva": (8, -0.5), **SUBE, "espera": {"tramo": "burbuja", "peligro": False}, "orden": SEXTO},      # el CAPE no llega a 30, pero lo confirma la curva
    "muy_cara": {**PV, **NADA, **MUY_CARA, "espera": {"tramo": "muy cara", "ecy": 1.2}, "orden": SOBRA},
    "muy_cara_cape": {**PV, **NADA, "ecy": 2.8, "cape": 38, "espera": {"tramo": "muy cara", "ecy": 2.8}, "orden": SOBRA},      # con el CAPE en 35 o más, muy cara diga lo que diga el ECY
    "muy_cara_ultimo": {**PV, **NADA, **MUY_CARA, "cuentas": {"bajadas": 3}, "espera": {"tramo": "muy cara"}, "orden": "Pasa a ANTIFRÁGIL todo lo que siga sobrando en la indexación (mes 4 de 4)"},
    "muy_cara_vendida": {**PV, **NADA, **MUY_CARA, "cuentas": {"ventas": 1}, "espera": {"tramo": "muy cara"}, "sin_orden": True},
    "cara": {**PV, **NADA, **CARA, "espera": {"tramo": "cara"}, "sin_orden": True},
    "intermedia": {**PV, **NADA, **INTERMEDIA, "espera": {"tramo": "intermedia"}, "sin_orden": True},
    # --- compra
    "barata": {**PV, **NADA, **BARATA, **BAJA, "espera": {"tramo": "barata", "peligro": False, "datos": {"fase": "bajista"}}, "orden": COMPRA1},      # tendencia bajista sin suelo y sin alarmas: solo el primer tercio
    "barata_espera": {**PV, **NADA, **BARATA, **BAJA, "cuentas": {"compras": 1, "abaratada": True}, "espera": {"tramo": "barata", "datos": {"fase": "bajista"}}, "sin_orden": True},
    "fed_adelanta": {**PV, **BARATA, **PARO, **BAJA, **FED_, "espera": {"tramo": "barata", "peligro": False, "datos": {"fase": "bajista", "fed": True}, "dice": "la Fed está metiendo dinero de golpe con la inflación baja"}, "orden": COMPRA1},      # con una alarma encendida
    "fed_solo_uno": {**PV, **BARATA, **PARO, **BAJA, **FED_, "cuentas": {"compras": 1, "abaratada": True}, "espera": {"datos": {"fase": "bajista", "fed": True}}, "sin_orden": True},      # y solo el primer tercio
    "fed_con_inflacion": {**PV, **BARATA, **PARO, **BAJA, "fed": 8, "espera": {"datos": {"fase": "bajista", "fed": False}}, "sin_orden": True},      # la inflación no está por debajo del 3 %
    "fed_poco": {**PV, **BARATA, **PARO, **BAJA, **FED_, "fed": 3, "espera": {"datos": {"fase": "bajista", "fed": False}}, "sin_orden": True},
    "sin_fed": {**PV, **BARATA, **PARO, **BAJA, "infla": 0.0, "infla_desde": 1.0, "sin": "balance de la fed", "espera": {"peligro": False, "datos": {"fase": "bajista", "fed": None}}, "sin_orden": True},      # de ella depende el primer tercio
    "sin_fed_da_igual": {**PV, **NADA, **BARATA, **BAJA, "sin": "balance de la fed", "espera": {"datos": {"fase": "bajista"}}, "orden": COMPRA1},
    # --- sin tendencia bajista: la bolsa abaratada se compra si las tres alarmas están apagadas
    "compra_alcista": {**PV, **NADA, **BARATA, **SUBE, "espera": {"datos": {"fase": "normal"}, "dice": "No hay tendencia bajista, así que no hay suelo que esperar"}, "orden": COMPRA1},
    "compra_correccion": {**PV, **NADA, **BARATA, "espera": {"datos": {"fase": "correccion"}}, "orden": COMPRA1},
    "compra_superada": {**PV, **NADA, **BARATA, "spy": 1.02, "espera": {"datos": {"fase": "superada"}}, "orden": COMPRA1},
    "compra_superada_alarma": {**PV, **PARO, **BARATA, "spy": 1.02, "espera": {"datos": {"fase": "superada"}}, "sin_orden": True},      # con una alarma no se empieza
    "compra_empezada_alarma": {**PV, **PARO, **INTERMEDIA, **SUBE, "cuentas": {"compras": 1, "abaratada": True}, "espera": {"datos": {"fase": "normal"}, "dice": "La compra ya está empezada y se termina"},
                               "orden": "Pasa la mitad de lo que quede en ANTIFRÁGIL a la indexación (mes 2 de 3)"},      # pero la empezada se termina
    "burbuja_superada": {**PV, **NADA, "spy": 1.02, "espera": {"tramo": "burbuja", "datos": {"fase": "superada"}}, "orden": SEXTO},      # en burbuja no se compra
    # --- en qué fase está
    "caida_del_17": {**PV, **NADA, **INTERMEDIA, "spy": .89, "espera": {"datos": {"fase": "correccion"}}, "sin_orden": True},
    "caida_del_17_con_alarma": {**PV, **PARO, **INTERMEDIA, "spy": .89, "espera": {"datos": {"fase": "bajista"}}, "sin_orden": True},
    "caida_del_17_sin_saber": {**PV, **INTERMEDIA, "spy": .89, "sin": "sahm", "cuentas": {"abaratada": True}, "espera": {"datos": {"paro": None, "fase": None}}, "sin_orden": True},
    "suelo_falso": {**PV, **NADA, **INTERMEDIA, "suelo": ((11, 35, .9), (10, 15, .78), (8, 45, .85), (6, 65, .93), (4, 60, .9), (2, 20, .8)), "cuentas": {"abaratada": True}, "espera": {"datos": {"fase": "bajista"}}, "sin_orden": True},      # subió más del 15 % y ha perdido el mínimo
    "compra_completo": {**PV, "zweig": "plazo", **NADA, **INTERMEDIA, **C40, "cuentas": {"abaratada": True}, "espera": {"suelo": True, "punt": 60, "datos": {"fase": "confirmado"}, "senales": {HUN: True, REC: 15, TEN: True}, "dice": "Lo dan las dos señales: la subida, un"}, "orden": MITAD},      # las dos señales: en 2 meses
    "compra_rebote": {**PV, **NADA, **INTERMEDIA, **suelo(70), "cuentas": {"abaratada": True}, "espera": {"suelo": False, "datos": {"fase": "suelo"}, "senales": {HUN: True, REC: 0}, "dice": "El panel todavía no lo confirma."}, "orden": COMPRA1},      # sin el suelo completo, basta la subida del 15 %
    "compra_rebote_segunda": {**PV, **NADA, **INTERMEDIA, **suelo(70), "cuentas": {"compras": 1, "abaratada": True}, "espera": {"datos": {"fase": "suelo"}}, "orden": "Pasa la mitad de lo que quede en ANTIFRÁGIL a la indexación (mes 2 de 3)"},
    "compra_una_alarma": {**PV, **PARO, **BARATA, **C40, "espera": {"tramo": "barata", "peligro": False, "datos": {"fase": "confirmado"}}, "orden": MITAD},      # con suelo, una alarma no frena la compra
    "compra_dos_alarmas": {**PV, **PARO, **CURVA, **BARATA, **C40, "espera": {"tramo": "barata", "peligro": False, "datos": {"fase": "suelo"}}, "orden": COMPRA1},      # con dos, el panel ya no confirma: queda la subida
    "compra_sin_abaratar": {**PV, **NADA, **INTERMEDIA, **C40, "espera": {"datos": {"fase": "confirmado"}}, "sin_orden": True},      # hay suelo, pero la bolsa no se ha abaratado
    "compra_segunda": {**PV, **NADA, **INTERMEDIA, **C40, "cuentas": {"compras": 1, "rapida": True, "abaratada": True}, "espera": {"datos": {"fase": "confirmado"}}, "orden": RESTO},
    "compra_se_acelera": {**PV, **NADA, **INTERMEDIA, **C40, "cuentas": {"compras": 1, "abaratada": True}, "espera": {"datos": {"fase": "confirmado"}}, "orden": RESTO},      # iba un tercio con una señal y ha llegado la otra
    "compra_se_para": {**PV, **PARO, **BARATA, **BAJA, "cuentas": {"compras": 1, "rapida": True, "abaratada": True}, "espera": {"datos": {"fase": "bajista"}, "dice": "La compra va por el mes 1 de 2. Este mes se espera"}, "sin_orden": True},
    "compra_tercera": {**PV, **NADA, **CARA, **C40, "cuentas": {"compras": 2, "abaratada": True}, "espera": {"tramo": "cara", "datos": {"fase": "confirmado"}}, "orden": "Pasa todo lo que quede en ANTIFRÁGIL a la indexación (mes 3 de 3)"},
    "compra_hecha": {**PV, **NADA, **BARATA, **C40, "cuentas": {"compras": 3, "abaratada": True, "dentro": True}, "espera": {"datos": {"fase": "confirmado"}}, "sin_orden": True},
    "compra_hecha_en_2": {**PV, **NADA, **BARATA, **C40, "cuentas": {"compras": 2, "rapida": True, "abaratada": True, "dentro": True}, "espera": {"datos": {"fase": "confirmado"}}, "sin_orden": True},
    "compra_cortada": {**PV, **NADA, **MUY_CARA, **C40, "cuentas": {"compras": 1, "abaratada": True}, "espera": {"tramo": "muy cara", "datos": {"fase": "confirmado"}}, "orden": SOBRA},
    "compra_a_mitad": {"dia": "2026-12-18", **NADA, **INTERMEDIA, **C40, "mes": "2026-12-04", "espera": {"datos": {"fase": "confirmado"}}, "sin_orden": True},
    # --- el suelo que solo da el panel
    "panel_solo": {**PV, **PARO, **BARATA, **solo_panel(88), "espera": {"peligro": False, "datos": {"paro": True, "fase": "suelo"}, "dice": "la otra señal llega con un 15 %"}, "orden": COMPRA1},      # con una alarma y sin llegar al 15 %
    "panel_solo_84": {**PV, **PARO, **BARATA, **solo_panel(84), "espera": {"peligro": False, "datos": {"fase": "bajista"}}, "sin_orden": True},      # se queda a un punto de la recuperación
    "panel_solo_dos_alarmas": {**PV, **PARO, **CURVA, **BARATA, **solo_panel(88), "espera": {"peligro": False, "datos": {"bajo": False, "fase": "bajista"}}, "sin_orden": True},      # con dos alarmas el panel no basta
    "panel_solo_dudoso": {**PV, **PARO, **BARATA, **solo_panel(84), "amplitud_propia": 40, "espera": {"datos": {"fase": "bajista"}, "dice": "Hoy no es seguro si el panel lo confirma, porque hay días dudosos: se sigue como si no."}, "sin_orden": True},      # el cálculo propio, demasiado cerca del 85 %
    # --- tendencia alcista con desgaste: solo informa, y la alarma del paro no cuenta para esto
    "desgaste_curva": {**PV, **NADA, **CURVA, **SUBE, "espera": {"datos": {"fase": "normal"}, "dice": "Hay desgaste: está encendida la alarma de la curva de tipos."}, "orden": SEXTO},
    "desgaste_paro_no": {**PV, **PARO, **SUBE, "espera": {"datos": {"paro": True, "fase": "normal"}, "no_dice": "Hay desgaste:"}, "orden": SEXTO},
    # --- el suelo completo del panel y la puntuación, que solo informa
    "suelo_panico": {**PV, "sahm": 0.6, **suelo(88, .8), "panico": True, "espera": {"suelo": True, "punt": 50, "senales": {TEN: False, CAP: True}}},      # la confirmación, por la capitulación
    "recuperacion_84": {**PV, **NADA, **INTERMEDIA, **suelo(84.9), "espera": {"suelo": False, "senales": {HUN: True, REC: 0}}, "sin_orden": True},
    "recuperacion_caducada": {**PV, **NADA, **INTERMEDIA, **suelo(88, 1.0, 14, 9), "espera": {"suelo": False, "senales": {HUN: True, REC: 0}}, "sin_orden": True},
    "recuperacion_anulada": {**PV, **NADA, **INTERMEDIA, "suelo": ((13, 35, .9), (12, 12, .79), (10, 45, .85), (7, 88, .95), (6, 60, .95), (3, 35, .9), (2, 15, .79), (1, 40, .9)), "espera": {"suelo": False, "senales": {HUN: True, REC: 0}}, "sin_orden": True},
    "recuperacion_dudosa": {**PV, **NADA, **INTERMEDIA, **suelo(84), "amplitud_propia": 40, "espera": {"suelo": None, "datos": {"fase": "suelo"}, "senales": {HUN: True, REC: None}}, "sin_orden": True},      # el cálculo propio, demasiado cerca del 85 %: el suelo lo da la subida
    "completo_dudoso": {**PV, **NADA, **INTERMEDIA, "suelo": ((11, 35, .9), (10, 12, .79), (8, 45, .82), (6, 65, .86), (5, 84, .88), (4, 60, .88)), "panico": True, "amplitud_propia": 40, "cuentas": {"abaratada": True}, "espera": {"suelo": None, "datos": {"fase": "bajista"}}, "sin_orden": True},      # no ha subido un 15 % y el panel no es seguro: sigue la tendencia bajista
    "tope_49": {**PV, **NADA, "ecy": 2.8, "cape": 27, **suelo(70), "panico": True, "flujos": -250, "liquidez": 1, "credito": True, "espera": {"punt": 49, "suelo": False, "senales": {HUN: True, REC: 0, CAP: True}}, "orden": COMPRA1},
    # --- datos que faltan
    "sin_ecy": {**PV, **NADA, "sin": SIN_SHILLER, "espera": {"ecy": None, "tramo": None}, "sin_orden": True},
    "sin_sahm": {**PV, **BAJA, "sin": "sahm", "espera": {"peligro": None, "datos": {"paro": None}}, "sin_orden": True},
    "sin_sahm_arriba": {**PV, **SUBE, "sin": "sahm", "espera": {"peligro": False, "datos": {"paro": None}}, "orden": SEXTO},      # por encima de su media no hay peligro diga lo que diga el paro
    "sin_ipc": {**PV, **NADA, **BAJA, "sin": "ipc ee. uu.", "espera": {"peligro": None, "datos": {"inflacion": None}}, "sin_orden": True},
    "sin_ipc_con_paro": {**PV, **PARO, **BAJA, "sin": "ipc ee. uu.", "espera": {"peligro": True}, "orden": VENDE1},     # sin IPC tampoco hay salidas de fondos, que son de consulta
    "sin_curva": {**PV, **NADA, **BAJA, "sin": "curva 10 años − 3 meses", "espera": {"tramo": "burbuja", "peligro": None, "datos": {"curva": None}}, "sin_orden": True},
    "sin_curva_muy_cara": {**PV, **NADA, **MUY_CARA, **SUBE, "sin": "curva 10 años − 3 meses", "espera": {"tramo": None, "peligro": False}, "sin_orden": True},      # la curva es lo que dice si es burbuja
    "sin_precio": {**PV, **PARO, "sin": "precio spy", "espera": {"peligro": None, "datos": {"bajo": None, "cape": None, "fase": None}}, "sin_orden": True},
    "sin_dolar": {**PV, **NADA, **BARATA, **BAJA, "sin": "dxy (índice", "espera": {"dolar": None}, "orden": COMPRA1},
    "sin_flujos": {"sin": "fed z.1", "liquidez": 1, **PARO, **BAJA, "espera": {"peligro": True}},
    # --- hundimiento y amplitud
    "hundimiento": {**PV, "spy": 0.8, "amplitud": 15, "espera": {"senales": {HUN: True, REC: 0}}},
    "hundimiento_sin_caida": {**PV, "spy": 1.1, "amplitud": 15, "espera": {"senales": {HUN: False, REC: 0}}},
    "caida_sin_hundimiento": {**PV, "spy": 0.8, "amplitud": 20.5, "espera": {"senales": {HUN: False, REC: 0}}},
    "sin_amplitud": {**PV, "spy": 0.8, "amplitud": "falta", "espera": {"senales": {HUN: None}}},
    "sin_amplitud_sin_caida": {**PV, "spy": 1.1, "amplitud": "falta", "espera": {"senales": {HUN: False, REC: 0}}},      # sin caída no hace falta el dato
    "amplitud_dudosa": {**PV, "spy": 0.8, "amplitud": 19.0, "amplitud_propia": 10, "espera": {"senales": {HUN: None}}},      # el cálculo propio, demasiado cerca del 20 %
    "amplitud_imposible": {**PV, "spy": 0.8, "amplitud": 0.0, "espera": {"senales": {HUN: None}, "avisa": "amplitud"}},
    # --- averías
    "libreta_danada": {"libreta": "mala", "espera": {"sin_ordenes": True}},
    "libreta_copia": {"libreta": "copia", "espera": {"avisa": "Libreta de órdenes"}},
    "no_coincide": {"cambia_segundo": True, "espera": {"datos": {"paro": None}, "avisa": "Alarma del paro"}},
    "sin_segundo": {"rompe": ["verificacion.calcular"], "espera": {"peligro": None, "tramo": None, "ecy": None, "dolar": None, "avisa": "Segundo cálculo"}},
    "dato_imposible": {"vix": 450.0, "espera": {"avisa": "VIX: valor imposible"}},
    "fondos": {"fondos": "bien", "espera": {}},                      # la vista en base 100 con cuatro fondos y cuatro cotizados simulados, de 2011 a 2025
    "fondos_mal": {"fondos": "mal", "espera": {"avisa": "Tercio Capital A"}},
    "fondos_moneda": {"fondos": "moneda", "espera": {"avisa": "UBS TIPS 10+"}},
    "errores": {"rompe": ["reglas.que_toca", "svg_medidor", "bloques.b_credito", "resumen_amplitud", "bloques.estado_html"], "espera": {"sin_ordenes": True}},
    "errores_tarjetas": {**PV, **NADA, "rompe": ["tablero.tarjetas"], "espera": {"dice": "hoy no se pueden enseñar (ver el detector de fallos)"}, "orden": SEXTO},      # la orden sigue saliendo
    "errores_orden": {**PV, **NADA, "rompe": ["tablero.orden"], "espera": {"pagina": "NO SE PUEDE DECIDIR HOY. No se han podido preparar las órdenes"}},
    "errores_2": {"rompe": ["detector_fallos", "reglas.leer_libreta", "estacionalidad", "dxy_regla", "puerta_comun"], "espera": {"sin_ordenes": True}},
}
# Sábados del pasado: crisis, suelos, peligros, compras y años tranquilos
FECHAS = ["2001-03-02", "2003-01-03", "2003-04-04", "2006-06-02", "2007-08-03", "2008-05-09", "2008-06-06", "2008-06-20", "2008-10-10", "2009-03-06", "2009-05-01", "2009-06-26", "2010-06-04", "2011-08-05", "2013-06-07", "2016-02-12",
          "2018-12-21", "2019-03-01", "2020-03-13", "2020-04-03", "2020-05-15", "2020-06-05", "2022-04-01", "2022-05-06", "2022-06-17", "2022-10-14", "2022-12-02", "2023-02-03", "2024-10-04", "2025-04-04", "2026-11-27"]
SENAL = {"salidas": "Salidas de fondos (Fed)", "estres_extremo": "Estrés de crédito extremo", "media200": "Precio cerca de su media de 200 semanas", "credito_giro": "Crédito girando a la baja desde un pico",
         "liquidez": "Liquidez", "cap_largo": "Capitulación a largo", "vix_contango": "VIX vuelve a contango", "confirmacion": TEN, "hundimiento": HUN, "recuperacion": REC}
# Dos señales de consulta salen de cifras que su fuente vuelve a calcular después de publicarlas. La Fed de Chicago rehace cada semana toda la historia de su índice (NFCI): suele cambiar menos de 0,02 puntos en
# las ocho últimas semanas, y menos cuanto más atrás (chicagofed.org/publications/blogs/chicago-fed-insights/2020/nfci-revisions). La Reserva Federal corrige las salidas de fondos cada trimestre. senales.csv lleva
# las de un solo día: una semana que estaba en el límite puede cambiar sin que haya ningún error (el 31-12-2026, la del 03-04-2015). Las que no lo estaban, no.
RETOQUE = {"liquidez": 0.02, "salidas": 0.05}            # puntos del NFCI; de las salidas, un 5 %


def segunda(k, viernes, fred, etf=None, fondos=None, t=0, **_):
    """Una de esas dos señales por el segundo cálculo (verificacion.py), con la última cifra de su fuente retocada: t = -1, a la baja; 0, tal cual; 1, al alza."""
    import verificacion
    if k == "salidas":
        return verificacion.salidas_de_fondos(*({d: x * (1 + t * RETOQUE[k]) for d, x in (s if s is not None else {}).items()} for s in (etf, fondos)), fred.get("CPIAUCSL"))
    dia = lambda d: d.date() if hasattr(d, "date") else d
    nfci = {dia(d): float(x) for d, x in (fred["NFCI"] if fred.get("NFCI") is not None else {}).items() if x == x and dia(d) <= dia(viernes)}
    if nfci:
        nfci[max(nfci)] += t * RETOQUE[k]
    return verificacion.calcular(viernes, fred={**{s: fred.get(s) for s in ("WALCL", "WTREGEN", "RRPONTSYD")}, "NFCI": nfci})["senales"][SENAL[k]]


def en_el_limite(k, **entrada):
    return segunda(k, t=-1, **entrada) != segunda(k, t=1, **entrada)


FONDOS = {"GEAR": ("0P00013398.F", "IE00BLP5S460", "Jupiter Merian Glb Eq Abs Rt L € H Acc", "2011-11-24", 1.0, .00018), "AQR": ("0P0001BD9S.F", "LU1662506093", "AQR Style Premia UCITS RAE EUR", "2017-10-19", 100.0, .0002),
          "TERCIO": ("0P0001OR4G.F", "ES0174115040", "Tercio Capital A FI", "2022-03-25", 10.0, .00024), "TIPS10": ("TIP10E.MI", "LU1459803059", "UBS BBG TIPS 10+ UCITS ETF hEUR acc", "2020-03-31", 13.0, .00026),
          "GloAllo": ("0P0000RREN.F", "ES0116848005", "Global Allocation R FI", "2018-01-03", 10.0, .00026), "BONOS": ("DTLA.L", "IE00BFM6TC58", "iShares $ Treasury Bond 20+yr UCITS ETF USD (Acc)", "2018-05-10", 5.0, .00015),
          "DBMFE": ("DBMFE.PA", "LU2951555403", "iMGP DBi Managed Futures R EUR ETF", "2025-04-28", 95.0, .0008), "ORO": ("IGLN.L", "IE00B4ND3602", "iShares Physical Gold ETC", "2011-04-08", 29.0, .0002)}
EN_DOLARES = ("ORO", "BONOS")                                                   # los demás, en euros
GANA_LTPZ = {"bien": 1.085, "mal": 1.11, "moneda": 1.085}               # TIPS10 se comprueba con LTPZ, que aquí gana en 52 semanas un 8,5 % más que él (cabe en su margen, 10 puntos) o un 11 % más (no cabe)


def valores(k, hasta):
    """Valores liquidativos inventados de un fondo, de lunes a viernes: [(día, valor)]."""
    import math
    import pandas as pd
    _, _, _, ini, v0, m = FONDOS[k]
    sube = lambda d: 1.2 if k == "GloAllo" and d >= pd.Timestamp("2020-03-18") else 1        # Global Allocation subió de verdad un 20 % ese día: no es un error
    return [(d, sube(d) * v0 * math.exp(m * n + .03 * math.sin(n / 37 + len(k)) - .03 * math.sin(len(k)))) for n, d in enumerate(pd.bdate_range(ini, hasta))]


def fuentes_simuladas(modo, hasta):
    """Yahoo y las fichas de los fondos. «mal»: un fondo que no es el que se pide, otro que no cuadra con su ficha, otro con una variación imposible, dos en otra moneda y tres cotizados que
    no cuadran con el que mide lo mismo. «moneda»: todos en otra moneda."""
    import requests
    _get = requests.get

    def get(url, params=None, **k):
        if url.endswith("/LTPZ"):                                      # con el que se comprueba TIPS10: en dólares, y solo cuenta el precio con dividendos
            v = valores("TIPS10", hasta)
            q = {"quote": [{"close": [1.0 for _ in v]}], "adjclose": [{"adjclose": [x * GANA_LTPZ[modo] ** ((d - v[0][0]).days / 364) for d, x in v]}]}
            r = requests.Response()
            r.status_code, r._content_consumed, r.encoding, r.url = 200, True, "utf-8", url
            r._content = json.dumps({"chart": {"result": [{"meta": {"symbol": "LTPZ", "currency": "USD"}, "timestamp": [int(d.timestamp()) + 72000 for d, _ in v], "indicators": q}]}}).encode()
            return r
        for f, (y, isin, nombre, *_) in FONDOS.items():
            if y not in url and isin not in url:
                continue
            v = valores(f, hasta)
            if y in url:
                px = [x for _, x in v]
                px[len(px) // 2] *= 1.4                                # un dato suelto erróneo: se quita
                if modo == "mal" and f == "GEAR":
                    nombre = "Jupiter Merian World Equity L EUR Acc"
                if modo == "mal" and f == "TERCIO":
                    px[-400:] = [x * 1.5 for x in px[-400:]]
                c = json.dumps({"chart": {"result": [{"meta": {"currency": "USD" if (f in EN_DOLARES) != (modo == "moneda" or modo == "mal" and f in ("ORO", "GloAllo")) else "EUR", "longName": nombre}, "timestamp": [int(d.timestamp()) + 43200 for d, _ in v], "indicators": {"quote": [{"close": px}]}}]}})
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


def viernes_de(k, hasta):
    """{viernes: último valor inventado de esa semana}, solo semanas cerradas."""
    s = {}
    for d, x in valores(k, hasta):
        v = d.date() + datetime.timedelta(days=(4 - d.weekday()) % 7)
        if v <= hasta:
            s[v] = x
    return s


def correla(p, q):
    """Correlación de las variaciones de dos listas del mismo largo, sin los huecos."""
    v = [(p[n] / p[n - 1] - 1, q[n] / q[n - 1] - 1) for n in range(1, len(p)) if None not in (p[n - 1], p[n], q[n - 1], q[n])]
    mu, mw = sum(x for x, _ in v) / len(v), sum(y for _, y in v) / len(v)
    return sum((x - mu) * (y - mw) for x, y in v) / (sum((x - mu) ** 2 for x, _ in v) * sum((y - mw) ** 2 for _, y in v)) ** .5


def revisa_antes(D):
    """DBMFE, antes de tener datos: lo que ganó DBMF, en cada moneda, sin salto al unirlos. Y sus correlaciones, contadas con lo dibujado (5 años, semana a semana)."""
    mal, propio = [], FONDOS["DBMFE"][3]
    for vista, F, S in (("5 años, dólares", D["f"], D["s"]), ("5 años, euros", D["f"], D["se"]), ("toda, dólares", D["l"]["usd"]["f"], D["l"]["usd"]["s"]), ("toda, euros", D["l"]["eur"]["f"], D["l"]["eur"]["s"])):
        a, b = S.get("DBMFE"), S.get("DBMF")
        if a is None or b is None:
            mal.append(f"{vista}: falta DBMFE o DBMF")
            continue
        if [x is None for x in a].index(False) != [x is None for x in b].index(False):
            mal.append(f"{vista}: DBMFE no empieza cuando DBMF")
            continue
        q = [(f, x / y) for f, x, y in zip(F, a, b) if None not in (x, y)]
        fin = next(n for n, (f, _) in enumerate(q) if f >= propio)
        if fin < 5 or any(abs(c / q[0][1] - 1) > 2e-3 for _, c in q[:fin + vista.startswith("5")]):      # semana a semana, también en la de unión, la primera con datos propios
            mal.append(f"{vista}: antes de {propio}, DBMFE no gana lo mismo que DBMF")
        if all(abs(c / q[0][1] - 1) < 2e-3 for _, c in q[fin:]):
            mal.append(f"{vista}: desde {propio}, DBMFE no usa sus propios datos")
    if mal:
        return mal
    cerradas = [n for n, f in enumerate(D["f"]) if f <= D["k"]["hasta"]]
    for mon, S in (("usd", D["s"]), ("eur", D["se"])):
        m = D["k"][mon]["260"]["m"]
        for otro in ("SPY", "GEAR", "ORO", "DBMF"):
            a, b = [S["DBMFE"][n] for n in cerradas], [S[otro][n] for n in cerradas]
            if otro == "DBMF":                                                  # con quien le presta la historia, solo desde que tiene datos propios
                a = [x if D["f"][n] >= propio else None for x, n in zip(a, cerradas)]
            c, r = m.get("DBMFE", {}).get(otro, m.get(otro, {}).get("DBMFE")), correla(a, b)
            if c is None or abs(c - r) > .02:
                mal.append(f"correlación de DBMFE y {otro} en 5 años ({mon}): la web dice {c} y sale {r:.2f}")
    return mal


def revisa_toda_correlacion(D, hasta):
    """La correlación de toda la historia, en euros, de cada pareja de fondos inventados: contada aparte, con todas las semanas en que hay datos de los dos."""
    mal, q = [], ((D.get("k") or {}).get("eur") or {}).get("todo")
    if not q or "todo" not in D["k"]["usd"]:
        return ["no están las correlaciones de toda la historia"]
    en_euros = [f for f in FONDOS if f not in EN_DOLARES and f != "DBMFE"]      # DBMFE lleva antes la historia de DBMF: revisa_antes
    for i, a in enumerate(en_euros):
        for b in en_euros[i + 1:]:
            x, y = viernes_de(a, hasta), viernes_de(b, hasta)
            f = sorted(set(x) & set(y))
            u = [x[f[n]] / x[f[n - 1]] - 1 for n in range(1, len(f))]
            w = [y[f[n]] / y[f[n - 1]] - 1 for n in range(1, len(f))]
            mu, mw = sum(u) / len(u), sum(w) / len(w)
            r = sum((p - mu) * (s - mw) for p, s in zip(u, w)) / (sum((p - mu) ** 2 for p in u) * sum((s - mw) ** 2 for s in w)) ** .5
            c = q["m"].get(a, {}).get(b, q["m"].get(b, {}).get(a))
            if c is None or abs(c - r) > .03:
                mal.append(f"correlación de toda la historia, {a} y {b}: la web dice {c} y sale {r:.2f}")
        if abs(q["n"].get(a, 0) - (len(viernes_de(a, hasta)) - 1)) > 2:
            mal.append(f"toda la historia, {a}: {q['n'].get(a)} semanas y son {len(viernes_de(a, hasta)) - 1}")
    return mal


def revisa_tendencia(modo, idx, hasta):
    """La fila del ETF de TIPS largos en «Tendencia por motor»: sus dos cifras en euros, contadas aparte. Con un dato que no es de fiar, no sale."""
    m = re.search(r'<tr>(?:(?!</tr>).)*>TIPS10</span></b></td>(.*?)</tr>', idx, re.S)
    if modo != "bien":
        return ["la tabla de tendencia usa TIPS10, que no es de fiar"] if m else []
    if not m:
        return ["la tabla de tendencia no tiene TIPS10"]
    meses = {}
    for v, x in sorted(viernes_de("TIPS10", hasta).items()):
        if (v.year, v.month) < (hasta.year, hasta.month) or (hasta + datetime.timedelta(days=1)).month != hasta.month:
            meses[(v.year, v.month)] = x
    c = list(meses.values())
    quiere = [(c[-1] / (sum(c[-10:]) / 10) - 1) * 100, (c[-1] / c[-13] - 1) * 100]
    celdas = [re.sub(r"<[^>]+>", "", x) for x in re.findall(r"<td>(.*?)</td>", m.group(1), re.S)]
    dice = [float(re.search(r"[+−][\d.,]+", x).group(0).replace("−", "-").replace(".", "").replace(",", ".")) for x in celdas[-2:]]
    return [] if all(abs(a - b) < .06 for a, b in zip(dice, quiere)) else [f"tendencia de TIPS10 en euros: la web dice {dice} y sale {quiere[0]:.2f} y {quiere[1]:.2f}"]


def revisa_cubierto(idx, hasta):
    """TIPS10 tiene el dólar cubierto: se compara con LTPZ en euros, sin pasarlo a dólares. Las dos cifras que dice la web, contadas aparte."""
    import html
    v = viernes_de("TIPS10", hasta)
    f = sorted(v)
    a = v[f[-1]] / v[f[-53]] - 1
    quiere = [a * 100, ((1 + a) * GANA_LTPZ["bien"] - 1) * 100]
    m = re.search(r"cuadra con LTPZ: en 52 semanas, ([+−][\d,]+)\s%\sfrente a ([+−][\d,]+)\s%", html.unescape(idx))
    dice = [float(x.replace("−", "-").replace(",", ".")) for x in m.groups()] if m else []
    return [] if m and all(abs(x - y) < .06 for x, y in zip(dice, quiere)) else [f"TIPS10 y LTPZ en 52 semanas: la web dice {dice or 'que no lo ha comprobado'} y sale {quiere[0]:.2f} y {quiere[1]:.2f}"]


def revisa_correlacion_exacta(D, hasta):
    """Las correlaciones de cada periodo entre los fondos inventados en euros, con sus valores sin redondear: aquí tienen que salir clavadas."""
    mal, vistas = [], 0
    ks = [k for k in FONDOS if k not in EN_DOLARES and k != "DBMFE"]                     # DBMFE lleva antes la historia de DBMF: lo mira revisa_antes
    v = {k: viernes_de(k, hasta) for k in ks}
    for k in ks:                                                                         # sin el dato suelto erróneo que mete fuentes_simuladas: la web usa el de la víspera
        x = valores(k, hasta)
        d, i = x[len(x) // 2][0].date(), len(x) // 2
        if d.weekday() == 4:
            v[k][d] = x[i - 1][1]
    F = [datetime.date.fromisoformat(f) for f in D["f"] if f <= D["k"]["hasta"]]
    for per in (24, 52, 156, 260):
        m = D["k"]["eur"][str(per)]["m"]
        for a, b in itertools.combinations(ks, 2):
            c = m.get(a, {}).get(b, m.get(b, {}).get(a))
            r = correla(*([v[k].get(f) for f in F[-(per + 1):]] for k in (a, b)))
            vistas += 1
            if c is None or abs(c - r) > .0051:
                mal.append(f"correlación exacta, {per} semanas, {a} y {b}: la web dice {c} y es {r:.4f}")
    return mal if vistas else ["no se ha comprobado ninguna correlación exacta"]


def revisa_fondos(modo, idx, hasta):
    """Lo que dibuja la gráfica en base 100, frente a los valores inventados."""
    D = json.loads(re.search(r'id="b100-datos" type="application/json">(.*?)</script>', idx, re.S).group(1).replace("<\\/", "</"))
    if modo != "bien":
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
            if k in EN_DOLARES:                                        # se compara en la moneda en que cotiza
                F, E = (D["f"], U) if vista == "5 años" else (D["l"]["usd"]["f"], U)
            q = [(f, x) for f, x in zip(F, E[k]) if x is not None]
            if k == "DBMFE":                                           # antes, DBMF: lo mira revisa_antes. Aquí, solo lo suyo
                q = [(f, x) for f, x in q if f >= FONDOS[k][3]]
                q = [(f, x / q[0][1] * 100) for f, x in q]
            if vista == "toda" and k != "DBMFE" and abs((datetime.date.fromisoformat(q[0][0]) - datetime.date.fromisoformat(FONDOS[k][3])).days) > 7:
                mal.append(f"{k} empieza el {q[0][0]} y tiene datos desde el {FONDOS[k][3]}")
            for f, x in q[:-1]:                                        # la última puede ser la semana en curso
                if f in v and q[0][0] in v and abs(x / (v[f] / v[q[0][0]] * 100) - 1) > 2e-3:
                    mal.append(f"{vista}, {k}, {f}: {x} y tendría que ser {v[f] / v[q[0][0]] * 100:.2f}")
                    break
        # en dólares: lo que separa las dos monedas es el cambio, el mismo para un motor y para el fondo
        if any(k not in D[x] for x in ("s", "se")):
            continue                                                   # ya se ha dicho arriba que falta
        i = -2
        j = next(n for n, (x, y) in enumerate(zip(D["s"][k], D["se"][k])) if x is not None and y is not None)      # un fondo reciente empieza a mitad de la gráfica
        a, b = (D["s"][k][i] / D["s"][k][j]) / (D["se"][k][i] / D["se"][k][j]), (D["s"]["SPY"][i] / D["s"]["SPY"][j]) / (D["se"]["SPY"][i] / D["se"]["SPY"][j])
        if abs(a / b - 1) > 2e-3:
            mal.append(f"{k}: el paso a dólares ({a:.4f}) no es el de los motores ({b:.4f})")
    hasta = hasta.date() if isinstance(hasta, datetime.datetime) else hasta
    return mal + revisa_antes(D) + revisa_correlacion_exacta(D, hasta) + revisa_toda_correlacion(D, hasta) + revisa_cubierto(idx, hasta)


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
    calcular = verificacion.calcular

    def anotando(*a, **k):
        """El segundo cálculo, apuntando lo que recibe: lo usa revisa en los sábados del pasado (RETOQUE)."""
        g.RESULTADO.setdefault("entrada", {**dict(zip(("viernes", "spy", "vix", "vix3m", "fred", "ecy", "etf", "fondos"), a)), **k})
        return calcular(*a, **k)
    if fecha:
        verificacion.calcular = anotando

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
        if sid == "T10Y3M" and "curva" in C:
            x, m = x.copy(), (V_ + pd.Timedelta(days=1)).replace(day=1) - pd.DateOffset(months=C["curva"][0])      # 1: el último mes terminado
            x[(x.index >= m) & (x.index < m + pd.DateOffset(months=1))] = C["curva"][1]
        if sid in ("BOGZ1FA653064100Q", "BOGZ1FA563064100Q") and "flujos" in C:
            x = x.copy()
            x.iloc[-1] = C["flujos"] * 2000
        if sid == "NFCI" and "liquidez" in C:
            x = x.copy()
            x.iloc[-1] = x.iloc[-20:].min() - 0.5 if C["liquidez"] else x.iloc[-20:].max() + 0.5
        if sid == "WALCL" and "fed" in C:
            x = x.dropna().copy()
            x.iloc[-3:] *= 1 + C["fed"] / 100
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
            if "cape" in C:                                             # el CAPE del mes que, con el precio cambiado, acaba siendo ese el viernes
                m, u = x["ECY"].dropna().index[-1], precio_cambiado(pd.Series(1.0, pd.bdate_range(V_ - pd.Timedelta(days=200), V_)))
                cape = C["cape"] * u[(u.index.year == m.year) & (u.index.month == m.month)].mean() / u.iloc[-1]
            infl10 = 100 * ((x["CPI"] / x["CPI"].shift(120)) ** 0.1 - 1)        # y el bono que casa con ese ECY y ese CAPE, como en el archivo de Shiller
            for m in x["ECY"].dropna().index[-5:]:
                if "cape" in C:
                    x.loc[m, "CAPE"] = cape
                x.loc[m, "GS10"] = 100 / x.loc[m, "CAPE"] + infl10[m] - x.loc[m, "ECY"]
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
    if "zweig" in C:                                                # % de acciones de Nueva York que suben: calma, 4 días en los que baja todo y 5 (o uno) en los que sube todo
        def zweig(ult):
            dias = [d for d in g.BRUTO["SPY"].dropna().index if d <= ult][-80:]
            fin = [0.0] * 4 + [100.0] * (5 if C["zweig"] == "salta" else 1)
            x = pd.Series([50.0] * (len(dias) - len(fin)) + fin, dias)
            return x.iloc[:-1] if C["zweig"] == "falta" else x
        g.actualizar_zweig = zweig
    if C.get("fondos"):
        fuentes_simuladas(C["fondos"], g.HOY - pd.Timedelta(days=1))
        _leer, propios = g.leer_hist, {g.FONDOS_B100[f].get("archivo") for f in FONDOS}      # sin su histórico de verdad: no puede cuadrar con valores inventados
        g.leer_hist = lambda nombre, clave=None: pd.DataFrame() if nombre in propios else _leer(nombre, clave)
        _contrasta = g.contrasta                                    # un precio inventado no puede cuadrar con el motor de verdad: se le da uno que gana 5 puntos más («bien») o 15 menos («mal»)

        def contrasta(clave, s, motor):
            if clave == "TIPS10":                                   # el suyo, LTPZ, también es inventado: tal cual
                return _contrasta(clave, s, motor)
            n = pd.Series(range(len(s)), index=s.index) / 52
            return _contrasta(clave, s, s * (1.05 if C["fondos"] == "bien" else .85) ** n)
        g.contrasta = contrasta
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
            r["decide"] = {**r["decide"], "paro": not r["decide"]["paro"]}
            return r
        verificacion.calcular = otro
    ruta = "datos/estrategia.json"
    os.makedirs("datos", exist_ok=True)
    for x in (ruta, ruta.replace(".json", "_copia.json"), "datos/ordenes.json"):      # libreta inventada, registro vacío: el de verdad no puede casar con ella
        if os.path.exists(x):
            os.remove(x)
    v = g.ULTIMO_VIERNES
    if "cuentas" in C or "mes" in C or C.get("libreta") == "copia":
        lib = reglas.libreta_nueva()
        nada = {"ecy": 2.0, "cape": 25.0, "paro": False, "inflacion": False, "curva": False, "bajo": False, "fase": "normal", "fed": False}
        antes = reglas.avanzar(lib["estado"], C.get("mes", v - pd.offsets.MonthBegin(1) - pd.Timedelta(days=3)), nada)       # la revisión anterior, sin nada que hacer
        lib["inicio"] = lib["estado"] = {**antes, **C.get("cuentas", {})}
        reglas.guardar_libreta(ruta.replace(".json", "_copia.json") if C.get("libreta") == "copia" else ruta, lib)
    if C.get("libreta"):
        with open(ruta, "w", encoding="utf-8") as f:
            f.write('{"entradas": [["2026-12-18", false, fal')
    return g, C.get("espera", {}), fecha


# La PERMANENTE (27-12-2026): {ISIN: %}, escrito aquí aparte de reglas.py
PERMANENTE = {"IE00BRKWGL70": 20, "IE0003XJA0J9": 20, "LU2951555403": 10, "IE00B4ND3602": 10, "LU1459803059": 10, "IE00BLP5S460": 10, "ES0174115040": 20}


def revisa_permanente(plano, txt):
    """Las instrucciones de la PERMANENTE salen enteras en la página y en el texto, con cada producto y su peso; el ejemplo de la aportación se comprueba aquí. El PIAS, fuera de las órdenes."""
    mal = []
    if sum(PERMANENTE.values()) != 100:
        mal.append("PERMANENTE: los pesos no suman 100")
    trozo = txt.partition("INSTRUCCIONES DE LA PERMANENTE")[2].partition("PARA NO MEZCLAR LAS DOS")[0]
    en_txt = {a: float(b.replace(",", ".")) for a, b in re.findall(r"\(([A-Z]{2}[A-Z0-9]{10})\), ([\d,]+) %$", trozo, re.M)}
    caja = plano.partition("INSTRUCCIONES DE LA PERMANENTE")[2]
    en_pag = {b: float(a.replace(",", ".")) for a, b in re.findall(r"([\d,]+) % · [^·]*?\(([A-Z]{2}[A-Z0-9]{10})\)", caja.partition("Pesos a ")[0])}
    for donde, x in (("el texto", en_txt), ("la página", en_pag)):
        if x != PERMANENTE:
            mal.append(f"PERMANENTE: en {donde} salen {x}")
    lin = next((x for x in trozo.splitlines() if "Ejemplo" in x), "")                    # gana el que menos ha rendido
    ej = [(p.strip(), int(r.replace("−", "-"))) for p, r in re.findall(r"(?:: |; )([^;:]+?), ([+−]\d+) %", lin)]
    if len(ej) != 3 or f"El que menos ha rendido es {min(ej, key=lambda x: x[1])[0]}:" not in lin or any(not re.search(re.escape(p) + r"[^·\n]*, [\d,]+ %", trozo.partition("LA IDEA")[0]) for p, _ in ej):
        mal.append(f"PERMANENTE: el ejemplo no cuadra: {ej}")
    for donde, x in (("el texto", txt), ("la página", plano)):
        if "500 € el primer viernes de marzo y 500 € el primer viernes de octubre. Cada vez:" not in x or "No se vende nada para cuadrar pesos" not in x or "en los últimos 12 meses, en euros y todos hasta la misma fecha" not in x or "no de ninguna de las dos estrategias" not in x:
            mal.append(f"PERMANENTE: {donde} no dice cuándo se aporta, que no se vende o que el PIAS va aparte")
    if re.search("con el PIAS|el PIAS no se toca|El PIAS se vende", plano):          # desde el 27-12-2026 ninguna orden toca el PIAS
        mal.append("la página sigue metiendo el PIAS en las órdenes")
    return mal


NEUTRAL = {"AQR Style Premia UCITS EUR acc": 18.75, "Jupiter Merian GEAR EUR": 6.25}      # market neutral en la ADAPTATIVA, % de ANTIFRÁGIL (30-12-2026: 3/4 y 1/4)


def revisa_neutral(plano, txt):
    """El reparto de market neutral sale igual en la página y en el texto, suma un bloque entero (25 %) y no queda ningún rastro del de antes, a medias."""
    mal = []
    for donde, x in (("el texto", txt), ("la página", plano)):
        for f, peso in NEUTRAL.items():
            if f"{f}, {peso:.2f} %".replace(".", ",") not in x:
                mal.append(f"market neutral: {donde} no dice {f}, {peso} %")
        if "lo que entra va tres cuartos a AQR y un cuarto a GEAR" not in x or re.search(r"12,5 % cada uno", x):
            mal.append(f"market neutral: {donde} no dice cómo se reparte, o conserva el reparto de antes")
    return mal + ([] if sum(NEUTRAL.values()) == 25 else ["market neutral: no suma el 25 %"])


# Los bonos largos de EE. UU. (31-12-2026), escrito aquí aparte de reglas.py: qué ETF lleva cada estrategia y cómo lleva el dólar cada uno
BONOS = {"ADAPTATIVA": {"IE00BFM6TC58"}, "PERMANENTE": {"LU1459803059"}}
DOLAR = {"LU1459803059": "con el dólar cubierto", "IE00BFM6TC58": "sin cubrir"}
FUERA = ("Gamma Global", "ES0140794001", "LU1459802838")            # lo que salió ese día y no puede quedar en ningún sitio: un fondo y el ETF de TIPS sin cubrir
SOLO_GRAFICA = ("Global Allocation", "GloAllo", "ES0116848005")      # también salió de las dos estrategias: el autor lo quiere solo en la gráfica en base 100 y en las correlaciones
# ... que son esa sección, sus datos y sus explicaciones («info-datos», que se miran una a una); y, solo el día en que falle, el control de cada dato
SUYO = re.compile(r'<h2>Evolución en base 100 .*?(?=<h2)|<summary>Fecha, publicación y estado de cada serie.*?</table>|<div class="detector .*?</section>|<script id="(?:b100|info)-datos".*?</script>', re.S)


def revisa_bonos(plano, txt, idx):
    """Cada estrategia dice su ETF de bonos largos, y ninguno más, con el dólar que lleva; y los fondos que salieron no están donde no tienen que estar."""
    mal = []
    for donde, x, fin in (("el texto", txt, "GAMMA DE LOS CREADORES"), ("la página", plano, "Pesos a ")):
        ada, _, per = x.partition("INSTRUCCIONES DE LA ADAPTATIVA")[2].partition("INSTRUCCIONES DE LA PERMANENTE")
        per, corta, _ = per.partition(fin)
        if not corta:
            mal.append(f"bonos largos: no se encuentran las INSTRUCCIONES en {donde}")
        for cual, trozo in (("ADAPTATIVA", ada), ("PERMANENTE", per)):
            if (hay := {q for q in DOLAR if q in trozo}) != BONOS[cual]:
                mal.append(f"bonos largos: en la {cual}, {donde} nombra {sorted(hay)}")
            mal += [f"bonos largos: en la {cual}, {donde} no dice «{DOLAR[q]}» junto a {q}" for q in sorted(hay) if not re.search(re.escape(DOLAR[q]) + r"[,(\s]{1,3}" + q, trozo)]
    sim = idx.partition('id="sim-datos"')[2].rpartition("hazPDF")[0]     # entero: también los nombres de las casillas
    if "bonos largos de EE. UU." not in sim or "TIPS" in sim:
        mal.append("el simulador no pide los bonos largos de EE. UU., o todavía pide los TIPS")
    info = re.search(r'<script id="info-datos" type="application/json">(.*?)</script>', idx, re.S)
    mal += [f"la explicación «{k}» nombra «{q}»" for k, v in json.loads(info.group(1).replace("<\\/", "</")).items() for q in SOLO_GRAFICA if k != "base100" and q in str(v)] if info else ["no están las explicaciones"]
    control = re.search(r"<summary>Fecha, publicación y estado de cada serie.*?</table>", idx, re.S)
    mal += [f"el control de datos nombra «{q}» sin que haya fallado" for f in re.findall(r"<tr>.*?</tr>", control.group(0) if control else "", re.S) for q in SOLO_GRAFICA[:1] if q in f and re.findall(r'class="est"[^>]*>([^<]*)<', f) == ["AL DÍA"]]
    graf = re.search(r'id="b100-datos" type="application/json">(.*?)</script>', idx, re.S)
    if graf and "GloAllo" in ((json.loads(graf.group(1).replace("<\\/", "</")) or {}).get("s") or {}) and not re.search(r"GloAllo no está en ninguna de las dos estrategias: sale solo para compararlo\. Su último dato, del \d\d-\d\d-\d{4}\.", plano):
        mal.append("la gráfica en base 100 no dice qué es GloAllo o la fecha de su último dato")
    sin_control = lambda t: re.sub(r"^DETECTOR DE FALLOS:.*$", "", t, flags=re.M)       # la página lleva también el texto entero, para copiarlo
    return mal + [f"{donde} todavía nombra «{q}»" for donde, x, qs in (("el texto", txt, FUERA), ("la página", idx, FUERA), ("el texto", sin_control(txt), SOLO_GRAFICA), ("la página, fuera de la gráfica,", SUYO.sub(" ", sin_control(idx)), SOLO_GRAFICA)) for q in qs if q in x]


def revisa(g, caso, espera, fecha):
    """Lo que ha decidido la web, frente a lo que se espera y frente a las reglas aplicadas aparte. Devuelve los fallos."""
    import reglas
    R, mal = g.RESULTADO, []
    idx, txt = open("docs/index.html", encoding="utf-8").read(), open("docs/resumen.txt", encoding="utf-8").read()
    import html
    sin_nbsp = lambda t: re.sub(r"\s+", " ", t.replace("\u00a0", " "))
    plano = sin_nbsp(html.unescape(re.sub(r"<[^>]+>", "", idx)))
    o = R.get("orden") or {}
    mal += [f"la página no dice «{espera[k]}»" for k in ("pagina", "dice") if espera.get(k, "") not in plano]
    mal += [f"la página dice «{espera['no_dice']}»"] if espera.get("no_dice", "\0") in plano else []
    for a, b, c in R["toca"] if "pagina" not in espera else ():       # las órdenes están en la página y en el texto, enteras. La del mes, en la página, es el recuadro de arriba
        en_pagina = [c] if a != "Orden del mes" or not o else [x for x in (o["titular"], o["porque"], o["detalle"], *((o["hecha"]["orden"], o["hecha"]["fecha"]) if o["hecha"] else ())) if x]
        if any(sin_nbsp(x) not in plano for x in en_pagina) or f"{a}: {b}" not in txt or c not in txt:
            mal.append(f"la orden «{a}: {b}» no está entera en la página o en el texto")
    if "pagina" not in espera:
        mal += revisa_permanente(plano, txt)
        mal += revisa_neutral(plano, txt)
        mal += revisa_bonos(plano, txt, idx)
    if espera.get("sin_ordenes"):
        if any(b != reglas.FALTA for _, b, _ in R["toca"]):
            mal.append(f"tendría que decir que no se puede decidir y dice {R['toca']}")
    else:                                                             # las mismas órdenes que salen de aplicar las reglas al segundo cálculo
        V = R["verif"]
        if caso not in ("no_coincide", "sin_segundo"):
            de, dos = R["datos"], V.get("decide") or {}
            for k, a, b in (("ECY", R["ecy"], V.get("ecy")), ("puntos", R["punt"], V.get("puntos")), ("puntos máximos", R["punt_max"], V.get("puntos_max")), ("suelo completo", R["suelo"], V.get("suelo")),
                            ("dólar", R["dolar"], V.get("dolar")), *((k, de[k], dos.get(k)) for k in reglas.DATOS)):
                if a != b and not (isinstance(a, float) and b is not None and abs(a / b - 1) < (0.01 if k == "cape" else 1e-6)):
                    mal.append(f"{k}: la web da {a} y el segundo cálculo {b}")
            if (R["tramo"], R["peligro"]) != g.verificacion.situacion(de):
                mal.append(f"la web dice {R['tramo']}, peligro {R['peligro']}, y el segundo cálculo {g.verificacion.situacion(de)}")
            if g.NO_COINCIDE and "avisa" not in espera:
                mal.append(f"no coinciden los dos cálculos: {g.NO_COINCIDE}")
        toca = reglas.que_toca(R["hoy"], R["viernes"], R["datos"], R["estado"], R["dolar"], R["corto"])
        if toca != R["toca"]:
            mal.append("las órdenes de la página no son las de las reglas")
    for k, x in espera.items():
        if k == "avisa":
            if x not in txt.split("DETECTOR DE FALLOS", 1)[-1]:
                mal.append(f"el detector de fallos no avisa de «{x}»")
        elif k == "senales":
            mal += [f"{n}: se esperaba {y} y la web decide {R['senales'].get(n)}" for n, y in x.items() if R["senales"].get(n) != y]
        elif k == "datos":
            mal += [f"{n}: se esperaba {y} y la web decide {(R.get('datos') or {}).get(n)}" for n, y in x.items() if (R.get("datos") or {}).get(n) != y]
        elif k not in ("sin_ordenes", "pagina", "dice", "no_dice") and R.get(k) != x:
            mal.append(f"{k}: se esperaba {x} y la web decide {R.get(k)}")
    C = SITUACIONES.get(caso, {})
    if "zweig" in C:                                                   # en la tarjeta y en el texto, aparte de los 8 indicios
        cifra = {"salta": r"saltó el \d\d-\d\d-\d{4}", "plazo": r"[\d,]+\s%", "falta": "sin dato"}[C["zweig"]]
        plazo = "; plazo abierto: 10 sesiones para pasar del 61,5 %" if C["zweig"] == "plazo" else ""
        tarjeta = plano.partition("parte especulativa, rebotes de 1 a 3 meses")[2][:4000]
        if not re.search(r"Aparte: señal de Zweig, el final del pánico.{0,6}?" + cifra + r"\s?Zweig no suma con los 8 indicios" + plazo + r"\.", tarjeta) or not re.search(
                r"Señal de Zweig \(parte especulativa; no decide nada[^)]*\): " + cifra + plazo + "\n", txt):
            mal.append(f"la señal de Zweig no dice «{cifra}{plazo}»: {tarjeta[-700:]}")
        n = re.search(r"(\d) de 8 indicios", tarjeta)
        if not n or R["corto"] != (int(n.group(1)) >= 6):
            mal.append("la señal de Zweig cambia los 8 indicios")
    if C.get("fondos"):
        mal += revisa_fondos(C["fondos"], idx, g.HOY - datetime.timedelta(days=1))
        mal += revisa_tendencia(C["fondos"], idx, (g.HOY - datetime.timedelta(days=1)).date())
    hay = [(a, c) for a, b, c in R["toca"] if b == "SÍ" and a != "Parte especulativa"]
    if "orden" in C and not any(a == "Orden del mes" and c.startswith(C["orden"]) for a, c in hay):
        mal.append(f"no da la orden «{C['orden']}…» sino {hay}")
    if C.get("sin_orden") and hay:
        mal.append(f"no tendría que ordenar nada y ordena {hay}")
    if fecha:
        with open(os.path.join(AQUI, "senales.csv"), encoding="utf-8") as f:
            s = next(x for x in csv.DictReader(f) if x["viernes"] == fecha)
        import prueba_ordenes
        import simulacion
        d, de = prueba_ordenes.del_dia(s), R["datos"]
        for k, a, b in [("puntos", R["punt"], int(s["puntos"])), ("ECY", round(R["ecy"] or -99, 4), float(s["ecy"])), ("CAPE", round(de["cape"] or -99, 3), float(s["cape"])),
                        ("curva de tipos", round(-99 if R["medidas"]["curva"] is None else R["medidas"]["curva"], 3), float(s["curva_min"])), ("cómo de cara", R["tramo"], simulacion.nivel(d.ecy, d.cape, d.curva)), ("peligro", R["peligro"], simulacion.peligro(d)),
                        *((k, de[k], getattr(d, k)) for k in ("paro", "inflacion", "curva", "bajo", "fase", "fed"))] + [(n, R["senales"].get(n), int(s[k]) if n == REC else s[k] == "1") for k, n in SENAL.items()]:
            if a is None and not b:                             # esa serie aún no existía
                continue
            if a != b and not (k == "CAPE" and abs(a / b - 1) < 0.002 or k == "curva de tipos" and abs(a - b) < 0.02):      # Shiller y FRED retocan sus cifras de un mes a otro
                c = next((c for c, n in SENAL.items() if n == k and c in RETOQUE), None)
                if not c or segunda(c, **R["entrada"]) != a or not en_el_limite(c, **R["entrada"]):
                    mal.append(f"{k}: la web decide {a} y la simulación {b}")
    if not C.get("rompe") and not espera.get("sin_ordenes") and [x for x in g.PARTES_ROTAS] and not fecha:
        mal.append(f"partes con error: {g.PARTES_ROTAS[:3]}")
    from prueba_ordenes import bolsa_cerrada                          # ningún «cierre del…» puede ser de un día sin bolsa: el 26-12-2026 decía «cierre del 25-12-2026»
    dias, cerrados = {datetime.date(int(c), int(b), int(a)) for a, b, c in re.findall(r"cierre del (?:viernes )?(\d\d)-(\d\d)-(\d{4})", re.sub(r"<[^>]+>", "", idx) + txt)}, bolsa_cerrada()
    mal += [f"habla del cierre del {x:%d-%m-%Y}, y ese día no hubo bolsa" for x in sorted(dias) if x.weekday() > 4 or x in cerrados]
    # El detector de fallos solo va en rojo si los avisos impiden decidir (petición del autor, 27-12-2026)
    m = re.search(r'<div class="detector (\w+)">.*?(?=<table|</div>)', idx, re.S)
    impide = any(b == reglas.FALTA for _, b, _ in R["toca"]) or not o or bool(o["luego"]) and not o["luego"]["se_sabe"]
    if not m or not (C.get("rompe") and "detector_fallos" in C["rompe"]) and (m.group(1) == "mal") != impide or m.group(1) == "aviso" and "Ningún aviso impide decidir la orden" not in m.group(0):
        mal.append(f"el detector sale en «{m and m.group(1)}» y los avisos {'sí' if impide else 'no'} impiden decidir la orden")
    # El calendario lleva la revisión de cada primer viernes de los 120 días siguientes
    for y_, m_ in {((g.HOY + datetime.timedelta(days=x)).year, (g.HOY + datetime.timedelta(days=x)).month) for x in range(120)}:
        v = next(x for x in (datetime.date(y_, m_, 1 + k) for k in range(7)) if x.weekday() == 4)
        if not C.get("rompe") and 0 <= (v - g.HOY.date()).days <= 120 and not re.search(rf"{v:%d-%m-%Y}[^\n]{{0,20}}Revisión del mes", re.sub(r"<[^>]+>", " ", idx)):
            mal.append(f"el calendario no lleva la revisión del {v:%d-%m-%Y}")
        if not C.get("rompe") and m_ in (3, 10) and 0 <= (v - g.HOY.date()).days <= 120 and "Aportación a la PERMANENTE" not in idx:
            mal.append(f"el calendario no lleva la aportación a la PERMANENTE del {v:%d-%m-%Y}")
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
    json.dump({"caso": caso, "mal": mal, "toca": g.RESULTADO.get("toca"), "orden": g.RESULTADO.get("orden")}, open(f"salida/{caso}.json", "w", encoding="utf-8"), ensure_ascii=False)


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
