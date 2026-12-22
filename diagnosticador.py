# -*- coding: utf-8 -*-
"""
DIAGNOSTICADOR DE MERCADOS
Genera docs/index.html con tres pestañas: Diagnosticador · Opciones · Calendario.
Se ejecuta cada día desde GitHub Actions. Necesita el secreto TIINGO_API_KEY.
"""

import os
import re
import io
import json
import math
import time
import html
import zipfile
import datetime as dt

import numpy as np
import pandas as pd
import requests

import grabadora          # primero: graba o repite las consultas (ver grabadora.py)
import archivo             # archivo propio y privado de los datos que deciden (ver archivo.py)
import bloques
import dudas
import recompras


# ----------------------------------------------------------------------------
# TEXTOS DE AYUDA (ⓘ)
# ----------------------------------------------------------------------------
# Textos de ayuda (ⓘ). Clave -> (título, párrafos/viñetas en HTML, [(fuente, url)])

FRED = "https://fred.stlouisfed.org/series/"

INFO = {
    "estrategia": ("Estrategia fijada", """
<p>Decidida el 10-12-2026 tras comprobarla con datos de 1998 a 2026, en euros. Todo progresivo:</p>
<ul><li><b>Bolsa barata</b> (ECY por encima de 2,5): las aportaciones a la indexación (con puntuación de compra de 40 o más, se adelanta la siguiente) y ANTIFRÁGIL
pasa al S&amp;P 500 en 6 meses.</li>
<li><b>Aportaciones</b> (22-12-2026): 1.000 € el primer viernes de marzo y otros 1.000 € el de octubre.</li>
<li><b>Bolsa cara</b> (ECY entre 1,5 y 2,5): las aportaciones a ANTIFRÁGIL; el S&amp;P 500 se mantiene.</li>
<li><b>Bolsa muy cara</b> (ECY por debajo de 1,5): las aportaciones a ANTIFRÁGIL y el S&amp;P 500 pasa a ANTIFRÁGIL en 6 meses.</li>
<li><b>Aviso de venta</b> (salvo con puntuación de 40 o más): la indexación (S&amp;P 500 y ACWI) se vende en dos mitades; lo vendido, a ANTIFRÁGIL.</li>
<li><b>Bloque fijo</b> (21-12-2026): Tercio Capital A (10 %) y Gamma Global (10 %). No se vende con el aviso ni se mueve con el ECY. Si Tercio llega al 20 % del total, se vende hasta el 10 %. Gamma Global solo se vende con un <b>chollazo</b> (ECY por encima de 2,5 y puntuación de 50 o más), en dos mitades, a la indexación; se recupera en sextos desde la indexación solo con el ECY por debajo de 2,0.</li>
<li><b>Dentro de ANTIFRÁGIL</b> (""" + dudas.COMPOSICION + """): lo que entra va primero al bloque que menos pesa y lo que sale, primero del que más pesa; nunca se vende un bloque solo para cuadrar los pesos.</li>
<li><b>Recompra</b> tras una venta: en tercios, desde la primera semana con puntuación de 40 o más sin aviso.</li></ul>
<p>Los pasos de 6 meses: se toma lo que había el mes en que empieza el paso y, ese mismo mes y los siguientes, se pasa 1/6 de esa cantidad. Ningún
movimiento de menos de 1.001 €: ese mes queda sin efecto y el tramo se acumula al siguiente. El bloque fijo no recibe aportaciones ni se reajusta; los satélites van aparte.</p>
<p>Reglas completas, resultados y cautelas en el desplegable «INSTRUCCIONES» de la cabecera; dudas del día en «DUDAS DE HOY».</p>
<p>La web no sabe si estás dentro o fuera: «Recompra» solo aplica si vendiste.</p>""",
                   [("Sahm, «Direct Stimulus Payments to Individuals» (2019)", "https://www.hamiltonproject.org/assets/files/Sahm_web_20190506.pdf"),
                    ("Regla de Sahm en tiempo real (FRED SAHMREALTIME)", "https://fred.stlouisfed.org/series/SAHMREALTIME")]),
    "puntuacion": ("Puntuación de compra (sobre 100)", """
<p>Suma de los puntos de las señales de compra que están activas. Cada señal pesa según su <b>eficacia</b>: cuánto subía, cuando estaba activa,
la probabilidad de un <b>resultado ideal</b> (S&amp;P 500 más alto a 12 meses y a 3 años, sin caídas de más del 10 % en los 12 meses siguientes),
frente a una semana cualquiera (1998–2026). La antigua «entrada» se ha separado en sus 4 señales para que compitan con las demás.</p>
<ul><li>Salidas de fondos (Fed): <b>29</b> (eficacia +25,8 puntos)</li><li>Estrés de crédito extremo: <b>14</b> (+12,5; desde 2009)</li>
<li>Precio cerca de su media de 200 semanas: <b>14</b> (+12,0)</li><li>Crédito girando a la baja desde un pico: <b>12</b> (+10,8)</li>
<li>Liquidez favorable: <b>12</b> (+10,5; desde 2003)</li><li>Capitulación a largo: <b>10</b> (+9,1)</li>
<li>VIX vuelve a contango: <b>5</b> (+4,4; desde 2009)</li><li>Confirmación de tendencia: <b>4</b> (+3,7)</li>
<li>RSI semanal en sobreventa: <b>0</b> (−4,4: grandes subidas después, pero la mitad de las veces con otra caída de más del 10 % antes)</li></ul>
<p>La capitulación a corto (rebotes de 1–3 meses) va aparte.</p>
<p><b>Para qué sirve en la estrategia:</b> con 40 o más, se adelanta la siguiente aportación (solo con bolsa barata), no se vende aunque haya aviso de venta y, si se había vendido, empieza la recompra. Con 50 o más y bolsa barata (ECY por encima de 2,5): chollazo, se vende la mitad de Gamma Global (a la indexación). Por debajo de 40 no cambia nada.</p>
<p><b>Colores y resultado histórico por franja</b> (resultado ideal · S&amp;P 500 a 12 meses · semanas): <b>rojo</b> 0–19 → 43 %, +7 % (832;
con 0 puntos exactos, 22 % y −1 %); <b>gris</b> 20–29 → 68 %, +11 % (243); <b>amarillo</b> 30–39 → 62 %, +13 % (142; más rentabilidad y menos años
negativos que el gris, pero más caídas por el camino); <b>verde</b> 40–59 → 88 %, +22 % (92); <b>verde intenso</b> 60 o más → 100 %, +22 % y +40 % a
3 años (44).
Máximo histórico: 86 (junio de 2020), con 8 de las 9 señales a la vez.</p>
<p><b>Cuidado:</b> los pesos se fijaron con los mismos años con los que se comprueban, así que en el futuro es probable que funcione algo peor que
estas cifras. Las puntuaciones altas tienen pocos casos.</p>""", []),
    "decision": ("Decisión", """
<p>Pocos indicadores, cada uno comprobado con la historia (detalle de cada comprobación en el proyecto, documento
«diagnosticador-comprobacion-historica»). Criterio: lo que no muestra una diferencia clara con datos, o no se puede obtener gratis con fiabilidad y
una actualización aprovechable, queda fuera.</p>
<ul><li><b>Puntuación de compra (sobre 100):</b> suma de las señales de suelo activas, cada una con su peso según su eficacia. En la estrategia
solo cuenta llegar a 40: adelantar la siguiente aportación con bolsa barata, no vender con el aviso de venta y recompra tras una venta.</li>
<li><b>Largo plazo · Valoración (ECY):</b> decide cada mes dónde va el dinero: bolsa barata (por encima de 2,5), al S&amp;P 500; cara (1,5–2,5), a
ANTIFRÁGIL; muy cara (por debajo de 1,5), a ANTIFRÁGIL y el S&amp;P 500 también pasa a ANTIFRÁGIL.</li>
<li><b>Señal de venta · Aviso de venta:</b> regla de Sahm de 0,5 o más y S&amp;P 500 bajo su media de 40 semanas: la indexación se vende en dos mitades (el bloque fijo, Tercio y Gamma Global, no).</li>
<li><b>Medio plazo · Tendencia por motor:</b> filtro de 10 meses y momentum a 12 meses, revisión mensual.</li>
<li><b>Medio plazo · Liquidez:</b> liquidez neta de la Fed y condiciones financieras de Chicago.</li>
<li><b>Medio plazo · Crédito:</b> solo el estrés extremo, como señal de compra.</li>
<li><b>Corto plazo · Táctico:</b> capitulación a corto para la parte especulativa.</li></ul>
<p><b>Retirado por no superar la comprobación:</b> condiciones de indexación, mapa de rotación, fases y TOP 3, convicción (salvo liquidez), régimen y
mapa macro, veto por crédito, crédito frente a su media de 40 semanas, high yield como señal, amplitud a corto, gamma propia, entradas de otros índices
(sin comprobar), apalancamiento de los inversores (sin relación clara con los techos) y estimaciones gratuitas de flujos (SPY, fondos monetarios).</p>
<p><b>Límites de la comprobación:</b> en dólares, con los fondos elegidos en 2026, sin costes fiscales y con muestras pequeñas en las señales de
suelo. Inclina probabilidades; no asegura.</p>""", []),
    "ind_tend": ("Tendencia por motor", """
<p>Dos señales por motor, con cierres de mes: 1) precio por encima de la media de sus 10 últimos cierres de mes (Faber); 2) rentabilidad de los
últimos 12 meses mayor que la de la liquidez (momentum, Moskowitz, Ooi y Pedersen). Las dos: <b>ALCISTA</b>, posición completa; una:
<b>MIXTA</b>, la mitad; ninguna: <b>BAJISTA</b>, a liquidez. Solo se invierte a favor de la tendencia alcista: con tendencia bajista no se vende
en corto, se pasa a liquidez. Se revisa una vez al mes.</p>
<p><b>Comprobación (mismos motores, 2004–2026):</b> 6,6 % anual, volatilidad 6,8 %, caída máxima −12 % (sin filtro: 8,4 %, 11,3 % y −32 %).
2008: −3 % frente a −31 %; 2022: −3 % frente a −11 %; 2009–2019: +65 % frente a +168 %. Con una sola señal (Faber) el resultado es casi
igual (6,8 %, −14 %), pero el término medio mueve menos la cartera (rotación anual 160 % frente a 184 %) y entra y sale por mitades.</p>""",
        [("Faber (2007): A Quantitative Approach to Tactical Asset Allocation", "https://papers.ssrn.com/abstract=962461"),
         ("Moskowitz, Ooi y Pedersen (2012): Time series momentum", "https://papers.ssrn.com/abstract=2089463")]),
    "ind_liq": ("Liquidez", """
<p>Favorable si la liquidez neta de la Fed (balance − cuenta del Tesoro − repo inverso) sube en 13 semanas y las condiciones financieras de Chicago
(NFCI) se relajan; desfavorable si ocurre lo contrario; neutral en los demás casos.</p>
<p><b>Comprobación (2003–2026):</b> favorable → S&amp;P 500 +14,8 % el año siguiente, 7 % de años negativos; neutral → +12,3 %, 17 %;
desfavorable → +7,6 %, 24 %. Es el único bloque de la antigua convicción que aportaba algo. Cuidado: casi todo el periodo es de compras de bonos de
la Fed; fuera de él hay poca evidencia académica.</p>""", [("Chicago Fed: NFCI", "https://www.chicagofed.org/research/data/nfci/current-data")]),
    "ind_cred": ("Crédito", """
<p><b>Solo cuenta el estrés extremo, como señal de compra.</b> Se da cuando el diferencial de los bonos corporativos Baa frente al Tesoro a 10 años
está más alto que hace 13 semanas (por cualquier cantidad) y a la vez el VIX está invertido (VIX por encima del VIX a 3 meses): crédito peor que hace un trimestre en pleno pánico. Suma 14 puntos a la puntuación de compra; por sí sola no cambia ninguna regla.</p>
<p><b>Comprobación (2009–2026, 16 episodios, 47 semanas):</b> el S&amp;P 500 subió de media un 25,3 % al año siguiente (una semana cualquiera: 14,9 %) y
ninguna vez acabó en pérdidas a un año; el peor caso (noviembre de 2010) quedó en −0,1 %. Pero no marca el suelo exacto: antes de girarse, el S&amp;P 500 llegó a caer
otro 22 % (2020) y un 12–13 % (2011, 2018, 2022, 2025). El VIX a 3 meses solo existe desde septiembre de 2009, así que 2008 no se puede comprobar.</p>
<p><b>Lo que se quitó:</b> el diferencial frente a su media de 40 semanas (1998–2026: +9,7 % al año siguiente por encima frente a +13,9 % por debajo; diferencia
pequeña y nunca fue señal de venta), el antiguo veto por crédito (31 semanas, sin resultado) y el high yield (HYG frente a IEF, 2008–2026: no añadió nada).</p>""",
        [("Gilchrist y Zakrajšek (2012): Credit Spreads and Business Cycle Fluctuations", "https://doi.org/10.1257/aer.102.4.1692")]),
    "ind_val": ("Valoración", """
<p>Rentabilidad esperada a largo plazo: ECY de Shiller para EE. UU., PER esperado de Europa y emergentes frente a EE. UU. (MSCI) y rentabilidad real del
bono de EE. UU. a 10 años (TIPS).</p>
<p><b>Evidencia:</b> la valoración explica buena parte de la rentabilidad a 10 años, pero casi nada a 1 año, por eso no se usa para elegir el momento
sino para decidir, cada mes, dónde va el dinero (S&amp;P 500 o ANTIFRÁGIL).</p>""",
        [("Campbell y Shiller (1998): Valuation Ratios and the Long-Run Stock Market Outlook", "https://doi.org/10.3905/jpm.24.2.11"),
         ("Datos de Shiller", "https://shillerdata.com/")]),
    "ind_tact": ("Táctico", """
<p>Para la parte especulativa de la cartera (rebotes de 1–3 meses): capitulación a corto, 6 o más de 8 indicios diarios de pánico en el S&amp;P 500
y el VIX el mismo día.</p>
<p><b>Comprobación:</b> 14 avisos desde 1997: +5,6 % a un mes y +10,6 % a tres (en un periodo cualquiera, +1,4 % y +3,7 %); a un año, 4 de 14
negativos. La amplitud a corto (sectores sobre su media de 50 sesiones) se retiró: tras sus avisos el mercado hizo lo mismo que cualquier día. Desde el 17-12-2026 la tarjeta muestra el dato exacto (las 500 acciones) solo como consulta.</p>""", []),
    "apoyo": ("Datos de apoyo", """
<p>Los bloques de datos (liquidez, crédito, beneficios, valoración, estrés, inflación, empleo, Tesoro, Europa…) con sus fuentes, fechas y estado.
Dan contexto a las señales de la pestaña principal (solo la liquidez y el crédito alimentan la puntuación de compra, con sus propias reglas). Sus etiquetas son descriptivas: ninguna se ha comprobado como señal por sí sola.</p>""", []),
    # ---------------- DIAGNOSTICADOR: tarjetas y reglas ----------------


    # ---------------- Mapas ----------------
    "base100": ("Evolución en base 100", """
<p>Cada línea muestra en cuánto se ha convertido lo que valía 100 al inicio del periodo elegido, con los dividendos reinvertidos. Todas parten del mismo punto, así que se comparan directamente.</p>
<ul><li><b>Línea negra discontinua:</b> las letras del Tesoro (BIL), la referencia de liquidez. Lo que queda por debajo lo ha hecho peor que tener el dinero en liquidez.</li>
<li><b>Escala logarítmica:</b> la misma distancia vertical equivale al mismo porcentaje de subida o bajada, esté la línea arriba o abajo.</li>
<li>Debajo, la rentabilidad de cada motor en el periodo, de mayor a menor.</li>
</ul>
<p><b>Cuidado.</b> Todo en dólares: para un inversor en euros, el efecto divisa se ve con FXE (euro).</p>""", []),
    "nivel_macro": ("Nivel (percentil histórico)", """
<p>Qué parte de <b>toda la historia</b> de la variable queda por debajo de su valor actual. 0 = mínimo histórico, 100 = máximo histórico, 50 = su valor típico (mediana).</p>
<p>Cada variable empieza en un año distinto: la tabla de variables indica desde cuándo.</p>""", []),
    "impulso_macro": ("Impulso de una variable macro", """
<p>Cambio de la variable en las últimas 13 semanas (datos semanales y diarios) o en los últimos 6 meses (datos mensuales), en sus unidades (o en %, si se indica).</p>""", []),
    "variables": ("Variables", """
<p><b>Percentil histórico:</b> qué parte de toda su historia, desde el año indicado, queda por debajo del valor actual (100 = máximo histórico).</p>
<p><b>Cambio reciente:</b> 13 semanas para los datos rápidos y 6 meses para los mensuales.</p>
<p>⚠ = el dato lleva más tiempo del normal sin actualizarse.</p>""", []),

    # ---------------- Variables macro ----------------
    "Inflación (IPC interanual, %)": ("Inflación (IPC interanual)", """
<p>Variación anual del índice de precios al consumo de EE. UU. (todos los artículos, desestacionalizado). Mensual, con unas 2 semanas de retraso.</p>
<p><b>Lectura.</b> Lo relevante no es el nivel sino la dirección: inflación acelerando favorece activos reales (materias primas, energía); frenando favorece bonos y crecimiento.</p>""",
        [("Serie CPIAUCSL (FRED)", FRED + "CPIAUCSL")]),
    "Estrés de crédito: diferencial Baa − Tesoro 10 años (puntos)": ("Diferencial de crédito Baa − Tesoro a 10 años", """
<p><b>Qué es.</b> La diferencia entre lo que rinden los bonos de empresas con calificación <b>Baa</b> de Moody's y lo que rinde el <b>bono del Tesoro de EE. UU. a 10 años</b> (no la letra a corto plazo).</p>
<ul><li><b>Baa</b> es el escalón más bajo del grado de inversión: empresas solventes, pero justo por encima del <i>high yield</i>.</li>
<li>Se mide en <b>puntos porcentuales</b>: 1,6 significa que una empresa Baa paga un 1,6 % anual más que el Tesoro por pedir prestado a plazo parecido.</li>
<li>Diario desde 1986 (aquí, cierres semanales).</li></ul>
<p><b>Lectura.</b> Sube = el mercado exige más por prestar a empresas: miedo a impagos, suele anticipar o acompañar caídas de la bolsa. Baja = confianza. Muy bajo = complacencia. Es la serie de crédito que usan las reglas porque permite comparar con 2002, 2008, 2020 y 2022.</p>""",
        [("Serie BAA10Y (FRED)", FRED + "BAA10Y")]),
    "Liquidez neta de la Fed (billones $)": ("Liquidez neta de la Fed", """
<p>Balance de la Fed menos la cuenta del Tesoro en la Fed menos el repo inverso. Aproxima la liquidez que la Fed deja en el sistema financiero.</p>
<p><b>Cuidado.</b> Es una heurística popular entre analistas desde 2020; la evidencia académica de su relación con la bolsa es escasa.</p>""",
        [("Balance WALCL (FRED)", FRED + "WALCL"), ("Cuenta del Tesoro WTREGEN (FRED)", FRED + "WTREGEN"),
         ("Repo inverso RRPONTSYD (FRED)", FRED + "RRPONTSYD")]),
    "Condiciones financieras (Chicago Fed)": ("Condiciones financieras (NFCI, Chicago Fed)", """
<p>Índice semanal que resume 105 medidas de riesgo, crédito y apalancamiento. Cero es la media histórica desde 1971.</p>
<p><b>Lectura.</b> Positivo = condiciones más tensas que la media; negativo = más holgadas que la media.</p>""",
        [("Chicago Fed: sobre el NFCI", "https://www.chicagofed.org/research/data/nfci/about")]),
    "Curva 10 años − 3 meses": ("Curva de tipos 10 años − 3 meses", """
<p>Diferencia entre el bono del Tesoro a 10 años y la letra a 3 meses.</p>
<p><b>Lectura.</b> Cuando se invierte (negativa) ha precedido a las recesiones de EE. UU. desde los años 50, con un año o dos de adelanto e imprecisión en el momento. Según la Fed de San Francisco, esta versión de la curva es la de mejor historial.</p>
""",
        [("Fed de San Francisco (2022)", "https://www.frbsf.org/research-and-insights/publications/economic-letter/current-recession-risk-according-to-yield-curve"),
         ("Serie T10Y3M (FRED)", FRED + "T10Y3M")]),
    "Tipo real 10 años (TIPS)": ("Tipo real a 10 años (TIPS)", """
<p>Rentabilidad del bono del Tesoro a 10 años protegido contra la inflación: el coste real del dinero a largo plazo.</p>
<p><b>Lectura.</b> Tipos reales altos y subiendo presionan a la baja la valoración de bolsa, oro y activos de larga duración; bajando, los favorecen.</p>""",
        [("Serie DFII10 (FRED)", FRED + "DFII10")]),
    "Inflación implícita 10 años": ("Inflación implícita a 10 años", """
<p>Diferencia entre el bono nominal a 10 años y el ligado a la inflación: la inflación media que descuenta el mercado para la próxima década.</p>
<p><b>Lectura.</b> Subiendo = el mercado teme más inflación (favorece activos reales); bajando = teme desinflación o recesión.</p>""",
        [("Serie T10YIE (FRED)", FRED + "T10YIE")]),
    "Dólar (índice amplio)": ("Dólar (índice amplio)", """
<p>Valor del dólar frente a una cesta amplia de divisas de sus socios comerciales.</p>
<p><b>Lectura.</b> Un dólar fuerte endurece las condiciones financieras globales y suele perjudicar a emergentes y materias primas. Para un inversor en euros, además, cambia el valor de todo lo que está en dólares.</p>""",
        [("Serie DTWEXBGS (FRED)", FRED + "DTWEXBGS")]),
    "Cobre / oro": ("Ratio cobre / oro", """
<p>Precio del cobre (metal industrial, sensible al crecimiento) frente al oro (refugio).</p>
<p><b>Lectura.</b> Subiendo suele acompañar expectativas de más crecimiento y tipos más altos; bajando, de menos crecimiento o miedo.</p>
<p><b>Cuidado.</b> Es una heurística de mercado sin respaldo académico sólido. Aquí se mide con dos fondos cotizados (CPER y GLD), con historia desde 2011.</p>""", []),
    "Volatilidad de los tipos (MOVE)": ("Volatilidad de los tipos del Tesoro (MOVE)", """
<p><b>Qué es.</b> Índice ICE BofA MOVE: volatilidad implícita a 1 mes en las opciones sobre bonos del Tesoro de EE. UU. a 2, 5, 10 y 30 años, en puntos básicos. Es el «VIX de los bonos».</p>
<p><b>Sobre el MOVE por encima de 98.</b> Coincidió con las caídas de 2008 (264,6), 2011 (117,8), 2020 (163,7), 2022 (160,7) y abril de 2025 (139,9), pero no con agosto de 2015, febrero de 2016 (96,3) ni 2018 (máximo del año 69,9). No es condición necesaria para una crisis bursátil. Tampoco basta: en marzo de 2023 llegó a 198,7, el más alto desde 2008, y el S&amp;P 500 solo bajó un 7,5 % desde su máximo de febrero (cierres semanales del SPY).</p>
<p><b>Datos.</b> Cierres diarios difundidos por CNBC, gratuitos solo desde octubre de 2019; la web guarda su propio histórico desde el 27-11-2026. Por eso el percentil es «desde 2019» (incluye el pico de 2020 y el de marzo de 2023, 198,7): con tan poca historia, mejor fijarse en el nivel y en el umbral de 98 que en el percentil.</p>
<p>Solo información: no cambia ninguna regla.</p>""", [("ICE: índice MOVE", "https://www.ice.com/fixed-income-data-services/index-solutions/fixed-income-indices/move-index"),
                                                       ("CNBC: cotización del MOVE", "https://www.cnbc.com/quotes/.MOVE")]),
    "Masa monetaria M2 (crecimiento interanual, %)": ("Masa monetaria M2", """
<p><b>Qué es.</b> Dinero en manos del público en EE. UU.: efectivo, depósitos a la vista y de ahorro, depósitos a plazo pequeños y fondos monetarios minoristas. Se muestra su crecimiento frente al mismo mes del año anterior. Serie mensual de la Reserva Federal (M2SL, desestacionalizada), desde 1960.</p>
<p><b>Media desde 2008.</b> La gráfica empieza en 2008, con el inicio de las compras de bonos de la Fed (QE): desde entonces el crecimiento de M2 responde a otro régimen monetario, y la media de toda la historia (que incluye la etapa anterior a 1971, con el dólar ligado al oro) no sirve como referencia. Debajo de la gráfica se dan también, como contexto, las medias desde 1971 y desde 1960.</p>
<p><b>Lectura.</b> Un crecimiento fuerte suele acompañar a políticas expansivas (2020–2021: más del 25&nbsp;%); un crecimiento negativo es muy raro (2023, por primera vez desde los años treinta, tras las subidas de tipos). Su relación con la bolsa y la inflación a corto plazo es débil e inestable.</p>
<p>Solo información: no cambia ninguna regla.</p>""", [("Serie M2SL (FRED)", FRED + "M2SL")]),
    "Estructura del VIX (VIX/VIX3M)": ("Estructura del VIX (VIX/VIX3M)", """
<p>Volatilidad esperada a 1 mes frente a la de 3 meses.</p>
<p><b>Lectura.</b> Por debajo de 1 (contango) es lo normal. Por encima de 1 (inversión) indica miedo agudo a corto plazo. La vuelta por debajo de 0,95 tras una inversión es una de las señales de la puntuación de compra («VIX vuelve a contango»).</p>""",
        [("VIX3M (Macroption)", "https://www.macroption.com/vix3m/")]),
    "Dispersión (DSPX)": ("Dispersión (Cboe DSPX)", """
<p>Mide cuánto se espera que difieran entre sí los valores del S&amp;P 500 en los próximos 30 días, a partir de opciones del índice y de opciones de sus valores. Lo publican Cboe y S&amp;P DJI desde 2023, con historia retrocalculada desde 2014.</p>
<p><b>Lectura.</b> Alta = cada valor va por su lado, más margen para la selección. Baja = todo se mueve junto.</p>""",
        [("Cboe: índice de dispersión", "https://www.cboe.com/us/indices/dispersion"),
         ("S&P DJI: preguntas frecuentes", "https://spglobal.com/spdji/en/education/article/faq-cboe-sp-500-dispersion-index")]),
    "Correlación implícita (COR3M)": ("Correlación implícita a 3 meses (Cboe COR3M)", """
<p>Correlación media esperada entre los 50 mayores valores del S&amp;P 500 en los próximos 3 meses, deducida de sus opciones. Cboe la describe como una medida del "comportamiento en manada".</p>
<p><b>Lectura.</b> Alta = la diversificación entre acciones aporta poco y manda el índice; baja = beneficios de diversificación altos y más margen para la selección.</p>""",
        [("Cboe: correlación implícita", "https://cboe.com/us/indices/implied/"),
         ("Cboe: documento técnico", "https://cdn.cboe.com/resources/indices/documents/Implied_Correlation-WhitePaper-v1.0.5.pdf")]),
    "Diferencial high yield (solo 3 años)": ("Diferencial high yield", """
<p>Prima que pagan los bonos corporativos de alto rendimiento sobre el Tesoro (índice de ICE BofA).</p>
<p><b>Lectura.</b> Es el termómetro de crédito más sensible al estrés.</p>
<p><b>Cuidado.</b> FRED solo ofrece sus 3 últimos años, así que su percentil no es histórico: se muestra como alarma complementaria y no entra en las reglas.</p>""",
        [("Serie BAMLH0A0HYM2 (FRED)", FRED + "BAMLH0A0HYM2")]),
    "Equiponderado / capitalización (RSP/SPY)": ("Equiponderado frente a capitalización (RSP/SPY)", """
<p>S&amp;P 500 con todas las empresas al mismo peso frente al S&amp;P 500 normal, ponderado por tamaño.</p>
<p><b>Lectura.</b> Subiendo = la subida se extiende a más empresas (amplitud sana). Bajando = mandan unas pocas grandes (concentración). Sustituye a las medidas de concentración, que no tienen fuente gratuita. El porcentaje de valores sobre su media de 50 y 200 sesiones se ve en la tarjeta de capitulación a corto.</p>""", []),

    # ---------------- OPCIONES ----------------
    "gamma": ("Gamma de los creadores de mercado (SqueezeMetrics)", """
<p><b>Qué es.</b> Cuánto tendrían que comprar o vender los creadores de mercado de opciones del S&amp;P 500 por cada 1 % que se mueva el índice
para mantener cubiertas sus posiciones. Dato diario gratuito de SqueezeMetrics (GEX), con histórico desde 2011; se actualiza al día siguiente.</p>
<ul><li><b>Positiva:</b> compran en las caídas y venden en las subidas → amortiguan los movimientos.</li>
<li><b>Negativa:</b> venden en las caídas y compran en las subidas → amplifican los movimientos.</li></ul>
<p><b>Comprobación (2011–2026):</b> con la gamma negativa, la volatilidad de los 5 días siguientes fue más del doble (28 % frente a 12 %), pero el VIX
<b>bajó</b> de media 1,9 puntos en 5 días y 4,5 en 20, y el fondo de futuros del VIX (VIXY) subió solo el 43 % de las veces. La gamma negativa
llega cuando el susto ya ha empezado: no sirve como señal para comprar volatilidad. Solo información.</p>
<p>Sustituye al cálculo propio anterior, que usaba un supuesto simplificado y lo contradecía Citadel Securities (el mayor creador de mercado).</p>
<p><b>Segunda fuente.</b> Si SqueezeMetrics no responde, se muestra solo el signo (positiva o negativa) según SquawkFlow, que calcula con otro método;
su cifra y su historia (desde julio de 2026) no permiten dar percentil.</p>""",
        [("SqueezeMetrics: monitor de DIX y GEX", "https://squeezemetrics.com/monitor/dix"),
         ("SquawkFlow: datos abiertos (segunda fuente)", "https://squawkflow.com/data"),
         ("SqueezeMetrics: informe técnico de la GEX", "https://squeezemetrics.com/download/white_paper.pdf")]),
    "vivo": ("Registro de aciertos en vivo", """
<p><b>Qué es.</b> Cada día la web apunta lo que decía (puntuación de compra, aviso de venta, valoración y cada señal) y, cuando pasa el
tiempo, lo compara con lo que hizo de verdad el S&amp;P 500 (con dividendos) 1, 3, 6 y 12 meses después.</p>
<p><b>Por qué importa.</b> Todas las demás comprobaciones usan los mismos años con los que se eligieron las reglas, y eso las hace parecer mejores
de lo que son. Esta usa datos que no existían cuando se fijaron: es la prueba honesta.</p>
<p><b>Cómo leerla.</b> Con pocos casos no se puede concluir nada: hacen falta años y varios episodios de cada señal. Los días se guardan en
datos/registro_vivo.csv del repositorio.</p>""", []),
    "comprobacion": ("Comprobación histórica de las señales", """
<p><b>Qué es.</b> Repite, con las mismas reglas de la web y los datos de ese día, la comprobación de la puntuación de compra (cada señal y cada
franja) y del aviso de venta (cada vez que saltó) desde 1998.</p>
<p><b>Cuándo.</b> Solo cuando se pulsa «Repetir la comprobación» (como mucho una vez al día). No comprueba la estrategia completa de la cartera
(ANTIFRÁGIL, paso progresivo).</p>
<p><b>Para qué sirve.</b> Para ver si una señal deja de funcionar claramente. No para retocar umbrales: los pesos se fijaron mirando estos mismos
años, y cambiarlos cada vez que algo sale un poco peor sería ajustar la web al pasado.</p>""", []),
    "gamma2": ("Gamma: segunda opinión (I ♡ VOL)", """
<p><b>Qué es.</b> La misma idea que la gamma de SqueezeMetrics, calculada por otra web gratuita (I ♡ VOL) con el supuesto estándar: los creadores de
mercado tienen las opciones call compradas y las put vendidas. Dato del cierre de la víspera.</p>
<p><b>Cómo leerla.</b> Lo útil es su posición frente al último año (percentil): cuanto más bajo, más negativa está la gamma respecto a lo normal.
Su cifra en dinero no se puede comparar con la de SqueezeMetrics ni con la de los bancos: cada uno parte de supuestos distintos sobre qué opciones
tienen los creadores de mercado, y las cifras llegan a diferir en decenas de miles de millones. Las estimaciones de los bancos (p. ej. Morgan Stanley)
no son públicas.</p>
<p>Solo consulta: no se ha comprobado como señal y no influye en ninguna decisión.</p>""",
        [("I ♡ VOL: gamma del S&amp;P 500", "https://ilovevol.app/"), ("I ♡ VOL: histórico de la gamma", "https://ilovevol.app/gex-history")]),
    "dix": ("DIX (SqueezeMetrics)", """
<p>Proporción de las operaciones en mercados opacos (dark pools) sobre acciones del S&amp;P 500 que son compras. Dato diario gratuito de
SqueezeMetrics desde 2011. Solo consulta: no se ha comprobado como señal.</p>""", [("SqueezeMetrics: DIX", "https://squeezemetrics.com/monitor/dix")]),
    "skew": ("SKEW (Cboe)", """
<p><b>Qué es.</b> Mide el precio de las opciones put muy fuera de dinero sobre el S&amp;P 500 frente a las opciones en dinero, a 30 días. Con rentabilidades "normales" valdría 100; sube cuanto más se paga por protegerse de caídas extremas. Suele moverse entre 100 y 150.</p>
<ul><li><b>Alto (más de 140):</b> los grandes inversores pagan mucho por cubrirse del riesgo de cola. Proteger la cartera con puts lejanas sale caro; venderlas paga más prima, a cambio de asumir ese riesgo.</li>
<li><b>No es una señal de caída inminente.</b> Mide el precio de la protección, no la probabilidad real de un desplome. Según algunos analistas, suele estar alto en mercados tranquilos, cuando cubrirse resulta barato en términos absolutos y los fondos compran protección de forma sistemática.</li></ul>
<p><b>Percentiles.</b> El histórico compara con toda su historia desde 1990; el anual, con el último año. El nivel del SKEW ha tendido a subir en las últimas décadas, así que el percentil anual es más útil para ver si está extremo ahora.</p>""",
        [("Cboe: metodología del SKEW", "https://cdn.cboe.com/resources/release_notes/2025/Consultation-Regarding-Proposed-Changes-to-the-Cboe-SKEW-Index.pdf"),
         ("Cboe: origen del skew", "https://www.cboe.com/insights/posts/dawn-of-a-new-era-brings-on-the-existence-of-skew")]),
    "amplitud_sp": ("Amplitud del S&P 500 (solo consulta)", """
<p><b>Qué es.</b> Porcentaje de las acciones del S&amp;P 500 que cierran por encima de su media de 50 sesiones (unos 2,5 meses) y de 200 sesiones (unos 10 meses).
Mide si la caída alcanza a casi todo el mercado o solo a una parte. Ejemplo: 27 % = solo 27 de cada 100 acciones están sobre su media de 50 sesiones.</p>
<p><b>Referencia de suelo (BTIG, Jonathan Krinsky, 1-12-2026 y 16-12-2026, datos de Bloomberg).</b> En el peor momento de cada una de las 11 correcciones
del S&amp;P 500 de más del 10 % desde 1997, entre el 0,2 % y el 17,1 % de sus acciones seguía sobre su media de 50 sesiones: ningún suelo con más del 17 %.
Es una condición necesaria, no suficiente: bajar del 17 % no garantiza el suelo, y con solo 11 casos es una regla de criterio, no calibrada.</p>
<p><b>Por qué no cuenta para ninguna señal.</b> No hay histórico gratuito del dato exacto para comprobarlo con datos propios (el histórico propio empieza
el 04-12-2026). La aproximación con los 11 sectores sí se comprobó desde 1999 y se retiró: tras sus avisos el mercado hizo lo mismo que cualquier día
(confirma el suelo, no lo anticipa).</p>
<p><b>Cómo se calcula aquí.</b> Índices $S5FI (media de 50) y $S5TH (media de 200) de Barchart, cierre de cada sesión, leídos de la página gratuita de EODData.
Si falla, cálculo propio con los cierres de Yahoo Finance de los 503 valores (diferencia medida el 17-12-2026: hasta 1,3 puntos). La caída se mide con
el fondo SPY (sin dividendos) desde su cierre más alto de las últimas 252 sesiones.</p>""",
        [("EODData: $S5FI (media de 50)", "https://www.eoddata.com/stockquote/INDEX/S5FI.htm"),
         ("EODData: $S5TH (media de 200)", "https://www.eoddata.com/stockquote/INDEX/S5TH.htm"),
         ("StockCharts ChartSchool: porcentaje sobre la media", "https://chartschool.stockcharts.com/table-of-contents/market-indicators/percent-above-moving-average")]),
    "putcall": ("Ratio put/call", """
<p><b>Qué es.</b> Volumen diario de opciones put (protección) dividido por el de calls (apuestas alcistas) en Cboe.</p>
<ul><li><b>Acciones:</b> refleja sobre todo al inversor particular; es el más usado como señal.</li>
<li><b>Índices y S&amp;P 500:</b> refleja más las coberturas institucionales; suele ser más alto que el de acciones.</li>
<li><b>Total:</b> la suma de ambos.</li></ul>
<p><b>Lectura.</b> Se usa como indicador contrario: extremos altos (mucho miedo) suelen coincidir con zonas de suelo y extremos bajos (complacencia), con zonas de techo. Mejor con la media de 10 días que con el dato de un día.</p>
<p><b>Cuidado.</b> No sirve para afinar fechas exactas.</p>""",
        [("StockCharts ChartSchool: ratio put/call", "https://chartschool.stockcharts.com/table-of-contents/market-indicators/put-call-ratio"),
         ("AAII: el ratio put/call", "https://www.aaii.com/journal/article/295384-the-put-call-ratio-viewing-market-sentiment-through-options-activity")]),
    "cot": ("Posicionamiento (CFTC)", """
<p><b>Qué es.</b> Informe semanal del regulador de futuros de EE. UU. con las posiciones de los grandes operadores (datos del martes, publicados el viernes).</p>
<ul><li><b>Gestoras:</b> fondos de inversión, pensiones y aseguradoras. Posicionamiento lento y estructural.</li>
<li><b>Fondos apalancados:</b> hedge funds y fondos de gestión tendencial (CTA). Más tácticos y rápidos.</li>
<li><b>Especuladores</b> (materias primas): gestores de dinero (fondos y CTA) que operan por cuenta de terceros.</li></ul>
<p><b>Lectura.</b> Neto = largos menos cortos, en % del interés abierto. Percentiles extremos (≥90 o ≤10 en 3 años) señalan posiciones muy cargadas, que pueden deshacerse con violencia si el mercado se gira.</p>""",
        [("CFTC: notas del informe financiero", "https://www.cftc.gov/idc/groups/public/@commitmentsoftraders/documents/file/tfmexplanatorynotes.pdf"),
         ("CFTC: notas del informe de materias primas", "https://www.cftc.gov/MarketReports/CommitmentsofTraders/DisaggregatedExplanatoryNotes/index.htm"),
         ("OFR: quiénes son los fondos apalancados", "https://financialresearch.gov/hedge-fund-monitor/categories/size/chart-94")]),

    # ---------------- CALENDARIO ----------------
    "blackout": ("Blackout de recompras (estimado)", """
<p><b>Qué es.</b> Periodo en el que la mayoría de empresas deja de recomprar acciones propias por iniciativa propia: desde unas 5 semanas antes de publicar resultados hasta unas 48 horas después. Según Goldman Sachs, las recompras son la mayor fuente de demanda de acciones en EE. UU.</p>
<p><b>Cómo se calcula (empresa por empresa).</b> Para cada empresa del S&amp;P 500 se toma su fecha de resultados: en las próximas 3 semanas, la del calendario de resultados de Nasdaq (anunciada por la empresa o, si aún no, estimada por Zacks); más adelante, la del mismo trimestre del año anterior + 364 días (mismo día de la semana). Se considera en blackout desde 35 días antes hasta 2 días después. El porcentaje es la parte del S&amp;P 500, por capitalización, que está en blackout ese día. «Mayoría en blackout» = más del 50 %.</p>
<p><b>Comprobación.</b> Con este método, el 01-12-2026 estaba en blackout el 7 % del S&amp;P 500; Citadel Securities estimó que el 93 % estaba fuera. Para el cuarto trimestre de 2026, HB Research esperaba que más de la mitad estuviera en blackout desde finales de diciembre hasta mediados de febrero; Goldman Sachs calculó que a comienzos de febrero de 2026 un 59 % de las empresas ya podía recomprar.</p>
<p><b>Cuidado.</b> No hay dato oficial ni obligación legal: es una práctica de cada empresa, y algunas recompran también en blackout con planes programados de antemano. Las fechas lejanas son estimaciones.</p>""",
        [("Goldman Sachs (Kostin), vía Business Insider", "https://www.businessinsider.in/goldman-were-blaming-the-stock-market-sell-off-on-a-pullback-in-buybacks/articleshow/44889114.cms"),
         ("Goldman Sachs: las 48 horas posteriores, vía MarketWatch", "https://macdailynews.com/2015/03/24/goldman-sachs-buy-apple-during-buyback-blackout-period/"),
         ("Goldman Sachs: peso de las recompras, vía Bloomberg", "https://www.bloombergquint.com/markets/goldman-considers-a-world-without-buybacks-it-looks-ominous"),
         ("Calendario de resultados de Nasdaq (fechas y capitalización)", "https://www.nasdaq.com/market-activity/earnings"),
         ("Lista de empresas del S&P 500 (datasets/s-and-p-500-companies)", "https://github.com/datasets/s-and-p-500-companies"),
         ("Citadel Securities (Rubner): 93 % fuera del blackout el 01-12-2026", "https://thedarksideoftheboom.substack.com/p/citadels-scott-rubner-december-technicals"),
         ("HB Research: ventana de recompras del cuarto trimestre de 2026", "https://hbresearch.substack.com/p/buyback-monitor-corporate-buying"),
         ("Goldman Sachs: ventana de recompras a comienzos de febrero de 2026", "https://www.itiger.com/news/1199628050")]),
    "ciclo": ("Ciclo presidencial", """
<p>Rentabilidad media del S&amp;P 500 según el año del mandato presidencial de EE. UU. (datos de Shiller desde 1871).</p>
<p><b>Cuidado.</b> Es un patrón popular sin respaldo académico sólido para el año del mandato; la literatura académica más citada (Santa-Clara y Valkanov, 2003) estudia el partido del presidente, no el año del ciclo. Pocas observaciones: unas 38 por cada año del ciclo.</p>""",
        [("Santa-Clara y Valkanov (2003), Journal of Finance", "https://doi.org/10.1111/1540-6261.00590")]),
    "estacionalidad": ("Estacionalidad mensual", """
<p>Rentabilidad media y mediana del S&amp;P 500 en cada mes del año, y porcentaje de años en que ese mes fue positivo.</p>
<p><b>Evidencia.</b> El efecto más estudiado es "Sell in May" (efecto Halloween): Bouman y Jacobsen (2002) hallaron mejores rentabilidades de noviembre a abril en 36 de 37 mercados. En EE. UU., otros autores atribuyen el resultado a dos meses extremos (octubre de 1987 y agosto de 1998).</p>
<p><b>Cuidado.</b> Efectos débiles e inestables; no deben pesar más que el régimen.</p>""",
        [("Bouman y Jacobsen (2002), American Economic Review", "https://doi.org/10.1257/000282802762024683"),
         ("Crítica en Econ Journal Watch", "https://econjwatch.org/articles/stock-market-efficiency-withstands-another-challenge-solving-the-sell-in-may-buy-after-halloween-puzzle")]),
    "cambio_mes": ("Efecto cambio de mes", """
<p>Las bolsas tienden a subir más en el último día hábil del mes y los tres primeros del siguiente (Lakonishok y Smidt, 1988; Ariel, 1987). Una de las explicaciones propuestas son los flujos de dinero periódicos de fin de mes (nóminas, pensiones, fondos).</p>
<p><b>Cuidado.</b> Útil, como mucho, para afinar el día de una compra ya decidida.</p>""",
        [("McConnell y Xu: el efecto persiste", "https://docs.lib.purdue.edu/ciberwp/43"),
         ("Ariel (1987), Journal of Financial Economics", "https://doi.org/10.1016/0304-405X(87)90066-3")]),
    "Opciones": ("Vencimientos de opciones", """
<ul><li><b>Mensual:</b> tercer viernes de cada mes. Al vencer, se liberan coberturas y cambia la gamma.</li>
<li><b>Trimestral:</b> tercer viernes de marzo, junio, septiembre y diciembre. Vencen a la vez opciones y futuros sobre índices y acciones, y además se rebalancea el S&amp;P 500. Mucho volumen al cierre.</li>
<li><b>VIX:</b> miércoles, 30 días antes del vencimiento mensual del mes siguiente.</li></ul>""", []),
    "Cierres": ("Cierres de trimestre y de año", """
<p>Las gestoras y los fondos de pensiones rebalancean sus carteras y "maquillan" posiciones antes de publicar resultados. Puede haber flujos grandes los últimos días, sobre todo tras trimestres con mucha diferencia entre bolsa y bonos.</p>""", []),
    "Recompras": ("Recompras", """<p>Días en que más de la mitad del S&amp;P 500 (por capitalización) entra en blackout de recompras o sale de él, estimados empresa por empresa. Ver la tarjeta "Blackout de recompras".</p>""", []),
    "Índices": ("Reconstitución de índices Russell", """
<p>FTSE Russell recompone sus índices de EE. UU. (Russell 1000, 2000…). Desde 2026 lo hace dos veces al año, en junio y diciembre. Genera un volumen enorme al cierre del día efectivo, sobre todo en small caps. El día de referencia fija qué empresas entran y salen.</p>""",
        [("FTSE Russell: reconstitución de diciembre de 2026", "https://www.lseg.com/en/media-centre/press-releases/ftse-russell/2026/ftse-russell-begins-december-2026-semi-annual-russell-us-indexes-reconstitution")]),
    "Fed": ("Reuniones de la Fed (FOMC)", """
<p>Decisión de tipos de interés y, en las reuniones trimestrales, nuevas previsiones. El día de la decisión aumenta la volatilidad de bonos, dólar y bolsa.</p>""",
        [("Reserva Federal: calendario", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")]),
    "Datos": ("IPC de EE. UU.", """
<p>Publicación mensual de la inflación (8:30 de Nueva York; normalmente 14:30 en España). Es uno de los datos que más mueve los mercados mientras la inflación sea el centro de la política de la Fed.</p>""",
        [("BLS: calendario del IPC", "https://www.bls.gov/schedule/news_release/cpi.htm")]),
    "Fiscal": ("Fechas fiscales", """
<ul><li><b>31 de marzo:</b> cierre del año fiscal en Japón (repatriación y rebalanceo de inversores japoneses).</li>
<li><b>15 de abril:</b> pago de impuestos en EE. UU. (salida de liquidez).</li>
<li><b>31 de octubre:</b> fin de ejercicio fiscal de muchos fondos de inversión estadounidenses (ventas para materializar pérdidas).</li>
<li><b>Diciembre:</b> ventas de particulares para compensar pérdidas en impuestos; Roll (1983) lo relacionó con el rebote de enero.</li></ul>""", []),
}


# ----------------------------------------------------------------------------
# CONFIGURACIÓN
# ----------------------------------------------------------------------------

# ----------------------------------------------------------------------------
# CURVAS DE FUTUROS (contango / backwardation)
# ----------------------------------------------------------------------------
CME_LIQ = "https://www.cmegroup.com/markets/"
_CAP_FUENTE = "<p class='nota'>Datos: cierres diarios del S&amp;P 500 (fondo SPY, precio sin ajustar; de Tiingo o, si no da servicio, de Yahoo Finance: el detector de fallos dice cuál se ha usado) y del VIX (Cboe). Es uno de los 8 indicios de la capitulación a corto: la señal salta cuando se cumplen 6 o más el mismo día.</p>"
INFO["cap_0"] = ("VIX de 30 o más", "<p>El VIX mide cuánto esperan que se mueva el S&amp;P 500 en los próximos 30 días, según los precios de las opciones. "
    "En calma suele estar entre 12 y 20; <b>30 o más</b> indica miedo fuerte. Se cumple si el último cierre del VIX es de 30 o más.</p>" + _CAP_FUENTE, [])
INFO["cap_1"] = ("VIX disparado frente a su media", "<p>Compara el VIX de hoy con su media de las últimas 50 sesiones (unos 2,5 meses). Se cumple si "
    "el VIX es al menos <b>1,5 veces</b> esa media: no basta con que el miedo sea alto, tiene que haber subido de golpe. Ejemplo: media 16 y VIX hoy 24 → 1,5 veces.</p>" + _CAP_FUENTE, [])
INFO["cap_2"] = ("RSI diario por debajo de 30", "<p>El RSI (índice de fuerza relativa, 14 sesiones, método de Wilder) compara lo que el S&amp;P 500 ha subido en los días "
    "de subida con lo que ha bajado en los de bajada. Va de 0 a 100: por debajo de <b>30</b> se considera sobreventa (ha caído mucho y muy seguido). Se cumple con el RSI del último cierre diario por debajo de 30.</p>" + _CAP_FUENTE, [])
INFO["cap_3"] = ("RSI semanal por debajo de 30", "<p>El mismo RSI de 14 periodos, pero con cierres de viernes: 14 semanas. Llegar a menos de <b>30</b> en semanal es mucho más raro que en "
    "diario: exige semanas seguidas de caídas. Se cumple con el RSI de la última semana cerrada (o en curso) por debajo de 30.</p>" + _CAP_FUENTE, [])
INFO["cap_4"] = ("Caída del 10 % o más en 20 sesiones", "<p>Cuánto ha cambiado el precio del S&amp;P 500 respecto al cierre de hace 20 sesiones (un mes de bolsa). "
    "Se cumple si ha caído un <b>10 % o más</b>: una caída rápida, típica de los momentos de pánico.</p>" + _CAP_FUENTE, [])
INFO["cap_5"] = ("Precio muy por debajo de su media de 50 sesiones", "<p>Distancia del último cierre del S&amp;P 500 a su precio medio de las últimas 50 sesiones. "
    "Se cumple si está un <b>8 % o más por debajo</b>: el precio se ha alejado mucho de su tendencia reciente, como una goma muy estirada.</p>" + _CAP_FUENTE, [])
INFO["cap_6"] = ("Sentimiento sin CAPE por debajo de 20", "<p>Termómetro de 0 (pánico) a 100 (euforia) con datos diarios. Es la media de dos percentiles calculados con toda la historia "
    "disponible hasta ese día: (1) lo bajo que está el VIX (VIX bajo = calma, puntúa alto) y (2) lo lejos que está el S&amp;P 500 por encima de su media de 1.000 sesiones "
    "(unos 4 años). No usa el CAPE porque es mensual. Se cumple por debajo de <b>20</b>: miedo alto y precio hundido respecto a su tendencia larga a la vez.</p>" + _CAP_FUENTE, [])
INFO["cap_7"] = ("Desplome del sentimiento en 20 sesiones", "<p>Cuánto ha bajado ese mismo sentimiento en las últimas 20 sesiones, medido en desviaciones típicas: se divide la caída "
    "entre lo que suele moverse el sentimiento en 20 sesiones (calculado con toda la historia). Se cumple con una caída de <b>1,5 desviaciones típicas o más</b>: el ánimo "
    "se ha hundido mucho más deprisa de lo normal, no solo está bajo.</p>" + _CAP_FUENTE, [])
INFO["detector"] = ("Detector de fallos", """
<p>Revisa en cada actualización todas las fuentes de la web y avisa de cada caso, diciendo qué se ha hecho de verdad con el dato:</p>
<ul><li><b>No se ha podido descargar</b>: la fuente falló hoy (caída, cambio de formato, límite de peticiones…).</li>
<li><b>Copia guardada</b>: la descarga falló y se usa el último dato guardado (con su fecha).</li>
<li><b>Respaldo</b>: la fuente habitual no dio servicio y el dato viene de otra fuente (por ejemplo, precios de Yahoo Finance en lugar de Tiingo).</li>
<li><b>Otros avisos</b>: un cálculo que no se pudo hacer o un dato que queda fuera; el texto dice cuál y por qué.</li>
<li><b>Retraso anómalo</b>: el dato es más viejo de lo normal para su frecuencia. En las series de FRED se compara con el calendario oficial de
publicación (si la fecha programada ya pasó y FRED no tiene el dato nuevo); en las demás, por antigüedad: diarias más de 5 días, semanales más
de 10, mensuales más de 105, trimestrales más de 200; los flujos de la Fed (Z.1), 2 semanas después de la fecha esperada.</li></ul>
<p>Además, la línea de arriba comprueba en tu navegador cuándo se generó la página: si han pasado más de 28 horas, la actualización automática
no ha funcionado y sale un aviso rojo también en lo alto de la página.</p>
<p>«Ver en la fuente» abre la página de donde sale el dato, para comprobar si allí ya está publicado y el fallo es de la conexión con esta web.</p>""", [])
INFO["vx_curva"] = ("Curva de futuros del VIX", """
<p><b>Qué es.</b> El precio de liquidación diario de cada vencimiento mensual de los futuros del VIX (Cboe, mercado CFE), de más cercano a más lejano. Es la curva oficial, gratuita, que publica el propio mercado cada tarde.</p>
<ul><li><b>Contango</b> (lo normal en calma): cada vencimiento vale más que el anterior. El mercado espera que la volatilidad de ahora suba con el tiempo hacia su media.</li>
<li><b>Backwardation</b> (inversión): el primer vencimiento vale más que el segundo. Aparece en pánicos: se paga más por protegerse ya que dentro de meses.</li></ul>
<p><b>En esta web.</b> Primer vencimiento ÷ segundo: 1,02 o más, backwardation (miedo agudo); entre 0,98 y 1,02, plana (los dos vencimientos a menos de un 2 % entre sí: tensión); 0,98 o menos, contango. Al lado, el percentil de esa ratio en el último año (histórico propio, desde que la web guarda la curva): percentil alto = contango más débil de lo habitual, más tensión. También se muestra la pendiente del 4.º al 7.º vencimiento, menos ruidosa.</p>
<p><b>Diferencia con VIX/VIX3M.</b> VIX y VIX3M son índices calculados con opciones del S&amp;P 500 (volatilidad esperada a 1 y 3 meses); los futuros son contratos que cotizan y además reflejan la prima que cobra el mercado por asegurar. Suelen decir lo mismo; cuando discrepan, los futuros muestran dónde se cubre de verdad el dinero.</p>
<p><b>Cuidado.</b> En los días previos al vencimiento (miércoles a mitad de mes) el primer contrato converge al VIX de contado y la ratio da saltos: cuando le queda una semana o menos, la etiqueta se calcula con 2.º ÷ 3.º (la web lo indica). Conviene mirar también el 4→7. Solo información: no cambia ninguna regla.</p>""",
    [("Cboe: liquidaciones diarias (CSV por fecha)", "https://www.cboe.com/us/futures/market_statistics/settlement/"),
     ("VIX Central: curva e histórico (gratis)", "http://vixcentral.com/"),
     ("Cboe: especificaciones de los futuros VX", "https://www.cboe.com/tradable_products/vix/vix_futures/")])

INFO["curvas_mp"] = ("Curvas de futuros de materias primas", """
<p><b>Qué es.</b> El precio de cada vencimiento de los futuros, ordenado en el tiempo. Se compara el primer vencimiento con el del mismo mes del año siguiente (así se elimina la estacionalidad del gas, que es más caro en invierno).</p>
<ul><li><b>Backwardation</b> (el futuro lejano más barato): el mercado paga más por tener la materia ya. Suele indicar escasez y existencias bajas.</li>
<li><b>Contango</b> (el futuro lejano más caro): hay oferta de sobra y cuesta almacenarla y financiarla.</li></ul>
<p><b>Por qué importa para la cartera.</b> Un fondo de materias primas (DBC, CPER, USO...) no tiene la materia: tiene futuros y los renueva. Con backwardation, cada renovación compra más barato y suma rentabilidad; con contango, la resta. Aproximación de esa ganancia o pérdida en un año <b>si el contado no cambia</b>: precio del 1.<sup>er</sup> vencimiento ÷ precio a 12 meses − 1. DBC no usa siempre el primer vencimiento (elige el contrato con mejor renovación), así que su coste real puede ser menor.</p>
<p><b>En esta web.</b> Diferencia del primer vencimiento al de 12 meses después: por debajo de −2 %, backwardation; por encima de +2 %, contango; entre medias, plana (umbral de criterio, solo descriptivo). La columna «Renovación a 12 meses» es la ganancia o pérdida aproximada de renovar durante un año <b>si el contado no cambia</b>. Al lado, el percentil de esa diferencia en el histórico propio (se guarda cada día desde el 27-11-2026). Solo información: no cambia ninguna regla.</p>
<p><b>Datos.</b> Brent, WTI, gas de EE. UU. (Henry Hub) y cobre: precio de liquidación oficial de cada vencimiento (publicado por el mercado y difundido por CNBC) o, si aún no está publicado, el último precio negociado (la tabla dice cuál de los dos se usa). Gas europeo (TTF): último precio negociado del día en ICE Endex, con 15 minutos de retraso, gratuito según la política de datos de ICE. Si CNBC falla, el Brent se toma de ICE.</p>
<p><b>Por qué no el oro.</b> Está casi siempre en contango por el coste de financiarlo (aprox. el tipo de interés): su curva dice poco.</p>""",
    [("ICE: Brent, precios por vencimiento", "https://www.ice.com/products/219/Brent-Crude-Futures/data"),
     ("ICE Endex: gas TTF, precios por vencimiento", "https://www.ice.com/products/27996665/Dutch-TTF-Natural-Gas-Futures/data"),
     ("ICE: política de datos (datos retrasados sin coste)", "https://www.ice.com/publicdocs/futures/ICE_Futures_Europe_Market_Data_Policy.pdf"),
     ("CME: petróleo WTI, liquidaciones", CME_LIQ + "energy/crude-oil/light-sweet-crude.settlements.html"),
     ("CME: Brent, liquidaciones", CME_LIQ + "energy/crude-oil/brent-crude-oil.settlements.html"),
     ("CME: gas natural, liquidaciones", CME_LIQ + "energy/natural-gas/natural-gas.settlements.html"),
     ("CME: cobre, liquidaciones", CME_LIQ + "metals/base/copper.settlements.html"),
     ("Erb y Harvey (2006), The Strategic and Tactical Value of Commodity Futures", "https://doi.org/10.2469/faj.v62.n2.4083"),
     ("Gorton, Hayashi y Rouwenhorst (2013), The Fundamentals of Commodity Futures Returns", "https://doi.org/10.1093/rof/rfs019")])

MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]



CARPETA_WEB = "docs"
CARPETA_DATOS = "datos"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}

_INI = grabadora.ahora()       # al rehacer la web sin consultas, la hora de la actualización grabada
AHORA = _INI.tz_convert(None)
AHORA_MADRID = _INI.tz_convert("Europe/Madrid").tz_localize(None)   # hora peninsular real (invierno y verano)
HOY = AHORA.normalize()
# Datos completos hasta ayer; última semana cerrada = último viernes <= ayer
_REF = HOY - pd.Timedelta(days=1)
ULTIMO_VIERNES = _REF - pd.Timedelta(days=(_REF.weekday() - 4) % 7)
_NY = _INI.tz_convert("America/New_York")
HOY_NY = _NY.tz_localize(None).normalize()
# Sesión de hoy en EE. UU. ya cerrada (la actualización diaria es a partir de las 06:17 de España: 00:17 en Nueva York, sesión anterior cerrada)
SESION_CERRADA = _NY.weekday() < 5 and (_NY.hour, _NY.minute) >= (16, 20)

MOTORES = [
    ("ACWI", "RV global"), ("SPY", "RV EE. UU."), ("RSP", "RV EE. UU. equiponderada"),
    ("VGK", "RV Europa"), ("WXUS", "RV desarrollados sin EE. UU."), ("EEM", "RV emergentes"), ("QQQ", "Nasdaq"),
    ("IWM", "Small caps EE. UU."), ("VTV", "Value"), ("VUG", "Growth"),
    ("MTUM", "Momentum"), ("QUAL", "Calidad"), ("BTAL", "Anti-beta"),
    ("TLT", "Bonos largos"), ("IEF", "Bonos medios"), ("TIP", "Bonos ligados a inflación"),
    ("HYG", "High yield"), ("DBC", "Materias primas"), ("XLE", "Energía"),
    ("GLD", "Oro"), ("URA", "Uranio"), ("UUP", "Dólar"), ("FXE", "Euro"),
    ("DBMF", "Managed futures"), ("VIXY", "Volatilidad"),
]
REFERENCIA = "BIL"
# Se descargan en diario (mismas consultas): SPY y los 11 sectores (amplitud sobre la media de 50 sesiones)
DIARIOS_TIINGO = {"SPY", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU", "XLRE", "XLC"}
OTROS_TIINGO = ["CPER", "URTH", "IEMG", "SHY",
                "BIZD", "JBBB", "JAAA",                                   # crédito privado (aproximación)
                "XLK", "XLF", "XLV", "XLY", "XLP", "XLI", "XLB", "XLU", "XLRE", "XLC"]   # amplitud por sectores (XLE ya es motor)

# Índices para las condiciones de indexación: (ticker, nombre, ¿EE. UU.?)

GRUPO = {
    "ACWI": "Renta variable", "SPY": "Renta variable", "RSP": "Renta variable", "VGK": "Renta variable", "WXUS": "Renta variable",
    "EEM": "Renta variable", "QQQ": "Renta variable", "IWM": "Renta variable",
    "VTV": "Factores", "VUG": "Factores", "MTUM": "Factores", "QUAL": "Factores",
    "TLT": "Renta fija", "IEF": "Renta fija", "TIP": "Renta fija", "HYG": "Crédito",
    "DBC": "Materias primas", "XLE": "Materias primas", "GLD": "Materias primas", "URA": "Materias primas",
    "UUP": "Divisas", "FXE": "Divisas", "BTAL": "Alternativos", "DBMF": "Alternativos", "VIXY": "Alternativos",
}
COLOR_GRUPO = {"Renta variable": "#2f6fdb", "Factores": "#8e44ad", "Renta fija": "#1f9d55",
               "Crédito": "#a0672a", "Materias primas": "#e67e22", "Divisas": "#c0392b",
               "Alternativos": "#16a085"}
B100_SEMANAS = 260          # historia máxima de la vista en base 100 (5 años)
EXCLUIR_TOP = {"Alternativos"}      # coberturas y estrategias: fuera de la tendencia por motor
MOTOR_INICIAL = "SPY"             # único motor marcado de inicio en la vista en base 100
TERCIO_CLAVE, TERCIO_COLOR = "TERCIO", "#d81b60"   # Tercio Capital A en la vista en base 100 (marcado de inicio)
REF_EUR = "€STR"                                  # referencia de liquidez de la vista en base 100 en euros
DESC = {
    "ACWI": "iShares MSCI ACWI: bolsa mundial, países desarrollados y emergentes.",
    "SPY": "SPDR S&P 500: las 500 mayores empresas de EE. UU., ponderadas por tamaño.",
    "RSP": "Invesco S&P 500 Equal Weight: las mismas 500 empresas, todas con el mismo peso.",
    "VGK": "Vanguard FTSE Europe: bolsa de Europa desarrollada.",
    "WXUS": "Índice MSCI World ex USA (código 991000; datos oficiales de MSCI, con dividendos netos en dólares): grandes y medianas empresas de 22 países desarrollados, sin EE. UU. No es un ETF; lo replican ETF UCITS como Xtrackers MSCI World ex USA (IE0006WW1TQ4).",
    "EEM": "iShares MSCI Emerging Markets: bolsa de países emergentes.",
    "QQQ": "Invesco QQQ: Nasdaq-100, las 100 mayores empresas no financieras del Nasdaq (sesgo tecnológico).",
    "IWM": "iShares Russell 2000: empresas pequeñas de EE. UU.",
    "VTV": "Vanguard Value: empresas de EE. UU. baratas por valoración.",
    "VUG": "Vanguard Growth: empresas de EE. UU. de alto crecimiento.",
    "MTUM": "iShares MSCI USA Momentum: acciones de EE. UU. con mejor comportamiento reciente.",
    "QUAL": "iShares MSCI USA Quality: empresas de EE. UU. rentables, poco endeudadas y estables.",
    "BTAL": "Fondo anti-beta de AGF: compra acciones de beta baja y vende las de beta alta en igual importe. Aproximación a market neutral.",
    "TLT": "iShares 20+ Year Treasury: bonos del Tesoro de EE. UU. a más de 20 años.",
    "IEF": "iShares 7-10 Year Treasury: bonos del Tesoro de EE. UU. a 7-10 años.",
    "TIP": "iShares TIPS: bonos del Tesoro de EE. UU. ligados a la inflación.",
    "HYG": "iShares iBoxx High Yield: bonos corporativos de alto rendimiento en dólares.",
    "DBC": "Invesco DB Commodity: cesta diversificada de futuros de materias primas.",
    "XLE": "Energy Select Sector SPDR: sector energía del S&P 500.",
    "GLD": "SPDR Gold Shares: oro físico.",
    "URA": "Global X Uranium: empresas de minería y combustible de uranio.",
    "UUP": "Invesco DB US Dollar Bullish: dólar frente a una cesta de divisas desarrolladas.",
    "FXE": "Invesco CurrencyShares Euro: euro frente al dólar.",
    "DBMF": "iMGP DBi Managed Futures: réplica de los fondos de gestión tendencial.",
    "VIXY": "ProShares VIX Short-Term Futures: futuros del VIX a corto plazo. Sube en los picos de miedo y pierde valor con el tiempo en mercados tranquilos.",
    "BIL": "SPDR 1-3 Month T-Bill: letras del Tesoro de EE. UU., la referencia de liquidez.",
    "SHY": "iShares 1-3 Year Treasury Bond: bonos del Tesoro de EE. UU. a 1–3 años (bonos cortos).",
    "URTH": "iShares MSCI World: bolsa de países desarrollados.",
    "IEMG": "iShares Core MSCI Emerging Markets: emergentes de empresas grandes, medianas y pequeñas (índice IMI).",
    "CPER": "United States Copper Index Fund: futuros de cobre.",
    "BIZD": "VanEck BDC Income ETF: sociedades de desarrollo empresarial (BDC), que prestan a empresas medianas. Aproximación al crédito privado.",
    "JBBB": "Janus Henderson B-BBB CLO ETF: tramos BBB y BB de titulizaciones de préstamos apalancados (CLO).",
    "JAAA": "Janus Henderson AAA CLO ETF: tramos AAA de CLO.",
    "XLK": "Sector tecnología del S&P 500.", "XLF": "Sector financiero del S&P 500.", "XLV": "Sector salud del S&P 500.",
    "XLY": "Sector consumo discrecional del S&P 500.", "XLP": "Sector consumo básico del S&P 500.", "XLI": "Sector industria del S&P 500.",
    "XLB": "Sector materiales del S&P 500.", "XLU": "Sector servicios públicos del S&P 500.", "XLRE": "Sector inmobiliario del S&P 500.",
    "XLC": "Sector comunicaciones del S&P 500.",
}


def tk(t):
    return f'<span class="tk" data-tip="{html.escape(t + " · " + DESC.get(t, ""))}">{html.escape(t)}</span>'


FRED_SERIES = {
    "T10YIE": "Inflación implícita 10 años",
    "CPIAUCSL": "IPC EE. UU.",
    "DFII10": "Tipo real 10 años (TIPS)",
    "SAHMREALTIME": "Regla de Sahm",
    "BAA10Y": "Diferencial Baa − bono 10 años",
    "BAMLH0A0HYM2": "Diferencial high yield (ICE BofA)",
    "T10Y3M": "Curva 10 años − 3 meses",
    "NFCI": "Condiciones financieras (Chicago Fed)",
    "WALCL": "Balance de la Fed",
    "WTREGEN": "Cuenta del Tesoro",
    "RRPONTSYD": "Repo inverso",
    "DTWEXBGS": "Dólar (índice amplio)",
    "M2SL": "Masa monetaria M2",
}

CBOE_INDICES = ["VIX", "VIX3M", "COR3M", "DSPX", "SKEW"]

# Calendarios oficiales (revisar cada año)
FOMC = [
    ("2026-12-08", "2026-12-09"),
    ("2027-01-26", "2027-01-27"), ("2027-03-16", "2027-03-17"),
    ("2027-04-27", "2027-04-28"), ("2027-06-08", "2027-06-09"),
    ("2027-07-27", "2027-07-28"), ("2027-09-14", "2027-09-15"),
    ("2027-10-26", "2027-10-27"), ("2027-11-16", "2027-11-17"),
    ("2028-01-25", "2028-01-26"),
]
# Calendario revisado de la Fed (12-11-2026): la reunión del 26-27 de octubre de 2027 se dedica a la estrategia, sin decisión de tipos
FOMC_SIN_DECISION = {"2027-10-27"}
IPC_EEUU = [
    "2026-12-10", "2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13",
    "2027-05-12", "2027-06-10", "2027-07-14", "2027-08-11", "2027-09-14",
    "2027-10-14", "2027-11-10", "2027-12-10",
]

ERRORES = []   # (fuente, mensaje)
BRUTO = {}     # ticker -> cierres sin ajustar (para enlazar el precio provisional con la serie ajustada)
AVISOS = []    # (fuente, mensaje[, estado]) datos de la copia guardada, del respaldo de Yahoo u otros avisos; estado: "copia", "respaldo" o texto propio
YAHOO_ULT = {}  # ticker -> (fecha en Nueva York, último cierre diario sin ajustar) leído con el respaldo de Yahoo Finance
EST_AVISO = {"copia": "Se usa la COPIA GUARDADA", "respaldo": "Se usa el RESPALDO (Yahoo Finance)", "segunda": "Se usa la SEGUNDA FUENTE"}


def tipo_aviso(a):
    """Qué pasa realmente con el dato de un aviso: estado explícito o, si no lo trae, deducido del propio mensaje."""
    if len(a) > 2 and a[2]:
        return a[2]
    m = str(a[1])
    if "Yahoo Finance" in m:
        return "respaldo"
    if "copia guardada" in m.lower() or "histórico guardado" in m.lower():
        return "copia"
    return "AVISO (ver detalle)"
TIINGO_LIMITE_HORA = 50
TIINGO_USO = []   # momentos (UTC) de las peticiones a Tiingo de esta ejecución
# Consumo de las fuentes (20-12-2026): cuántas consultas hace la web a cada servidor, para estimar cuánto cupo queda
CONSULTAS = {}         # servidor -> {"n": peticiones, "bytes": bytes recibidos, "t": [momentos]}
CUPO_AGOTADO = {}      # servidor -> lo que respondió al agotarse el cupo (HTTP 429)
TIINGO_SIMBOLOS = set()


def _apuntar(host, nbytes=0):
    c = CONSULTAS.setdefault(host, {"n": 0, "bytes": 0, "t": []})
    c["n"] += 1
    c["bytes"] += int(nbytes or 0)
    c["t"].append(grabadora.hora())
FECHAS = {}    # fuente -> última fecha disponible


# ----------------------------------------------------------------------------
# UTILIDADES
# ----------------------------------------------------------------------------

INICIO = time.time()
LIMITE_DESCARGAS = INICIO + 10 * 60   # nunca más de 10 minutos descargando
SERVIDOR_FALLOS = {}                   # servidor -> fallos seguidos
SERVIDOR_CAIDO = set()                 # servidores que no se vuelven a intentar hoy


class NoEncontrado(Exception):
    pass


def get(url, params=None, intentos=2, espera=2, timeout=(10, 30), cabeceras=None):
    from urllib.parse import urlparse
    host = urlparse(url).netloc
    if host in SERVIDOR_CAIDO:
        raise RuntimeError(f"{host} no responde hoy (omitido)")
    ultimo = ""
    for i in range(intentos):
        try:
            r = requests.get(url, params=params, headers={**UA, **(cabeceras or {})}, timeout=timeout)
            _apuntar(host, len(r.content or b"") if r.status_code == 200 else 0)
            if r.status_code == 200:
                SERVIDOR_FALLOS[host] = 0
                return r
            if r.status_code == 404:
                raise NoEncontrado("HTTP 404")
            if r.status_code == 429:          # límite: no insistir
                SERVIDOR_CAIDO.add(host)
                CUPO_AGOTADO[host] = (r.text or "")[:120]
                if "bandwidth" in r.text.lower():
                    raise RuntimeError("HTTP 429: agotados los datos del mes del plan gratuito (1 GB al mes)")
                raise RuntimeError("HTTP 429 (límite de peticiones)")
            ultimo = f"HTTP {r.status_code}"
            if 400 <= r.status_code < 500:
                raise RuntimeError(ultimo)
        except (NoEncontrado, RuntimeError):
            raise
        except Exception as e:  # noqa  (tiempo agotado, conexión cortada...)
            _apuntar(host)
            ultimo = str(e)[:120]
        if i < intentos - 1:
            time.sleep(espera)
    SERVIDOR_FALLOS[host] = SERVIDOR_FALLOS.get(host, 0) + 1
    if SERVIDOR_FALLOS[host] >= 2:
        SERVIDOR_CAIDO.add(host)
    raise RuntimeError(ultimo)


# --- Salvoconducto común de todas las descargas: si una fuente falla, se usa la última copia buena guardada
# (carpeta copias/, que el flujo de GitHub conserva entre ejecuciones con su caché; no va a la web ni al repositorio).
# La copia se dice siempre: detector de fallos («Se usa la COPIA GUARDADA», con su fecha), estado del dato y «SIN CONFIRMAR» en su bloque.
import pickle
CARPETA_COPIAS = "copias"
COPIAS = {}          # nombre de la descarga -> fecha de la copia usada hoy
COPIA_IDS = set()    # primer argumento de las descargas sustituidas por su copia (p. ej. la serie de FRED)
SIN_COPIA = ("Precio ", "Precios de la semana", "Calendario y versiones", "Blackout")   # tienen su propio respaldo o no devuelven datos
# Modo prueba (solo a mano, nunca en la ejecución diaria): PRUEBA_SIN="shiller,sahm" anula esas descargas; PRUEBA_SIN_COPIA=1 sin copias
PRUEBA_SIN = [x.strip().lower() for x in os.environ.get("PRUEBA_SIN", "").split(",") if x.strip()]
PRUEBA_SIN_COPIA = os.environ.get("PRUEBA_SIN_COPIA", "") == "1"
PRUEBA_SIN_SEGUNDA = os.environ.get("PRUEBA_SIN_SEGUNDA", "") == "1"   # solo pruebas: sin segundas fuentes
# Segundas fuentes (salvoconducto de verdad: otra fuente, no una copia). Si la fuente habitual falla y no hay copia que se pueda demostrar
# vigente, se descarga de la segunda fuente y se dice (detector, estado del dato y, si su cifra puede diferir, «SIN CONFIRMAR» en el bloque).
SEGUNDAS = {}         # nombre de la descarga o identificador (p. ej. serie de FRED) -> (función, fuente, diferencia posible o None)
SEGUNDAS_USADAS = {}  # nombre de la descarga -> (fuente, diferencia posible) usada hoy
SEGUNDA_IDS = {}      # primer argumento de la descarga (p. ej. serie de FRED) -> (fuente, diferencia posible) usada hoy


def _ruta_copia(nombre):
    return os.path.join(CARPETA_COPIAS, re.sub(r"[^A-Za-z0-9]+", "_", nombre).strip("_")[:120] + ".pkl")


def _metas_cambiadas(antes):
    out = {}
    for k_, v_ in bloques.META.items():
        try:
            igual = antes.get(k_) == v_
        except Exception:  # noqa  (comparación imposible: se toma como cambiada)
            igual = False
        if not igual:
            out[k_] = dict(v_)
    return out


def _estado_por_antiguedad(m):
    try:
        obs, fr_ = pd.Timestamp(m["obs"]), str(m.get("frecuencia") or "D")
    except Exception:  # noqa
        return m.get("estado")
    tope = {"D": 5, "W": 10, "B": 21, "M": 105, "Q": 200, "S": 400, "A": 500}.get(fr_[:1], 30)
    ref = HOY_NY if fr_.startswith("D") else HOY
    return "AL DÍA" if (ref - obs).days <= tope else "PENDIENTE"


def _copia_vigente(fn, a, fecha):
    """Una copia guardada solo vale si se puede DEMOSTRAR que sigue siendo el dato vigente (nunca un dato desfasado):
    - guardada hoy, o
    - serie de FRED cuyo calendario de publicaciones no tiene ninguna publicación desde el día de la copia (incluido) hasta hoy.
    Devuelve el motivo si vale; None si no se puede demostrar."""
    f0 = pd.Timestamp(fecha).normalize()
    if f0 == pd.Timestamp(AHORA_MADRID).normalize():
        return "guardada hoy"
    if a and isinstance(a[0], str) and getattr(fn, "__name__", "") in ("fred", "serie_fred"):
        try:
            cal = json.load(open(os.path.join(CARPETA_DATOS, "fred_publicaciones.json"), encoding="utf-8"))
            rid = (cal.get(a[0]) or [None])[0]
            c = (cal.get("_calendarios") or {}).get(str(rid)) or {}
            fechas = [pd.Timestamp(x) for x in c.get("fechas", [])]
        except Exception:  # noqa
            return None
        if rid is None or not fechas or not any(f_ > HOY for f_ in fechas):
            return None                     # sin calendario fiable: no se puede demostrar
        if any(f0 <= f_ <= HOY for f_ in fechas):
            return None                     # ha habido (o pudo haber) publicación nueva desde la copia
        return f"sin publicaciones nuevas en FRED desde el {f0:%d-%m-%Y} (calendario de la publicación)"
    return None


def seguro(nombre, fn, *a, **k):
    con_copia = not nombre.startswith(SIN_COPIA)
    antes = {k_: dict(v_) for k_, v_ in bloques.META.items()} if con_copia else {}
    t0 = time.time()
    try:
        if grabadora.vencido(LIMITE_DESCARGAS, nombre):
            raise RuntimeError("sin tiempo")
        if PRUEBA_SIN and any(p_ in nombre.lower() for p_ in PRUEBA_SIN):
            raise RuntimeError("PRUEBA: descarga anulada a propósito")
        r = fn(*a, **k)
        print(f"[{time.time() - INICIO:5.0f}s] {nombre}: ok ({time.time() - t0:.0f}s)", flush=True)
        if con_copia and r is not None and not PRUEBA_SIN:
            try:
                os.makedirs(CARPETA_COPIAS, exist_ok=True)
                with open(_ruta_copia(nombre), "wb") as f_c:
                    pickle.dump({"fecha": AHORA_MADRID, "r": r, "metas": _metas_cambiadas(antes)}, f_c)
            except Exception as ex_c:  # noqa
                print(f"   (copia de {nombre} no guardada: {str(ex_c)[:80]})", flush=True)
        return r
    except Exception as e:  # noqa
        err = str(e)[:180]
        print(f"[{time.time() - INICIO:5.0f}s] {nombre}: FALLO ({time.time() - t0:.0f}s) {err[:120]}", flush=True)
        c = None
        if con_copia and not PRUEBA_SIN_COPIA:
            try:
                with open(_ruta_copia(nombre), "rb") as f_c:
                    c = pickle.load(f_c)
            except Exception:  # noqa  (sin copia)
                c = None
        motivo_copia = ""
        if c is not None and c.get("r") is not None:
            fecha = pd.Timestamp(c["fecha"]) - pd.Timedelta(days=int(os.environ.get("PRUEBA_COPIA_DIAS") or 0))   # solo pruebas: copia más antigua
            vigente = _copia_vigente(fn, a, fecha)
            if vigente is not None:
                COPIAS[nombre] = fecha
                if a and isinstance(a[0], str):
                    COPIA_IDS.add(a[0])
                for k_, m_ in (c.get("metas") or {}).items():
                    m_ = dict(m_)
                    m_["valor_estado"] = "COPIA GUARDADA"
                    m_["estado"] = _estado_por_antiguedad(m_)
                    bloques.META[k_] = m_
                AVISOS.append((nombre, f"no se pudo descargar hoy ({err[:90]}); se usa la copia guardada el {fecha:%d-%m-%Y}, que sigue siendo el "
                                       f"dato vigente: {vigente}", "copia"))
                print(f"   -> se usa la copia guardada el {fecha:%d-%m-%Y}", flush=True)
                return c["r"]
            motivo_copia = f" (la copia guardada del {fecha:%d-%m-%Y} no se usa: no se puede demostrar que siga vigente)"
            print(f"   -> copia del {fecha:%d-%m-%Y} descartada: no se puede demostrar que siga vigente", flush=True)
        alt = SEGUNDAS.get(nombre) or (SEGUNDAS.get(a[0]) if a and isinstance(a[0], str) else None)
        if alt is not None and not PRUEBA_SIN_SEGUNDA and err != "sin tiempo":
            f_alt, fuente_alt, dif_alt = alt
            t1 = time.time()
            try:
                r = f_alt(*a, **k)
                if r is None or (hasattr(r, "__len__") and len(r) == 0):
                    raise RuntimeError("sin datos")
                _at = getattr(r, "attrs", None) or {}          # una segunda fuente con varias opciones dice cuál ha usado
                fuente_alt, dif_alt = _at.get("fuente_alt", fuente_alt), _at.get("dif_alt", dif_alt)
                SEGUNDAS_USADAS[nombre] = (fuente_alt, dif_alt)
                if a and isinstance(a[0], str):
                    SEGUNDA_IDS[a[0]] = (fuente_alt, dif_alt)
                ult_ = ""
                try:
                    ult_ = f"; último dato {pd.Timestamp(r.index[-1]):%d-%m-%Y}"
                except Exception:  # noqa
                    pass
                AVISOS.append((nombre, f"no se pudo descargar de su fuente habitual ({err[:90]}){motivo_copia}; se usa la segunda fuente: {fuente_alt}{ult_}"
                                       + (f". OJO: {dif_alt}" if dif_alt else ""), "segunda"))
                print(f"   -> segunda fuente ({fuente_alt}): ok ({time.time() - t1:.0f}s)", flush=True)
                return r
            except Exception as ex_a:  # noqa
                err = f"{err[:110]}; segunda fuente ({fuente_alt}): {str(ex_a)[:70]}"
                print(f"   -> segunda fuente ({fuente_alt}): FALLO {str(ex_a)[:80]}", flush=True)
        ERRORES.append((nombre, err + motivo_copia))
        return None


def semanal(s):
    if s is None or len(s) == 0:
        return None
    w = s.resample("W-FRI").last().dropna()
    return w[w.index <= ULTIMO_VIERNES]


def mensual(s):
    if s is None or len(s) == 0:
        return None
    return s.resample("MS").last().dropna()


def pct(s, valor=None):
    s = s.dropna()
    if len(s) == 0:
        return np.nan
    v = s.iloc[-1] if valor is None else valor
    return float((s <= v).mean() * 100)


TOPE_DIAS = {"D": 5, "W": 10, "B": 21, "M": 105, "Q": 200, "S": 400, "A": 500}
TXT_FREC = {"D": "diaria", "W": "semanal", "B": "quincenal", "M": "mensual", "Q": "trimestral", "S": "semestral", "A": "anual"}
URL_FUENTE = [("Tiingo", "https://www.tiingo.com/"), ("Precio", "https://www.tiingo.com/"), ("Cboe", "https://www.cboe.com/us/indices/"),
              ("Futuros", "https://www.cboe.com/us/futures/market_statistics/settlement/"), ("SqueezeMetrics", "https://squeezemetrics.com/monitor/dix"),
              ("Shiller", "https://shillerdata.com/"), ("MOVE", "https://www.cnbc.com/quotes/.MOVE"), ("DXY", "https://www.cnbc.com/quotes/.DXY"), ("Siblis", "https://siblisresearch.com/data/world-cape-ratio/"), ("Fed Z.1", "https://www.federalreserve.gov/releases/z1/"),
              ("MSCI", "https://www.msci.com/end-of-day-data-search"), ("FactSet", "https://insight.factset.com/topic/earnings"),
              ("Eurostat", "https://ec.europa.eu/eurostat/web/main/data/database"), ("BCE", "https://data.ecb.europa.eu/"),
              ("Tesoro", "https://fiscaldata.treasury.gov/"), ("Nasdaq", "https://www.nasdaq.com/market-activity/earnings"),
              ("S&P 500", "https://github.com/datasets/s-and-p-500-companies"), ("Kalshi", "https://kalshi.com/markets/kxfeddecision"),
              ("OFR", "https://www.financialresearch.gov/financial-stress-index/"),
              ("Amplitud", "https://www.eoddata.com/stockquote/INDEX/S5FI.htm")]


def _url_de(nombre):
    """Página de la fuente para un fallo de descarga (por nombre de serie de FRED, metadatos o palabra clave)."""
    for sid, desc in FRED_SERIES.items():
        if nombre == desc or sid in nombre:
            return "https://fred.stlouisfed.org/series/" + sid
    n = nombre.lower()
    for m in bloques.META.values():
        for campo in ("publicacion", "fuente"):
            v = str(m.get(campo) or "").lower()
            if v and len(v) > 3 and (v in n or n in v) and m.get("url"):
                return m["url"]
    for clave, url in URL_FUENTE:
        if clave.lower() in n:
            return url
    return ""


# Cupos publicados por cada fuente (solo los que la fuente publica; el resto no tiene límite publicado)
CUPOS = {"api.tiingo.com": ("Tiingo (plan gratuito)", "https://www.tiingo.com/about/pricing"),
         "api.stlouisfed.org": ("FRED (Reserva Federal de San Luis)", "https://fred.stlouisfed.org/docs/api/fred/"),
         "api.bls.gov": ("BLS (API pública v1, sin clave)", "https://www.bls.gov/developers/api_faqs.htm")}


def consumo_fuentes():
    """Estimación del cupo que queda en cada fuente con las consultas que registra la propia web (datos/consultas.csv) y las de hoy."""
    ruta = os.path.join(CARPETA_DATOS, "consultas.csv")
    hoy_utc = grabadora.ahora().tz_convert(None).normalize()
    cols = ["fecha", "servidor", "peticiones", "bytes"]
    viejo = pd.read_csv(ruta) if os.path.exists(ruta) else pd.DataFrame(columns=cols)
    nuevo = pd.DataFrame([{"fecha": f"{hoy_utc:%Y-%m-%d}", "servidor": h, "peticiones": c["n"], "bytes": c["bytes"]} for h, c in CONSULTAS.items()],
                         columns=cols)
    tabla = pd.concat([viejo, nuevo], ignore_index=True) if len(nuevo) else viejo
    tabla["fecha"] = pd.to_datetime(tabla["fecha"])
    tabla[["peticiones", "bytes"]] = tabla[["peticiones", "bytes"]].astype(float)
    tabla = tabla.groupby(["fecha", "servidor"], as_index=False)[["peticiones", "bytes"]].sum()
    tabla = tabla[tabla["fecha"] >= hoy_utc - pd.Timedelta(days=400)]
    if not PRUEBA_SIN:
        os.makedirs(CARPETA_DATOS, exist_ok=True)
        tabla.assign(fecha=tabla["fecha"].dt.strftime("%Y-%m-%d"), peticiones=tabla["peticiones"].astype(int),
                     bytes=tabla["bytes"].astype(int)).to_csv(ruta, index=False)
    # Símbolos distintos pedidos a Tiingo este mes (mes natural: Tiingo no publica cuándo renueva su cupo mensual)
    ruta_s = os.path.join(CARPETA_DATOS, "tiingo_simbolos.csv")
    mes = f"{hoy_utc:%Y-%m}"
    sim = pd.read_csv(ruta_s, dtype=str) if os.path.exists(ruta_s) else pd.DataFrame(columns=["mes", "simbolo"])
    sim = pd.concat([sim, pd.DataFrame({"mes": mes, "simbolo": sorted(TIINGO_SIMBOLOS)})], ignore_index=True).drop_duplicates()
    sim = sim[sim["mes"] >= f"{hoy_utc - pd.Timedelta(days=400):%Y-%m}"]
    if not PRUEBA_SIN:
        sim.to_csv(ruta_s, index=False)
    del_mes = tabla[tabla["fecha"].dt.strftime("%Y-%m") == mes]
    del_dia = tabla[tabla["fecha"] == hoy_utc]

    def suma(df, h, col):
        return float(df.loc[df["servidor"] == h, col].sum())

    def max_minuto(h):
        t = sorted(CONSULTAS.get(h, {}).get("t", []))
        return max((sum(1 for y in t if x <= y < x + 60) for x in t), default=0)
    filas = []   # (servidor, límite, usado (texto), % que queda)

    def fila(h, limite_txt, usado, tope, usado_txt):
        filas.append((h, limite_txt, usado_txt, max(0.0, 100 * (1 - usado / tope))))
    h = "api.tiingo.com"
    u_h = tiingo_usadas_ultima_hora()
    fila(h, "50 consultas por hora", u_h, 50, f"{u_h} en la última hora")
    fila(h, "1.000 consultas al día", suma(del_dia, h, "peticiones"), 1000, f"{int(suma(del_dia, h, 'peticiones'))} hoy")
    n_sim = int((sim["mes"] == mes).sum())
    fila(h, "500 símbolos distintos al mes", n_sim, 500, f"{n_sim} este mes")
    gb = suma(del_mes, h, "bytes") / 1e9
    fila(h, "1 GB de datos al mes", gb, 1.0, f"{fmt(gb * 1000, 1)} MB este mes")
    h = "api.stlouisfed.org"
    fila(h, "120 consultas por minuto", max_minuto(h), 120, f"como mucho {max_minuto(h)} en un minuto hoy ({int(suma(del_dia, h, 'peticiones'))} en el día)")
    h = "api.bls.gov"
    fila(h, "25 consultas al día", suma(del_dia, h, "peticiones"), 25, f"{int(suma(del_dia, h, 'peticiones'))} hoy")
    otros = sorted((hh for hh in set(del_dia["servidor"]) if hh not in CUPOS), key=lambda x: -suma(del_dia, x, "peticiones"))
    def _agotado(h_, l_):
        """El cupo agotado que dice la fuente: el de datos al mes si habla de «bandwidth»; si no, cualquiera de sus límites."""
        if h_ not in CUPO_AGOTADO:
            return False
        return ("GB" in l_) if "bandwidth" in CUPO_AGOTADO[h_].lower() else True
    cuerpo = "".join(
        f'<tr><td><a href="{e(CUPOS[h_][1])}" target="_blank" rel="noopener">{e(CUPOS[h_][0])}</a></td><td>{e(l_)}</td><td>{e(us_)}</td>'
        f'<td><b>{"AGOTADO (lo dice la fuente)" if _agotado(h_, l_) else fmt(q_, 0, " %")}</b></td></tr>'
        for h_, l_, us_, q_ in filas)
    agot = "; ".join(f"{h_}: {m_}" for h_, m_ in CUPO_AGOTADO.items())
    html_ = ('<div class="detector ok"><h2>Cupo que queda en las fuentes de datos</h2>'
             '<p class="nota">Estimación con las consultas que registra la propia web en sus actualizaciones (no cuenta pruebas hechas a mano ni '
             'otros usos de las mismas claves). Solo las fuentes que publican un límite. Tiingo no dice cuándo renueva su cupo mensual (se toma el '
             'mes natural) y sus datos se miden ya descomprimidos (por exceso).</p>'
             '<table class="det-t"><tr><th>Fuente</th><th>Límite publicado</th><th>Usado</th><th>Queda</th></tr>' + cuerpo + '</table>'
             + (f'<p><b>⚠ Cupo agotado hoy según la propia fuente:</b> {e(agot)}</p>' if agot else '')
             + ('<p class="nota">Sin límite publicado (consultas de hoy): '
                + e(", ".join(f"{hh} {int(suma(del_dia, hh, 'peticiones'))}" for hh in otros)) + '.</p>' if otros else '') + '</div>')
    txt = "CUPO QUE QUEDA EN LAS FUENTES (estimación propia): " + "; ".join(
        f"{CUPOS[h_][0]} · {l_}: usado {us_}, queda " + ("AGOTADO" if _agotado(h_, l_) else fmt(q_, 0, " %")) for h_, l_, us_, q_ in filas) \
        + (f". AGOTADO SEGÚN LA FUENTE: {agot}" if agot else "")
    return html_, txt


# ===== FUENTES QUE LLEVAN MUCHO TIEMPO FALLANDO (22-12-2026): mensaje abajo de la página; NUNCA se oculta un dato sin decirlo.
# datos/fallos_seguidos.json guarda desde qué día falla cada uno sin interrupción; un solo día bueno lo borra.
FALLOS_DIAS = 30
FALLOS_LARGOS = {"html": ""}
_DECIDE_FRED = ("CPIAUCSL", "SAHMREALTIME", "BAA10Y", "NFCI", "WALCL", "WTREGEN", "RRPONTSYD")


def _decide(n):
    """¿Ese dato interviene en alguna regla? (puntuación, valoración, aviso de venta, regla del dólar). El resto es de consulta."""
    return (n in {FRED_SERIES[k] for k in _DECIDE_FRED} | {"Cboe VIX", "Cboe VIX3M", "CAPE / ECY (Shiller)", "DXY (índice del dólar)",
                                                          "Precios de los fondos", "Precio de SPY", "Precio SPY"}
            or n.startswith("Fed Z.1") or "BOGZ1" in n or any(f", {k})" in n or f":{k})" in n for k in _DECIDE_FRED))


def fallos_largos(lista, ruta=None):
    """lista: (dato, qué pasa) de hoy. Actualiza la cuenta y devuelve (html del pie, línea del resumen) de los que llegan a FALLOS_DIAS."""
    ruta = ruta or os.path.join(CARPETA_DATOS, "fallos_seguidos.json")
    try:
        with open(ruta, encoding="utf-8") as f:
            antes = json.load(f)
    except Exception:  # noqa
        antes = {}
    hoy = {}
    for n, que in lista:
        n = re.sub(r"^Precios de \d+ fondos \(.*\)$", "Precios de los fondos", n)
        if n.startswith("Futuros:"):
            n = re.sub(r" \(.*\)$", "", n)                       # el motivo cambia de un día a otro
        hoy.setdefault(n, {"desde": (antes.get(n) or {}).get("desde") or f"{HOY:%Y-%m-%d}", "que": que})
    if not PRUEBA_SIN:
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(hoy, f, ensure_ascii=False, indent=1, sort_keys=True)
    largos = sorted(((n, d, (HOY - pd.Timestamp(d["desde"])).days) for n, d in hoy.items()
                     if (HOY - pd.Timestamp(d["desde"])).days >= FALLOS_DIAS), key=lambda x: (not _decide(x[0]), -x[2]))
    if not largos:
        return "", ""
    frase = [f"{n}: {d['que']} desde el {pd.Timestamp(d['desde']):%d-%m-%Y} ({dias} días). "
             + ("INTERVIENE EN LAS DECISIONES: pide que se arregle" if _decide(n) else "Es de consulta: no cambia ninguna decisión")
             for n, d, dias in largos]
    tit = f"Fuentes que llevan {FALLOS_DIAS} días o más fallando"
    return (f'<div class="largos"><p><b>⚠ {tit}</b></p><ul>' + "".join(f"<li>{e(x)}.</li>" for x in frase)
            + "</ul><p>No se ha quitado nada de la web. Dile a Claude si quieres cambiar la fuente o quitar el dato.</p></div>",
            tit.upper() + ": " + "; ".join(frase) + ".")


def detector_fallos(precios):
    """Lista clara de datos que no se han podido descargar o que llegan con un retraso anómalo, con enlace a su fuente."""
    filas = []   # (gravedad, dato, qué pasa, último dato, lo normal, url)
    for n, m in ERRORES:
        filas.append((0, n, "NO SE HA PODIDO DESCARGAR hoy" + (" (se acabó el tiempo de la actualización)" if m == "sin tiempo" else ""),
                      "—", "—", _url_de(n), m))
    precios_copia = {}
    cuenta = {"copia": 0, "respaldo": 0, "segunda": 0, "otro": 0}
    for a in AVISOS:
        n, m, tipo = a[0], a[1], tipo_aviso(a)
        if n.startswith("Precio ") and " " not in n[7:]:          # precios de los fondos: una sola fila por motivo
            precios_copia.setdefault((m.split(";")[0], tipo), []).append(n[7:])
        else:
            filas.append((1, n, EST_AVISO.get(tipo, tipo), "", "", _url_de(n), m))
            cuenta[tipo if tipo in EST_AVISO else "otro"] += 1
    for (motivo, tipo), ts in precios_copia.items():
        filas.append((1, f"Precios de {len(ts)} fondos ({'Yahoo Finance en lugar de Tiingo' if tipo == 'respaldo' else 'copia guardada' if tipo == 'copia' else 'sin dato'})",
                      EST_AVISO.get(tipo, tipo), "", "", "https://www.tiingo.com/", f"{motivo}: {', '.join(ts)}"))
        cuenta[tipo if tipo in EST_AVISO else "otro"] += 1
    for k, m in bloques.META.items():
        fr_ = str(m.get("frecuencia") or "D")[:1]
        tope = TOPE_DIAS.get(fr_, 75)
        ref = HOY_NY if fr_ == "D" else HOY
        dias = (ref - pd.Timestamp(m["obs"])).days
        sin_estado = m.get("estado") not in ("PENDIENTE", "ACTUALIZADO", "AL DÍA")
        if m.get("estado") == "PENDIENTE" or (sin_estado and dias > tope):
            normal = f"publicación {TXT_FREC.get(fr_, fr_)}"
            if m.get("prox") is not None and k != "FED:Z1":
                normal += f"; próxima prevista {pd.Timestamp(m['prox']):%d-%m-%Y}"
            elif k == "FED:Z1":
                normal += f"; nuevo trimestre esperado hacia el {pd.Timestamp(m['prox']):%d-%m-%Y}"
            que = "RETRASO ANÓMALO: ya debería haber un dato más reciente"
            if m.get("pub") is not None and fr_ != "D":
                que += f" (el último se publicó el {pd.Timestamp(m['pub']):%d-%m-%Y})"
            filas.append((2, f"{m.get('publicacion') or k} ({m.get('fuente', '')}, {m.get('id', k)})", que,
                          f"{bloques.f_obs(m)} (hace {dias} días)", normal, m.get("url", ""), ""))
    for t, s_ in sorted((precios or {}).items()):
        if s_ is None or not len(s_):
            continue
        dias = (HOY - pd.Timestamp(s_.index[-1])).days
        if dias > TOPE_DIAS["W"]:
            filas.append((2, f"Precio de {t}", "RETRASO ANÓMALO: el precio no se ha actualizado",
                          f"{pd.Timestamp(s_.index[-1]):%d-%m-%Y} (hace {dias} días)", "cierre semanal; como mucho 10 días",
                          f"https://www.tiingo.com/{t.lower()}/overview", ""))
    filas.sort(key=lambda x: x[0])
    try:        # lo que falla hoy: sin descargar, fuente habitual caída (copia, respaldo o segunda fuente) o dato que ya no se renueva
        FALLOS_LARGOS["html"], FALLOS_LARGOS["txt"] = fallos_largos(
            [(x[1], ("no se puede descargar" if x[0] == 0 else "su fuente habitual falla y se usa otra" if x[2] in EST_AVISO.values()
                     else "su fuente ya no lo renueva")) for x in filas if x[0] in (0, 2) or x[2] in EST_AVISO.values()])
    except Exception as ex_fl:  # noqa  (el mensaje nunca detiene la web)
        FALLOS_LARGOS["html"], FALLOS_LARGOS["txt"] = "", f"FUENTES QUE LLEVAN MUCHO FALLANDO: no se pudo calcular ({str(ex_fl)[:80]})"
    n_rev = len(bloques.META) + len(precios or {})
    gen_ms = int(pd.Timestamp(AHORA).tz_localize("UTC").timestamp() * 1000)
    js = ('<p class="det-web" data-gen="' + str(gen_ms) + '"></p><script>(function(){var p=document.querySelector(".det-web[data-gen]");if(!p)return;'
          'var g=+p.getAttribute("data-gen");if(!(g>0))return;var h=(Date.now()-g)/36e5,f=new Date(g).toLocaleString("es-ES",{timeZone:"Europe/Madrid",'
          'day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"});'
          'if(h>28){p.className="det-web mal";p.innerHTML="<b>✘ LA WEB NO SE HA ACTUALIZADO</b> desde el "+f+" (hace "+Math.round(h)+'
          '" horas; lo normal es cada día a partir de las 06:17). Revisa la ejecución en <a href=\'https://github.com/PabloJaca89/diagnosticador/actions\''
          ' target=\'_blank\' rel=\'noopener\'>GitHub Actions</a>.";'
          'var b=document.createElement("div");b.className="det-aviso";b.innerHTML=p.innerHTML;document.body.insertBefore(b,document.body.firstChild);}'
          'else{p.className="det-web bien";p.innerHTML="✔ Web actualizada el "+f+" (hora peninsular).";}})();</script>')
    if not filas:
        html_ = (f'<div class="detector ok"><h2>Detector de fallos{i("detector")}</h2>{js}<p><b>✔ Todo en orden:</b> {n_rev} fuentes y series '
                 'comprobadas; ninguna ha fallado ni llega con retraso anómalo.</p></div>')
        return html_, f"DETECTOR DE FALLOS: todo en orden ({n_rev} fuentes y series comprobadas)."
    ETQ_G = {0: "fallo", 1: "copia", 2: "retraso"}
    cuerpo = "".join(
        f'<tr class="{ETQ_G[g]}"><td><b>{e(d)}</b></td><td>{e(q)}' + (f'<div class="nota">{e(det)}</div>' if det else "") + '</td>'
        f'<td>{e(u) if u else "—"}</td><td>{e(nl) if nl else "—"}</td>'
        f'<td>{f"<a href={chr(34)}{e(url)}{chr(34)} target={chr(34)}_blank{chr(34)} rel={chr(34)}noopener{chr(34)}>Ver en la fuente ↗</a>" if url else "—"}</td></tr>'
        for g, d, q, u, nl, url, det in filas)
    n_f = sum(1 for x in filas if x[0] == 0)
    n_r = sum(1 for x in filas if x[0] == 2)
    resumen = " · ".join(t_ for t_ in (f"{n_f} sin descargar" if n_f else "",
                                         f"{cuenta['copia']} de la copia guardada" if cuenta["copia"] else "",
                                         f"{cuenta['respaldo']} del respaldo de Yahoo Finance" if cuenta["respaldo"] else "",
                                         f"{cuenta['segunda']} de su segunda fuente" if cuenta["segunda"] else "",
                                         f"{cuenta['otro']} con otros avisos" if cuenta["otro"] else "",
                                         f"{n_r} con retraso anómalo" if n_r else "") if t_)
    html_ = (f'<div class="detector mal"><h2>Detector de fallos{i("detector")}</h2>{js}<p><b>⚠ {len(filas)} aviso(s):</b> {e(resumen)} '
             f'(de {n_rev} fuentes y series comprobadas). Pulsa «Ver en la fuente» para comprobar si allí ya está el dato nuevo.</p>'
             '<table class="det-t"><tr><th>Dato</th><th>Qué pasa</th><th>Último dato</th><th>Lo normal</th><th>Fuente</th></tr>'
             + cuerpo + '</table></div>')
    txt = "DETECTOR DE FALLOS: " + resumen + ". " + "; ".join(f"{d}: {q}" + (f", último {u}" if u and u != "—" else "") for _, d, q, u, _, _, _ in filas)
    return html_, txt


def resumen_amplitud(amp, spy_d):
    """Último dato de amplitud, caída del S&P 500 desde su máximo de 12 meses y lectura de la regla de BTIG (solo consulta)."""
    if amp is None or "m50" not in amp or not amp["m50"].notna().any():
        return None
    a = amp.dropna(subset=["m50"])
    f = a.index[-1]
    m50 = float(a["m50"].iloc[-1])
    m200 = float(a["m200"].iloc[-1]) if "m200" in a and pd.notna(a["m200"].iloc[-1]) else None
    caida = None
    if spy_d is not None and len(spy_d) > 252:
        c = spy_d[spy_d.index <= f].dropna()
        if len(c) > 252 and c.index[-1] == f:
            caida = float(c.iloc[-1] / c.iloc[-252:].max() - 1) * 100
    if caida is None:
        lect = "Sin el cierre del S&P 500 de ese día no se puede medir la caída desde su máximo."
    elif caida > -10:
        lect = "El S&P 500 no ha caído un 10 % desde su máximo de 12 meses: la referencia de BTIG no aplica."
    elif m50 <= AMPLITUD_SUELO:
        lect = (f"Caída de más del 10 % y {AMPLITUD_SUELO} % o menos de valores sobre su media de 50 sesiones: es la zona en la que estuvieron "
                "los 11 suelos de la tabla de BTIG desde 1997. No garantiza que sea el suelo.")
    else:
        lect = (f"Caída de más del 10 %, pero más del {AMPLITUD_SUELO} % de valores sigue sobre su media de 50 sesiones: según BTIG, "
                "en ninguna de las 11 correcciones de más del 10 % desde 1997 el suelo se formó así.")
    return {"fecha": f, "m50": m50, "m200": m200, "caida": caida, "lect": lect, "fuente": str(a["fuente"].iloc[-1]) if "fuente" in a else "EODData",
            "hist": a["m50"], "desde": a.index[0]}


def capitulacion_corto(spy_d, vix_d):
    """Indicios de capitulación a corto con cierres diarios del S&P 500 (sin ajustar) y del VIX."""
    if spy_d is None or vix_d is None or len(spy_d) < 1300 or len(vix_d) < 1300:
        return None
    c = spy_d[spy_d.index <= HOY].dropna()
    v = vix_d[vix_d.index <= HOY].dropna()
    comun = c.index.intersection(v.index)
    c, v = c.loc[comun], v.loc[comun]
    if len(c) < 1300:
        return None
    v_pct = v.expanding().rank(pct=True) * 100
    dist = (c / c.rolling(1000).mean() - 1).dropna()
    d_pct = dist.expanding().rank(pct=True) * 100
    sent = ((100 - v_pct) + d_pct).dropna() / 2
    d20 = sent.diff(20)
    z20 = d20 / d20.expanding(250).std()
    rsi_d = rsi(c)
    rsi_w = rsi(c.resample("W-FRI").last()).reindex(c.index, method="ffill")
    vx, media50v = float(v.iloc[-1]), float(v.rolling(50).mean().iloc[-1])
    r20 = float(c.iloc[-1] / c.iloc[-21] - 1) * 100
    d50 = float(c.iloc[-1] / c.rolling(50).mean().iloc[-1] - 1) * 100
    st, zz = float(sent.iloc[-1]), float(z20.iloc[-1])
    rd, rw = float(rsi_d.iloc[-1]), float(rsi_w.iloc[-1])
    crit = [("VIX de 30 o más", f"VIX {fmt(vx, 1)}", vx >= 30),
            ("VIX al menos 1,5 veces su media de 50 sesiones", f"{fmt(vx / media50v, 2)} veces", vx / media50v >= 1.5),
            ("RSI diario por debajo de 30", f"RSI {fmt(rd, 0)}", rd < 30),
            ("RSI semanal por debajo de 30", f"RSI {fmt(rw, 0)}", rw < 30),
            ("Caída del 10 % o más en 20 sesiones", _con_signo(r20), r20 <= -10),
            ("Precio un 8 % o más por debajo de su media de 50 sesiones", _con_signo(d50), d50 <= -8),
            ("Sentimiento sin CAPE (cierres diarios) por debajo de 20", fmt(st, 0), st < 20),
            ("Ese sentimiento cae 1,5 desviaciones típicas o más en 20 sesiones", _con_signo(zz, 1, " desviaciones típicas"), zz <= -1.5)]
    return {"fecha": c.index[-1], "n": sum(1 for _, _, x in crit if x), "crit": crit}


def rsi(s, n=14):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def fmt(x, dec=2, suf=""):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "—"
    return f"{x:,.{dec}f}{suf}".replace(",", "X").replace(".", ",").replace("X", ".")


def e(t):
    return html.escape(str(t))


def fd(t):
    """Fecha con estilo propio (fuente y color distintos del dato)."""
    return f'<span class="fd">{e(t)}</span>'


def con_fechas(t):
    """Escapa un texto y envuelve en estilo de fecha las fechas dd-mm-aaaa, dd-mm y mm-aaaa que contenga."""
    return re.sub(r"(?<![\d,.])(\d{2}-\d{2}-\d{4}|\d{2}-\d{4}|\d{2}-\d{2})(?![\d,.])",
                  lambda mo: f'<span class="fd">{mo.group(1)}</span>', e(t))


def i(k):
    return f' <button class="info" data-k="{html.escape(k)}" title="¿Qué es?">ⓘ</button>' if k in INFO else ""


def info_json():
    datos = {}
    for k, (tit, cuerpo, fuentes) in INFO.items():
        f = ""
        if fuentes:
            f = '<p class="fuentes-info"><b>Fuentes:</b> ' + " · ".join(
                f'<a href="{html.escape(u)}" target="_blank" rel="noopener">{html.escape(n)}</a>' for n, u in fuentes) + "</p>"
        datos[k] = {"t": tit, "h": cuerpo.strip() + f}
    return json.dumps(datos, ensure_ascii=False).replace("</", "<\\/")


def antiguedad_ok(fecha, frecuencia):
    if fecha is None:
        return False
    limite = {"d": 7, "s": 16, "m": 75}[frecuencia]
    return (HOY - pd.Timestamp(fecha)).days <= limite


def registrar(nombre, s):
    if s is not None and len(s):
        paso = s.index.to_series().diff().dt.days.tail(12).median() if len(s) > 2 else 1
        FECHAS[nombre] = (s.index[-1], "Q" if paso > 80 else "M" if paso > 25 else "D")


# ----------------------------------------------------------------------------
# DESCARGAS
# ----------------------------------------------------------------------------

def fred(sid):
    clave = os.environ.get("FRED_API_KEY", "").strip()
    if not clave:
        raise RuntimeError("falta la clave de FRED")
    r = get("https://api.stlouisfed.org/fred/series/observations",
            params={"series_id": sid, "api_key": clave, "file_type": "json"})
    obs = r.json().get("observations", [])
    s = pd.Series(pd.to_numeric([o.get("value") for o in obs], errors="coerce"),
                  index=pd.to_datetime([o.get("date") for o in obs], errors="coerce"))
    s = s[s.index.notna()].dropna().sort_index()
    if len(s) == 0:
        raise RuntimeError("serie vacía")
    return s.rename(sid)


def cnbc_diario(simbolo, desde="19900101"):
    """Cierres diarios de CNBC (sirve las mismas cifras de Cboe; comprobado el 15-12-2026: VIX igual en los 9.337 días comunes desde 1990)."""
    r = get(f"https://ts-api.cnbc.com/harmony/app/bars/{simbolo}/1D/{desde}000000/{HOY_NY:%Y%m%d}235959/adjusted/EST5EDT.json",
            intentos=2, timeout=(10, 60))
    barras = ((r.json() or {}).get("barData") or {}).get("priceBars") or []
    d = {}
    for b in barras:
        f = pd.to_datetime(str(b.get("tradeTime", ""))[:8], format="%Y%m%d", errors="coerce")
        v = _num(b.get("close"))
        if pd.notna(f) and v and f <= HOY_NY:
            d[f] = v
    s = pd.Series(d, dtype=float).sort_index()
    if len(s) < 250:
        raise RuntimeError(f"serie demasiado corta ({len(s)} días)")
    return s


CNBC_DESDE_CBOE = {"VIX3M": "2009-09-18"}   # CNBC tiene VIX3M desde 11-2007; el archivo de Cboe empieza el 18-09-2009: misma historia que Cboe


def cboe_por_cnbc(nombre):
    """Comprobado el 15-12-2026 contra los archivos de Cboe: VIX, COR3M y DSPX iguales en todos los días comunes; VIX3M igual salvo 1 día de 4.336."""
    s = cnbc_diario("." + nombre).rename(nombre)
    return s[s.index >= pd.Timestamp(CNBC_DESDE_CBOE[nombre])] if nombre in CNBC_DESDE_CBOE else s


def bls_serie(sid, desde):
    """Serie mensual de la API pública del BLS (versión 1, sin clave: 10 años por consulta, 25 consultas al día)."""
    d = {}
    for ini in range(desde, HOY.year + 1, 10):
        r = requests.post("https://api.bls.gov/publicAPI/v1/timeseries/data/",
                          json={"seriesid": [sid], "startyear": str(ini), "endyear": str(min(ini + 9, HOY.year))}, timeout=(10, 40))
        _apuntar("api.bls.gov", len(r.content or b""))
        j = r.json()
        if j.get("status") != "REQUEST_SUCCEEDED":
            raise RuntimeError(f"BLS: {j.get('status')} {' '.join(j.get('message') or [])[:80]}")
        for x in (j.get("Results", {}).get("series") or [{}])[0].get("data", []):
            if str(x.get("period", "")).startswith("M") and x["period"] != "M13":
                v = _num(x.get("value"))
                if v is not None:
                    d[pd.Timestamp(int(x["year"]), int(x["period"][1:]), 1)] = v
        time.sleep(0.5)
    s = pd.Series(d, dtype=float).sort_index()
    if len(s) < 24:
        raise RuntimeError("BLS: serie vacía")
    return s


def sahm_bls(sid="SAHMREALTIME"):
    """Regla de Sahm calculada con la tasa de paro del BLS (LNS14000000): media de 3 meses menos su mínimo de los 12 meses anteriores.
    Usa el paro ya revisado, no el de tiempo real: comparada con SAHMREALTIME (FRED) en 2018–2026, diferencia media 0,03 y máxima 0,13."""
    u = bls_serie("LNS14000000", HOY.year - 9)
    u3 = u.rolling(3).mean()
    s = (u3 - u3.shift(1).rolling(12).min()).dropna().round(2).rename(sid)
    return s + float(os.environ.get("PRUEBA_SAHM_SUMA") or 0)       # solo pruebas: desplazar la cifra para probar el margen


def ipc_bls(sid="CPIAUCSL"):
    """IPC general desestacionalizado del BLS (CUSR0000SA0): es la serie que FRED publica como CPIAUCSL."""
    return bls_serie("CUSR0000SA0", 1947).rename(sid)


_Z1_ZIP = {}


def z1_fed(sid):
    """Serie de las cuentas financieras Z.1 descargada de la propia Fed (archivo de la última publicación). BOGZ1FA653064100Q -> FA653064100.Q.
    Comprobado el 15-12-2026: las 4 series que se usan coinciden con FRED (2026:T3)."""
    cod = sid[len("BOGZ1"):-1] + "." + sid[-1]
    if "z" not in _Z1_ZIP:
        r = get("https://www.federalreserve.gov/releases/z1/current/z1_csv_files.zip", intentos=2, timeout=(10, 120))
        _Z1_ZIP["z"] = zipfile.ZipFile(io.BytesIO(r.content))
    z = _Z1_ZIP["z"]
    for n in z.namelist():
        if not n.endswith(".csv"):
            continue
        with z.open(n) as f_:
            if cod not in f_.readline().decode("utf-8", "ignore"):
                continue
        df = pd.read_csv(io.BytesIO(z.read(n)), dtype=str)
        col = next((c_ for c_ in df.columns if c_.strip() == cod), None)
        if col is None:
            continue
        per = df.iloc[:, 0].str.extract(r"(\d{4}):Q([1-4])")
        ok = per[0].notna()
        idx = pd.to_datetime(pd.DataFrame({"year": per[0][ok].astype(int), "month": (per[1][ok].astype(int) - 1) * 3 + 1, "day": 1}))
        s = pd.Series(pd.to_numeric(df[col][ok], errors="coerce").values, index=idx.values).dropna().sort_index()
        if len(s):
            return s.rename(sid)
    raise RuntimeError(f"{cod} no está en el archivo de la Fed")


SEGUNDAS.update({
    "Cboe VIX": (cboe_por_cnbc, "CNBC (mismas cifras de Cboe)", None),
    "Cboe VIX3M": (cboe_por_cnbc, "CNBC (mismas cifras de Cboe)", None),
    "Cboe COR3M": (cboe_por_cnbc, "CNBC (mismas cifras de Cboe)", None),
    "Cboe DSPX": (cboe_por_cnbc, "CNBC (mismas cifras de Cboe)", None),
    "SAHMREALTIME": (sahm_bls, "calculada con la tasa de paro del BLS (LNS14000000), no la de FRED",
                     "calculada con el paro ya revisado del BLS, no el de tiempo real: puede diferir hasta 0,13 de la cifra oficial (máxima diferencia medida en 2018–2026)"),
    "CPIAUCSL": (ipc_bls, "BLS (CUSR0000SA0, la misma serie que publica FRED)", None),
    "Amplitud del S&P 500 (EODData)": (lambda *a: amplitud_yahoo(*a), "cálculo propio con los cierres de Yahoo Finance de los 503 valores del S&P 500",
                                       "cálculo propio: puede diferir hasta 1,3 puntos del índice de Barchart (máxima diferencia medida el 17-12-2026)"),
    "BOGZ1FA653064100Q": (z1_fed, "Fed (archivo de las cuentas financieras Z.1)", None),
    "BOGZ1FA563064100Q": (z1_fed, "Fed (archivo de las cuentas financieras Z.1)", None),
    "BOGZ1LM653064100Q": (z1_fed, "Fed (archivo de las cuentas financieras Z.1)", None),
    "BOGZ1LM563064100Q": (z1_fed, "Fed (archivo de las cuentas financieras Z.1)", None),
})


def sahm_distancia(v):
    """Cuánto tendría que subir la media de 3 meses del paro, desde su nivel actual, para que la regla de Sahm llegue a 0,5 (22-12-2026).
    La regla compara esa media con su mínimo de los 12 meses ANTERIORES. Si hoy es 0 o negativa, la media actual ya es el nuevo mínimo con el que se
    comparará el mes que viene: hacen falta 0,50 puntos enteros (no 0,50 más lo negativo). Es un mínimo: si el mes más bajo sale de la ventana de
    12 meses, la referencia sube y haría falta más. None si no hay dato o si ya ha llegado a 0,5."""
    if v is None or v != v or v >= 0.5:
        return None
    return round(0.5 - max(float(v), 0.0), 2)


SAHM_MARGEN = 0.13    # máxima diferencia medida (2018–2026) entre la regla de Sahm calculada con el BLS y la de tiempo real


def cboe_indice(nombre):
    url = f"https://cdn-api.cboe.com/api/global/us_indices/daily_prices/{nombre}_History.csv"
    df = pd.read_csv(io.StringIO(get(url).text))
    s = pd.Series(pd.to_numeric(df.iloc[:, -1], errors="coerce").values,
                  index=pd.to_datetime(df.iloc[:, 0], format="%m/%d/%Y", errors="coerce"))
    s = s[s.index.notna()].dropna().sort_index()
    if len(s) == 0:
        raise RuntimeError("serie vacía")
    return s.rename(nombre)


MSCI_MOTORES = {"WXUS": "991000"}     # motores que se toman de los índices oficiales de MSCI (no gastan consultas de Tiingo)


def msci_semanal(ticker):
    """Cierre semanal (último día de cotización de cada semana) del índice MSCI: con dividendos netos (NETR) y, en BRUTO, sin dividendos (STRD)."""
    codigo = MSCI_MOTORES[ticker]
    def niveles(variante):
        r = get("https://app2.msci.com/products/service/index/indexmaster/getLevelDataForGraph",
                params={"currency_symbol": "USD", "index_variant": variante, "start_date": "19970101",
                        "end_date": f"{grabadora.ahora():%Y%m%d}", "data_frequency": "DAILY", "index_codes": codigo}, timeout=(10, 60))
        lv = r.json()["indexes"]["INDEX_LEVELS"]
        s = pd.Series({pd.to_datetime(str(x["calc_date"]), format="%Y%m%d"): float(x["level_eod"]) for x in lv}).sort_index()
        if len(s) < 100:
            raise RuntimeError("serie de MSCI demasiado corta")
        return s.groupby(s.index.to_period("W-FRI")).tail(1)
    s = niveles("NETR")
    try:
        BRUTO[ticker] = niveles("STRD")
    except Exception as ex:  # noqa
        AVISOS.append((f"Precio {ticker} sin dividendos (MSCI)", f"no descargado ({str(ex)[:60]}): su tendencia se mide con el índice "
                       "con dividendos netos", "SIN DATO: se usa el índice con dividendos"))
    return s.rename(ticker)


def tiingo(ticker, frecuencia="weekly", desde="1990-01-01"):
    clave = os.environ.get("TIINGO_API_KEY", "").strip()
    if not clave:
        raise RuntimeError("falta la clave de Tiingo")
    if "api.tiingo.com" not in SERVIDOR_CAIDO:
        TIINGO_USO.append(grabadora.ahora().tz_convert(None))
        TIINGO_SIMBOLOS.add(str(ticker).upper())
    r = get(f"https://api.tiingo.com/tiingo/daily/{ticker}/prices",
            params={"startDate": desde, "resampleFreq": frecuencia, "token": clave}, intentos=1)
    d = r.json()
    if not isinstance(d, list) or not d:
        raise RuntimeError(str(d)[:120])
    df = pd.DataFrame(d)
    idx = pd.to_datetime(df["date"], utc=True).dt.tz_convert(None).dt.normalize()
    s = pd.Series(df["adjClose"].astype(float).values, index=idx).sort_index()
    if "close" in df.columns:
        BRUTO[ticker] = pd.Series(df["close"].astype(float).values, index=idx).sort_index()
    return s.rename(ticker)


def _enlazar(viejo, nuevo_adj, nuevo_close):
    """Une la copia guardada (ajustado, sin ajustar) con lo descargado ahora. Si desde entonces hubo dividendos o
    desdoblamientos, el precio ajustado antiguo se reescala para que encaje con el nuevo."""
    v_adj, v_cl = viejo
    nuevo_adj = nuevo_adj.dropna()
    comunes = v_adj.index.intersection(nuevo_adj.index)
    if not len(comunes):
        raise RuntimeError("lo descargado no enlaza con la copia guardada")
    d0 = comunes[0]
    factor = float(nuevo_adj[d0]) / float(v_adj[d0])
    if not (0.5 < factor < 2):
        raise RuntimeError(f"enlace dudoso con la copia guardada (factor {factor:.3f})")
    adj = pd.concat([v_adj[v_adj.index < d0] * factor, nuevo_adj[nuevo_adj.index >= d0]])
    cl_n = nuevo_close.reindex(nuevo_adj.index)
    cl = pd.concat([v_cl[v_cl.index < d0], cl_n[cl_n.index >= d0]])
    return adj.sort_index(), cl.sort_index()


def tiingo_reciente(ticker, frecuencia, viejo):
    """Solo las últimas semanas (unos pocos KB) enlazadas con la copia guardada, en vez de toda la historia desde 1990."""
    desde = viejo[0].index[-1] - pd.Timedelta(weeks=6)
    desde = desde - pd.Timedelta(days=desde.weekday())          # lunes: la primera semana llega completa
    adj_n = tiingo(ticker, frecuencia, desde=f"{desde:%Y-%m-%d}")
    adj, cl = _enlazar(viejo, adj_n, BRUTO.get(ticker, adj_n))
    BRUTO[ticker] = cl.rename(ticker)
    return adj.rename(ticker)


def yahoo_reciente(ticker, frecuencia, viejo):
    """Respaldo cuando Tiingo falla: cierres de Yahoo Finance de los últimos 6 meses enlazados con la copia guardada."""
    r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}", params={"range": "6mo", "interval": "1d"},
            intentos=2, cabeceras={"User-Agent": "Mozilla/5.0"})
    res = r.json()["chart"]["result"][0]
    idx = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None).normalize()
    q = res["indicators"]
    cl = pd.Series(q["quote"][0]["close"], index=idx, dtype=float)
    adj = pd.Series((q.get("adjclose") or [{}])[0].get("adjclose") or q["quote"][0]["close"], index=idx, dtype=float)
    df = pd.DataFrame({"adj": adj, "cl": cl}).dropna()
    df = df[~df.index.duplicated(keep="last")]
    hasta_hoy = df[df.index <= HOY_NY]
    if len(hasta_hoy):                                           # para los precios de la semana en curso si Tiingo no da servicio
        YAHOO_ULT[ticker.upper()] = (hasta_hoy.index[-1], float(hasta_hoy["cl"].iloc[-1]))
    if frecuencia == "weekly":                                   # como Tiingo: cierre de la semana con fecha del viernes
        df = df.resample("W-FRI").last().dropna()
        df = df[df.index <= HOY_NY]                              # sin la semana en curso (la pone el precio del día)
    if df.empty:
        raise RuntimeError("Yahoo sin datos")
    adj_e, cl_e = _enlazar(viejo, df["adj"], df["cl"])
    BRUTO[ticker] = cl_e.rename(ticker)
    return adj_e.rename(ticker)


def iex_ultimos():
    """Último precio de cada valor (Tiingo IEX, una sola petición para todos). ticker -> (fecha en Nueva York, precio)."""
    clave = os.environ.get("TIINGO_API_KEY", "").strip()
    if not clave:
        raise RuntimeError("falta la clave de Tiingo")
    TIINGO_USO.append(grabadora.ahora().tz_convert(None))
    queremos = {t.upper() for t, _ in MOTORES if t not in MSCI_MOTORES} | {REFERENCIA}   # los de MSCI son niveles de índice, no precios de fondo
    TIINGO_SIMBOLOS.update(queremos)
    # Solo los valores que hacen falta (antes se pedían todos los de la bolsa y se agotaban los datos del mes)
    d = get("https://api.tiingo.com/iex", params={"tickers": ",".join(sorted(queremos)).lower(), "token": clave},
            intentos=1, timeout=(10, 60)).json()
    if not isinstance(d, list) or not d:
        raise RuntimeError(str(d)[:120])
    out = {}
    for x in d:
        t = str(x.get("ticker", "")).upper()
        if t not in queremos or x.get("tngoLast") is None or not x.get("timestamp"):
            continue
        f = pd.Timestamp(x["timestamp"])
        f = (f.tz_convert("America/New_York") if f.tzinfo else f).tz_localize(None).normalize()
        out[t] = (f, float(x["tngoLast"]))
    if REFERENCIA not in out:
        raise RuntimeError("sin precio de la referencia")
    return out


def yahoo_ultimos():
    """Respaldo de los precios de la semana en curso cuando Tiingo IEX no da servicio: último cierre diario de Yahoo Finance
    (el ya leído con el respaldo de precios o, si falta, pidiendo solo los últimos 5 días). ticker -> (fecha en Nueva York, precio)."""
    queremos = {t.upper() for t, _ in MOTORES if t not in MSCI_MOTORES} | {REFERENCIA}   # los de MSCI son niveles de índice, no precios de fondo
    out = {t: v for t, v in YAHOO_ULT.items() if t in queremos}
    for t in sorted(queremos - set(out)):
        try:
            r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}", params={"range": "5d", "interval": "1d"},
                    intentos=2, cabeceras={"User-Agent": "Mozilla/5.0"})
            res = r.json()["chart"]["result"][0]
            idx = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None).normalize()
            cl = pd.Series(res["indicators"]["quote"][0]["close"], index=idx, dtype=float).dropna()
            cl = cl[cl.index <= HOY_NY]
            if len(cl):
                out[t] = (cl.index[-1], float(cl.iloc[-1]))
        except Exception:  # noqa  (ese fondo se queda solo con semanas cerradas)
            continue
    if REFERENCIA not in out:
        raise RuntimeError("Yahoo Finance sin precio de la referencia")
    return out


def _leer_excel(contenido):
    try:
        import python_calamine  # noqa
    except ImportError:
        import subprocess
        import sys
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "python-calamine"], check=False)
    try:
        return pd.read_excel(io.BytesIO(contenido), sheet_name="Data", header=None, engine="calamine")
    except Exception:  # noqa
        return pd.read_excel(io.BytesIO(contenido), sheet_name="Data", header=None)


def shiller():
    pagina = get("https://shillerdata.com/").text
    enlaces = re.findall(r'href="([^"]*ie_data\.xls[^"]*)"', pagina)
    if not enlaces:
        raise RuntimeError("no se encuentra el archivo")
    url = html.unescape(enlaces[0])
    if url.startswith("//"):
        url = "https:" + url
    raw = _leer_excel(get(url, timeout=(10, 60)).content)

    col0 = pd.to_numeric(raw.iloc[:, 0], errors="coerce")
    arranque = col0[(col0 > 1870) & (col0 < 1872)]
    if arranque.empty:
        raise RuntimeError("formato no reconocido (fechas)")
    inicio = raw.index.get_loc(arranque.index[0])
    cab = raw.iloc[:inicio]
    textos = [" ".join(str(v) for v in cab.iloc[:, k] if pd.notna(v)).upper() for k in range(raw.shape[1])]
    datos = raw.iloc[inicio:]
    fecha = pd.to_numeric(datos.iloc[:, 0], errors="coerce")
    datos = datos[fecha.notna()]
    fecha = fecha[fecha.notna()]

    def col(k):
        return pd.to_numeric(datos.iloc[:, k], errors="coerce").reset_index(drop=True)

    def ultimo(k):
        v = col(k).dropna()
        return v.iloc[-1] if len(v) else np.nan

    def buscar(cond, rango):
        for k, t in enumerate(textos):
            if cond(t) and rango[0] <= ultimo(k) <= rango[1]:
                return k
        return None

    k_cape = buscar(lambda t: "CAPE" in t and "TR" not in t and "YIELD" not in t and "EXCESS" not in t, (5, 80))
    if k_cape is None:
        raise RuntimeError("formato no reconocido (CAPE)")
    k_cape_tr = buscar(lambda t: ("TR CAPE" in t or "TR P/E10" in t or ("TOTAL RETURN" in t and "EARNINGS RATIO" in t))
                       and "YIELD" not in t and "EXCESS" not in t, (5, 100))
    if k_cape_tr == k_cape:
        k_cape_tr = None
    k_ecy = buscar(lambda t: "YIELD" in t and ("CAPE" in t or "EXCESS" in t), (-0.2, 0.3))
    k_gs10 = buscar(lambda t: "GS10" in t, (0, 20))
    k_cpi = buscar(lambda t: "CPI" in t, (50, 1000))
    k_gs10 = 6 if k_gs10 is None else k_gs10
    k_cpi = 4 if k_cpi is None else k_cpi

    anio = np.floor(fecha.values).astype(int)
    mes = np.clip(np.round((fecha.values - anio) * 100).astype(int), 1, 12)
    idx = pd.to_datetime(pd.DataFrame({"year": anio, "month": mes, "day": 1}))
    out = pd.DataFrame({"P": col(1).values, "CPI": col(k_cpi).values,
                        "GS10": col(k_gs10).values, "CAPE": col(k_cape).values}, index=idx.values)
    out["CAPE_TR"] = col(k_cape_tr).values if k_cape_tr is not None else np.nan   # CAPE total return (13-12-2026)
    e_col = col(3).values                      # E: beneficios por acción de los últimos 12 meses
    pe = pd.Series(col(1).values / e_col).replace([np.inf, -np.inf], np.nan).dropna()
    if len(pe) and 3 < pe.iloc[-1] < 150:
        out["E"] = e_col
    infl10 = (out["CPI"] / out["CPI"].shift(120)) ** 0.1 - 1
    out["ECY"] = 100 / out["CAPE"] - (out["GS10"] - 100 * infl10)
    if k_ecy is not None:                      # cifra publicada por Shiller, si existe
        out["ECY"] = col(k_ecy).values * 100
    else:                                      # sin la columna de Shiller: cálculo propio con sus datos, y se dice
        AVISOS.append(("ECY de Shiller", "su archivo no trae la columna del ECY: se calcula con sus datos (CAPE, bono a 10 años e IPC)",
                       "CÁLCULO PROPIO (no es la cifra publicada)"))
    out = out[~out.index.duplicated(keep="last")].sort_index()
    out.attrs["ecy_propio"] = k_ecy is None
    ult = out["ECY"].dropna()
    if ult.empty or not (-5 <= ult.iloc[-1] <= 15):
        raise RuntimeError("valor de ECY fuera de rango")
    if _meses_desde(ult.index[-1]) > 2:           # la web responde, pero ya no se actualiza: no es un dato vigente
        raise RuntimeError(f"su archivo no se actualiza desde {ult.index[-1]:%m-%Y}")
    return out


# ===== SEGUNDAS FUENTES DEL ECY Y DEL CAPE (22-12-2026)
# 1) Copia pública y mensual del archivo de Shiller en GitHub (datasets/s-and-p-500): sirve si falla la web de Shiller.
# 2) Cálculo propio: sirve si Shiller deja de publicar. Mantiene la media de beneficios reales de 10 años del último mes guardado y actualiza el
#    precio del S&P 500, el IPC y el bono a 10 años. Comprobado con 1960-2026: el error máximo crece 0,04 puntos de ECY por mes. Se suman 3 meses
#    porque Shiller tarda unos 3 meses en tener los beneficios. Con más de 12 meses, o si el ECY cae más cerca de un umbral (1,5, 2 o 2,5) que
#    ese error, no se da: la web dice «NO SE PUEDE DECIDIR HOY».
URL_SHILLER_GITHUB = "https://raw.githubusercontent.com/datasets/s-and-p-500/main/data/data.csv"
ECY_ERROR_MES, ECY_MAX_MESES, ECY_UMBRALES = 0.04, 12, (1.5, 2.0, 2.5)
FR_HOY = {}      # series de FRED descargadas hoy (para el cálculo propio)


def _meses_desde(f):
    return (HOY.year - f.year) * 12 + HOY.month - f.month


def shiller_github():
    d = pd.read_csv(io.StringIO(get(URL_SHILLER_GITHUB, timeout=(10, 60)).text), parse_dates=["Date"]).set_index("Date").sort_index()
    falta = {"SP500", "Earnings", "Consumer Price Index", "Long Interest Rate", "PE10"} - set(d.columns)
    if falta or len(d) < 1700:
        raise RuntimeError("formato no reconocido")
    n = {c: pd.to_numeric(d[c], errors="coerce").replace(0, np.nan) for c in d.columns}
    out = pd.DataFrame({"P": n["SP500"], "CPI": n["Consumer Price Index"], "GS10": n["Long Interest Rate"], "CAPE": n["PE10"]})
    out["CAPE_TR"] = np.nan
    out["E"] = n["Earnings"]
    out["ECY"] = 100 / out["CAPE"] - (out["GS10"] - 100 * ((out["CPI"] / out["CPI"].shift(120)) ** 0.1 - 1))
    ult = out["ECY"].dropna()
    if ult.empty or not (-5 <= ult.iloc[-1] <= 15) or not (5 <= out["CAPE"].dropna().iloc[-1] <= 80):
        raise RuntimeError("valor fuera de rango")
    if _meses_desde(ult.index[-1]) > 1:
        raise RuntimeError(f"no se actualiza desde {ult.index[-1]:%m-%Y}")
    out.attrs.update(ecy_propio=True, ecy_como="Calculada por esta web, con la misma fórmula, sobre la copia pública de los datos de Shiller en GitHub "
                     "(datasets/s-and-p-500), porque hoy no se pudo usar la web de Shiller, ", ecy_corto="datos de Shiller, copia pública en GitHub",
                     fuente_alt="copia pública y mensual del archivo de Shiller en GitHub (datasets/s-and-p-500), con el ECY calculado por esta web", dif_alt=None)
    return out


def ecy_calculado():
    b = archivo.leer("shiller")
    if b is None or b["CAPE"].dropna().empty:
        raise RuntimeError("sin archivo propio")
    m0 = b.dropna(subset=["CAPE", "CPI", "P", "ECY"]).index[-1]
    h = _meses_desde(m0)
    if h > ECY_MAX_MESES:
        raise RuntimeError(f"el último dato guardado de Shiller es de {m0:%m-%Y}: demasiado antiguo para calcular el ECY")
    margen = ECY_ERROR_MES * (max(h, 0) + 3)
    spy = BRUTO.get("SPY")
    ipc = FR_HOY.get("CPIAUCSL")
    if spy is None or ipc is None:
        raise RuntimeError("falta el precio del S&P 500 o el IPC")
    spy_m = spy[spy.index <= HOY].resample("MS").mean()
    k = (b["P"] / spy_m).dropna()
    k = float(k[k.index < m0].tail(12).median())                          # puntos del índice por dólar de SPY (el último mes de Shiller es provisional)
    meses = pd.date_range(m0, pd.Timestamp(HOY.year, HOY.month, 1), freq="MS")[1:]
    ipc = ipc.dropna()
    crec = float((ipc.iloc[-1] / ipc.iloc[-13]) ** (1 / 12))
    ref = ipc.index[ipc.index <= m0][-1]
    nivel = lambda m: (float(ipc[m]) if m in ipc.index else float(ipc.iloc[-1]) * crec ** ((m.year - ipc.index[-1].year) * 12 + m.month - ipc.index[-1].month))
    cpi0 = float(b["CPI"][m0]) / (nivel(m0) if ref != m0 else float(ipc[m0]))
    bono = fred("DGS10").resample("MS").mean()
    e10 = float(b["P"][m0]) / float(b["CPI"][m0]) / float(b["CAPE"][m0])   # beneficios reales medios de 10 años (en unidades del IPC)
    meses = [m for m in meses if pd.notna(spy_m.get(m)) and pd.notna(bono.get(m))]      # los primeros días de un mes puede no haber sesiones
    out = b.copy()
    for m in meses:
        p, c = float(spy_m[m]) * k, cpi0 * nivel(m)
        out.loc[m, ["P", "CPI", "GS10", "CAPE"]] = [p, c, float(bono[m]), p / c / e10]
        c10 = float(out["CPI"][m - pd.DateOffset(years=10)])
        out.loc[m, "ECY"] = 100 / float(out["CAPE"][m]) - (float(bono[m]) - 100 * ((c / c10) ** 0.1 - 1))
    v = float(out["ECY"].dropna().iloc[-1])
    if not (-5 <= v <= 15):
        raise RuntimeError("valor fuera de rango")
    cerca = [u for u in ECY_UMBRALES if abs(v - u) <= margen]
    if cerca:
        raise RuntimeError(f"cálculo propio {fmt(v, 2)}, demasiado cerca del umbral {fmt(cerca[0], 1)} para fiarse (error de hasta {fmt(margen, 2)})")
    out.attrs.update(ecy_propio=True, ecy_como=f"CÁLCULO PROPIO de esta web, porque hoy no hay ningún dato reciente de Shiller: parte de su último dato guardado ({m0:%m-%Y}), mantiene su "
                     "media de beneficios de 10 años y actualiza el precio, la inflación y el bono, ", ecy_corto=f"cálculo propio con la base de Shiller de {m0:%m-%Y}",
                     fuente_alt=f"cálculo propio de esta web con la última base de Shiller ({m0:%m-%Y})", dif_alt=f"puede diferir hasta {fmt(margen, 2)} puntos del ECY de Shiller")
    return out


def ecy_segunda():
    fallos = []
    for corto, fn in (("github", shiller_github), ("propio", ecy_calculado)):
        try:
            if f"ecy_{corto}" in PRUEBA_SIN:
                raise RuntimeError("PRUEBA: fuente anulada a propósito")
            return fn()
        except Exception as ex:  # noqa
            fallos.append(f"{corto}: {str(ex)[:110]}")
    raise RuntimeError("; ".join(fallos))


SEGUNDAS["CAPE / ECY (Shiller)"] = (ecy_segunda, "copia pública del archivo de Shiller en GitHub o cálculo propio", None)


def al_archivo(sid, nombre, s):
    """Guarda una serie que decide en el archivo propio (privado/series) y, si la fuente ha recortado su historia, la completa con él."""
    if s is None or PRUEBA_SIN or sid in SEGUNDA_IDS or nombre in SEGUNDAS_USADAS or nombre in COPIAS:
        return s
    try:
        s2, aviso = archivo.unir(sid, s)
        if aviso:
            AVISOS.append((nombre, aviso, "HISTORIA COMPLETADA CON EL ARCHIVO PROPIO" if "sale del archivo" in aviso else "HISTORIA RECORTADA POR LA FUENTE"))
        return s2
    except Exception as ex:  # noqa  (el archivo nunca detiene la actualización)
        print(f"   (archivo propio de {sid}: {str(ex)[:80]})", flush=True)
        return s


def cot(dataset, codigo, largo, corto):
    r = get(f"https://publicreporting.cftc.gov/resource/{dataset}.json",
            params={"cftc_contract_market_code": codigo,
                    "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": 1500})
    df = pd.DataFrame(r.json())
    if df.empty:
        raise RuntimeError("sin datos")
    idx = pd.to_datetime(df["report_date_as_yyyy_mm_dd"])
    neto = (pd.to_numeric(df[largo]) - pd.to_numeric(df[corto])) / pd.to_numeric(df["open_interest_all"]) * 100
    return pd.Series(neto.values, index=idx).sort_index()


# ----------------------------------------------------------------------------
# HISTÓRICOS PROPIOS (put/call y gamma)
# ----------------------------------------------------------------------------

def tiingo_usadas_ultima_hora():
    """Peticiones a Tiingo hechas por ejecuciones anteriores en los últimos 61 minutos (registro propio)."""
    ruta = os.path.join(CARPETA_DATOS, "tiingo_uso.csv")
    if not os.path.exists(ruta):
        return 0
    try:
        u = pd.read_csv(ruta, parse_dates=["momento"])["momento"]
        return int((u >= AHORA - pd.Timedelta(minutes=61)).sum())
    except Exception:  # noqa
        return 0


def tiingo_guardar_uso():
    ruta = os.path.join(CARPETA_DATOS, "tiingo_uso.csv")
    os.makedirs(CARPETA_DATOS, exist_ok=True)
    viejo = pd.Series(dtype="datetime64[ns]")
    if os.path.exists(ruta):
        try:
            viejo = pd.read_csv(ruta, parse_dates=["momento"])["momento"]
        except Exception:  # noqa
            pass
    # pd.to_datetime: con el registro vacío (dos actualizaciones seguidas sin usar Tiingo) las fechas llegaban como texto y se paraba toda la web
    u = pd.to_datetime(pd.concat([viejo.astype("datetime64[ns]"), pd.Series(TIINGO_USO, dtype="datetime64[ns]")]))
    u = u[u >= AHORA - pd.Timedelta(hours=3)].sort_values()
    pd.DataFrame({"momento": u.dt.strftime("%Y-%m-%d %H:%M:%S")}).to_csv(ruta, index=False)


def copia_precios_leer():
    """Copia guardada de los precios de Tiingo: ticker -> (ajustado, sin ajustar)."""
    ruta = archivo.ruta("precios_tiingo.csv")
    if not os.path.exists(ruta):
        return {}
    try:
        df = pd.read_csv(ruta, parse_dates=["fecha"])
    except Exception:  # noqa
        return {}
    out = {}
    for t, g in df.groupby("ticker"):
        g = g.set_index("fecha").sort_index()
        out[t] = (g["adj"].astype(float).rename(t), g["close"].astype(float).rename(t))
    return out


def copia_precios_guardar(copia):
    filas = []
    for t, (adj, cl) in copia.items():
        df = pd.DataFrame({"adj": adj.round(4), "close": cl.reindex(adj.index).round(4)})
        df["ticker"] = t
        filas.append(df)
    if not filas:
        return
    df = pd.concat(filas)
    df.index.name = "fecha"
    os.makedirs(CARPETA_DATOS, exist_ok=True)
    df.reset_index()[["fecha", "ticker", "adj", "close"]].to_csv(archivo.ruta("precios_tiingo.csv", escribir=True), index=False,
                                                                  date_format="%Y-%m-%d")


def _sin_repetidos(df, clave, nombre):
    """Quita filas repetidas: por fecha o, si el histórico tiene varias filas por fecha (una por reunión, región…), por fecha + clave.
    Corregido 13-12-2026: antes se quitaba por fecha siempre, y en los históricos con varias filas por fecha (Kalshi, MSCI) se perdía
    todo menos la última fila de cada día. Si un histórico sin clave trae fechas repetidas con datos distintos, se avisa en el detector
    en vez de perderlos en silencio."""
    if clave and clave in df.columns:
        aux = df.reset_index()
        aux = aux.drop_duplicates([aux.columns[0], clave], keep="last")
        return aux.set_index(aux.columns[0]).sort_index()
    rep_ = df.index.duplicated(keep=False)
    if rep_.any():
        dist = df[rep_].reset_index().drop_duplicates()
        if dist.iloc[:, 0].duplicated().any():
            ERRORES.append((f"Histórico propio {nombre}", "fechas repetidas con datos distintos: se conserva la última de cada fecha"))
    return df[~df.index.duplicated(keep="last")].sort_index()


def leer_hist(nombre, clave=None):
    ruta = archivo.ruta(nombre)
    if os.path.exists(ruta):
        df = pd.read_csv(ruta, parse_dates=["fecha"]).set_index("fecha").sort_index()
        return _sin_repetidos(df, clave, nombre)
    return pd.DataFrame()


def guardar_hist(nombre, df, clave=None):
    os.makedirs(CARPETA_DATOS, exist_ok=True)
    df = _sin_repetidos(df, clave, nombre)
    df.index.name = "fecha"
    df.to_csv(archivo.ruta(nombre, escribir=True))




def putcall_dia(fecha):
    url = f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{fecha:%Y-%m-%d}_daily_options"
    try:
        r = get(url, intentos=1, timeout=(10, 15))
    except NoEncontrado:
        return None
    d = r.json()
    ratios = d.get("ratios", []) if isinstance(d, dict) else []
    fila = {}
    for it in ratios:
        nombre = str(it.get("name", "")).upper()
        try:
            valor = float(it.get("value"))
        except Exception:  # noqa
            continue
        if nombre == "TOTAL PUT/CALL RATIO":
            fila["total"] = valor
        elif nombre == "EQUITY PUT/CALL RATIO":
            fila["acciones"] = valor
        elif nombre == "INDEX PUT/CALL RATIO":
            fila["indices"] = valor
        elif nombre.startswith("SPX + SPXW") and "PUT/CALL" in nombre:
            fila["spx"] = valor
    return fila or None


def actualizar_putcall():
    hist = leer_hist("putcall.csv")
    dias = pd.bdate_range(HOY - pd.Timedelta(days=400), HOY - pd.Timedelta(days=1))
    pendientes = [d for d in dias if d not in hist.index]
    pendientes = pendientes[-300:]
    nuevas = {}
    fallos = 0
    limite = min(time.time() + 180, LIMITE_DESCARGAS)   # como mucho 3 minutos por ejecución
    for d in reversed(pendientes):
        if grabadora.vencido(limite, f"putcall {d:%Y-%m-%d}"):
            break
        try:
            fila = putcall_dia(d)
        except Exception as ex:  # noqa  servidor caído
            # Si faltan días posteriores al último guardado, el dato de hoy estaría desfasado: no se devuelve el viejo como si fuera el de hoy
            if not nuevas and len(hist) and d > hist.index.max():
                raise RuntimeError(f"Cboe no responde ({str(ex)[:60]}); último dato guardado del {hist.index.max():%d-%m-%Y}, desfasado")
            break
        if fila:
            nuevas[d] = fila
            fallos = 0
        else:
            fallos += 1
        if fallos >= 15:   # festivos o fin del archivo disponible
            break
        time.sleep(0.3)
    if nuevas:
        hist = pd.concat([hist, pd.DataFrame.from_dict(nuevas, orient="index")])
        guardar_hist("putcall.csv", hist)
    if hist.empty:
        raise RuntimeError("sin datos")
    return hist.sort_index()


# ---------------- Amplitud del S&P 500 (17-12-2026; solo consulta) ----------------
# % de valores del S&P 500 que cierran sobre su media de 50 y de 200 sesiones (índices $S5FI y $S5TH de Barchart).
# Fuente: EODData, página gratuita con los cierres de los últimos 10 días (2 peticiones al día). Sin histórico gratuito anterior:
# el histórico propio (datos/amplitud.csv) empieza el 04-12-2026. Segunda fuente: cálculo propio con los cierres de Yahoo Finance de
# los valores de datos/sp500_lista.csv (26 peticiones, solo si EODData falla; comprobado el 17-12-2026: diferencia de 0,0–1,3 puntos).
AMPLITUD_SIM = (("S5FI", "m50"), ("S5TH", "m200"))
AMPLITUD_URL = "https://www.eoddata.com/stockquote/INDEX/{}.htm"
AMPLITUD_SUELO = 17      # BTIG (J. Krinsky): tras caídas del S&P 500 de más del 10 % desde 1997, ningún suelo con más del 17 % sobre su media de 50


def _amplitud_valida(df, ult_sesion):
    """Solo sesiones cerradas, valores entre 0 y 100 y al día respecto al último cierre del S&P 500."""
    if not SESION_CERRADA:
        df = df[df.index < HOY_NY]
    df = df.dropna(how="all")
    if df.empty:
        raise RuntimeError("sin datos")
    if ((df < 0) | (df > 100)).any().any():
        raise RuntimeError("valores fuera de 0–100")
    if ult_sesion is not None and df.index[-1] < ult_sesion:
        raise RuntimeError(f"desfasado: último dato del {df.index[-1]:%d-%m-%Y} y el S&P 500 ya tiene cierre del {ult_sesion:%d-%m-%Y}")
    return df


def amplitud_eoddata(ult_sesion=None):
    cols = {}
    for sim, col in AMPLITUD_SIM:
        t = get(AMPLITUD_URL.format(sim), intentos=2).text
        plano = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", t))
        filas = re.findall(r"(\d{2} [A-Z][a-z]{2} \d{2})[ |]+([\d.,]+)[ |]+([\d.,]+)[ |]+([\d.,]+)[ |]+([\d.,]+)[ |]+", plano)
        if len(filas) < 5:
            raise RuntimeError(f"{sim}: tabla de cierres no encontrada")
        cols[col] = pd.Series({pd.to_datetime(f, format="%d %b %y"): float(c.replace(",", "")) for f, _, _, _, c in filas})
    df = _amplitud_valida(pd.DataFrame(cols).sort_index(), ult_sesion)
    df["fuente"] = "EODData"
    return df


def amplitud_yahoo(ult_sesion=None):
    lista = pd.read_csv(os.path.join(CARPETA_DATOS, "sp500_lista.csv"))["Symbol"].astype(str).str.replace(".", "-", regex=False).tolist()
    cierres = {}
    for k in range(0, len(lista), 20):
        r = get("https://query1.finance.yahoo.com/v8/finance/spark",
                params={"symbols": ",".join(lista[k:k + 20]), "range": "1y", "interval": "1d"}, intentos=2, cabeceras={"User-Agent": "Mozilla/5.0"})
        for sym, v in r.json().items():
            try:
                idx = pd.to_datetime(v["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None).normalize()
                cierres[sym] = pd.Series(v["close"], index=idx, dtype=float)
            except Exception:  # noqa  (valor sin datos: no cuenta)
                continue
        time.sleep(0.3)
    if len(cierres) < 0.9 * len(lista):
        raise RuntimeError(f"solo {len(cierres)} de {len(lista)} valores con datos")
    px = pd.DataFrame({k: v[~v.index.duplicated(keep="last")] for k, v in cierres.items()}).sort_index()
    cols = {}
    for n, col in ((50, "m50"), (200, "m200")):
        m = px.rolling(n, min_periods=n).mean()
        ok = px.notna() & m.notna()
        cols[col] = (((px > m) & ok).sum(axis=1) / ok.sum(axis=1).replace(0, np.nan) * 100).round(2)
    df = _amplitud_valida(pd.DataFrame(cols).tail(10), ult_sesion)
    df["fuente"] = "cálculo propio (Yahoo Finance)"
    return df


def actualizar_amplitud(ult_sesion):
    """Descarga (con su segunda fuente si falla) y guarda el histórico propio. Los 10 últimos días se reescriben siempre con el dato nuevo."""
    nuevas = seguro("Amplitud del S&P 500 (EODData)", amplitud_eoddata, ult_sesion)
    hist = leer_hist("amplitud.csv")
    if nuevas is not None and len(nuevas):
        hist = pd.concat([hist[~hist.index.isin(nuevas.index)], nuevas]) if len(hist) else nuevas
        guardar_hist("amplitud.csv", hist)
    return hist.sort_index() if len(hist) else None


# ---------------- Curvas de futuros ----------------

def etq_mes(d):
    return f"{MESES_CORTOS[d.month - 1]}-{d:%y}"


def vx_dia(fecha):
    """Liquidaciones de los futuros mensuales del VIX en una fecha: [(vencimiento, precio)] o None si no hay datos."""
    r = get("https://www.cboe.com/us/futures/market_statistics/settlement/csv/",
            params={"dt": f"{fecha:%Y-%m-%d}"}, intentos=1, timeout=(10, 20))
    texto = r.text.strip()
    if len(texto) < 30:
        return None
    df = pd.read_csv(io.StringIO(texto))
    cols = {str(c).strip().lower(): c for c in df.columns}
    faltan = [k for k in ("product", "symbol", "expiration date", "price") if k not in cols]
    if faltan:
        raise RuntimeError("formato inesperado: " + ",".join(map(str, df.columns))[:80])
    prod = df[cols["product"]].astype(str).str.strip()
    simb = df[cols["symbol"]].astype(str).str.strip()
    df = df[(prod == "VX") & simb.str.match(r"^VX/[FGHJKMNQUVXZ]\d+$")]     # solo mensuales (no semanales)
    out = []
    for v, p in zip(pd.to_datetime(df[cols["expiration date"]], errors="coerce"),
                    pd.to_numeric(df[cols["price"]], errors="coerce")):
        if pd.notna(v) and pd.notna(p) and p > 0 and v.normalize() > fecha:
            out.append((v.normalize(), float(p)))
    return sorted(out) or None


def actualizar_vx():
    """Histórico propio de la curva del VIX (datos/vx.csv): una fila por fecha y vencimiento."""
    ruta = os.path.join(CARPETA_DATOS, "vx.csv")
    if os.path.exists(ruta):
        hist = pd.read_csv(ruta, parse_dates=["fecha", "vencimiento"])
    else:
        hist = pd.DataFrame(columns=["fecha", "vencimiento", "precio"])
    hechos = set(pd.to_datetime(hist["fecha"]).dt.normalize()) if len(hist) else set()
    ultimo = HOY_NY if SESION_CERRADA else HOY_NY - pd.Timedelta(days=1)
    dias = pd.bdate_range(ultimo - pd.Timedelta(days=380), ultimo)
    pendientes = [d for d in dias if d not in hechos][-260:]
    filas, fallos = [], 0
    limite = min(time.time() + 150, LIMITE_DESCARGAS)
    for d in reversed(pendientes):
        if grabadora.vencido(limite, f"vx {d:%Y-%m-%d}"):
            break
        try:
            curva = vx_dia(d)
        except NoEncontrado:
            curva = None
        except Exception as ex:  # noqa  servidor caído o formato nuevo
            # Si no hay datos posteriores al último guardado, la curva de hoy estaría desfasada: no se devuelve la vieja
            if not filas and (not len(hist) or d > pd.to_datetime(hist["fecha"]).max()):
                raise RuntimeError(f"Cboe no responde ({str(ex)[:60]})" + (f"; último dato guardado del "
                                   f"{pd.to_datetime(hist['fecha']).max():%d-%m-%Y}, desfasado" if len(hist) else ""))
            break
        if curva:
            filas += [(d, v, p) for v, p in curva]
            fallos = 0
        else:
            fallos += 1
        if fallos >= 15:
            break
        time.sleep(0.3)
    if filas:
        hist = pd.concat([hist, pd.DataFrame(filas, columns=["fecha", "vencimiento", "precio"])], ignore_index=True)
        hist["fecha"] = pd.to_datetime(hist["fecha"])
        hist["vencimiento"] = pd.to_datetime(hist["vencimiento"])
        hist = hist.drop_duplicates(["fecha", "vencimiento"], keep="last").sort_values(["fecha", "vencimiento"])
        os.makedirs(CARPETA_DATOS, exist_ok=True)
        hist.to_csv(ruta, index=False, date_format="%Y-%m-%d")
    if not len(hist):
        raise RuntimeError("sin datos")
    curvas, previa = {}, None
    for f, g in hist.groupby("fecha"):
        f = pd.Timestamp(f)
        g = g[g["vencimiento"] > f].sort_values("vencimiento")
        c = list(zip(g["vencimiento"], g["precio"].astype(float)))
        if len(c) < 2 or c == previa:        # festivo que repite la curva del día anterior
            continue
        curvas[f] = c
        previa = c
    if not curvas:
        raise RuntimeError("sin curvas válidas")
    return dict(sorted(curvas.items()))


def estado_vx(r12):
    if r12 is None or (isinstance(r12, float) and math.isnan(r12)):
        return "SIN DATO"
    return "BACKWARDATION (miedo agudo)" if r12 >= 1.02 else "PLANA" if r12 > 0.98 else "CONTANGO"


CNBC_Q = "https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol"
ICE_CURVA = "https://www.ice.com/marketdata/api/productguide/charting/contract-data"
MES_EN = {m: k + 1 for k, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
# (clave, nombre, unidad, raíz en CNBC o None, (producto, hub) en ICE o None)
MATERIAS_CURVA = [
    ("BRENT", "Petróleo Brent", "$/barril", "LCO", (254, 403)),
    ("WTI", "Petróleo WTI", "$/barril", "CL", None),
    ("TTF", "Gas natural Europa (TTF)", "€/MWh", None, (4331, 7979)),
    ("NG", "Gas natural EE. UU. (Henry Hub)", "$/MMBtu", "NG", None),
    ("HG", "Cobre", "$/libra", "HG", None),
]
COLOR_MATERIA = {"BRENT": "#8a4b2d", "WTI": "#1d2733", "TTF": "#7b3fa0", "NG": "#2f6fdb", "HG": "#e67e22"}


def _num(x):
    v = pd.to_numeric(re.sub(r"[^0-9.\-]", "", str(x if x is not None else "")) or "x", errors="coerce")
    return float(v) if pd.notna(v) and v > 0 else None


def _dia_habil(d):
    """CNBC fecha a veces el último precio en sábado o domingo (hora UTC): se lleva al viernes anterior."""
    if pd.isna(d):
        return d
    d = d.normalize()
    while d.weekday() >= 5:
        d -= pd.Timedelta(days=1)
    return d


def cnbc_curvas(raices, n=13):
    """Curva de los vencimientos 1 a n de cada raíz (CNBC): {raíz: {"fecha", "fuente", "pts"}}.
    Corregido 13-12-2026: antes se mezclaban, contrato a contrato, liquidaciones y últimos precios, y se fechaba con la hora de CNBC
    (sábado 12-12 para el cierre del viernes 11-12). Ahora la curva se hace con un solo tipo de precio y una sola fecha: la liquidación
    oficial de la última sesión si ya la tienen todos los contratos de esa sesión; si falta en alguno, los últimos precios de esa
    sesión en todos, avisando de que no es la liquidación."""
    simb = "|".join(f"@{r}.{k}" for r in raices for k in range(1, n + 1))
    r = get(CNBC_Q, params={"symbols": simb, "requestMethod": "itv", "noform": "1", "partnerId": "2", "fund": "1",
                            "exthrs": "1", "output": "json", "events": "1"}, intentos=2, timeout=(10, 30))
    qs = ((r.json() or {}).get("FormattedQuoteResult") or {}).get("FormattedQuote") or []
    out = {}
    for q in qs:
        m = re.match(r"^@([A-Z]+)\.(\d+)$", str(q.get("symbol", "")))
        mes = re.search(r"\((\w{3})'(\d{2})\)", str(q.get("name", "")))
        if not m or not mes or str(q.get("code", "1")) != "0" or mes.group(1).lower() not in MES_EN:
            continue
        cm = pd.Timestamp(2000 + int(mes.group(2)), MES_EN[mes.group(1).lower()], 1)
        dia_liq = _dia_habil(pd.to_datetime(q.get("settleDate"), errors="coerce"))
        dia_ult = _dia_habil(pd.to_datetime(str(q.get("last_time", ""))[:10], errors="coerce"))
        out.setdefault(m.group(1), []).append({"cm": cm, "orden": int(m.group(2)), "liq": _num(q.get("settlePrice")), "dia_liq": dia_liq,
                                               "ult": _num(q.get("last")), "dia_ult": dia_ult})
    res = {}
    for raiz, cs in out.items():
        cs = sorted(cs, key=lambda c: c["orden"])
        sesion = max([c["dia_ult"] for c in cs if pd.notna(c["dia_ult"])] + [c["dia_liq"] for c in cs if pd.notna(c["dia_liq"])], default=pd.NaT)
        if pd.isna(sesion):
            continue
        activos = [c for c in cs if c["dia_ult"] == sesion or c["dia_liq"] == sesion]
        liq = [c for c in activos if c["liq"] and c["dia_liq"] == sesion]
        if len(liq) >= 3 and len(liq) == len(activos) and liq[0]["orden"] == cs[0]["orden"]:
            pts, fuente = sorted({c["cm"]: c["liq"] for c in liq}.items()), "CNBC · liquidación oficial"
        else:
            ult = [c for c in cs if c["ult"] and c["dia_ult"] == sesion]
            if len(ult) < 3 or ult[0]["orden"] != cs[0]["orden"]:
                continue
            pts, fuente = sorted({c["cm"]: c["ult"] for c in ult}.items()), "CNBC · último precio (liquidación aún no publicada)"
        res[raiz] = {"fecha": sesion, "pts": pts, "fuente": fuente}
    return res


def ice_curva(producto, hub):
    """Precios por vencimiento mensual en ICE (retrasados 15 min): {"fecha", "fuente", "pts"}."""
    r = get(ICE_CURVA, params={"productId": producto, "hubId": hub}, intentos=2, timeout=(10, 30))
    pts = []
    for x in r.json() or []:
        m = re.match(r"^([A-Za-z]{3})(\d{2})$", str(x.get("marketStrip", "")).strip())
        p = _num(x.get("lastPrice"))
        d = pd.to_datetime(str(x.get("lastTime", ""))[:10], format="%m/%d/%Y", errors="coerce")
        if m and p and pd.notna(d) and m.group(1).lower() in MES_EN:
            pts.append((pd.Timestamp(2000 + int(m.group(2)), MES_EN[m.group(1).lower()], 1), p, d.normalize()))
    if len(pts) < 3:
        raise RuntimeError("curva incompleta")
    f_max = max(d for *_, d in pts)
    vivos = sorted({cm: p for cm, p, d in pts if (f_max - d).days <= 3}.items())
    if len(vivos) < 3:
        raise RuntimeError("curva incompleta")
    return {"fecha": f_max, "pts": vivos, "fuente": "ICE · último precio negociado"}


def curvas_materias():
    """Curvas actuales de las materias de MATERIAS_CURVA: {clave: {"fecha", "fuente", "pts", "nombre", "unidad"}}."""
    out, fallos = {}, []
    try:
        cn = cnbc_curvas([raiz for _, _, _, raiz, _ in MATERIAS_CURVA if raiz])
    except Exception as ex:  # noqa
        cn, fallos = {}, [f"CNBC ({str(ex)[:60]})"]
    for clave, nom, uni, raiz, ice in MATERIAS_CURVA:
        c = cn.get(raiz) if raiz else None
        if c is None and ice:
            try:
                c = ice_curva(*ice)
            except Exception as ex:  # noqa
                fallos.append(f"{nom} en ICE ({str(ex)[:60]})")
        if c:
            c["nombre"], c["unidad"] = nom, uni
            out[clave] = c
        else:
            fallos.append(nom)
    for f in fallos:
        ERRORES.append((f"Futuros: {f}", "sin datos hoy"))
    if not out:
        raise RuntimeError("sin curvas")
    return out


def resumen_curva(pts):
    """Primer vencimiento, el de 12 meses después y la diferencia entre ambos (%)."""
    m1, p1 = pts[0]
    objetivo = m1 + pd.DateOffset(months=12)
    cand = [(abs((m - objetivo).days), m, p) for m, p in pts[1:]]
    if not cand:
        return None
    dist, m12, p12 = min(cand)
    if dist > 45:            # no hay contrato a unos 12 meses: el más lejano disponible
        m12, p12 = pts[-1]
    meses = (m12.year - m1.year) * 12 + m12.month - m1.month
    if meses < 6:
        return None
    dif = (p12 / p1 - 1) * 100
    est = "BACKWARDATION" if dif < -2 else "CONTANGO" if dif > 2 else "PLANA"
    return {"m1": m1, "p1": p1, "m12": m12, "p12": p12, "meses": meses, "dif": dif,
            "renov": ((p1 / p12) ** (12 / meses) - 1) * 100, "estado": est}


def descargar_move():
    """MOVE diario: cierres de CNBC (desde 10-2019) + cotización del día + histórico propio (datos/move.csv)."""
    r = get(f"https://ts-api.cnbc.com/harmony/app/bars/.MOVE/1D/20190101000000/{HOY_NY:%Y%m%d}235959/adjusted/EST5EDT.json",
            intentos=2, timeout=(10, 40))
    barras = ((r.json() or {}).get("barData") or {}).get("priceBars") or []
    d = {}
    for b in barras:
        f = pd.to_datetime(str(b.get("tradeTime", ""))[:8], format="%Y%m%d", errors="coerce")
        v = _num(b.get("close"))
        if pd.notna(f) and v:
            d[f] = v
    try:
        q = get(CNBC_Q, params={"symbols": ".MOVE", "requestMethod": "itv", "noform": "1", "partnerId": "2", "fund": "1",
                                "exthrs": "1", "output": "json", "events": "1"}, intentos=1, timeout=(10, 20))
        qs = ((q.json() or {}).get("FormattedQuoteResult") or {}).get("FormattedQuote") or []
        q = next((x for x in qs if x.get("symbol") == ".MOVE"), {})
        f = pd.to_datetime(str(q.get("last_time", ""))[:10], errors="coerce")
        v = _num(q.get("last"))
        if pd.notna(f) and v and f.weekday() < 5:
            d[f.normalize()] = v
    except Exception:  # noqa  sin cotización del día: basta con los cierres
        pass
    nuevo = pd.Series(d, dtype=float).sort_index()
    h = leer_hist("move.csv")
    viejo = h["move"] if "move" in h else pd.Series(dtype=float)
    s = pd.concat([viejo[~viejo.index.isin(nuevo.index)], nuevo]).sort_index()
    if len(s) < 100:
        raise RuntimeError("serie demasiado corta")
    guardar_hist("move.csv", s.to_frame("move"))
    return s


# ===== DÓLAR (DXY) FRENTE A SU MEDIA DE 10 AÑOS (20-12-2026; estudio en el proyecto: claude/dxy-acwi-sp500.md, sonda/bt_dxy.py)
# Decide a qué fondo va el dinero NUEVO de indexación: «dólar caro» (cierre de mes un 5 % o más por encima de la media de sus 120 cierres de
# mes anteriores, incluido el último) -> ACWI; «dólar barato» (un 5 % o más por debajo) -> S&P 500; entre medias sigue el estado anterior
# (colchón contra idas y venidas: con él, 3 cambios en 31 años). Lo ya invertido no se rota.
# Fuentes, en orden (salvoconductos de verdad, nunca una copia desfasada): 1) CNBC (.DXY, el índice ICE); 2) Yahoo Finance (DX-Y.NYB, el
# mismo índice ICE); 3) el DXY calculado con su fórmula oficial a partir de los 6 tipos de cambio de la Reserva Federal (FRED, H.10,
# publicación semanal). Histórico propio en datos/dxy.csv: con él basta pedir las últimas semanas (una sola petición si la primera responde).
# Cada tramo nuevo se comprueba contra el histórico guardado (diferencia máxima del 1 % en los días comunes) antes de aceptarlo.
DXY_COLCHON = 0.05
DXY_PESOS = {"DEXUSEU": -0.576, "DEXJPUS": 0.136, "DEXUSUK": -0.119, "DEXCAUS": 0.091, "DEXSDUS": 0.042, "DEXSZUS": 0.036}
DXY_INFO = {}          # fuente usada hoy y avisos


def _dxy_cnbc(desde):
    r = get(f"https://ts-api.cnbc.com/harmony/app/bars/.DXY/1D/{desde:%Y%m%d}000000/{HOY_NY:%Y%m%d}235959/adjusted/EST5EDT.json",
            intentos=2, timeout=(10, 60))
    barras = ((r.json() or {}).get("barData") or {}).get("priceBars") or []
    d = {}
    for b in barras:
        f = pd.to_datetime(str(b.get("tradeTime", ""))[:8], format="%Y%m%d", errors="coerce")
        v = _num(b.get("close"))
        if pd.notna(f) and v and f <= HOY_NY:
            d[f] = v
    return pd.Series(d, dtype=float).sort_index()


def _dxy_yahoo(desde):
    rango = "3mo" if desde >= HOY - pd.Timedelta(days=80) else "max"
    r = get("https://query1.finance.yahoo.com/v8/finance/chart/DX-Y.NYB", params=_yahoo_todo("1990-01-01") if rango == "max" else {"range": rango, "interval": "1d"},
            intentos=2, cabeceras={"User-Agent": "Mozilla/5.0"}, timeout=(10, 60))
    res = r.json()["chart"]["result"][0]
    idx = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None).normalize()
    s = pd.Series(res["indicators"]["quote"][0]["close"], index=idx, dtype=float).dropna()
    s = s[~s.index.duplicated(keep="last")]
    return s[(s.index >= desde) & (s.index <= HOY_NY)]


def _dxy_fred(desde):
    clave = os.environ.get("FRED_API_KEY", "").strip()
    if not clave:
        raise RuntimeError("falta la clave de FRED")
    cols = {}
    for sid in DXY_PESOS:
        r = get("https://api.stlouisfed.org/fred/series/observations",
                params={"series_id": sid, "api_key": clave, "file_type": "json", "observation_start": f"{desde:%Y-%m-%d}"})
        obs = r.json().get("observations", [])
        cols[sid] = pd.Series(pd.to_numeric([o.get("value") for o in obs], errors="coerce"),
                              index=pd.to_datetime([o.get("date") for o in obs], errors="coerce"))
    df = pd.DataFrame(cols).dropna()
    s = 50.14348112 * np.prod([df[k] ** w for k, w in DXY_PESOS.items()], axis=0)
    return pd.Series(np.asarray(s, dtype=float), index=df.index).sort_index()


def descargar_dxy():
    h = leer_hist("dxy.csv")
    viejo = h["dxy"].dropna() if "dxy" in h else pd.Series(dtype=float)
    f_viejo = h["fuente"].reindex(viejo.index) if "fuente" in h else pd.Series("", index=viejo.index)
    completo = bool(len(viejo)) and viejo.index[0] <= HOY - pd.DateOffset(years=11) and (HOY - viejo.index[-1]).days < 60
    desde = (viejo.index[-1] - pd.Timedelta(days=35)) if completo else pd.Timestamp("1990-01-01")
    fuentes = (("CNBC", _dxy_cnbc, "CNBC (.DXY, índice ICE del dólar)", 7),
               ("Yahoo", _dxy_yahoo, "Yahoo Finance (DX-Y.NYB, el mismo índice ICE)", 7),
               ("FRED", _dxy_fred, "DXY calculado con su fórmula oficial y los 6 tipos de cambio de la Reserva Federal (FRED, H.10, semanal)", 12))
    fallos = []
    for corto, fn, largo, tope in fuentes:
        try:
            if PRUEBA_SIN and any(p_ == "dxy_" + corto.lower() for p_ in PRUEBA_SIN):
                raise RuntimeError("PRUEBA: fuente anulada a propósito")
            nuevo = fn(desde)
            if len(nuevo) < (5 if completo else 2600):
                raise RuntimeError(f"pocos datos ({len(nuevo)} días)")
            if (HOY_NY - nuevo.index[-1]).days > tope:
                raise RuntimeError(f"su último dato es del {nuevo.index[-1]:%d-%m-%Y}: desfasado")
            com = viejo.index.intersection(nuevo.index)
            if len(com) >= 3:
                dif = float((nuevo[com] / viejo[com] - 1).abs().max())
                if dif > 0.01:
                    raise RuntimeError(f"no cuadra con el histórico guardado (diferencia máxima {dif * 100:.1f} %)".replace(".", ","))
            elif completo:
                raise RuntimeError("no se puede comprobar con el histórico guardado (sin días comunes)")
            break
        except Exception as ex:  # noqa
            fallos.append(f"{corto}: {str(ex)[:90]}")
    else:
        raise RuntimeError("ninguna fuente del DXY responde con un dato al día (" + "; ".join(fallos) + ")")
    s = pd.concat([viejo[~viejo.index.isin(nuevo.index)], nuevo]).sort_index()
    f_ = pd.concat([f_viejo[~f_viejo.index.isin(nuevo.index)], pd.Series(corto, index=nuevo.index)]).sort_index()
    guardar_hist("dxy.csv", pd.DataFrame({"dxy": s.round(4), "fuente": f_}))
    DXY_INFO.update(fuente=largo, corto=corto, fallos=fallos)
    if fallos:
        AVISOS.append(("DXY (índice del dólar)", "no se pudo descargar de " + ("su fuente habitual" if len(fallos) == 1 else "sus dos primeras fuentes")
                       + f" ({'; '.join(fallos)}); se usa: {largo}; último dato {s.index[-1]:%d-%m-%Y}", "segunda"))
    return s


# ===== CAPE Y ECY MUNDIALES (21-12-2026): SOLO INFORMATIVOS, acompañan al ECY del S&P 500 y no mueven ninguna regla.
# Fuente: Siblis Research, «World CAPE ratio» (índice propio de las 3.000 mayores empresas de países desarrollados y emergentes, EE. UU.
# incluido; es lo más parecido gratuito al MSCI ACWI IMI de SPYI / IE0003PI5332). Publica el dato de fin de mes hacia el día 10 del mes
# siguiente, con su percentil desde 1980 (la serie mensual completa es de pago). No hay segunda fuente gratuita con el mismo dato: si
# falla, se dice «sin dato» (nunca una cifra antigua). Histórico propio, mes a mes, en datos/cape_mundial.csv.
SIBLIS_CAPE_URL = "https://siblisresearch.com/data/world-cape-ratio/"
_MESES_EN = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                             "september", "october", "november", "december"])}


def _fecha_en(t):
    d, m, a = t.split()
    return pd.Timestamp(int(a), _MESES_EN[m.lower()], int(d))


def _mes_en(t):
    """«December 1999» → «12-1999»; si no se reconoce, se deja tal cual."""
    try:
        m, a = t.split()
        return f"{_MESES_EN[m.lower()]:02d}-{int(a)}"
    except Exception:  # noqa
        return t


def leer_cape_mundial(pagina):
    """Lee la página de Siblis (texto sin etiquetas) y comprueba que sus cifras cuadran entre sí."""
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", pagina)))
    m = re.search(r"CAPE ratio of the global equity market\s+stands at\s+([\d.]+)\s+at\s+(\d{1,2} [A-Za-z]+ \d{4}),?\s+against a median of\s+"
                  r"([\d.]+)\s+across the\s+(\d+)\s+months", t)
    if not m:
        raise RuntimeError("formato no reconocido (frase del CAPE mundial)")
    cape, fecha, mediana, meses = float(m.group(1)), _fecha_en(m.group(2)), float(m.group(3)), int(m.group(4))
    caja = re.search(r"World CAPE\s+([\d.]+)\s+(\d{1,2} [A-Za-z]+ \d{4})", t)          # recuadro de la misma página
    if caja and (abs(float(caja.group(1)) - cape) > 0.005 or _fecha_en(caja.group(2)) != fecha):
        raise RuntimeError("la página da dos cifras distintas del CAPE mundial")
    pm = (re.search(r"higher than\s+(\d+(?:\.\d+)?)\s*%\s+of the\s+(\d+)\s+month-end readings", t)
          or re.search(r"[Hh]igher than\s+(\d+(?:\.\d+)?)\s*%", t))
    if not pm:
        raise RuntimeError("formato no reconocido (percentil)")
    percentil = float(pm.group(1))
    caros = re.search(r"Only\s+(\d+)\s+months", t)
    alto = re.search(r"High\s*[—–-]\s*([A-Za-z]+ \d{4})\s+([\d.]+)", t)
    bajo = re.search(r"Low\s*[—–-]\s*([A-Za-z]+ \d{4})\s+([\d.]+)", t)
    if not (3 < cape < 80 and 3 < mediana < 80 and 0 <= percentil <= 100 and 200 < meses < 2000):
        raise RuntimeError(f"cifras fuera de rango (CAPE {cape}, mediana {mediana}, percentil {percentil})")
    return {"cape": cape, "fecha": fecha, "mediana": mediana, "meses": meses, "percentil": percentil,
            "caros": int(caros.group(1)) if caros else None,
            "alto": (float(alto.group(2)), alto.group(1)) if alto else None,
            "bajo": (float(bajo.group(2)), bajo.group(1)) if bajo else None}


def cape_mundial():
    d = leer_cape_mundial(get(SIBLIS_CAPE_URL, cabeceras={"User-Agent": "Mozilla/5.0"}).text)
    if (HOY - d["fecha"]).days > 80:          # dato de fin de mes publicado hacia el día 10 del siguiente: más de 80 días = atrasado
        raise RuntimeError(f"su último dato es de {d['fecha']:%m-%Y}: atrasado")
    if not PRUEBA_SIN:
        h = leer_hist("cape_mundial.csv")
        fila = pd.DataFrame({"cape": [d["cape"]], "percentil": [d["percentil"]], "mediana": [d["mediana"]], "meses": [d["meses"]]},
                            index=[d["fecha"]])
        h = pd.concat([h[~h.index.isin(fila.index)], fila]).sort_index() if len(h) else fila
        guardar_hist("cape_mundial.csv", h)
    return d


def ecy_mundial(cm, sh):
    """ECY mundial = 1/CAPE mundial menos el MISMO tipo real que usa Shiller para el ECY del S&P 500 en ese mes
    (tipo real = 1/CAPE del S&P 500 − ECY del S&P 500): así los dos ECY se pueden comparar. Si Shiller no tiene ese mes, sin dato."""
    if cm is None or sh is None or "ECY" not in sh:
        return None
    ss = sh.dropna(subset=["ECY", "CAPE"])
    mes = ss[(ss.index.year == cm["fecha"].year) & (ss.index.month == cm["fecha"].month)]
    if mes.empty:
        return None
    real = 100 / float(mes["CAPE"].iloc[-1]) - float(mes["ECY"].iloc[-1])
    cape_sp = ss["CAPE"][ss.index >= "1980-01-01"]
    cape_sp = cape_sp[cape_sp.index <= mes.index[-1]]
    v_sp = float(mes["CAPE"].iloc[-1])
    return {"ecy": 100 / cm["cape"] - real, "real": real, "ecy_sp": float(mes["ECY"].iloc[-1]), "cape_sp": v_sp,
            "pct_sp_1980": float((cape_sp <= v_sp).mean() * 100) if len(cape_sp) else None}


def texto_mundial(cm, em, largo=True):
    """«ECY mundial … (CAPE …, percentil … desde 1980 …)», siempre con su contexto."""
    if cm is None:
        return "mundo: sin dato (falta el CAPE mundial de Siblis Research: ver el detector de fallos)"
    sobre = (cm["cape"] / cm["mediana"] - 1) * 100
    ctx = (f"CAPE mundial {fmt(cm['cape'], 1)}, percentil {fmt(cm['percentil'], 0)} desde 1980 (más alto que el {fmt(cm['percentil'], 0)} % de "
           f"los {cm['meses']} cierres de mes), {fmt(abs(sobre), 0)} % {'por encima' if sobre >= 0 else 'por debajo'} de su mediana ({fmt(cm['mediana'], 1)})")
    if largo and cm.get("alto") and cm.get("bajo"):
        ctx += f"; máximo {fmt(cm['alto'][0], 1)} ({_mes_en(cm['alto'][1])}), mínimo {fmt(cm['bajo'][0], 1)} ({_mes_en(cm['bajo'][1])})"
    if em is not None and em.get("pct_sp_1980") is not None:
        ctx += f"; el CAPE del S&P 500 ese mes, {fmt(em['cape_sp'], 1)}, está en el percentil {fmt(em['pct_sp_1980'], 0)} desde 1980"
    cab = f"ECY mundial {fmt(em['ecy'], 2, ' %')}" if em is not None else "ECY mundial sin dato (Shiller no tiene aún ese mes)"
    return f"mundo, solo informativo (no mueve ninguna regla): {cab} ({ctx}; dato de {cm['fecha']:%m-%Y}, Siblis Research)"


# ===== TERCIO CAPITAL CLASE A (ES0174115040) EN LA VISTA EN BASE 100 (21-12-2026): solo para verlo junto a los motores; no es
# motor ni entra en ninguna regla. Fuente: Yahoo Finance (0P0001OR4G.F, valor liquidativo diario en euros, desde el 21-03-2022; el mismo
# servidor que el respaldo de precios). Comprobación: quefondos (VDOS) publica el último valor liquidativo con su fecha; si ese día está en
# Yahoo, tienen que coincidir (0,5 %). Segunda fuente: si Yahoo falla, el valor de quefondos se añade al histórico propio (datos/tercio_a.csv),
# siempre que no tenga más de 10 días. En la vista se pasa a dólares con el cambio del BCE, como los motores.
TERCIO_ISIN, TERCIO_YAHOO = "ES0174115040", "0P0001OR4G.F"
TERCIO_QUEFONDOS = "https://www.quefondos.com/es/fondos/ficha/index.html?isin=" + TERCIO_ISIN
TERCIO_INFO = {}


def _yahoo_todo(desde):
    """Historia completa de Yahoo Finance día a día. Con range=max da un dato por semana o por mes aunque se pidan días (21 y 22-12-2026:
    248 datos de Tercio en casi 5 años, y la serie se rechazaba); con las fechas de inicio y fin, no."""
    return {"period1": int(pd.Timestamp(desde).timestamp()), "period2": int((HOY_NY + pd.Timedelta(days=2)).timestamp()), "interval": "1d"}


def _tercio_yahoo(rango):
    r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{TERCIO_YAHOO}", params=_yahoo_todo("2022-03-01") if rango == "max" else {"range": rango, "interval": "1d"},
            intentos=2, cabeceras={"User-Agent": "Mozilla/5.0"}, timeout=(10, 60))
    res = r.json()["chart"]["result"][0]
    meta = res.get("meta") or {}
    if meta.get("currency") != "EUR" or "TERCIO CAPITAL A" not in str(meta.get("longName", "")).upper():
        raise RuntimeError(f"no es el fondo esperado ({meta.get('longName')}, {meta.get('currency')})")
    idx = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("Europe/Madrid").tz_localize(None).normalize()
    s = pd.Series(res["indicators"]["quote"][0]["close"], index=idx, dtype=float).dropna()
    s = s[~s.index.duplicated(keep="last")]
    return s[(s > 0) & (s.index <= HOY)]


def leer_quefondos(pagina):
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", pagina)))
    if TERCIO_ISIN not in t or "TERCIO CAPITAL A" not in t.upper():
        raise RuntimeError("no es la ficha del fondo esperado")
    m = re.search(r"Valor liquidativo:\s*([\d.]+,\d+)\s*EUR.{0,200}?Fecha:\s*(\d{2}/\d{2}/\d{4})", t)
    if not m:
        raise RuntimeError("formato no reconocido (valor liquidativo)")
    return pd.Timestamp(dt.datetime.strptime(m.group(2), "%d/%m/%Y")), float(m.group(1).replace(".", "").replace(",", "."))


def descargar_tercio():
    h = leer_hist("tercio_a.csv")
    viejo = h["vl"].dropna() if "vl" in h else pd.Series(dtype=float)
    f_viejo = h["fuente"].reindex(viejo.index) if "fuente" in h else pd.Series("", index=viejo.index)
    completo = bool(len(viejo)) and viejo.index[0] <= pd.Timestamp("2022-04-30") and (HOY - viejo.index[-1]).days < 60
    qf = None
    try:
        if PRUEBA_SIN and "tercio_quefondos" in PRUEBA_SIN:
            raise RuntimeError("PRUEBA: fuente anulada a propósito")
        qf = leer_quefondos(get(TERCIO_QUEFONDOS, cabeceras={"User-Agent": "Mozilla/5.0"}).text)
    except Exception as ex:  # noqa
        TERCIO_INFO["aviso_qf"] = str(ex)[:90]
    fallo = ""
    try:
        if PRUEBA_SIN and "tercio_yahoo" in PRUEBA_SIN:
            raise RuntimeError("PRUEBA: fuente anulada a propósito")
        nuevo = _tercio_yahoo("3mo" if completo else "max")
        if len(nuevo) < (5 if completo else 600):
            raise RuntimeError(f"pocos datos ({len(nuevo)} días)")
        if (HOY - nuevo.index[-1]).days > 10:
            raise RuntimeError(f"su último dato es del {nuevo.index[-1]:%d-%m-%Y}: desfasado")
        com = viejo.index.intersection(nuevo.index)
        if len(com) >= 3 and float((nuevo[com] / viejo[com] - 1).abs().max()) > 0.01:
            raise RuntimeError("no cuadra con el histórico guardado (más del 1 % de diferencia)")
        if qf is not None and qf[0] in nuevo.index and abs(nuevo[qf[0]] / qf[1] - 1) > 0.005:
            raise RuntimeError(f"no cuadra con quefondos el {qf[0]:%d-%m-%Y} ({nuevo[qf[0]]:.4f} frente a {qf[1]:.4f})")
        fuente, corto = f"Yahoo Finance ({TERCIO_YAHOO})", "Yahoo"
        TERCIO_INFO["comprobado"] = (f"coincide con quefondos el {qf[0]:%d-%m-%Y}" if qf is not None and qf[0] in nuevo.index
                                     else "sin comprobar hoy con quefondos")
    except Exception as ex:  # noqa
        fallo = str(ex)[:120]
        if qf is None or not completo or (HOY - qf[0]).days > 10:
            raise RuntimeError(f"Yahoo: {fallo}; quefondos: {TERCIO_INFO.get('aviso_qf', 'sin dato al día o sin histórico')}")
        if abs(qf[1] / float(viejo.iloc[-1]) - 1) > 0.15:
            raise RuntimeError(f"Yahoo: {fallo}; quefondos: {qf[1]:.4f} no cuadra con el último guardado ({float(viejo.iloc[-1]):.4f})")
        nuevo = pd.Series([qf[1]], index=[qf[0]])
        fuente, corto = "quefondos (VDOS), último valor liquidativo", "quefondos"
        AVISOS.append(("Tercio Capital A (valor liquidativo)", f"no se pudo descargar de Yahoo ({fallo[:90]}); se usa la segunda fuente: "
                       f"quefondos, valor del {qf[0]:%d-%m-%Y}", "segunda"))
    s = pd.concat([viejo[~viejo.index.isin(nuevo.index)], nuevo]).sort_index()
    f_ = pd.concat([f_viejo[~f_viejo.index.isin(nuevo.index)], pd.Series(corto, index=nuevo.index)]).sort_index()
    if not PRUEBA_SIN:
        guardar_hist("tercio_a.csv", pd.DataFrame({"vl": s.round(6), "fuente": f_}))
    TERCIO_INFO.update(fuente=fuente, fallo=fallo)
    return s


def dxy_regla(s):
    """Estado de la regla del dólar con los cierres de mes ya terminados (como en la comprobación) y el dato del último día."""
    if s is None or len(s) < 300:
        return None
    m = s.resample("ME").last().dropna()
    m = m[m.index <= HOY_NY]
    m = m[m.index < pd.Timestamp(HOY_NY.year, HOY_NY.month, 1)]          # solo meses terminados
    media = m.rolling(120, min_periods=120).mean()
    dist = (m / media - 1).dropna()
    if not len(dist):
        return None
    est, desde_est, cambios = None, None, []
    for t, x in dist.items():
        if est is None:
            est, desde_est = ("caro" if x > 0 else "barato"), t
        elif est == "barato" and x >= DXY_COLCHON:
            est, desde_est = "caro", t
            cambios.append((t, est))
        elif est == "caro" and x <= -DXY_COLCHON:
            est, desde_est = "barato", t
            cambios.append((t, est))
    ult = dist.index[-1]
    return {"estado": est, "desde": desde_est, "cambios": cambios, "mes": ult, "cierre_mes": float(m[ult]), "media": float(media[ult]),
            "dist": float(dist.iloc[-1]), "hoy": float(s.iloc[-1]), "fecha_hoy": s.index[-1], "dist_hoy": float(s.iloc[-1] / media[ult] - 1),
            "umbral_caro": float(media[ult] * (1 + DXY_COLCHON)), "umbral_barato": float(media[ult] * (1 - DXY_COLCHON))}


def svg_curvas(series, xs_etq, unidad="", ref=None, ancho=720, alto=250):
    """Varias curvas de futuros en un mismo gráfico. series: [(nombre, color, [(x, y)], discontinua)];
    xs_etq: [(x, etiqueta)] para el eje horizontal."""
    todas = [p for _, _, pts, _ in series for p in pts]
    if len(todas) < 2:
        return ""
    ml, mr, mt, mb = 46, 28, 26, 30
    xs = [x for x, _ in todas] + [x for x, _ in xs_etq]
    ys = [y for _, y in todas] + ([ref] if ref is not None else [])
    x0, x1 = min(xs), max(xs)
    lo, hi = min(ys), max(ys)
    pad = (hi - lo) * 0.08 or max(abs(hi) * 0.02, 0.1)
    lo, hi = lo - pad, hi + pad
    x1 = x1 if x1 > x0 else x0 + 1

    def X(x):
        return ml + (x - x0) / (x1 - x0) * (ancho - ml - mr)

    def Y(v):
        return mt + (hi - v) / (hi - lo) * (alto - mt - mb)
    o = [f'<svg viewBox="0 0 {ancho} {alto}" class="grafico historico" role="img">']
    rango = hi - lo
    paso = next(p for p in (0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000) if rango / p <= 6)
    v = math.ceil(lo / paso) * paso
    while v <= hi:
        o.append(f'<line x1="{ml}" x2="{ancho - mr}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#d5dde7"/>'
                 f'<text x="{ml - 6}" y="{Y(v) + 3.5:.1f}" text-anchor="end" class="ytk">{fmt(v, 2 if paso < 1 else 0)}{e(unidad)}</text>')
        v += paso
    if ref is not None:
        o.append(f'<line x1="{ml}" x2="{ancho - mr}" y1="{Y(ref):.1f}" y2="{Y(ref):.1f}" stroke="#1b2a3a" stroke-dasharray="6 4" stroke-width="1.2"/>')
    salto = max(1, math.ceil(len(xs_etq) / 12))
    for k, (x, t) in enumerate(xs_etq):
        if k % salto:
            continue
        o.append(f'<line x1="{X(x):.1f}" x2="{X(x):.1f}" y1="{alto - mb}" y2="{alto - mb + 4}" stroke="#7d8a9c"/>'
                 f'<text x="{X(x):.1f}" y="{alto - mb + 16}" text-anchor="middle" class="fdt">{e(t)}</text>')
    xl = ml + 4
    for nombre, color, pts, disc in series:
        if len(pts) < 2:
            continue
        pp = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in pts)
        raya = ' stroke-dasharray="5 4"' if disc else ""
        o.append(f'<polyline points="{pp}" fill="none" stroke="{color}" stroke-width="{1.4 if disc else 2}"{raya}/>')
        o.extend(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{2.2 if disc else 3}" fill="{color}"/>' for x, y in pts)
        o.append(f'<line x1="{xl}" x2="{xl + 18}" y1="12" y2="12" stroke="{color}" stroke-width="2"{raya}/>'
                 f'<text x="{xl + 22}" y="15.5" class="etq2" fill="{color}">{e(nombre)}</text>')
        xl += 30 + 6.2 * len(nombre)
    o.append('</svg>')
    return "".join(o)


def cboe_cotizacion(nombre):
    """Cotización retrasada (15 min) de un índice de Cboe: (fecha en Nueva York, valor). Para el cierre del día
    cuando el histórico de Cboe aún no lo ha publicado."""
    d = get(f"https://cdn-api.cboe.com/api/global/delayed_quotes/quotes/_{nombre}.json", intentos=1, timeout=(10, 30),
            cabeceras={"Referer": f"https://www.cboe.com/delayed_quotes/{nombre.lower()}", "Origin": "https://www.cboe.com",
                       "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}).json()
    x = d["data"]
    v = None
    for clave in ("current_price", "close", "last_trade_price"):
        try:
            if x.get(clave) and float(x[clave]) > 0:
                v = float(x[clave])
                break
        except Exception:  # noqa
            pass
    hora = x.get("last_trade_time") or d.get("timestamp")
    if v is None or not hora:
        raise RuntimeError("cotización sin precio o sin hora")
    f = pd.Timestamp(hora)
    f = (f.tz_convert("America/New_York").tz_localize(None) if f.tzinfo else f).normalize()
    return f, v


# ----------------------------------------------------------------------------
# CÁLCULOS DEL DIAGNOSTICADOR
# ----------------------------------------------------------------------------

NOMBRE_FASE = {"GIRO": "GIRO A LA BAJA", "REZAGADO": "BAJISTA FRENTE A LA LIQUIDEZ"}


def nombre_fase(f):
    """Nombre visible de una fase (internamente se conservan las claves de las reglas)."""
    return NOMBRE_FASE.get(f, f)


# Etiqueta literal de la liquidez neta: nivel frente a su mediana histórica (percentil ≥ 50) y cambio en 13 semanas
def sg_mm(x):
    """Miles de millones de $ con signo."""
    return ("+" if x >= 0 else "−") + fmt(abs(x), 0) + " mil M$"


FASE_LIQ_TXT = {"ACELERACIÓN": "ALTA Y SUBIENDO", "MADUREZ": "ALTA, SUBIENDO CADA VEZ MENOS", "GIRO": "ALTA Y BAJANDO",
                "ARRANQUE": "BAJA Y SUBIENDO", "REZAGADO": "BAJA Y BAJANDO", "SUELO": "BAJA, BAJANDO CADA VEZ MENOS"}


def nombre_fase_macro(f):
    """En las variables macro no hay liquidez de referencia: nivel e impulso bajos = tendencia bajista."""
    return "TENDENCIA BAJISTA" if f == "REZAGADO" else nombre_fase(f)




def fase_macro(nivel_pct, impulso, frenando3):
    if nivel_pct >= 50 and impulso > 0:
        return "MADUREZ" if (nivel_pct > 80 and frenando3) else "ACELERACIÓN"
    if nivel_pct >= 50:
        return "GIRO"
    if impulso > 0:
        return "ARRANQUE"
    return "SUELO" if (nivel_pct < 20 and frenando3) else "REZAGADO"


def variable_macro(nombre, s, frecuencia, periodos, modo="dif"):
    """s: serie ya en su frecuencia (semanal o mensual)."""
    s = s.dropna()
    if len(s) < periodos + 10:
        return None
    sg = s.resample("MS").last() if frecuencia == "m" else s     # mensual: comparar por fechas (un mes sin dato no desplaza el cambio)
    imp = (sg / sg.shift(periodos) - 1) * 100 if modo == "pct" else sg - sg.shift(periodos)
    imp = imp.dropna()
    frenando3 = bool((imp.abs().diff().iloc[-3:] < 0).all())
    acelera3 = bool((imp.abs().diff().iloc[-3:] > 0).all())
    niv = pct(s)
    ultimo = imp.iloc[-1]
    fase = fase_macro(niv, ultimo, frenando3)
    desde = s.index[-1] - pd.Timedelta(weeks=24)
    ventana = imp[imp.index >= desde].index
    rastro_x = [pct(s, s.loc[d]) for d in ventana]
    rastro_y = [pct(imp, imp.loc[d]) for d in ventana]
    return {"nombre": nombre, "valor": s.iloc[-1], "fecha": s.index[-1], "nivel": niv,
            "impulso": ultimo, "fase": fase, "frecuencia": frecuencia,
            "rx": rastro_x, "ry": rastro_y, "modo": modo, "periodos": periodos,
            "fechas": list(ventana), "vals": [float(s.loc[d]) for d in ventana],
            "frenando3": frenando3, "acelera3": acelera3, "nivel_imp": pct(imp),
            "desde": s.index[0].year, "desde_imp": imp.index[0].year}


V_MEMORIA = 13


def puerta_comun(baa_w, ratio_vix_w):
    """Condiciones comunes a todos los índices: crédito, VIX y veto."""
    res = {"credito": None, "vix": None, "veto": False, "baa_13s": None, "ratio_vix": None}
    V = V_MEMORIA
    if baa_w is not None and len(baa_w) > 120:
        b = baa_w.values
        sma4 = baa_w.rolling(4).mean().values
        sma13 = baa_w.rolling(13).mean().values
        n = len(b)
        hits = []
        for k in range(n - V, n):
            ini = max(0, k - 25)
            j = ini + int(np.argmax(b[ini:k + 1]))
            M = b[j]
            previo = b[max(0, j - 52):j]
            if len(previo) == 0:
                hits.append(False)
                continue
            hits.append(bool(M >= 1.4 * previo.min() and b[k] <= 0.85 * M and sma4[k] < sma13[k]))
        res["credito"] = any(hits)
        cond = (baa_w / baa_w.shift(13) - 1 >= 0.30) & ((baa_w - baa_w.shift(4)) > (baa_w.shift(4) - baa_w.shift(8)))
        res["veto"] = bool(cond.iloc[-4:].any())
        res["baa_13s"] = (baa_w.iloc[-1] / baa_w.iloc[-14] - 1) * 100
    if ratio_vix_w is not None and len(ratio_vix_w) > 40:
        r = ratio_vix_w.values
        n = len(r)
        hits = []
        for k in range(n - V, n):
            if k < 15:
                continue
            hits.append(bool(r[k - 1] < 0.95 and r[k] < 0.95 and (r[max(0, k - 14):k - 1] > 1).any()))
        res["vix"] = any(hits)
        res["ratio_vix"] = float(r[-1])
    return res


def puerta_indice(px_w, comun):
    """Puntos de la entrada para un índice: su media de 200 semanas y su RSI + condiciones comunes."""
    res = {"ma200": None, "rsi": None, "dist": None, "caida": None, "rsi_v": None, "puntos": 0, "tramo": 0}
    V = V_MEMORIA
    if px_w is not None and len(px_w) > 210:
        ma = px_w.rolling(200).mean()
        res["ma200"] = bool((px_w <= 1.05 * ma).iloc[-V:].any())
        res["dist"] = (px_w.iloc[-1] / ma.iloc[-1] - 1) * 100
        res["caida"] = (1 - ma.iloc[-1] / px_w.iloc[-1]) * 100
    if px_w is not None and len(px_w) > 30:
        rr = rsi(px_w)
        res["rsi"] = bool((rr.iloc[-V:] < 30).any())
        res["rsi_v"] = float(rr.iloc[-1])
    pts = 2 * bool(res["ma200"]) + 2 * bool(comun["credito"]) + bool(comun["vix"]) + bool(res["rsi"])
    res["puntos"] = int(pts)
    tramo = 3 if pts >= 6 else 2 if pts >= 4 else 1 if pts >= 2 else 0
    res["tramo"] = tramo        # veto por crédito retirado (06-12-2026): comprobación no concluyente
    return res




# ----------------------------------------------------------------------------
# CALENDARIO
# ----------------------------------------------------------------------------

def tercer_viernes(anio, mes):
    d = dt.date(anio, mes, 1)
    primero = d + dt.timedelta(days=(4 - d.weekday()) % 7)
    return primero + dt.timedelta(days=14)


def ultimo_viernes(anio, mes):
    d = dt.date(anio + (mes // 12), mes % 12 + 1, 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - 4) % 7)


def segundo_viernes(anio, mes):
    d = dt.date(anio, mes, 1)
    return d + dt.timedelta(days=(4 - d.weekday()) % 7 + 7)


def ultimo_habil(anio, mes):
    d = dt.date(anio + (mes // 12), mes % 12 + 1, 1) - dt.timedelta(days=1)
    while d.weekday() > 4:
        d -= dt.timedelta(days=1)
    return d


def texto_blackout(bk, corto=False):
    """Texto claro del blackout de recompras: parte del S&P 500 en blackout hoy y periodo con mayoría en blackout."""
    hoy_ = min(bk["curva"])
    sube = [d for d, x in bk["cruces"] if x == "sube"]
    baja = [d for d, x in bk["cruces"] if x == "baja"]
    if bk["hoy_pct"] >= 50:
        periodo = f"mayoría en blackout hasta el {baja[0]:%d-%m-%Y}" if baja else "mayoría en blackout los próximos 120 días"
    elif sube:
        fin_ = [d for d in baja if d > sube[0]]
        periodo = f"mayoría en blackout del {sube[0]:%d-%m-%Y} al {fin_[0]:%d-%m-%Y}" if fin_ else f"mayoría en blackout desde el {sube[0]:%d-%m-%Y}"
    else:
        periodo = "sin mayoría en blackout los próximos 120 días"
    if corto:
        return f"del S&P 500 hoy (por capitalización) · {periodo}"
    return (f"Hoy ({hoy_:%d-%m-%Y}) está en blackout el {fmt(bk['hoy_pct'], 0, ' %')} del S&P 500 por capitalización; {periodo}. "
            f"Cálculo con {bk['empresas']} de {bk['en_lista']} empresas: fecha de resultados de cada una (próximas 3 semanas, calendario de Nasdaq; "
            "después, la del mismo trimestre del año anterior), en blackout desde 35 días antes hasta 2 días después.")


def calendario(dias=120):
    hoy = HOY.date()
    fin = hoy + dt.timedelta(days=dias)
    ev = []
    for anio in range(hoy.year, fin.year + 1):
        for mes in range(1, 13):
            tv = tercer_viernes(anio, mes)
            if mes in (3, 6, 9, 12):
                ev.append((tv, "Vencimiento trimestral de opciones y futuros + rebalanceo del S&P 500", "Opciones"))
            else:
                ev.append((tv, "Vencimiento mensual de opciones", "Opciones"))
            sig = (anio + (mes // 12), mes % 12 + 1)
            vix = tercer_viernes(*sig) - dt.timedelta(days=30)
            ev.append((vix, "Vencimiento del VIX", "Opciones"))
            fm = ultimo_habil(anio, mes)
            if mes == 12:
                ev.append((fm, "Cierre de año (cierre de libros)", "Cierres"))
            elif mes in (3, 6, 9):
                ev.append((fm, "Cierre de trimestre (cierre de libros, rebalanceo de fondos de pensiones)", "Cierres"))
        ev.append((ultimo_viernes(anio, 6), "Reconstitución Russell (junio), efectiva al cierre", "Índices"))
        ev.append((segundo_viernes(anio, 12), "Reconstitución Russell (diciembre), efectiva al cierre", "Índices"))
        ev.append((ultimo_habil(anio, 4), "Russell: día de referencia (junio)", "Índices"))
        ev.append((ultimo_habil(anio, 10), "Russell: día de referencia (diciembre)", "Índices"))
        ev.append((dt.date(anio, 3, 31), "Fin del año fiscal en Japón", "Fiscal"))
        ev.append((dt.date(anio, 4, 15), "Día de impuestos en EE. UU.", "Fiscal"))
        ev.append((dt.date(anio, 10, 31), "Fin del ejercicio fiscal de muchos fondos estadounidenses", "Fiscal"))
        ev.append((dt.date(anio, 12, 1), "Empieza la ventana de ventas por pérdidas fiscales", "Fiscal"))
    for a, b in FOMC:
        ev.append((dt.date.fromisoformat(b), (f"Reunión de la Fed (FOMC) sobre estrategia, sin decisión de tipos; empieza el {a[8:]}-{a[5:7]}"
                                               if b in FOMC_SIN_DECISION else
                                               f"Reunión de la Fed (FOMC): decisión; empieza el {a[8:]}-{a[5:7]}"), "Fed"))
    for f in IPC_EEUU:
        ev.append((dt.date.fromisoformat(f), "IPC EE. UU.", "Datos"))
    # Blackout de recompras estimado empresa por empresa (recompras.py, petición del autor, 13-12-2026)
    bk = seguro("Blackout de recompras (Nasdaq)", recompras.calcular, hoy, AVISOS)
    if bk:
        for d, sentido in bk["cruces"]:
            ev.append((d, "Más de la mitad del S&P 500 entra en blackout de recompras (estimado por empresa)" if sentido == "sube"
                       else "Menos de la mitad del S&P 500 sigue en blackout: vuelven las recompras (estimado por empresa)", "Recompras"))
    ev = sorted({(d, t, c) for d, t, c in ev if hoy <= d <= fin})
    return ev, bk


def estacionalidad(sh, spy_diario):
    out = {}
    if sh is not None:
        p = sh["P"].dropna()
        ret = p.pct_change().dropna() * 100
        tabla = pd.DataFrame({"r": ret.values, "mes": ret.index.month})
        g = tabla.groupby("mes")["r"]
        out["meses"] = pd.DataFrame({"media": g.mean(), "mediana": g.median(),
                                     "positivos": g.apply(lambda x: (x > 0).mean() * 100)})
        anual = p.resample("YS").last().pct_change().dropna() * 100
        anual = anual[anual.index.year < HOY.year]
        ciclo = pd.DataFrame({"r": anual.values, "c": anual.index.year % 4})
        nombres = {0: "Año electoral", 1: "Año 1 tras elecciones", 2: "Año de medio mandato", 3: "Año preelectoral"}
        gc = ciclo.groupby("c")["r"]
        out["ciclo"] = [(nombres[k], gc.mean()[k], gc.median()[k], (ciclo[ciclo.c == k].r > 0).mean() * 100)
                        for k in (1, 2, 3, 0)]
        out["anio_actual"] = nombres[HOY.year % 4]
        out["desde"] = p.index[0].year
    if spy_diario is not None and len(spy_diario) > 500:
        r = spy_diario.pct_change().dropna() * 100
        df = pd.DataFrame({"r": r})
        df["ym"] = df.index.to_period("M")
        df["n"] = df.groupby("ym").cumcount()
        df["m"] = df.groupby("ym")["r"].transform("count") - df["n"]
        cambio = (df["m"] <= 1) | (df["n"] <= 2)
        out["cambio_mes"] = (df[cambio]["r"].mean(), df[~cambio]["r"].mean(), spy_diario.index[0].year)
    return out


# ----------------------------------------------------------------------------
# GRÁFICOS SVG
# ----------------------------------------------------------------------------

def svg_linea(serie, alto=120, ancho=680, color="#2f6fdb", ref=None):
    s = serie.dropna()
    if len(s) < 2:
        return ""
    v = s.values
    lo, hi = float(np.min(v)), float(np.max(v))
    if ref is not None:
        lo, hi = min(lo, ref), max(hi, ref)
    if hi == lo:
        hi = lo + 1
    m = 6
    pts = " ".join(f"{m + i / (len(v) - 1) * (ancho - 2 * m):.1f},{alto - m - (x - lo) / (hi - lo) * (alto - 2 * m):.1f}"
                   for i, x in enumerate(v))
    out = [f'<svg viewBox="0 0 {ancho} {alto}" class="mini">']
    if ref is not None:
        yr = alto - m - (ref - lo) / (hi - lo) * (alto - 2 * m)
        out.append(f'<line x1="0" x2="{ancho}" y1="{yr:.1f}" y2="{yr:.1f}" stroke="#bbb" stroke-dasharray="4 4"/>')
    out.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.8"/></svg>')
    return "".join(out)




def svg_medidor(valor, vmin, vmax, tramos, marcas=(), fmt_marca=lambda x: f"{x:g}".replace(".", ","), izq="", der=""):
    """Semicírculo con tramos de color proporcionales a la escala real y aguja.
    tramos: lista de (hasta, color) en orden creciente; marcas: valores frontera que se rotulan."""
    import math
    cx, cy, r, g = 90, 84, 66, 14

    def ang(x):
        x = max(vmin, min(vmax, float(x)))
        return 180 - 180 * (x - vmin) / (vmax - vmin)

    def punto(a, rad):
        a = math.radians(a)
        return cx + rad * math.cos(a), cy - rad * math.sin(a)
    partes = ['<svg class="medidor-svg" viewBox="0 -8 180 112" role="img">']
    desde = vmin
    for hasta, col in tramos:
        a1, a2 = ang(desde), ang(hasta)
        if a1 - a2 > 0.1:
            x1, y1 = punto(a1, r)
            x2, y2 = punto(a2, r)
            grande = 1 if a1 - a2 > 180 else 0
            partes.append(f'<path d="M{x1:.1f},{y1:.1f} A{r},{r} 0 {grande} 1 {x2:.1f},{y2:.1f}" stroke="{col}" stroke-width="{g}" fill="none"/>')
        desde = hasta
    for m in marcas:
        a = ang(m)
        x1, y1 = punto(a, r - g / 2 - 1)
        x2, y2 = punto(a, r + g / 2 + 1)
        xt, yt = punto(a, r + g / 2 + 8)
        partes.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#fff" stroke-width="2"/>')
        partes.append(f'<text x="{xt:.1f}" y="{yt + 3:.1f}" font-size="8.5" fill="#5b6776" text-anchor="middle">{e(fmt_marca(m))}</text>')
    if valor is not None:
        xt, yt = punto(ang(valor), r - 4)
        partes.append(f'<line x1="{cx}" y1="{cy}" x2="{xt:.1f}" y2="{yt:.1f}" stroke="#1d2733" stroke-width="3" stroke-linecap="round"/>')
        partes.append(f'<circle cx="{cx}" cy="{cy}" r="5" fill="#1d2733"/>')
    if izq:
        partes.append(f'<text x="14" y="101" font-size="8.5" fill="#5b6776">{e(izq)}</text>')
    if der:
        partes.append(f'<text x="166" y="101" font-size="8.5" fill="#5b6776" text-anchor="end">{e(der)}</text>')
    partes.append('</svg>')
    return "".join(partes)


def svg_historico(serie, media, txt_media, unidad="", ancho=720, alto=260, color="#8a4b2d"):
    """Gráfica con ejes (años y valores), línea de la media y último dato marcado."""
    s = serie.dropna()
    if len(s) < 10:
        return ""
    ml, mr, mt, mb = 46, 92, 12, 26
    lo, hi = float(min(s.min(), media)), float(max(s.max(), media))
    pad = (hi - lo) * 0.06 or 0.1
    lo, hi = lo - pad, hi + pad
    t0, t1 = s.index[0].value, s.index[-1].value

    def X(d):
        return ml + (d.value - t0) / (t1 - t0) * (ancho - ml - mr)

    def Y(v):
        return mt + (hi - v) / (hi - lo) * (alto - mt - mb)
    o = [f'<svg viewBox="0 0 {ancho} {alto}" class="grafico historico" role="img">']
    rango = hi - lo
    paso = next(p for p in (0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 20, 50, 100) if rango / p <= 6)
    v = math.ceil(lo / paso) * paso
    while v <= hi:
        o.append(f'<line x1="{ml}" x2="{ancho - mr}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#d5dde7"/>'
                 f'<text x="{ml - 6}" y="{Y(v) + 3.5:.1f}" text-anchor="end" class="ytk">{fmt(v, 2 if paso < 1 else 0)}</text>')
        v += paso
    anios = sorted({d.year for d in s.index})
    salto = 1 if len(anios) <= 10 else 2 if len(anios) <= 20 else 5
    for a in anios:
        d = pd.Timestamp(f"{a}-01-01")
        if d < s.index[0] or a % salto:
            continue
        o.append(f'<line x1="{X(d):.1f}" x2="{X(d):.1f}" y1="{alto - mb}" y2="{alto - mb + 4}" stroke="#7d8a9c"/>'
                 f'<text x="{X(d):.1f}" y="{alto - mb + 16}" text-anchor="middle" class="fdt">{a}</text>')
    pts = " ".join(f"{X(d):.1f},{Y(x):.1f}" for d, x in s.items())
    o.append(f'<line x1="{ml}" x2="{ancho - mr}" y1="{Y(media):.1f}" y2="{Y(media):.1f}" stroke="#1b2a3a" stroke-dasharray="6 4" stroke-width="1.4"/>')
    o.append(f'<text x="{ancho - mr + 6}" y="{Y(media) + 3.5:.1f}" class="etq2" fill="#1b2a3a">{e(txt_media)}</text>')
    o.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.6"/>')
    xu, yu = X(s.index[-1]), Y(s.iloc[-1])
    o.append(f'<circle cx="{xu:.1f}" cy="{yu:.1f}" r="4" fill="{color}"/>'
             f'<text x="{xu + 6:.1f}" y="{yu - 6:.1f}" class="etq2" fill="{color}">{fmt(s.iloc[-1], 2)}{e(unidad)}</text>')
    o.append('</svg>')
    return "".join(o)


# ----------------------------------------------------------------------------
# EXPLICACIONES DE LOS MAPAS (texto al pulsar sobre un vector)
# ----------------------------------------------------------------------------


# (cuadrante actual, ¿impulso subiendo en 4 semanas?) -> (tendencia, resumen en lenguaje llano)



# Qué suele significar para el mercado que cada motor vaya mejor (fuerte) o peor (débil) que la liquidez.


def _con_signo(x, dec=1, suf=" %"):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "—"
    return ("+" if x >= 0 else "−") + fmt(abs(x), dec, suf)




# ----------------------------------------------------------------------------
# RÉGIMEN MACRO (crecimiento × inflación) y lectura de cada variable
# ----------------------------------------------------------------------------





# ----------------------------------------------------------------------------
# PROGRAMA PRINCIPAL
# ----------------------------------------------------------------------------

def main():
    os.makedirs(CARPETA_WEB, exist_ok=True)
    if os.path.exists(os.path.join(CARPETA_WEB, ".nojekyll")):      # con él, docs/_config.yml no funcionaría y los .txt y .json saldrían en buscadores
        os.remove(os.path.join(CARPETA_WEB, ".nojekyll"))

    # --- Descargas
    precios = {}
    # Orden por importancia: la referencia y los índices de las condiciones primero
    primero = [REFERENCIA, "SPY", "URTH", "IEMG", "RSP", "QQQ", "VGK", "ACWI"]
    orden = primero + [t for t in [m for m, _ in MOTORES] + OTROS_TIINGO if t not in primero]
    copia = copia_precios_leer()
    TIINGO_MOTIVO = []   # primer motivo del fallo de Tiingo, para explicarlo igual en todos los precios
    disponibles = TIINGO_LIMITE_HORA - tiingo_usadas_ultima_hora() - 1   # 1 de margen
    FUENTE_P = {}        # ticker -> de dónde ha salido hoy su precio (para no atribuirlo a otra fuente)
    PEND_COPIA = []      # precios que solo tienen copia guardada: se usan solo si no se han quedado atrás
    for t in orden:
        s = None
        if t in MSCI_MOTORES:
            s = seguro(f"Precio {t} (MSCI)", msci_semanal, t)
            if s is not None:
                copia[t] = (s, BRUTO.get(t, s))
                FUENTE_P[t] = "MSCI"
        elif disponibles >= 2:          # siempre queda 1 para los precios de la semana en curso
            disponibles -= 1
            frec = "daily" if t in DIARIOS_TIINGO else "weekly"
            if t in copia and (HOY - copia[t][0].index[-1]).days < 120:
                s = seguro(f"Precio {t}", tiingo_reciente, t, frec, copia[t])     # solo lo reciente (ahorra datos del mes)
            else:
                s = seguro(f"Precio {t}", tiingo, t, frec)                         # sin copia: toda la historia
            if s is not None:
                copia[t] = (s, BRUTO.get(t, s))
                FUENTE_P[t] = "Tiingo"
            time.sleep(0.5)
        if s is None and t in copia and t not in MSCI_MOTORES:                     # respaldo: Yahoo Finance
            frec = "daily" if t in DIARIOS_TIINGO else "weekly"
            fallo_t = next((m for n_, m in ERRORES if n_ == f"Precio {t}"), "")
            if "no responde hoy" in fallo_t and TIINGO_MOTIVO:
                fallo_t = TIINGO_MOTIVO[0]
            elif fallo_t and not TIINGO_MOTIVO:
                TIINGO_MOTIVO.append(fallo_t)
            fallo_t = fallo_t or "límite horario de Tiingo"
            s = seguro(f"Precio {t} (Yahoo, respaldo)", yahoo_reciente, t, frec, copia[t])
            if s is not None:
                ERRORES[:] = [(n_, m) for n_, m in ERRORES if n_ != f"Precio {t}"]
                AVISOS.append((f"Precio {t}", f"Tiingo sin servicio ({fallo_t[:70]}); precio de Yahoo Finance enlazado con la copia guardada, "
                                              f"último dato del {s.index[-1]:%d-%m-%Y}"))
                copia[t] = (s, BRUTO.get(t, s))
                FUENTE_P[t] = "Yahoo Finance"
        if s is None and t in copia:
            PEND_COPIA.append(t)            # se decide al final: solo si la copia no se ha quedado atrás (ver abajo)
            continue
        if s is not None:
            precios[t] = s
            registrar(f"Precio {t}", s[s.index <= HOY])
    # Copias de precios: solo si llegan hasta el último cierre que tienen los precios descargados hoy de la misma frecuencia
    # (si no, el dato estaría desfasado y no se usa: ese precio queda como falta)
    for t in PEND_COPIA:
        s, bruto = copia[t]
        frec_t = "daily" if t in DIARIOS_TIINGO else "weekly"
        frescos = [precios[x].index[-1] for x in precios if FUENTE_P.get(x) not in (None, "copia guardada")
                   and ("daily" if x in DIARIOS_TIINGO else "weekly") == frec_t and len(precios[x])]
        ref_f = max(frescos) if frescos else None
        if ref_f is None or s.index[-1] < ref_f:
            AVISOS.append((f"Precio {t}", (f"no se pudo descargar hoy y su copia guardada se queda en el {s.index[-1]:%d-%m-%Y} "
                                           f"(los descargados hoy llegan al {ref_f:%d-%m-%Y})" if ref_f is not None else
                                           f"no se pudo descargar hoy y no hay precios de hoy con los que comprobar su copia guardada "
                                           f"(último dato del {s.index[-1]:%d-%m-%Y})") + ": no se usa", "SIN DATO"))
            continue
        if True:
            BRUTO[t] = bruto
            if t in MSCI_MOTORES:
                motivo = "MSCI: " + (next((m for n_, m in ERRORES if n_ == f"Precio {t} (MSCI)"), "") or "descarga fallida")[:70]
            else:
                f_ti = next((m for n_, m in ERRORES if n_ == f"Precio {t}"), "") or ("límite horario de Tiingo" if disponibles < 2 else "descarga fallida")
                f_ya = next((m for n_, m in ERRORES if n_ == f"Precio {t} (Yahoo, respaldo)"), "")
                motivo = f"Tiingo: {f_ti[:60]}" + (f"; Yahoo Finance: {f_ya[:60]}" if f_ya else "")
            AVISOS.append((f"Precio {t}", f"{motivo}; copia guardada con último dato del {s.index[-1]:%d-%m-%Y}, el mismo que los "
                                          f"descargados hoy", "copia"))
            FUENTE_P[t] = "copia guardada"
            precios[t] = s
            registrar(f"Precio {t}", s[s.index <= HOY])
    copia_precios_guardar({t: v for t, v in copia.items() if t in orden})
    fr = {}
    for sid in FRED_SERIES:
        s = seguro(FRED_SERIES[sid], fred, sid)
        if s is not None:
            fr[sid] = s = al_archivo(sid, FRED_SERIES[sid], s)
            registrar(FRED_SERIES[sid], s)
    FR_HOY.update(fr)
    # Lo que decide se descarga PRIMERO (22-12-2026): los flujos de la Fed (29 puntos) iban los últimos y se quedaban sin tiempo los días en
    # que otra fuente tardaba mucho (16 y 21-12-2026: BCE y Nasdaq, unos 5 minutos cada una).
    z1_hoy = {}
    for k in ("BOGZ1FA653064100Q", "BOGZ1FA563064100Q", "BOGZ1LM653064100Q", "BOGZ1LM563064100Q"):
        z1_hoy[k] = seguro(f"Fed Z.1 {k}", fred, k)
        if z1_hoy[k] is not None:
            z1_hoy[k] = al_archivo(k, f"Fed Z.1 {k}", z1_hoy[k])
    cb = {}
    for n in CBOE_INDICES:
        s = seguro(f"Cboe {n}", cboe_indice, n)
        if s is not None:
            if SESION_CERRADA and s.index[-1] < HOY_NY:
                try:
                    f_c, v_c = cboe_cotizacion(n)
                    if f_c == HOY_NY:
                        s = pd.concat([s, pd.Series([v_c], index=[f_c])])
                except Exception as ex:  # noqa
                    AVISOS.append((f"Cboe {n} de hoy", f"cotización del cierre no disponible ({str(ex)[:60]}); se usa el último cierre publicado",
                                   "Se usa el ÚLTIMO CIERRE PUBLICADO (sin el de hoy)"))
            cb[n] = s = al_archivo(n, f"Cboe {n}", s) if n in ("VIX", "VIX3M") else s
            registrar(f"Cboe {n}", s)
    sh = seguro("CAPE / ECY (Shiller)", shiller)
    if sh is not None:
        if "CAPE / ECY (Shiller)" not in SEGUNDAS_USADAS and not PRUEBA_SIN:      # base del cálculo propio si Shiller dejara de publicar
            try:
                archivo.guardar("shiller", sh)
            except Exception as ex:  # noqa
                AVISOS.append(("Archivo propio del ECY", f"no se pudo guardar ({str(ex)[:60]})", "NO SE PUDO GUARDAR"))
        registrar("CAPE / ECY (Shiller)", sh["CAPE"].dropna())
    dxy = seguro("DXY (índice del dólar)", descargar_dxy)
    dxy_r = dxy_regla(dxy)
    pc = seguro("Ratio put/call (Cboe)", actualizar_putcall)
    if pc is not None:
        registrar("Ratio put/call (Cboe)", pc)
    _spy_d = BRUTO.get("SPY")
    if _spy_d is not None and not SESION_CERRADA:
        _spy_d = _spy_d[_spy_d.index < HOY_NY]          # la barra de hoy, con la sesión abierta, no es un cierre
    amp = actualizar_amplitud(_spy_d.dropna().index[-1] if _spy_d is not None and len(_spy_d.dropna()) else None)
    if amp is not None:
        registrar("Amplitud del S&P 500 (EODData)", amp["m50"])
    cot_series = {}
    for etq, ds, cod, l, c in [
        ("S&P 500 · gestoras", "gpe5-46if", "13874A", "asset_mgr_positions_long", "asset_mgr_positions_short"),
        ("S&P 500 · fondos apalancados", "gpe5-46if", "13874A", "lev_money_positions_long", "lev_money_positions_short"),
        ("Nasdaq 100 · gestoras", "gpe5-46if", "209742", "asset_mgr_positions_long", "asset_mgr_positions_short"),
        ("Nasdaq 100 · fondos apalancados", "gpe5-46if", "209742", "lev_money_positions_long", "lev_money_positions_short"),
        ("VIX · fondos apalancados", "gpe5-46if", "1170E1", "lev_money_positions_long", "lev_money_positions_short"),
        ("VIX · gestoras", "gpe5-46if", "1170E1", "asset_mgr_positions_long", "asset_mgr_positions_short"),
        ("Bono 10 años · fondos apalancados", "gpe5-46if", "043602", "lev_money_positions_long", "lev_money_positions_short"),
        ("Bono 10 años · gestoras", "gpe5-46if", "043602", "asset_mgr_positions_long", "asset_mgr_positions_short"),
        ("Oro · especuladores", "72hh-3qpy", "088691", "m_money_positions_long_all", "m_money_positions_short_all"),
        ("Petróleo WTI · especuladores", "72hh-3qpy", "067651", "m_money_positions_long_all", "m_money_positions_short_all"),
        ("Cobre · especuladores", "72hh-3qpy", "085692", "m_money_positions_long_all", "m_money_positions_short_all"),
    ]:
        s = seguro(f"Posicionamiento {etq}", cot, ds, cod, l, c)
        if s is not None:
            cot_series[etq] = s
    if cot_series:
        registrar("Posicionamiento (CFTC)", max(cot_series.values(), key=lambda x: x.index[-1]))
    vx = seguro("Futuros del VIX (Cboe)", actualizar_vx)
    if vx:
        registrar("Futuros del VIX (Cboe)", pd.Series([1.0], index=[max(vx)]))
    curvas_mp = seguro("Futuros de materias primas", curvas_materias) or {}
    for cl, c in list(curvas_mp.items()):
        c["res"] = resumen_curva(c["pts"])
        if not c["res"]:
            del curvas_mp[cl]
            continue
        registrar(f"Futuros {c['nombre']}", pd.Series([1.0], index=[c["fecha"]]))
    h_mp = pd.DataFrame()
    if curvas_mp:
        try:
            h_mp = leer_hist("curvas_mp.csv")
            for cl, c in curvas_mp.items():
                h_mp.loc[pd.Timestamp(c["fecha"]), cl] = round(c["res"]["dif"], 3)
            guardar_hist("curvas_mp.csv", h_mp)
        except Exception as ex:  # noqa
            ERRORES.append(("Histórico de curvas de materias primas", str(ex)[:120]))
    move = seguro("MOVE (CNBC)", descargar_move)
    if move is not None:
        registrar("Volatilidad de los tipos (MOVE)", move)
    cm = seguro("CAPE mundial (Siblis Research)", cape_mundial)      # solo informativo (21-12-2026)
    tercio = seguro("Tercio Capital A (valor liquidativo)", descargar_tercio)   # solo para la vista en base 100 (21-12-2026)
    # --- Bloques ampliados (ronda 13) y estado de cada dato
    bloques.iniciar(globals())
    for n, s_ in cb.items():
        bloques.meta_simple(f"CBOE:{n}", "Cboe", s_.index[-1], "D", origen=[f"Cboe {n}"], publicacion=f"Índice {n}",
                            url=f"https://www.cboe.com/us/indices/dashboard/{n.lower()}/")
    if dxy is not None:
        bloques.meta_simple("DXY", DXY_INFO.get("fuente", "CNBC"), dxy.index[-1], "D", publicacion="Índice del dólar (DXY)",
                            url="https://www.cnbc.com/quotes/.DXY", valor_estado="SEGUNDA FUENTE" if DXY_INFO.get("fallos") else "",
                            origen=["DXY (índice del dólar)"])
    if tercio is not None:
        bloques.meta_simple("TERCIO", TERCIO_INFO.get("fuente", "Yahoo Finance"), tercio.index[-1], "W",
                            publicacion="Tercio Capital A (ES0174115040), valor liquidativo", url=TERCIO_QUEFONDOS,
                            valor_estado="SEGUNDA FUENTE" if TERCIO_INFO.get("fallo") else "", origen=["Tercio Capital A (valor liquidativo)"])
    if cm is not None:
        bloques.meta_simple("SIBLIS:CAPE", "Siblis Research", cm["fecha"], "M", publicacion="CAPE mundial (World CAPE ratio)",
                            url=SIBLIS_CAPE_URL, origen=["CAPE mundial (Siblis Research)"])
    if move is not None:
        bloques.meta_simple("CNBC:MOVE", "CNBC", move.index[-1], "D", origen=["MOVE (CNBC)"], publicacion="ICE BofA MOVE", url="https://www.cnbc.com/quotes/.MOVE")
    if sh is not None:
        bloques.meta_simple("SHILLER", "Robert Shiller", sh["CAPE"].dropna().index[-1], "M", origen=["CAPE / ECY (Shiller)"], publicacion="CAPE y ECY",
                            url="https://shillerdata.com/")
    fondos_p = [t for t in precios if t not in MSCI_MOTORES]
    if fondos_p:
        cuenta_f = {}
        for t in fondos_p:
            cuenta_f[FUENTE_P.get(t, "sin fuente")] = cuenta_f.get(FUENTE_P.get(t, "sin fuente"), 0) + 1
        fuentes_txt = " y ".join(k for k in ("Tiingo", "Yahoo Finance", "copia guardada") if k in cuenta_f) or "sin fuente"
        bloques.meta_simple("TIINGO", fuentes_txt[0].upper() + fuentes_txt[1:], min(precios[t].index[-1] for t in fondos_p), "W",
                            publicacion=f"Precios de {len(fondos_p)} fondos cotizados (cierre semanal; "
                                        + ", ".join(f"{k}: {v}" for k, v in cuenta_f.items()) + ")",
                            url="https://www.tiingo.com/" if cuenta_f.get("Tiingo") else "https://finance.yahoo.com/",
                            valor_estado="COPIA GUARDADA" if cuenta_f.get("copia guardada") else "RESPALDO" if cuenta_f.get("Yahoo Finance") else "")
    DB = bloques.descargar(fr)
    # --- Series semanales (solo semanas cerradas: las reglas usan siempre estas)
    W = {t: semanal(s) for t, s in precios.items()}
    ref_w = W.get(REFERENCIA)

    # --- Semana en curso (provisional): último cierre disponible, solo para mapas, explicaciones y base 100
    PROV = {}   # ticker -> (fecha real, valor ajustado)
    ult = None
    if ref_w is not None and disponibles >= 1:
        ult = seguro("Precios de la semana en curso (Tiingo IEX)", iex_ultimos)
    if ref_w is not None and ult is None:          # respaldo: último cierre de Yahoo Finance
        n_iex = "Precios de la semana en curso (Tiingo IEX)"
        fallo_iex = next((m for n_, m in ERRORES if n_ == n_iex), "")
        if "no responde hoy" in fallo_iex and TIINGO_MOTIVO:
            fallo_iex = TIINGO_MOTIVO[0]
        fallo_iex = fallo_iex or "límite horario de Tiingo"
        n_y = "Precios de la semana en curso (Yahoo, respaldo)"
        ult = seguro(n_y, yahoo_ultimos)
        fallo_y = next((m for n_, m in ERRORES if n_ == n_y), "")
        ERRORES[:] = [x for x in ERRORES if x[0] not in (n_iex, n_y)]
        if ult is not None:
            fechas_u = sorted({f for f, _ in ult.values()})
            AVISOS.append(("Precios de la semana en curso",
                           f"Tiingo sin servicio ({fallo_iex[:70]}); último precio de Yahoo Finance de {len(ult)} fondos, "
                           f"del {' y del '.join(f'{f:%d-%m-%Y}' for f in fechas_u[-2:])}", "respaldo"))
        else:
            ERRORES.append(("Precios de la semana en curso",
                            f"Tiingo: {fallo_iex[:70]}; Yahoo Finance: {fallo_y[:70]}; hoy solo semanas cerradas"))
    tiingo_guardar_uso()
    # Cierre de hoy del S&P 500 (SPY) si Tiingo aún no ha publicado el dato diario oficial
    if SESION_CERRADA and ult and "SPY" in ult and "SPY" in BRUTO and "SPY" in precios and len(BRUTO["SPY"]):
        f_s, v_s = ult["SPY"]
        if f_s == HOY_NY and f_s > BRUTO["SPY"].index[-1]:
            r_aj = float(precios["SPY"].iloc[-1] / BRUTO["SPY"].iloc[-1])
            BRUTO["SPY"] = pd.concat([BRUTO["SPY"], pd.Series([v_s], index=[f_s])])
            precios["SPY"] = pd.concat([precios["SPY"], pd.Series([v_s * r_aj], index=[f_s])])
            registrar("Precio SPY", precios["SPY"])
    spy_ult = float(BRUTO["SPY"].iloc[-1]) if "SPY" in BRUTO and len(BRUTO["SPY"]) else None
    gm = None   # cálculo propio de la gamma retirado (06-12-2026): supuesto simplificado contradicho por Citadel Securities

    def squeeze_gex():
        r_ = get("https://squeezemetrics.com/monitor/static/DIX.csv", timeout=(10, 60))
        d_ = pd.read_csv(io.BytesIO(r_.content), parse_dates=["date"]).set_index("date").sort_index()
        registrar("GEX SqueezeMetrics", d_["gex"])
        return d_
    def squawk_signo():
        # Segunda fuente SOLO del signo de la gamma (SquawkFlow, datos abiertos CC BY-NC 4.0, uso personal con enlace a squawkflow.com).
        # Cada fila: cálculo de antes de la apertura con las posiciones al cierre de la sesión anterior. Su cifra NO es comparable con SqueezeMetrics.
        r_ = get("https://squawkflow.com/data/levels-history.csv", timeout=(10, 30))
        d_ = pd.read_csv(io.BytesIO(r_.content), parse_dates=["date"])
        d_ = d_[d_["symbol"].astype(str).str.upper() == "SPX"].set_index("date").sort_index()
        d_ = d_[d_["regime"].astype(str).str.lower().isin(["positive", "negative"])]
        if not len(d_):
            raise RuntimeError("sin filas válidas")
        if str(d_["inputs_stale"].iloc[-1]).strip().lower() == "true":
            raise RuntimeError("su último cálculo usa datos desfasados")
        return pd.DataFrame({"signo_sf": np.where(d_["regime"].str.lower() == "positive", 1, -1)}, index=d_.index)
    SEGUNDAS["Gamma de los creadores de mercado (SqueezeMetrics)"] = (
        squawk_signo, "SquawkFlow (solo el signo: positiva o negativa)",
        "método distinto: solo se da el signo, sin cifra ni percentil")
    sq = seguro("Gamma de los creadores de mercado (SqueezeMetrics)", squeeze_gex)
    sq_ok = sq is not None and len(sq) > 250 and "gex" in sq.columns     # dato completo de SqueezeMetrics
    sq_sf = sq is not None and len(sq) and "signo_sf" in sq.columns      # solo el signo, de SquawkFlow (segunda fuente)

    def ilovevol_gex():
        # Segunda opinión, solo consulta: I ♡ VOL (ilovevol.app), cierre de la víspera, supuesto estándar (dealers largos en calls y cortos en puts)
        t_ = get("https://ilovevol.app/", timeout=(10, 30)).text
        m_f = re.search(r"SPX dealer gamma at the ([A-Z][a-z]+ \d{1,2}, \d{4}) close", t_)
        m_g = re.search(r"Net GEX · all expiries</th>\s*<td>\s*([−\-+]?)\$([\d.,]+)\s*B", t_)
        m_p = re.search(r"Net GEX percentile, 1 year</th>\s*<td>\s*(\d+)", t_)
        m_r = re.search(r"current (negative|positive)-gamma run is (\d+) session", t_)
        if not (m_f and m_g and m_p):
            raise RuntimeError("la página ha cambiado de formato")

        def _bn(etq):
            m_ = re.search(re.escape(etq) + r"</th>\s*<td>\s*([−\-+]?)\$([\d.,]+)\s*B", t_)
            return float(m_.group(2).replace(",", "")) * (-1 if m_.group(1) in ("−", "-") else 1) if m_ else None

        def _num(patron):
            m_ = re.search(patron, t_)
            return float(m_.group(1).replace(",", "")) if m_ else None
        v_ = _bn("Net GEX · all expiries")
        m_prev = re.search(r"Net GEX · all expiries</th>\s*<td>[^<]*?\(prior\s*([−\-+]?)\$([\d.,]+)\s*B", t_)
        return {"fecha": pd.Timestamp(dt.datetime.strptime(m_f.group(1), "%B %d, %Y")), "gex_bn": v_, "pct1a": int(m_p.group(1)),
                "racha": (m_r.group(1), int(m_r.group(2))) if m_r else None,
                "previo": (float(m_prev.group(2).replace(",", "")) * (-1 if m_prev.group(1) in ("−", "-") else 1)) if m_prev else None,
                "d7": _bn("Net GEX · within 7 days"), "d30": _bn("Net GEX · within 30 days"),
                "spx": _num(r">Close</th>\s*<td>\s*([\d,]+(?:\.\d+)?)"),
                "flip": _num(r"Gamma flip · all / 7d / 30d</th>\s*<td>\s*([\d,]+(?:\.\d+)?)")}
    ilv = seguro("Gamma: segunda opinión (I ♡ VOL)", ilovevol_gex)
    ilv_hist = leer_hist("gamma_ilovevol.csv")
    if ilv:
        try:
            fila_ = pd.DataFrame([{k_: ilv.get(k_) for k_ in ("gex_bn", "pct1a", "d7", "d30", "spx", "flip")}], index=[ilv["fecha"]])
            ilv_hist = pd.concat([ilv_hist[ilv_hist.index != ilv["fecha"]] if len(ilv_hist) else ilv_hist, fila_]).sort_index()
            guardar_hist("gamma_ilovevol.csv", ilv_hist)
        except Exception as ex_:
            print("Histórico de I ♡ VOL no guardado:", ex_)
        bloques.meta_simple("ILOVEVOL", "I ♡ VOL", ilv["fecha"], "D", origen=["Gamma: segunda opinión (I ♡ VOL)"],
                            publicacion="Gamma (GEX) del S&P 500, segunda opinión", url="https://ilovevol.app/")
    if sq is not None and len(sq):
        bloques.meta_simple("SQUEEZE", "SqueezeMetrics", sq.index[-1], "D", origen=["Gamma de los creadores de mercado (SqueezeMetrics)"], publicacion="Gamma (GEX) y DIX",
                            url="https://squeezemetrics.com/monitor/dix")
    for t in [m for m, _ in MOTORES] + [REFERENCIA]:
        if W.get(t) is None:
            continue
        ultimo_w = W[t].index[-1]
        if t == "SPY" and t in precios and precios[t].index[-1] > ultimo_w:     # SPY ya viene en diario
            PROV[t] = (precios[t].index[-1], float(precios[t].iloc[-1]))
        elif ult and t in ult and t in BRUTO and ult[t][0] > ultimo_w and ult[t][0] <= HOY:
            bruto_w = semanal(BRUTO[t])
            if bruto_w is not None and len(bruto_w) and bruto_w.index[-1] == ultimo_w:
                PROV[t] = (ult[t][0], float(W[t].iloc[-1] * ult[t][1] / bruto_w.iloc[-1]))
    if REFERENCIA not in PROV:
        PROV = {}
    ETQ_PROV = ULTIMO_VIERNES + pd.Timedelta(days=7)   # etiqueta semanal de la semana en curso

    PROV_B = {}  # ticker -> precio provisional sin ajustar
    for t in PROV:
        if t == "SPY" and "SPY" in BRUTO and len(BRUTO["SPY"]):
            PROV_B[t] = float(BRUTO["SPY"].iloc[-1])
        elif ult and t in ult:
            PROV_B[t] = ult[t][1]

    def precio(t):
        """Cierres semanales SIN ajustar por dividendos (como los gráficos habituales, p. ej. TradingView).
        Se usan para medias móviles, RSI y divergencias; la fuerza relativa usa los ajustados."""
        b = semanal(BRUTO[t]) if t in BRUTO else None
        if b is None or not len(b) or W.get(t) is None:
            return W.get(t)
        return b.reindex(W[t].index).ffill()

    def extendida(t):
        if t in PROV:
            return pd.concat([W[t], pd.Series([PROV[t][1]], index=[ETQ_PROV])])
        return W[t]
    ref_p = extendida(REFERENCIA) if ref_w is not None else None

    # --- Motores (solo para la vista en base 100)
    motores = [{"t": t, "nombre": nombre} for t, nombre in MOTORES if W.get(t) is not None]

    # --- Liquidez en euros (€STR; antes de 10-2019, EONIA), para la tendencia en euros
    eur_d = DB.get("eur") or {}
    caja_eur = None
    if ref_w is not None and isinstance(eur_d, dict) and "usd" in eur_d:
        tasas = [eur_d[k] for k in ("estr", "eonia", "dfr") if k in eur_d and eur_d[k] is not None]
        if tasas:
            r_ = tasas[0]
            for t_ in tasas[1:]:
                r_ = r_.combine_first(t_)
            dias = pd.date_range(r_.index[0], HOY, freq="D")
            r_ = r_.reindex(dias).ffill()
            caja_eur = semanal((1 + r_ / 100 / 360).cumprod())

    # --- Variables
    baa_w = semanal(fr.get("BAA10Y"))
    vix_w = semanal(cb.get("VIX"))
    vix3_w = semanal(cb.get("VIX3M"))
    ratio_vix_w = (vix_w / vix3_w).dropna() if (vix_w is not None and vix3_w is not None) else None

    ecy = cape = fecha_ecy = None
    if sh is not None:
        ss = sh.dropna(subset=["ECY"])
        if len(ss):
            ecy = float(ss["ECY"].iloc[-1])
            cape = float(ss["CAPE"].iloc[-1])
            fecha_ecy = ss.index[-1]
    _cape_p = dudas.texto_cape(sh)          # «(CAPE …, percentil … · CAPE total return …, percentil …)» junto a cada ECY (13-12-2026)
    em = ecy_mundial(cm, sh)                # ECY mundial: solo informativo, acompaña al del S&P 500 (21-12-2026)
    _mundo = texto_mundial(cm, em)
    _mundo_c = ("ECY mundial " + (fmt(em["ecy"], 2, " %") if em is not None else "sin dato")
                + (f" (CAPE mundial {fmt(cm['cape'], 1)}, percentil {fmt(cm['percentil'], 0)} desde 1980; {cm['fecha']:%m-%Y}; solo informativo)" if cm is not None else " (solo informativo)"))
    comun = puerta_comun(baa_w, ratio_vix_w)
    conds = []
    if W.get("SPY") is not None and len(W["SPY"]) >= 60:          # entrada: solo el S&P 500 (el único comprobado)
        pu_spy = puerta_indice(precio("SPY"), comun)
        conds.append({"t": "SPY", "nombre": "S&P 500", "puntos": pu_spy["puntos"], "tramo": pu_spy["tramo"], "pu": pu_spy})
    if ecy is None:
        val_txt = "sin dato"
    elif ecy < 1.5:
        val_txt = "MUY CARA"
    elif ecy <= 2.5:
        val_txt = "CARA"
    else:
        val_txt = "BARATA"

    # Vista en base 100 (cierres semanales normalizados; nunca precios)
    b100 = None
    if ref_w is not None and motores:
        con_prov = bool(PROV)
        idx = (ref_p if con_prov else ref_w).index[-(B100_SEMANAS + 1):]
        ser = {}
        for t in [m["t"] for m in motores] + [REFERENCIA]:
            s = extendida(t) if (t in W and W[t] is not None) else None
            if s is None:
                continue
            s = s.reindex(idx)
            v = s.dropna()
            if v.empty:
                continue
            s = (s / v.iloc[0] * 100).round(2)
            ser[t] = [None if pd.isna(a) else float(a) for a in s.values]
        fechas_b = [f"{d:%Y-%m-%d}" for d in idx]
        if con_prov:
            fechas_b[-1] = f"{PROV[REFERENCIA][0]:%Y-%m-%d}"
        # Tercio Capital A: valor liquidativo en euros pasado a dólares con el cambio del BCE (como los motores, en dólares)
        fx_d = eur_d.get("usd") if isinstance(eur_d, dict) else None
        if tercio is not None and fx_d is not None and len(tercio) and len(fx_d):
            fx_t = fx_d.reindex(fx_d.index.union(tercio.index)).ffill().reindex(tercio.index)
            t_usd = (tercio * fx_t).dropna()
            w_ = semanal(t_usd)
            if w_ is not None and len(w_):
                w_ = w_.reindex(idx)
                if con_prov and t_usd.index[-1] > ULTIMO_VIERNES:
                    w_.iloc[-1] = float(t_usd.iloc[-1])
                v_ = w_.dropna()
                if len(v_):
                    w_ = (w_ / v_.iloc[0] * 100).round(2)
                    ser[TERCIO_CLAVE] = [None if pd.isna(a) else float(a) for a in w_.values]
        # Misma vista en euros (botón «En euros», 21-12-2026): cada precio en dólares dividido por el cambio euro-dólar del BCE de ese
        # día (o el último publicado); Tercio, en su euro original; referencia: liquidez en euros (€STR, antes EONIA) en vez de las letras.
        ser_e = {}
        if fx_d is not None and len(fx_d):
            fechas_r = list(idx)
            if con_prov:
                fechas_r[-1] = pd.Timestamp(PROV[REFERENCIA][0])
            fx_i = fx_d.reindex(fx_d.index.union(pd.DatetimeIndex(fechas_r))).ffill().reindex(pd.DatetimeIndex(fechas_r))
            fx_i.index = idx
            for t in [m["t"] for m in motores]:
                s = extendida(t) if (t in W and W[t] is not None) else None
                if s is None:
                    continue
                s = (s.reindex(idx) / fx_i)
                v = s.dropna()
                if v.empty:
                    continue
                s = (s / v.iloc[0] * 100).round(2)
                ser_e[t] = [None if pd.isna(a) else float(a) for a in s.values]
            if TERCIO_CLAVE in ser and tercio is not None:
                w_ = semanal(tercio)
                if w_ is not None and len(w_):
                    w_ = w_.reindex(idx)
                    if con_prov and tercio.index[-1] > ULTIMO_VIERNES:
                        w_.iloc[-1] = float(tercio.iloc[-1])
                    v_ = w_.dropna()
                    if len(v_):
                        w_ = (w_ / v_.iloc[0] * 100).round(2)
                        ser_e[TERCIO_CLAVE] = [None if pd.isna(a) else float(a) for a in w_.values]
            if caja_eur is not None and len(caja_eur):
                c_ = caja_eur.reindex(caja_eur.index.union(pd.DatetimeIndex(fechas_r))).ffill().reindex(pd.DatetimeIndex(fechas_r))
                c_.index = idx
                v_ = c_.dropna()
                if len(v_):
                    c_ = (c_ / v_.iloc[0] * 100).round(2)
                    ser_e[REF_EUR] = [None if pd.isna(a) else float(a) for a in c_.values]
            if REF_EUR not in ser_e:
                ser_e = {}               # sin la referencia en euros, el botón no se ofrece
        b100 = {"f": fechas_b, "s": ser, "ref": REFERENCIA, "prov": con_prov, "se": ser_e, "refe": REF_EUR,
                "c": {**{m["t"]: COLOR_GRUPO.get(GRUPO.get(m["t"], ""), "#555") for m in motores}, TERCIO_CLAVE: TERCIO_COLOR},
                "n": {**{m["t"]: m["nombre"] for m in motores}, REFERENCIA: "Letras del Tesoro",
                      TERCIO_CLAVE: "Tercio Capital A (tu fondo; valor liquidativo en euros pasado a dólares)",
                      REF_EUR: "Liquidez en euros (€STR; antes de 10-2019, EONIA)"},
                "ne": {TERCIO_CLAVE: "Tercio Capital A (tu fondo; valor liquidativo en euros)"}}

    # Liquidez neta de la Fed (millones de $)
    liq_w = None
    if all(k in fr for k in ("WALCL", "WTREGEN", "RRPONTSYD")):
        a = semanal(fr["WALCL"])
        b = semanal(fr["WTREGEN"])
        c = semanal(fr["RRPONTSYD"]) * 1000
        liq_w = pd.concat([a, b, c], axis=1).ffill().dropna()
        liq_w = (liq_w.iloc[:, 0] - liq_w.iloc[:, 1] - liq_w.iloc[:, 2]) / 1e6  # billones de $

    macro = []

    def add(v):
        if v is not None:
            macro.append(v)

    if "CPIAUCSL" in fr:
        cpi_m = mensual(fr["CPIAUCSL"])
        cpi_g = cpi_m.resample("MS").last()                 # por fechas: un mes sin dato no desplaza la comparación
        add(variable_macro("Inflación (IPC interanual, %)", (cpi_g / cpi_g.shift(12) - 1).dropna() * 100, "m", 6))
    if baa_w is not None:
        add(variable_macro("Estrés de crédito: diferencial Baa − Tesoro 10 años (puntos)", baa_w, "s", 13))
    if liq_w is not None:
        add(variable_macro("Liquidez neta de la Fed (billones $)", liq_w, "s", 13, "pct"))
    for sid, per in (("NFCI", 13), ("T10Y3M", 13), ("DFII10", 13), ("T10YIE", 13)):
        if sid in fr:
            add(variable_macro(FRED_SERIES[sid], semanal(fr[sid]), "s", per))
    if "DTWEXBGS" in fr:
        add(variable_macro("Dólar (índice amplio)", semanal(fr["DTWEXBGS"]), "s", 13, "pct"))
    if "CPER" in W and "GLD" in W and W["CPER"] is not None and W["GLD"] is not None:
        cg = (W["CPER"] / W["GLD"]).dropna()
        add(variable_macro("Cobre / oro", cg, "s", 13, "pct"))
    if ratio_vix_w is not None:
        add(variable_macro("Estructura del VIX (VIX/VIX3M)", ratio_vix_w, "s", 4))
    for n, nom in (("DSPX", "Dispersión (DSPX)"), ("COR3M", "Correlación implícita (COR3M)")):
        if n in cb:
            add(variable_macro(nom, semanal(cb[n]), "s", 13))
    if "RSP" in W and "SPY" in W and W["RSP"] is not None and W["SPY"] is not None:
        add(variable_macro("Equiponderado / capitalización (RSP/SPY)", (W["RSP"] / W["SPY"]).dropna(), "s", 13, "pct"))
    move_w = semanal(move) if move is not None else None
    if move_w is not None:
        add(variable_macro("Volatilidad de los tipos (MOVE)", move_w, "s", 13))
    m2_yoy = None
    if "M2SL" in fr:
        m2_m = mensual(fr["M2SL"])
        m2_g = m2_m.resample("MS").last()
        m2_yoy = ((m2_g / m2_g.shift(12) - 1) * 100).dropna()
        add(variable_macro("Masa monetaria M2 (crecimiento interanual, %)", m2_yoy, "m", 6))
    mac = {v["nombre"]: v for v in macro}

    # --- Sentimiento sin CAPE, sentimiento con ECY y capitulación (decisión 22-11-2026)
    p_calma = p_dist = p_ecy = None
    if vix_w is not None and len(vix_w):
        p_calma = 100 - pct(vix_w)
    spy_w = precio("SPY") if W.get("SPY") is not None else None
    if spy_w is not None and len(spy_w) > 210:
        p_dist = pct((spy_w / spy_w.rolling(200).mean() - 1).dropna())
    if sh is not None and "ECY" in sh and sh["ECY"].notna().any():
        p_ecy = 100 - pct(sh["ECY"].dropna())
    sent = float(np.mean([p_calma, p_dist])) if None not in (p_calma, p_dist) else None
    sent_ecy = float(np.mean([p_ecy, p_calma, p_dist])) if None not in (p_ecy, p_calma, p_dist) else None
    cap_c = None
    try:
        cap_c = capitulacion_corto(BRUTO.get("SPY"), cb.get("VIX"))
    except Exception as ex:  # noqa
        cap_c = None
        AVISOS.append(("Capitulación a corto", f"no se pudo calcular: {ex}", "NO SE PUDO CALCULAR"))
    amp_r = None
    try:
        amp_r = resumen_amplitud(amp, BRUTO.get("SPY"))
    except Exception as ex:  # noqa
        AVISOS.append(("Amplitud del S&P 500", f"no se pudo calcular: {str(ex)[:80]}", "NO SE PUDO CALCULAR"))

    # --- Liquidez (voto C, único bloque de la antigua convicción que se mantiene)
    votos = {}
    if liq_w is not None and "NFCI" in fr:
        nf = semanal(fr["NFCI"])
        l_sube = liq_w.iloc[-1] > liq_w.iloc[-14]
        n_baja = nf.iloc[-1] < nf.iloc[-14]
        votos["C · Liquidez"] = 1 if (l_sube and n_baja) else -1 if (not l_sube and not n_baja) else 0
    # --- Calendario y estacionalidad
    eventos, bk = calendario()
    est = estacionalidad(sh, precios.get("SPY"))

    # ------------------------------------------------------------------------
    # HTML
    # ------------------------------------------------------------------------
    # Cierres diarios SIN ajustar de los 11 sectores (+ cierre de hoy por IEX si Tiingo aún no lo ha publicado)
    SECT_D = {}
    for t in bloques.SECTORES:
        b = BRUTO.get(t)
        if b is None or len(b) < 60 or b.index.to_series().diff().dt.days.tail(30).median() > 4:
            continue          # sin serie diaria (p. ej. copia guardada semanal)
        if SESION_CERRADA and ult and t in ult and ult[t][0] == HOY_NY and ult[t][0] > b.index[-1]:
            b = pd.concat([b, pd.Series([ult[t][1]], index=[ult[t][0]])])
        SECT_D[t] = b[b.index <= HOY]
    bloques.SECTORES_DIARIO = SECT_D
    _liq = mac.get("Liquidez neta de la Fed (billones $)")
    # nivel frente a su mediana (el periodo, el de la serie de verdad, no escrito a mano); el cambio lo pone el bloque
    _ini_liq = pd.Timestamp(liq_w.dropna().index[0]) if liq_w is not None and len(liq_w.dropna()) else None
    bloques.FASE_LIQ = (("POR ENCIMA" if _liq["nivel"] >= 50 else "POR DEBAJO") + f" DE SU MEDIANA DESDE {_ini_liq.year}") if _liq and _ini_liq is not None else None
    bloques.FASE_LIQ_PRUEBA = (f"{fmt(float(_liq['valor']), 3)} billones $, percentil {fmt(float(_liq['nivel']), 0)} de la serie semanal "
                               f"desde el {_ini_liq:%d-%m-%Y}") if bloques.FASE_LIQ else None
    bloques.calcular(DB, fr, W, sh, move)
    H = []
    H.append(CABECERA.replace("{{FECHA}}", f"{AHORA_MADRID:%d-%m-%Y %H:%M}").replace("{{REHECHA}}", grabadora.nota())
             .replace("</style>", bloques.CSS + "</style>"))
    H.append("<!--RESUMEN_TEXTO-->")

    # ===== PESTAÑA 1: DECISIÓN (pocos indicadores, todos comprobados con la historia; ver claude/diagnosticador-comprobacion-historica.md)
    H.append('<section id="t1" class="pest activa">')
    cap_l = sent_ecy is not None and sent_ecy < 20
    miedo = sent is not None and sent < 20
    cond_t = {c["t"]: c for c in conds}
    BLQ = {b["id"]: b for b in bloques.BLOQUES}


    # --- Salidas de dinero de fondos y ETF de bolsa de EE. UU. (Fed, cuentas financieras Z.1, trimestral; ~10 semanas de retraso)
    flujos = None
    try:
        _z = z1_hoy
        if all(v is not None for v in _z.values()):
            fq = _z["BOGZ1FA653064100Q"].add(_z["BOGZ1FA563064100Q"], fill_value=0) / 4 / 1000      # mil M$ en el trimestre
            tq = _z["BOGZ1LM653064100Q"].add(_z["BOGZ1LM563064100Q"], fill_value=0) / 1000          # patrimonio en acciones, mil M$
            fq.index = fq.index + pd.offsets.QuarterEnd(0)
            tq.index = tq.index + pd.offsets.QuarterEnd(0)
            # Umbral: 20 mil M$ de diciembre de 2018 actualizados con la inflación (IPC EE. UU.) trimestre a trimestre
            ipc_q = fr["CPIAUCSL"].resample("QE").mean()
            umbral = (20 * ipc_q / float(ipc_q[ipc_q.index <= pd.Timestamp("2018-12-31")].iloc[-1])).reindex(fq.index).ffill()
            pct_u = umbral / tq.shift(1) * 100                                                       # % del patrimonio al empezar el trimestre
            casos = [(f, float(fq[f]), float(umbral[f]), float(pct_u[f])) for f in fq.index
                     if f >= pd.Timestamp("1993-03-31") and pd.notna(umbral[f]) and fq[f] <= -umbral[f] and pd.notna(pct_u[f])]
            ult = fq.index[-1]
            u_hoy = float(umbral.iloc[-1])
            flujos = {"ult": ult, "flujo": float(fq.iloc[-1]), "umbral": u_hoy, "pct_hoy": float(u_hoy / tq.iloc[-1] * 100),
                      "senal": bool(fq.iloc[-1] <= -u_hoy), "casos": casos,
                      "proxima": ult + pd.offsets.QuarterEnd(1) + pd.Timedelta(days=72)}
            registrar("Flujos a fondos y ETF de bolsa EE. UU. (Fed Z.1)", fq)
            m_z1 = bloques.meta_simple("FED:Z1", "Fed (cuentas financieras Z.1)", ult, "Q", origen=[f"Fed Z.1 {k_}" for k_ in _z], prox=flujos["proxima"],
                                       publicacion="Flujos a fondos y ETF de bolsa (trimestral)",
                                       url="https://www.federalreserve.gov/releases/z1/")
            m_z1["estado"] = "PENDIENTE" if HOY > flujos["proxima"] + pd.Timedelta(days=14) else "AL DÍA"
    except Exception as ex:
        print("Flujos Z.1:", ex)
        AVISOS.append(("Salidas de fondos (Fed Z.1)", f"no se pudo calcular ({str(ex)[:70]})", "SIN DATO: la señal no puntúa hoy"))
    sal_fondos = bool(flujos and flujos["senal"])

    # --- 1. Entrada del S&P 500 (sus señales puntúan en el panel)
    c_spy = cond_t.get("SPY")
    spy_pr = precio("SPY") if W.get("SPY") is not None else None
    tend_ok = bool(spy_pr is not None and len(spy_pr) > 41 and spy_pr.iloc[-1] > spy_pr.rolling(40).mean().iloc[-1])
    dist40 = (spy_pr.iloc[-1] / spy_pr.rolling(40).mean().iloc[-1] - 1) * 100 if spy_pr is not None and len(spy_pr) > 41 else None

    # --- 2. Tendencia por motor (filtro de 10 meses, revisión a fin de mes)
    mes_actual = pd.Timestamp(HOY.year, HOY.month, 1)
    eur_d2 = DB.get("eur") or {}
    fx_w = semanal(eur_d2["usd"]) if isinstance(eur_d2, dict) and "usd" in eur_d2 else None
    caja_m = ref_w.resample("ME").last() if ref_w is not None else None
    tend = []
    for t, nombre in MOTORES:
        if W.get(t) is None or GRUPO.get(t) in EXCLUIR_TOP:
            continue
        def filtro(s):
            m_ = s.resample("ME").last()
            m_ = m_[m_.index < mes_actual].dropna()
            if len(m_) < 13:
                return None
            ok = bool(m_.iloc[-1] > m_.iloc[-10:].mean())
            dist = (m_.iloc[-1] / m_.iloc[-10:].mean() - 1) * 100
            ahora = (s.iloc[-1] / (m_.iloc[-9:].sum() + s.iloc[-1]) * 10 - 1) * 100
            mom = (m_.iloc[-1] / m_.iloc[-13] - 1) * 100
            return ok, dist, ahora, mom, m_.index[-1]
        def mom_ok(r_, caja_w):
            if r_ is None or caja_w is None:
                return None
            cm = caja_w.resample("ME").last()
            cm = cm[cm.index <= r_[4]].dropna()
            if len(cm) <= 13:
                return None
            return bool(r_[3] > (cm.iloc[-1] / cm.iloc[-13] - 1) * 100)

        def estado(r_, m_ok):
            if r_ is None:
                return None
            n = int(r_[0]) + int(bool(m_ok))
            return {2: "ALCISTA", 1: "MIXTA", 0: "BAJISTA"}[n]
        r_usd = filtro(W[t])
        r_eur = filtro((W[t] / fx_w.reindex(W[t].index).ffill()).dropna()) if fx_w is not None and t != "FXE" else None
        if r_usd is None:
            continue
        m_usd = mom_ok(r_usd, ref_w)
        m_eur = mom_ok(r_eur, caja_eur)
        tend.append({"t": t, "nombre": nombre, "ok": r_usd[0], "dist": r_usd[1], "ahora": r_usd[2], "mom": r_usd[3], "mes": r_usd[4],
                     "mom_ok": m_usd, "est": estado(r_usd, m_usd),
                     "ok_eur": bool(r_eur[0]) if r_eur else None, "dist_eur": r_eur[1] if r_eur else None,
                     "mom_eur": r_eur[3] if r_eur else None, "est_eur": estado(r_eur, m_eur)})
    PESO = {"ALCISTA": 100, "MIXTA": 50, "BAJISTA": 0}
    en_t = [x for x in tend if x["est"] == "ALCISTA"]
    medias = [x for x in tend if x["est"] == "MIXTA"]
    fuera = [x for x in tend if x["est"] == "BAJISTA"]
    en_t_eur = [x for x in tend if x["est_eur"] == "ALCISTA"]
    medias_eur = [x for x in tend if x["est_eur"] == "MIXTA"]
    mes_ref = tend[0]["mes"] if tend else None
    # Fecha real del dato usado: la tendencia usa el último cierre SEMANAL de cada mes (como en su comprobación), no el último día del mes
    _spy_w = W.get("SPY")
    f_mes_real = (_spy_w[_spy_w.index <= mes_ref].index[-1] if (_spy_w is not None and mes_ref is not None and (_spy_w.index <= mes_ref).any())
                  else mes_ref)
    f_sem = _spy_w.index[-1] if _spy_w is not None else None
    ind2_v = f"{len(en_t)} ALCISTA · {len(medias)} MIXTA · {len(fuera)} BAJISTA" if tend else "sin dato"
    ind2_a = ("Cada motor: tendencia alcista, posición completa; mixta, la mitad; bajista, a liquidez. Revisar una vez al mes, con el último cierre semanal del mes."
              + (f" En euros: {len(en_t_eur)} alcistas, {len(medias_eur)} mixtas y "
                 f"{len([x for x in tend if x['est_eur'] == 'BAJISTA'])} bajistas de "
                 f"{len([x for x in tend if x['est_eur'] in ('ALCISTA', 'MIXTA', 'BAJISTA')])} medidos en euros"
                 + (" (sin medida en euros: " + ", ".join(x["t"] for x in tend if x["est_eur"] not in ("ALCISTA", "MIXTA", "BAJISTA")) + ")"
                    if any(x["est_eur"] not in ("ALCISTA", "MIXTA", "BAJISTA") for x in tend) else "") + "."
                 if fx_w is not None else ""))
    ind2_ev = ("Mismos motores desde 2004, dos señales (precio sobre su media de 10 meses y momentum a 12 meses frente a la liquidez): 6,6 % anual "
               "frente a 8,4 % sin filtro, con la volatilidad casi a la mitad (6,8 % frente a 11,3 %) y caída máxima −12 % frente a −32 % "
               "(2008: −3 % frente a −31 %). Cuesta rentabilidad en subidas largas (2009–2019: +65 % frente a +168 %).")

    # --- 3. Liquidez (liquidez neta de la Fed + condiciones financieras de Chicago)
    vc = votos.get("C · Liquidez")
    ind3_v = {1: "FAVORABLE", 0: "NEUTRAL", -1: "DESFAVORABLE"}.get(vc, "sin dato")
    ind3_a = {1: "La liquidez acompaña: entorno propicio para el riesgo.", 0: "Señales mixtas: no condiciona.",
              -1: "La liquidez se retira y las condiciones se endurecen: más cautela con el riesgo."}.get(vc, "")
    ind3_ev = ("2003–2026: favorable → S&P 500 +14,8 % al año siguiente (7 % de años negativos); desfavorable → +7,6 % (24 %); "
               "media +12,1 %. Ojo: periodo dominado por las compras de bonos de la Fed; poca evidencia académica fuera de él.")
    ind3_det = []
    if liq_w is not None:
        ind3_det.append(("Liquidez neta de la Fed (balance − TGA − repo inverso)", f"{fmt(liq_w.iloc[-1], 3)} billones $ · "
                         f"{'sube' if liq_w.iloc[-1] > liq_w.iloc[-14] else 'baja'} en 13 semanas "
                         f"({sg_mm((liq_w.iloc[-1] - liq_w.iloc[-14]) * 1000)}, {fmt((liq_w.iloc[-1] / liq_w.iloc[-14] - 1) * 100, 1, ' %')}; "
                         "cierres de viernes, como en la comprobación de la señal: por eso difiere algo del bloque de liquidez, que usa el "
                         "repo inverso del miércoles)"))
    if "NFCI" in fr:
        nf_ = semanal(fr["NFCI"])
        ind3_det.append(("Condiciones financieras de Chicago (NFCI)", f"{fmt(nf_.iloc[-1], 2)} · "
                         f"{'se relajan' if nf_.iloc[-1] < nf_.iloc[-14] else 'se endurecen'} en 13 semanas"))
    if "b-liquidez" in BLQ:
        ind3_det.append(("Reservas y mercado monetario", BLQ["b-liquidez"]["etiqueta"]))

    # --- 4. Crédito
    ind4_v, ind4_a, extremo, dist_baa = "sin dato", "", False, None
    ind4_det = []
    if baa_w is not None and len(baa_w) > 45:
        ma40b = baa_w.rolling(40).mean()
        empeora = bool(baa_w.iloc[-1] > ma40b.iloc[-1])
        dist_baa = (baa_w.iloc[-1] / ma40b.iloc[-1] - 1) * 100
        extremo = bool(baa_w.iloc[-1] > baa_w.iloc[-14] and ratio_vix_w is not None and ratio_vix_w.iloc[-1] > 1)
        ind4_v = "ESTRÉS EXTREMO · SEÑAL DE SUELO (+14 PUNTOS)" if extremo else "SIN SEÑAL"
        ind4_a = ("El diferencial Baa está más alto que hace 13 semanas y el VIX está invertido (pánico): señal de suelo, que suma 14 puntos a "
                  "la puntuación de compra; por sí sola no cambia ninguna regla. El S&P 500 puede seguir cayendo antes "
                  "de girarse (hasta un 22 % en 2020)." if extremo else
                  "Sin estrés extremo. Fuera de ese caso, el crédito no ha marcado diferencias claras: no cambia nada.")
        ind4_det = [("Diferencial Baa − Tesoro 10 años: ¿sube en 13 semanas?",
                     f"{'SÍ' if baa_w.iloc[-1] > baa_w.iloc[-14] else 'no'} ({fmt(baa_w.iloc[-14], 2)} → {fmt(baa_w.iloc[-1], 2)} puntos)"),
                    ("Estructura del VIX (VIX/VIX3M): ¿invertida, por encima de 1?",
                     f"{'SÍ' if ratio_vix_w is not None and ratio_vix_w.iloc[-1] > 1 else 'no'} ({fmt(ratio_vix_w.iloc[-1], 2) if ratio_vix_w is not None else 'sin dato'})")]
    ind4_ev = ("2009–2026 (no hay VIX a 3 meses antes, así que 2008 no se puede comprobar): 16 episodios de estrés extremo. El S&P 500 "
               "subió de media un 25 % al año siguiente, frente al 15 % de una semana cualquiera, y ninguna vez acabó en pérdidas a un año "
               "(el peor caso, noviembre de 2010, quedó plano: −0,1 %). Antes de subir, cayó un 12–13 % más en 2011, 2018, 2022 y 2025, y un "
               "22 % en 2020. Fuera del estrés extremo, la posición del diferencial frente a su media de 40 semanas no daba una diferencia clara "
               "(+13,9 % frente a +9,7 % a un año, 1998–2026).")

    # --- 5. Valoración (rentabilidad esperada a 10 años)
    f_ecy = f"{fecha_ecy:%m-%Y}" if fecha_ecy is not None else "sin fecha"
    partes5 = [(f"EE. UU. {val_txt.lower()} (ECY {fmt(ecy, 2, ' %')}{_cape_p}, dato de {f_ecy}, {(sh.attrs.get('ecy_corto') if sh is not None else None) or 'Shiller'})" if ecy is not None else "EE. UU. sin dato (falta el ECY de Shiller: ver el detector de fallos)"),
               _mundo]
    # Otra medida que puede decir lo contrario: PER sobre beneficios esperados (FactSet). Se muestra para no ocultarla.
    fs_ = DB.get("fs") if isinstance(DB, dict) else None
    if fs_ is not None and len(fs_) and {"per_fwd", "per_5a", "per_10a"} <= set(fs_.columns):
        x_ = fs_.dropna(subset=["per_fwd"])
        if len(x_) and pd.notna(x_["per_5a"].iloc[-1]) and pd.notna(x_["per_10a"].iloc[-1]):
            pf_, p5_, p10_ = float(x_["per_fwd"].iloc[-1]), float(x_["per_5a"].iloc[-1]), float(x_["per_10a"].iloc[-1])
            pos_ = ("por debajo de" if pf_ < min(p5_, p10_) else "por encima de" if pf_ > max(p5_, p10_) else "entre")
            partes5.append(("en cambio, " if pf_ < min(p5_, p10_) else "") + f"el PER sobre beneficios esperados a 12 meses (FactSet, {x_.index[-1]:%d-%m-%Y}) es {fmt(pf_, 1)}, "
                           f"{pos_} sus medias de 5 y 10 años ({fmt(p5_, 1)} y {fmt(p10_, 1)}): mide con beneficios esperados, no con los "
                           "de 10 años del CAPE, y no es la medida de la estrategia")
    msci = DB.get("msci") or {}
    u_ = msci.get("ultimo", {}) if isinstance(msci, dict) else {}
    usa_ = u_.get("EE. UU.")
    f_msci = None
    for reg_ in ("Europa", "Emergentes"):
        if usa_ and reg_ in u_:
            f_msci = u_[reg_]["fecha"]
            dif_ = (u_[reg_]['per_fwd'] / usa_['per_fwd'] - 1) * 100
            partes5.append(f"bolsa de {reg_} un {fmt(abs(dif_), 0)} % más {'barata' if dif_ < 0 else 'cara'} que la de EE. UU. (por cada dólar de "
                           f"beneficio esperado se paga {fmt(u_[reg_]['per_fwd'], 1)} frente a {fmt(usa_['per_fwd'], 1)}; MSCI, {u_[reg_]['fecha']:%d-%m-%Y}"
                           + (f"; EE. UU., copia guardada de {usa_['fecha']:%m-%Y}" if usa_.get("copia") else "")
                           + (f"; {reg_}, copia guardada de {u_[reg_]['fecha']:%m-%Y}" if u_[reg_].get("copia") else "") + ")")
    real10 = fr["DFII10"].iloc[-1] if "DFII10" in fr else None
    f_real = f"{fr['DFII10'].index[-1]:%d-%m-%Y}" if real10 is not None else ""
    if real10 is not None:
        partes5.append(f"bono de EE. UU. a 10 años con rentabilidad real {fmt(real10, 2, ' %')} (percentil {fmt(pct(fr['DFII10']), 0)} desde 2003; "
                       f"dato del {f_real})")
    ind5_v = f"BOLSA EE. UU. {val_txt}" + (" · BONOS CON RENTABILIDAD REAL ALTA" if real10 is not None and pct(fr["DFII10"]) >= 80 else "")
    ind5_a = "Para 10 años: " + "; ".join(partes5) + "."
    ind5_ev = ("La valoración explica buena parte de la rentabilidad a 10 años, pero no sirve para elegir el momento (Campbell y Shiller, "
               "1998). Con un ECY entre el 1 % y el 2 %, el S&P 500 rindió de media un 4,2 % real anual los 10 años siguientes, frente al 6,7 % "
               "histórico (AAII con datos de Shiller)."
               + (f" Hoy el ECY ({fmt(ecy, 2, ' %')}) está fuera de ese tramo: esa cifra no describe el nivel de hoy." if ecy is not None and not (1 <= ecy <= 2) else "")
               + " Por eso decide, cada mes, dónde va el dinero: S&P 500 o ANTIFRÁGIL.")
    ind5_det = [("Cómo se calcula el ECY", f"1/CAPE menos la rentabilidad real del bono de EE. UU. a 10 años. CAPE = precio del S&P 500 / media de los "
                 f"beneficios reales de los últimos 10 años ({fmt(cape, 1)} → 1/CAPE {fmt(100 / cape if cape else None, 2, ' %')}); rentabilidad real = "
                 f"rentabilidad del bono a 10 años menos la inflación media de los 10 años anteriores. " + (sh.attrs.get("ecy_como") or "Cifra calculada por esta web con los datos de Shiller (su archivo no trae hoy la columna del ECY), " if sh is not None and sh.attrs.get("ecy_propio") else "Cifra publicada por Shiller (shillerdata.com), ")
                 + f"mensual; último mes: {f_ecy}. Tramos de la estrategia: muy cara por debajo de 1,5 · cara de 1,5 a 2,5 · barata por encima de 2,5"),
                ("ECY mundial (solo informativo)", "1/CAPE mundial menos el mismo tipo real que usa Shiller ese mes para el ECY del S&P 500"
                 + (f" ({fmt(em['real'], 2, ' %')})" if em is not None else "") + ", para que los dos se puedan comparar. CAPE mundial de Siblis Research "
                 "(«World CAPE ratio»): índice propio de las 3.000 mayores empresas de países desarrollados y emergentes, EE. UU. incluido. No es "
                 "exactamente el MSCI ACWI IMI del fondo de la indexación (IE0003PI5332), que además lleva pequeñas empresas, pero es lo más "
                 "parecido que se publica gratis. Publica el dato de fin de mes hacia el día 10 del mes siguiente. El percentil (desde 1980) es "
                 "el que da Siblis; el del ECY mundial no se puede dar porque su serie mensual completa es de pago (esta web guarda cada mes en "
                 "datos/cape_mundial.csv desde 12-2026). Los tramos 1,5 y 2,5 están comprobados solo con el S&P 500: el ECY mundial no decide nada."),
                ("Cómo se calcula el PER esperado por regiones", "PER con los beneficios previstos para los próximos 12 meses («P/E Fwd») de las fichas "
                 "mensuales de MSCI" + (f" (datos a {f_msci:%d-%m-%Y})" if f_msci is not None else "") + ": cuántas veces el beneficio que se espera "
                 "para el próximo año se paga al comprar la bolsa de cada zona. Se compara con la bolsa de EE. UU. (índice MSCI USA, grandes y "
                 "medianas empresas, muy parecido al S&P 500): % más barata = PER esperado de la zona / PER esperado de EE. UU. − 1"
                 + (f" (hoy, Europa: {fmt(u_['Europa']['per_fwd'], 1)} / {fmt(usa_['per_fwd'], 1)} − 1 = "
                    f"{bloques.sg((u_['Europa']['per_fwd'] / usa_['per_fwd'] - 1) * 100, 0, ' %')})" if usa_ and "Europa" in u_ else
                    " (hoy no se puede calcular: falta la ficha de EE. UU.)" if not usa_ else "")
                 + ". Es el dato tal como lo publica MSCI"),
                ("Cómo se calcula la rentabilidad real del bono", f"Rentabilidad del bono del Tesoro de EE. UU. a 10 años protegido contra la inflación "
                 f"(TIPS; FRED DFII10, diario; dato del {f_real}). Percentil = % de los días desde enero de 2003 con una rentabilidad real igual o "
                 f"inferior a la de hoy. «Alta» con percentil de 80 o más"),
                ("Bolsa por regiones (MSCI)", BLQ["b-valoracion"]["linea"] if "b-valoracion" in BLQ else "sin dato"),
                ("Treasury para un inversor en euros", BLQ["b-cobertura"]["etiqueta"] if "b-cobertura" in BLQ else "sin dato")]

    # --- 6. Táctico (1–3 meses, solo la parte especulativa)
    sc = bool(cap_c and cap_c["n"] >= 6)
    ind6_v = "SEÑAL DE REBOTE" if sc else "SIN SEÑAL"
    ind6_a = ("Capitulación a corto: posible rebote de 1–3 meses. Solo la parte especulativa." if sc else
              f"Capitulación a corto: {cap_c['n'] if cap_c else '—'} de 8 indicios de pánico (hacen falta 6).")
    ind6_ev = ("14 avisos desde 1997: a 3 meses +10,6 % de media (en un periodo cualquiera, +3,7 %), pero 4 de 14 negativos a un año.")

    INDS = [("2", "Tendencia por motor", "medio plazo · revisión mensual", "ind_tend", ind2_v, ind2_a, ind2_ev, None, False),
            ("3", "Liquidez", "6–12 meses", "ind_liq", ind3_v, ind3_a, ind3_ev, ind3_det, vc == -1),
            ("4", "Crédito", "6–12 meses", "ind_cred", ind4_v, ind4_a, ind4_ev, ind4_det, False),
            ("5", "Valoración", "10 años", "ind_val", ind5_v, ind5_a, ind5_ev, ind5_det, False),
            ("6", "Táctico", "1–3 meses · parte especulativa", "ind_tact", ind6_v, ind6_a, ind6_ev, None, sc)]
    # Ninguna etiqueta de las tarjetas sin cifra al lado (detalle o explicación con números): si no, sale en el aviso de la comprobación final
    for _k, _tit, _p, _inf, _v, _a, _ev, _det, _al in INDS:
        if _v != "sin dato" and not _det and not re.search(r"\d", f"{_v} {_a}"):
            bloques.SIN_PRUEBA.append(f"{_tit}: «{_v}»")
    VERDE, AMBAR, ROJO, GRIS = "#2e7d32", "#e0a100", "#c0392b", "#b9bec6"
    # Color de la etiqueta de cada indicador (verde favorable · ámbar a medias / esperar · rojo desfavorable · gris sin señal)
    col3 = {"FAVORABLE": "verde", "NEUTRAL": "ambar", "DESFAVORABLE": "rojo"}.get(ind3_v, "gris")
    col4 = "verde" if extremo else "rojo" if ind4_v == "SIN SEÑAL" else "gris"
    col5 = {"MUY CARA": "rojo", "CARA": "ambar", "RAZONABLE": "verde", "BARATA": "verde"}.get(val_txt, "gris")
    col6 = "verde" if sc else "rojo"
    ETQ = {"3": col3, "4": col4, "5": col5, "6": col6}
    if tend:
        ETQ["2"] = None
        v2_html = (f'<span class="etq verde">{len(en_t)} ALCISTA</span> <span class="etq ambar">{len(medias)} MIXTA</span> '
                   f'<span class="etq rojo">{len(fuera)} BAJISTA</span>')
    MED = {}
    if ecy is not None:
        MED["5"] = (svg_medidor(ecy, 0, 7, [(1.5, ROJO), (2.5, AMBAR), (7, VERDE)], marcas=[1.5, 2.5],
                                izq="muy cara", der="barata"),
                    f"ECY {fmt(ecy, 2, ' %')}{_cape_p} · por debajo de 1,5, muy cara: a ANTIFRÁGIL y el S&P 500 pasa a ANTIFRÁGIL · de 1,5 a 2,5, cara: "
                    "a ANTIFRÁGIL · por encima de 2,5, barata: al S&P 500 y ANTIFRÁGIL pasa al S&P 500 · " + _mundo_c)
    if cap_c:
        MED["6"] = (svg_medidor(cap_c["n"], 0, 8, [(6, ROJO), (8, VERDE)], marcas=[6], fmt_marca=lambda x: "6", izq="quieto", der="comprar"),
                    f"{cap_c['n']} de 8 indicios de pánico (señal con 6)")
    CARDS = {}
    for num, nom, plazo, clave_i, v, a, ev, det, alerta in INDS:
        if num == "2" and tend:
            v_html = f'<div class="v">{v2_html}</div>'
        else:
            v_html = f'<div class="v"><span class="etq {ETQ.get(num) or "gris"}">{e(v)}</span></div>'
        med_html = ""
        if num == "1" and flujos:
            med_html += (f'<div class="flujos-l"><span class="etq {"verde" if flujos["senal"] else "rojo"}">SALIDAS DE FONDOS: '
                         f'{"SÍ" if flujos["senal"] else "NO"}</span> Fed, trimestre {flujos["ult"]:%m-%Y}: {e(_con_signo(flujos["flujo"], 0, ""))} mil M$ · '
                         f'salta con salidas de más de {e(fmt(flujos["umbral"], 1))} mil M$ ({e(fmt(flujos["pct_hoy"], 2, " %"))} del patrimonio) · '
                         f'próximo dato hacia {flujos["proxima"]:%d-%m-%Y}</div>')
        if num in MED:
            med_html = f'<div class="medidor">{MED[num][0]}<div class="nota">{e(MED[num][1])}</div></div>'
        if num == "6" and cap_c:
            med_html += ('<ul class="checks">' + "".join(
                f'<li class="{"on" if ok else ""}"><span class="cb">{"✔" if ok else ""}</span>'
                f'<span class="cn">{e(nombre)}{i("cap_" + str(k_))}</span><span class="cv">{valor}</span></li>'
                for k_, (nombre, valor, ok) in enumerate(cap_c["crit"]))
                + f'</ul><div class="nota">S&amp;P 500 (fondo SPY) y VIX, cierre del {fd(format(cap_c["fecha"], "%d-%m-%Y"))}. '
                f'Activados: {cap_c["n"]} de 8; la señal salta con 6 o más el mismo día.</div>')
        if num == "6" and amp_r:
            med_html += (f'<div class="amp"><div class="t"><b>Amplitud del S&amp;P 500</b> <span class="nota">· solo consulta, no cuenta para la señal</span>'
                         f'{i("amplitud_sp")}</div><table>'
                         f'<tr><td>Valores sobre su media de 50 sesiones</td><td><b>{fmt(amp_r["m50"], 1, " %")}</b> (referencia de suelo: {AMPLITUD_SUELO} % o menos)</td></tr>'
                         f'<tr><td>Valores sobre su media de 200 sesiones</td><td>{fmt(amp_r["m200"], 1, " %")}</td></tr>'
                         f'<tr><td>Caída del S&amp;P 500 desde su máximo de 12 meses</td><td>{e(_con_signo(amp_r["caida"], 1)) if amp_r["caida"] is not None else "—"}</td></tr>'
                         f'</table><div class="nota">{e(amp_r["lect"])} Cierre del {fd(format(amp_r["fecha"], "%d-%m-%Y"))}; fuente: {e(amp_r["fuente"])} '
                         f'(índices $S5FI y $S5TH de Barchart).</div>')
            if len(amp_r["hist"]) >= 10:
                med_html += (svg_linea(amp_r["hist"], ref=AMPLITUD_SUELO) + f'<div class="nota">Valores sobre su media de 50 sesiones, histórico propio desde el '
                             f'{fd(format(amp_r["desde"], "%d-%m-%Y"))} (línea discontinua = {AMPLITUD_SUELO} %).</div>')
            med_html += '</div>'
        c_ = [f'<div class="ind {"alerta" if alerta else ""}" id="ind-{num}"><div class="t"><b>{e(nom)}</b> <span class="nota">· {e(plazo)}</span>{i(clave_i)}</div>'
              f'{v_html}{med_html}<div class="s">{e(a)}</div><div class="ev"><b>Comprobado:</b> {e(ev)}</div>']
        if det:
            c_.append('<details><summary>En qué se basa</summary><table>' + "".join(f'<tr><td>{e(k)}</td><td>{e(str(x))}</td></tr>' for k, x in det)
                      + '</table></details>')
        c_.append('</div>')
        CARDS[num] = "".join(c_)
    _i0 = len(H)
    # Detalle: tendencia por motor
    if tend:
        liq12 = None
        if ref_w is not None:
            cm_ = ref_w.resample("ME").last()
            cm_ = cm_[cm_.index <= mes_ref].dropna()
            if len(cm_) > 13:
                liq12 = (cm_.iloc[-1] / cm_.iloc[-13] - 1) * 100
        H.append(f'<h3>Tendencia por motor{i("ind_tend")}</h3>')
        H.append('<div class="explica-tabla"><p><b>Cómo se lee.</b> Cada fila es un tipo de inversión (bolsa de EE. UU., bonos, oro…), medido con un '
                 'fondo que la representa. Para cada uno se hacen dos preguntas sencillas con el último cierre semanal del mes '
                 f'({fd(format(mes_ref, "%m-%Y"))}: viernes {fd(format(f_mes_real, "%d-%m-%Y"))}, como en su comprobación):</p><ol>'
                 '<li><b>¿Está por encima de su precio medio de los últimos 10 meses?</b> Si sí (✔), el precio va hacia arriba.</li>'
                 '<li><b>¿Ha ganado en el último año más que la liquidez?</b> La liquidez (letras del Tesoro, como un depósito) ganó '
                 f'{fmt(liq12, 1, " %")} en esos 12 meses. Si el fondo ganó más (✔), ha merecido la pena tenerlo.</li></ol>'
                 '<p><b>Resultado:</b> dos ✔ = <b class="si">ALCISTA</b> → posición completa · un ✔ = <b class="medias">MIXTA</b> '
                 '(una señal sube y la otra no) → la mitad · ningún ✔ = <b class="no">BAJISTA</b> → a liquidez (no se vende en corto). Se mira una vez al mes; entre medias no se toca nada.</p>'
                 '<p class="nota">La columna del avance repite la pregunta 1 con el último cierre semanal '
                 + (f'(viernes {fd(format(f_sem, "%d-%m-%Y"))})' if f_sem is not None else '') + ': es solo un avance de cómo puede salir el '
                 'próximo cierre de mes. Las columnas en euros hacen lo mismo con el precio pasado a euros (si no cubres la divisa, es lo que '
                 'de verdad ganas o pierdes).</p></div>')
        COL = {"ALCISTA": "si", "MIXTA": "medias", "BAJISTA": "no"}
        H.append('<table class="ord"><tr><th>Tipo de inversión</th><th>Fondo que la mide</th><th>Resultado (en dólares)</th>'
                 '<th>1 · Precio frente a su media de 10 meses</th><th>Precio del último viernes '
                 + (f'({fd(format(f_sem, "%d-%m-%Y"))}) ' if f_sem is not None else '') + 'frente a esa media (avance)</th>'
                 f'<th>2 · Ganancia en 12 meses (liquidez: {fmt(liq12, 1, " %")})</th><th>Resultado (en euros)</th>'
                 '<th>1 · En euros</th><th>2 · En euros</th></tr>')
        for x in sorted(tend, key=lambda z: (-PESO[z["est"]], -z["dist"])):
            ee = x["est_eur"]
            H.append(f'<tr><td>{e(x["nombre"])}</td><td><b>{tk(x["t"])}</b></td>'
                     f'<td><b class="{COL[x["est"]]}">{x["est"]}</b></td><td>{_con_signo(x["dist"])} {"✔" if x["ok"] else "✘"}</td>'
                     f'<td>{_con_signo(x["ahora"])}</td><td>{_con_signo(x["mom"])} {"✔" if x["mom_ok"] else "✘" if x["mom_ok"] is False else ""}</td>'
                     f'<td>{"—" if ee is None else f"<b class={COL[ee]}>{ee}</b>"}</td><td>{_con_signo(x["dist_eur"])}</td>'
                     f'<td>{_con_signo(x["mom_eur"])}</td></tr>')
        H.append('</table><p class="nota">Sin volatilidad, managed futures ni anti-beta (coberturas). En euros: precio convertido con el cambio del BCE '
                 '(sin comprobación histórica propia). Si cubres la divisa, mira la columna en dólares.</p>')

    # Evolución en base 100 de los motores (comparar rendimiento y tendencia entre ellos)
    if b100 and motores:
        H.append(f'<h3>Evolución en base 100{i("base100")}</h3>')
        H.append('<div class="vista">Periodo <select id="b100-per"><option value="24">24 semanas</option>'
                 '<option value="52" selected>1 año</option><option value="156">3 años</option><option value="260">5 años</option></select>'
                 + (' · Moneda <span class="moneda"><label><input type="radio" name="b100-mon" value="usd" checked> Dólares</label> '
                    '<label><input type="radio" name="b100-mon" value="eur"> <b>En euros</b></label></span>' if b100.get("se") else
                    ' · <span class="nota">Vista en euros no disponible hoy (falta el cambio del BCE o el €STR).</span>')
                 + '</div>')
        H.append('<p class="nota" id="b100-nota-usd">Cuánto vale hoy lo que valía 100 al inicio del periodo (dividendos incluidos, en dólares). '
                 'Línea negra discontinua: letras del Tesoro (BIL). Escala logarítmica. Marca o desmarca motores o grupos enteros. '
                 '<b>TERCIO</b> (rosa): Tercio Capital A, tu fondo (no es un motor), pasado a dólares para compararlo; sus datos empiezan el 21-03-2022.</p>'
                 '<p class="nota" id="b100-nota-eur" hidden>En euros: lo que ha ganado o perdido un inversor en euros que no cubre la divisa (dividendos '
                 'incluidos). Cada precio en dólares se pasa a euros con el cambio de referencia del BCE de ese día (o el último publicado); TERCIO, '
                 'con su valor liquidativo en euros. Línea negra discontinua: liquidez en euros (€STR; antes de 10-2019, EONIA), en vez de las letras '
                 'del Tesoro. FXE (euro) queda casi plano: es el euro medido en euros. Escala logarítmica.</p>')
        grupos_presentes = [g for g in COLOR_GRUPO if any(GRUPO.get(m["t"]) == g for m in motores)]
        H.append('<div class="leyenda">' + "".join(
            f'<label><input type="checkbox" class="fg" value="{e(g)}"> <span class="chip" style="background:{COLOR_GRUPO[g]}"></span>{e(g)}</label>'
            for g in grupos_presentes) + '</div>')
        H.append('<div class="filtros">' + "".join(
            f'<label data-tip="{e(m["t"] + " · " + DESC.get(m["t"], ""))}"><input type="checkbox" class="fm" value="{m["t"]}" '
            f'data-g="{e(GRUPO.get(m["t"], ""))}"{" checked" if m["t"] == MOTOR_INICIAL else ""}> {e(m["t"])}</label>' for m in motores)
                 + (f'<label class="tercio" data-tip="Tercio Capital A (ES0174115040) · tu fondo, no es un motor: valor liquidativo diario en euros '
                    f'(fuente: {e(TERCIO_INFO.get("fuente", "Yahoo Finance"))}) pasado a dólares con el cambio del BCE para compararlo con los motores. '
                    f'Datos desde el 21-03-2022."><input type="checkbox" class="fm" value="{TERCIO_CLAVE}" checked> '
                    f'<span class="chip" style="background:{TERCIO_COLOR}"></span><b>TERCIO</b></label>' if TERCIO_CLAVE in b100["s"] else "")
                 + '</div>')
        if TERCIO_CLAVE not in b100["s"]:
            H.append('<p class="nota">Tercio Capital A: sin dato hoy (ver el detector de fallos).</p>')
        H.append('<div id="b100"><div class="b100-graf"></div><div class="b100-rank"></div></div>')

    _i1 = len(H)
    _i2 = len(H)
    D_TEND, D_CAP = H[_i0:_i1], H[_i1:_i2]
    del H[_i0:]
    GRUPOS = [("1 · Señal de compra", "Detalle de las señales que puntúan y tienen tarjeta propia: la liquidez (contexto favorable suma puntos) y el "
               "crédito (solo el estrés extremo suma). El resto de señales de compra se explican al desplegar su fila en el panel.", ["3", "4"], []),
              ("2 · Contexto", "Valoración: decide cada mes dónde va el dinero (S&P 500 o ANTIFRÁGIL; ver «INSTRUCCIONES»). Capitulación a corto: "
               "solo la parte especulativa, rebotes de 1 a 3 meses.", ["5", "6"], D_CAP),
              ("Consulta · Tendencia por motor", "Resto de motores: cada mes, posición completa, la mitad o liquidez según su tendencia. No influye en "
               "la puntuación.", ["2"], D_TEND)]
    # ---- Panel de señales: qué se cumple y qué no, de un vistazo
    # Puntuación de compra sobre 100: peso de cada señal según su eficacia (1998–2026; capitulación a corto y veto, aparte)
    PESOS_P = {"Salidas de fondos (Fed)": 29, "Estrés de crédito extremo": 14, "Precio cerca de su media de 200 semanas": 14,
               "Crédito girando a la baja desde un pico": 12, "Liquidez": 12, "Capitulación a largo": 10, "VIX vuelve a contango": 5,
               "Confirmación (S&P 500 sobre su media de 40 sem.)": 4, "RSI semanal en sobreventa": 0}
    PUNT = []
    PUNT_FALTA = []      # (señal, peso) de las señales con puntos que hoy no se pueden comprobar

    def TRAMO_PUNT(x):     # resultado histórico de cada franja de puntuación (1998–2026, comprobación 22)
        if x < 20:
            return ("Entre 0 y 19, históricamente: S&P 500 +7 % a 12 meses, años negativos 29 %, caídas de más del 10 % en 12 meses 38 %"
                    + (" (con 0 puntos exactos: −1 %, 57 % y 59 %)." if x <= 0 else "."))
        if x < 30:
            return "Entre 20 y 29, históricamente: +11 % a 12 meses, años negativos 18 %, caídas de más del 10 % en 12 meses 30 %."
        if x < 40:
            return "Entre 30 y 39, históricamente: +13 % a 12 meses, años negativos 11 %, caídas de más del 10 % en 12 meses 37 %."
        if x < 60:
            return "Entre 40 y 59, históricamente: +22 % a 12 meses, años negativos 10 %, caídas de más del 10 % en 12 meses 7 %."
        return "Con 60 o más, históricamente: +22 % a 12 meses y +40 % a 3 años, sin años negativos ni caídas de más del 10 % (44 semanas)."

    def fila_p(plazo, nombre, estado, txt, efecto, ancla, compra=False, det=None):
        # estado: True (se cumple), False (no), o una clase de color ("rojo", "ambar", "verde") para las que no son sí/no
        if estado is True:
            ico, cls = "✔", ("compra" if compra else "si")
        elif estado is False:
            ico, cls = "✘", "no"
        elif estado is None:                       # sin dato: no se puede decir ni sí ni no
            ico, cls = "?", "gris"
        else:
            ico, cls = "●", estado
        if nombre in PESOS_P:
            peso = PESOS_P[nombre]
            if (vc is None) if nombre == "Liquidez" else (estado is None):
                PUNT_FALTA.append((nombre, peso))
                c_pts = f'<td class="p-pts">? / {peso}</td>'
            else:
                gan = peso if (vc == 1 if nombre == "Liquidez" else estado is True) else 0
                PUNT.append(gan)
                c_pts = f'<td class="p-pts">{fmt(gan, 0)} / {peso}</td>'
        else:
            c_pts = '<td class="p-pts nota">aparte</td>'
        enl = f'<a href="#{ancla}">{e(nombre)}</a>' if ancla else e(nombre)
        return (f'<tr class="p-{cls}"><td>{plazo}</td><td>{enl}</td>' + c_pts
                + (f'<td class="p-est"><details class="p-det"><summary><span class="p-ico">{ico}</span> {e(txt)}</summary>{det}</details></td>' if det else
                 f'<td class="p-est"><span class="p-ico">{ico}</span> {e(txt)}</td>') + f'<td>{e(efecto)}</td></tr>', nombre, f"{ico} {txt}", cls)
    filas_p = []
    if flujos:
        filas_p.append(fila_p("Largo", "Salidas de fondos (Fed)", flujos["senal"],
                              f"{_con_signo(flujos['flujo'], 0, '')} mil M$ ({flujos['ult']:%m-%Y}; salta con −{fmt(flujos['umbral'], 0)})",
                              "Señal de suelo", None, True,
                              f'<p>Compras netas de acciones de los fondos de inversión y ETF de EE. UU. en el trimestre (Reserva Federal, cuentas '
                              f'financieras Z.1; se publica unas 10 semanas después del cierre). Salta con salidas de más de {fmt(flujos["umbral"], 1)} mil M$ '
                              f'(20 mil M$ de diciembre de 2018 actualizados con la inflación), hoy el {fmt(flujos["pct_hoy"], 2, " %")} del patrimonio en '
                              f'bolsa de esos fondos. Próxima publicación hacia el {flujos["proxima"]:%d-%m-%Y}.</p><p>Veces que saltó: '
                              + " · ".join(f"{f:%m-%Y} ({_con_signo(v, 0, '')} mil M$; umbral {fmt(u, 1)} = {fmt(p_, 2, ' %')})" for f, v, u, p_ in flujos["casos"])
                              + '. Desde la publicación, S&amp;P 500 +13 % a 6 meses y +20 % a 12, sin caídas de más del 10 % en esos 6 meses.</p>'))
    else:
        filas_p.append(fila_p("Largo", "Salidas de fondos (Fed)", None, "sin dato: no se pudieron calcular los flujos de la Fed Z.1 (ver el detector de fallos)",
                              "Señal de suelo", None, True))
    det_cap = ('<p>El <b>sentimiento</b> va de 0 (pánico y bolsa barata) a 100 (euforia y bolsa cara). Es la media de tres percentiles, '
               'cada uno frente a toda su historia:</p><ul>'
               f'<li><b>Valoración:</b> {fmt(p_ecy, 0)} (100 − percentil del ECY de Shiller: cuanto más cara la bolsa, más alto).</li>'
               f'<li><b>Calma:</b> {fmt(p_calma, 0)} (100 − percentil del VIX semanal: cuanto menos miedo, más alto).</li>'
               f'<li><b>Distancia a la media de 200 semanas:</b> {fmt(p_dist, 0)} (percentil de cuánto está el S&amp;P 500 por encima de '
               'esa media: cuanto más estirado, más alto).</li></ul>'
               f'<p>Media: <b>{fmt(sent_ecy, 0)}</b> (calculada con las cifras sin redondear). La señal salta con la media <b>por debajo de 20</b>. '
               'Umbral fijado antes de comprobarlo (22-11-2026); en esa comprobación sus avisos fueron positivos a 3–5 años 4 de 4 veces, aunque pueden llegar con un 30–40 % de caída aún por delante (2008).</p>')
    filas_p.append(fila_p("Largo", "Capitulación a largo", bool(cap_l) if sent_ecy is not None else None,
                          f"sentimiento {fmt(sent_ecy, 0)} (salta por debajo de 20)" if sent_ecy is not None else "sin dato (falta el ECY, el VIX o el precio del S&P 500)",
                          "Señal de suelo", None, True, det_cap))
    # Las 4 señales de la entrada, cada una con su peso (comprobación 21)
    pu_ = c_spy["pu"] if c_spy else {"ma200": None, "dist": None, "rsi": None, "rsi_v": None}
    filas_p.append(fila_p("Largo", "Precio cerca de su media de 200 semanas", bool(pu_["ma200"]) if c_spy else None,
                          f"S&P 500 a {fmt(pu_['dist'], 1, ' %')} de ella (cuenta si ha estado a menos de un 5 % en las últimas 13 semanas)",
                          "Señal de suelo", None, True,
                          '<p>El S&amp;P 500 ha estado, en alguna de las últimas 13 semanas, a menos de un 5 % por encima de su media de 200 semanas '
                          '(unos 4 años), o por debajo. Es la zona donde suelen formarse los suelos de los mercados bajistas.</p>'
                          '<p>Comprobación (1998–2026): con la señal activa, resultado ideal el 66 % de las semanas frente al 54 % de una semana '
                          'cualquiera; S&amp;P 500 +44 % a 3 años frente a +31 %.</p>'))
    filas_p.append(fila_p("Largo", "Crédito girando a la baja desde un pico", None if comun["credito"] is None else bool(comun["credito"]),
                          "diferencial Baa tras un pico (cuenta si se ha dado en las últimas 13 semanas)", "Señal de suelo", None, True,
                          '<p>El diferencial de los bonos corporativos Baa frente al Tesoro subió al menos un 40 % sobre su mínimo del año anterior '
                          '(estrés de crédito) y ya ha bajado un 15 % desde ese pico, con su media de 4 semanas por debajo de la de 13: el estrés '
                          'empieza a remitir.</p><p>Comprobación (1998–2026): resultado ideal el 65 % de las semanas frente al 54 %; con la señal, '
                          'caídas de más del 10 % en los 12 meses siguientes solo el 19 % de las veces (33 % con la media de 200 semanas).</p>'))
    filas_p.append(fila_p("Largo", "VIX vuelve a contango", None if comun["vix"] is None else bool(comun["vix"]),
                          f"VIX/VIX3M {fmt(comun['ratio_vix'], 2)} (cuenta si se ha dado en las últimas 13 semanas)", "Señal de suelo", None, True,
                          '<p>Tras estar invertido (VIX por encima del VIX a 3 meses: miedo inmediato), el VIX pasa dos semanas seguidas por debajo '
                          'de 0,95 del VIX a 3 meses: el miedo inmediato se ha calmado.</p><p>Comprobación (desde 2009, cuando empieza el VIX a 3 meses): '
                          'resultado ideal el 74 % de las semanas frente al 70 %; años negativos el 7 %.</p>'))
    filas_p.append(fila_p("Largo", "RSI semanal en sobreventa", bool(pu_["rsi"]) if c_spy else None,
                          f"RSI {fmt(pu_['rsi_v'], 0)} (cuenta si ha estado por debajo de 30 en las últimas 13 semanas)", "Sin peso en la puntuación",
                          None, True,
                          '<p>El RSI semanal del S&amp;P 500 ha bajado de 30 en las últimas 13 semanas: caída muy rápida.</p>'
                          '<p>Comprobación (1998–2026): después subió mucho (+18 % a 12 meses de media), pero la mitad de las veces con otra caída '
                          'de más del 10 % por el camino. Con el criterio de resultado ideal no mejora a una semana cualquiera (50 % frente a 54 %), '
                          'así que no suma puntos.</p>'))
    filas_p.append(fila_p("Largo", "Confirmación (S&P 500 sobre su media de 40 sem.)", bool(tend_ok) if dist40 is not None else None,
                          _con_signo(dist40) if dist40 is not None else "sin dato (falta el precio del S&P 500)",
                          "Tendencia a favor", None))
    col_v = {"MUY CARA": "rojo", "CARA": "ambar", "RAZONABLE": "verde", "BARATA": "verde"}.get(val_txt, "gris")
    dca_si = bool(ecy is not None and ecy > 2.5)
    situ_v = ("sin dato" if ecy is None else "bolsa barata" if ecy > 2.5 else "bolsa cara" if ecy >= 1.5 else "bolsa muy cara")
    filas_p.append(fila_p("Largo", "Valoración (ECY)", col_v, f"ECY {fmt(ecy, 2, ' %')}{_cape_p}: {situ_v}" + (
                              ": al S&P 500 y ANTIFRÁGIL → S&P 500" if dca_si else ": a ANTIFRÁGIL y S&P 500 → ANTIFRÁGIL"
                              if (ecy is not None and ecy < 1.5) else ": a ANTIFRÁGIL; el S&P 500 se mantiene" if ecy is not None else "") + " · " + _mundo_c,
                          "Decide dónde va el dinero cada mes", "ind-5", False,
                          '<p>Se mira el primer viernes de cada mes (ver «INSTRUCCIONES»):</p><ul>'
                          '<li><b>Bolsa barata</b> (ECY por encima de 2,5): las aportaciones a la indexación (con puntuación de 40 o más, se adelanta la siguiente) y '
                          'ANTIFRÁGIL pasa al S&amp;P 500 en 6 meses.</li>'
                          '<li><b>Bolsa cara</b> (1,5–2,5): las aportaciones a ANTIFRÁGIL; el S&amp;P 500 se mantiene.</li>'
                          '<li><b>Bolsa muy cara</b> (por debajo de 1,5): las aportaciones a ANTIFRÁGIL y el S&amp;P 500 pasa a ANTIFRÁGIL en 6 meses.</li></ul>'
                          '<p>Con la cartera vendida por un aviso de venta, la valoración no cuenta hasta terminar la recompra.</p>'))
    filas_p.append(fila_p("Medio", "Liquidez", {1: "verde", 0: "ambar", -1: "rojo"}.get(vc, "gris"), ind3_v.lower(),
                          "Entorno favorable (suma puntos si es favorable)", "ind-3"))
    filas_p.append(fila_p("Medio", "Estrés de crédito extremo",
                          bool(extremo) if (baa_w is not None and len(baa_w) > 45 and ratio_vix_w is not None) else None,
                          f"Baa {'sube' if baa_w is not None and baa_w.iloc[-1] > baa_w.iloc[-14] else 'no sube'} en 13 sem. · VIX/VIX3M "
                          f"{fmt(ratio_vix_w.iloc[-1], 2) if ratio_vix_w is not None else '—'}", "Señal de suelo", "ind-4", True))
    filas_p.append(fila_p("Corto", "Capitulación a corto", bool(sc) if cap_c else None, f"{cap_c['n'] if cap_c else '—'} de 8 indicios (salta con 6)",
                          "Rebote 1–3 meses (parte especulativa)", "ind-6", True))
    # Aviso de venta: regla de Sahm en tiempo real + S&P 500 bajo su media de 40 semanas. Desde el 10-12-2026 es regla de la estrategia (antes, solo consulta: decisión del autor, 07-12-2026;
    # comprobaciones 29–32: ninguna puntuación de salida superó la prueba fuera de muestra; esta es la regla de la literatura que mejor salió)
    sahm_s = fr.get("SAHMREALTIME")
    sahm_v = float(sahm_s.iloc[-1]) if sahm_s is not None and len(sahm_s) else None
    sahm_seg = SEGUNDA_IDS.get("SAHMREALTIME")        # hoy viene de la segunda fuente (BLS): su cifra puede diferir hasta SAHM_MARGEN
    sahm_dudosa = bool(sahm_seg and sahm_v is not None and abs(sahm_v - 0.5) <= SAHM_MARGEN)
    if sahm_dudosa:
        sahm_v = None                                  # ni sí ni no: con esa diferencia posible, la segunda fuente no decide
    # Aviso de venta: True / False / None (no se puede comprobar: falta un dato y el otro no lo descarta)
    if dist40 is not None and tend_ok:
        aviso_v = False
    elif sahm_v is not None and sahm_v < 0.5:
        aviso_v = False
    elif sahm_v is None or dist40 is None:
        aviso_v = None
    else:
        aviso_v = True
    falta_av = ", ".join(x for x, f_ in (("la regla de Sahm" + (f": la de FRED no se pudo descargar y la calculada con el paro del BLS da {fmt(float(sahm_s.iloc[-1]), 2)}, a menos de "
                                                                  f"{fmt(SAHM_MARGEN, 2)} de 0,5" if sahm_dudosa else ""), sahm_v is None),
                                         ("el precio del S&P 500", dist40 is None)) if f_)
    txt_sahm = (f"Sahm {fmt(sahm_v, 2)} ({sahm_s.index[-1]:%m-%Y}; salta con 0,5)" if sahm_v is not None else
                f"Sahm {fmt(float(sahm_s.iloc[-1]), 2)} calculada con el paro del BLS (no es la de FRED): a menos de {fmt(SAHM_MARGEN, 2)} de 0,5, no se puede comprobar" if sahm_dudosa else "Sahm sin dato")
    if sahm_seg and sahm_v is not None:
        txt_sahm += f" [NO es la de FRED (hoy no se pudo descargar): {sahm_seg[0]}; {sahm_seg[1]}]"
    # Distancia hasta el aviso (petición del autor, 22-12-2026): solo informativa, no cambia ninguna regla
    dist_sahm = sahm_distancia(sahm_v)
    txt_dist = f"para que llegue, el paro (media de 3 meses) tendría que subir al menos {fmt(dist_sahm, 2)} puntos porcentuales" if dist_sahm is not None else ""
    det_venta = ('<p>Salta cuando se cumplen <b>las dos</b> a la vez: la <b>regla de Sahm</b> en tiempo real llega a 0,5 (la media de 3 meses del paro '
                 'de EE. UU. sube medio punto sobre su mínimo de los 12 meses anteriores: suele marcar el inicio de una recesión) y el '
                 '<b>S&amp;P 500 cierra la semana por debajo de su media de 40 semanas</b>.</p>'
                 + (f'<p><b>Cuánto falta:</b> la media de 3 meses del paro de EE. UU. tendría que subir al menos <b>{fmt(dist_sahm, 2)} puntos porcentuales</b> desde su nivel '
                    f'actual para que la regla de Sahm llegue a 0,5 (dato de {sahm_s.index[-1]:%m-%Y}). Al ser una media de 3 meses, una subida del paro tarda '
                    '3 meses en contar entera. Es solo informativo: no anticipa una recesión ni cambia la regla.</p>' if dist_sahm is not None else '') +
                 '<p>Comprobación (1998–2026): vender al saltar y recomprar con la puntuación de compra en 40 o más daba un 11,0 % anual frente '
                 'al 9,05 % de comprar y mantener, con una caída máxima del −32 % frente al −55 %, fuera de la bolsa el 11 % del tiempo. Acertó en '
                 '2001 y 2008; falsas alarmas en 2010 y 2020 (costaron poco). Desde 2012, casi igual que comprar y mantener (14,0 % frente a 14,4 %).</p>'
                 '<p><b>Si coincide con una señal de compra (puntuación de 40 o más), no se vende</b> (decisión del autor, 08-12-2026): por la asimetría de la '
                 'bolsa manda la compra.</p>'
                 '<p><b>En la estrategia</b> (10-12-2026; bloque fijo, 21-12-2026): vender la mitad de la indexación (a ANTIFRÁGIL, primero al bloque que menos pese) y la otra mitad '
                 'si el aviso sigue 4 semanas después; ANTIFRÁGIL y el bloque fijo (Tercio y Gamma Global) no se venden. Resultados en «INSTRUCCIONES».</p>'
                 '<p><b>Solo dos aciertos grandes (2001 y 2008): no es una prueba.</b> No suma ni resta puntos. Ninguna puntuación de salida superó '
                 'la prueba fuera de muestra.</p>')
    filas_p.append(fila_p("Venta", "Aviso de venta (Sahm + tendencia rota)", "rojo" if aviso_v else (None if aviso_v is None else False),
                          f"{txt_sahm} · " + (f"{txt_dist} · " if txt_dist else "") + "S&P 500 "
                          + (f"{_con_signo(dist40)} respecto a su media de 40 sem." if dist40 is not None else "sin dato")
                          + (f" · NO SE PUEDE COMPROBAR: falta {falta_av}" if aviso_v is None else ""),
                          "Vender la indexación en dos mitades (no el bloque fijo)", None, False, det_venta))
    if txt_dist:     # la distancia sale de la propia cifra de Sahm: no se cuenta como otro cambio en «cambios desde la semana anterior»
        filas_p[-1] = filas_p[-1][:2] + (filas_p[-1][2].replace(f"{txt_dist} · ", ""),) + filas_p[-1][3:]
    # Conclusión «Hoy»: lo que dicen las INSTRUCCIONES (10-12-2026)
    punt = round(sum(PUNT))
    punt_max = punt + sum(p_ for _, p_ in PUNT_FALTA)
    # señal de compra: True / False / None (faltan señales que podrían llevarla a 40 o más)
    compra = True if punt >= 40 else (False if punt_max < 40 else None)
    falta_c = ", ".join(n_ for n_, _ in PUNT_FALTA)
    extra_si = bool(dca_si and compra is True)
    if ecy is None:
        c_idx = "valoración sin dato"
    elif dca_si:
        c_idx = "bolsa barata: las aportaciones a la indexación y ANTIFRÁGIL pasa al S&P 500 (1/6 al mes)"
    elif ecy < 1.5:
        c_idx = "bolsa muy cara: las aportaciones a ANTIFRÁGIL y el S&P 500 pasa a ANTIFRÁGIL (1/6 al mes)"
    else:
        c_idx = "bolsa cara: las aportaciones a ANTIFRÁGIL; el S&P 500 se mantiene"
    partes_c = [c_idx, f"adelantar la siguiente aportación: {'SÍ (bolsa barata y puntuación de 40 o más)' if extra_si else 'no'}"]
    if dca_si and punt >= 50:
        partes_c.append("CHOLLAZO: vender la mitad de Gamma Global (a la indexación)")
    if extremo:
        partes_c.append("estrés de crédito extremo (señal de suelo)")
    partes_c.append("parte especulativa: rebote (capitulación a corto)" if sc else "nada en la parte especulativa")
    if aviso_v is None:
        partes_c.append(f"aviso de venta: NO SE PUEDE COMPROBAR (falta {falta_av})")
    elif aviso_v:
        partes_c.append("aviso de venta anulado: coincide con señal de compra" if compra is True else
                        "AVISO DE VENTA activo: vender la mitad de la indexación (no el bloque fijo)" if compra is False else
                        f"AVISO DE VENTA activo, pero NO SE PUEDE SABER si hay señal de compra (faltan: {falta_c})")
    if compra is None:
        partes_c.append(f"señal de compra: NO SE PUEDE SABER (puntuación {punt} sin {falta_c}, que podrían llevarla hasta {punt_max})")
    # Qué ha cambiado (frente a la foto de hace al menos 6 días)
    foto = {n: [c, t] for _, n, t, c in filas_p}
    cambios, cambios_cifra, ref_foto = [], [], None
    ruta_f = os.path.join(CARPETA_DATOS, "panel_fotos.json")
    try:
        fotos = json.load(open(ruta_f, encoding="utf-8")) if os.path.exists(ruta_f) else {}
        previas = sorted(k for k in fotos if pd.Timestamp(k) <= HOY - pd.Timedelta(days=6))
        if previas:
            ref_foto = previas[-1]
            for n, (c, t) in foto.items():
                v0 = fotos[ref_foto].get(n)
                if v0 is not None and v0[0] != c:
                    cambios.append(f"{n}: {v0[1]} → {t}")
                elif v0 is not None and v0[1] != t:
                    cambios_cifra.append(f"{n}: {v0[1].lstrip('✔✘●? ')} → {t.lstrip('✔✘●? ')}")
        fotos[f"{HOY:%Y-%m-%d}"] = foto
        fotos = {k: fotos[k] for k in sorted(fotos)[-60:]}
        os.makedirs(CARPETA_DATOS, exist_ok=True)
        json.dump(fotos, open(ruta_f, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    except Exception as ex:  # noqa
        AVISOS.append(("Panel de señales", f"no se pudo comparar con la semana anterior: {str(ex)[:80]}",
                       "SIN COMPARACIÓN con la semana anterior"))
    # Estrategia fijada (10-12-2026): paso progresivo entre ANTIFRÁGIL y el S&P 500. Qué toca este mes,
    # en orden lógico: de bolsa barata (con señal de compra) a bolsa muy cara, y después aviso de venta y recompra
    vende_hoy = bool(aviso_v is True and compra is False)

    # ===== REGISTRO DE ACIERTOS EN VIVO (petición del autor, 18-12-2026): lo que decía la web cada día y qué hizo después el S&P 500.
    # Es la única comprobación con datos que no existían al fijar las reglas. Una fila por cierre del S&P 500 (la última lectura de ese cierre).
    def registro_vivo():
        ruta_ = os.path.join(CARPETA_DATOS, "registro_vivo.csv")
        spy_ = BRUTO.get("SPY")
        if spy_ is not None and not SESION_CERRADA:
            spy_ = spy_[spy_.index < HOY_NY]
        if spy_ is None or not len(spy_.dropna()):
            return None, "sin precio del S&P 500 hoy: no se apunta el día"
        cierre_ = spy_.dropna().index[-1]
        fila_ = {"datos_hasta": f"{cierre_:%Y-%m-%d}", "leida": f"{AHORA_MADRID:%Y-%m-%d %H:%M}", "puntuacion": punt,
                 "compra": "" if compra is None else int(bool(compra)), "aviso_venta": "" if aviso_v is None else int(bool(aviso_v)),
                 "vende": int(vende_hoy), "ecy": "" if ecy is None else round(float(ecy), 3), "bolsa_barata": int(dca_si),
                 "extra": int(extra_si)}
        for _, n_, _t, c_ in filas_p:
            n_a = "".join(ch_ for ch_ in __import__("unicodedata").normalize("NFKD", n_.lower()) if ord(ch_) < 128)
            fila_["e_" + re.sub(r"[^a-z0-9]+", "_", n_a).strip("_")[:30]] = c_
        reg_ = pd.read_csv(ruta_, dtype=str) if os.path.exists(ruta_) else pd.DataFrame()
        if len(reg_) and "datos_hasta" in reg_.columns:
            reg_ = reg_[reg_["datos_hasta"] != fila_["datos_hasta"]]
        reg_ = pd.concat([reg_, pd.DataFrame([{k_: str(v_) for k_, v_ in fila_.items()}])], ignore_index=True).sort_values("datos_hasta")
        os.makedirs(CARPETA_DATOS, exist_ok=True)
        reg_.to_csv(ruta_, index=False)
        return reg_, None

    def evaluar_vivo(reg_):
        # Rentabilidad del S&P 500 con dividendos (SPY ajustado, privado/precios_tiingo.csv) 1, 3, 6 y 12 meses después de cada cierre registrado
        px_ = pd.read_csv(archivo.ruta("precios_tiingo.csv"), parse_dates=["fecha"])
        px_ = px_[px_["ticker"] == "SPY"].set_index("fecha").sort_index()["adj"].astype(float)
        d_ = reg_.copy()
        d_["f"] = pd.to_datetime(d_["datos_hasta"])
        d_["p"] = pd.to_numeric(d_["puntuacion"], errors="coerce")
        HOR = [("1 mes", 1), ("3 meses", 3), ("6 meses", 6), ("12 meses", 12)]
        for etq_, m_ in HOR:
            vals_ = []
            for f_ in d_["f"]:
                obj_ = f_ + pd.DateOffset(months=m_)
                if f_ not in px_.index or px_.index[-1] < obj_:
                    vals_.append(np.nan)
                else:
                    vals_.append(float(px_[px_.index >= obj_].iloc[0] / px_[f_] - 1))
            d_[etq_] = vals_
        grupos_ = [("Todos los días registrados", d_["p"].notna()),
                   ("Puntuación de compra 40 o más (señal de compra)", d_["p"] >= 40),
                   ("Puntuación 30–39", (d_["p"] >= 30) & (d_["p"] < 40)),
                   ("Puntuación 0–29", d_["p"] < 30),
                   ("Aviso de venta activo", d_["aviso_venta"] == "1"),
                   ("Bolsa barata (ECY por encima de 2,5)", d_["bolsa_barata"] == "1"),
                   ("Bolsa cara o muy cara (ECY 2,5 o menos)", d_["bolsa_barata"] == "0")]
        tabla_ = []
        for nom_, m_ in grupos_:
            g_ = d_[m_.fillna(False)]
            celdas_ = []
            for etq_, _ in HOR:
                v_ = g_[etq_].dropna()
                celdas_.append((len(v_), float(v_.mean()) if len(v_) else None, float((v_ > 0).mean()) if len(v_) else None))
            tabla_.append((nom_, len(g_), celdas_))
        primero_ = d_["f"].min()
        return tabla_, primero_, len(d_), HOR

    VIVO_TXT, VIVO_HTML = [], ""
    try:
        reg_v, err_v = registro_vivo()
        if reg_v is None:
            raise RuntimeError(err_v)
        tab_v, ini_v, n_v, HOR_v = evaluar_vivo(reg_v)
        prox_v = ini_v + pd.DateOffset(months=1)
        VIVO_TXT.append(f"REGISTRO DE ACIERTOS EN VIVO (lo que decía la web cada día frente a lo que hizo después el S&P 500 con dividendos): "
                        f"{n_v} {'cierre registrado' if n_v == 1 else 'cierres registrados'} desde el {ini_v:%d-%m-%Y}. Es la única prueba con datos que no existían al fijar las reglas.")
        hay_v = any(c_[0] for _, _, cs_ in tab_v for c_ in cs_)
        if not hay_v:
            VIVO_TXT.append(f"  · Aún no hay resultados: el primero (a 1 mes) estará a partir del {prox_v:%d-%m-%Y}. Hasta tener muchos casos, "
                            "no permite sacar conclusiones.")
        for nom_, n_g, cs_ in tab_v:
            if not n_g:
                continue
            partes_ = [f"{etq_}: " + (f"{fmt(100 * c_[1], 1, ' %')} de media, positivo el {fmt(100 * c_[2], 0, ' %')} ({c_[0]} casos)" if c_[0] else "sin resultado aún")
                       for (etq_, _), c_ in zip(HOR_v, cs_)]
            VIVO_TXT.append(f"  · {nom_} ({n_g} {'día' if n_g == 1 else 'días'}): " + " · ".join(partes_))
        filas_v = "".join(
            f"<tr><td>{e(nom_)}</td><td>{n_g}</td>" + "".join(
                (f"<td>{fmt(100 * c_[1], 1, ' %')}<br><span class='nota'>positivo {fmt(100 * c_[2], 0, ' %')} · {c_[0]} casos</span></td>" if c_[0]
                 else "<td class='nota'>—</td>") for c_ in cs_) + "</tr>"
            for nom_, n_g, cs_ in tab_v if n_g)
        VIVO_HTML = (f'<h2>Registro de aciertos en vivo{i("vivo")}</h2><p class="nota">Lo que decía la web cada día frente a lo que hizo después el '
                     f'S&amp;P 500 (con dividendos). {n_v} {'cierre registrado' if n_v == 1 else 'cierres registrados'} desde el {fd(format(ini_v, "%d-%m-%Y"))}.'
                     + (f' Aún no hay resultados: el primero (a 1 mes) estará a partir del {fd(format(prox_v, "%d-%m-%Y"))}.' if not hay_v else '')
                     + '</p><table><tr><th>Lo que decía la web</th><th>Días</th>' + "".join(f"<th>{etq_} después</th>" for etq_, _ in HOR_v)
                     + '</tr>' + filas_v + '</table><p class="nota">Con pocos casos no se puede concluir nada: hacen falta años y varios '
                     'episodios de cada señal.</p>')
    except Exception as ex_:
        VIVO_TXT = [f"REGISTRO DE ACIERTOS EN VIVO: no se pudo actualizar hoy ({str(ex_)[:120]})."]
        VIVO_HTML = f'<h2>Registro de aciertos en vivo</h2><p class="nota">No se pudo actualizar hoy ({e(str(ex_)[:120])}).</p>'
        AVISOS.append(("Registro de aciertos en vivo", f"no se pudo actualizar: {str(ex_)[:80]}", "SIN ACTUALIZAR"))

    # ===== ÚLTIMA COMPROBACIÓN HISTÓRICA (la hace a mano el botón «Repetir la comprobación»: workflow comprobacion.yml)
    URL_COMP = "https://github.com/PabloJaca89/diagnosticador/actions/workflows/comprobacion.yml"
    COMP_TXT, COMP_HTML = [], ""
    try:
        cj_ = json.load(open(os.path.join(CARPETA_WEB, "comprobacion.json"), encoding="utf-8"))
        res_ = ("ATENCIÓN: " + " ".join(cj_["avisos"])) if cj_.get("avisos") else "todo en orden: ninguna señal que suma puntos ha dejado de funcionar."
        COMP_TXT.append(f"ÚLTIMA COMPROBACIÓN HISTÓRICA DE LAS SEÑALES: hecha el {cj_['hecha_txt']}, con datos hasta el cierre del "
                        f"{cj_['datos_hasta_txt']}: {res_} Detalle: https://pablojaca89.github.io/diagnosticador/comprobacion.html")
        COMP_HTML = (f'<p>Última: <b>{e(cj_["hecha_txt"])}</b>, con datos hasta el cierre del {e(cj_["datos_hasta_txt"])}: '
                     f'<span class="{"det-web mal" if cj_.get("avisos") else "det-web bien"}">{e(res_)}</span> '
                     f'<a href="comprobacion.html">Ver la comprobación</a>.</p>')
    except FileNotFoundError:
        COMP_TXT.append("ÚLTIMA COMPROBACIÓN HISTÓRICA DE LAS SEÑALES: todavía no se ha hecho ninguna con el botón.")
        COMP_HTML = '<p>Todavía no se ha hecho ninguna con el botón.</p>'
    except Exception as ex_:
        COMP_TXT.append(f"ÚLTIMA COMPROBACIÓN HISTÓRICA DE LAS SEÑALES: no se pudo leer ({str(ex_)[:80]}).")
        COMP_HTML = f'<p>No se pudo leer la última comprobación ({e(str(ex_)[:80])}).</p>'
    COMP_HTML = (f'<h2>Comprobación histórica de las señales{i("comprobacion")}</h2>' + COMP_HTML
                 + f'<p class="nota"><a href="{URL_COMP}" target="_blank" rel="noopener"><b>Repetir la comprobación</b></a>: abre GitHub '
                 '(hay que tener la sesión iniciada); pulsar «Run workflow» y otra vez «Run workflow». En unos 5–15 minutos el resultado aparece en '
                 '<a href="comprobacion.html">comprobacion.html</a> (aquí, en la próxima actualización). Como mucho una vez al día; no gasta '
                 'consultas de Tiingo ni de Yahoo (12 series de FRED, 2 archivos de Cboe y 1 de Shiller).</p>')
    _ecy_t = (fmt(ecy, 2) + _cape_p) if ecy is not None else "sin dato"
    _sahm_t = fmt(sahm_v, 2) if sahm_v is not None else "sin dato"
    _d40_t = (f"{abs(dist40):.1f}".replace(".", ",") + " % " + ("por encima" if dist40 >= 0 else "por debajo")) if dist40 is not None else "sin dato"
    EST_HOY = dudas.aportacion_hoy(HOY, ecy, _ecy_t, punt, extra_si) + [
               ("Paso de ANTIFRÁGIL al S&P 500",
                "SÍ, el tramo de este mes: pasar al S&P 500 1/6 de lo que había en ANTIFRÁGIL el mes en que empezó el paso "
                "(si empieza este mes, 1/6 de lo que hay ahora; en total, 6 meses; menos de 1.001 €: este mes nada y se acumula al siguiente). El bloque fijo se queda." if dca_si else
                f"no: solo con bolsa barata (ECY por encima de 2,5); ahora ECY {_ecy_t}. ANTIFRÁGIL se queda como está; "
                "si ya habías empezado el paso, se pausa."),
               ("Paso del S&P 500 a ANTIFRÁGIL (solo por valoración, 1/6 al mes)",
                f"SÍ, el tramo de este mes: bolsa muy cara (ECY {_ecy_t}, por debajo de 1,5). Pasar a ANTIFRÁGIL 1/6 de lo que había en el S&P 500 "
                "el mes en que empezó el paso (si empieza este mes, 1/6 de lo que hay ahora; en total, 6 meses; menos de 1.001 €: este mes nada y se "
                "acumula al siguiente; si ya no queda S&P 500, no hay nada que hacer). Si vendiste Gamma Global en un chollazo y aún no está en su 10 %, "
                "lo que sale de la indexación completa primero Gamma Global; el resto, a ANTIFRÁGIL."
                if (ecy is not None and ecy < 1.5) else
                f"no: solo con bolsa muy cara (ECY por debajo de 1,5); ahora ECY {_ecy_t}. Lo que tengas en el S&P 500 se queda; si ya habías "
                "empezado el paso, se pausa."),
               ("Venta del S&P 500 y ACWI (solo por la señal de venta, 2 mitades; el bloque fijo no se vende)",
                f"SÍ, hay aviso de venta (Sahm {_sahm_t} y S&P 500 {_d40_t} de su media de 40 semanas) sin señal de compra: vender la MITAD del "
                "S&P 500 y del ACWI que tengas (a ANTIFRÁGIL, primero al bloque que menos pese); la otra mitad, si dentro de 4 semanas el aviso "
                "sigue activo. ANTIFRÁGIL, Tercio y Gamma Global no se venden. Si no tienes indexación, no hay nada que vender." if vende_hoy else
                (f"no: hay aviso de venta (Sahm {_sahm_t} y S&P 500 {_d40_t} de su media de 40 semanas), pero coincide con señal de compra "
                 f"(puntuación {punt}) y nunca se vende con señal de compra. Se mantiene todo." if aviso_v else
                 f"no: no hay aviso de venta (hace falta Sahm de 0,5 o más y el S&P 500 bajo su media de 40 semanas; ahora Sahm {_sahm_t} y "
                 f"S&P 500 {_d40_t} de su media). La indexación que tengas se mantiene.")),
               ("Recompra del S&P 500 (solo después de una venta por aviso de venta)",
                f"SÍ, si vendiste el S&P 500 por un aviso de venta y aún no has recomprado: hay señal de compra (puntuación {punt}) sin aviso de venta. "
                "Compra S&P hasta 33 % (un tercio de lo que está fuera: ANTIFRÁGIL y lo vendido); a las 4 semanas, compra S&P "
                "hasta 66 %; a las 8, compra S&P hasta 100 % (si no salta el aviso de venta). Si no vendiste, no hay nada que recomprar y esto no te afecta." if (compra is True and not vende_hoy) else
                f"no: no hay señal de compra (puntuación {punt}" + (f", incompleta: como mucho {punt_max}" if PUNT_FALTA else "") + "; hace falta 40 o más). Solo afectaría si hubieras vendido el S&P 500 por un aviso de "
                "venta: lo vendido seguiría en ANTIFRÁGIL hasta la señal de compra.")]
    # Bloque fijo (21-12-2026): Gamma Global solo se vende con chollazo (ECY > 2,5 y puntuación ≥ 50); se recupera en sextos con ECY ≤ 2,5
    EST_HOY.append(("Venta de Gamma Global (solo con chollazo: ECY por encima de 2,5 y puntuación de 50 o más)",
                    f"SÍ, CHOLLAZO (ECY {_ecy_t} y puntuación {punt}): si aún no lo has hecho, vender la MITAD de Gamma Global y pasarla a la "
                    "indexación (al fondo que diga la regla del dólar); la otra mitad, 4 semanas después, si entonces el ECY sigue en 2,5 o más y la "
                    "puntuación en 40 o más. Tercio no se vende." if (dca_si and punt >= 50) else
                    f"La primera mitad, no (hace falta puntuación de 50 o más; ahora {punt}). La segunda mitad, SÍ, si vendiste la primera hace 4 "
                    "semanas o más: el ECY sigue por encima de 2,5 y la puntuación en 40 o más." if (dca_si and punt >= 40) else
                    f"no: con bolsa barata hace falta además puntuación de 50 o más (ahora {punt}). Gamma Global se queda." if dca_si else
                    f"no: solo con bolsa barata (ECY por encima de 2,5; ahora {_ecy_t}) y puntuación de 50 o más. Gamma Global se queda."))
    EST_HOY.append(("Recuperar Gamma Global (solo si lo vendiste en un chollazo)",
                    "no: con la bolsa barata no se recupera; si estaba en marcha, se pausa." if dca_si else
                    f"no: solo con el ECY por debajo de 2,0 (ahora {_ecy_t}); entre 2,0 y 2,5 es el margen: ni se vende ni se recupera. Si estaba en marcha, se pausa." if (ecy is not None and ecy >= 2.0) else
                    "SÍ, si vendiste Gamma Global en un chollazo y aún no está en su 10 % del total: pasar de la indexación a Gamma Global 1/6 de "
                    "lo que le faltaba para el 10 % el mes en que empezó (si empieza este mes, 1/6 de lo que falta ahora); menos de 1.001 €: este "
                    "mes nada y se acumula al siguiente. Si no lo vendiste, no hay nada que hacer."))
    EST_HOY.append(("Tope de Tercio (si pesa el 20 % o más del total)",
                    "La web no conoce tu cartera: compruébalo tú. Si Tercio pesa el 20 % o más del total, venderlo hasta el 10 %, de una vez, y "
                    + ("a la indexación (bolsa barata)." if dca_si else "a ANTIFRÁGIL, primero al bloque que menos pese (bolsa cara o muy cara).")
                    + " Si pesa menos, nada."))
    # Regla del dólar (20-12-2026): a qué fondo va el dinero nuevo de indexación
    def _sg2(x_):
        return ("+" if x_ >= 0 else "−") + fmt(abs(x_) * 100, 1) + " %"
    if dxy_r is None:
        _dxy_t = ("NO SE PUEDE DECIDIR HOY: falta el DXY (índice del dólar) o su historia de 10 años. Si este mes entra dinero en la indexación, "
                  "espera a que vuelva el dato (ver el detector de fallos).")
    else:
        _caro = dxy_r["estado"] == "caro"
        _dxy_t = (("ACWI: L&G MSCI ACWI IMI Equity Index Fund, clase I EUR Acc, sin cubrir (IE0003PI5332)" if _caro else "S&P 500 (iShares US Equity Index)")
                  + f": dólar {dxy_r['estado'].upper()} desde {dxy_r['desde']:%m-%Y}. DXY a fin de {dxy_r['mes']:%m-%Y}: {fmt(dxy_r['cierre_mes'], 2)}, "
                  f"frente a su media de 10 años (120 cierres de mes): {fmt(dxy_r['media'], 2)} ({_sg2(dxy_r['dist'])}). Pasaría a dólar "
                  + (f"barato si un cierre de mes queda por debajo de {fmt(dxy_r['umbral_barato'], 2)} (5 % bajo la media)" if _caro else
                     f"caro si un cierre de mes queda por encima de {fmt(dxy_r['umbral_caro'], 2)} (5 % sobre la media)")
                  + f". Último dato ({dxy_r['fecha_hoy']:%d-%m-%Y}): {fmt(dxy_r['hoy'], 2)} ({_sg2(dxy_r['dist_hoy'])} sobre esa media). Solo cuenta para el dinero "
                  "que entre en la indexación (aportaciones, sextos y recompras); lo ya invertido no se rota. Fuente: "
                  + (DXY_INFO.get("fuente") or (f"copia guardada hoy ({COPIAS['DXY (índice del dólar)']:%d-%m-%Y %H:%M}), porque ninguna fuente responde ahora"
                                                if "DXY (índice del dólar)" in COPIAS else "—")) + ".")
    EST_HOY.append(("Fondo del dinero nuevo de indexación (regla del dólar)", _dxy_t))
    # Si falta un dato, lo que depende de él NO se decide: se dice abiertamente (nunca un valor por defecto como si fuera el dato)
    def _fijar(nombre_, txt_):
        for k_, (a_, _) in enumerate(EST_HOY):
            if a_.startswith(nombre_):
                EST_HOY[k_] = (a_, txt_)
    _NO_DEC = "NO SE PUEDE DECIDIR HOY: falta {}. No hagas este movimiento hasta que vuelva el dato (ver el detector de fallos)."
    if ecy is None:
        for n_ in ("Adelantar la siguiente", "Paso de ANTIFRÁGIL al S&P 500", "Paso del S&P 500 a ANTIFRÁGIL",
                   "Venta de Gamma Global", "Recuperar Gamma Global", "Tope de Tercio"):
            _fijar(n_, _NO_DEC.format("el ECY (valoración de Shiller)"))
    if compra is None:
        _txt_c = f"saber si hay señal de compra (puntuación {punt} sin {falta_c}, que podrían llevarla hasta {punt_max})"
        if dca_si:
            _fijar("Adelantar la siguiente", _NO_DEC.format(_txt_c))
        _fijar("Recompra del S&P 500", _NO_DEC.format(_txt_c) + " Solo afecta si vendiste por un aviso de venta.")
    if dca_si and punt < 50 and punt_max >= 50:
        _fijar("Venta de Gamma Global", _NO_DEC.format(f"saber si la puntuación llega a 50 (ahora {punt} sin {falta_c}, que podrían llevarla hasta {punt_max})"))
        if aviso_v:
            _fijar("Venta del S&P 500", f"Hay aviso de venta, pero no se puede {_txt_c}; si la hay, no se vende. No vendas hasta que "
                   "vuelva el dato (ver el detector de fallos).")
    if aviso_v is None:
        _fijar("Venta del S&P 500", _NO_DEC.format(f"comprobar el aviso de venta ({falta_av})"))
    # Si un dato de la decisión viene hoy de su copia guardada (la fuente falló), se dice en la propia orden
    def _anotar(nombre_, nota_):
        for k_, (a_, b_) in enumerate(EST_HOY):
            if a_.startswith(nombre_) and not b_.startswith("NO SE PUEDE"):
                EST_HOY[k_] = (a_, f"{b_} {nota_}")
    _cop_ecy, _cop_sahm = COPIAS.get("CAPE / ECY (Shiller)"), COPIAS.get(FRED_SERIES.get("SAHMREALTIME", "Regla de Sahm"))
    if ecy is not None and _cop_ecy is not None:
        for n_ in ("Aportación de 1.000 €", "Adelantar la siguiente", "Paso de ANTIFRÁGIL al S&P 500", "Paso del S&P 500 a ANTIFRÁGIL"):
            _anotar(n_, f"OJO: ECY de la copia guardada el {_cop_ecy:%d-%m-%Y} (hoy no se pudo descargar); compruébalo en la fuente antes de mover dinero.")
    _seg_ecy = SEGUNDAS_USADAS.get("CAPE / ECY (Shiller)")
    if ecy is not None and _seg_ecy and _seg_ecy[1]:
        for n_ in ("Aportación de 1.000 €", "Adelantar la siguiente", "Paso de ANTIFRÁGIL al S&P 500", "Paso del S&P 500 a ANTIFRÁGIL"):
            _anotar(n_, f"OJO: hoy el ECY no es el de Shiller: {_seg_ecy[0]}; {_seg_ecy[1]}.")
    if aviso_v is not None and _cop_sahm is not None:
        _anotar("Venta del S&P 500", f"OJO: regla de Sahm de la copia guardada el {_cop_sahm:%d-%m-%Y} (hoy no se pudo descargar).")
    if aviso_v is not None and sahm_seg:
        _anotar("Venta del S&P 500", f"OJO: la regla de Sahm NO es la de FRED (hoy no se pudo descargar): {sahm_seg[0]}; {sahm_seg[1]}.")
    TXT_COPIAS = ("Hoy no se pudieron descargar y se usa su copia guardada, comprobado que sigue siendo el dato vigente: "
                  + "; ".join(f"{n_} (copia del {f_:%d-%m-%Y})" for n_, f_ in COPIAS.items()) + ".") if COPIAS else ""
    if SEGUNDAS_USADAS:
        TXT_COPIAS = (TXT_COPIAS + " " if TXT_COPIAS else "") + ("Hoy no se pudieron descargar de su fuente habitual y vienen de su segunda fuente: "
                      + "; ".join(f"{n_} ({f_})" + (f" — OJO: {d_}" if d_ else "") for n_, (f_, d_) in SEGUNDAS_USADAS.items()) + ".")
    est_html = ('<details class="p-estr"><summary><b>ESTRATEGIA</b> <span class="nota">· reglas fijadas y qué toca este mes (pulsa para desplegar)</span>'
                + i("estrategia") + '</summary>'
                '<ol><li>Bolsa barata (ECY por encima de 2,5): las aportaciones a la indexación (con señal de compra, se adelanta la siguiente) y ANTIFRÁGIL pasa '
                'al S&amp;P 500 poco a poco, en 6 meses.</li>'
                '<li>Bolsa cara (ECY 1,5–2,5): las aportaciones, a ANTIFRÁGIL; el S&amp;P 500 se mantiene.</li>'
                '<li>Bolsa muy cara (ECY por debajo de 1,5): además, <b>paso del S&amp;P 500 a ANTIFRÁGIL</b>, solo por valoración: de 1/6 en 1/6, un tramo al mes durante 6 meses.</li>'
                '<li><b>Señal de venta del S&amp;P 500</b> (aviso de venta: regla de Sahm de 0,5 o más y S&amp;P 500 bajo su media de 40 semanas; con cualquier valoración): '
                'se vende toda la indexación (S&amp;P 500 y ACWI) en 2 movimientos de 1/2 (el segundo, 4 semanas después, si el aviso sigue); lo vendido, a ANTIFRÁGIL. ANTIFRÁGIL y el bloque fijo no se venden.</li>'
                '<li>Recompra tras una venta: compra S&amp;P hasta 33 %, hasta 66 % (4 semanas) y hasta 100 % (8 semanas), desde la primera semana con puntuación de 40 o más.</li>'
                '<li>Dentro de ANTIFRÁGIL (' + e(dudas.COMPOSICION) + '): lo que entra, primero al bloque que menos pesa; lo que sale, primero del que más pesa; nunca se vende un bloque solo para cuadrar los pesos.</li>'
                '<li><b>Bloque fijo (20 %): Tercio Capital A (10 %) + Gamma Global (10 %).</b> Fuera de estas reglas: no recibe aportaciones, no se vende con el aviso ni se mueve con el ECY. '
                'Si Tercio llega al 20 % del total, se vende hasta el 10 % (a la indexación con bolsa barata; a ANTIFRÁGIL con bolsa cara). '
                'Solo con un <b>chollazo</b> (ECY por encima de 2,5 y puntuación de 50 o más) se vende Gamma Global, en dos mitades, a la indexación; '
                'se recupera en sextos desde la indexación solo con el ECY por debajo de 2,0.</li></ol>'
                '<p><b>' + e(dudas.APORTACIONES) + '.</b></p>'
                '<p class="nota">Detalle y justificación: desplegable «INSTRUCCIONES» de la cabecera.</p>'
                '<table class="p-tabla"><tr><th>Qué toca este mes</th><th></th></tr>' +
                "".join(f'<tr><td>{e(a_)}</td><td><b>{e(b_)}</b></td></tr>' for a_, b_ in EST_HOY) + '</table></details>')
    # INSTRUCCIONES (cabecera). Decididas el 10-12-2026; comprobación en claude/diagnosticador-comprobacion-cartera.md
    # (rama pruebas-amplitud, sonda/retro_cartera3.py, retro_cartera6.py, retro_cartera7.py y retro_cartera8.py)
    def _tabla(cab, filas, marca=None):
        return ('<table><tr>' + "".join(f'<th>{c_}</th>' for c_ in cab) + '</tr>'
                + "".join(f'<tr{" class=" + chr(34) + marca[a_] + chr(34) if marca and a_ in marca else ""}><td>{a_}</td>'
                          + "".join(f'<td>{x_}</td>' for x_ in r_) + '</tr>' for a_, r_ in filas) + '</table>')
    instr_html = (
        '<details class="instr"><summary>INSTRUCCIONES</summary>'
        '<div class="hoy"><b>ESTE MES</b> (ECY ' + (e(fmt(ecy, 2, " %") + _cape_p) if ecy is not None else 'sin dato') + ' · ' + e(_mundo_c) + f' · puntuación de compra {punt}' + (f' (incompleta: podría llegar a {punt_max})' if PUNT_FALTA else '') + ' · aviso de venta '
        + ("activo" if aviso_v else "NO SE PUEDE COMPROBAR" if aviso_v is None else "no")
        + (f" · señal de compra NO SE PUEDE SABER (faltan: {falta_c})" if compra is None else "") + '):<ul>'
        + "".join(f'<li>{e(a_)}: <b>{e(b_)}</b></li>' for a_, b_ in EST_HOY) + '</ul>'
        + (f'<p class="nota"><b>{e(TXT_COPIAS)}</b> Ver el detector de fallos.</p>' if TXT_COPIAS else '') + '</div>'
        '<p><b>COMPOSICIÓN DE ANTIFRÁGIL:</b> ' + e(dudas.COMPOSICION) + '.</p>'
        '<div class="hoy dos"><p><b>0 · BLOQUE FIJO: 20 % QUE NO SE MUEVE</b> (21-12-2026)</p><ol>'
        '<li><b>Tercio Capital A</b> (ES0174115040): empieza en el 10 % del total. No se vende con el aviso de venta. '
        'El Tercio que haya hoy por encima de ese 10 %: primero completa el 10 % inicial de Gamma Global; lo que sobre pasa a ANTIFRÁGIL en sextos, una sola vez.</li>'
        '<li><b>Tope de Tercio</b> (primer viernes de cada mes): si Tercio llega al <b>20 % del total</b> (ha doblado), se vende hasta volver al <b>10 %</b>, de una vez '
        '(traspaso, sin impuestos). Lo vendido: con bolsa barata (ECY por encima de 2,5), a la indexación (regla del dólar, punto 7); con bolsa cara o muy cara, a '
        'ANTIFRÁGIL (punto 6). Ejemplo: cartera de 100.000 € con Tercio en 20.000 €: se venden 10.000 €.</li>'
        '<li><b>Cláusula del gestor:</b> si sale el gestor, cambia la gestora o el fondo cambia de estilo, Tercio deja el bloque fijo y se traspasa entero, en '
        'sextos, con el mismo destino que el tope.</li>'
        '<li><b>Gamma Global FI A</b> (ES0140794001; renta fija a corto plazo con enfoque value): el 10 % del total.</li>'
        '<li>El 10 % es el <b>tamaño inicial</b>: no se reajusta; cada uno sube o baja con su valor. Ninguno recibe aportaciones, ninguno se mueve con el ECY '
        'ni se vende con el aviso de venta, y ninguno entra en los pasos, las ventas ni las recompras de los puntos 1 a 5. Excepciones: el tope de Tercio y el chollazo de Gamma Global.</li>'
        '<li><b>Única excepción: CHOLLAZO EN BOLSA</b> (ECY por encima de 2,5 y puntuación de compra de 50 o más, mirado cada viernes): vender la '
        '<b>mitad de Gamma Global</b> y pasarla a la indexación (al fondo que diga la regla del dólar, punto 7). La <b>otra mitad, 4 semanas después</b>, si '
        'entonces el ECY sigue en 2,5 o más y la puntuación en 40 o más; si no, la segunda mitad no se vende. Tercio no se vende en el chollazo.</li>'
        '<li><b>Recuperar Gamma Global</b> después de un chollazo: solo con el <b>ECY por debajo de 2,0</b> (primer viernes del mes), se toma '
        'lo que le falta para el 10 % del total ese mes y, ese mes y los siguientes, se pasa 1/6 de esa cantidad de la indexación a Gamma Global. Se pausa si '
        'el ECY sube a 2,0 o más. Mínimo 1.001 € por movimiento (si no llega, se acumula al mes siguiente).</li>'
        '<li><b>Margen entre 2,0 y 2,5:</b> ahí Gamma Global ni se vende ni se recupera. Se vende por encima de 2,5 y se recupera por debajo de 2,0 (punto medio de la '
        'bolsa cara): así, si el ECY oscila cerca de 2,5, no se vende y se recompra lo mismo una y otra vez.</li>'
        '<li>Mientras Gamma Global esté por debajo de su 10 % tras un chollazo, todo lo que salga de la indexación (sextos por bolsa muy cara o venta por '
        'el aviso) completa primero Gamma Global; el resto, a ANTIFRÁGIL.</li></ol>'
        '<p class="nota">Sin comprobación histórica: Gamma Global existe desde abril de 2021 y no ha pasado ninguna crisis de impagos.</p></div>'
        '<p><b>Qué es cada cosa.</b> <b>ECY</b>: rentabilidad del S&amp;P 500 frente al bono a 10 años con el CAPE de Shiller (cuanto más bajo, '
        'más cara la bolsa). <b>Puntuación de compra</b>: 0–100, suma de las señales de compra activas de esta web. <b>ANTIFRÁGIL</b> (desde el 14-12-2026): ' + e(dudas.COMPOSICION) + ' (el oro, sin cubrir divisa): es donde va el dinero mientras la bolsa está cara y lo vendido con la señal de venta. '
        '<b>Bloque fijo</b> (21-12-2026): <b>Tercio Capital A</b> (stock picking deep value; 10 %) y <b>Gamma Global</b> (renta fija a corto plazo con enfoque value; 10 %): '
        'ver el punto 0 (los satélites van aparte y no siguen estas reglas). <b>Letras</b>: letras del Tesoro o fondo monetario (ya no forman parte de ANTIFRÁGIL; se usan solo en las comparaciones).</p>'
        '<div class="hoy dos"><p><b>DOS MOVIMIENTOS DISTINTOS: NO CONFUNDIRLOS</b></p>'
        + _tabla(("", "Paso del S&amp;P 500 a ANTIFRÁGIL", "Venta del S&amp;P 500 (señal de venta)"), (
            ("Por qué", ("Solo por valoración: ECY por debajo de 1,5 (bolsa muy cara)", "Solo por el aviso de venta: regla de Sahm de 0,5 o más y S&amp;P 500 bajo su media de 40 semanas, las dos a la vez (con cualquier ECY)")),
            ("Cuándo se mira", ("El primer viernes de cada mes", "Cada viernes")),
            ("Cómo", ("De 1/6 en 1/6: un tramo al mes, 6 meses, con la cantidad del primer mes", "Todo, en 2 movimientos de 1/2: la mitad al saltar y la otra mitad 4 semanas después, si el aviso sigue")),
            ("Qué se mueve", ("Solo la indexación (el bloque fijo se queda)", "Solo la indexación: S&amp;P 500 y ACWI (el bloque fijo se queda)")),
            ("A dónde va", ("A ANTIFRÁGIL, con la regla de reparto (punto 6)", "También a ANTIFRÁGIL, con la regla de reparto (punto 6)")),
            ("Si deja de cumplirse", ("El paso se pausa; lo pasado no se deshace", "La segunda mitad no se vende; lo vendido sigue fuera hasta la recompra")),
            ("Excepción", ("Espera si hay una recompra en marcha", "No se vende con señal de compra (puntuación de 40 o más)"))))
        + '</div>'
        + '<p><b>Regla general:</b> ningún movimiento de menos de 1.001 €. Si un tramo sale por menos, ese mes queda sin efecto y el tramo se acumula: se '
        'mueve junto con el siguiente cuando sumen esa cifra. Ejemplo: con 4.800 € en el S&amp;P 500, el sexto es 800 €; ese mes nada y el '
        'siguiente, 1.600 €. Las aportaciones no cuentan como movimiento. La valoración se mira el '
        'primer viernes de cada mes; el aviso de venta y la señal de compra, cada viernes.</p>'
        '<div class="hoy dos"><p><b>APORTACIONES: 1.000 € EN MARZO Y 1.000 € EN OCTUBRE</b> (22-12-2026)</p><ol>'
        '<li><b>Cuándo:</b> el primer viernes de marzo y el primer viernes de octubre.</li>'
        '<li><b>Bolsa barata</b> (ECY por encima de 2,5): enteros a la indexación, al fondo que diga la regla del dólar (punto 7).</li>'
        '<li><b>Bolsa cara o muy cara</b> (ECY de 2,5 o menos): enteros al bloque de ANTIFRÁGIL que menos pese (punto 6).</li>'
        '<li><b>Indexación vendida</b> por el aviso de venta: a ANTIFRÁGIL, con cualquier ECY.</li>'
        '<li><b>Adelanto:</b> si un primer viernes de mes hay bolsa barata y puntuación de 40 o más, se adelanta la siguiente aportación a ese día y en su '
        'fecha normal ya no se hace. Solo una adelantada cada vez.</li></ol>'
        '<p class="nota">Sustituye a los 100 € al mes y a los 100 € extra. Por qué esos meses: el primer viernes de marzo y el de octubre el S&amp;P 500 (SPY, 1993–2026) estaba '
        'de media un 1,2 % por debajo de su media centrada de 12 meses (margen de error ±0,6 puntos): ventaja pequeña y poco segura; en el oro no se ve. '
        'Los resultados históricos de más abajo se calcularon con 100 € al mes.</p></div>'
        '<p><b>1 · BOLSA BARATA</b> (ECY por encima de 2,5)</p><ol>'
        '<li>Las aportaciones, a la indexación (regla del dólar, punto 7).</li>'
        '<li>Con señal de compra (puntuación de 40 o más): se adelanta la siguiente aportación.</li>'
        '<li>ANTIFRÁGIL pasa al S&amp;P 500 en 6 meses: se toma lo que había en ANTIFRÁGIL el mes en que empieza el paso y, ese mismo mes y '
        'los siguientes, se pasa 1/6 de esa cantidad hasta vaciarlo (el último tramo, todo lo que quede). El bloque fijo se queda como está.</li>'
        '<li>Con puntuación de 50 o más, además, chollazo: venta de Gamma Global (punto 0).</li>'
        '<li>Si un mes el ECY vuelve a 2,5 o menos, el paso se pausa (lo ya pasado no se deshace) y se sigue cuando vuelva a superarlo.</li></ol>'
        '<p><b>2 · BOLSA CARA</b> (ECY entre 1,5 y 2,5)</p><ol>'
        '<li>Lo que ya esté en el S&amp;P 500 se queda.</li>'
        '<li>Las aportaciones, a ANTIFRÁGIL, enteras al bloque que menos pese (punto 6). No se adelantan aunque haya señal de compra.</li>'
        '<li>El bloque fijo no recibe nada: se mantiene.</li>'
        '<li>Si vendiste Gamma Global en un chollazo: se recupera su 10 % desde la indexación en sextos, pero solo con el ECY por debajo de 2,0 (punto 0).</li></ol>'
        '<p><b>3 · BOLSA MUY CARA: PASO DEL S&amp;P 500 A ANTIFRÁGIL</b> (solo por valoración: ECY por debajo de 1,5; de 1/6 en 1/6, un tramo al mes)</p><ol>'
        '<li>Las aportaciones, como con la bolsa cara: a ANTIFRÁGIL.</li>'
        '<li>Además, el S&amp;P 500 pasa a ANTIFRÁGIL (con la regla de reparto, punto 6) en 6 meses: se toma lo que había en el S&amp;P 500 el mes en que '
        'empieza el paso y, ese mismo mes y los siguientes, se pasa 1/6 de esa cantidad hasta vaciarlo (el último tramo, todo lo que quede).</li>'
        '<li>Si un mes el ECY vuelve a 1,5 o más, el paso se pausa (lo ya pasado no se deshace) y se sigue cuando vuelva a bajar de 1,5.</li>'
        '<li>Si hay una recompra en marcha (punto 5), este paso espera.</li>'
        '<li>Si Gamma Global está por debajo de su 10 % porque se vendió en un chollazo, lo que sale de la indexación lo completa primero; el resto, a ANTIFRÁGIL.</li></ol>'
        '<p><b>4 · SEÑAL DE VENTA DEL S&amp;P 500: VENDER TODO EN 2 MITADES</b> (solo por el aviso de venta: la regla de Sahm llega a 0,5 o más y, a la vez, '
        'el S&amp;P 500 cierra la semana bajo su media de 40 semanas; con cualquier valoración)</p><ol>'
        '<li>Si esa semana la puntuación de compra es de 40 o más, no se hace nada: nunca vender con señal de compra.</li>'
        '<li>Si no: vender la MITAD de la indexación (S&amp;P 500 y ACWI). Lo vendido, a ANTIFRÁGIL, con la regla de reparto (punto 6); si Gamma Global está por debajo de su 10 % tras un chollazo, primero lo completa.</li>'
        '<li>4 semanas después, si el aviso sigue activo: vender la otra mitad, igual. Si ya no está activo, la segunda mitad no se vende.</li>'
        '<li>ANTIFRÁGIL NO se vende. El bloque fijo (Tercio y Gamma Global) NO se vende.</li>'
        '<li>Mientras la indexación esté vendida, las aportaciones van a ANTIFRÁGIL, al bloque que menos pese, y la valoración no cuenta.</li></ol>'
        '<p><b>5 · RECOMPRA</b> (con la cartera vendida: primera semana con puntuación de 40 o más y sin aviso de venta)</p><ol>'
        '<li><b>Compra S&amp;P hasta 33 %:</b> un tercio de todo lo que no está en el S&amp;P 500 (ANTIFRÁGIL y lo vendido) pasa al S&amp;P 500.</li>'
        '<li><b>Compra S&amp;P hasta 66 %:</b> 4 semanas después, otro tercio (la mitad de lo que quede fuera).</li>'
        '<li><b>Compra S&amp;P hasta 100 %:</b> 8 semanas después, el resto. Si en la semana de un tramo hay aviso de venta, el tramo espera.</li>'
        '<li>Los porcentajes son de lo que estaba fuera del S&amp;P 500 al empezar la recompra: tras una venta completa, equivalen a toda la cartera '
        '(sin satélites ni el bloque fijo).</li>'
        '<li>Lo que sale de ANTIFRÁGIL, con la regla de reparto (punto 6).</li>'
        '<li>Terminada la recompra, se vuelve a seguir la valoración (puntos 1, 2 y 3).</li></ol>'
        '<p><b>6 · REPARTO DENTRO DE ANTIFRÁGIL</b> (' + e(dudas.COMPOSICION) + '. '
        'Peso de un bloque = su valor entre el total de ANTIFRÁGIL)</p><ol>'
        '<li>Cada aportación de 1.000 €: entera al bloque que menos pese.</li>'
        '<li>Lo que entra de golpe (tramo del S&amp;P 500 o lo vendido con el aviso): primero a los bloques que pesan menos del 25 %, empezando por el que '
        'menos pese, hasta dejarlos en el 25 %; si sobra, 25 % a cada bloque.</li>'
        '<li>Lo que sale (paso al S&amp;P 500 o recompra): primero de lo que sobra en los bloques que pesan más del 25 %, empezando por el que más pese; '
        'si hace falta más, de cada bloque en proporción a lo que tenga.</li>'
        '<li>Nunca se vende un bloque solo para cuadrar los pesos. El mínimo de 1.001 € cuenta para el total del movimiento, no para cada bloque.</li></ol>'
        '<p class="nota">Ejemplo: ANTIFRÁGIL con 10.000 € (oro 3.100, Global Allocation 1.800, DBMFE 2.500, market neutral 2.600) y entran 2.000 €: el nuevo '
        'total es 12.000 € y el 25 % son 3.000 €; Global Allocation recibe 1.200 €, DBMFE 500 € y market neutral los 300 € restantes; el oro, nada. Comprobado (1998 – nov. 2026, '
        'Global Allocation real desde 2018): 4 bloques del 25 % sin la regla 736.217 €, con la regla 733.504 € (misma peor caída, −20,6 %, y 37 movimientos); '
        'con la regla, el oro acaba en el 28 % en vez del 31 % y Global Allocation en el 19 % en vez del 18 %: coste casi nulo y pesos más cerca del 25 %.</p>'
        '<p><b>7 · A QUÉ FONDO VA EL DINERO DE INDEXACIÓN: REGLA DEL DÓLAR</b> (desde el 20-12-2026; se mira el primer viernes de cada mes con el último '
        'cierre de mes del DXY, el índice del dólar)</p><ol>'
        '<li>Donde estas instrucciones dicen que el dinero va «al S&amp;P 500» (aportaciones, sextos y recompras), va al fondo que diga '
        'el dólar. Las señales (ECY, aviso de venta y puntuación de compra) se siguen calculando con el S&amp;P 500. El paso por valoración y la venta por '
        'el aviso afectan a toda la indexación (S&amp;P 500 y ACWI).</li>'
        '<li><b>Dólar caro</b> (cierre de mes del DXY un 5 % o más por encima de su media de 10 años, 120 cierres de mes): al ACWI: <b>L&amp;G MSCI ACWI IMI Equity Index Fund, clase I EUR Acc, sin cubrir '
        '(IE0003PI5332)</b>, en MyInvestor. Sin cubrir a propósito: con la divisa cubierta, la regla del dólar no serviría.</li>'
        '<li><b>Dólar barato</b> (un 5 % o más por debajo de esa media): al S&amp;P 500 (iShares US Equity Index clase S, IE000N4ZYX28).</li>'
        '<li>Entre medias se sigue con el estado anterior: el colchón del 5 % evita idas y venidas.</li>'
        '<li>Lo ya invertido no se rota.</li></ol>'
        '<p class="nota">Comprobado (07-1990 a 10-2026, aportando 100 € al mes; S&amp;P 500 ≈ mercado de EE. UU. y ACWI ≈ 89 % desarrollados + 11 % emergentes, '
        'de Kenneth French): 408.964 € frente a 393.200 € repartiendo 50/50 (siempre S&amp;P 500: 486.896 €; siempre ACWI: 299.504 €); 3 cambios de estado '
        'en 31 años. Rotando también lo ya invertido: 313.796 € (peor). Cautela: descansa en pocos ciclos del dólar; de 2014 a 2024 decía ACWI y ganó el '
        'S&amp;P 500. Fuentes del DXY: CNBC (.DXY); si falla, Yahoo Finance (DX-Y.NYB, el mismo índice); si también falla, el DXY calculado con su fórmula '
        'oficial y los 6 tipos de cambio de la Reserva Federal (FRED).</p>'
        '<p><b>Por qué</b> (1998 – nov. 2026, euros, mismas aportaciones en todas: 38.900 €; ningún movimiento de menos de 1.001 €; medido mes a mes '
        'y sin contar las aportaciones. ANTIFRÁGIL con la composición anterior, en tercios: el tercio de Global Allocation, sin datos mensuales, repartido a medias entre DBMFE y market neutral)</p>'
        + _tabla(("Qué se hace con el dinero", "Valor final", "Rentab. anual", "Peor caída", "2000–03", "2007–09"), (
            ("S&amp;P 500 cada mes, sin vender nunca", ("264.855 €", "11,1 %", "−59,5 %", "−46,4 %", "−43,7 %")),
            ("Fórmula sola (lo que espera y lo vendido, en letras)", ("337.209 €", "12,4 %", "−20,6 %", "−0,8 %", "−10,5 %")),
            ("50 % fórmula + 50 % ANTIFRÁGIL, fijo", ("219.533 €", "10,2 %", "−15,4 %", "+31,8 %", "+4,7 %")),
            ("Mismas reglas, todo de golpe", ("396.292 €", "13,2 %", "−20,6 %", "+43,9 %", "+2,2 %")),
            ("ELEGIDA: todo progresivo (paso en 6 meses, venta en mitades, recompra en tercios)", ("410.358 €", "13,4 %", "−20,6 %", "+40,8 %", "+0,2 %"))),
            {"ELEGIDA: todo progresivo (paso en 6 meses, venta en mitades, recompra en tercios)": "elegida"})
        + '<p><b>Con una cartera como la tuya</b> (10.000 € en enero de 1998: Tercio 48 % y el resto en ANTIFRÁGIL; más las mismas aportaciones: '
        '48.900 € en total; ningún movimiento de menos de 1.001 €. ANTIFRÁGIL con la composición anterior, en tercios y sin Global Allocation: '
        '«ELEGIDA» se refiere a la regla elegida; con los 4 bloques actuales del 25 %, esa misma regla da 733.504 €)</p>'
        + _tabla(("Qué se hace con el dinero", "Valor final", "Rentab. anual", "Peor caída", "2007–09", "2023–26"), (
            ("S&amp;P 500 siempre, sin vender", ("385.184 €", "10,2 %", "−59,6 %", "−43,7 %", "+95,3 %")),
            ("Tercio + ANTIFRÁGIL siempre, sin reglas", ("212.165 €", "7,4 %", "−30,3 %", "−29,3 %", "+71,5 %")),
            ("Reglas sin la simétrica", ("738.120 €", "13,1 %", "−20,8 %", "−3,5 %", "+95,1 %")),
            ("ELEGIDA: con la simétrica (ECY por debajo de 1,5)", ("842.109 €", "13,7 %", "−20,6 %", "+16,4 %", "+83,1 %")),
            ("Simétrica con ECY por debajo de 2", ("701.730 €", "12,9 %", "−20,6 %", "+16,6 %", "+66,2 %")),
            ("Prudente (Global Allocation como letras): sin la simétrica", ("679.963 €", "12,7 %", "−20,8 %", "−6,1 %", "+95,1 %")),
            ("Prudente (Global Allocation como letras): con la simétrica", ("715.732 €", "13,0 %", "−20,6 %", "+12,9 %", "+72,7 %"))),
            {"ELEGIDA: con la simétrica (ECY por debajo de 1,5)": "elegida"})
        + '<p class="nota">La regla simétrica gana casi todo en un solo episodio: sacó el dinero del S&amp;P 500 en 2006–07, antes de la crisis '
        '(+16,4 % frente a −3,5 % en 2007–09). A cambio, desde finales de 2023 está fuera del S&amp;P 500 (2023–26: +83,1 % frente a +95,1 %). '
        'Con la ANTIFRÁGIL de tres tercios suma más (842.109 frente a 738.120 €; prudente, 715.732 frente a 679.963 €), pero esa diferencia '
        'depende de cómo se sustituye Global Allocation, que no tiene datos mensuales: lo seguro es la protección en una crisis. Con el umbral en 2 sale bastante peor (demasiado tiempo fuera en 2013–2021).</p>'
        + '<p><b>Tercio: mantenerlo siempre o venderlo con el aviso</b> (10.000 € en 1998 en el equivalente de Tercio; lo vendido, a ANTIFRÁGIL, según sus pesos, y en la recompra al S&amp;P 500, que sigue las mismas reglas)</p>'
        + _tabla(("Tercio", "Valor final", "Rentab. anual", "Peor caída", "2000–03", "2007–09"), (
            ("Mantener siempre", ("81.440 €", "7,4 %", "−61,3 %", "−34,8 %", "−58,4 %")),
            ("Venderlo con el aviso de venta", ("344.481 €", "12,9 %", "−24,6 %", "+52,1 %", "−6,4 %"))))
        + '<p class="nota"><b>Decisión posterior (20 y 21-12-2026):</b> Tercio pasa al bloque fijo (punto 0) y ya no se vende con el aviso. Esta tabla queda como referencia de lo comprobado.</p>'
        + '<p class="nota">Ir poco a poco no costó rentabilidad: la venta en dos mitades evitó vender todo en falsas alarmas (2010, 2020) y la recompra '
        'en tercios rindió casi igual que de golpe.</p>'
        '<p><b>Qué aporta cada pieza</b> (rentabilidad anual de cada fondo, en su moneda y sin descontar la inflación)</p>'
        + _tabla(("Fondo", "2019", "2020", "2021", "2022", "2023", "2024", "2025"), (
            ("S&amp;P 500 (SPY, $)", ("+31,2 %", "+18,4 %", "+28,7 %", "−18,2 %", "+26,2 %", "+24,9 %", "+17,7 %")),
            ("Jupiter Merian GEAR (L EUR cubierta)", ("−14,9 %", "−4,0 %", "+17,0 %", "+7,6 %", "+7,7 %", "+8,8 %", "+13,7 %")),
            ("AQR Style Premia UCITS (B EUR)", ("—", "—", "+16,7 %", "+23,1 %", "+7,8 %", "+23,0 %", "+15,6 %")),
            ("DBMF (tendencia, $)", ("—", "+1,8 %", "+11,4 %", "+21,5 %", "−8,9 %", "+7,2 %", "+13,8 %")),
            ("Global Allocation R (CNMV; 2019, 2020 y 2025: Renta 4 y quefondos)", ("−0,6 %", "−3,1 %", "+32,4 %", "+74,9 %", "−1,1 %", "−6,8 %", "+1,8 %"))))
        + '<p class="nota">DBMF gana en las caídas largas, pero devuelve lo ganado cuando la tendencia gira (oct-2022 a mar-2023). GEAR y AQR no '
        'protegen en un desplome, pero suman cuando bolsa y bonos caen a la vez (2022) y en años de bolsa normal; sufrieron cuando la bolsa cara se '
        'encareció más (GEAR 2019–2020). Por eso están en ANTIFRÁGIL mientras la bolsa está cara y no se venden con el aviso.</p>'
        '<p class="nota"><b>Cautelas.</b> Donde no hay datos reales se usan equivalentes: Tercio = índice de grandes compañías value de Europa y EE. UU. '
        '(el fondo nació en 2022 y puede comportarse muy distinto); GEAR real desde 2018 y AQR UCITS real desde 2021 (rentabilidades anuales repartidas '
        'por meses); antes, fondos de AQR en EE. UU. (QMNIX, QSPIX) y factores de AQR; DBMFE = factor de tendencia de AQR, AQMIX desde 2010, DBMF desde '
        '2019. Global Allocation no tiene datos mensuales, solo anuales desde 2018 (2021–2024, CNMV; resto, Renta 4 y quefondos: 2018 +0,7 %, 2019 −0,6 %, 2020 −3,1 %, 2021 +32,4 %, 2022 +74,9 %, 2023 −1,1 %, 2024 −6,8 %, 2025 +1,8 %, 2026 −11,1 % hasta el 10-12-2026): en la comprobación de 4 bloques se reparten por igual entre las semanas de cada año (antes de 2018, letras); en las de tercios (tablas de arriba), su tercio se reparte a medias entre DBMFE y market neutral o, en la variante prudente, cuenta como letras: es la mayor incertidumbre de estas cifras. Los satélites quedan fuera. La ventaja de DBMFE descansa en 2001–02 y 2008, '
        'medidos con el equivalente; por eso es solo un bloque de cuatro. En 2022 no saltó el aviso de venta: ninguna regla protegió ese año. Reglas elegidas '
        'mirando esta historia: no es una garantía.</p>'
        '</details>')
    # DUDAS DE HOY (petición del autor, 10-12-2026): dudas según la situación, con la respuesta de las reglas, y texto para Claude
    try:
        dudas_html, dudas_pregs, _ = dudas.construir(HOY, ecy, fecha_ecy, sh, punt, aviso_v, sahm_v, sahm_s, dist40, spy_pr, EST_HOY, CARPETA_DATOS,
                                                       faltan=[x for x, f_ in (("el ECY (valoración de Shiller)", ecy is None),
                                                                               (f"para el aviso de venta, {falta_av}", aviso_v is None),
                                                                               (f"para la señal de compra, {falta_c}", compra is None)) if f_])
        dudas_html = "<style>" + dudas.CSS + "</style>" + dudas_html
    except Exception as ex:  # noqa
        dudas_html, dudas_pregs = "", []
        AVISOS.append(("Dudas de hoy", f"no se pudieron preparar: {str(ex)[:80]}", "NO SE PUDIERON PREPARAR"))
    H[0] = H[0].replace("<!--INSTRUCCIONES-->", instr_html + dudas_html)
    BLOQUE_P = {"Valoración (ECY)": 2, "Capitulación a corto": 2, "Aviso de venta (Sahm + tendencia rota)": 3}
    col_pt = "rojo" if punt < 20 else "gris" if punt < 30 else "amarillo" if punt < 40 else "verde" if punt < 60 else "verdeint"
    H.append(f'<div class="panel-s"><div class="p-punt"><div class="p-punt-n {col_pt}">{punt}<span>/100</span></div>'
             f'<div><b>Puntuación de compra</b>{i("puntuacion")}<br><span class="nota">{e(TRAMO_PUNT(punt))}</span>'
             + (f'<br><b>Incompleta:</b> sin dato de {e(falta_c)} (podría llegar a {punt_max}).' if PUNT_FALTA else '') + '</div></div>'
             '<p class="p-concl"><b>Hoy:</b> ' + e(" · ".join(partes_c)) + '</p>' + est_html
             + "".join(
                 f'<h3 class="p-bloque">{tit_b}</h3>' + (f'<p class="nota">{e(txt_b)}</p>' if txt_b else '')
                 + '<table class="p-tabla"><tr><th>Plazo</th><th>Señal</th><th>Puntos</th><th>Hoy</th><th>Si se cumple</th></tr>'
                 + "".join(f for f, n_, _, _ in filas_p if BLOQUE_P.get(n_, 1) == nb) + '</table>'
                 for nb, tit_b, txt_b in ((1, "1 · Señal de compra: lo que puntúa", "Suman la puntuación de compra sobre 100. Con 40 o más: adelantar la siguiente aportación (solo con bolsa barata), no vender con el aviso y recompra tras una venta."),
                                          (2, "2 · Contexto", "No puntúan: la valoración decide cada mes dónde va el dinero; la capitulación a corto, "
                                                              "rebotes en la parte especulativa."),
                                          (3, "3 · Señal de venta", "Con el aviso, se vende la indexación (S&P 500 y ACWI) en dos mitades; el bloque fijo (Tercio y Gamma Global) no. Si coincide con una señal de compra, no se vende."))))
    if ref_foto:
        H.append('<p class="nota p-cambios"><b>Cambios desde el ' + fd(format(pd.Timestamp(ref_foto), "%d-%m-%Y")) + ':</b> '
                 + '<b>de estado</b> (se cumple / no se cumple): ' + (e(" · ".join(cambios)) if cambios else "ninguno")
                 + ' · <b>de cifras</b>: ' + (e(" · ".join(cambios_cifra)) if cambios_cifra else "ninguno") + '</p>')
    else:
        H.append('<p class="nota p-cambios">Los cambios frente a la semana anterior aparecerán cuando haya una foto de hace al menos 6 días.</p>')
    H.append('<p class="nota">✔ se cumple · ✘ no se cumple · ? sin dato hoy · ● nivel (verde: a favor de comprar, ámbar: neutral, rojo: estarse quieto). Pulsa una señal para ver su tarjeta.</p></div>')
    H.append(f'<p class="nota" style="margin-top:4px">Pocos indicadores, cada uno con su comprobación histórica, en tres bloques: señal de compra (puntúa), contexto '
             f'(dónde va el dinero cada mes) y señal de venta (vender en dos mitades).{i("decision")}</p>')
    for k_, (tit_g, txt_g, nums, det_g) in enumerate(GRUPOS):
        H.append(f'<h2 class="{"primero" if k_ == 0 else ""}">{tit_g}</h2><p class="nota">{e(txt_g)}</p><div class="inds">'
                 + "".join(CARDS[n] for n in nums) + '</div>')
        H.extend(det_g)
    H.append(VIVO_HTML)
    H.append(COMP_HTML)
    H.append("<!--DETECTOR-->")
    H.append('</section>')
    # ===== PESTAÑA «MACRO Y CRÉDITO»
    H.append('<section id="t4" class="pest">')
    H.append(f'<h2 class="primero">Datos de apoyo{i("apoyo")}</h2><p class="nota">Datos de contexto por bloques. Lecturas descriptivas: no deciden nada por sí solas.</p>')
    H.append(bloques.detalle_html())

    VAR_META = {"Inflación (IPC interanual, %)": "FRED:CPIAUCSL", "Estrés de crédito: diferencial Baa − Tesoro 10 años (puntos)": "FRED:BAA10Y", "Liquidez neta de la Fed (billones $)": "FRED:WALCL",
                "Dólar (índice amplio)": "FRED:DTWEXBGS", "Cobre / oro": "TIINGO",
                "Estructura del VIX (VIX/VIX3M)": "CBOE:VIX3M", "Dispersión (DSPX)": "CBOE:DSPX", "Correlación implícita (COR3M)": "CBOE:COR3M",
                "Diferencial high yield (solo 3 años)": "FRED:BAMLH0A0HYM2", "Equiponderado / capitalización (RSP/SPY)": "TIINGO",
                "Volatilidad de los tipos (MOVE)": "CNBC:MOVE",
                "Masa monetaria M2 (crecimiento interanual, %)": "FRED:M2SL"}
    VAR_META.update({FRED_SERIES[k]: "FRED:" + k for k in ("NFCI", "T10Y3M", "DFII10", "T10YIE")})
    H.append(f'<h2>Variables{i("variables")}</h2><table class="ord"><tr><th>Variable</th><th>Valor</th><th>Fecha del dato</th>'
             f'<th>Publicado</th><th>Estado{i("estado_datos")}</th><th>Percentil histórico{i("nivel_macro")}</th><th>Cambio reciente{i("impulso_macro")}</th></tr>')
    for v in macro:
        f_ref = v["fecha"] + pd.offsets.MonthEnd(0) if v["frecuencia"] == "m" else v["fecha"]
        viejo = not antiguedad_ok(f_ref, "m" if v["frecuencia"] == "m" else "s")
        unidad = " %" if v["modo"] == "pct" else ""
        per = f'{v["periodos"]} {"meses" if v["frecuencia"] == "m" else "sem."}'
        f_dato = v["fecha"]
        m_v = bloques.META.get(VAR_META.get(v["nombre"]), {})
        if v["frecuencia"] != "m" and m_v.get("obs") is not None:
            f_dato = min(f_dato, pd.Timestamp(m_v["obs"]))      # semanal: día real del último dato usado (no el viernes de la semana)
        H.append(f'<tr><td>{e(v["nombre"])}{i(v["nombre"])}</td><td>{fmt(v["valor"], 0 if abs(v["valor"]) >= 1000 else 2)}</td>'
                 f'<td>{fd(format(f_dato, "%m-%Y" if v["frecuencia"] == "m" else "%d-%m-%Y"))}</td>'
                 f'<td>{fd(bloques.f_pub(bloques.META.get(VAR_META.get(v["nombre"]), {})))}</td>'
                 f'<td>{bloques.chips(bloques.META.get(VAR_META.get(v["nombre"])))}</td>'
                 f'<td>{fmt(v["nivel"], 0)} <span class="nota">desde {fd(v["desde"])}</span></td><td>{fmt(v["impulso"], 2, unidad)} ({per})</td></tr>')
    H.append('</table><p class="nota">Fecha del dato: día del último dato usado (en las series semanales, el último de la semana cerrada) o mes al que '
             'se refiere. Publicado: día en que la fuente lo publicó por primera vez (en las series diarias, última actualización). Estado: ver ⓘ.</p>')
    if move is not None and len(move) > 200:
        ahora_m, f_m = float(move.iloc[-1]), move.index[-1]
        mx_f = move.idxmax()
        estado_m = "POR ENCIMA DE 98" if ahora_m > 98 else "POR DEBAJO DE 98"
        H.append(f'<h2>Volatilidad de los tipos del Tesoro (MOVE) · desde {fd(move.index[0].year)}{i("Volatilidad de los tipos (MOVE)")}</h2>'
                 f'<p class="nota">Cierres diarios. Ahora {fmt(ahora_m, 1)} ({fd(format(f_m, "%d-%m-%Y"))}): <b>{estado_m}</b> '
                 f'(línea discontinua: umbral de 98). Percentil {fmt(pct(move), 0)} desde {fd(format(move.index[0], "%m-%Y"))} '
                 f'(historia gratuita corta); media {fmt(float(move.mean()), 1)}; máximo {fmt(float(move.max()), 1)} ({fd(format(mx_f, "%d-%m-%Y"))}).</p>')
        H.append(svg_historico(move, 98, "umbral 98"))
    if m2_yoy is not None and len(m2_yoy.loc["2008":]) > 24:
        m08 = m2_yoy.loc["2008":]
        mm = float(m08.mean())
        m71 = float(m2_yoy.loc["1971":].mean())
        mtot = float(m2_yoy.mean())
        H.append(f'<h2>Masa monetaria M2 · crecimiento interanual desde 2008{i("Masa monetaria M2 (crecimiento interanual, %)")}</h2>'
                 f'<p class="nota">Mensual. Ahora {_con_signo(m2_yoy.iloc[-1])} ({fd(format(m2_yoy.index[-1], "%m-%Y"))}); '
                 f'<b>media desde 2008: {fmt(mm, 1, " %")}</b> (línea discontinua); percentil {fmt(pct(m08), 0)} desde 2008. '
                 f'Como contexto: media desde 1971 {fmt(m71, 1, " %")}; desde {fd(m2_yoy.index[0].year)} {fmt(mtot, 1, " %")}.</p>')
        H.append(svg_historico(m08, mm, f"media {fmt(mm, 1)} %"))
    if curvas_mp:
        H.append(f'<h2>Curvas de futuros de materias primas{i("curvas_mp")}</h2>'
                 '<table><tr><th>Materia</th><th>1.<sup>er</sup> vencimiento</th><th>A unos 12 meses</th><th>Diferencia</th>'
                 '<th>Estructura</th><th>Renovación a 12 meses (si el contado no cambia)</th><th>Percentil (histórico propio)</th>'
                 '<th>Fuente · fecha</th></tr>')
        series_mp, max_m = [], 0
        for cl, *_ in MATERIAS_CURVA:
            if cl not in curvas_mp:
                continue
            c, rs = curvas_mp[cl], curvas_mp[cl]["res"]
            hc = h_mp[cl].dropna() if cl in h_mp else pd.Series(dtype=float)
            p_txt = f"{fmt(pct(hc), 0)} ({len(hc)} días)" if len(hc) >= 20 else f"histórico aún corto ({len(hc)} días)"
            uni = e(c["unidad"])
            H.append(f'<tr><td>{e(c["nombre"])}</td><td>{etq_mes(rs["m1"])}: {fmt(rs["p1"], 2)} {uni}</td>'
                     f'<td>{etq_mes(rs["m12"])}: {fmt(rs["p12"], 2)} {uni}</td>'
                     f'<td>{_con_signo(rs["dif"])}</td><td><b>{rs["estado"]}</b></td><td>{_con_signo(rs["renov"])}</td><td>{p_txt}</td>'
                     f'<td>{e(c["fuente"])} · {fd(format(pd.Timestamp(c["fecha"]), "%d-%m-%Y"))}</td></tr>')
            pts_n = [((m.year - rs["m1"].year) * 12 + m.month - rs["m1"].month, (p / rs["p1"] - 1) * 100) for m, p in c["pts"]]
            pts_n = [(x, y) for x, y in pts_n if x <= 13]
            max_m = max(max_m, max(x for x, _ in pts_n))
            series_mp.append((c["nombre"], COLOR_MATERIA.get(cl, "#555"), pts_n, False))
        H.append('</table>')
        H.append(svg_curvas(series_mp, [(k, "1.º" if k == 0 else f"+{k} m") for k in range(0, max_m + 1)], unidad=" %", ref=0))
        H.append('<p class="nota">Cada línea: precio de cada vencimiento frente al primero, en %. Por encima de la línea discontinua, '
                 'contango (resta a los fondos que renuevan futuros); por debajo, backwardation (suma). '
                 'El gas (TTF y Henry Hub) es más caro en invierno: compárese el primer vencimiento con el del mismo mes del año siguiente '
                 '(columna «A unos 12 meses»), no con el siguiente. Solo información: no cambia ninguna regla.</p>')
    H.append('</section>')

    # ===== INFORME DE LA GAMMA (mismo texto en la web y en resumen.txt)
    DIAS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

    def _dia(t_):
        return f"{DIAS_ES[t_.weekday()]} {t_:%d-%m-%Y}"

    def _bn_txt(v_):
        return ("+" if v_ > 0 else "") + fmt(v_, 1) + " mil M$"

    def _efecto(v_):
        return "amplifican los movimientos de la bolsa" if v_ < 0 else "amortiguan los movimientos de la bolsa"

    def informe_gamma():
        L_ = []
        leida = f"{_dia(AHORA_MADRID)} a las {AHORA_MADRID:%H:%M} (hora peninsular)"
        L_.append("Qué es: cuánto compran o venden los creadores de mercado (los que venden opciones) para cubrirse por cada 1 % que se mueve el "
                  "S&P 500. NEGATIVA = sus coberturas amplifican los movimientos (subidas y bajadas más bruscas); POSITIVA = los amortiguan.")
        L_.append(f"Validez: todas las cifras de abajo son del CIERRE de la sesión de EE. UU. que se indica, no de hoy durante la sesión. "
                  f"La web las leyó el {leida} y no cambian hasta la próxima actualización (cada mañana desde las 6:00). "
                  "La gamma puede cambiar muchísimo de un día para otro: una cifra de ayer puede no valer hoy.")
        sg_sq = sg_il = None
        if sq_ok:
            gx_ = sq["gex"].dropna() / 1e9
            v_, f_ = float(gx_.iloc[-1]), gx_.index[-1]
            sg_sq = 1 if v_ > 0 else -1
            t_ = (f"Fuente principal (SqueezeMetrics), cierre del {_dia(f_)}: {'POSITIVA' if v_ > 0 else 'NEGATIVA'}, {_bn_txt(v_)} por 1 % → "
                  f"los creadores de mercado {_efecto(v_)}. Frente a su historia desde 2011 está en el percentil {fmt(pct(gx_), 0)} "
                  f"(0 = la más negativa, 50 = lo normal, 100 = la más positiva).")
            if len(gx_) > 1:
                v0_ = float(gx_.iloc[-2])
                t_ += (f" Sesión anterior ({_dia(gx_.index[-2])}): {_bn_txt(v0_)}, percentil {fmt(pct(gx_.iloc[:-1]), 0)}.")
            L_.append(t_)
        elif sq_sf:
            sg_sq = int(sq["signo_sf"].iloc[-1])
            L_.append(f"Fuente principal (SqueezeMetrics): SIN DATO HOY. Solo se sabe el signo por la segunda fuente (SquawkFlow, cálculo del "
                      f"{_dia(sq.index[-1])} antes de la apertura con las posiciones del cierre anterior): {'POSITIVA' if sg_sq > 0 else 'NEGATIVA'}. "
                      "Sin cifra ni comparación con su historia.")
        else:
            L_.append("Fuente principal (SqueezeMetrics): SIN DATO HOY (ni de su segunda fuente).")
        if ilv:
            v_ = ilv["gex_bn"]
            sg_il = 1 if v_ > 0 else -1
            p_ = ilv["pct1a"]
            t_ = (f"Segunda opinión (I ♡ VOL), cierre del {_dia(ilv['fecha'])}: {'NEGATIVA' if v_ < 0 else 'POSITIVA'}, {_bn_txt(v_)} por 1 % "
                  f"(su método da cifras mucho mayores: no se puede comparar con la de SqueezeMetrics) → {_efecto(v_)}. "
                  f"Frente al último año está en el percentil {p_}: "
                  + (f"más negativa que el {100 - p_} % de las sesiones." if v_ < 0 else f"más alta que el {p_} % de las sesiones."))
            if ilv.get("previo") is not None:
                f0_ = ilv_hist.index[ilv_hist.index < ilv["fecha"]]
                t_ += (f" Sesión anterior: {_bn_txt(ilv['previo'])}"
                       + (f", percentil {int(ilv_hist.loc[f0_[-1], 'pct1a'])}" if len(f0_) and f0_[-1] >= ilv["fecha"] - pd.Timedelta(days=4)
                          and pd.notna(ilv_hist.loc[f0_[-1], "pct1a"]) else "") + ".")
            if ilv.get("racha"):
                t_ += f" Lleva {ilv['racha'][1]} sesiones seguidas {'negativa' if ilv['racha'][0] == 'negative' else 'positiva'}."
            L_.append(t_)
            d7_, d30_ = ilv.get("d7"), ilv.get("d30")
            if d7_ is not None and d30_ is not None and v_:
                def _parte(d_, plazo_):
                    if (d_ < 0) == (v_ < 0) and abs(d_) <= abs(v_):
                        return f"lo que vence en {plazo_} suma {_bn_txt(d_)}, el {fmt(100 * d_ / v_, 0)} % del total"
                    return f"lo que vence en {plazo_} suma {_bn_txt(d_)} ({'signo contrario al total' if (d_ < 0) != (v_ < 0) else 'más que el total'})"
                t_ = f"Vencimientos (I ♡ VOL): {_parte(d7_, 'los próximos 7 días')}; {_parte(d30_, 'los próximos 30 días')}."
                if v_ < 0 and (d7_ < 0) and abs(d7_) >= 0.3 * abs(v_):
                    t_ += " Una parte grande de la gamma negativa desaparece en días: después pesará menos."
                elif v_ < 0 and d7_ >= 0:
                    t_ += " La gamma negativa está en vencimientos más lejanos: no desaparece en los próximos días."
                L_.append(t_)
            # Vencimiento mensual que liquida a la apertura de la sesión siguiente (tercer viernes): I ♡ VOL ya no lo cuenta
            sig_ = ilv["fecha"] + pd.offsets.BDay(1)
            if sig_.weekday() == 4 and 15 <= sig_.day <= 21:
                L_.append(f"OJO: esta cifra de I ♡ VOL ya NO cuenta el vencimiento mensual de opciones del S&P 500 que se liquida a la apertura del "
                          f"{_dia(sig_)} (así lo explica la propia fuente en sus análisis). Contándolo, la gamma del cierre del {_dia(ilv['fecha'])} "
                          "era más negativa. Lo que se ve es, en la práctica, cómo queda tras ese vencimiento.")
            if ilv.get("spx") and ilv.get("flip"):
                d_ = 100 * (ilv["spx"] / ilv["flip"] - 1)
                L_.append(f"Nivel de cambio de signo (I ♡ VOL): {fmt(ilv['flip'], 0)} puntos del S&P 500 (por encima, gamma positiva; por debajo, "
                          f"negativa). El cierre ({fmt(ilv['spx'], 0)}) quedó un {fmt(abs(d_), 1)} % {'por debajo' if d_ < 0 else 'por encima'}.")
        else:
            L_.append("Segunda opinión (I ♡ VOL): SIN DATO HOY.")
        if sg_sq is not None and sg_il is not None:
            if sg_sq == sg_il:
                L_.append(f"Las dos fuentes coinciden: gamma {'negativa' if sg_sq < 0 else 'positiva'}.")
            else:
                L_.append("Las dos fuentes NO coinciden en el signo. Es posible: cada una supone de forma distinta qué opciones tienen los "
                          "creadores de mercado y ninguna es «la buena». Lo más útil es ver dónde está cada una frente a su propia historia (percentil).")
        L_.append("Lo que la web NO sabe: las estimaciones de los bancos (Morgan Stanley, Goldman Sachs, JPMorgan…) no son públicas; si un "
                  "analista cita una, su cifra y su fecha pueden no coincidir con estas. Tampoco hay datos de la sesión en curso.")
        L_.append("Uso: solo consulta. En la comprobación histórica la gamma no sirvió como señal y no cambia ninguna decisión de la web.")
        return L_
    try:
        GAMMA_INF = informe_gamma()
    except Exception as ex_:
        GAMMA_INF = [f"No se pudo preparar el informe de la gamma hoy ({type(ex_).__name__}: {ex_}). Ver las tarjetas de abajo."]

    # ===== PESTAÑA 2: OPCIONES
    H.append('<section id="t2" class="pest">')
    H.append('<p class="nota">Señales de días a semanas: solo información.</p>')
    H.append(f'<h2>Gamma de los creadores de mercado: qué se sabe hoy{i("gamma")}</h2><ul class="gamma-inf">'
             + "".join(f"<li>{con_fechas(x_)}</li>" for x_ in GAMMA_INF) + '</ul>')
    H.append('<div class="tarjetas">')
    if sq_ok:
        gx = sq["gex"].dropna()
        signo = "POSITIVA" if gx.iloc[-1] > 0 else "NEGATIVA"
        efecto = "amortigua los movimientos" if gx.iloc[-1] > 0 else "amplifica los movimientos"
        H.append(f'<div class="tarjeta {"alerta" if gx.iloc[-1] < 0 else ""}"><div class="t">Gamma de los creadores de mercado (SqueezeMetrics){i("gamma")}</div>'
                 f'<div class="v">{signo}</div><div class="s">{fmt(gx.iloc[-1] / 1e9, 1)} mil M$ por 1 % · {efecto} · percentil {fmt(pct(gx), 0)} '
                 f'desde 2011 · {fd(format(gx.index[-1], "%d-%m-%Y"))}</div></div>')
        dx = sq["dix"].dropna()
        H.append(f'<div class="tarjeta"><div class="t">DIX (compras en mercados opacos){i("dix")}</div><div class="v">{fmt(100 * dx.iloc[-1], 1, " %")}</div>'
                 f'<div class="s">media de 10 días {fmt(100 * dx.iloc[-10:].mean(), 1, " %")} · percentil {fmt(pct(dx), 0)} desde 2011</div></div>')
    elif sq_sf:
        sg_ = int(sq["signo_sf"].iloc[-1])
        H.append(f'<div class="tarjeta {"alerta" if sg_ < 0 else ""}"><div class="t">Gamma de los creadores de mercado{i("gamma")}</div>'
                 f'<div class="v">{"POSITIVA" if sg_ > 0 else "NEGATIVA"}</div><div class="s">SqueezeMetrics no responde hoy: signo según '
                 f'<a href="https://squawkflow.com" target="_blank" rel="noopener">SquawkFlow</a> (segunda fuente; método distinto, sin cifra ni percentil) · '
                 f'cálculo del {fd(format(sq.index[-1], "%d-%m-%Y"))} antes de la apertura, con las posiciones del cierre anterior</div></div>')
    else:
        H.append('<div class="tarjeta"><div class="t">Gamma de los creadores de mercado</div><div class="v">sin dato</div></div>')
    if ilv:
        neg_ = ilv["gex_bn"] < 0
        p_ = ilv["pct1a"]
        txt_p = (f"más negativa que el {100 - p_} % de las sesiones del último año" if neg_ else f"más alta que el {p_} % de las sesiones del último año")
        rc_ = ilv["racha"]
        txt_r = (f" · {rc_[1]} sesiones seguidas {'negativa' if rc_[0] == 'negative' else 'positiva'}" if rc_ else "")
        H.append(f'<div class="tarjeta {"alerta" if neg_ else ""}"><div class="t">Gamma: segunda opinión (I ♡ VOL){i("gamma2")}</div>'
                 f'<div class="v">{"NEGATIVA" if neg_ else "POSITIVA"} · percentil {p_} del último año</div>'
                 f'<div class="s">{txt_p}{txt_r} · {fmt(ilv["gex_bn"], 1)} mil M$ por 1 % (cifra de su propio método, no comparable con SqueezeMetrics) · '
                 f'cierre del {fd(format(ilv["fecha"], "%d-%m-%Y"))}'
                 + (' · OJO: ya no cuenta el vencimiento mensual que se liquida a la apertura siguiente'
                    if ((ilv["fecha"] + pd.offsets.BDay(1)).weekday() == 4 and 15 <= (ilv["fecha"] + pd.offsets.BDay(1)).day <= 21) else '')
                 + '</div></div>')
    if "SKEW" in cb:
        sk = cb["SKEW"]
        sk1 = sk[sk.index >= sk.index[-1] - pd.Timedelta(days=365)]
        H.append(f'<div class="tarjeta"><div class="t">SKEW{i("skew")}</div><div class="v">{fmt(sk.iloc[-1], 0)}</div>'
                 f'<div class="s">percentil {fmt(pct(sk), 0)} histórico (desde {fd(sk.index[0].year)}) · {fmt(pct(sk1), 0)} último año · '
                 f'{fd(format(sk.index[-1], "%d-%m-%Y"))}</div></div>')
    vx_txt = None
    if vx:
        f_v = max(vx)
        c_v = vx[f_v]
        r12 = c_v[0][1] / c_v[1][1]
        p47 = (c_v[6][1] / c_v[3][1] - 1) * 100 if len(c_v) >= 7 else np.nan
        # A menos de una semana de su vencimiento, el 1.er contrato converge al VIX de contado y la ratio 1.º/2.º no mide la curva:
        # la lectura se hace con 2.º ÷ 3.º y se dice
        dias_v1 = (pd.Timestamp(c_v[0][0]) - pd.Timestamp(f_v)).days
        r_lect, nota_v = r12, ""
        if dias_v1 <= 7 and len(c_v) >= 3:
            r_lect = c_v[1][1] / c_v[2][1]
            nota_v = (f"el 1.er vencimiento vence el {pd.Timestamp(c_v[0][0]):%d-%m-%Y} y se acerca al contado; "
                      f"lectura con 2.º ÷ 3.º = {fmt(r_lect, 3)} (el percentil es de 1.º ÷ 2.º)")
        est_v = estado_vx(r_lect)
        ratio_v = pd.Series({f: c[0][1] / c[1][1] for f, c in vx.items()}).sort_index()
        ratio_1a = ratio_v[ratio_v.index >= f_v - pd.Timedelta(days=365)]
        pct_v = pct(ratio_1a) if len(ratio_1a) >= 120 else None
        txt_pct = f"percentil {fmt(pct_v, 0)} del último año" if pct_v is not None else "historia aún corta para el percentil"
        vx_txt = f"{est_v} (1.º/2.º {fmt(r12, 3)}; {txt_pct}; 4→7 {fmt(p47, 1)} %" + (f"; {nota_v}" if nota_v else "") + ")"
        H.append(f'<div class="tarjeta {"alerta" if r_lect > 0.98 else ""}"><div class="t">Curva de futuros del VIX{i("vx_curva")}</div>'
                 f'<div class="v" style="font-size:1.1em">{e(est_v.split(" (")[0])}</div>'
                 f'<div class="s">1.<sup>er</sup> ÷ 2.º vencimiento {fmt(r12, 3)} · {txt_pct} · {fd(format(f_v, "%d-%m-%Y"))}'
                 + (f'<br>{e(nota_v)}' if nota_v else '') + '</div></div>')
    H.append('</div>')
    if vx:
        fechas_v = list(vx)
        vix_c = None
        if "VIX" in cb:
            sv = cb["VIX"][cb["VIX"].index <= f_v]
            if len(sv) and sv.index[-1] == f_v:
                vix_c = float(sv.iloc[-1])
        H.append(f'<h2>Curva de futuros del VIX (Cboe){i("vx_curva")}</h2>'
                 f'<p class="nota">Liquidación del {fd(format(f_v, "%d-%m-%Y"))}. '
                 + (f'VIX de contado {fmt(vix_c, 2)} · ' if vix_c is not None else '')
                 + f'1.<sup>er</sup> vencimiento ({etq_mes(c_v[0][0])}) {fmt(c_v[0][1], 2)} · 2.º ({etq_mes(c_v[1][0])}) {fmt(c_v[1][1], 2)} · '
                 f'pendiente 1→2 {_con_signo((c_v[1][1] / c_v[0][1] - 1) * 100)} · 4→7 {_con_signo(p47)}. <b>{e(est_v)}</b>; {txt_pct}'
                 + (f'; {e(nota_v)}' if nota_v else '') + '.</p>')

        def _pts_vx(f, c, contado=None):
            pts = [((v - f).days / 30.44, p) for v, p in c]
            return ([(0.0, contado)] if contado is not None else []) + pts
        series_v = [("hoy", "#7a3fd1", _pts_vx(f_v, c_v, vix_c), False)]
        for n_ses, nom_s, col_s in ((5, "hace 1 semana", "#8a96a8"), (21, "hace 1 mes", "#c8a27a")):
            if len(fechas_v) > n_ses:
                f_a = fechas_v[-1 - n_ses]
                series_v.append((f"{nom_s} ({format(f_a, '%d-%m')})", col_s, _pts_vx(f_a, vx[f_a]), True))
        etq_v = ([(0.0, "contado")] if vix_c is not None else []) + [((v - f_v).days / 30.44, etq_mes(v)) for v, _ in c_v]
        H.append(svg_curvas(series_v, etq_v))
        H.append('<p class="nota">Eje horizontal: tiempo hasta cada vencimiento. Cada curva se dibuja con su propia fecha, '
                 'así se comparan formas a igual plazo.</p>')
        if len(ratio_v) >= 20:
            H.append(svg_historico(ratio_v.iloc[-260:], 1.0, "1 = plana", color="#7a3fd1"))
            H.append(f'<p class="nota">1.<sup>er</sup> ÷ 2.º vencimiento, histórico propio desde {fd(format(ratio_v.index[0], "%d-%m-%Y"))} '
                     '(línea discontinua = 1: por encima, backwardation).</p>')

    if pc is not None and len(pc):
        H.append(f'<h2>Ratio put/call{i("putcall")}</h2><table><tr><th>Tipo</th><th>Último</th><th>Media 5 días</th><th>Media 10 días</th><th>Percentil (media 10 d.) sobre su histórico propio</th></tr>')  # noqa
        nombres_pc = {"total": "Total", "acciones": "Acciones", "indices": "Índices", "spx": "S&P 500"}
        for col, nom in nombres_pc.items():
            if col not in pc.columns:
                continue
            s = pc[col].dropna()
            if not len(s):
                continue
            m10 = s.rolling(10).mean().dropna()
            # sin percentil con poca historia (criterio del autor): hace falta un mínimo de 3 años de datos propios
            pp = fmt(pct(m10), 0) if (m10.index[-1] - m10.index[0]).days >= 3 * 365 else "sin percentil (menos de 3 años de historia)"
            m5 = s.rolling(5).mean().dropna()
            H.append(f'<tr><td>{nom}</td><td>{fmt(s.iloc[-1], 2)}</td><td>{fmt(m5.iloc[-1] if len(m5) else None, 2)}</td>'
                     f'<td>{fmt(m10.iloc[-1] if len(m10) else None, 2)}</td><td>{pp}</td></tr>')
        H.append(f'</table><p class="nota">Último dato: {fd(format(pc.index[-1], "%d-%m-%Y"))}. Percentil alto = mucha cobertura (miedo); '
                 f'bajo = complacencia. Historia desde {fd(format(pc.index[0], "%m-%Y"))}'
                 + (': el percentil aparecerá cuando haya 3 años de datos' if (pc.index[-1] - pc.index[0]).days < 3 * 365 else '') + '.</p>')
        if "acciones" in pc.columns:
            H.append(svg_linea(pc["acciones"].rolling(10).mean().dropna().iloc[-250:]))
            H.append('<p class="nota">Put/call de acciones, media de 10 días, último año.</p>')
    if sq_ok:
        H.append(svg_linea((sq["gex"].dropna() / 1e9).iloc[-250:], ref=0, color="#7a3fd1"))
        H.append('<p class="nota">Gamma de los creadores de mercado (SqueezeMetrics, mil M$ por cada 1 % de movimiento), último año.</p>')

    if cot_series:
        H.append(f'<h2>Posicionamiento (CFTC, semanal){i("cot")}</h2><table><tr><th>Mercado · grupo</th><th>Neto (% del interés abierto)</th>'
                 '<th>Cambio 4 semanas</th><th>Percentil 3 años</th><th>Fecha</th></tr>')
        for k, s in cot_series.items():
            s3 = s[s.index >= s.index[-1] - pd.Timedelta(days=3 * 365)]
            ch = s.iloc[-1] - s.iloc[-5] if len(s) > 5 else np.nan
            p3 = pct(s3)
            cls = "extremo" if (p3 >= 90 or p3 <= 10) else ""
            H.append(f'<tr><td>{e(k)}</td><td>{fmt(s.iloc[-1], 1, " %")}</td><td>{fmt(ch, 1)}</td>'
                     f'<td class="{cls}">{fmt(p3, 0)}</td><td>{fd(format(s.index[-1], "%d-%m-%Y"))}</td></tr>')
        H.append('</table><p class="nota">Percentil de los últimos 3 años ≥ 90 o ≤ 10 = posicionamiento extremo (resaltado).</p>')
    H.append('</section>')

    # ===== PESTAÑA 3: CALENDARIO
    H.append('<section id="t3" class="pest">')
    if bk:
        H.append(f'<div class="tarjetas"><div class="tarjeta {"alerta" if bk["hoy_pct"] >= 50 else ""}"><div class="t">Blackout de recompras (estimado){i("blackout")}</div>'
                 f'<div class="v">{fmt(bk["hoy_pct"], 0, " %")}</div><div class="s">{e(texto_blackout(bk, corto=True))}</div></div>')
    else:
        H.append(f'<div class="tarjetas"><div class="tarjeta"><div class="t">Blackout de recompras (estimado){i("blackout")}</div>'
                 f'<div class="v">sin datos</div><div class="s">no se pudieron obtener las fechas de resultados (ver detector de fallos)</div></div>')
    if "anio_actual" in est:
        H.append(f'<div class="tarjeta"><div class="t">Ciclo presidencial{i("ciclo")}</div><div class="v" style="font-size:1.1em">{e(est["anio_actual"])}</div></div>')
    H.append('</div>')
    if bk:
        vier = [d for d in sorted(bk["curva"]) if d.weekday() == 4][:10]
        H.append(f'<h2>Blackout de recompras: parte del S&amp;P 500 en blackout{i("blackout")}</h2><table><tr><th>Viernes</th>'
                 + "".join(f'<th>{fd(format(d, "%d-%m"))}</th>' for d in vier) + '</tr><tr><td>% del S&amp;P 500</td>'
                 + "".join(f'<td class="{"extremo" if bk["curva"][d] >= 50 else ""}">{fmt(bk["curva"][d], 0, " %")}</td>' for d in vier) + '</tr></table>'
                 f'<p class="nota">{con_fechas(texto_blackout(bk))}</p>')
    H.append('<h2>Próximos 120 días</h2><table><tr><th>Fecha</th><th>Evento</th><th>Tipo</th></tr>')
    dias_sem = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
    for d, t, c in eventos:
        H.append(f'<tr><td>{fd(dias_sem[d.weekday()] + " " + format(d, "%d-%m-%Y"))}</td><td>{con_fechas(t)}</td>'
                 f'<td><span class="tipo">{e(c)}</span>{i(c)}</td></tr>')
    H.append('</table>')
    if "meses" in est:
        nm = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
        H.append(f'<h2>Estacionalidad del S&amp;P 500 (desde {fd(est["desde"])}){i("estacionalidad")}</h2>'
                 '<table><tr><th>Mes</th><th>Media</th><th>Mediana</th><th>% meses positivos</th></tr>')
        for mes, fila in est["meses"].iterrows():
            marca = ' class="hoy"' if mes in (HOY.month, HOY.month % 12 + 1) else ""
            H.append(f'<tr{marca}><td>{nm[mes - 1]}</td><td>{fmt(fila["media"], 2, " %")}</td>'
                     f'<td>{fmt(fila["mediana"], 2, " %")}</td><td>{fmt(fila["positivos"], 0, " %")}</td></tr>')
        H.append('</table>')
        H.append(f'<h2>Ciclo presidencial (rentabilidad anual){i("ciclo")}</h2><table><tr><th>Año del ciclo</th><th>Media</th><th>Mediana</th><th>% años positivos</th></tr>')
        for nom, me, md, po in est["ciclo"]:
            marca = ' class="hoy"' if nom == est["anio_actual"] else ""
            H.append(f'<tr{marca}><td>{nom}</td><td>{fmt(me, 1, " %")}</td><td>{fmt(md, 1, " %")}</td><td>{fmt(po, 0, " %")}</td></tr>')
        H.append('</table>')
    if "cambio_mes" in est:
        a, b, desde = est["cambio_mes"]
        H.append(f'<p class="nota">Cambio de mes (último día + 3 primeros, desde {fd(desde)}): media diaria {fmt(a, 3, " %")} frente a {fmt(b, 3, " %")} el resto de días.{i("cambio_mes")}</p>')
    H.append('<p class="nota">Evidencia académica de la estacionalidad: débil e inestable.</p>')
    H.append('</section>')

    # ===== Estado de las fuentes
    H.append('<section class="fuentes"><h2>Estado de los datos</h2>')
    if ERRORES:
        H.append('<p class="error"><b>Fuentes con fallo hoy:</b> ' + "; ".join(e(n) for n, _ in ERRORES) + '</p>')
    if AVISOS:
        H.append('<p class="nota"><b>Avisos sobre los datos:</b> '
                 + "; ".join(e(f"{a[0]}: {EST_AVISO.get(tipo_aviso(a), tipo_aviso(a))} ({a[1]})") for a in AVISOS) + '</p>')
    if not ERRORES and not AVISOS:
        H.append('<p>Todas las fuentes se han descargado correctamente.</p>')
    if ERRORES:
        H.append('<details><summary>Detalle de los fallos</summary><ul>'
                 + "".join(f'<li>{e(n)}: <code>{e(m)}</code></li>' for n, m in ERRORES) + '</ul></details>')
    H.append(bloques.estado_html())
    H.append('<details><summary>Última fecha de cada fuente</summary><table>')
    for k in sorted(FECHAS):
        f_k, fr_k = FECHAS[k]
        f_k = pd.Timestamp(f_k)
        txt_k = f"T{(f_k.month - 1) // 3 + 1} {f_k.year}" if fr_k == "Q" else f"{f_k:%m-%Y}" if fr_k == "M" else f"{f_k:%d-%m-%Y}"
        H.append(f'<tr><td>{e(k)}</td><td>{fd(txt_k)}</td></tr>')
    H.append('</table></details></section>')

    # ===== DETECTOR DE FALLOS (petición del autor, 11-12-2026): parte inferior de la pestaña principal
    det_html, det_txt = detector_fallos(precios)
    try:
        cupo_html, cupo_txt = consumo_fuentes()
    except Exception as ex_cu:  # noqa
        cupo_html, cupo_txt = "", f"CUPO QUE QUEDA EN LAS FUENTES: no se pudo calcular ({str(ex_cu)[:80]})"
    H[H.index("<!--DETECTOR-->")] = det_html + cupo_html

    # ===== Resumen en texto (para lectura automática)
    R = [f"RESUMEN {HOY:%d-%m-%Y} · PUNTUACIÓN DE COMPRA E INDICADORES (las señales que puntúan, comprobadas con la historia; las etiquetas de los bloques, solo descriptivas)"]
    IND_N = {x[0]: x for x in INDS}
    for tit_g, txt_g, nums, _ in GRUPOS:
        R.append(f"{tit_g.upper()} ({txt_g})")
        for n in nums:
            num, nom, plazo, clave_i, v, a_, ev, det, alerta = IND_N[n]
            R.append(f"- {nom} ({plazo}) = {v}: {a_}" + (" [" + "; ".join(f"{k}: {x}" for k, x in det) + "]" if det else ""))
    R.append(f"Puntuación de compra: {punt}/100" + (f" (INCOMPLETA: sin dato de {falta_c}; podría llegar a {punt_max})" if PUNT_FALTA else "")
             + f". Valoración: {c_idx}. {TRAMO_PUNT(punt)}")
    R.append("INSTRUCCIONES (10-12-2026; ANTIFRÁGIL y su reparto, 14-12-2026), todo progresivo. " + dudas.APORTACIONES + ". ECY > 2,5: aportaciones a la indexación, y ANTIFRÁGIL (" + dudas.COMPOSICION + ") pasa al S&P 500 en 6 meses (cada mes, empezando por el primero, 1/6 de lo que había ese primer mes; pausa si el ECY baja de nuevo). ECY ≤ 2,5: aportaciones a ANTIFRÁGIL; el bloque fijo no recibe "
             "nada. ECY < 1,5: además, el S&P 500 pasa a ANTIFRÁGIL en 6 meses. "
             "Aviso de venta (Sahm ≥ 0,5 y S&P 500 bajo su media de 40 semanas, salvo puntuación ≥ 40): vender la mitad de la indexación "
             "(a ANTIFRÁGIL) y la otra mitad si sigue el aviso 4 semanas después; ANTIFRÁGIL y el bloque fijo no se venden. " + dudas.REPARTO + " "
             "Recompra: compra S&P hasta 33 %, 66 % y 100 % (0, 4 y 8 semanas) desde la primera semana con puntuación ≥ 40 sin aviso. Ningún movimiento de menos de 1.001 €: ese mes queda sin efecto y se acumula al siguiente.")
    R.append(dudas.FIJO + ".")
    R.append("REGLA DEL DÓLAR (20-12-2026): el dinero nuevo de indexación va al ACWI (L&G MSCI ACWI IMI Equity Index Fund, clase I EUR Acc, sin cubrir (IE0003PI5332)) "
             "con dólar caro (cierre de mes del DXY un 5 % o más sobre su media de 10 años) y al S&P 500 con dólar barato (un 5 % o más por debajo); "
             "entre medias, sigue el estado anterior; lo ya invertido no se rota.")
    R.append("Qué toca este mes: " + " · ".join(f"{a_}: {b_}" for a_, b_ in EST_HOY))
    if TXT_COPIAS:
        R.append(TXT_COPIAS)
    if dudas_pregs:
        R.append("Dudas de hoy (desplegable «DUDAS DE HOY»): " + " · ".join(dudas_pregs))
    # (la aportación y su adelanto ya van en «Qué toca este mes», con el mismo estado que la web: una sola fuente)
    if tend:
        R.append(f"Tendencia por motor (último cierre semanal de {mes_ref:%m-%Y}: {f_mes_real:%d-%m-%Y}; media de 10 meses + momentum 12 meses): alcista "
                 + (", ".join(x["t"] for x in en_t) or "ninguno") + " · mixta " + (", ".join(x["t"] for x in medias) or "ninguno")
                 + " · bajista " + (", ".join(x["t"] for x in fuera) or "ninguno")
                 + " · en euros: alcista " + (", ".join(x["t"] for x in en_t_eur) or "ninguno")
                 + " · mixta " + (", ".join(x["t"] for x in medias_eur) or "ninguno")
                 + " · bajista " + (", ".join(x["t"] for x in tend if x["est_eur"] == "BAJISTA") or "ninguno"))
    if cap_c:
        R.append(f"Capitulación a corto: {cap_c['n']} de 8 indicios")
    if amp_r:
        R.append(f"Amplitud del S&P 500 (solo consulta; cierre del {amp_r['fecha']:%d-%m-%Y}, {amp_r['fuente']}): {fmt(amp_r['m50'], 1, ' %')} de los valores "
                 f"sobre su media de 50 sesiones y {fmt(amp_r['m200'], 1, ' %')} sobre la de 200; caída del S&P 500 desde su máximo de 12 meses "
                 f"{_con_signo(amp_r['caida'], 1) if amp_r['caida'] is not None else '—'}. {amp_r['lect']}")
    R.append(f"Aviso de venta (regla de Sahm ≥ 0,5 y S&P 500 bajo su media de 40 semanas): {'ACTIVO' if aviso_v else ('no' if aviso_v is False else 'NO SE PUEDE COMPROBAR')} · "
             f"{txt_sahm} · " + (f"{txt_dist} · " if txt_dist else "") + f"S&P 500 {_con_signo(dist40)} respecto a su media de 40 sem.")
    if vx_txt:
        R.append(f"Curva VIX={vx_txt}")
    if curvas_mp:
        R.append("Curvas materias: " + "; ".join(f"{cl}={c['res']['estado']} ({fmt(c['res']['dif'], 1)} % a {c['res']['meses']} meses)"
                                                for cl, c in curvas_mp.items()))
    if move is not None:
        R.append(f"MOVE={fmt(float(move.iloc[-1]), 1)} ({move.index[-1]:%d-%m-%Y})")
    if gm:
        pass
    R.append("GAMMA DE LOS CREADORES DE MERCADO — QUÉ SE SABE HOY (para quien lea este resumen, persona o IA: usar solo estas cifras y su fecha)")
    R.extend("  · " + x_ for x_ in GAMMA_INF)
    if sq_ok:
        R.append(f"DIX (SqueezeMetrics, {sq.index[-1]:%d-%m-%Y}) {fmt(100 * sq['dix'].iloc[-1], 1, ' %')}")
    R.append("Blackout de recompras (estimado empresa por empresa): " + (texto_blackout(bk) if bk else "sin datos (no se pudieron obtener las fechas de resultados)"))
    R.extend(VIVO_TXT)
    R.extend(COMP_TXT)
    R.append(det_txt)
    if FALLOS_LARGOS.get("txt"):
        R.append(FALLOS_LARGOS["txt"])
    R.append(cupo_txt)
    TXT = ([f"DIAGNOSTICADOR DE MERCADOS · actualizado {AHORA_MADRID:%d-%m-%Y %H:%M} (hora peninsular)",
            "Web: https://pablojaca89.github.io/diagnosticador/",
            "AVISO PARA LA IA QUE LEA ESTO: si hoy es un día posterior a esa fecha, esto puede ser una copia antigua. Vuelve a leer la web con la fecha y la hora actuales al final de la dirección: https://pablojaca89.github.io/diagnosticador/?v=AAAAMMDDHHMM"]
           + R + [""] + bloques.texto_resumen())
    txt_html = ('<details class="resumen-txt"><summary>Resumen completo en texto (para copiar o enviar)'
                '</summary><pre>'
                + con_fechas("\n".join(TXT)) + '</pre></details>')
    H[H.index("<!--RESUMEN_TEXTO-->")] = txt_html
    with open(os.path.join(CARPETA_WEB, "resumen.txt"), "w", encoding="utf-8") as f_t:
        f_t.write("\n".join(TXT) + "\n")
    with open(os.path.join(CARPETA_WEB, "datos.json"), "w", encoding="utf-8") as f_j:
        f_j.write(bloques.datos_json({"resumen": TXT}))

    H.append('<div id="modal" class="modal"><div class="caja"><button class="cerrar" aria-label="Cerrar">×</button>'
             '<h3 id="modal-t"></h3><div id="modal-c"></div></div></div>')
    H.append('<script id="info-datos" type="application/json">' + info_json() + '</script>')
    H.append('<script id="b100-datos" type="application/json">'
             + json.dumps(b100, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + '</script>')
    H.append(PIE.replace("<!--FALLOS_LARGOS-->", FALLOS_LARGOS["html"]))
    pagina = "".join(H)
    # Comprobación final automática de los textos publicados: si queda algún hueco (None, nan, «sin fecha»...) se avisa
    # arriba de la web y del resumen, para no dar por buena una frase rota
    probl = comprobar_textos(pagina, "\n".join(TXT)) + [f"etiqueta sin cifra que la respalde: {x_}" for x_ in bloques.SIN_PRUEBA]
    if probl:
        aviso_t = "COMPROBACIÓN AUTOMÁTICA: hay textos con huecos o datos sin rellenar; no los des por buenos: " + " · ".join(probl)
        print(aviso_t)
        pagina = pagina.replace('<div class="hoy">', f'<div class="hoy" style="border:2px solid #c0392b"><b>{e(aviso_t)}</b><br>', 1)
        with open(os.path.join(CARPETA_WEB, "resumen.txt"), "w", encoding="utf-8") as f_t:
            f_t.write(aviso_t + "\n" + "\n".join(TXT) + "\n")
    with open(os.path.join(CARPETA_WEB, "index.html"), "w", encoding="utf-8") as f:
        f.write(pagina)
    if PRUEBA_SIN:
        with open("prueba_problemas.txt", "w", encoding="utf-8") as f_p:
            f_p.write("\n".join(probl))
    print("\n".join(R))
    for n, m in ERRORES:
        print("FALLO", n, m)


_HUECOS = [(r"\bNone\b", "«None»"), (r"\bnan\b|\bNaN\b", "«nan»"), (r"\binf\b", "«inf»"), (r"dato de sin fecha", "«dato de sin fecha»"),
           (r"\{[a-z_][a-z0-9_]*\}", "variable sin sustituir"), (r"ECY —,", "«ECY —»")]


def comprobar_textos(pagina, resumen):
    """Busca huecos en lo que se publica: texto visible de la web, explicaciones ⓘ y resumen."""
    vis = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", pagina)
    vis = html.unescape(re.sub(r"<[^>]+>", " ", vis))
    m_i = re.search(r'<script id="info-datos" type="application/json">(.*?)</script>', pagina, re.S)
    info = ""
    if m_i:
        try:
            info = html.unescape(re.sub(r"<[^>]+>", " ", " ".join(str(v) for v in _hojas(json.loads(m_i.group(1))))))
        except Exception:  # noqa
            info = ""
    out = []
    for donde, txt_ in (("web", vis), ("explicaciones", info), ("resumen", resumen)):
        for pat, nom in _HUECOS:
            m_ = re.search(pat, txt_)
            if m_:
                trozo = re.sub(r"\s+", " ", txt_[max(0, m_.start() - 50):m_.end() + 30])
                out.append(f"{nom} en {donde}: «…{trozo}…»")
    return out


def _hojas(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from _hojas(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _hojas(v)
    elif isinstance(x, str):
        yield x


CABECERA = """<!DOCTYPE html>
<html lang="es" class="tema-azul"><head><meta charset="utf-8"><meta name="robots" content="noindex, nofollow, noarchive, nosnippet">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Diagnosticador de mercados</title>
<style>
html.tema-azul{--pagina:linear-gradient(170deg,#eef5fc 0%,#dce9f6 55%,#cfe0f2 100%);--panel:rgba(255,255,255,.72);--th:rgba(225,236,248,.95);--b:#c9d8e8;--f:#1b2a3a;--s:#56677a;--acento:#2f6fdb;--fd:#7a4fa8}
html.tema-gris{--pagina:linear-gradient(170deg,#f4f5f7 0%,#e6e9ee 100%);--panel:rgba(255,255,255,.8);--th:#eceff3;--b:#d8dde3;--f:#1d2733;--s:#5b6776;--acento:#4a5d75;--fd:#7a4fa8}
html.tema-blanco{--pagina:#ffffff;--panel:#f6f8fa;--th:#f6f8fa;--b:#e3e7ec;--f:#1d2733;--s:#5b6776;--acento:#2f6fdb;--fd:#7a4fa8}
html.tema-arena{--pagina:linear-gradient(170deg,#fbf8f2 0%,#f1eadc 100%);--panel:rgba(255,255,255,.75);--th:#f3ecdf;--b:#e2d7c3;--f:#2b2620;--s:#6c6253;--acento:#a0672a;--fd:#8a4f7d}
*{box-sizing:border-box}
[hidden]{display:none!important}
.fd{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;font-size:.84em;color:var(--fd);font-style:normal;font-weight:400;white-space:nowrap;letter-spacing:-.02em}
td.viejo .fd{color:#c0392b}
html{background:var(--pagina);background-attachment:fixed;min-height:100%}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--f);background:transparent;margin:0 auto;padding:14px;max-width:1100px;font-size:15px;line-height:1.4}
header{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px}
h1{font-size:1.25em;margin:0}
.fecha{color:var(--s);font-size:.85em}
.apariencia{font-size:.8em;color:var(--s)}
details.instr{flex-basis:100%;background:var(--panel);border:1px solid var(--b);border-radius:8px;padding:6px 12px}
details.instr>summary{cursor:pointer;font-weight:700;letter-spacing:.04em}
details.instr ol{margin:6px 0 8px;padding-left:22px}details.instr li{margin:3px 0}
details.instr table{border-collapse:collapse;font-size:.85em;margin:6px 0;width:100%}
details.instr th,details.instr td{border-bottom:1px solid var(--b);padding:3px 6px;text-align:right}
details.instr th:first-child,details.instr td:first-child{text-align:left}
details.instr tr.elegida td{font-weight:700;background:rgba(31,122,69,.10)}
details.instr tr.error td{color:#c0392b}
details.instr .hoy{margin:6px 0;padding:6px 10px;border-left:4px solid #2f6fdb;background:rgba(47,111,219,.07)}
details.instr .dos td,details.instr .dos th{text-align:left;vertical-align:top}details.instr .dos td:first-child{font-weight:700;white-space:nowrap}
.apariencia select{font-size:1em;border:1px solid var(--b);border-radius:6px;background:var(--panel);color:var(--f);padding:2px 4px}
nav{display:flex;gap:6px;border-bottom:1px solid var(--b);margin-bottom:14px;flex-wrap:wrap}
nav button{border:0;background:none;padding:9px 14px;font-size:1em;cursor:pointer;color:var(--s);border-bottom:3px solid transparent}
nav button.activa{color:var(--f);border-bottom-color:var(--acento);font-weight:600}
.pest{display:none}.pest.activa{display:block}
h2{font-size:1.05em;margin:22px 0 8px}
.inds{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;margin-bottom:14px}
.ind{background:var(--panel);border:1px solid var(--b);border-radius:12px;padding:12px 14px}.ind.alerta{background:#fff1ec;border-color:#f3b49b}
.ind .v{font-size:1.35em;font-weight:700;margin:4px 0}.ind .s{font-size:.9em}.ind .ev{font-size:.78em;color:var(--s);margin-top:6px}
b.medias{color:#b7791f}
.explica-tabla{background:var(--panel);border:1px solid var(--b);border-radius:10px;padding:8px 14px;margin-bottom:8px;font-size:.9em}
.etq{display:inline-block;padding:2px 10px;border-radius:999px;color:#fff;font-size:.8em;letter-spacing:.02em;margin:2px 4px 2px 0}
.etq.verde{background:#2e7d32}.etq.ambar{background:#c98a00}.etq.rojo{background:#c0392b}.etq.gris{background:#8a94a1}
.flujos-l{font-size:.82em;margin:4px 0 6px}
.p-punt{display:flex;align-items:center;gap:12px;margin:0 0 8px}
.p-punt-n{font-size:2.2em;font-weight:800;color:#fff;border-radius:12px;padding:2px 12px;line-height:1.2;white-space:nowrap}
.p-punt-n span{font-size:.45em;font-weight:600;opacity:.85}.p-punt-n.rojo{background:#c0392b}.p-punt-n.gris{background:#7d8794}.p-punt-n.amarillo{background:#e0b000}.p-punt-n.verde{background:#43a047}.p-punt-n.verdeint{background:#1b5e20}
.p-pts{white-space:nowrap;font-variant-numeric:tabular-nums}
.panel-s{background:var(--panel);border:1px solid var(--b);border-radius:12px;padding:10px 12px;margin:6px 0 12px}
.p-concl{font-size:1.05em;margin:0 0 8px}
.p-tabla{width:100%;font-size:.88em;border-collapse:collapse}.p-tabla td,.p-tabla th{padding:5px 6px;border-bottom:1px solid var(--b);text-align:left;vertical-align:top}
.p-bloque{margin:12px 0 2px;font-size:1em}.p-estr{border:1px solid #9bb7d4;border-radius:8px;padding:8px 10px;margin:8px 0;background:rgba(255,255,255,.45)}.p-estr>summary{cursor:pointer;padding:2px 0}.p-estr[open]>summary{margin-bottom:4px}.p-estr ol{margin:4px 0 6px 18px;padding:0}.p-tabla a{color:inherit;text-decoration:none;border-bottom:1px dotted currentColor}
.p-ico{font-weight:700;display:inline-block;width:1.1em}
tr.p-no .p-ico{color:#8a94a1}tr.p-si .p-ico{color:#2e7d32}tr.p-compra td{background:#d9f2df;font-weight:700}tr.p-compra .p-ico{color:#1b5e20}
tr.p-rojo .p-ico{color:#c0392b}tr.p-ambar .p-ico{color:#c98a00}tr.p-verde .p-ico{color:#2e7d32}tr.p-gris .p-ico{color:#8a94a1}
.p-cambios{margin:6px 0 2px}
.p-det summary{cursor:pointer;list-style:none}.p-det summary::-webkit-details-marker{display:none}
.p-det summary::after{content:" ⓘ";color:#2f6fdb;font-size:.9em}.p-det[open] summary::after{content:" ✕"}
.p-det p,.p-det ul{font-size:.92em;margin:6px 0;font-weight:400}.p-det ul{padding-left:18px}
.p-tabla{display:table;width:100%;table-layout:auto}.p-tabla td,.p-tabla th{white-space:normal}
@media(max-width:600px){.p-tabla th:first-child,.p-tabla td:first-child,.p-tabla th:last-child,.p-tabla td:last-child{display:none}
.p-tabla td:nth-child(2){width:42%}}
.amp{margin:10px 0 4px;padding:6px 8px;border:1px dashed #9aa7b5;border-radius:8px;text-align:left;font-size:.85em}.amp table{width:100%;margin:4px 0}.amp td{padding:2px 4px}.checks{list-style:none;margin:6px 0 4px;padding:0;text-align:left;font-size:.85em}.checks li{display:flex;align-items:center;gap:6px;padding:3px 0;border-bottom:1px dotted var(--b)}.checks .cb{flex:0 0 16px;height:16px;border:1.5px solid #6b7a8c;border-radius:3px;display:inline-flex;align-items:center;justify-content:center;font-size:12px;line-height:1;background:#fff}.checks li.on .cb{background:#2e7d32;border-color:#2e7d32;color:#fff}.checks li.on .cn{font-weight:600}.checks .cn{flex:1}.checks .cv{color:var(--s);white-space:nowrap;font-size:.95em}.detector{border:2px solid #2e7d32;border-radius:10px;padding:8px 12px;margin:18px 0 6px;background:rgba(255,255,255,.55)}.detector.mal{border-color:#c0392b;background:#fdf1ef}.detector h2{margin:2px 0 6px}.det-t td,.det-t th{vertical-align:top}.det-t tr.fallo td:first-child{border-left:4px solid #c0392b}.det-t tr.copia td:first-child{border-left:4px solid #e0a100}.det-t tr.retraso td:first-child{border-left:4px solid #e67e22}.det-web{margin:2px 0 6px}.det-web.mal{color:#c0392b}.det-web.bien{color:#2e7d32}.det-aviso{background:#c0392b;color:#fff;padding:8px 12px;text-align:center}.det-aviso a{color:#fff;text-decoration:underline}.medidor{text-align:center;margin:2px 0 6px}.medidor-svg{width:100%;max-width:220px;display:block;margin:0 auto}.medidor .nota{font-size:.78em}
.ind details{margin-top:6px;font-size:.82em}.ind table{font-size:.95em}
b.si{color:#1f7a45}b.no{color:#b03a2e}
.tarjetas{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px}
.tarjeta{background:var(--panel);border:1px solid var(--b);border-radius:10px;padding:10px 12px}
.tarjeta.ancha{margin-top:10px}
.agujas{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
@media(min-width:700px){.agujas{grid-template-columns:repeat(4,1fr)}}
.aguja{background:var(--panel);border:1px solid var(--b);border-radius:10px;padding:8px 10px 10px;text-align:center}
.aguja .t{font-size:.85em;font-weight:600}.aguja .v{font-weight:700;font-size:.95em;margin-top:2px}.aguja .s{font-size:.75em;color:var(--s)}
.aguja-svg{width:100%;max-width:190px;display:block;margin:2px auto 0}
.plan{background:var(--panel);border:1px solid var(--b);border-radius:10px;padding:10px 12px;margin-top:10px}
.plan table{margin:6px 0 0;width:100%}.plan td{vertical-align:top;white-space:normal}.plan td:first-child{width:34%;min-width:120px}
.plan tr.activo td{background:#fff1ec}
details.detalle{margin:10px 0}details.detalle>summary{cursor:pointer;font-weight:600;padding:6px 0}
.tarjeta.alerta{background:#fff1ec;border-color:#f3b49b}
.tarjeta .t{font-size:.8em;color:var(--s)}.tarjeta .v{font-size:1.5em;font-weight:700;margin:2px 0}.tarjeta .s{font-size:.8em;color:var(--s)}
table{border-collapse:collapse;width:fit-content;max-width:100%;font-size:.88em;display:block;overflow-x:auto;background:var(--panel);border-radius:8px}
th,td{padding:6px 8px;border-bottom:1px solid var(--b);text-align:left;white-space:nowrap}
th{background:var(--th);font-weight:600;cursor:default}
table.ord th{cursor:pointer}
td.si{color:#1f7a45;font-weight:700}td.viejo{color:#c0392b}td.extremo{background:#fff1ec;font-weight:700}
tr.hoy td{background:rgba(47,111,219,.12);font-weight:600}
.fase{color:#fff;border-radius:6px;padding:2px 7px;font-size:.8em;font-weight:600}
.tipo{background:var(--th);border:1px solid var(--b);border-radius:6px;padding:1px 6px;font-size:.8em}
.nota{color:var(--s);font-size:.82em;margin:6px 0}.gamma-inf{background:rgba(255,255,255,.55);border:1px solid var(--b);border-radius:10px;padding:8px 12px 8px 28px;margin:6px 0 12px;font-size:.9em}.gamma-inf li{margin:3px 0}
.grafico{width:100%;max-width:760px;height:auto;display:block;margin:6px 0;background:var(--panel);border-radius:10px}
.mini{width:100%;max-width:760px;height:auto;display:block;background:var(--panel);border-radius:8px;margin-top:8px}
.grafico .cuad{font-size:12px;font-weight:700;opacity:.7}.grafico .eje{font-size:12px;fill:#56677a}.grafico .etq{font-size:11px;font-weight:600;fill:#1b2a3a}
.filtros{display:flex;flex-wrap:wrap;gap:4px 10px;font-size:.8em;margin:4px 0}
.fuentes{margin-top:26px;border-top:1px solid var(--b);padding-top:6px;font-size:.88em}
.error{color:#c0392b}
th{white-space:normal;vertical-align:bottom;min-width:60px}
.grafico.resaltando g.serie{opacity:.12}.grafico.resaltando g.serie.activa{opacity:1}
.grafico g.serie.activa polyline{stroke-width:3;stroke-opacity:.95}.grafico g.serie.activa text{font-size:13px}
.sin-rastro .r{display:none}
.nivel{color:#fff;border-radius:6px;padding:3px 8px;font-size:.8em;font-weight:700;white-space:nowrap}
td.motivo{white-space:normal;min-width:220px;max-width:340px}
td.col-fase{white-space:normal;min-width:90px;max-width:140px}
h2.primero{margin-top:6px}
.tops{margin-top:12px}.tops .tarjeta ol{margin:6px 0 0;padding-left:20px}.tops .tarjeta li{margin:2px 0}
.top.salir{border-left:4px solid #d9534f}.top.ampliar{border-left:4px solid #2e9d55}.top.construir{border-left:4px solid #2f6fdb}
.chip{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;vertical-align:baseline}
.leyenda{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:.82em;margin:6px 0}
.tk{border-bottom:1px dotted currentColor;cursor:help}
#tip{position:fixed;display:none;z-index:60;max-width:300px;background:#1b2a3a;color:#fff;padding:7px 10px;border-radius:7px;font-size:12px;line-height:1.35;pointer-events:none;box-shadow:0 4px 14px rgba(0,0,0,.25)}
.info{border:0;background:none;color:var(--acento);cursor:pointer;font-size:.95em;padding:0 3px;line-height:1;vertical-align:baseline}
.modal{display:none;position:fixed;inset:0;background:rgba(20,30,45,.45);z-index:50;align-items:flex-start;justify-content:center;padding:36px 12px;overflow:auto}
.modal.abierto{display:flex}
.modal .caja{background:#fff;color:#1b2a3a;max-width:640px;width:100%;border-radius:12px;padding:16px 20px;box-shadow:0 10px 30px rgba(0,0,0,.2);position:relative;font-size:.93em;line-height:1.5}
.modal h3{margin:0 28px 8px 0;font-size:1.1em}.modal ul{padding-left:20px}
.modal .cerrar{position:absolute;top:8px;right:12px;border:0;background:none;font-size:1.5em;cursor:pointer;color:#56677a}
.fuentes-info{font-size:.85em;color:#56677a;border-top:1px solid #e3e7ec;padding-top:8px;margin-top:10px}
.fuentes-info a{color:#2f6fdb}
.resumen{white-space:pre-wrap;font-size:.75em;color:var(--s);background:var(--panel);padding:8px;border-radius:8px;margin-top:16px}
.vista{display:flex;flex-wrap:wrap;align-items:center;gap:4px 14px;font-size:.88em;margin:2px 0 6px}
.vista label{cursor:pointer;white-space:nowrap}
.vista select,.exp-elige select{font-size:1em;border:1px solid var(--b);border-radius:6px;background:var(--panel);color:var(--f);padding:2px 4px;max-width:100%}
.exp-elige{display:block;font-size:.85em;color:var(--s);margin:6px 0 2px}
.explica{background:var(--panel);border:1px solid var(--b);border-left:4px solid var(--acento);border-radius:10px;padding:10px 14px;margin:6px 0 14px;max-width:760px;position:relative;font-size:.9em;line-height:1.5}
.explica h3{margin:0 28px 6px 0;font-size:1.05em}
.explica p{margin:6px 0}
.explica .exp-ver{font-size:1.02em;background:rgba(47,111,219,.07);border-radius:8px;padding:6px 9px}
.explica .exp-aviso{color:#a0522d;font-weight:600}
b.extremo{color:#b04a00}
.explica ul.exp-lista{margin:4px 0 6px;padding-left:18px}.explica ul.exp-lista li{margin:2px 0}
.explica table.exp-tabla{width:auto;margin:4px 0 8px;font-size:.92em;background:none}
.explica table.exp-tabla th,.explica table.exp-tabla td{padding:2px 14px 2px 0;text-align:right;border:0;background:none;font-variant-numeric:tabular-nums}
.explica table.senales{display:table;width:100%;table-layout:fixed;overflow:visible}
.explica table.senales td:first-child{width:22px}.explica table.senales td:last-child{width:150px}
.explica table.senales td{text-align:left;vertical-align:top;padding-bottom:4px}
.explica table.senales td:last-child{white-space:nowrap;text-align:right}
.explica table.exp-tabla th:first-child,.explica table.exp-tabla td:first-child{text-align:left}
svg.historico{max-width:760px;width:100%;background:var(--panel);border-radius:8px}
.grafico .tk{font-size:10.5px;fill:#56677a}
.tarjeta.regimen{max-width:760px}.tarjeta.regimen p{margin:6px 0;font-size:.9em}
.explica .et{display:inline-block;color:var(--s);font-size:.78em;font-weight:700;text-transform:uppercase;letter-spacing:.04em;margin-right:5px}
.cerrar-exp{position:absolute;top:6px;right:10px;border:0;background:none;font-size:1.4em;cursor:pointer;color:var(--s);line-height:1}
[data-exp] svg.grafico{cursor:pointer}
.grafico g.serie>*:not(text){pointer-events:none}
.grafico.fijando g.serie{opacity:.15}.grafico.fijando g.serie.fija{opacity:1}
.grafico g.serie.fija polyline{stroke-width:3;stroke-opacity:.95}.grafico g.serie.fija text{font-size:13px}
.grafico g.serie.activa path.l,.grafico g.serie.fija path.l{stroke-width:3;stroke-opacity:1}
.grafico g.serie.ref{cursor:default}
.grafico .ytk{font-size:10.5px;fill:#56677a}
.grafico .fdt{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;font-size:10.5px;fill:var(--fd)}
.grafico .etq2{font-size:10.5px;font-weight:600}
.b100-rank ol{columns:3 210px;column-gap:18px;margin:4px 0 6px;padding-left:24px;font-size:.84em}
.b100-rank li{break-inside:avoid;margin:1px 0}
.b100-rank li.ref{font-weight:700}
.b100-rank .v{font-variant-numeric:tabular-nums;font-weight:600}
.copiar-enlace{font:inherit;font-size:.92em;margin-left:6px;padding:5px 11px;border:1px solid var(--acento);border-radius:8px;background:none;color:var(--acento);cursor:pointer}
.pie-web{margin:26px 0 12px;padding-top:10px;border-top:1px solid var(--b);font-size:.82em;color:var(--s)}
.largos{border:1px solid #d9a441;border-left:4px solid #d9a441;border-radius:8px;padding:6px 12px;margin:0 0 12px;font-size:1.1em;color:var(--t,inherit)}.largos ul{margin:4px 0;padding-left:20px}
.b100-rank .mas{color:#1f7a45}.b100-rank .menos{color:#c0392b}
</style>
<script>try{var t=localStorage.getItem('tema');if(t){document.documentElement.className='tema-'+t;}}catch(e){}</script>
</head><body>
<header><h1>Diagnosticador de mercados</h1>
<span class="fecha">Actualizado <span class="fd">{{FECHA}}</span> (hora peninsular){{REHECHA}} <button type="button" id="copiar-enlace" class="copiar-enlace">Copiar enlace para la IA</button></span>
<label class="apariencia">Apariencia
<select id="tema"><option value="azul">Azul suave</option><option value="gris">Gris claro</option><option value="arena">Arena</option><option value="blanco">Blanco</option></select></label>
<!--INSTRUCCIONES-->
</header>
<nav><button class="activa" data-t="t1">Diagnosticador</button><button data-t="t4">Datos de apoyo</button><button data-t="t2">Opciones</button><button data-t="t3">Calendario</button></nav>
"""

PIE = r"""
<script>
(function(){var sel=document.getElementById('tema');var actual=document.documentElement.className.replace('tema-','');
 sel.value=actual;sel.addEventListener('change',function(){document.documentElement.className='tema-'+sel.value;
 try{localStorage.setItem('tema',sel.value);}catch(e){}});})();
(function(){var datos={};try{datos=JSON.parse(document.getElementById('info-datos').textContent);}catch(e){}
 var m=document.getElementById('modal');
 function cerrar(){m.classList.remove('abierto');}
 document.addEventListener('click',function(ev){var b=ev.target.closest&&ev.target.closest('.info');
  if(b){ev.preventDefault();ev.stopPropagation();var d=datos[b.getAttribute('data-k')];if(!d)return;
   document.getElementById('modal-t').textContent=d.t;document.getElementById('modal-c').innerHTML=d.h;m.classList.add('abierto');return;}
  if(ev.target===m||(ev.target.classList&&ev.target.classList.contains('cerrar')))cerrar();},true);
 document.addEventListener('keydown',function(ev){if(ev.key==='Escape')cerrar();});})();
(function(){var tip=document.createElement('div');tip.id='tip';document.body.appendChild(tip);
 document.addEventListener('mouseover',function(ev){var t=ev.target.closest&&ev.target.closest('[data-tip]');
  if(!t){tip.style.display='none';return;}tip.textContent=t.getAttribute('data-tip');tip.style.display='block';});
 document.addEventListener('mousemove',function(ev){if(tip.style.display!=='block')return;
  var x=ev.clientX+14,y=ev.clientY+16;if(x+310>window.innerWidth)x=Math.max(4,window.innerWidth-310);
  if(y+80>window.innerHeight)y=ev.clientY-60;tip.style.left=x+'px';tip.style.top=y+'px';});
 document.querySelectorAll('.fg').forEach(function(c){c.addEventListener('change',function(){
  document.querySelectorAll('.fm[data-g="'+c.value+'"]').forEach(function(m){m.checked=c.checked;
   m.dispatchEvent(new Event('change'));});});});})();
document.addEventListener('click',function(ev){var p=ev.target.closest&&ev.target.closest('.pan');if(!p)return;
 var b=document.querySelector('nav button[data-t="t4"]');if(b)b.click();var d=document.getElementById(p.getAttribute('data-ir'));
 if(d){d.open=true;setTimeout(function(){d.scrollIntoView({behavior:'smooth',block:'start'});},60);}});
document.querySelectorAll('nav button').forEach(function(b){b.addEventListener('click',function(){
 document.querySelectorAll('nav button').forEach(function(x){x.classList.remove('activa')});
 document.querySelectorAll('.pest').forEach(function(x){x.classList.remove('activa')});
 b.classList.add('activa');document.getElementById(b.dataset.t).classList.add('activa');});});
document.querySelectorAll('table.ord').forEach(function(tb){tb.querySelectorAll('th').forEach(function(th,i){
 th.addEventListener('click',function(){var filas=Array.from(tb.querySelectorAll('tr')).slice(1);
  var asc=th.dataset.asc!=='1';th.dataset.asc=asc?'1':'0';
  filas.sort(function(a,b){var x=a.children[i].innerText,y=b.children[i].innerText;
   var nx=parseFloat(x.replace(/\./g,'').replace(',','.').replace('\u2212','-')),ny=parseFloat(y.replace(/\./g,'').replace(',','.').replace('\u2212','-'));
   if(!isNaN(nx)&&!isNaN(ny))return asc?nx-ny:ny-nx;return asc?x.localeCompare(y):y.localeCompare(x);});
  filas.forEach(function(f){f.parentNode.appendChild(f);});});});});
window.addEventListener('scroll',function(){var t0=document.getElementById('tip');if(t0)t0.style.display='none';},{passive:true});
// ---- Vista en base 100
(function(){var D=null;try{D=JSON.parse(document.getElementById('b100-datos').textContent);}catch(e){}
 var caja=document.getElementById('b100'),per=document.getElementById('b100-per');if(!caja||!per)return;
 var graf=caja.querySelector('.b100-graf'),rank=caja.querySelector('.b100-rank');
 function num(x,d){return x.toFixed(d).replace('.',',');}
 function pctTxt(v){var p=v-100;return (p>=0?'+':'−')+num(Math.abs(p),1)+'\u00a0%';}
 function fch(iso,dia){var p=iso.split('-');return dia?(p[2]+'-'+p[1]+'-'+p[0]):(p[1]+'-'+p[0]);}
 function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
 var MON='usd';function S(){return MON==='eur'?D.se:D.s;}function REF(){return MON==='eur'?D.refe:D.ref;}
 function NOM(t){return (MON==='eur'&&D.ne&&D.ne[t])||D.n[t]||'';}
 function visibles(){var v=[],s=S();document.querySelectorAll('.fm').forEach(function(c){if(c.checked&&s[c.value])v.push(c.value);});return v;}
 function dibujar(){if(caja.hidden)return;
  if(!D||!D.f||D.f.length<2){graf.innerHTML='<p class="nota">Sin datos suficientes.</p>';rank.innerHTML='';return;}
  var N=parseInt(per.value,10)||24,F=D.f.slice(-(N+1)),n=F.length;
  var SS=S(),RR=REF(),tks=visibles();if(SS[RR])tks.push(RR);
  var L=[];tks.forEach(function(t){var a=SS[t].slice(-(N+1)),b=null,i0=0;
   for(var i=0;i<a.length;i++){if(a[i]!=null){b=a[i];i0=i;break;}}if(b==null)return;
   var v=a.map(function(x){return x==null?null:x/b*100;}),fin=null;
   for(var j=v.length-1;j>=0;j--){if(v[j]!=null){fin=v[j];break;}}
   L.push({t:t,v:v,i0:i0,fin:fin,ref:t===RR});});
  var lo=100,hi=100;L.forEach(function(l){l.v.forEach(function(x){if(x!=null){if(x<lo)lo=x;if(x>hi)hi=x;}});});
  var ll=Math.log(lo),lh=Math.log(hi),pad=(lh-ll)*0.06||0.02;ll-=pad;lh+=pad;
  var W=760,H=430,ml=44,mr=114,mt=12,mb=28;
  function X(i){return ml+i/(n-1)*(W-ml-mr);}
  function Y(v){return mt+(lh-Math.log(v))/(lh-ll)*(H-mt-mb);}
  var vmin=Math.exp(ll),vmax=Math.exp(lh),cand=[];
  if(vmax/vmin<2.2){var span=vmax-vmin,steps=[1,2,2.5,5,10,20,25,50,100],st=100;
   for(var s=0;s<steps.length;s++){if(span/steps[s]<=7){st=steps[s];break;}}
   for(var t=Math.ceil(vmin/st)*st;t<=vmax;t+=st)cand.push(+t.toFixed(4));}
  else{[1,1.2,1.5,2,2.5,3,4,5,6,7,8].forEach(function(m){for(var d=0.1;d<=1e4;d*=10){var t=+(m*d).toPrecision(3);if(t>=vmin&&t<=vmax)cand.push(t);}});}
  var ticks=[100];
  [cand.filter(function(t){return t>100;}).sort(function(a,b){return a-b;}),
   cand.filter(function(t){return t<100;}).sort(function(a,b){return b-a;})].forEach(function(lst){var last=100;
   lst.forEach(function(t){if(Math.abs(Y(t)-Y(last))>=20){ticks.push(t);last=t;}});});
  var o=['<svg viewBox="0 0 '+W+' '+H+'" class="grafico b100svg" role="img">'];
  ticks.forEach(function(t){var y=Y(t).toFixed(1);
   o.push('<line x1="'+ml+'" x2="'+(W-mr)+'" y1="'+y+'" y2="'+y+'" stroke="'+(t===100?'#7d8a9c':'#d5dde7')+'" stroke-width="1"'+(t===100?' stroke-dasharray="3 3"':'')+'/>');
   o.push('<text x="'+(ml-6)+'" y="'+(+y+3.5)+'" text-anchor="end" class="ytk">'+String(t).replace('.',',')+'</text>');});
  var nx=Math.min(6,n);for(var k=0;k<nx;k++){var ix=Math.round(k*(n-1)/(nx-1)),xx=X(ix).toFixed(1);
   o.push('<line x1="'+xx+'" x2="'+xx+'" y1="'+(H-mb)+'" y2="'+(H-mb+4)+'" stroke="#7d8a9c"/>');
   o.push('<text x="'+xx+'" y="'+(H-mb+17)+'" text-anchor="'+(k===0?'start':k===nx-1?'end':'middle')+'" class="fdt">'+fch(F[ix],N<=52)+'</text>');}
  var et=L.map(function(l){return {t:l.t,y:Y(l.fin)};}).sort(function(a,b){return a.y-b.y;}),gap=11;
  for(var q=1;q<et.length;q++)if(et[q].y<et[q-1].y+gap)et[q].y=et[q-1].y+gap;
  if(et.length&&et[et.length-1].y>H-mb){et[et.length-1].y=H-mb;for(q=et.length-2;q>=0;q--)if(et[q].y>et[q+1].y-gap)et[q].y=et[q+1].y-gap;}
  var pos={};et.forEach(function(z){pos[z.t]=z.y;});
  L.sort(function(a,b){return (a.ref?1:0)-(b.ref?1:0);});
  L.forEach(function(l){var d='',pen=false;l.v.forEach(function(x,i){if(x==null){pen=false;return;}
    d+=(pen?'L':'M')+X(i).toFixed(1)+','+Y(x).toFixed(1);pen=true;});
   var col=l.ref?'#1b2a3a':(D.c[l.t]||'#555'),nom=NOM(l.t)||l.t,ye=Y(l.fin),yl=pos[l.t];
   var tip=l.t+' · '+nom+': '+pctTxt(l.fin)+' en el periodo'+(l.i0>0?' (sus datos empiezan más tarde)':'')+'.'+(l.ref?' Referencia de liquidez.':'');
   o.push('<g class="serie'+(l.ref?' ref':'')+'"'+(l.ref?'':' data-k="'+esc(l.t)+'"')+' data-tip="'+esc(tip)+'">');
   o.push('<path class="l" d="'+d+'" fill="none" stroke="'+col+'" stroke-width="'+(l.ref?2.2:1.5)+'"'+(l.ref?' stroke-dasharray="6 4"':' stroke-opacity="0.85"')+'/>');
   o.push('<circle cx="'+(W-mr).toFixed(1)+'" cy="'+ye.toFixed(1)+'" r="2" fill="'+col+'"/>');
   if(Math.abs(yl-ye)>1.5)o.push('<line x1="'+(W-mr+3).toFixed(1)+'" y1="'+ye.toFixed(1)+'" x2="'+(W-mr+20).toFixed(1)+'" y2="'+yl.toFixed(1)+'" stroke="'+col+'" stroke-width="0.7" stroke-opacity="0.55" stroke-dasharray="1.5 2"/>');
   o.push('<text x="'+(W-mr+22)+'" y="'+(yl+3.5).toFixed(1)+'" class="etq2" fill="'+col+'">'+esc(l.t)+' '+pctTxt(l.fin)+'</text></g>');});
  o.push('</svg>');graf.innerHTML=o.join('');
  var refFin=null;L.forEach(function(l){if(l.ref)refFin=l.fin;});
  var R=L.slice().sort(function(a,b){return b.fin-a.fin;});
  rank.innerHTML='<p class="nota">Rentabilidad en el periodo (<span class="fd">'+fch(F[0],true)+'</span> → <span class="fd">'+fch(F[n-1],true)+
   '</span>'+(D.prov?', último dato provisional de la semana en curso':'')+(MON==='eur'?', en euros':', en dólares')+'), de mayor a menor. Verde: mejor que '+(MON==='eur'?'la liquidez en euros':'las letras del Tesoro')+'; rojo: peor.</p><ol>'+R.map(function(l){
   var col=l.ref?'#1b2a3a':(D.c[l.t]||'#555'),cls=l.ref||refFin==null?'':(l.fin>=refFin?'mas':'menos');
   return '<li'+(l.ref?' class="ref"':'')+'><span class="chip" style="background:'+col+'"></span><b>'+esc(l.t)+'</b> '+esc(NOM(l.t))+
    ' <span class="v '+cls+'">'+pctTxt(l.fin)+'</span></li>';}).join('')+'</ol>';
  var nu=document.getElementById('b100-nota-usd'),ne=document.getElementById('b100-nota-eur');if(nu&&ne){nu.hidden=MON==='eur';ne.hidden=MON!=='eur';}
}
 function vista(v){var b=v==='b100';
  document.querySelectorAll('.solo-mapa').forEach(function(x){x.hidden=b;});
  document.querySelectorAll('.solo-b100').forEach(function(x){x.hidden=!b;});
  var p=document.querySelector('.vista .periodo');if(p)p.hidden=!b;if(b)dibujar();}
 document.querySelectorAll('input[name="vista-motores"]').forEach(function(r){r.addEventListener('change',function(){if(r.checked)vista(r.value);});});
 per.addEventListener('change',dibujar);
 document.querySelectorAll('input[name="b100-mon"]').forEach(function(r){r.addEventListener('change',function(){if(r.checked){MON=r.value;
  try{localStorage.setItem('b100-mon',MON);}catch(e){}dibujar();}});});
 try{var m0=localStorage.getItem('b100-mon');if(m0==='eur'&&D&&D.se&&D.se[D.refe]){MON='eur';var rr=document.querySelector('input[name="b100-mon"][value="eur"]');if(rr)rr.checked=true;}}catch(e){}
 var pend=false;document.querySelectorAll('.fm').forEach(function(c){c.addEventListener('change',function(){if(pend)return;pend=true;
  requestAnimationFrame(function(){pend=false;dibujar();});});});
 var r0=document.querySelector('input[name="vista-motores"]:checked');if(r0&&r0.value==='b100')vista('b100');
 else if(!r0)dibujar();})();
</script>
<script>
/* Enlace siempre nuevo: las herramientas de lectura de las IA guardan copias por dirección; con la hora al final, cada enlace es distinto y leen la última versión */
(function(){function nuevo(){var d=new Date(),p=function(n){return ("0"+n).slice(-2);};
 return location.origin+location.pathname+"?v="+d.getFullYear()+p(d.getMonth()+1)+p(d.getDate())+p(d.getHours())+p(d.getMinutes())+p(d.getSeconds());}
 function barra(){try{history.replaceState(null,"",nuevo()+location.hash);}catch(e){}}
 barra();document.addEventListener("visibilitychange",function(){if(!document.hidden)barra();});window.addEventListener("pageshow",barra);
 var b=document.getElementById("copiar-enlace");if(!b)return;var t0=b.textContent;
 function dicho(x){b.textContent=x;setTimeout(function(){b.textContent=t0;},2500);}
 function aMano(u){var c=document.createElement("textarea");c.value=u;c.style.position="fixed";c.style.opacity="0";document.body.appendChild(c);c.select();
  var ok=false;try{ok=document.execCommand("copy");}catch(e){}c.remove();if(ok)dicho("✔ Enlace copiado");else window.prompt("Copia este enlace:",u);}
 b.addEventListener("click",function(){var u=nuevo();if(navigator.clipboard&&navigator.clipboard.writeText)
  navigator.clipboard.writeText(u).then(function(){dicho("✔ Enlace copiado");},function(){aMano(u);});else aMano(u);});})();
</script>
<footer class="pie-web"><!--FALLOS_LARGOS--><p><a href="manual.html"><b>PLAN MANUAL</b>: qué hacer si esta web deja de funcionar</a> · <a href="https://github.com/PabloJaca89/diagnosticador#readme">Guía para continuar el proyecto</a></p>
<p>This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis. (Esta web usa la API de FRED®, pero el Banco de la Reserva Federal de San Luis no la avala ni la certifica.) <a href="https://fred.stlouisfed.org/docs/api/terms_of_use.html" target="_blank" rel="noopener">Condiciones de uso</a></p></footer>
</body></html>
"""

if __name__ == "__main__":
    main()
    grabadora.cerrar(_INI)
