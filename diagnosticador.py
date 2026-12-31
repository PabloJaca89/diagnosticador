# -*- coding: utf-8 -*-
"""
DIAGNOSTICADOR DE MERCADOS
Descarga los datos, calcula las señales y genera docs/index.html (pestañas: Diagnosticador · Datos de apoyo · Opciones · Calendario).
Las reglas de la estrategia y sus textos están en reglas.py. Se ejecuta una vez al día desde GitHub Actions (claves TIINGO_API_KEY y FRED_API_KEY).
"""

import os
import re
import io
import json
import math
import time
import html
import unicodedata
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
import registro
import reglas
import simulador
import tablero
import verificacion


# ----------------------------------------------------------------------------
# TEXTOS DE AYUDA (ⓘ)
# ----------------------------------------------------------------------------
# Textos de ayuda (ⓘ). Clave -> (título, párrafos/viñetas en HTML, [(fuente, url)])

FRED = "https://fred.stlouisfed.org/series/"

# Qué hizo el S&P 500 después de cada franja de puntuación: (desde cuántos puntos, nombre, % de ganancia media a 12 meses, % en pérdidas, % con una caída de más del 10 %, semanas). 1998–2026, sin vender
FRANJAS = [(60, "Con 60 puntos o más", 17, 6, 4, 139), (50, "Entre 50 y 59 puntos", 26, 0, 18, 98), (35, "Entre 35 y 49 puntos", 10, 21, 36, 692), (15, "Entre 15 y 34 puntos", 7, 24, 33, 447),
           (0, "Entre 0 y 14 puntos", -3, 59, 63, 82)]

INFO = {
    "puntuacion": ("Puntuación (de 0 a 100)", """
<p><b>Ya no decide nada: solo informa</b> (desde el 25-12-2026). Las órdenes salen de otras tres preguntas: cómo de cara está la bolsa, si hay peligro y si toca comprar (INSTRUCCIONES, puntos 2, 3 y 6).</p>
<p><b>El suelo completo del panel no es el suelo de las órdenes.</b> El de las órdenes es el final de una tendencia bajista (INSTRUCCIONES, «Qué es cada cosa»). El hundimiento y la recuperación sí cuentan para él: juntos, con sus propias condiciones, son su segunda señal. El suelo completo solo sirve para los puntos.</p>
<p><b>Puntos (desde el 25-12-2026).</b> Valoración: 0 con un ECY por debajo de 1,5; 10, de 1,5 a 2,5; 15, por encima de 2,5; y 50, por encima de 5. Hundimiento, 15. Recuperación (el 85 % de las empresas), 15.
Confirmación (tendencia o capitulación a largo, basta una), 20.</p>
<p><b>Suelo completo.</b> Hundimiento, recuperación y confirmación a la vez. Sin las tres cosas, la puntuación <b>no pasa de 49</b> (de 59 si el ECY supera el 5), aunque las señales sumen más: con pánico y sin recuperación,
la bolsa siguió cayendo a menudo, como en 2008.</p>
<p><b>Señales de consulta.</b> Salidas de fondos, media de 200 semanas, estrés de crédito, crédito girando, liquidez y VIX se siguen calculando y enseñando, pero no dan puntos.</p>
<p><b>Qué hizo después el S&amp;P 500, sin vender</b> (semanas de 1998 a 2026, con dividendos, 12 meses después):</p>
<table><tr><th>Puntos</th><th>Semanas</th><th>Ganancia media</th><th>En pérdidas</th><th>Cayó más de un 10 %</th></tr>""" + "".join(
        f"<tr><td>{n_.replace('Entre ', '').replace('Con ', '').replace(' puntos', '').replace(' y ', '–')}</td><td>{s_}</td><td>{'+' if g > 0 else '−'}{abs(g)} %</td><td>{p_} %</td><td>{c} %</td></tr>" for _, n_, g, p_, c, s_ in FRANJAS[::-1]) + """</table>
<p><b>Cuidado:</b> los puntos se eligieron mirando estos mismos años, así que en el futuro es probable que funcione algo peor. Las puntuaciones altas tienen pocos casos.
De 1970 a 1997, con datos aproximados, el S&amp;P 500 ganó de media un 18,5 % en los 12 meses siguientes a completarse un suelo, frente al 15 % de una semana cualquiera; el de octubre de 1973 falló: perdió un 41 %.</p>""", []),
    "ind_tend": ("Tendencia por motor", """
<p>Dos señales con cierres de mes: precio por encima de la media de sus 10 últimos cierres (Faber) y rentabilidad de 12 meses mayor que la de la liquidez (Moskowitz, Ooi y Pedersen).
Las dos, posición completa; una, la mitad; ninguna, a liquidez. Se revisa una vez al mes.</p>
<p><b>Comprobación (mismos motores, 2004–2026):</b> 6,6 % anual con una caída máxima del −12 %, frente al 8,4 % y −32 % de no usarla. 2008: −3 % frente a −31 %; 2009–2019: +65 % frente a
+168 %. Protege en las caídas y cuesta rentabilidad en las subidas largas. En euros no se ha comprobado. El ETF de TIPS largos (TIPS10) no entró en esa comprobación: sale solo como consulta.</p>""",
        [("Faber (2007): A Quantitative Approach to Tactical Asset Allocation", "https://papers.ssrn.com/abstract=962461"),
         ("Moskowitz, Ooi y Pedersen (2012): Time series momentum", "https://papers.ssrn.com/abstract=2089463")]),
    "ind_val": ("Valoración", """
<p>El ECY de Shiller mide la ventaja que se espera de la bolsa de EE. UU. sobre el bono a 10 años. Con el CAPE, dice cómo de cara está (INSTRUCCIONES, punto 2). El dato mundial solo acompaña.</p>
<p><b>Evidencia:</b> explica buena parte de la rentabilidad a 10 años, pero casi nada a 1 año.</p>
<p>El PER esperado, la bolsa por regiones y la rentabilidad real del bono están en «Datos de apoyo».</p>""",
        [("Campbell y Shiller (1998): Valuation Ratios and the Long-Run Stock Market Outlook", "https://doi.org/10.3905/jpm.24.2.11"),
         ("Datos de Shiller", "https://shillerdata.com/"), ("Siblis Research: CAPE mundial", "https://siblisresearch.com/data/world-cape-ratio/")]),
    "ind_tact": ("Capitulación a corto", """
<p>Para la parte especulativa de la cartera (rebotes de 1 a 3 meses): salta con 6 o más de 8 indicios de pánico el mismo día. No cuenta para la estrategia.</p>
<p><b>Comprobación:</b> 14 avisos desde 1997: +5,6 % a un mes y +10,6 % a tres (en un periodo cualquiera, +1,4 % y +3,7 %); a un año, 4 de 14 en negativo.</p>
<p class="nota">Datos: cierres diarios del S&amp;P 500 (fondo SPY, sin ajustar) y del VIX (Cboe).</p>""", []),
    "zweig": ("Señal de Zweig", """
<p><b>Qué es.</b> Avisa de que el pánico ha terminado y casi todo sube a la vez. Cada día se mira qué parte de las acciones de la Bolsa de Nueva York ha subido, sin contar las que quedan igual, y se hace la media de 10 sesiones
(exponencial: pesan más los últimos días). Salta si esa media pasa de menos del 40 % a más del 61,5 % en 10 sesiones o menos.</p>
<p><b>Comprobación:</b> 14 señales desde 1965 (el S&amp;P 500, sin dividendos). A un mes, +5,2 % de media y 14 aciertos de 14; a tres meses, +9,1 % y 12 de 14 (los fallos: 05-2004, −0,7 %, y 10-2015, −4,5 %). Desde un día cualquiera,
+0,7 % y +2,1 %. En dos de las 14 (2004 y 2015), el índice cayó después por debajo del mínimo anterior a la señal. Que no salte no significa nada: no lo hizo en los suelos de 2002, 2020 ni 2022.</p>
<p><b>Va aparte de los 8 indicios.</b> Ellos miden el pánico y Zweig, su final: desde 1997, el día en que saltó Zweig nunca había más de 2 encendidos. No cuenta para la estrategia.</p>
<p><b>Ojo con las décimas.</b> Cada fuente cuenta acciones algo distintas: el 24-12-2026 la media era del 59,0 % en una web y del 60,8 % con este cálculo. Cerca del 61,5 % puede saltar en una y no en otra.</p>
<p class="nota">Acciones que suben y que bajan: índices $ADVN y $DECN, leídos de la página gratuita de EODData. No hay segunda fuente: si falla, sale «sin dato». La media arranca el 11-12-2026 en el 44,4 % (dato publicado, enlazado abajo).
Fechas de las señales: recuento diario de la Bolsa de Nueva York de 03-1965 a 02-2020 y, después, las publicadas (03-2023, 11-2023 y 04-2025).</p>""",
        [("EODData: acciones que suben", "https://www.eoddata.com/stockquote/INDEX/ADVN.htm"), ("EODData: acciones que bajan", "https://www.eoddata.com/stockquote/INDEX/DECN.htm"),
         ("The Trading Tools: señales desde 1965", "https://www.thetrading.tools/zweig-breadth-thrust"),
         ("Backtest: la media del 11-12-2026", "https://backtest.substack.com/p/zweig-breadth-thrust-2026-bounce-fell-short")]),
    "base100": ("Evolución en base 100", """
<p>Cada línea muestra en cuánto se ha convertido lo que valía 100 al inicio del periodo elegido, con los dividendos reinvertidos. Todas parten del mismo punto, así que se comparan directamente.</p>
<ul><li><b>Línea negra discontinua:</b> las letras del Tesoro (BIL), la referencia de liquidez. Lo que queda por debajo lo ha hecho peor que tener el dinero en liquidez.</li>
<li><b>Escala logarítmica:</b> la misma distancia vertical equivale al mismo porcentaje de subida o bajada, esté la línea arriba o abajo.</li>
<li>Debajo, la rentabilidad de cada uno en el periodo, de mayor a menor.</li>
<li><b>«Desde que hay datos»:</b> toda la historia desde el primer dato del fondo más antiguo, con un punto cada 4 semanas. El que empieza más tarde parte de 100 en su primer dato, y la lista dice desde qué día: no son periodos iguales, así que entre ellos no se pueden comparar directamente. El color compara a cada uno con la liquidez en sus mismas fechas. La correlación de cada pareja cuenta todas las semanas en que hay datos de los dos.</li>
</ul>
<p><b>Moneda.</b> En dólares, o en euros sin cubrir la divisa: cada precio se pasa con el cambio del BCE de ese día y la referencia pasa a ser la liquidez en euros (€STR; antes de 10-2019, EONIA).</p>
<p><b>Correlación (de −1 a +1).</b> Compara lo que sube o baja cada uno cada semana, en el periodo y la moneda elegidos.</p>
<ul><li><b>Cerca de +1:</b> suben y bajan a la vez. Tener los dos reparte poco el riesgo.</li>
<li><b>Cerca de 0:</b> van cada uno por su lado.</li>
<li><b>Cerca de −1:</b> cuando uno sube, el otro suele bajar.</li></ul>
<p>No dice cuál gana más ni cuánto se mueve cada uno, y cambia con el tiempo: no asegura que en la próxima caída se comporten igual. Con pocas semanas puede salir una correlación por casualidad; la web dice hasta qué cifra.</p>
<p class="nota">Correlación de Pearson de las variaciones semanales, con dividendos, de cierre de viernes a cierre de viernes; la semana en curso no cuenta. Hacen falta 20 semanas en común. No sale la liquidez, que casi no varía, ni FXE en euros. Los fondos (TERCIO, GEAR, AQR y GloAllo) publican su valor a su propia hora, DBMFE, TIPS10, BONOS20 y ORO cierran en Europa y los demás son cierres de EE. UU.: su correlación con ellos puede salir algo más baja de lo que es.</p>""", []),
    "variables": ("Variables", """
<p><b>Percentil histórico:</b> qué parte de toda su historia, desde el año indicado, queda por debajo del valor actual (100 = máximo; 50 = lo normal).</p>
<p><b>Cambio reciente:</b> en 13 semanas.</p>""", []),
    # ---------------- Variables macro ----------------
    "Estrés de crédito: diferencial Baa − Tesoro 10 años (puntos)": ("Diferencial de crédito Baa − Tesoro a 10 años", """
<p><b>Qué es.</b> La diferencia entre lo que rinden los bonos de empresas con calificación <b>Baa</b> de Moody's y lo que rinde el <b>bono del Tesoro de EE. UU. a 10 años</b> (no la letra a corto plazo).</p>
<ul><li><b>Baa</b> es el escalón más bajo del grado de inversión: empresas solventes, pero justo por encima del <i>high yield</i>.</li>
<li>Se mide en <b>puntos porcentuales</b>: 1,6 significa que una empresa Baa paga un 1,6 % anual más que el Tesoro por pedir prestado a plazo parecido.</li>
<li>Diario desde 1986 (aquí, cierres semanales).</li></ul>
<p><b>Lectura.</b> Sube = el mercado exige más por prestar a empresas: miedo a impagos, suele anticipar o acompañar caídas de la bolsa. Baja = confianza. Muy bajo = complacencia. Es la serie de crédito que usan las reglas porque permite comparar con 2002, 2008, 2020 y 2022.</p>""",
        [("Serie BAA10Y (FRED)", FRED + "BAA10Y")]),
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
    "Equiponderado / capitalización (RSP/SPY)": ("Equiponderado frente a capitalización (RSP/SPY)", """
<p>S&amp;P 500 con todas las empresas al mismo peso frente al S&amp;P 500 normal, ponderado por tamaño.</p>
<p><b>Lectura.</b> Subiendo = la subida se extiende a más empresas (amplitud sana). Bajando = mandan unas pocas grandes (concentración). El porcentaje de valores sobre su media de 50 y 200 sesiones está en la pestaña principal (Amplitud).</p>""", []),

    # ---------------- OPCIONES ----------------
    "gamma": ("Gamma de los creadores de mercado (SqueezeMetrics)", """
<p><b>Qué es.</b> Cuánto tendrían que comprar o vender los creadores de mercado de opciones del S&amp;P 500 por cada 1 % que se mueva el índice
para mantener cubiertas sus posiciones. Dato diario gratuito de SqueezeMetrics (GEX), con histórico desde 2011; se actualiza al día siguiente.</p>
<ul><li><b>Positiva:</b> compran en las caídas y venden en las subidas → amortiguan los movimientos.</li>
<li><b>Negativa:</b> venden en las caídas y compran en las subidas → amplifican los movimientos.</li></ul>
<p><b>Comprobación (2011–2026):</b> con la gamma negativa, la volatilidad de los 5 días siguientes fue más del doble (28 % frente a 12 %), pero el VIX
<b>bajó</b> de media 1,9 puntos en 5 días y 4,5 en 20, y el fondo de futuros del VIX (VIXY) subió solo el 43 % de las veces. La gamma negativa
llega cuando el susto ya ha empezado: no sirve como señal para comprar volatilidad. Solo información.</p>
<p><b>Segunda fuente.</b> Si SqueezeMetrics no responde, se muestra solo el signo (positiva o negativa) según SquawkFlow, que calcula con otro método;
su cifra y su historia (desde julio de 2026) no permiten dar percentil.</p>
<p><b>Segunda opinión (I ♡ VOL).</b> La misma idea con otro supuesto: los creadores de mercado tienen las call compradas y las put vendidas. Lo útil es su percentil del último año; su
cifra en dinero no se puede comparar con la de SqueezeMetrics ni con las de los bancos, que no son públicas.</p>""",
        [("I ♡ VOL: gamma del S&amp;P 500", "https://ilovevol.app/"), ("SqueezeMetrics: monitor de DIX y GEX", "https://squeezemetrics.com/monitor/dix"),
         ("SquawkFlow: datos abiertos (segunda fuente)", "https://squawkflow.com/data"),
         ("SqueezeMetrics: informe técnico de la GEX", "https://squeezemetrics.com/download/white_paper.pdf")]),
    "vivo": ("Registro de aciertos en vivo", """
<p><b>Qué es.</b> Cada día la web apunta lo que decía (cómo de cara está la bolsa, si hay peligro, si hay corrección, tendencia bajista o suelo, la puntuación y cada señal) y, cuando pasa el
tiempo, lo compara con lo que hizo de verdad el S&amp;P 500 (con dividendos) 1, 3, 6 y 12 meses después.</p>
<p><b>Por qué importa.</b> Todas las demás comprobaciones usan los mismos años con los que se eligieron las reglas, y eso las hace parecer mejores
de lo que son. Esta usa datos que no existían cuando se fijaron: es la prueba honesta.</p>
<p><b>Cómo leerla.</b> Con pocos casos no se puede concluir nada: hacen falta años y varios episodios de cada señal. Los días se guardan en
datos/registro_vivo.csv del repositorio.</p>""", []),
    "comprobacion": ("Comprobación histórica de las señales", """
<p><b>Qué es.</b> Repite, con las mismas reglas de la web y los datos de ese día, la comprobación de la puntuación (cada señal y cada
franja) y del peligro (cada vez que saltó) desde 1998.</p>
<p><b>Cuándo.</b> Solo cuando se pulsa «Repetir la comprobación» (como mucho una vez al día). No comprueba la estrategia completa de la cartera
(eso es la tabla «Qué habría pasado» de las INSTRUCCIONES).</p>
<p><b>Para qué sirve.</b> Para ver si una señal deja de funcionar claramente. No para retocar umbrales: los puntos y las reglas se fijaron mirando estos mismos
años, y cambiarlos cada vez que algo sale un poco peor sería ajustar la web al pasado.</p>""", []),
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
    "amplitud_sp": ("Amplitud del S&P 500", """
<p><b>Qué es.</b> Porcentaje de las acciones del S&amp;P 500 que cierran por encima de su media de 50 sesiones (unos 2,5 meses) y de 200 sesiones (unos 10 meses).
Mide si la caída alcanza a casi todo el mercado o solo a una parte. Ejemplo: 27 % = solo 27 de cada 100 acciones están sobre su media de 50 sesiones.</p>
<p><b>Referencia de suelo (BTIG, Jonathan Krinsky, 1-12-2026 y 16-12-2026, datos de Bloomberg).</b> En el peor momento de cada una de las 11 correcciones
del S&amp;P 500 de más del 10 % desde 1997, entre el 0,2 % y el 17,1 % de sus acciones seguía sobre su media de 50 sesiones: ningún suelo con más del 17 %.
Es una condición necesaria, no suficiente: bajar del 17 % no garantiza el suelo, y con solo 11 casos es una regla de criterio, no calibrada.</p>
<p><b>Cómo puntúa (desde el 25-12-2026).</b> Da dos señales. <b>Hundimiento</b> (15 puntos): en algún cierre de las últimas 26 semanas, a la vez, el 20 % o menos de las empresas sobre su media de 50 sesiones y el
S&amp;P 500 un 10 % o más por debajo de su máximo de 252 sesiones. <b>Recuperación</b> (15 puntos): después del hundimiento, el 85 % o más de las empresas vuelve a estar sobre su media de 50 sesiones.</p>
<p>Es un 20 % y no un 17 % para tener margen: con el dato de cada día desde 1996, en los 21 suelos
de 1997 a 2025 (el cierre más bajo de 3 meses antes y después, con una caída de más del 10 %) había un 20 % o menos el mismo día; con un 18 % se habrían quedado fuera los de 04-2001 (19,4 %)
y 02-2016 (19,2 %). El porcentaje sobre la media de 200 sesiones es solo consulta. La aproximación con los 11 sectores se
comprobó desde 1999 y se retiró: tras sus avisos el mercado hizo lo mismo que cualquier día (confirma el suelo, no lo anticipa).</p>
<p><b>Cómo se calcula aquí.</b> Índices $S5FI (media de 50) y $S5TH (media de 200) de Barchart, cierre de cada sesión, leídos de la página gratuita de EODData.
Si falla, cálculo propio con los cierres de Yahoo Finance de los 503 valores (diferencia medida el 17-12-2026: hasta 1,3 puntos). La caída se mide con
el fondo SPY (sin dividendos) desde su cierre más alto de las últimas 252 sesiones, que son un año de bolsa: no tiene que ver con la media de 50, solo dice cuánto ha bajado el índice. Con el cálculo propio, si el resultado
queda a 1,5 puntos o menos del 20 o del 85 %, ese día no se da por seguro. Hasta el 03-12-2026, el histórico publicado que se enlaza abajo.</p>""",
        [("EODData: $S5FI (media de 50)", "https://www.eoddata.com/stockquote/INDEX/S5FI.htm"),
         ("EODData: $S5TH (media de 200)", "https://www.eoddata.com/stockquote/INDEX/S5TH.htm"),
         ("StockCharts ChartSchool: porcentaje sobre la media", "https://chartschool.stockcharts.com/table-of-contents/market-indicators/percent-above-moving-average"),
         ("Histórico desde 1996 (RThong/market-breadth-data, CC BY 4.0)", "https://github.com/RThong/market-breadth-data")]),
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
<p><b>Cuidado.</b> Efectos débiles e inestables; no deciden nada.</p>""",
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
    "Recompras": ("Recompras", """<p>Días en que más de la mitad del S&amp;P 500 (por capitalización) entra en blackout de recompras o sale de él, estimados empresa por empresa. Ver la tabla del principio.</p>""", []),
    "Índices": ("Reconstitución de índices Russell", """
<p>FTSE Russell recompone sus índices de EE. UU. (Russell 1000, 2000…). Desde 2026 lo hace dos veces al año, en junio y diciembre. Genera un volumen enorme al cierre del día efectivo, sobre todo en small caps. El día de referencia fija qué empresas entran y salen.</p>""",
        [("FTSE Russell: reconstitución de diciembre de 2026", "https://www.lseg.com/en/media-centre/press-releases/ftse-russell/2026/ftse-russell-begins-december-2026-semi-annual-russell-us-indexes-reconstitution")]),
    "Fed": ("Reuniones de la Fed (FOMC)", """
<p>Decisión de tipos de interés y, en las reuniones trimestrales, nuevas previsiones. El día de la decisión aumenta la volatilidad de bonos, dólar y bolsa.</p>""",
        [("Reserva Federal: calendario", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")]),
    "Datos": ("Inflación y paro de EE. UU.", """
<p>Los dos salen una vez al mes a las 8:30 de Nueva York, normalmente las 14:30 en España.</p>
<ul><li><b>IPC:</b> la inflación. De él sale la alarma de la inflación.</li>
<li><b>Informe de empleo:</b> el paro. De él sale la regla de Sahm, que es la alarma del paro.</li></ul>""",
        [("BLS: calendario del IPC", "https://www.bls.gov/schedule/news_release/cpi.htm"), ("BLS: calendario del informe de empleo", "https://www.bls.gov/schedule/news_release/empsit.htm")]),
    "Estrategia": ("Lo que toca en la estrategia", """
<ul><li><b>Revisión del mes:</b> el primer viernes. Se decide con el cierre de ese día, o con el del jueves si es festivo, y la orden sale en la web al día siguiente.</li>
<li><b>Aportación:</b> el primer viernes de marzo y el de octubre. La web dice ese día adónde va el dinero.</li>
<li><b>PERMANENTE:</b> su aportación, esos mismos días. Adónde va lo dicen sus INSTRUCCIONES.</li></ul>""", []),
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
_CAP_FUENTE = ""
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
<p><b>En esta web.</b> Diferencia del primer vencimiento al de 12 meses después: por debajo de −2 %, backwardation; por encima de +2 %, contango; entre medias, plana (umbral de criterio, solo descriptivo). La columna «Renovación a 12 meses» es la ganancia o pérdida aproximada de renovar durante un año <b>si el contado no cambia</b>. Solo información: no cambia ninguna regla.</p>
<p><b>Datos.</b> Brent, WTI, gas de EE. UU. (Henry Hub) y cobre: precio de liquidación oficial de cada vencimiento (publicado por el mercado y difundido por CNBC) o, si aún no está publicado, el último precio negociado (la nota de la gráfica dice cuál). Gas europeo (TTF): último precio negociado del día en ICE Endex, con 15 minutos de retraso, gratuito según la política de datos de ICE. Si CNBC falla, el Brent se toma de ICE.</p>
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
# Se descargan en diario (mismas consultas): SPY y los 11 sectores
DIARIOS_TIINGO = {"SPY", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU", "XLRE", "XLC"}
OTROS_TIINGO = ["CPER",
                "BIZD", "JBBB", "JAAA",                                   # crédito privado (aproximación)
                "XLK", "XLF", "XLV", "XLY", "XLP", "XLI", "XLB", "XLU", "XLRE", "XLC"]   # amplitud por sectores (XLE ya es motor)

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
TEND_FONDOS = {"TIPS10": "Bonos largos ligados a inflación"}      # productos de FONDOS_B100 que sí salen en la tendencia por motor, solo de consulta (31-12-2026)
MOTOR_INICIAL = "SPY"             # único motor marcado de inicio en la vista en base 100
# Fondos de inversión en la vista en base 100, marcados de inicio (21, 24 y 25-12-2026): solo para verlos junto a los motores; no son motores ni entran
# en ninguna regla. «yahoo»: valor liquidativo diario en euros. «titulo»: palabras que tiene que llevar el nombre que da Yahoo. «ficha»: página que da el
# último valor buscándolo por su ISIN; sirve para comprobar y como segunda fuente. Cada
# fondo cuesta 2 consultas al día (Yahoo y ficha).
QUEFONDOS = "https://www.quefondos.com/es/fondos/ficha/index.html?isin="
FONDOS_B100 = {
    "TERCIO": {"nombre": "Tercio Capital A", "isin": "ES0174115040", "yahoo": "0P0001OR4G.F", "titulo": ("TERCIO CAPITAL A",), "desde": "2022-03-01",
               "archivo": "tercio_a.csv", "color": "#d81b60", "ficha": QUEFONDOS + "ES0174115040", "web": "quefondos", "corto": "tercio"},
    "GEAR": {"nombre": "Jupiter Merian Global Equity Absolute Return (GEAR), clase L EUR cubierta", "isin": "IE00BLP5S460", "yahoo": "0P00013398.F",
             "titulo": ("MERIAN", "L € H"), "desde": "2009-01-01", "archivo": "fondo_gear.csv", "color": "#00a3bf",
             "ficha": QUEFONDOS + "IE00BLP5S460", "web": "quefondos", "corto": "gear"},
    "AQR": {"nombre": "AQR Style Premia UCITS, clase RAE EUR", "isin": "LU1662506093", "yahoo": "0P0001BD9S.F", "titulo": ("AQR STYLE PREMIA", "RAE EUR"),
            "desde": "2017-01-01", "archivo": "fondo_aqr.csv", "color": "#8a8d00",
            "ficha": "https://ironia.tech/alternativos/aqr-capital-management-llc/aqr-style-premia-ucit-rae-eurhdg/LU1662506093", "web": "IronIA", "corto": "aqr"},
    # Desde el 31-12-2026 no está en ninguna de las dos estrategias («aparte»): el autor lo quiere solo aquí y en las correlaciones, para compararlo
    "GloAllo": {"nombre": "Global Allocation R FI", "isin": "ES0116848005", "yahoo": "0P0000RREN.F", "titulo": ("GLOBAL ALLOCATION R",), "desde": "2010-01-01", "salto": 0.25,      # en marzo de 2020 varió un −16 % y un +20 % en un día
                "archivo": "fondo_global.csv", "color": "#64748b", "ficha": QUEFONDOS + "ES0116848005", "web": "quefondos", "corto": "global_allocation", "aparte": True},
    # Cotizados en bolsa (26-12-2026): sin ficha ni histórico propio (sus precios no se guardan en datos/, que es público): 1 consulta al día cada uno. Se
    # comprueban con un motor que mide lo mismo («contraste»): lo ganado en 52 semanas, en dólares, no puede diferir más de FONDO_CONTRASTE puntos.
    "DBMFE": {"nombre": "iMGP DBi Managed Futures R EUR", "clase": "ETF", "isin": "LU2951555403", "yahoo": "DBMFE.PA", "titulo": ("DBI MANAGED FUTURES",), "desde": "2025-03-01",
              "min": 300, "contraste": "DBMF", "antes": "DBMF", "color": "#16a34a", "ficha": "https://finance.yahoo.com/quote/DBMFE.PA", "corto": "dbmfe"},
    # Con el dólar cubierto (31-12-2026), lo que gana en euros no sigue al cambio: se comprueba en euros con LTPZ, el ETF de EE. UU. de esos mismos bonos (a más de 15 años), en dólares y con
    # dividendos (1 consulta más). Cubrir resta unos 2 puntos al año: del 04-2021 al 12-2026, la diferencia en 52 semanas fue de −8,1 a +3,3 puntos; de ahí su margen
    "TIPS10": {"nombre": "UBS TIPS 10+ con el dólar cubierto", "clase": "ETF", "isin": "LU1459803059", "yahoo": "TIP10E.MI", "titulo": ("TIPS 10+", "HEUR"), "desde": "2020-03-01",
               "contraste": "LTPZ", "cubierto": True, "margen": 10, "color": "#5d3a2e", "ficha": "https://finance.yahoo.com/quote/TIP10E.MI", "corto": "tips"},
    "BONOS20": {"nombre": "iShares $ Treasury Bond 20+ sin cubrir", "clase": "ETF", "isin": "IE00BFM6TC58", "yahoo": "DTLA.L", "titulo": ("TREASURY BOND 20+", "(ACC)"), "desde": "2018-05-01", "divisa": "USD",
                "contraste": "TLT", "color": "#7c3aed", "ficha": "https://finance.yahoo.com/quote/DTLA.L", "corto": "bonos20"},
    # El mismo producto cotiza en euros (EGLN en Londres, PPFB en Xetra), pero Yahoo mezcla dólares y euros en EGLN hasta 2016 y PPFB empieza en 2021: se usa su cotización en dólares
    "ORO": {"nombre": "iShares Physical Gold", "clase": "ETC", "isin": "IE00B4ND3602", "yahoo": "IGLN.L", "titulo": ("ISHARES PHYSICAL GOLD",), "desde": "2011-01-01", "divisa": "USD",
            "contraste": "GLD", "color": "#e0a100", "ficha": "https://finance.yahoo.com/quote/IGLN.L", "corto": "oro"},
}
FONDO_MIN_DIAS, FONDO_SALTO = 600, 0.15           # días de historia que hacen falta la primera vez y mayor variación creíble de un día a otro (salvo el «salto» propio de un fondo)
FONDO_CONTRASTE = 8                               # puntos (salvo el «margen» propio de un cotizado)
B100_LARGO_PASO = 4                               # «desde que hay datos»: un punto cada 4 semanas
B100_PERIODOS, CORREL_MIN = (24, 52, 156, 260), 20   # periodos que se pueden elegir (semanas) y semanas en común que hacen falta para dar una correlación
REF_EUR = "€STR"                                  # referencia de liquidez de la vista en base 100 en euros
DESC = {
    "TIPS10": "UBS TIPS 10+ con el dólar cubierto (LU1459803059): ETF de bonos de EE. UU. a más de 10 años, ligados a la inflación. Su precio en euros se pasa a dólares con el cambio del BCE.",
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

# Informe de empleo del BLS (de él sale la regla de Sahm): https://www.bls.gov/schedule/news_release/empsit.htm, leído el 27-12-2026
PARO_EEUU = [
    "2027-01-08", "2027-02-05", "2027-03-05", "2027-04-02", "2027-05-07", "2027-06-04", "2027-07-02",
    "2027-08-06", "2027-09-03", "2027-10-08", "2027-11-05", "2027-12-03",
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


# --- Una parte que falla no para la web (22-12-2026). Todo el programa va por partes: si una da error, se apunta aquí, sale «sin dato» en su sitio y
# en el detector de fallos, y el resto de la web se publica igual. Lo que decide sin poder calcularse sale como «NO SE PUEDE DECIDIR», nunca como «no».
# Todo código nuevo del programa principal va dentro de un «with parte(...)» o de un «intento(...)»; pruebas/prueba_fallos.py lo comprueba.
PARTES_ROTAS = []      # (parte, error)
DETECTADAS = []        # las que ya ha visto el detector
RESULTADO = {"senales": {}}      # lo que ha decidido la web hoy, para las pruebas (pruebas/escenarios.py)
NO_COINCIDE = []       # (dato, detalle): lo que decide y no ha salido igual en el segundo cálculo (verificacion.py); hoy no decide
SIN_CALCULO = "sin dato: no se pudo calcular hoy (ver el detector de fallos)"


class parte:
    """with parte(nombre, lista, rota): si algo falla dentro, deshace lo que se hubiera añadido a la lista, pone «rota» en su lugar y sigue."""
    def __init__(self, nombre, lista=None, rota=None):
        self.nombre, self.lista, self.rota, self.fallo = nombre, lista, rota, False

    def __enter__(self):
        self.n = len(self.lista) if self.lista is not None else 0
        return self

    def __exit__(self, tipo, ex, tb):
        if tipo is None or not issubclass(tipo, Exception):
            return False
        import traceback
        self.fallo = True
        donde = traceback.extract_tb(tb)[-1]
        print(f"PARTE ROTA · {self.nombre} · {tipo.__name__}: {str(ex)[:150]} ({os.path.basename(donde.filename)}, línea {donde.lineno})", flush=True)
        PARTES_ROTAS.append((self.nombre, f"{tipo.__name__}: {str(ex)[:120]}"))
        if self.lista is not None:
            del self.lista[self.n:]
            r_ = f'<p class="nota"><b>{e(self.nombre)}:</b> {SIN_CALCULO}.</p>' if self.rota is None else self.rota
            if r_:
                self.lista.append(r_)
        return True


def intento(nombre, fn, *a, defecto=None, **k):
    """fn(*a, **k) o, si falla, el valor por defecto (y queda apuntado como parte rota)."""
    r = defecto
    with parte(nombre):
        r = fn(*a, **k)
    return r


def _f2(x):
    return fmt(x, 2)


def tarjeta_rota(nombre):
    return f'<div class="ind"><div class="t"><b>{e(nombre)}</b></div><div class="v"><span class="etq gris">SIN DATO</span></div><div class="nota">{SIN_CALCULO}.</div></div>'


TOCA_ROTA = ('<div class="hoy toca"><h2 class="primero">Qué toca ahora</h2><p><b>NO SE PUEDE DECIDIR HOY.</b> No se han podido preparar las órdenes por un error del programa '
             '(ver el detector de fallos). No muevas nada hasta que vuelvan.</p></div>')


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


DESDE_SENT = "1993-01-01"      # los percentiles de la capitulación a largo se miden desde aquí: es como se comprobaron los puntos (comprobacion.py usa esta misma función)


def sentimiento_largo(ecy_m, vix_s, spy_s):
    """Los tres percentiles de la capitulación a largo, de 0 (pánico o barata) a 100: valoración, calma y distancia a la media de 200 semanas. None si falta el dato."""
    desde = lambda s: s.dropna()[lambda x: x.index >= DESDE_SENT] if s is not None else pd.Series(dtype=float)
    e_, v_, p_ = desde(ecy_m), desde(vix_s), desde(spy_s)
    d_ = (p_ / p_.rolling(200).mean() - 1).dropna()
    return 100 - pct(e_) if len(e_) else None, 100 - pct(v_) if len(v_) else None, pct(d_) if len(p_) > 210 else None


def capitulacion_reciente(ecy_m, vix_s, spy_s):
    """[(viernes, sentimiento)] de las 13 últimas semanas, cada una con lo que se sabía ese viernes (el ECY de un mes, 31 días después de que acabe; el de la última, el que haya). None si falta algo."""
    out, sale = [], pd.to_datetime(ecy_m.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)
    for q, w in enumerate(reversed(spy_s.dropna().index[-reglas.CAP_SEMANAS:])):
        r = sentimiento_largo(ecy_m if q == 0 else ecy_m[sale <= w], vix_s[vix_s.index <= w], spy_s[spy_s.index <= w])
        if None in r:
            return None
        out.append((w, float(np.mean(r))))
    return out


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
CUPOS = {"api.tiingo.com": ("Tiingo", "https://www.tiingo.com/about/pricing"),
         "api.stlouisfed.org": ("FRED", "https://fred.stlouisfed.org/docs/api/fred/"),
         "api.bls.gov": ("BLS", "https://www.bls.gov/developers/api_faqs.htm")}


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
    def _agotado(h_, l_):
        """El cupo agotado que dice la fuente: el de datos al mes si habla de «bandwidth»; si no, cualquiera de sus límites."""
        if h_ not in CUPO_AGOTADO:
            return False
        return ("GB" in l_) if "bandwidth" in CUPO_AGOTADO[h_].lower() else True
    resumen = []         # (servidor, texto, queda)
    for h_ in CUPOS:
        suyas = [x for x in filas if x[0] == h_]
        ag = next((x for x in suyas if _agotado(h_, x[1])), None)
        x = ag or min(suyas, key=lambda y: y[3])
        resumen.append((h_, x[1] if ag else f"{x[1]}: {x[2]}", "AGOTADO (lo dice la propia fuente)" if ag else fmt(x[3], 0, " %")))
    html_ = ('<p class="nota"><b>Cupo que queda en las fuentes</b> (estimación propia; las demás no publican ningún límite): '
             + " · ".join(f'<a href="{e(CUPOS[h_][1])}" target="_blank" rel="noopener">{e(CUPOS[h_][0])}</a>, <b>{e(q_)}</b> ({e(t_)})' for h_, t_, q_ in resumen) + '.</p>')
    return html_, "CUPO QUE QUEDA EN LAS FUENTES (estimación propia): " + "; ".join(f"{CUPOS[h_][0]}, {t_}: queda {q_}" for h_, t_, q_ in resumen) + "."


# ===== FUENTES QUE LLEVAN MUCHO TIEMPO FALLANDO (22-12-2026): mensaje abajo de la página; NUNCA se oculta un dato sin decirlo.
# datos/fallos_seguidos.json guarda desde qué día falla cada uno sin interrupción; un solo día bueno lo borra.
FALLOS_DIAS = 30
FALLOS_LARGOS = {"html": ""}
# Lo que decide (reglas.DATOS), con el nombre con el que sale en el panel y en el detector de fallos
DECIDEN = {"ecy": "ECY", "cape": "CAPE al precio del viernes", "paro": "Alarma del paro", "inflacion": "Alarma de la inflación", "curva": "Alarma de la curva de tipos",
           "bajo": "S&P 500 frente a su media de 40 semanas", "fase": "Corrección, tendencia bajista y suelo", "fed": "Señal de la Fed"}
_DECIDE_FRED = ("CPIAUCSL", "SAHMREALTIME", "T10Y3M", "WALCL")


def _decide(n):
    """¿Ese dato interviene en alguna regla? (cómo de cara está la bolsa, alarmas, media de 40 semanas, corrección, tendencia bajista y suelo, señal de la Fed, regla del dólar). El resto es de consulta."""
    return (n in {FRED_SERIES[k] for k in _DECIDE_FRED} | {"Cboe VIX", "CAPE / ECY (Shiller)", "DXY (índice del dólar)",
                                                          "Precios de los fondos", "Precio de SPY", "Precio SPY"}
            or n.startswith(("Órdenes de hoy", "Estado de la estrategia", "Señal «", "Fila «", *DECIDEN.values(), "Alarma", "Puntuación, suma", "Lectura del ECY", "Sentimiento", "Amplitud del S&P 500 (EODData)", "Señales de amplitud", "Suelo completo",
                             "Distancia a la media", "S&P 500 frente")) and not any(n.startswith((f"Señal «{k}", f"Fila «{k}")) for k in reglas.CONSULTA) or any(f", {k})" in n or f":{k})" in n for k in _DECIDE_FRED))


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


def aviso_parada():
    """Lo que avisa, en el propio navegador, de que la web lleva más de 28 horas sin actualizarse."""
    gen_ms = int(pd.Timestamp(AHORA).tz_localize("UTC").timestamp() * 1000)
    return ('<p class="det-web" data-gen="' + str(gen_ms) + '"></p><script>(function(){var p=document.querySelector(".det-web[data-gen]");if(!p)return;'
          'var g=+p.getAttribute("data-gen");if(!(g>0))return;var h=(Date.now()-g)/36e5,f=new Date(g).toLocaleString("es-ES",{timeZone:"Europe/Madrid",'
          'day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"}).replace(/\\//g,"-");'
          'if(h>28){p.className="det-web mal";p.innerHTML="<b>✘ LA WEB NO SE HA ACTUALIZADO</b> desde el "+f+" (hace "+Math.round(h)+'
          '" horas; lo normal es cada día a partir de las 06:17). Revisa la ejecución en <a href=\'https://github.com/PabloJaca89/diagnosticador/actions\''
          ' target=\'_blank\' rel=\'noopener\'>GitHub Actions</a>.";'
          'var b=document.createElement("div");b.className="det-aviso";b.innerHTML=p.innerHTML;document.body.insertBefore(b,document.body.firstChild);}'
          '})();</script>')


def programa_comprobado():
    """(texto, ¿algo mal?): cuándo pasó el programa todas las pruebas (pruebas/comprobado.json, lo escribe comprobar-y-publicar.yml)."""
    if os.environ.get("COMPROBADO_HOY") == "1":                    # se está publicando justo después de pasarlas
        return f"Programa comprobado el {pd.Timestamp.now(tz='Europe/Madrid'):%d-%m-%Y}.", False
    try:
        with open(os.path.join("pruebas", "comprobado.json"), encoding="utf-8") as f:
            d = json.load(f)
        t = f"Programa comprobado el {d['fecha']}."
    except Exception:  # noqa
        return "No consta que este programa haya pasado las pruebas.", True
    if d.get("fallo"):
        return f"{t} Las pruebas del {d['fallo']} han fallado: pide a Claude que las mire.", True
    return t + (" Hay un cambio posterior que no las ha pasado y no se usa." if os.environ.get("CAMBIO_SIN_COMPROBAR") == "1" else ""), False


def fallos_y_orden(datos):
    """Lo primero que dice el detector: ¿impiden los avisos de hoy decidir la orden? (clase, frase). datos: los nombres de lo que tiene aviso (petición del autor, 27-12-2026)."""
    o, toca = RESULTADO.get("orden"), RESULTADO.get("toca") or []
    if not o or any(b == reglas.FALTA for _, b, _ in toca):
        return "mal", "✘ Hoy falta algo para decidir. Mira qué dice arriba, en «Qué toca ahora», y no muevas nada hasta que esté."
    if o["luego"] and not o["luego"]["se_sabe"]:
        return "mal", "✘ La orden de hoy no cambia, pero falta un dato para saber qué saldría en la próxima revisión."
    decide = [n for n in dict.fromkeys(datos) if _decide(re.sub(r"^Precios de \d+ fondos .*$", "Precios de los fondos", n))]
    return "aviso", "✔ Ningún aviso impide decidir la orden." + (f" De los datos que deciden, tienen aviso, pero hoy hay dato: {'; '.join(decide)}." if decide else " Todos son de datos de consulta.")


def detector_minimo():
    """Si falla el propio detector: al menos, la lista de lo que no se pudo descargar o calcular."""
    DETECTADAS[:] = PARTES_ROTAS
    filas = [f"{n}: NO SE HA PODIDO DESCARGAR hoy" for n, _ in ERRORES] + [f"{n}: NO SE HA PODIDO CALCULAR hoy: error del programa" for n, _ in PARTES_ROTAS]
    filas += [f"{n}: LOS DOS CÁLCULOS DE LA WEB NO COINCIDEN, hoy no decide ({m})" for n, m in NO_COINCIDE]
    return ('<div class="detector mal"><h2>Detector de fallos</h2>' + aviso_parada() + "<ul>" + "".join(f"<li>{e(x)}</li>" for x in filas) + "</ul></div>",
            f"DETECTOR DE FALLOS: {len(filas)} fallos. " + "; ".join(filas) + ".")


def detector_fallos(precios):
    """Lista clara de datos que no se han podido descargar o que llegan con un retraso anómalo, con enlace a su fuente."""
    filas = []   # (gravedad, dato, qué pasa, detalle, url)
    for n, m in ERRORES:
        filas.append((0, n, "NO SE HA PODIDO DESCARGAR hoy", "se acabó el tiempo de la actualización" if m == "sin tiempo" else m, _url_de(n)))
    n_des = len(filas)
    precios_copia = {}
    cuenta = {"copia": 0, "respaldo": 0, "segunda": 0, "otro": 0}
    for a in AVISOS:
        n, m, tipo = a[0], a[1], tipo_aviso(a)
        if n.startswith("Precio ") and " " not in n[7:]:          # precios de los fondos: una sola fila por motivo
            precios_copia.setdefault((m.split(";")[0], tipo), []).append(n[7:])
        else:
            filas.append((1, n, EST_AVISO.get(tipo, tipo), m, _url_de(n)))
            cuenta[tipo if tipo in EST_AVISO else "otro"] += 1
    for (motivo, tipo), ts in precios_copia.items():
        filas.append((1, f"Precios de {len(ts)} fondos ({'Yahoo Finance en lugar de Tiingo' if tipo == 'respaldo' else 'copia guardada' if tipo == 'copia' else 'sin dato'})",
                      EST_AVISO.get(tipo, tipo), motivo + (f": {', '.join(ts)}" if len(ts) <= 10 else ""), "https://www.tiingo.com/"))
        cuenta[tipo if tipo in EST_AVISO else "otro"] += 1
    if any(t_ == "respaldo" for _, t_ in precios_copia):           # la misma caída de Tiingo: una sola fila
        sem_ = [x for x in filas if x[1] == "Precios de la semana en curso"]
        filas = [x for x in filas if x not in sem_]
        cuenta["respaldo"] -= len(sem_)
    for k, m in bloques.META.items():
        with parte(f"Revisión de {k}"):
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
                              f"último dato {bloques.f_obs(m)} (hace {dias} días); {normal}", m.get("url", "")))
    for t, s_ in sorted((precios or {}).items()):
        with parte(f"Revisión del precio de {t}"):
            if s_ is None or not len(s_):
                continue
            dias = (HOY - pd.Timestamp(s_.index[-1])).days
            if dias > TOPE_DIAS["W"]:
                filas.append((2, f"Precio de {t}", "RETRASO ANÓMALO: el precio no se ha actualizado",
                              f"último dato {pd.Timestamp(s_.index[-1]):%d-%m-%Y} (hace {dias} días); lo normal, como mucho 10",
                              f"https://www.tiingo.com/{t.lower()}/overview"))
    DETECTADAS[:] = PARTES_ROTAS                  # partes de la web que han dado error al prepararse (las demás han salido igual)
    filas += [(0, n, "NO SE HA PODIDO CALCULAR hoy: error del programa", m, "") for n, m in PARTES_ROTAS]
    filas += [(0, n, "LOS DOS CÁLCULOS DE LA WEB NO COINCIDEN: hoy no decide", m, "") for n, m in NO_COINCIDE]
    t_prog, mal_prog = programa_comprobado()
    if mal_prog:
        filas.append((1, "Programa de la web", "PRUEBAS SIN PASAR", t_prog, "https://github.com/PabloJaca89/diagnosticador/actions/workflows/comprobar-y-publicar.yml"))
        cuenta["otro"] += 1
    filas.sort(key=lambda x: x[0])
    try:        # lo que falla hoy: sin descargar, fuente habitual caída (copia, respaldo o segunda fuente) o dato que ya no se renueva
        FALLOS_LARGOS["html"], FALLOS_LARGOS["txt"] = fallos_largos(
            [(x[1], ("el programa da error al calcularlo" if "CALCULAR" in x[2] or "CÁLCULOS" in x[2] else "no se puede descargar" if x[0] == 0 else "su fuente habitual falla y se usa otra" if x[2] in EST_AVISO.values()
                     else "su fuente ya no lo renueva")) for x in filas if x[0] in (0, 2) or x[2] in EST_AVISO.values()])
    except Exception as ex_fl:  # noqa  (el mensaje nunca detiene la web)
        FALLOS_LARGOS["html"], FALLOS_LARGOS["txt"] = "", f"FUENTES QUE LLEVAN MUCHO FALLANDO: no se pudo calcular ({str(ex_fl)[:80]})"
    n_rev = len(bloques.META) + len(precios or {})
    js = aviso_parada()
    if not filas:
        html_ = (f'<div class="detector ok"><h2>Detector de fallos{i("detector")}</h2>{js}<p><b>✔ Todo en orden:</b> {n_rev} fuentes y series '
                 f'comprobadas; ninguna ha fallado ni llega con retraso. {e(t_prog)}</p></div>')
        return html_, f"DETECTOR DE FALLOS: todo en orden ({n_rev} fuentes y series comprobadas).\n{t_prog.upper()}"
    ETQ_G = {0: "fallo", 1: "copia", 2: "retraso"}
    cuerpo = "".join(
        f'<tr class="{ETQ_G[g]}{" decide" if g == 0 and _decide(d) else ""}"><td><b>{e(d)}</b></td><td>{e(q)}' + (f'<div class="nota">{e(det)}</div>' if det else "") + '</td><td>'
        + (f'<a href="{e(url)}" target="_blank" rel="noopener">Ver en la fuente ↗</a>' if url else "—") + '</td></tr>' for g, d, q, det, url in filas)
    n_f = n_des
    n_r = sum(1 for x in filas if x[0] == 2)
    resumen = " · ".join(t_ for t_ in (f"{n_f} sin descargar" if n_f else "", f"{len(DETECTADAS)} sin calcular" if DETECTADAS else "",
                                         f"{len(NO_COINCIDE)} sin confirmar por el segundo cálculo" if NO_COINCIDE else "",
                                         f"{cuenta['copia']} de la copia guardada" if cuenta["copia"] else "",
                                         f"{cuenta['respaldo']} del respaldo de Yahoo Finance" if cuenta["respaldo"] else "",
                                         f"{cuenta['segunda']} de su segunda fuente" if cuenta["segunda"] else "",
                                         f"{cuenta['otro']} con otros avisos" if cuenta["otro"] else "",
                                         f"{n_r} con retraso anómalo" if n_r else "") if t_)
    clase, frase = fallos_y_orden([x[1] for x in filas])
    html_ = (f'<div class="detector {clase}"><h2>Detector de fallos{i("detector")}</h2>{js}<p class="det-orden"><b>{e(frase)}</b></p><p>{e(resumen[0].upper() + resumen[1:])}, de {n_rev} fuentes y series comprobadas. {e(t_prog)}</p>'
             '<table class="det-t"><tr><th>Dato</th><th>Qué pasa</th><th>Fuente</th></tr>' + cuerpo + '</table></div>')
    return html_, f"DETECTOR DE FALLOS: {resumen}. " + "; ".join(f"{d}: {q}" + (f" ({det})" if g == 2 or "CÁLCULOS" in q else "") for g, d, q, det, _ in filas) + f".\nLOS AVISOS Y LA ORDEN: {frase}\n{t_prog.upper()}"


def amplitud_que_decide(amp):
    """(% de empresas sobre su media de 50 sesiones, día a día desde 1996; días cuya cifra es un cálculo propio y puede diferir de la oficial en AMPLITUD_MARGEN puntos).
    La memoria de las señales llega a 34 semanas atrás: lo anterior al histórico propio (04-12-2026) sale del archivo de las pruebas (RThong/market-breadth-data, CC BY 4.0)."""
    base = pd.read_csv(AMPLITUD_BASE, parse_dates=["fecha"]).set_index("fecha")["m50"].astype(float)
    if amp is None or "m50" not in amp:
        return base, set()
    m = amp["m50"].dropna().astype(float)
    propias = set(amp.index[~amp["fuente"].astype(str).str.startswith("EODData")]) & set(m.index) if "fuente" in amp else set()
    return pd.concat([base[~base.index.isin(amp.index)], m]).sort_index(), propias


def senales_amplitud(m50, propias, spy_d, viernes, desde=None):
    """Hundimiento de la bolsa y recuperación, con lo que se ha mirado, para contarlo.
    «hundimiento»: ¿en algún cierre de las 26 últimas semanas había a la vez pocas empresas sobre su media de 50 sesiones y una caída suficiente del S&P 500? True, False o None (falta algún día
    que podría cambiar la respuesta). «recuperacion»: los puntos (0 o 15) del % más alto de las 8 últimas semanas, después del último hundimiento y como mucho 130 sesiones después de él; None si
    no se sabe, y entonces «techo» es lo más que podría dar. desde: si se da, solo cuentan las recuperaciones de después de ese día."""
    if spy_d is None:
        return None
    c = spy_d.dropna().sort_index()
    c = c[c.index <= viernes]
    n_dias = reglas.RECUP_SESIONES + 5 * reglas.RECUP_SEMANAS + 15
    if len(c) < 252 + n_dias or c.index[-1] <= viernes - pd.Timedelta(days=7):
        return None
    d = pd.DataFrame({"caida": (c / c.rolling(252).max() - 1) * 100}).iloc[-n_dias:]
    d["m50"] = m50.reindex(d.index)
    dif = pd.Series([AMPLITUD_MARGEN if f in propias else 0.0 for f in d.index], d.index)
    lo, hi = (d["m50"] - dif).fillna(0.0), (d["m50"] + dif).fillna(100.0)
    baja, k = d["caida"] <= -reglas.AMPLITUD_CAIDA + 1e-9, np.arange(len(d))
    seguro, posible = (baja & (hi <= reglas.AMPLITUD)).values, (baja & (lo <= reglas.AMPLITUD)).values
    en = lambda semanas: d.index > viernes - pd.Timedelta(weeks=semanas)
    rec, ultimas = en(reglas.HUND_SEMANAS), en(reglas.RECUP_SEMANAS) & (d.index > (desde if desde is not None else pd.Timestamp.min))
    hund = True if (seguro & rec).any() else None if (posible & rec).any() else False
    pts = lambda s: np.select([s >= a for a, _ in reversed(reglas.ESCALONES)], [p for _, p in reversed(reglas.ESCALONES)], 0)
    # lo más que puede dar: cada día, contado desde el último hundimiento posible anterior a él, si después no hay ninguno seguro
    previo = pd.Series(np.where(posible, k, np.nan)).ffill().shift(1).values
    fijo = k[seguro][-1] if seguro.any() else -1
    vale = (k > fijo) & ultimas & (k - previo <= reglas.RECUP_SESIONES)
    techo = int(pts(hi.values)[vale].max()) if vale.any() else 0
    # lo menos: con el último hundimiento posible que peor venga
    suelo = techo
    for h in ([fijo] if fijo >= 0 else [None]) + [x for x in k[posible] if x > fijo]:
        z = (k > h) & (k <= h + reglas.RECUP_SESIONES) & ultimas if h is not None else np.zeros(len(k), bool)
        suelo = min(suelo, int(pts(lo.values)[z].max()) if z.any() else 0)
    r = {"hundimiento": hund, "recuperacion": suelo if suelo == techo else None, "techo": techo, "dia_h": None, "m50_h": None, "caida_h": None, "dia_r": None, "m50_r": None}
    sem = d[en(1)]
    r.update(m50=float(sem["m50"].dropna().iloc[-1]) if sem["m50"].notna().any() else None, caida=float(sem["caida"].iloc[-1]))
    if seguro.any():
        r.update(dia_h=d.index[fijo], m50_h=float(d["m50"].iloc[fijo]), caida_h=float(d["caida"].iloc[fijo]))
        z = d["m50"][(k > fijo) & (k <= fijo + reglas.RECUP_SESIONES) & ultimas].dropna()
        if len(z):
            r.update(dia_r=z.idxmax(), m50_r=float(z.max()))
    return r


def resumen_amplitud(amp, spy_d):
    """Último dato de amplitud, caída del S&P 500 desde su máximo de 12 meses y lectura de la regla de BTIG (solo informa: los puntos, en senales_amplitud)."""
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
        lect = f"El S&P 500 no ha caído un 10 % desde su máximo de 12 meses: la referencia de suelo de BTIG ({AMPLITUD_SUELO} % o menos) no se aplica."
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
    t = f"{abs(x):,.{dec}f}{suf}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" if round(x, dec) < 0 else "") + t            # el mismo signo menos en toda la web


def e(t):
    return html.escape(str(t))


def fd(t):
    """Fecha con estilo propio (fuente y color distintos del dato)."""
    return f'<span class="fd">{e(t)}</span>'


def con_fechas(t):
    """Escapa un texto y envuelve en estilo de fecha las fechas dd-mm-aaaa, dd-mm y mm-aaaa que contenga."""
    return re.sub(r"(?<![\d,.\-])(\d{2}-\d{2}-\d{4}|\d{2}-\d{4}|\d{2}-\d{2})(?!-?\d|[.,]\d)",
                  lambda mo: f'<span class="fd">{mo.group(1)}</span>', e(t))


def i(k):
    return f' <button class="info" data-k="{html.escape(k)}" title="¿Qué es?">ⓘ</button>' if k in INFO else ""


def info_json(usadas):
    datos = {}
    for k, (tit, cuerpo, fuentes) in ((k_, INFO[k_]) for k_ in sorted(usadas) if k_ in INFO):
        f = ""
        if fuentes:
            f = '<p class="fuentes-info"><b>Fuentes:</b> ' + " · ".join(
                f'<a href="{html.escape(u)}" target="_blank" rel="noopener">{html.escape(n)}</a>' for n, u in fuentes) + "</p>"
        datos[k] = {"t": tit, "h": cuerpo.strip() + f}
    return json.dumps(datos, ensure_ascii=False).replace("</", "<\\/")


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


def subida_inflacion(ipc):
    """(puntos que ha subido la inflación interanual en INFLA_MESES meses, la inflación interanual en %), con el último IPC publicado (24-12-2026). (None, None) si no se puede calcular.
    Un mes que no se publicó (10-2025) se pone a medio camino entre el anterior y el siguiente, como en la comprobación."""
    if ipc is None or not len(ipc.dropna()):
        return None, None
    m = ipc.dropna().resample("MS").last().interpolate(limit_area="inside")
    y = (m / m.shift(12) - 1) * 100
    v = float((y - y.shift(reglas.INFLA_MESES)).iloc[-1])
    return (None, None) if v != v else (v, float(y.iloc[-1]))


def cape_al_viernes(sh, spy, viernes):
    """(CAPE con el precio del viernes, el mes de Shiller del que sale): el de su último mes terminado, por lo que ha cambiado el S&P 500 desde la media de ese mes.
    (None, None) si falta algo o si ese mes tiene más de 3."""
    if sh is None or spy is None:
        return None, None
    c, s = sh.dropna(subset=["CAPE", "ECY", "GS10", "CPI"])["CAPE"], spy.dropna()
    c, s = c[c.index < viernes.replace(day=1)], s[s.index <= viernes]
    if not len(c) or not len(s):
        return None, None
    m = c.index[-1]
    del_mes = s[(s.index.year == m.year) & (s.index.month == m.month)]
    if not len(del_mes) or 12 * (viernes.year - m.year) + viernes.month - m.month > 3:
        return None, None
    return float(c.iloc[-1] * s.iloc[-1] / del_mes.mean()), m


def curva_por_meses(t10y3m, gs10, viernes):
    """La curva de tipos de cada mes (bono a 10 años menos letra a 3 meses, media del mes), con los datos hasta ese viernes. None si falta alguna de las dos series.
    FRED da la letra como rentabilidad equivalente a la de un bono: se pasa a su tipo al descuento, que es el de la serie larga con la que se comprobó la regla."""
    if t10y3m is None or gs10 is None:
        return None
    d = t10y3m.dropna()
    d = d[d.index <= viernes].resample("MS").mean()
    bono = gs10.dropna().reindex(d.index).ffill()
    y = (bono - d) / 100
    return bono - 100 * (360 / 91) * (1 - 1 / (1 + y * 91 / 365))


def _mes_cerrado(v):
    """El último mes que ya había acabado ese viernes."""
    return (v + pd.Timedelta(days=1)).to_period("M").to_timestamp() - pd.DateOffset(months=1)


def curva_minima(t10y3m, gs10, viernes):
    """Lo más baja que ha estado la curva de tipos (media de cada mes terminado) en los últimos CURVA_SEMANAS viernes. None si falta algún mes."""
    c = curva_por_meses(t10y3m, gs10, viernes)
    if c is None:
        return None
    c = c.reindex(pd.date_range(_mes_cerrado(viernes - pd.Timedelta(weeks=reglas.CURVA_SEMANAS - 1)), _mes_cerrado(viernes), freq="MS"))
    return None if c.isna().any() else float(c.min())


def alarmas_por_semana(semanas, sahm, ipc, t10y3m, gs10, margen=0.0):
    """[(¿estaba encendida ese viernes la alarma del paro?, ¿la de la inflación?, ¿la de la curva?)]: True, False o None (no se sabe), con lo que ya se había publicado: el paro de un mes cuenta desde el primer viernes del siguiente; la inflación, desde el viernes
    que cae en su día 10 o después (nunca ha salido antes); la curva de tipos, al acabar el mes. margen: el paro no dice ni sí ni no si está a esa distancia de SAHM o menos."""
    n_, nada = len(semanas), lambda: np.full(len(semanas), np.nan)
    paro, infla, curva = nada(), nada(), nada()
    llega = lambda s, dia: s.set_axis(dia).reindex(semanas, method="ffill").to_numpy(float)
    x = sahm.dropna() if sahm is not None else pd.Series(dtype=float)
    if len(x):
        x = x.sort_index()
        si = (x >= reglas.SAHM).astype(float).where((x - reglas.SAHM).abs() > margen) if margen else (x >= reglas.SAHM).astype(float)
        dia = [reglas.primer_viernes(d.year, d.month) for d in x.index + pd.offsets.MonthBegin(1)]
        paro = llega(si.fillna(2.0), pd.DatetimeIndex(dia))          # 2: no se sabe
    if ipc is not None and len(ipc.dropna()):
        m = ipc.dropna().resample("MS").last()
        y = (m.interpolate(limit_area="inside") / m.interpolate(limit_area="inside").shift(12) - 1) * 100
        sube = y - y.shift(reglas.INFLA_MESES)
        si = ((sube >= reglas.INFLA) & (y > reglas.INFLA_MIN)).astype(float)[sube.notna() & m.notna()]
        if len(si):
            infla = llega(si, si.index + pd.DateOffset(months=1) + pd.Timedelta(days=9))
    c = curva_por_meses(t10y3m, gs10, semanas[-1]) if n_ else None
    if c is not None and len(c):
        for k, v in enumerate(semanas):
            z = c[(c.index >= _mes_cerrado(v - pd.Timedelta(weeks=reglas.CURVA_SEMANAS - 1))) & (c.index <= _mes_cerrado(v))]
            curva[k] = np.nan if len(z) < 12 or z.isna().any() or z.index[0] != _mes_cerrado(v - pd.Timedelta(weeks=reglas.CURVA_SEMANAS - 1)) or z.index[-1] != _mes_cerrado(v) else float(z.min() < 0)
    return [tuple(None if q != q or q == 2 else bool(q) for q in x) for x in zip(paro, infla, curva)]


FASE_SEMANAS = 208           # con menos historia del S&P 500 no se dice en qué fase está


def panel_por_semana(m50, propias, spy_d, semanas):
    """La función «panel» de reglas.fases: la semana i, ¿hay hundimiento y recuperación de después del viernes de la semana m? Solo dice que sí si es seguro: con días sin dato, o con un cálculo propio demasiado cerca del límite,
    dice que no (si no, la fase podría quedarse meses sin saberse) y esa semana queda apuntada en «dudas». None: no se puede mirar, porque falta la amplitud entera o el precio."""
    vistas = {}

    def mira(i, m):
        if (i, m) not in vistas:
            a = senales_amplitud(m50, propias, spy_d, semanas[i], semanas[m]) if m50 is not None else None
            vistas[i, m] = None if a is None else bool(a["hundimiento"] and a["recuperacion"] == reglas.ESCALONES[0][1])
            if a is not None and not vistas[i, m] and a["hundimiento"] is not False and a["techo"]:
                mira.dudas.add((i, m))
        return vistas[i, m]
    mira.dudas = set()
    return mira


def fase_del_sp(semanal_, alarmas, panel=None):
    """La fase de hoy (reglas.FASES) y sus cifras: {fase, desde, maximo, record, caida, minimo, subida, tope, confirma, duda}, con las fechas de los cierres semanales. La fase es None si no se puede saber; todo, None si falta el precio.
    maximo: el cierre más alto que cuenta (con tendencia bajista o suelo, el de antes de la caída); record: ¿es también el más alto de siempre?, porque las reglas lo cuentan desde el último suelo; caida: cuánto está por debajo, en %; minimo: el más bajo de la caída, si la hay; subida: cuánto ha subido desde él, en %.
    Con suelo, tope: lo más que ha subido desde el mínimo, en %; confirma: cuándo lo confirmó el panel (reglas.confirma_panel); False, todavía no; None, no se sabe. duda, con tendencia bajista o
    suelo: ¿hay alguna semana en que el panel podría haberlo confirmado y no es seguro?"""
    x = None if semanal_ is None else semanal_.dropna()
    if x is None or len(x) < FASE_SEMANAS:
        return None
    ult = reglas.fases(x, alarmas, panel)[-1]
    r = {"fase": reglas._unico(e_[0] for e_ in ult), **dict.fromkeys(("desde", "maximo", "record", "caida", "minimo", "subida", "tope", "confirma", "duda"))}
    if r["fase"]:                                                   # si se siguen varios caminos, solo lo que sale igual en todos
        k, alto, bajo = zip(*((e_[1], e_[4] if e_[0] in ("bajista", *reglas.EN_SUELO) else e_[2], e_[3]) for e_ in ult))
        dia = lambda y: None if reglas._unico(y) is None else x.index[y[0]]
        cambia = lambda y: reglas._unico(None if q is None else float(100 * (x.iloc[-1] / x.iloc[q] - 1)) for q in y)
        r.update(desde=dia(k), maximo=dia(alto), caida=cambia(alto), minimo=dia(bajo), subida=cambia(bajo))
        if r["maximo"] is not None:
            r["record"] = float(x.iloc[alto[0]]) >= float(x.iloc[:alto[0] + 1].max())
        if r["fase"] in ("bajista", *reglas.EN_SUELO) and r["minimo"] is not None:
            r["duda"] = any(m == bajo[0] for _, m in getattr(panel, "dudas", ()))
        if r["fase"] in reglas.EN_SUELO and r["minimo"] is not None:
            p = [float(q) for q in x]
            r["tope"] = 100 * (max(p[bajo[0]:]) / p[bajo[0]] - 1)
            sale = [(i, reglas.confirma_panel(p, i, bajo[0], alarmas, panel)) for i in range(bajo[0] + 1, len(p))]
            si, no_se = next((i for i, q in sale if q), None), next((i for i, q in sale if q is None), None)
            r["confirma"] = None if no_se is not None and (si is None or no_se < si) else False if si is None else x.index[si]
    return r


def balance_fed(walcl):
    """Cuánto ha crecido el balance de la Fed en FED_SEMANAS semanas, en %, con el último dato (de esta semana o de la anterior). None si falta."""
    b = semanal(walcl.dropna()) if walcl is not None else None
    if b is None or not len(b) or (ULTIMO_VIERNES - b.index[-1]).days > 7:
        return None
    antes = b.index[-1] - pd.Timedelta(weeks=reglas.FED_SEMANAS)
    return float(100 * (b.iloc[-1] / b[antes] - 1)) if antes in b.index else None


def curva_del_archivo(sid="T10Y3M"):
    """La curva de tipos del archivo propio, si FRED no responde: vale si llega hasta el final del último mes terminado, que es lo que miran las reglas."""
    v = archivo.leer(sid)
    s = None if v is None else v.iloc[:, 0].dropna()
    if s is None or not len(s) or s.index[-1] < (ULTIMO_VIERNES + pd.Timedelta(days=1)).replace(day=1) - pd.Timedelta(days=4):
        raise RuntimeError("el archivo propio no llega al último mes terminado")
    return s.rename(sid)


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
    "T10Y3M": (curva_del_archivo, "archivo propio de la web, con lo que publicó FRED hasta el último día guardado", None),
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
#    porque Shiller tarda unos 3 meses en tener los beneficios. Con más de 12 meses, o si el ECY cae más cerca de un umbral (1,5, 2,5 o 5) que
#    ese error, no se da: la web dice «NO SE PUEDE DECIDIR HOY».
URL_SHILLER_GITHUB = "https://raw.githubusercontent.com/datasets/s-and-p-500/main/data/data.csv"
ECY_ERROR_MES, ECY_MAX_MESES, ECY_UMBRALES = 0.04, 12, (reglas.ECY_MUY_CARA, reglas.ECY_BARATA, reglas.ECY_MUY_BARATA)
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
    out.attrs["margen"] = margen                                          # el CAPE al precio del viernes tampoco se usa si cae más cerca de un umbral que ese error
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


# ---------------- Amplitud del S&P 500 (17-12-2026; desde el 24-12-2026, la media de 50 puntúa: senales_amplitud) ----------------
# % de valores del S&P 500 que cierran sobre su media de 50 y de 200 sesiones (índices $S5FI y $S5TH de Barchart).
# Fuente: EODData, página gratuita con los cierres de los últimos 10 días (2 peticiones al día). El histórico propio
# (datos/amplitud.csv) empieza el 04-12-2026; el de las pruebas (pruebas/amplitud_1996.csv), en 1996: github.com/RThong/market-breadth-data, CC BY 4.0. Segunda fuente: cálculo propio con los cierres de Yahoo Finance de
# los valores de datos/sp500_lista.csv (26 peticiones, solo si EODData falla; comprobado el 17-12-2026: diferencia de 0,0–1,3 puntos).
AMPLITUD_SIM = (("S5FI", "m50"), ("S5TH", "m200"))
AMPLITUD_URL = "https://www.eoddata.com/stockquote/INDEX/{}.htm"
AMPLITUD_BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pruebas", "amplitud_1996.csv")
AMPLITUD_MARGEN = 1.5    # máxima diferencia medida (12-2026: 1,3) entre el cálculo propio y el índice oficial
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


def _cierres_eoddata(sim):
    """Los cierres de los 10 últimos días de un índice en su página gratuita."""
    t = get(AMPLITUD_URL.format(sim), intentos=2).text
    plano = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", t))
    filas = re.findall(r"(\d{2} [A-Z][a-z]{2} \d{2})[ |]+([\d.,]+)[ |]+([\d.,]+)[ |]+([\d.,]+)[ |]+([\d.,]+)[ |]+", plano)
    if len(filas) < 5:
        raise RuntimeError(f"{sim}: tabla de cierres no encontrada")
    return pd.Series({pd.to_datetime(f, format="%d %b %y"): float(c.replace(",", "")) for f, _, _, _, c in filas})


def amplitud_eoddata(ult_sesion=None):
    cols = {}
    for sim, col in AMPLITUD_SIM:
        cols[col] = _cierres_eoddata(sim)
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


# ---------------- Señal de Zweig (28-12-2026; solo consulta: no decide nada) ----------------
# Acciones de la Bolsa de Nueva York que suben y que bajan ($ADVN y $DECN), de la página gratuita de EODData: los 10 últimos días, 2 peticiones al día. Histórico propio, solo el porcentaje: datos/zweig.csv.
ZWEIG_BAJO, ZWEIG_ALTO, ZWEIG_PLAZO = 40, 61.5, 10          # % de la media, y sesiones que tiene para pasar de uno a otro
ZWEIG_VALE = 63                                             # sesiones que se enseña después de saltar: 3 meses
ZWEIG_SEMILLA = (pd.Timestamp("2026-12-11"), 44.4)          # la media publicada ese día, para no esperar a tener ZWEIG_ARRANQUE sesiones
ZWEIG_ARRANQUE = 30                                         # si se pierde algún día, sesiones seguidas que hacen falta para volver a fiarse de la media


def zweig_eoddata(ult_sesion=None):
    cols = {sim: _cierres_eoddata(sim) for sim in ("ADVN", "DECN")}
    df = pd.DataFrame(cols).dropna().sort_index()
    total = df["ADVN"] + df["DECN"]
    if ((total < 1000) | (total > 6000)).any():
        raise RuntimeError("número de acciones imposible")
    return _amplitud_valida(pd.DataFrame({"suben": (100 * df["ADVN"] / total).round(2)}), ult_sesion)


def actualizar_zweig(ult_sesion):
    nuevas = seguro("Señal de Zweig (EODData)", zweig_eoddata, ult_sesion)
    hist = leer_hist("zweig.csv")
    if nuevas is not None and len(nuevas):
        hist = pd.concat([hist[~hist.index.isin(nuevas.index)], nuevas]) if len(hist) else nuevas
        guardar_hist("zweig.csv", hist)
    return hist["suben"].sort_index() if len(hist) else None


def senal_zweig(suben, sesiones, semilla=ZWEIG_SEMILLA):
    """La señal al cierre de la última sesión. suben: % de acciones que suben, por día; sesiones: los días de bolsa. None: no se puede saber (falta algún día reciente).
    fecha y media, las de hoy (media None si falta algún día, pero ya había saltado); salto: el día en que saltó, si fue en las últimas ZWEIG_VALE sesiones; quedan: sesiones que le quedan para saltar, si el plazo está abierto."""
    if suben is None or not len(suben):
        return None
    suben = suben.dropna()
    dias = [d for d in sesiones if d >= suben.index[0]]
    media, van, primeros, abre, salto = None, 0, [], None, None
    for k, d in enumerate(dias):
        x = suben.get(d)
        if x is None:                                       # falta un día: la media vuelve a empezar
            media, van, primeros, abre = None, 0, [], None
            continue
        van += 1
        if media is not None:
            media += (x - media) * 2 / 11
        else:
            primeros.append(x)
            media = sum(primeros) / 10 if len(primeros) == 10 else None
        if d == semilla[0]:
            media, van = semilla[1], ZWEIG_ARRANQUE
        if media is None or van < ZWEIG_ARRANQUE:
            continue
        if media < ZWEIG_BAJO:
            abre = k
        elif media > ZWEIG_ALTO and abre is not None and k - abre <= ZWEIG_PLAZO:
            salto, abre = k, None
    fin = len(dias) - 1
    salto = dias[salto] if salto is not None and fin - salto <= ZWEIG_VALE else None
    if media is None or van < ZWEIG_ARRANQUE:               # hoy no se sabe la media; pero lo que ya saltó, saltó
        return {"fecha": dias[-1], "media": None, "salto": salto, "quedan": None} if salto is not None else None
    return {"fecha": dias[-1], "media": media, "salto": salto,
            "quedan": ZWEIG_PLAZO - (fin - abre) if abre is not None and fin - abre < ZWEIG_PLAZO else None}


def texto_zweig(z):
    """(¿ha saltado?, la cifra, qué falta para que salte). La primera, None si no se sabe."""
    if z is None:
        return None, "sin dato", ""
    if z["salto"] is not None:
        return True, f"saltó el {z['salto']:%d-%m-%Y}", ""
    media = fmt(z["media"], 1, " %")
    if z["quedan"] is not None:
        return False, media, f"plazo abierto: {z['quedan']} {'sesión' if z['quedan'] == 1 else 'sesiones'} para pasar del 61,5 %"
    return False, media, "sin plazo abierto (antes tiene que bajar del 40 %)"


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
DXY_COLCHON = reglas.DOLAR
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


def texto_mundial(cm, em):
    """«Mundo, solo consulta: ECY … (CAPE …, percentil … desde 1980 …)», siempre con su contexto."""
    if cm is None:
        return "mundo: sin dato (falta el CAPE mundial de Siblis Research)"
    sobre = (cm["cape"] / cm["mediana"] - 1) * 100
    t = (f"mundo, solo consulta: ECY {fmt(em['ecy'], 2, ' %') if em is not None else 'sin dato'} (CAPE mundial {fmt(cm['cape'], 1)}, percentil {fmt(cm['percentil'], 0)} desde 1980, "
         f"{fmt(abs(sobre), 0)} % {'por encima' if sobre >= 0 else 'por debajo'} de su mediana")
    if em is not None and em.get("pct_sp_1980") is not None:
        t += f"; en esa misma ventana, el del S&P 500 está en el percentil {fmt(em['pct_sp_1980'], 0)}"
    return t + f"; dato de {cm['fecha']:%m-%Y}, Siblis Research)"


# ===== FONDOS DE LA VISTA EN BASE 100 (FONDOS_B100). Fuente: Yahoo Finance (el mismo servidor que el respaldo de precios). Comprobación: la ficha del
# fondo por su ISIN publica el último valor liquidativo con su fecha; si ese día está en Yahoo, tienen que coincidir (0,5 %). Segunda fuente: si Yahoo
# falla, el valor de la ficha se añade al histórico propio (datos/), siempre que no tenga más de 10 días.
FONDO_INFO = {k: {} for k in FONDOS_B100}


def correlaciones(precios, periodos=None, propias=None):
    """{periodo: {"n": {motor: semanas con dato}, "m": {motor: {otro: correlación}}}} entre las variaciones de cada semana cerrada (sin redondear antes).
    propias, {fondo: (motor, su serie sin unir)}: con el motor que le presta la historia, un fondo solo se compara desde que tiene datos propios."""
    d = pd.DataFrame(precios).pct_change(fill_method=None)
    out = {}
    for k, n in (periodos or {str(n): n for n in B100_PERIODOS}).items():
        x = d.iloc[-n:]
        c = x.corr(min_periods=CORREL_MIN)
        for a, (b, s) in (propias or {}).items():
            if a in x and b in x:
                c.loc[a, b] = c.loc[b, a] = s.pct_change(fill_method=None).reindex(x.index).corr(x[b], min_periods=CORREL_MIN)
        out[k] = {"n": {t: int(x[t].notna().sum()) for t in x}, "m": {a: {b: round(float(c.loc[a, b]), 2) + 0.0 for b in list(x)[j + 1:] if pd.notna(c.loc[a, b])} for j, a in enumerate(x)}}      # cada pareja, una vez
    return out


def _yahoo_todo(desde):
    """Historia completa de Yahoo Finance día a día. Con range=max da un dato por semana o por mes aunque se pidan días (21 y 22-12-2026:
    248 datos de un fondo en casi 5 años, y la serie se rechazaba); con las fechas de inicio y fin, no."""
    return {"period1": int(pd.Timestamp(desde).timestamp()), "period2": int((HOY_NY + pd.Timedelta(days=2)).timestamp()), "interval": "1d"}


def _sin_picos(s):
    """Quita el dato suelto que se aparta más de un 5 % del anterior y del siguiente cuando estos dos casi no difieren (error de la fuente)."""
    a, b = s.shift(1), s.shift(-1)
    return s[~(((s / a - 1).abs() > 0.05) & ((s / b - 1).abs() > 0.05) & ((a / b - 1).abs() < 0.03))]


def _fondo_yahoo(F, todo):
    """(valores liquidativos, ¿el nombre que da Yahoo es el del fondo?)"""
    r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{F['yahoo']}", params=_yahoo_todo(F["desde"]) if todo else {"range": "3mo", "interval": "1d"},
            intentos=2, cabeceras={"User-Agent": "Mozilla/5.0"}, timeout=(10, 60))
    res = r.json()["chart"]["result"][0]
    meta = res.get("meta") or {}
    nombre = " ".join(str(meta.get(k) or "") for k in ("longName", "shortName")).upper()
    if meta.get("currency") != F.get("divisa", "EUR") or not all(x in nombre for x in F["titulo"]):
        raise RuntimeError(f"no es el fondo esperado ({nombre[:60]}, {meta.get('currency')})")
    idx = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("Europe/Madrid").tz_localize(None).normalize()
    s = pd.Series(res["indicators"]["quote"][0]["close"], index=idx, dtype=float).dropna()
    s = s[~s.index.duplicated(keep="last")]
    return _sin_picos(s[(s > 0) & (s.index <= HOY)].sort_index())


def leer_ficha(pagina, isin):
    """(fecha, valor liquidativo) de la ficha de un fondo: quefondos («Valor liquidativo: 14,12 EUR … Fecha: 21/12/2026») o IronIA («Valor liquidativo 159,77 € 22/12/2026»)."""
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)\b.*?</\1>", " ", pagina, flags=re.S))))
    if isin not in t:
        raise RuntimeError("no es la ficha del fondo esperado")
    m = (re.search(r"Valor liquidativo:\s*([\d.]+,\d+)\s*EUR.{0,200}?Fecha:\s*(\d{2}/\d{2}/\d{4})", t)
         or re.search(r"Valor liquidativo:?\s*([\d.]+,\d+)\s*€\s*(\d{1,2}/\d{1,2}/\d{4})", t))
    if not m:
        raise RuntimeError("formato no reconocido (valor liquidativo)")
    return pd.Timestamp(dt.datetime.strptime(m.group(2), "%d/%m/%Y")), float(m.group(1).replace(".", "").replace(",", "."))


def revisar_fondo(F, s, minimo):
    """Para (error) si la serie es corta, vieja o tiene una variación imposible."""
    if len(s) < minimo:
        raise RuntimeError(f"pocos datos ({len(s)} días)")
    if (HOY - s.index[-1]).days > 10:
        raise RuntimeError(f"su último dato es del {s.index[-1]:%d-%m-%Y}: desfasado")
    salto = s.pct_change().abs()
    if float(salto.max()) > F.get("salto", FONDO_SALTO):
        raise RuntimeError(f"variación imposible el {salto.idxmax():%d-%m-%Y} ({float(salto.max()) * 100:.0f} % en un día)")


def _yahoo_dividendos(ticker, desde):
    """Un cotizado de EE. UU. en dólares, día a día y con dividendos: solo para comprobar otro."""
    r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}", params=_yahoo_todo(desde), intentos=2, cabeceras={"User-Agent": "Mozilla/5.0"}, timeout=(10, 60))
    res = r.json()["chart"]["result"][0]
    if (res.get("meta") or {}).get("symbol") != ticker or res["meta"].get("currency") != "USD":
        raise RuntimeError("no es el cotizado esperado")
    idx = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None).normalize()
    s = pd.Series(res["indicators"]["adjclose"][0]["adjclose"], index=idx, dtype=float).dropna()
    return s[(s > 0) & ~s.index.duplicated(keep="last")].sort_index()


def contrasta(clave, s, motor):
    """Un cotizado frente al que mide lo mismo, por semanas: error si en 52 semanas no han ganado casi lo mismo. Los dos en dólares; con el dólar cubierto, él en euros."""
    F = FONDOS_B100[clave]
    q = pd.concat([s, motor], axis=1, sort=True).dropna() if s is not None and motor is not None else []
    if len(q) < 53:
        FONDO_INFO[clave]["comprobado"] = f"sin comprobar hoy con {F['contraste']}"
        return
    a, b = (float(q.iloc[-1, j] / q.iloc[-53, j] - 1) * 100 for j in (0, 1))
    if abs(a - b) > F.get("margen", FONDO_CONTRASTE):
        raise RuntimeError(f"no cuadra con {F['contraste']}: en 52 semanas, {_con_signo(a)} frente a {_con_signo(b)}")
    FONDO_INFO[clave]["comprobado"] = f"cuadra con {F['contraste']}: en 52 semanas, {_con_signo(a)} frente a {_con_signo(b)}"


def descargar_fondo(clave):
    F, info = FONDOS_B100[clave], FONDO_INFO[clave]
    if "contraste" in F:                              # cotizado: la serie entera cada día, sin guardarla
        if PRUEBA_SIN and f"{F['corto']}_yahoo" in PRUEBA_SIN:
            raise RuntimeError("PRUEBA: fuente anulada a propósito")
        s = _fondo_yahoo(F, True)
        revisar_fondo(F, s, F.get("min", FONDO_MIN_DIAS))
        info.update(fuente=f"Yahoo Finance ({F['yahoo']})", fallo="", comprobado=f"sin comprobar hoy con {F['contraste']}")
        if F.get("cubierto"):                         # con lo que se comprueba no es un motor: se pide aquí. Si falla, se dice que hoy no se ha comprobado
            try:
                info["patron"] = _yahoo_dividendos(F["contraste"], F["desde"])
            except Exception as ex:  # noqa
                print(f"   {F['contraste']}, para comprobar {clave}: {str(ex)[:100]}", flush=True)
        return s
    h = leer_hist(F["archivo"])
    viejo = h["vl"].dropna() if "vl" in h else pd.Series(dtype=float)
    f_viejo = h["fuente"].reindex(viejo.index) if "fuente" in h else pd.Series("", index=viejo.index)
    completo = len(viejo) >= FONDO_MIN_DIAS and (HOY - viejo.index[-1]).days < 60        # solo se guarda tras una descarga completa
    ficha = None
    try:
        if PRUEBA_SIN and f"{F['corto']}_ficha" in PRUEBA_SIN:
            raise RuntimeError("PRUEBA: fuente anulada a propósito")
        ficha = leer_ficha(get(F["ficha"], cabeceras={"User-Agent": "Mozilla/5.0"}).text, F["isin"])
    except Exception as ex:  # noqa
        info["aviso_ficha"] = str(ex)[:90]
    fallo = ""
    try:
        if PRUEBA_SIN and f"{F['corto']}_yahoo" in PRUEBA_SIN:
            raise RuntimeError("PRUEBA: fuente anulada a propósito")
        nuevo = _fondo_yahoo(F, not completo)
        revisar_fondo(F, nuevo, 5 if completo else FONDO_MIN_DIAS)
        com = viejo.index.intersection(nuevo.index)
        if len(com) >= 3 and float((nuevo[com] / viejo[com] - 1).abs().max()) > 0.01:
            raise RuntimeError("no cuadra con el histórico guardado (más del 1 % de diferencia)")
        cuadra = ficha is not None and ficha[0] in nuevo.index
        if cuadra and abs(nuevo[ficha[0]] / ficha[1] - 1) > 0.005:
            raise RuntimeError(f"no cuadra con {F['web']} el {ficha[0]:%d-%m-%Y} ({nuevo[ficha[0]]:.4f} frente a {ficha[1]:.4f})")
        fuente, corto = f"Yahoo Finance ({F['yahoo']})", "Yahoo"
        info["comprobado"] = f"coincide con {F['web']} el {ficha[0]:%d-%m-%Y}" if cuadra else f"sin comprobar hoy con {F['web']}"
    except Exception as ex:  # noqa
        fallo = str(ex)[:160]
        if ficha is None or not completo or (HOY - ficha[0]).days > 10:
            raise RuntimeError(f"Yahoo: {fallo}; {F['web']}: {info.get('aviso_ficha', 'sin dato al día o sin histórico')}")
        if abs(ficha[1] / float(viejo.iloc[-1]) - 1) > 0.15:
            raise RuntimeError(f"Yahoo: {fallo}; {F['web']}: {ficha[1]:.4f} no cuadra con el último guardado ({float(viejo.iloc[-1]):.4f})")
        nuevo = pd.Series([ficha[1]], index=[ficha[0]])
        fuente, corto = f"{F['web']}, último valor liquidativo", F["web"]
        AVISOS.append((nombre_fondo(clave), f"no se pudo descargar de Yahoo ({fallo[:90]}); se usa la segunda fuente: "
                       f"{F['web']}, valor del {ficha[0]:%d-%m-%Y}", "segunda"))
    s = pd.concat([viejo[~viejo.index.isin(nuevo.index)], nuevo]).sort_index()
    f_ = pd.concat([f_viejo[~f_viejo.index.isin(nuevo.index)], pd.Series(corto, index=nuevo.index)]).sort_index()
    if not PRUEBA_SIN:
        guardar_hist(F["archivo"], pd.DataFrame({"vl": s.round(6), "fuente": f_}))
    info.update(fuente=fuente, fallo=fallo)
    return s


def nombre_fondo(clave):
    F = FONDOS_B100[clave]
    return f"{F['nombre']} ({F['clase'] + ', precio' if 'clase' in F else 'valor liquidativo'})"


def dato_fondo(F, mon):
    """Qué es la serie de un fondo en esa moneda: «valor liquidativo en euros pasado a dólares»."""
    suya, otra = ("dólares", "euros") if F.get("divisa") == "USD" else ("euros", "dólares")
    return f"{'precio' if 'clase' in F else 'valor liquidativo'} en {suya}" + ("" if (mon == "eur") == (suya == "euros") else f" pasado a {otra}")


def fondo_en(clave, s, fx, mon):
    """La serie de un fondo en dólares o en euros, con el cambio del BCE de ese día (o el último publicado)."""
    en_usd = FONDOS_B100[clave].get("divisa") == "USD"
    if en_usd == (mon == "usd"):
        return s
    return en_dolares(s, 1 / fx if en_usd else fx)


def une_antes(clave, w, motor):
    """Un fondo reciente, por semanas, con la historia anterior del motor de su misma estrategia («antes»), los dos en la misma moneda (27-12-2026).
    Se encadena en la primera semana del fondo: de ahí en adelante, solo sus datos."""
    if w is None or motor is None or "antes" not in FONDOS_B100[clave]:
        return w
    j, m = w.first_valid_index(), motor.reindex(w.index)
    if j is None or pd.isna(m[j]) or not m[m.index < j].notna().any():
        return w
    FONDO_INFO[clave]["antes"] = True
    return w.where(w.index >= j, m * (w[j] / m[j]))


def texto_antes(clave, propio, mon):
    """«antes del 28-04-2025, DBMF pasado a euros», si hoy se ha podido unir."""
    if not FONDO_INFO[clave].get("antes") or propio is None:
        return ""
    return f"antes del {propio.index[0]:%d-%m-%Y}, {FONDOS_B100[clave]['antes']}" + (" pasado a euros" if mon == "eur" else "")


def en_dolares(vl, fx):
    """Valor liquidativo en euros pasado a dólares con el cambio del BCE de ese día (o el último publicado)."""
    return (vl * fx.reindex(fx.index.union(vl.index)).ffill().reindex(vl.index)).dropna()


def semanas_fondo(s, idx, con_prov):
    """Un fondo en las semanas de la gráfica: cierres de viernes y, si la semana en curso está, su último valor."""
    w = semanal(s)
    if w is None or not len(w):
        return None
    w = w.reindex(idx)
    if con_prov and s.index[-1] > ULTIMO_VIERNES:
        w.iloc[-1] = float(s.iloc[-1])
    return w if w.notna().any() else None


def base100(s):
    """(serie con su primer dato = 100, como lista para la página)"""
    v = s.dropna()
    return [None if pd.isna(a) else float(a) for a in (s / v.iloc[0] * 100).round(2).values]


def larga_b100(idx, series):
    """Vista «desde que hay datos»: un punto cada B100_LARGO_PASO semanas contando desde la última, más la primera semana de cada serie, para que cada
    una empiece de verdad en su primer dato. Con 5 cifras significativas."""
    puntos = set(range(len(idx) - 1, -1, -B100_LARGO_PASO)) | {0}
    for s in series.values():
        puntos.add(int(s.notna().values.argmax()))
    puntos = sorted(puntos)
    return puntos, {t: [None if pd.isna(a) else float(f"{a / s.dropna().iloc[0] * 100:.5g}") for a in s.iloc[puntos].values] for t, s in series.items()}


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

def sg_mm(x):
    """Miles de millones de $ con signo."""
    return ("+" if x >= 0 else "−") + fmt(abs(x), 0) + " mil M$"


def variable_macro(nombre, s, frecuencia, periodos, modo="dif"):
    """s: serie ya en su frecuencia (semanal o mensual)."""
    s = s.dropna()
    if len(s) < periodos + 10:
        return None
    sg = s.resample("MS").last() if frecuencia == "m" else s     # mensual: comparar por fechas (un mes sin dato no desplaza el cambio)
    imp = (sg / sg.shift(periodos) - 1) * 100 if modo == "pct" else sg - sg.shift(periodos)
    return {"nombre": nombre, "valor": s.iloc[-1], "fecha": s.index[-1], "nivel": pct(s), "impulso": imp.dropna().iloc[-1], "frecuencia": frecuencia,
            "modo": modo, "periodos": periodos, "desde": s.index[0].year}


V_MEMORIA = 13


def puerta_comun(baa_w, ratio_vix_w):
    """Crédito girando a la baja desde un pico y VIX de vuelta en contango (se mantienen 13 semanas)."""
    res = {"credito": None, "vix": None, "ratio_vix": None}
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


def puerta_indice(px_w):
    """Precio cerca de su media de 200 semanas (se mantiene 13 semanas) y distancia a ella."""
    res = {"ma200": None, "dist": None}
    if px_w is not None and len(px_w) > 210:
        ma = px_w.rolling(200).mean()
        res["ma200"] = bool((px_w <= 1.05 * ma).iloc[-V_MEMORIA:].any())
        res["dist"] = (px_w.iloc[-1] / ma.iloc[-1] - 1) * 100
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


def texto_blackout(bk):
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
    return f"Hoy ({hoy_:%d-%m-%Y}) está en blackout el {fmt(bk['hoy_pct'], 0, ' %')} del S&P 500 por capitalización; {periodo}. Estimado con {bk['empresas']} de {bk['en_lista']} empresas."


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
        ev.append((dt.date.fromisoformat(f), "IPC de EE. UU. (alarma de la inflación)", "Datos"))
    for f in PARO_EEUU:
        ev.append((dt.date.fromisoformat(f), "Informe de empleo de EE. UU. (alarma del paro)", "Datos"))
    # Lo que toca en la estrategia (petición del autor, 27-12-2026)
    with parte("Revisiones y aportaciones en el calendario"):
        for v in (reglas.primer_viernes(hoy.year + (hoy.month + k - 1) // 12, (hoy.month + k - 1) % 12 + 1) for k in range(dias // 28 + 2)):
            festivo = reglas.con_festivo(v)[10:]
            ev.append((v.date(), "Revisión del mes: con el cierre de ese día sale la orden, si la hay" if not festivo else f"Revisión del mes{festivo}", "Estrategia"))
            if v.month in reglas.MESES:
                ev.append((v.date(), f"Aportación de {reglas._MES[v.month]} a la ADAPTATIVA: la orden dirá si va a la indexación o a ANTIFRÁGIL", "Estrategia"))
                ev.append((v.date(), "Aportación a la PERMANENTE: al producto que menos haya rendido en los últimos 12 meses", "Estrategia"))
    # Blackout de recompras estimado empresa por empresa (recompras.py, petición del autor, 13-12-2026)
    bk = None
    with parte("Blackout de recompras en el calendario"):
        bk = seguro("Blackout de recompras (Nasdaq)", recompras.calcular, hoy, AVISOS)
        for d, sentido in (bk["cruces"] if bk else ()):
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
    with parte("Archivo .nojekyll"):
        if os.path.exists(os.path.join(CARPETA_WEB, ".nojekyll")):      # con él, docs/_config.yml no funcionaría y los .txt y .json saldrían en buscadores
            os.remove(os.path.join(CARPETA_WEB, ".nojekyll"))

    # --- Descargas
    precios = {}
    # Orden por importancia: la referencia y los índices de las condiciones primero
    primero = [REFERENCIA, "SPY", "RSP", "QQQ", "VGK", "ACWI"]
    orden = primero + [t for t in [m for m, _ in MOTORES] + OTROS_TIINGO if t not in primero]
    copia = intento("Copia de los precios", copia_precios_leer, defecto={})
    TIINGO_MOTIVO = []   # primer motivo del fallo de Tiingo, para explicarlo igual en todos los precios
    disponibles = TIINGO_LIMITE_HORA - intento("Registro de uso de Tiingo", tiingo_usadas_ultima_hora, defecto=TIINGO_LIMITE_HORA) - 1   # 1 de margen; si no se sabe, no se pide nada
    FUENTE_P = {}        # ticker -> de dónde ha salido hoy su precio (para no atribuirlo a otra fuente)
    PEND_COPIA = []      # precios que solo tienen copia guardada: se usan solo si no se han quedado atrás
    for t in orden:
        with parte(f"Precio de {t}"):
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
        with parte(f"Copia del precio de {t}"):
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
    with parte("Copia de los precios"):
        copia_precios_guardar({t: v for t, v in copia.items() if t in orden})
    fr = {}
    for sid in FRED_SERIES:
        with parte(f"{FRED_SERIES[sid]}"):
            s = seguro(FRED_SERIES[sid], fred, sid)
            if s is not None:
                fr[sid] = s = al_archivo(sid, FRED_SERIES[sid], s)
                registrar(FRED_SERIES[sid], s)
    FR_HOY.update(fr)
    # Lo que decide se descarga PRIMERO (22-12-2026): los flujos de la Fed (10 puntos) iban los últimos y se quedaban sin tiempo los días en
    # que otra fuente tardaba mucho (16 y 21-12-2026: BCE y Nasdaq, unos 5 minutos cada una).
    z1_hoy = dict.fromkeys(("BOGZ1FA653064100Q", "BOGZ1FA563064100Q", "BOGZ1LM653064100Q", "BOGZ1LM563064100Q"))
    for k in ("BOGZ1FA653064100Q", "BOGZ1FA563064100Q", "BOGZ1LM653064100Q", "BOGZ1LM563064100Q"):
        with parte(f"Fed Z.1 {k}"):
            z1_hoy[k] = seguro(f"Fed Z.1 {k}", fred, k)
            if z1_hoy[k] is not None:
                z1_hoy[k] = al_archivo(k, f"Fed Z.1 {k}", z1_hoy[k])
    cb = {}
    for n in CBOE_INDICES:
        with parte(f"Cboe {n}"):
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
    sh = None
    with parte("CAPE / ECY (Shiller)"):
        sh = seguro("CAPE / ECY (Shiller)", shiller)
        if sh is not None:
            if "CAPE / ECY (Shiller)" not in SEGUNDAS_USADAS and not PRUEBA_SIN:      # base del cálculo propio si Shiller dejara de publicar
                try:
                    archivo.guardar("shiller", sh)
                except Exception as ex:  # noqa
                    AVISOS.append(("Archivo propio del ECY", f"no se pudo guardar ({str(ex)[:60]})", "NO SE PUDO GUARDAR"))
            registrar("CAPE / ECY (Shiller)", sh["CAPE"].dropna())
    dxy = dxy_r = None
    with parte("DXY (índice del dólar)"):
        dxy = seguro("DXY (índice del dólar)", descargar_dxy)
        dxy_r = dxy_regla(dxy)
    pc = None
    with parte("Ratio put/call (Cboe)"):
        pc = seguro("Ratio put/call (Cboe)", actualizar_putcall)
        if pc is not None:
            registrar("Ratio put/call (Cboe)", pc)
    amp = None
    with parte("Amplitud del S&P 500"):
        _spy_d = BRUTO.get("SPY")
        if _spy_d is not None and not SESION_CERRADA:
            _spy_d = _spy_d[_spy_d.index < HOY_NY]          # la barra de hoy, con la sesión abierta, no es un cierre
        amp = actualizar_amplitud(_spy_d.dropna().index[-1] if _spy_d is not None and len(_spy_d.dropna()) else None)
        if amp is not None:
            registrar("Amplitud del S&P 500 (EODData)", amp["m50"])
    zw = None
    with parte("Señal de Zweig") as p_:
        _ses = BRUTO.get("SPY")
        _ses = _ses[_ses.index < HOY_NY] if _ses is not None and not SESION_CERRADA else _ses
        _ses = list(_ses.dropna().index) if _ses is not None else []
        zw = senal_zweig(actualizar_zweig(_ses[-1] if _ses else None), _ses) if _ses else None
    if p_.fallo:
        zw = None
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
        with parte(f"Posicionamiento {etq}"):
            s = seguro(f"Posicionamiento {etq}", cot, ds, cod, l, c)
            if s is not None:
                cot_series[etq] = s
    with parte("Fecha del posicionamiento (CFTC)"):
        if cot_series:
            registrar("Posicionamiento (CFTC)", max(cot_series.values(), key=lambda x: x.index[-1]))
    vx = None
    with parte("Futuros del VIX (Cboe)"):
        vx = seguro("Futuros del VIX (Cboe)", actualizar_vx)
        if vx:
            registrar("Futuros del VIX (Cboe)", pd.Series([1.0], index=[max(vx)]))
    curvas_mp = intento("Futuros de materias primas", seguro, "Futuros de materias primas", curvas_materias) or {}
    for cl, c in list(curvas_mp.items()):
        c["res"] = None
        with parte(f"Futuros de {cl}"):
            c["res"] = resumen_curva(c["pts"])
            if c["res"]:
                registrar(f"Futuros {c['nombre']}", pd.Series([1.0], index=[c["fecha"]]))
        if not c["res"]:
            del curvas_mp[cl]
    h_mp = pd.DataFrame()
    if curvas_mp:
        try:
            h_mp = leer_hist("curvas_mp.csv")
            for cl, c in curvas_mp.items():
                h_mp.loc[pd.Timestamp(c["fecha"]), cl] = round(c["res"]["dif"], 3)
            guardar_hist("curvas_mp.csv", h_mp)
        except Exception as ex:  # noqa
            ERRORES.append(("Histórico de curvas de materias primas", str(ex)[:120]))
    move = None
    with parte("MOVE (CNBC)"):
        move = seguro("MOVE (CNBC)", descargar_move)
        if move is not None:
            registrar("Volatilidad de los tipos (MOVE)", move)
    cm = intento("CAPE mundial (Siblis Research)", seguro, "CAPE mundial (Siblis Research)", cape_mundial)      # solo informativo (21-12-2026)
    fondos = {}                      # solo para la vista en base 100
    for k in FONDOS_B100:
        with parte(f"Descarga de {k}"):
            fondos[k] = seguro(nombre_fondo(k), descargar_fondo, k)
    # --- Bloques ampliados (ronda 13) y estado de cada dato
    bloques.iniciar(globals())
    for n, s_ in cb.items():
        with parte(f"Estado de Cboe {n}"):
            bloques.meta_simple(f"CBOE:{n}", "Cboe", s_.index[-1], "D", origen=[f"Cboe {n}"], publicacion=f"Índice {n}",
                                url=f"https://www.cboe.com/us/indices/dashboard/{n.lower()}/")
    with parte("Estado de DXY"):
        if dxy is not None:
            bloques.meta_simple("DXY", DXY_INFO.get("fuente", "CNBC"), dxy.index[-1], "D", publicacion="Índice del dólar (DXY)",
                                url="https://www.cnbc.com/quotes/.DXY", valor_estado="SEGUNDA FUENTE" if DXY_INFO.get("fallos") else "",
                                origen=["DXY (índice del dólar)"])
    for k, s_ in fondos.items():
        with parte(f"Estado de {k}"):
            if s_ is not None:
                bloques.meta_simple(k, FONDO_INFO[k].get("fuente", "Yahoo Finance"), s_.index[-1], "W",
                                    publicacion=f"{FONDOS_B100[k]['nombre']} ({FONDOS_B100[k]['isin']}), {'precio' if 'clase' in FONDOS_B100[k] else 'valor liquidativo'}", url=FONDOS_B100[k]["ficha"],
                                    valor_estado="SEGUNDA FUENTE" if FONDO_INFO[k].get("fallo") else "", origen=[nombre_fondo(k)])["solo_si_falla"] = bool(FONDOS_B100[k].get("aparte"))
    with parte("Estado de CAPE mundial"):
        if cm is not None:
            bloques.meta_simple("SIBLIS:CAPE", "Siblis Research", cm["fecha"], "M", publicacion="CAPE mundial (World CAPE ratio)",
                                url=SIBLIS_CAPE_URL, origen=["CAPE mundial (Siblis Research)"])
    with parte("Estado de MOVE"):
        if move is not None:
            bloques.meta_simple("CNBC:MOVE", "CNBC", move.index[-1], "D", origen=["MOVE (CNBC)"], publicacion="ICE BofA MOVE", url="https://www.cnbc.com/quotes/.MOVE")
    with parte("Estado de Shiller"):
        if sh is not None:
            bloques.meta_simple("SHILLER", "Robert Shiller", sh["CAPE"].dropna().index[-1], "M", origen=["CAPE / ECY (Shiller)"], publicacion="CAPE y ECY",
                                url="https://shillerdata.com/")
    fondos_p = [t for t in precios if t not in MSCI_MOTORES and len(precios[t])]
    with parte("Estado de los precios"):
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
    DB = intento("Datos de apoyo (descargas)", bloques.descargar, fr, defecto={})
    # --- Series semanales (solo semanas cerradas: las reglas usan siempre estas)
    W = {t: intento(f"Precio semanal de {t}", semanal, s) for t, s in precios.items()}
    ref_w = W.get(REFERENCIA)

    # --- Semana en curso (provisional): último cierre disponible, solo para mapas, explicaciones y base 100
    PROV = {}   # ticker -> (fecha real, valor ajustado)
    ult = None
    with parte("Precios de la semana en curso") as p_:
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
    if p_.fallo:
        ult = None
    with parte("Registro de uso de Tiingo"):
        tiingo_guardar_uso()
    # Cierre de hoy del S&P 500 (SPY) si Tiingo aún no ha publicado el dato diario oficial
    with parte("Cierre de hoy del S&P 500"):
        if SESION_CERRADA and ult and "SPY" in ult and "SPY" in BRUTO and "SPY" in precios and len(BRUTO["SPY"]):
            f_s, v_s = ult["SPY"]
            if f_s == HOY_NY and f_s > BRUTO["SPY"].index[-1]:
                r_aj = float(precios["SPY"].iloc[-1] / BRUTO["SPY"].iloc[-1])
                BRUTO["SPY"] = pd.concat([BRUTO["SPY"], pd.Series([v_s], index=[f_s])])
                precios["SPY"] = pd.concat([precios["SPY"], pd.Series([v_s * r_aj], index=[f_s])])
                registrar("Precio SPY", precios["SPY"])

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
    sq, sq_ok, sq_sf = None, False, False
    with parte("Gamma de los creadores de mercado (SqueezeMetrics)"):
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
    ilv, ilv_hist = None, pd.DataFrame()
    with parte("Gamma · segunda opinión (I ♡ VOL)"):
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
    with parte("Estado de SqueezeMetrics"):
        if sq is not None and len(sq):
            bloques.meta_simple("SQUEEZE", "SqueezeMetrics", sq.index[-1], "D", origen=["Gamma de los creadores de mercado (SqueezeMetrics)"], publicacion="Gamma (GEX) y DIX",
                                url="https://squeezemetrics.com/monitor/dix")
    for t in [m for m, _ in MOTORES] + [REFERENCIA]:
        with parte(f"Precio provisional de {t}"):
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
        with parte(f"Precio provisional sin ajustar de {t}"):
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
    ref_p = None
    with parte("Referencia de liquidez, semana en curso"):
        ref_p = extendida(REFERENCIA) if ref_w is not None else None

    # --- Motores (solo para la vista en base 100)
    motores = [{"t": t, "nombre": nombre} for t, nombre in MOTORES if W.get(t) is not None]

    # --- Liquidez en euros (€STR; antes de 10-2019, EONIA), para la tendencia en euros
    eur_d = DB.get("eur") or {}
    caja_eur = None
    with parte("Liquidez en euros") as p_:
        if ref_w is not None and isinstance(eur_d, dict) and "usd" in eur_d:
            tasas = [eur_d[k] for k in ("estr", "eonia", "dfr") if k in eur_d and eur_d[k] is not None]
            if tasas:
                r_ = tasas[0]
                for t_ in tasas[1:]:
                    r_ = r_.combine_first(t_)
                dias = pd.date_range(r_.index[0], HOY, freq="D")
                r_ = r_.reindex(dias).ffill()
                caja_eur = semanal((1 + r_ / 100 / 360).cumprod())
    if p_.fallo:
        caja_eur = None

    # --- Variables
    baa_w = intento("Diferencial Baa semanal", semanal, fr.get("BAA10Y"))
    vix_w = intento("VIX semanal", semanal, cb.get("VIX"))
    vix3_w = intento("VIX a 3 meses semanal", semanal, cb.get("VIX3M"))
    ratio_vix_w = None
    with parte("VIX entre VIX a 3 meses"):
        ratio_vix_w = (vix_w / vix3_w).dropna() if (vix_w is not None and vix3_w is not None) else None

    ecy = cape = fecha_ecy = None
    with parte("Lectura del ECY") as p_:
        if sh is not None:
            ss = sh.dropna(subset=["ECY"])
            if len(ss):
                ecy = float(ss["ECY"].iloc[-1])
                cape = float(ss["CAPE"].iloc[-1])
                fecha_ecy = ss.index[-1]
    if p_.fallo:
        ecy = cape = fecha_ecy = None
    # «(CAPE del mes …, percentil … · CAPE total return …, percentil …)» junto a cada ECY (13-12-2026)
    _cape_p = intento("Percentil del CAPE", dudas.texto_cape, sh, defecto="")
    em = intento("ECY mundial", ecy_mundial, cm, sh)                # solo informativo, acompaña al del S&P 500 (21-12-2026)
    _mundo = intento("Texto del CAPE mundial", texto_mundial, cm, em, defecto="ECY mundial: sin dato hoy (ver el detector de fallos)")
    comun = intento("Señales de crédito y VIX", puerta_comun, baa_w, ratio_vix_w, defecto={"credito": None, "vix": None, "ratio_vix": None})
    pu_ = {"ma200": None, "dist": None}
    with parte("Distancia a la media de 200 semanas"):
        pu_ = puerta_indice(precio("SPY") if W.get("SPY") is not None else None)      # solo el S&P 500 (el único comprobado)
    # Vista en base 100 (cierres semanales normalizados; nunca precios)
    b100 = None
    with parte("Datos de la vista en base 100") as p_:
        if ref_w is not None and motores:
            con_prov = bool(PROV)
            idx = (ref_p if con_prov else ref_w).index[-(B100_SEMANAS + 1):]
            ser, crudo, crudo_e = {}, {}, {}        # crudo: sin redondear, para las correlaciones
            for t in [m["t"] for m in motores] + [REFERENCIA]:
                s = extendida(t) if (t in W and W[t] is not None) else None
                if s is None:
                    continue
                s = s.reindex(idx)
                v = s.dropna()
                if v.empty:
                    continue
                crudo[t] = s
                s = (s / v.iloc[0] * 100).round(2)
                ser[t] = [None if pd.isna(a) else float(a) for a in s.values]
            fechas_b = [f"{d:%Y-%m-%d}" for d in idx]
            if con_prov:
                fechas_b[-1] = f"{PROV[REFERENCIA][0]:%Y-%m-%d}"
            # Fondos (FONDOS_B100): valor liquidativo en euros pasado a dólares con el cambio del BCE (como los motores, en dólares)
            fx_d = eur_d.get("usd") if isinstance(eur_d, dict) else None
            propias = {"usd": {}, "eur": {}}        # los fondos sin unir a la historia de otro
            solo = lambda q: {k: (FONDOS_B100[k]["antes"], s_) for k, s_ in q.items() if "antes" in FONDOS_B100[k] and s_ is not None}
            for k, s_ in fondos.items():
                with parte(f"{k} en la base 100"):
                    if s_ is not None and fx_d is not None and len(s_) and len(fx_d):
                        en_usd = fondo_en(k, s_, fx_d, "usd")
                        if "contraste" in FONDOS_B100[k]:
                            try:
                                if FONDOS_B100[k].get("cubierto"):
                                    contrasta(k, semanal(s_), semanal(FONDO_INFO[k].get("patron")))
                                else:
                                    contrasta(k, semanal(en_usd), W.get(FONDOS_B100[k]["contraste"]))
                            except RuntimeError as ex:      # no es de fiar: hoy no sale, tampoco en la tendencia por motor
                                ERRORES.append((nombre_fondo(k), str(ex)[:120]))
                                fondos[k] = None
                                continue
                        w_ = semanas_fondo(en_usd, idx, con_prov)
                        if w_ is not None:
                            propias["usd"][k] = w_
                            w_ = une_antes(k, w_, crudo.get(FONDOS_B100[k].get("antes")))
                            crudo[k], ser[k] = w_, base100(w_)
            # Misma vista en euros (botón «En euros», 21-12-2026): cada precio en dólares dividido por el cambio euro-dólar del BCE de ese
            # día (o el último publicado); los fondos, en su euro original; referencia: liquidez en euros (€STR, antes EONIA) en vez de las letras.
            ser_e = {}
            with parte("Base 100 en euros"):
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
                        crudo_e[t] = s
                        s = (s / v.iloc[0] * 100).round(2)
                        ser_e[t] = [None if pd.isna(a) else float(a) for a in s.values]
                    for k, s_ in fondos.items():
                        if k in ser:
                            w_ = semanas_fondo(fondo_en(k, s_, fx_d, "eur"), idx, con_prov)
                            if w_ is not None:
                                propias["eur"][k] = w_
                                w_ = une_antes(k, w_, crudo_e.get(FONDOS_B100[k].get("antes")))
                                crudo_e[k], ser_e[k] = w_, base100(w_)
                    if caja_eur is not None and len(caja_eur):
                        c_ = caja_eur.reindex(caja_eur.index.union(pd.DatetimeIndex(fechas_r))).ffill().reindex(pd.DatetimeIndex(fechas_r))
                        c_.index = idx
                        v_ = c_.dropna()
                        if len(v_):
                            c_ = (c_ / v_.iloc[0] * 100).round(2)
                            ser_e[REF_EUR] = [None if pd.isna(a) else float(a) for a in c_.values]
            if REF_EUR not in ser_e:
                ser_e = {}               # sin la referencia en euros, el botón no se ofrece
            con_antes = lambda k, mon: "".join(f"; {x}" for x in [texto_antes(k, fondos.get(k), mon)] if x)
            b100 = {"f": fechas_b, "s": ser, "ref": REFERENCIA, "prov": con_prov, "se": ser_e, "refe": REF_EUR,
                    "c": {**{m["t"]: COLOR_GRUPO.get(GRUPO.get(m["t"], ""), "#555") for m in motores}, **{k: F["color"] for k, F in FONDOS_B100.items()}},
                    "n": {**{m["t"]: m["nombre"] for m in motores}, REFERENCIA: "Letras del Tesoro",
                          **{k: f"{F['nombre']} ({F.get('clase', 'fondo')}; {dato_fondo(F, 'usd')}{con_antes(k, 'usd')})" for k, F in FONDOS_B100.items()},
                          REF_EUR: "Liquidez en euros (€STR; antes de 10-2019, EONIA)"},
                    "ne": {k: f"{F['nombre']} ({F.get('clase', 'fondo')}; {dato_fondo(F, 'eur')}{con_antes(k, 'eur')})" for k, F in FONDOS_B100.items()}}
            # Correlación entre los que se marquen: solo semanas cerradas; sin la liquidez, y en euros sin FXE (es el euro medido en euros: no varía)
            with parte("Correlaciones de la base 100"):
                cerradas = lambda q, fuera: {t: x[x.index <= ULTIMO_VIERNES] for t, x in q.items() if t not in fuera}
                b100["k"] = {"usd": correlaciones(cerradas(crudo, (REFERENCIA,)), propias=solo(propias["usd"])), "eur": correlaciones(cerradas(crudo_e, ("FXE",)), propias=solo(propias["eur"])) if ser_e else {},
                             "hasta": f"{ULTIMO_VIERNES:%Y-%m-%d}", "min": CORREL_MIN}
            # «Desde que hay datos» (24-12-2026): desde el primer dato del fondo con más historia, si pasa de los 5 años de la vista normal
            with parte("Base 100 desde que hay datos"):
                inicios = [s_.index[0] for k, s_ in fondos.items() if k in ser and s_ is not None]
                todo_i = (ref_p if con_prov else ref_w).index
                todo_i = todo_i[todo_i >= min(inicios)] if inicios else todo_i[:0]
                if len(todo_i) > B100_SEMANAS + 1:
                    fechas_l = [pd.Timestamp(x) for x in todo_i]
                    if con_prov:
                        fechas_l[-1] = pd.Timestamp(PROV[REFERENCIA][0])
                    fx_l = fx_d.reindex(fx_d.index.union(pd.DatetimeIndex(fechas_l))).ffill().reindex(pd.DatetimeIndex(fechas_l))
                    fx_l.index = todo_i
                    l_usd = {t: extendida(t).reindex(todo_i) for t in ser if t not in FONDOS_B100}
                    l_eur = {t: s_ / fx_l for t, s_ in l_usd.items() if t in ser_e}
                    propias_l = {"usd": {}, "eur": {}}
                    for k in FONDOS_B100:
                        for mon, q, hay in (("usd", l_usd, ser), ("eur", l_eur, ser_e)):
                            if k in hay:
                                propias_l[mon][k] = semanas_fondo(fondo_en(k, fondos[k], fx_d, mon), todo_i, con_prov)
                                q[k] = une_antes(k, propias_l[mon][k], q.get(FONDOS_B100[k].get("antes")))
                    if ser_e:
                        l_eur[REF_EUR] = caja_eur.reindex(caja_eur.index.union(pd.DatetimeIndex(fechas_l))).ffill().reindex(pd.DatetimeIndex(fechas_l)).set_axis(todo_i)
                    quita = lambda q: {t: s_ for t, s_ in q.items() if s_ is not None and s_.notna().any()}
                    p_l, s_l = larga_b100(todo_i, quita(l_usd))
                    p_e, s_e = larga_b100(todo_i, quita(l_eur)) if ser_e else ([], {})
                    b100["l"] = {"usd": {"f": [f"{fechas_l[q]:%Y-%m-%d}" for q in p_l], "s": s_l}, "eur": {"f": [f"{fechas_l[q]:%Y-%m-%d}" for q in p_e], "s": s_e}}
                    # Correlación de toda la historia (26-12-2026): con todas las semanas, no solo las que se dibujan; cada pareja, desde que hay datos de los dos
                    with parte("Correlaciones de toda la historia"):
                        for mon, q, sin in (("usd", l_usd, (REFERENCIA,)), ("eur", l_eur, (REF_EUR, "FXE"))):
                            if (b100.get("k") or {}).get(mon):
                                b100["k"][mon].update(correlaciones(cerradas(quita(q), sin), {"todo": len(todo_i)}, solo(propias_l[mon])))
    if p_.fallo:
        b100 = None

    # Liquidez neta de la Fed (millones de $)
    liq_w = None
    with parte("Liquidez neta de la Fed") as p_:
        if all(k in fr for k in ("WALCL", "WTREGEN", "RRPONTSYD")):
            a = semanal(fr["WALCL"])
            b = semanal(fr["WTREGEN"])
            c = semanal(fr["RRPONTSYD"]) * 1000
            liq_w = pd.concat([a, b, c], axis=1).ffill().dropna()
            liq_w = (liq_w.iloc[:, 0] - liq_w.iloc[:, 1] - liq_w.iloc[:, 2]) / 1e6  # billones de $
    if p_.fallo:
        liq_w = None

    macro = []

    def add(v):
        if v is not None:
            macro.append(v)

    with parte("Variable, diferencial Baa"):
        if baa_w is not None:
            add(variable_macro("Estrés de crédito: diferencial Baa − Tesoro 10 años (puntos)", baa_w, "s", 13))
    for sid, per in (("NFCI", 13), ("T10Y3M", 13), ("DFII10", 13), ("T10YIE", 13)):
        with parte(f"Variable, {sid}"):
            if sid in fr:
                add(variable_macro(FRED_SERIES[sid], semanal(fr[sid]), "s", per))
    with parte("Variable, cobre entre oro"):
        if "CPER" in W and "GLD" in W and W["CPER"] is not None and W["GLD"] is not None:
            cg = (W["CPER"] / W["GLD"]).dropna()
            add(variable_macro("Cobre / oro", cg, "s", 13, "pct"))
    for n, nom in (("DSPX", "Dispersión (DSPX)"), ("COR3M", "Correlación implícita (COR3M)")):
        with parte(f"Variable, {nom}"):
            if n in cb:
                add(variable_macro(nom, semanal(cb[n]), "s", 13))
    with parte("Variable, RSP entre SPY"):
        if "RSP" in W and "SPY" in W and W["RSP"] is not None and W["SPY"] is not None:
            add(variable_macro("Equiponderado / capitalización (RSP/SPY)", (W["RSP"] / W["SPY"]).dropna(), "s", 13, "pct"))

    # --- Sentimiento con ECY y capitulación (decisión 22-11-2026)
    p_calma = p_dist = p_ecy = None
    sent_ecy = sent_13 = None
    with parte("Sentimiento (capitulación a largo)") as p_:
        spy_w = precio("SPY") if W.get("SPY") is not None else None
        p_ecy, p_calma, p_dist = sentimiento_largo(sh["ECY"] if sh is not None and "ECY" in sh else None, vix_w, spy_w)
        sent_ecy = float(np.mean([p_ecy, p_calma, p_dist])) if None not in (p_ecy, p_calma, p_dist) else None
        sent_13 = capitulacion_reciente(sh["ECY"].dropna(), vix_w, spy_w) if sent_ecy is not None else None
    if p_.fallo:
        sent_ecy = sent_13 = None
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

    am_d, am_pr, am_s = None, (), None
    with parte("Señales de amplitud") as p_:
        am_d, am_pr = amplitud_que_decide(amp)
        am_s = senales_amplitud(am_d, am_pr, BRUTO.get("SPY"), ULTIMO_VIERNES)
    if p_.fallo:
        am_s = None

    # --- Calendario y estacionalidad
    eventos, bk = [], None
    with parte("Calendario"):
        eventos, bk = calendario()
    est = intento("Estacionalidad", estacionalidad, sh, precios.get("SPY"), defecto={})

    # ------------------------------------------------------------------------
    # HTML
    # ------------------------------------------------------------------------
    with parte("Datos de apoyo"):
        bloques.calcular(DB, fr, W, sh, move)
    H = []
    H.append(CABECERA.replace("{{FECHA}}", f"{AHORA_MADRID:%d-%m-%Y %H:%M}").replace("{{REHECHA}}", con_fechas(grabadora.nota()))
             .replace("</style>", bloques.CSS + "</style>"))
    H.append("<!--RESUMEN_TEXTO-->")

    # ===== PESTAÑA 1: DECISIÓN (pocos indicadores, todos comprobados con la historia; ver claude/diagnosticador-comprobacion-historica.md)
    H.append('<section id="t1" class="pest activa">')
    cap_l = min(sent_13, key=lambda x: x[1]) if sent_13 else None              # la semana de más miedo de las 13 últimas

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
            _fq = fq
    except Exception as ex:
        flujos = None
        print("Flujos Z.1:", ex)
        AVISOS.append(("Salidas de fondos (Fed Z.1)", f"no se pudo calcular ({str(ex)[:70]})", "SIN DATO: es de consulta, no da puntos"))
    with parte("Estado de los flujos de la Fed"):
        if flujos:
            registrar("Flujos a fondos y ETF de bolsa EE. UU. (Fed Z.1)", _fq)
            ult = flujos["ult"]
            m_z1 = bloques.meta_simple("FED:Z1", "Fed (cuentas financieras Z.1)", ult, "Q", origen=[f"Fed Z.1 {k_}" for k_ in _z], prox=flujos["proxima"],
                                       publicacion="Flujos a fondos y ETF de bolsa (trimestral)",
                                       url="https://www.federalreserve.gov/releases/z1/")
            m_z1["estado"] = "PENDIENTE" if HOY > flujos["proxima"] + pd.Timedelta(days=14) else "AL DÍA"

    # --- 1. Entrada del S&P 500 (sus señales puntúan en el panel)
    spy_pr, tend_ok, dist40 = None, False, None
    with parte("S&P 500 frente a su media de 40 semanas") as p_:
        spy_pr = precio("SPY") if W.get("SPY") is not None else None
        tend_ok = bool(spy_pr is not None and len(spy_pr) > 41 and spy_pr.iloc[-1] > spy_pr.rolling(40).mean().iloc[-1])
        dist40 = (spy_pr.iloc[-1] / spy_pr.rolling(40).mean().iloc[-1] - 1) * 100 if spy_pr is not None and len(spy_pr) > 41 else None
    if p_.fallo:
        tend_ok, dist40 = False, None

    # --- 2. Tendencia por motor (filtro de 10 meses, revisión a fin de mes)
    mes_actual = pd.Timestamp(HOY.year, HOY.month, 1)
    eur_d2 = DB.get("eur") or {}
    fx_w = None
    with parte("Cambio euro-dólar semanal"):
        fx_w = semanal(eur_d2["usd"]) if isinstance(eur_d2, dict) and "usd" in eur_d2 else None
    tend = []
    for t, nombre in [*MOTORES, *TEND_FONDOS.items()]:
        with parte(f"Tendencia de {t}"):
            if t in TEND_FONDOS:                          # precio en euros; en dólares, con el cambio del BCE de cada día
                vl = fondos.get(t)
                s_usd, s_eur = (semanal(en_dolares(vl, eur_d2["usd"])) if "usd" in eur_d2 else None, semanal(vl)) if vl is not None and len(vl) else (None, None)
            else:
                s_usd = W.get(t)
                s_eur = (s_usd / fx_w.reindex(s_usd.index).ffill()).dropna() if s_usd is not None and fx_w is not None and t != "FXE" else None
            if s_usd is None or GRUPO.get(t) in EXCLUIR_TOP:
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
                if r_ is None or m_ok is None:            # sin una de las dos señales no hay lectura (nunca se cuenta como «no»)
                    return None
                return {2: "ALCISTA", 1: "MIXTA", 0: "BAJISTA"}[int(r_[0]) + int(m_ok)]
            r_usd = filtro(s_usd)
            r_eur = filtro(s_eur) if s_eur is not None else None
            m_usd = mom_ok(r_usd, ref_w)
            if estado(r_usd, m_usd) is None:
                continue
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
    mes_ref = f_mes_real = f_sem = None
    with parte("Fechas de la tendencia"):
        mes_ref = tend[0]["mes"] if tend else None
        # Fecha real del dato usado: la tendencia usa el último cierre SEMANAL de cada mes (como en su comprobación), no el último día del mes
        _spy_w = W.get("SPY")
        f_mes_real = (_spy_w[_spy_w.index <= mes_ref].index[-1] if (_spy_w is not None and mes_ref is not None and (_spy_w.index <= mes_ref).any())
                      else mes_ref)
        f_sem = _spy_w.index[-1] if _spy_w is not None else None
    # --- 3. Liquidez: suma puntos si, en 13 semanas, sube la liquidez de la Fed y se relajan las condiciones financieras
    vc, txt_liq, det_liq, cif_liq = None, "sin dato: falta la liquidez de la Fed o el índice de condiciones financieras", None, None
    with parte("Señal «Liquidez»") as p_:
        if liq_w is not None and "NFCI" in fr:
            nf_ = semanal(fr["NFCI"])
            l_sube, n_baja = bool(liq_w.iloc[-1] > liq_w.iloc[-14]), bool(nf_.iloc[-1] < nf_.iloc[-14])
            vc = 1 if (l_sube and n_baja) else -1 if (not l_sube and not n_baja) else 0
            cif_liq = {1: "favorable", 0: "neutral", -1: "desfavorable"}[vc]
            txt_liq = (f"{cif_liq}: en 13 semanas, la liquidez de la Fed {'sube' if l_sube else 'baja'} y las condiciones financieras "
                       f"{'se relajan' if n_baja else 'se endurecen'}")
            det_liq = ('<p>Se cumple si, en 13 semanas, sube la liquidez neta de la Fed (balance − cuenta del Tesoro − repo inverso) y se relajan las condiciones '
                       f'financieras de Chicago (NFCI). Liquidez: {fmt(liq_w.iloc[-1] * 1000, 0)} mil M$ ({e(sg_mm((liq_w.iloc[-1] - liq_w.iloc[-14]) * 1000))} en 13 '
                       f'semanas). NFCI: {fmt(nf_.iloc[-14], 2)} → {fmt(nf_.iloc[-1], 2)}.</p>'
                       '<p>Comprobación (2003–2026): favorable, S&amp;P 500 +14,8 % al año siguiente y 7 % de años negativos; desfavorable, +7,6 % y 24 %. Casi todo el '
                       'periodo es de compras de bonos de la Fed: fuera de él hay poca evidencia.</p>'
                       '<p class="nota">Fuentes: Reserva Federal (WALCL, WTREGEN, RRPONTSYD) y <a href="https://www.chicagofed.org/research/data/nfci/current-data" '
                       'target="_blank" rel="noopener">Fed de Chicago</a>, por FRED.</p>')
    if p_.fallo:
        vc, txt_liq, det_liq, cif_liq = None, SIN_CALCULO, None, None

    # --- 4. Crédito
    extremo, txt_cred, det_cred, cif_cred = None, "sin dato: falta el diferencial Baa o el VIX a 3 meses", None, None
    with parte("Señal «Estrés de crédito extremo»") as p_:
        if baa_w is not None and len(baa_w) > 45 and ratio_vix_w is not None:
            b_sube, v_inv = bool(baa_w.iloc[-1] > baa_w.iloc[-14]), bool(ratio_vix_w.iloc[-1] > 1)
            extremo = b_sube and v_inv
            cif_cred = f"Baa {fmt(baa_w.iloc[-1], 2)}; VIX/VIX3M {fmt(ratio_vix_w.iloc[-1], 2)}"
            txt_cred = (f"en 13 semanas, el diferencial Baa {'sube' if b_sube else 'no sube'} ({fmt(baa_w.iloc[-14], 2)} → {fmt(baa_w.iloc[-1], 2)} puntos); el VIX "
                        f"{'está' if v_inv else 'no está'} invertido (VIX/VIX3M {fmt(ratio_vix_w.iloc[-1], 2)}; hace falta más de 1)")
            det_cred = ('<p>Se cumple si el diferencial de los bonos corporativos Baa frente al Tesoro a 10 años está más alto que hace 13 semanas y, a la vez, el VIX '
                        'supera al VIX a 3 meses: crédito peor en pleno pánico.</p>'
                        '<p>Comprobación (2009–2026, 16 episodios): S&amp;P 500 +25 % al año siguiente, frente al +15 % de una semana cualquiera, y nunca en pérdidas (el peor, '
                        '−0,1 %, noviembre de 2010). Antes de subir cayó otro 22 % en 2020 y un 12–13 % en 2011, 2018, 2022 y 2025. No hay VIX a 3 meses antes de 2009.</p>'
                        '<p class="nota">Fuentes: Moody\'s, por FRED (BAA10Y), y Cboe. Base: <a href="https://doi.org/10.1257/aer.102.4.1692" target="_blank" rel="noopener">'
                        'Gilchrist y Zakrajšek (2012)</a>.</p>')
    if p_.fallo:
        extremo, txt_cred, det_cred, cif_cred = None, SIN_CALCULO, None, None

    VERDE, AMBAR, ROJO = "#2e7d32", "#e0a100", "#c0392b"
    # --- 6. Capitulación a corto (tarjeta con aguja: solo la parte especulativa)
    sc = False
    with parte("Tarjeta de capitulación a corto") as p_:
        sc = bool(cap_c and cap_c["n"] >= 6)
        card_c = f'<div class="ind" id="ind-6"><div class="t"><b>Capitulación a corto</b> <span class="nota">· parte especulativa, rebotes de 1 a 3 meses</span>{i("ind_tact")}</div>'
        if cap_c:
            card_c += (f'<div class="v"><span class="etq {"verde" if sc else "gris"}">{"SEÑAL DE REBOTE" if sc else "SIN SEÑAL"}</span></div>'
                       f'<div class="medidor">{svg_medidor(cap_c["n"], 0, 8, [(6, ROJO), (8, VERDE)], marcas=[6], fmt_marca=lambda x: "6", izq="quieto", der="comprar")}</div>'
                       '<ul class="checks">' + "".join(
                           f'<li class="{"on" if ok else ""}"><span class="cb">{"✔" if ok else ""}</span><span class="cn">{e(nombre)}{i("cap_" + str(k_))}</span><span class="cv">{valor}</span></li>'
                           for k_, (nombre, valor, ok) in enumerate(cap_c["crit"]))
                       + f'</ul><div class="nota">{cap_c["n"]} de 8 indicios de pánico con el cierre del {fd(format(cap_c["fecha"], "%d-%m-%Y"))}; la señal salta con 6 el mismo día.</div>')
            _zs, _zt, _zq = texto_zweig(zw)
            card_c += (f'<ul class="checks"><li class="{"on" if _zs else ""}"><span class="cb">{"✔" if _zs else ""}</span><span class="cn">Aparte: señal de Zweig, el final del pánico{i("zweig")}</span>'
                       f'<span class="cv">{e(_zt)}</span></li></ul><div class="nota">Zweig no suma con los 8 indicios{f"; {e(_zq)}" if _zq else ""}{f". Cierre del {fd(format(zw['fecha'], '%d-%m-%Y'))}" if zw and zw["media"] is not None else ""}.</div>')
        else:
            card_c += '<div class="v"><span class="etq gris">SIN DATO</span></div>'
        card_c += '</div>'
    if p_.fallo:
        card_c = tarjeta_rota("Capitulación a corto")
    # --- Amplitud del S&P 500 (lo que puntúa sale en su fila de la puntuación)
    card_a = ""
    with parte("Tarjeta de amplitud") as p_:
        if amp_r:
            card_a = (f'<div class="ind" id="ind-7"><div class="t"><b>Amplitud del S&amp;P 500</b>{i("amplitud_sp")}</div><table class="val">'
                      f'<tr><td>Valores sobre su media de 50 sesiones</td><td class="nw"><b>{fmt(amp_r["m50"], 1, " %")}</b></td></tr>'
                      f'<tr><td>Valores sobre su media de 200 sesiones</td><td class="nw">{fmt(amp_r["m200"], 1, " %")}</td></tr>'
                      f'<tr><td>S&amp;P 500 desde su máximo de 12 meses</td><td class="nw">{e(_con_signo(amp_r["caida"], 1)) if amp_r["caida"] is not None else "—"}</td></tr>'
                      f'</table><div class="nota">{e(amp_r["lect"])} Cierre del {fd(format(amp_r["fecha"], "%d-%m-%Y"))}; fuente: {e(amp_r["fuente"])}.</div>'
                      + (svg_linea(amp_r["hist"], ref=AMPLITUD_SUELO) + f'<div class="nota">Media de 50 sesiones desde el {fd(format(amp_r["desde"], "%d-%m-%Y"))}; línea discontinua, '
                         f'{AMPLITUD_SUELO} %.</div>' if len(amp_r["hist"]) >= 10 else "") + '</div>')
    if p_.fallo:
        card_a = tarjeta_rota("Amplitud del S&P 500")

    _i0 = len(H)
    # Consulta: tendencia por motor
    with parte("Tendencia por motor", H):
        H.append(f'<h2>Tendencia por motor{i("ind_tend")}</h2>')
        if not tend:
            H.append('<p class="nota">Sin dato hoy: faltan los precios de los fondos o la referencia de liquidez (ver el detector de fallos).</p>')
        else:
            liq12 = None
            if ref_w is not None:
                cm_ = ref_w.resample("ME").last()
                cm_ = cm_[cm_.index <= mes_ref].dropna()
                if len(cm_) > 13:
                    liq12 = (cm_.iloc[-1] / cm_.iloc[-13] - 1) * 100
            n_eur = [len([x for x in tend if x["est_eur"] == z]) for z in ("ALCISTA", "MIXTA", "BAJISTA")]
            H.append(f'<p><span class="etq verde">{len(en_t)} ALCISTA</span> <span class="etq ambar">{len(medias)} MIXTA</span> <span class="etq rojo">{len(fuera)} BAJISTA</span> '
                     + (f'<span class="nota">En euros: {n_eur[0]} alcista, {n_eur[1]} mixta y {n_eur[2]} bajista. ' if sum(n_eur) else '<span class="nota">')
                     + 'Solo consulta: la estrategia no la usa.</span></p>')
            H.append(f'<details class="detalle"><summary>Ver los {len(tend)} tipos de inversión</summary><div class="explica-tabla"><p>Cada tipo de inversión se mide con un fondo y dos preguntas, con el último cierre semanal '
                     f'del mes ({fd(format(mes_ref, "%m-%Y"))}: viernes {fd(format(f_mes_real, "%d-%m-%Y"))}):</p><ol>'
                     '<li>¿Está por encima de su precio medio de los últimos 10 meses?</li>'
                     f'<li>¿Ha ganado en un año más que la liquidez (letras del Tesoro, {fmt(liq12, 1, " %")})?</li></ol>'
                     '<p>Dos sí, <b class="si">ALCISTA</b>: posición completa. Uno, <b class="medias">MIXTA</b>: la mitad. Ninguno, <b class="no">BAJISTA</b>: a liquidez. Se mira una vez al mes. El '
                     'avance repite la primera pregunta con el último viernes. En euros es lo mismo con el precio pasado a euros, sin cubrir la divisa.</p></div>')
            COL = {"ALCISTA": "si", "MIXTA": "medias", "BAJISTA": "no"}
            H.append('<table class="ord"><tr><th>Tipo de inversión</th><th>Fondo que la mide</th><th>Resultado (en dólares)</th>'
                     '<th>1 · Frente a su media de 10 meses</th><th>Avance '
                     + (f'({fd(format(f_sem, "%d-%m-%Y"))})' if f_sem is not None else '') + '</th>'
                     f'<th>2 · Ganancia en 12 meses (liquidez: {fmt(liq12, 1, " %")})</th><th>Resultado (en euros)</th>'
                     '<th>1 · En euros</th><th>2 · En euros</th></tr>')
            for x in sorted(tend, key=lambda z: (-PESO[z["est"]], -z["dist"])):
                ee = x["est_eur"]
                H.append(f'<tr><td>{e(x["nombre"])}</td><td><b>{tk(x["t"])}</b></td>'
                         f'<td><b class="{COL[x["est"]]}">{x["est"]}</b></td><td>{_con_signo(x["dist"])} {"✔" if x["ok"] else "✘"}</td>'
                         f'<td>{_con_signo(x["ahora"])}</td><td>{_con_signo(x["mom"])} {"✔" if x["mom_ok"] else "✘" if x["mom_ok"] is False else ""}</td>'
                         f'<td>{"—" if ee is None else f"<b class={COL[ee]}>{ee}</b>"}</td><td>{_con_signo(x["dist_eur"])}</td>'
                         f'<td>{_con_signo(x["mom_eur"])}</td></tr>')
            H.append('</table></details>')

    # Evolución en base 100 de los motores (comparar rendimiento y tendencia entre ellos)
    with parte("Evolución en base 100", H):
        if b100 and motores:
            H.append(f'<h2>Evolución en base 100{i("base100")}</h2>')
            H.append('<div class="vista">Periodo <select id="b100-per"><option value="24">24 semanas</option>'
                     '<option value="52" selected>1 año</option><option value="156">3 años</option><option value="260">5 años</option>'
                     + ('<option value="todo">Desde que hay datos</option>' if b100.get("l") else "") + '</select>'
                     + (' · Moneda <span class="moneda"><label><input type="radio" name="b100-mon" value="eur" checked> Euros</label> '
                        '<label><input type="radio" name="b100-mon" value="usd"> Dólares</label></span>' if b100.get("se") else
                        ' · <span class="nota">Vista en euros no disponible hoy (falta el cambio del BCE o el €STR).</span>')
                     + '</div>')
            hay_f = [k for k in FONDOS_B100 if k in b100["s"]]
            empiezan = "Sus datos empiezan: " + "; ".join(f"{k}, {fondos[k].index[0]:%d-%m-%Y}" for k in hay_f) + "." if hay_f else ""
            for k in hay_f:
                if FONDOS_B100[k].get("aparte"):
                    empiezan += f" {k} no está en ninguna de las dos estrategias: sale solo para compararlo. Su último dato, del {fondos[k].index[-1]:%d-%m-%Y}."
                if FONDO_INFO[k].get("antes"):
                    m_ = FONDOS_B100[k]["antes"]
                    empiezan += (f" {k}: antes de esa fecha se usa {m_}, el fondo cotizado en EE. UU. de la misma gestora y estrategia, con datos desde el {W[m_].index[0]:%d-%m-%Y}; en la vista "
                                 f"en euros, pasado a euros con el cambio del BCE. Es una aproximación, porque no son el mismo producto. La correlación entre los dos, solo con los datos propios de {k}.")
            H.append('<p class="nota" id="b100-nota-usd">Cuánto vale hoy lo que valía 100 al inicio del periodo (dividendos incluidos, en dólares). '
                     'Línea negra discontinua: letras del Tesoro (BIL). Escala logarítmica. Marca o desmarca motores o grupos enteros. '
                     + (f'<b>{e(" · ".join(hay_f))}</b>: productos concretos, no motores, pasados a dólares para compararlos. ' if hay_f else "")
                     + f'{e(empiezan)}</p>'
                     '<p class="nota" id="b100-nota-eur" hidden>En euros: lo que ha ganado o perdido un inversor en euros que no cubre la divisa (dividendos '
                     'incluidos). Cada precio en dólares se pasa a euros con el cambio de referencia del BCE de ese día (o el último publicado); los '
                     'fondos de inversión, con su valor liquidativo en euros. Línea negra discontinua: liquidez en euros (€STR; antes de 10-2019, EONIA), en vez de las letras '
                     'del Tesoro. FXE (euro) queda casi plano: es el euro medido en euros. Escala logarítmica. ' + f'{e(empiezan)}</p>')
            grupos_presentes = [g for g in COLOR_GRUPO if any(GRUPO.get(m["t"]) == g for m in motores)]
            H.append('<div class="leyenda">' + "".join(
                f'<label><input type="checkbox" class="fg" value="{e(g)}"> <span class="chip" style="background:{COLOR_GRUPO[g]}"></span>{e(g)}</label>'
                for g in grupos_presentes) + '</div>')
            H.append('<div class="filtros">' + "".join(
                f'<label data-tip="{e(m["t"] + " · " + DESC.get(m["t"], ""))}"><input type="checkbox" class="fm" value="{m["t"]}" '
                f'data-g="{e(GRUPO.get(m["t"], ""))}"{" checked" if m["t"] == MOTOR_INICIAL else ""}> {e(m["t"])}</label>' for m in motores)
                     + "".join(f'<label class="fondo" data-tip="{e(F["nombre"])} ({F["isin"]}) · {F.get("clase", "fondo de inversión")}, no es un motor: {dato_fondo(F, "usd")} '
                               f'(fuente: {e(FONDO_INFO[k].get("fuente", "Yahoo Finance"))}; {e(FONDO_INFO[k].get("comprobado", "segunda fuente"))}). El cambio de moneda, con el del BCE. Datos desde el {fondos[k].index[0]:%d-%m-%Y}{e(con_antes(k, "usd"))}."><input type="checkbox" class="fm" value="{k}" checked> '
                               f'<span class="chip" style="background:{F["color"]}"></span><b>{k}</b></label>' for k, F in FONDOS_B100.items() if k in hay_f)
                     + '</div>')
            for k in FONDOS_B100:
                if k not in hay_f:
                    H.append(f'<p class="nota">{e(FONDOS_B100[k]["nombre"])}: sin dato hoy (ver el detector de fallos).</p>')
            H.append('<div id="b100"><div class="b100-graf"></div><div class="b100-rank"></div><div class="b100-cor"></div></div>')

    D_TEND = H[_i0:]
    del H[_i0:]
    # ---- Segundo cálculo de todo lo que decide, por otro camino (verificacion.py). Lo que no salga igual, o no se haya podido repetir, hoy no decide
    VERIF = {}
    with parte("Segundo cálculo de las señales"):
        VERIF = verificacion.calcular(ULTIMO_VIERNES, BRUTO.get("SPY"), cb.get("VIX"), cb.get("VIX3M"), fr, sh["ECY"].dropna() if sh is not None and "ECY" in sh else None,
                                      z1_hoy["BOGZ1FA563064100Q"], z1_hoy["BOGZ1FA653064100Q"], dxy, HOY_NY, am_d, am_pr,
                                      gs10=sh["GS10"].dropna() if sh is not None and "GS10" in sh else None, ipc_shiller=sh["CPI"].dropna() if sh is not None and "CPI" in sh else None)

    def doble(que, valor, segundo, dice=str):
        """El valor calculado, solo si el segundo cálculo da lo mismo. Si no, None (sin dato) y al detector de fallos."""
        if valor is None or (segundo is not None and (abs(valor - segundo) < 1e-6 if isinstance(valor, float) else valor == segundo)):
            return valor
        NO_COINCIDE.append((que, "; ".join(VERIF.get("dudosos") or ()) or (f"uno da {dice(valor)} y el otro, {dice(segundo) if segundo is not None else 'ningún resultado'}" if VERIF else
                                                                         "el segundo cálculo ha dado error")))
        return None

    with parte("Doble cálculo del ECY") as p_:
        ecy = doble("ECY", None if ecy is None else float(ecy), VERIF.get("ecy"), lambda x: fmt(x, 2, " %"))
    if p_.fallo:
        ecy = None
    if dxy_r and intento("Doble cálculo del dólar", doble, "Regla del dólar", dxy_r["estado"], VERIF.get("dolar")) is None:
        dxy_r = None
    # ---- Panel de señales: qué se cumple y qué no, de un vistazo. Los puntos están en reglas.PESOS

    def TRAMO_PUNT(x):     # qué hizo el S&P 500, sin vender, después de cada franja de puntuación (semanas de 1998 a 2026, con dividendos; tabla de puntos del 25-12-2026)
        nom, a, neg, cae, _ = next(z[1:] for z in FRANJAS if x >= z[0])
        return f"{nom}, de 1998 a 2026: el S&P 500, sin vender, {'ganó' if a > 0 else 'perdió'} de media un {abs(a)} % en los 12 meses siguientes; acabó esos 12 meses en pérdidas el {neg} % de las veces y cayó más de un 10 % en ellos el {cae} %."

    def fila_p(nombre, estado, txt, det=None, cifra=None, clase=None, reg=None, puntos=None):
        """puntos: en las filas de la puntuación, los que da hoy («?» si no se sabe).
        estado: True (se cumple), False (no), None (sin dato) o «nivel» (no es sí o no: lleva clase de color); en la recuperación, sus puntos (0 o 15). cifra: la corta, para «Cambios».
        reg: cómo se apunta en el registro y en las fotos (por defecto, la clase)."""
        valor = None
        if nombre in (*reglas.SUELO, *reglas.CONSULTA) and estado is not None:
            valor = int(estado) if nombre == reglas.RECUPERACION else bool(estado)
            valor = doble(nombre, valor, (VERIF.get("senales") or {}).get(nombre), lambda x: f"{x} puntos" if nombre == reglas.RECUPERACION else "que se cumple" if x else "que no se cumple")
            estado = None if valor is None else bool(valor)
            if estado is None:
                txt, det, cifra, reg, clase = "sin dato: el segundo cálculo no lo confirma (ver el detector de fallos)", None, None, None, None
        if estado is None and PARTES_ROTAS and txt.startswith("sin dato: falta"):      # puede no faltar el dato, sino haber fallado su cálculo
            txt = "sin dato (ver el detector de fallos)"
        ico = {True: "✔", False: "✘", None: "?"}.get(estado, "●")
        cls = clase or {True: "compra", False: "no"}.get(estado, "gris")
        pts, p_ = "", reglas.PESOS.get(nombre)
        gana = puntos if puntos is not None else "?" if estado is None else valor if nombre == reglas.RECUPERACION else p_ if estado is True else 0
        if p_ is not None:
            pts = f'<td class="p-pts">{gana} / {p_}</td>'
        elif nombre in reglas.SUELO:
            pts = '<td class="p-pts">—</td>'
        cuerpo = f'<span class="p-ico">{ico}</span> {con_fechas(txt)}'
        r_ = {"nombre": nombre, "hoy": txt, "det": det or "", "txt": f"{ico} {txt}", "reg": reg or cls, "cifra": cifra, "pts": f"{gana}/{p_}" if p_ is not None else "",
                "html": f'<tr class="p-{cls}"><td>{e(nombre)}</td>{pts}<td class="p-est">'
                        + (f'<details class="p-det"><summary>{cuerpo}</summary>{det}</details>' if det else cuerpo) + '</td></tr>'}
        if nombre in (*reglas.SUELO, *reglas.CONSULTA):      # al final: si la fila falla, no deja puntos a medias
            RESULTADO["senales"][nombre] = valor
        return r_

    def completa(filas_, nombres):
        """Una señal cuya fila no se pudo preparar sale «sin dato» (nunca como «no se cumple» ni desaparece)."""
        for n_ in nombres:
            if not any(x["nombre"] == n_ for x in filas_):
                filas_.append(fila_p(n_, None, SIN_CALCULO))
    F_COMPRA, F_CONSULTA, F_CONTEXTO, F_DECIDE = [], [], [], []
    _rec = lambda x: "se ha dado en las últimas 13 semanas" if x else "no se ha dado en las últimas 13 semanas"
    with parte("Fila «Salidas de fondos (Fed)»"):
        if flujos:
            F_CONSULTA.append(fila_p("Salidas de fondos (Fed)", flujos["senal"],
                                   f"{_con_signo(flujos['flujo'], 0, '')} mil M$ en el trimestre de {flujos['ult']:%m-%Y} (salta con −{fmt(flujos['umbral'], 0)} o menos)",
                                   f'<p>Compras netas de acciones de los fondos de inversión y ETF de EE. UU. en el trimestre (Reserva Federal, cuentas financieras Z.1; sale unas 10 semanas '
                                   f'después). Salta con salidas de más de {fmt(flujos["umbral"], 1)} mil M$: los 20 mil M$ de diciembre de 2018 actualizados con la inflación, hoy el '
                                   f'{fmt(flujos["pct_hoy"], 2, " %")} del patrimonio en bolsa de esos fondos. Próximo dato, hacia el {flujos["proxima"]:%d-%m-%Y}.</p><p>Veces que saltó: '
                                   + " · ".join(f"{f:%m-%Y} ({_con_signo(v, 0, '')} mil M$)" for f, v, u, p_ in flujos["casos"])
                                   + '. Desde la publicación, S&amp;P 500 +13 % a 6 meses y +20 % a 12, sin caídas de más del 10 % en esos 6 meses.</p>',
                                   f"{_con_signo(flujos['flujo'], 0, '')} mil M$"))
        else:
            F_CONSULTA.append(fila_p("Salidas de fondos (Fed)", None, "sin dato: no se pudieron calcular los flujos de la Fed (ver el detector de fallos)"))
    with parte("Fila «Capitulación a largo»"):
        F_COMPRA.append(fila_p(reglas.CAPITULACION, cap_l[1] < 20 if cap_l else None,
                               f"{_rec(cap_l[1] < 20)}: el sentimiento más bajo, {fmt(cap_l[1], 0)}, el {cap_l[0]:%d-%m-%Y}; ahora, {fmt(sent_ecy, 0)} (cuenta por debajo de 20)" if cap_l else
                               "sin dato: falta el ECY, el VIX o el precio del S&P 500",
                               '<p>Sentimiento de 0 (pánico y bolsa barata) a 100 (euforia y bolsa cara): media de tres percentiles, cada uno desde 1993. Cuenta si ha bajado de 20 en alguna de las 13 últimas semanas.</p>'
                               f'<ul><li>Valoración: {fmt(p_ecy, 0)} (ECY de Shiller; más alto, más cara).</li><li>Calma: {fmt(p_calma, 0)} (VIX semanal; más alto, menos miedo).</li>'
                               f'<li>Distancia a la media de 200 semanas: {fmt(p_dist, 0)} (más alto, más estirado).</li></ul>'
                               '<p>Comprobación (1998–2026): con la señal, resultado ideal el 64 % de las semanas frente al 54 % de una cualquiera. El umbral de 20 se fijó antes de comprobarlo. Sus 4 avisos desde 1997 (10-2001, 01-2008, 08-2011 y 03-2020) acabaron en positivo a 3 y 5 años, pero después del de 01-2008 la bolsa aún cayó un 48 %.</p>'
                               if cap_l else None, f"sentimiento {fmt(sent_ecy, 0)}"))
    with parte("Fila «Precio cerca de su media de 200 semanas»"):
        F_CONSULTA.append(fila_p("Precio cerca de su media de 200 semanas", pu_["ma200"],
                               f"{_rec(pu_['ma200'])}: el S&P 500 está un {fmt(abs(pu_['dist']), 1)} % {'por encima' if pu_['dist'] >= 0 else 'por debajo'} (cuenta a menos de un 5 %)"
                               if pu_["dist"] is not None else "sin dato: falta el precio del S&P 500",
                               '<p>El S&amp;P 500 ha estado a menos de un 5 % por encima de su media de 200 semanas (unos 4 años), o por debajo: la zona donde suelen formarse los suelos.</p>'
                               '<p>Comprobación (1998–2026): con la señal, resultado ideal el 66 % de las semanas frente al 54 % de una cualquiera; S&amp;P 500 +44 % a 3 años frente a +31 %.</p>',
                               _con_signo(pu_["dist"]) if pu_["dist"] is not None else None))
    with parte("Fila «Crédito girando a la baja desde un pico»"):
        F_CONSULTA.append(fila_p("Crédito girando a la baja desde un pico", None if comun["credito"] is None else bool(comun["credito"]),
                               _rec(comun["credito"]) if comun["credito"] is not None else "sin dato: falta el diferencial Baa",
                               '<p>El diferencial de los bonos Baa frente al Tesoro subió un 40 % o más sobre su mínimo del año anterior y ya ha bajado un 15 % desde ese pico, con su media de 4 '
                               'semanas por debajo de la de 13: el estrés empieza a remitir.</p><p>Comprobación (1998–2026): resultado ideal el 65 % de las semanas frente al 54 %; caídas de más del '
                               '10 % en los 12 meses siguientes, solo el 19 % de las veces.</p>'))
    with parte("Fila «VIX vuelve a contango»"):
        F_CONSULTA.append(fila_p("VIX vuelve a contango", None if comun["vix"] is None else bool(comun["vix"]),
                               f"{_rec(comun['vix'])} (VIX/VIX3M {fmt(comun['ratio_vix'], 2)})" if comun["vix"] is not None else "sin dato: falta el VIX o el VIX a 3 meses",
                               '<p>Tras estar invertido (VIX por encima del VIX a 3 meses: miedo inmediato), el VIX pasa dos semanas seguidas por debajo de 0,95 del VIX a 3 meses.</p>'
                               '<p>Comprobación (desde 2009): resultado ideal el 74 % de las semanas frente al 70 %; en pérdidas 12 meses después, el 6 %.</p>',
                               f"VIX/VIX3M {fmt(comun['ratio_vix'], 2)}" if comun["ratio_vix"] is not None else None))
    with parte("Fila «Tendencia (S&P 500 sobre su media de 40 semanas)»"):
        F_COMPRA.append(fila_p(reglas.TENDENCIA, bool(tend_ok) if dist40 is not None else None,
                               f"{_con_signo(dist40)} respecto a su media" if dist40 is not None else "sin dato: falta el precio del S&P 500", None,
                               _con_signo(dist40) if dist40 is not None else None, "si" if tend_ok and dist40 is not None else None))
    with parte("Fila «Hundimiento de la bolsa»"):
        _am = am_s or {"hundimiento": None}
        _hoy_a = (f"{fmt(_am['m50'], 0)} % de las empresas sobre su media de 50 sesiones y S&P 500 un {fmt(abs(_am['caida']), 1)} % bajo su máximo de 12 meses"
                  if _am.get("m50") is not None and _am.get("caida") is not None else None)
        F_COMPRA.append(fila_p(reglas.HUNDIMIENTO, _am["hundimiento"],
                               "sin dato: falta algún día de la amplitud o el precio del S&P 500" if _am["hundimiento"] is None else
                               (f"se dio el {_am['dia_h']:%d-%m-%Y}: {fmt(_am['m50_h'], 1)} % de las empresas sobre su media de 50 sesiones y S&P 500 un {fmt(abs(_am['caida_h']), 1)} % bajo su máximo de 12 meses. "
                                f"Cuenta durante {reglas.HUND_SEMANAS} semanas" if _am["hundimiento"] else f"no se ha dado en las últimas {reglas.HUND_SEMANAS} semanas")
                               + (f". En el último cierre de la semana, {_hoy_a}" if _hoy_a and not _am["hundimiento"] else ""),
                               f'<p>Cuenta si en algún cierre de las últimas {reglas.HUND_SEMANAS} semanas se dieron a la vez dos cosas: el {reglas.AMPLITUD} % o menos de las empresas del S&amp;P 500 sobre su media de 50 '
                               f'sesiones y el índice un {reglas.AMPLITUD_CAIDA} % o más por debajo de su máximo de 252 sesiones (un año de bolsa). Casi todo el mercado ha caído: así estaba el día de cada uno de los 21 suelos '
                               'de 1997 a 2025.</p>'
                               '<p><b>Se ha dado en todos los suelos, pero sola no basta:</b> en 2001 y en 2007 se dio más de 15 meses antes del suelo definitivo. Por eso, sin la recuperación, la puntuación no pasa de 49.</p>'
                               '<p>Comprobación (1998–2026): con la señal, resultado ideal el 59 % de las semanas frente al 54 % de una cualquiera.</p>' if _am["hundimiento"] is not None else None,
                               f"{fmt(_am['m50'], 1)} % de las empresas" if _am.get("m50") is not None else None))
    with parte("Fila «Recuperación tras el hundimiento»"):
        _am = am_s or {"recuperacion": None}
        _r0 = _am["recuperacion"]
        F_COMPRA.append(fila_p(reglas.RECUPERACION, _r0,
                               "sin dato: falta algún día de la amplitud o el precio del S&P 500" if _r0 is None else
                               f"el {_am['dia_r']:%d-%m-%Y} llegó al {fmt(_am['m50_r'], 1)} % de las empresas sobre su media de 50 sesiones, después del hundimiento del {_am['dia_h']:%d-%m-%Y}" if _r0 else
                               f"desde el hundimiento del {_am['dia_h']:%d-%m-%Y} no ha pasado del {fmt(_am['m50_r'], 1)} % de las empresas sobre su media de 50 sesiones; cuenta con el {reglas.ESCALONES[0][0]} %"
                               if _am.get("dia_r") is not None else "no ha habido hundimiento del que recuperarse",
                               f'<p>Después de un hundimiento, el {reglas.ESCALONES[0][0]} % o más de las empresas del S&amp;P 500 vuelve a estar sobre su media de 50 sesiones. Tiene que llegar en las {reglas.RECUP_SESIONES} sesiones siguientes (unos 6 '
                               f'meses), cuenta durante {reglas.RECUP_SEMANAS} semanas y otro hundimiento la anula.</p>'
                               '<p>Es la señal que separa un suelo de un rebote dentro de la caída: la subida alcanza a casi todas las empresas.</p>'
                               '<p>Comprobación (1998–2026): con el 85 %, resultado ideal el 76 % de las semanas frente al 54 % de una cualquiera; con el 80 %, solo el 66 %, y con el 75 %, el 62 %: por eso no cuentan.</p>' if _r0 is not None else None,
                               f"{fmt(_am['m50_r'], 1)} % de las empresas" if _am.get("m50_r") is not None else None))
    with parte("Fila «Liquidez»"):
        F_CONSULTA.append(fila_p("Liquidez", None if vc is None else vc == 1, txt_liq, det_liq, cif_liq, reg={1: "verde", 0: "ambar", -1: "rojo"}.get(vc)))
    with parte("Fila «Estrés de crédito extremo»"):
        F_CONSULTA.append(fila_p("Estrés de crédito extremo", extremo, txt_cred, det_cred, cif_cred))
    completa(F_COMPRA, reglas.SUELO)
    completa(F_CONSULTA, reglas.CONSULTA)
    # La suma, en los dos cálculos. Sin el suelo completo, la puntuación no pasa de 49 (o de 59, con el ECY por encima de 5)
    NADA = {"puntos": 0, "maximo": 100, "suma": 0, "suelo": None, "partes": dict.fromkeys(reglas.PESOS)}
    SUMA = NADA
    with parte("Puntuación, suma") as p_:
        _s, _techo = RESULTADO["senales"], am_s["techo"] if am_s and am_s["recuperacion"] is None else None
        SUMA = reglas.puntuar(_s, ecy, _techo)
        if doble("Puntuación, suma", [SUMA["puntos"], SUMA["maximo"], SUMA["suelo"]], [*verificacion.puntuar(_s, ecy, _techo)]) is None:
            raise ValueError("la suma de los puntos no sale igual en los dos cálculos")
    if p_.fallo:
        SUMA = NADA
    FALTA_S = []
    with parte("Fila «Valoración (ECY)»"):
        F_COMPRA.append(fila_p(reglas.VALORACION, None if ecy is None else "nivel",
                               f"ECY {fmt(ecy, 2, ' %')}{_cape_p}" if ecy is not None else "sin dato: falta el ECY de Shiller (ver el detector de fallos)",
                               f'<p>Puntos: {reglas.VALOR[0]} con un ECY por debajo de {reglas.u(reglas.ECY_MUY_CARA)}; {reglas.VALOR[1]}, de {reglas.u(reglas.ECY_MUY_CARA)} a {reglas.u(reglas.ECY_BARATA)}; '
                               f'{reglas.VALOR[2]}, por encima de {reglas.u(reglas.ECY_BARATA)}; {reglas.VALOR[3]}, por encima de {reglas.u(reglas.ECY_NO_VENDER)}.</p>'
                               '<p>Comprobación (1998–2026): resultado ideal el 11 % de las semanas con un ECY por debajo de 1,5; el 53 %, de 1,5 a 2,5; el 66 %, de 2,5 a 5, y el 90 % por encima de 5. Una cualquiera, el 54 %.</p>'
                               if ecy is not None else None, f"ECY {fmt(ecy, 2)}" if ecy is not None else None, "gris" if ecy is None else "rojo" if ecy < reglas.ECY_MUY_CARA else "ambar" if ecy <= reglas.ECY_BARATA else "verde", puntos="?" if ecy is None else reglas.valoracion(ecy)))
    with parte("Fila «Confirmación (tendencia o capitulación)»"):
        _t, _c, _p = RESULTADO["senales"].get(reglas.TENDENCIA), RESULTADO["senales"].get(reglas.CAPITULACION), SUMA["partes"][reglas.CONFIRMACION]
        F_COMPRA.append(fila_p(reglas.CONFIRMACION, None if _p is None else _p > 0,
                               "sin dato: falta la tendencia o la capitulación a largo" if _p is None else " y ".join(x for x, y in (("hay tendencia", _t), ("ha habido capitulación a largo", _c)) if y) or "no hay ni tendencia ni capitulación a largo",
                               '<p>Basta una de las dos señales de abajo; con las dos no da más puntos.</p>'
                               '<p>Comprobación (1998–2026), con el suelo completo: con tendencia, resultado ideal el 83 % de las semanas y S&amp;P 500 +17 % a 12 meses; con capitulación, el 100 % y +19 % (son pocos casos). '
                               'Una semana cualquiera, el 54 % y +10 %.</p>' if _p is not None else None))
    completa(F_COMPRA, reglas.PESOS)
    F_COMPRA.sort(key=lambda x: [reglas.VALORACION, reglas.HUNDIMIENTO, reglas.RECUPERACION, reglas.CONFIRMACION, reglas.TENDENCIA, reglas.CAPITULACION].index(x["nombre"]))
    F_CONSULTA.sort(key=lambda x: reglas.CONSULTA.index(x["nombre"]))
    with parte("Fila «Dólar (DXY)»"):
        if dxy_r is None:
            F_CONTEXTO.append(fila_p("Dólar (DXY)", None, "sin dato: falta el índice del dólar o su historia de 10 años"))
        else:
            _caro = dxy_r["estado"] == "caro"
            _sg2 = lambda x_: f"{fmt(abs(x_) * 100, 1)} % {'por encima' if x_ >= 0 else 'por debajo'}"
            F_CONTEXTO.append(fila_p(
                "Dólar (DXY)", "nivel", f"{dxy_r['estado']} desde {dxy_r['desde']:%m-%Y}: {fmt(dxy_r['cierre_mes'], 2)} a fin de {dxy_r['mes']:%m-%Y}, un {_sg2(dxy_r['dist'])} de su media de 10 años "
                                        f"({fmt(dxy_r['media'], 2)})",
                f'<p>Decide a qué fondo va el dinero nuevo de indexación: caro, al ACWI; barato, al S&amp;P 500. Pasaría a {"barato" if _caro else "caro"} si un cierre de mes queda por '
                + (f'debajo de {fmt(dxy_r["umbral_barato"], 2)}' if _caro else f'encima de {fmt(dxy_r["umbral_caro"], 2)}')
                + f' (5 % {"bajo" if _caro else "sobre"} la media). Último dato ({dxy_r["fecha_hoy"]:%d-%m-%Y}): {fmt(dxy_r["hoy"], 2)}, un {_sg2(dxy_r["dist_hoy"])}.</p>'
                '<p>Comprobación (07-1990 a 10-2026, 100 € al mes, bolsa de EE. UU. y del mundo de Kenneth French): 408.964 € con la regla y 393.200 € repartiendo a medias. Son solo 3 cambios de '
                'estado en 31 años, y de 2014 a 2024 decía ACWI y ganó el S&amp;P 500.</p>'
                f'<p class="nota">Fuente: {e(DXY_INFO.get("fuente") or "copia guardada hoy")}.</p>', fmt(dxy_r["hoy"], 2), "azul", dxy_r["estado"]))
    with parte("Fila «Capitulación a corto»"):
        F_CONTEXTO.append(fila_p("Capitulación a corto", bool(sc) if cap_c else None, f"{cap_c['n']} de 8 indicios (salta con 6)" if cap_c else "sin dato",
                                 None, f"{cap_c['n']} indicios" if cap_c else None))
    completa(F_CONTEXTO, ("Dólar (DXY)", "Capitulación a corto"))
    # ===== LO QUE DECIDE LA ORDEN DEL MES (reglas.DATOS), con el cierre del último viernes. Cada cifra sale también, por otro camino, de verificacion.py: la que no coincide hoy no decide
    SUELO = SUMA["suelo"]                                         # ¿suelo completo? (hundimiento, recuperación y confirmación)
    D, MD = {**dict.fromkeys(reglas.DATOS), "ecy": ecy}, dict.fromkeys(("sahm", "infla", "nivel_i", "curva", "dist40", "fase", "fed"))
    COL_NIVEL = {"burbuja": "rojo", "muy cara": "rojo", "cara": "ambar", "intermedia": "gris", "barata": "verde", "muy barata": "verde"}
    mes_cape = NIVEL = PELIGRO = sahm_s = None
    sahm_dudosa = False
    with parte(DECIDEN["cape"]):
        _c, _m = cape_al_viernes(sh, BRUTO.get("SPY"), ULTIMO_VIERNES)
        _v, _tramo = VERIF.get("cape"), lambda x: sum(x >= u_ for u_ in (reglas.CAPE_CARA, reglas.CAPE_MUY_CARA))
        if _c is not None and _v is not None and abs(_c / _v - 1) <= 0.01 and _tramo(_c) == _tramo(_v):      # el segundo sale del ECY publicado, que viene redondeado
            _v = _c
        _marg = (sh.attrs.get("margen") or 0) if sh is not None else 0
        if _c is not None and any(abs(100 / _c - 100 / u_) <= _marg for u_ in (reglas.CAPE_CARA, reglas.CAPE_MUY_CARA)) and _marg:
            AVISOS.append((DECIDEN["cape"], f"cálculo propio {fmt(_c, 1)}, demasiado cerca de un umbral para fiarse", "SIN DATO"))
            _c = None
        D["cape"], mes_cape = doble(DECIDEN["cape"], _c, _v, lambda x: fmt(x, 1)), _m
    with parte(DECIDEN["paro"]):
        sahm_s = fr.get("SAHMREALTIME")
        _s = doble(DECIDEN["paro"], float(sahm_s.iloc[-1]) if sahm_s is not None and len(sahm_s) else None, VERIF.get("sahm"), _f2)
        # si hoy viene de la segunda fuente (BLS), su cifra puede diferir hasta SAHM_MARGEN: cerca del umbral no dice ni sí ni no
        sahm_dudosa = bool(_s is not None and SEGUNDA_IDS.get("SAHMREALTIME") and abs(_s - reglas.SAHM) <= SAHM_MARGEN)
        MD["sahm"], D["paro"] = _s, None if _s is None or sahm_dudosa else _s >= reglas.SAHM
    with parte(DECIDEN["inflacion"]):
        _a, _b = subida_inflacion(fr.get("CPIAUCSL"))
        if doble(DECIDEN["inflacion"], _a, VERIF.get("infla"), _f2) is not None and doble(DECIDEN["inflacion"], _b, VERIF.get("nivel"), _f2) is not None:
            MD["infla"], MD["nivel_i"], D["inflacion"] = _a, _b, reglas.alarma_inflacion(_a, _b)
    with parte(DECIDEN["curva"]):
        MD["curva"] = doble(DECIDEN["curva"], curva_minima(fr.get("T10Y3M"), sh["GS10"] if sh is not None and "GS10" in sh else None, ULTIMO_VIERNES), VERIF.get("curva"), _f2)
        D["curva"] = None if MD["curva"] is None else MD["curva"] < 0
    with parte(DECIDEN["bajo"]):
        MD["dist40"] = doble(DECIDEN["bajo"], None if dist40 is None else float(dist40), VERIF.get("dist40"), _f2)
        D["bajo"] = None if MD["dist40"] is None else not tend_ok
    with parte(DECIDEN["fed"]):
        MD["fed"] = doble(DECIDEN["fed"], balance_fed(fr.get("WALCL")), VERIF.get("fed"), _f2)
        D["fed"] = reglas.senal_fed(MD["fed"], MD["nivel_i"])
    # Y el sí o el no de cada cosa, el tramo de la bolsa y el peligro, también en los dos
    def segundo_si_no(k_):
        return doble(DECIDEN[k_], D[k_], (VERIF.get("decide") or {}).get(k_), lambda x: x if isinstance(x, str) else "sí" if x else "no")
    for k_ in ("paro", "inflacion", "curva", "bajo", "fed"):
        D[k_] = intento(f"Doble cálculo de {DECIDEN[k_]}", segundo_si_no, k_)
    with parte(DECIDEN["fase"]):                                 # con las alarmas de cada semana; la de esta, la de hoy
        _sem = spy_pr.dropna() if spy_pr is not None else None
        if _sem is not None and len(_sem):
            _al = alarmas_por_semana(_sem.index, fr.get("SAHMREALTIME"), fr.get("CPIAUCSL"), fr.get("T10Y3M"), sh["GS10"] if sh is not None and "GS10" in sh else None, SAHM_MARGEN if SEGUNDA_IDS.get("SAHMREALTIME") else 0.0)
            _al[-1] = tuple(D[k_] for k_ in reglas.ALARMAS)
            _fa = fase_del_sp(_sem, _al, panel_por_semana(am_d, am_pr, BRUTO.get("SPY"), _sem.index))
            if _fa and _fa["fase"] and all(doble(f"{DECIDEN['fase']}, {k_}", _fa[k_], VERIF.get(k_), _f2) is not None or _fa[k_] is None for k_ in ("caida", "subida")):
                MD["fase"], D["fase"] = _fa, _fa["fase"]
        D["fase"] = intento(f"Doble cálculo de {DECIDEN['fase']}", segundo_si_no, "fase")
    with parte("Cómo de cara está la bolsa y peligro") as p_:
        NIVEL, PELIGRO = reglas.nivel(D), reglas.peligro(D)
        if (NIVEL, PELIGRO) != verificacion.situacion(D):
            NO_COINCIDE.append(("Cómo de cara está la bolsa y peligro", f"uno da {NIVEL}, {PELIGRO} y el otro, {verificacion.situacion(D)}"))
            raise ValueError("los dos cálculos no dan lo mismo")
    if p_.fallo:
        D, NIVEL, PELIGRO = dict.fromkeys(reglas.DATOS), None, None
    with parte("Fila «Cómo de cara está la bolsa»"):
        F_DECIDE.append(fila_p("Cómo de cara está la bolsa", "nivel" if NIVEL else None, f"{tablero.NOMBRES[NIVEL] if NIVEL else 'sin dato'}: ECY {fmt(ecy, 2) if ecy is not None else 'sin dato'} y CAPE {fmt(D['cape'], 1) if D['cape'] is not None else 'sin dato'}",
                               '<p><b>El ECY</b> dice lo que ofrece la bolsa por encima del bono a 10 años; <b>el CAPE</b>, cuántas veces se paga el beneficio medio de 10 años. Los tramos, en el punto 2 de las INSTRUCCIONES.</p>'
                               '<p>Comprobación (1929–2026, siguiendo las reglas, S&amp;P 500 en dólares): sin mirar el CAPE, la rentabilidad sale casi igual (12,9 % al año en vez de 12,8 %), pero en la caída de 2022 se habría perdido un 23 % en vez de un 5 %.</p>',
                               f"ECY {fmt(ecy, 2)}, CAPE {fmt(D['cape'], 1)}" if ecy is not None and D["cape"] is not None else None, COL_NIVEL.get(NIVEL, "gris"), NIVEL or "gris"))
    with parte("Fila «S&P 500 frente a su media de 40 semanas»"):
        F_DECIDE.append(fila_p(DECIDEN["bajo"], "nivel" if D["bajo"] else D["bajo"], "sin dato: falta el precio del S&P 500" if MD["dist40"] is None else f"{'por debajo' if D['bajo'] else 'por encima'}: {_con_signo(MD['dist40'])}",
                               '<p>Por debajo, y con las alarmas que hacen falta, hay peligro (punto 3). Sola no vende nada: en 2010, 2011, 2015 y 2018 el S&amp;P 500 bajó de su media y volvió a subir.</p>' if MD["dist40"] is not None else None,
                               _con_signo(MD["dist40"]) if MD["dist40"] is not None else None, "rojo" if D["bajo"] else "si"))
    _al = lambda x: "ENCENDIDA" if x else "apagada" if x is False else "SIN DATO"
    _quita = lambda anual, peor: (f'<p>Comprobación (1929–2026, siguiendo las reglas, S&amp;P 500 en dólares): con las tres alarmas, 12,8 % al año y una caída máxima del −33 %; sin esta, {anual} y {peor}. '
                                  'Es un solo cálculo, y las reglas se eligieron mirando esos mismos años.</p>')
    with parte("Fila «Alarma del paro»"):
        _d = sahm_distancia(MD["sahm"])                           # lo que falta para que se encienda (petición del autor, 22-12-2026): solo informa
        F_DECIDE.append(fila_p(DECIDEN["paro"], "nivel" if D["paro"] else D["paro"], f"{_al(D['paro'])}: " + ("falta la regla de Sahm" if MD["sahm"] is None else
                               f"la calculada con el paro del BLS da {fmt(MD['sahm'], 2)}, a menos de {fmt(SAHM_MARGEN, 2)} de {reglas.u(reglas.SAHM)}, y la de FRED no se pudo descargar" if sahm_dudosa else
                               f"regla de Sahm, {fmt(MD['sahm'], 2)} ({sahm_s.index[-1]:%m-%Y}); se enciende con {reglas.u(reglas.SAHM)}" + (f". Para eso, el paro (media de 3 meses) tendría que subir al menos {fmt(_d, 2)} puntos" if _d is not None else "")),
                               '<p>La regla de Sahm compara la media de 3 meses del paro con su mínimo de los 12 meses anteriores. Con medio punto más, suele haber empezado una recesión.</p>' + _quita("12,6 %", "la misma caída máxima, pero en 2007–09 se habría perdido un 20 % en vez de un 3 %")
                               + '<p class="nota">Fuentes: <a href="https://fred.stlouisfed.org/series/SAHMREALTIME" target="_blank" rel="noopener">FRED, SAHMREALTIME</a>; '
                               '<a href="https://www.hamiltonproject.org/assets/files/Sahm_web_20190506.pdf" target="_blank" rel="noopener">Sahm (2019)</a>.</p>', f"Sahm {fmt(MD['sahm'], 2)}" if MD["sahm"] is not None else None, "rojo" if D["paro"] else None))
    with parte("Fila «Alarma de la inflación»"):
        F_DECIDE.append(fila_p(DECIDEN["inflacion"], "nivel" if D["inflacion"] else D["inflacion"], f"{_al(D['inflacion'])}: " + ("falta el IPC de EE. UU." if MD["infla"] is None else
                               f"la interanual ha {'subido' if MD['infla'] > 0 else 'bajado'} {fmt(abs(MD['infla']), 1)} puntos en {reglas.INFLA_MESES} meses, hasta el {fmt(MD['nivel_i'], 1)} % ({fr['CPIAUCSL'].dropna().index[-1]:%m-%Y}); "
                               f"se enciende si sube {reglas.u(reglas.INFLA)} y pasa del {reglas.INFLA_MIN} %"),
                               '<p>Una subida tan rápida de los precios suele traer subidas de tipos, como en 1973 y en 2022.</p>' + _quita("12,0 %", "−45 % (la caída de 1973–74 se habría sufrido entera)")
                               + '<p class="nota">Fuente: <a href="https://fred.stlouisfed.org/series/CPIAUCSL" target="_blank" rel="noopener">FRED, CPIAUCSL</a>.</p>', f"{_con_signo(MD['infla'], 1, '')} puntos" if MD["infla"] is not None else None, "rojo" if D["inflacion"] else None))
    with parte("Fila «Alarma de la curva de tipos»"):
        F_DECIDE.append(fila_p(DECIDEN["curva"], "nivel" if D["curva"] else D["curva"], f"{_al(D['curva'])}: " + ("falta la diferencia entre el bono a 10 años y la letra a 3 meses" if MD["curva"] is None else
                               f"lo más bajo en 12 meses, {fmt(MD['curva'], 2)} puntos (media de un mes entero); se enciende por debajo de cero"),
                               '<p>Es el interés del bono de EE. UU. a 10 años menos el de la letra a 3 meses. Lo normal es que el bono dé más. Cuando da menos, los inversores esperan que la economía se frene. Se recuerda durante 12 meses, porque la bolsa suele caer '
                               'cuando la curva ya ha vuelto a la normalidad.</p>' + _quita("11,8 %", "−50 %")
                               + '<p class="nota">Fuente: <a href="https://fred.stlouisfed.org/series/T10Y3M" target="_blank" rel="noopener">FRED, T10Y3M</a>, con la letra pasada a su tipo al descuento.</p>', f"{fmt(MD['curva'], 2)} puntos" if MD["curva"] is not None else None,
                               "rojo" if D["curva"] else None))
    with parte("Fila «Peligro»"):
        _n = reglas.hacen_falta(NIVEL, D["fase"] in reglas.EN_SUELO) if NIVEL else None
        F_DECIDE.append(fila_p("Peligro", "nivel" if PELIGRO else PELIGRO, ("sin dato" if PELIGRO is None else "HAY PELIGRO" if PELIGRO else "no hay") + f": S&P 500 {'sin dato' if D['bajo'] is None else 'por debajo de su media' if D['bajo'] else 'por encima de su media'}, "
                               f"{len(reglas.encendidas(D))} de 3 alarmas encendidas" + ("" if not NIVEL else f" ({reglas.NO_SE_VENDE[NIVEL]})" if _n is None else f"; {'hace falta 1' if _n == 1 else 'hacen falta 2'} con la bolsa {'en burbuja' if NIVEL == 'burbuja' else 'barata, si no hay suelo' if NIVEL == 'barata' else NIVEL}"),
                               '<p>Comprobación (1929–2026, siguiendo las reglas, S&amp;P 500 en dólares): sin vender por peligro, 12,0 % al año y una caída máxima del −45 %; vendiendo, 12,8 % y −33 %. Vendió cinco veces: 07-1937, 11-1967, 08 y 11-1973 y 05-2022. Con los datos semanales de esta web, desde 1998, también en 08-2007.</p>'
                               '<p>Con el CAPE en 30 o más basta una alarma. Así se ha encendido en tres épocas desde 1929. En 2000–02 y en 2022, la bolsa siguió cayendo (hasta un 41 % y un 20 % más). De marzo a mayo de 2025 fue una falsa alarma: bajó como mucho otro 10 % y un año después estaba un 19 % más arriba.</p>'
                               '<p>Con la bolsa barata y con suelo no se vende, aunque haya alarmas encendidas (punto 3). Desde 1929 solo se ha dado tres viernes, en mayo y junio de 2020: un año después, el S&amp;P 500 estaba entre un 41 y un 46 % más arriba.</p>', None, "rojo" if PELIGRO else None))
    with parte("Fila «Corrección, tendencia bajista y suelo»"):
        F_DECIDE.append(fila_p(DECIDEN["fase"], "nivel" if D["fase"] else None, f"{tablero.FASES.get(tablero.fase(D), 'Ni corrección ni tendencia bajista')}{', con desgaste' if tablero.desgaste(D) else ''}: {tablero.explica_fase(D, MD)}" if D["fase"] else "sin dato: falta el precio del S&P 500, o una alarma de la que depende",
                               '<p><b>Tendencia alcista.</b> Desde 1950, el 6 % de esas semanas acabó en tendencia bajista en los 6 meses siguientes. Con la tendencia alcista en duda, el 21 %: más del triple, pero cuatro de cada cinco veces no pasa nada. Solo informa.</p>'
                               '<p><b>Con desgaste.</b> La tendencia sigue siendo alcista, pero está encendida la alarma de la inflación o la de la curva de tipos. Desde 1950, el S&amp;P 500 cayó un 20 % desde su máximo antes de un año en el 25 % de esas semanas, y en el 8 % con las dos apagadas. '
                               'De 12 veces, acertó en 6 (1969, 1980, 1987, 2006, 2019 y 2020) y falló en 6. No es una orden: un año después, el S&amp;P 500 estaba de media un 9 % más arriba. La alarma del paro no sirve para esto. Tampoco el RSI, el MACD, sus divergencias ni un estancamiento: con ellos cae las mismas veces que sin ellos.</p>'
                               '<p><b>Hay dos clases de caída.</b> La corrección es la pequeña y acaba cuando está superada. La tendencia bajista es la grande y acaba con un suelo. Solo el suelo permite comprar con alguna alarma encendida, si la bolsa se ha abaratado (punto 6), y evita vender por peligro mientras siga barata (punto 3).</p>'
                               '<p><b>Corrección superada (S&amp;P 500, 1929–2026).</b> Se ha dado 21 veces antes de la de diciembre de 2026, y cuatro acabaron en tendencia bajista. Con la bolsa ya abaratada, un año después el S&amp;P 500 había subido más que ANTIFRÁGIL en 12 de 16. '
                               'Con la bolsa muy cara o en burbuja, solo en 1 de 4: acertó en 1998 y falló en 1999, 2000 y 2022. La otra, en 2023, fue un acierto con la bolsa intermedia.</p>'
                               '<p><b>Con alguna alarma encendida.</b> Hay 7 meses en que la corrección estaba superada, la bolsa se había abaratado y había alguna alarma. Comprar entonces salió mejor que esperar en 4 (1953, 1960, 1961 y 1991) y peor en 3 (1941, 1979 y 1980). '
                               'En toda la estrategia da lo mismo: 12,8 % al año de las dos maneras. Se espera por prudencia.</p>'
                               '<p><b>Tendencia bajista.</b> Desde 1929 se habría encendido 25 veces. En 23 la caída llegó al 20 %, y en 15 de ellas todavía quedaba un 10 % o más por caer. Las otras dos se quedaron cerca: 1949 (−19 %) y 2025 (−17 %).</p>'
                               '<p><b>Suelo.</b> Lo da la primera de dos señales. Una es la subida: un 15 % desde el cierre más bajo. La otra es el panel: después de ese cierre hay hundimiento y recuperación, el S&amp;P 500 supera su media de 40 semanas y hay como mucho una alarma encendida. '
                               'Desde 1950 habría habido 15 suelos, y 3 fueron falsos, porque antes de dos años el S&amp;P 500 cerró más abajo (11-2001, 01-2009 y 08-2022). El panel llegó antes que la subida en 2 de los buenos: 04-1958 y 12-2022.</p>'
                               '<p><b>Las dos señales juntas.</b> Desde 1950 coincidieron en 8 de los 12 suelos buenos y en ninguno de los 3 falsos. De 1929 a 1950 fallaron 5 de 11 veces (1934, 1939, 1940, 1947 y 1948). Por eso se compra en 2 meses en vez de en 3, y no de golpe.</p>'
                               '<p>Siguiendo las reglas, S&amp;P 500 en dólares: 12,8 % al año y una caída máxima del −33 %. Comprando en cuanto está barata, sin esperar al suelo, 11,4 % y −54 %. Las reglas se eligieron mirando esos mismos años. Antes de 1996, la amplitud del panel es la de los sectores de la bolsa.</p>',
                               None, {"alcista": "verde", "correccion": "ambar", "duda": "ambar", "bajista": "rojo", "suelo": "verde"}.get(tablero.fase(D), "gris"), tablero.fase(D) or D["fase"] or "gris"))
    with parte("Fila «Señal de la Fed»"):
        F_DECIDE.append(fila_p(DECIDEN["fed"], D["fed"], ("sin dato" if D["fed"] is None else "la da" if D["fed"] else "no la da") + ": " + ("falta el balance de la Fed" if MD["fed"] is None else
                               f"su balance ha {'crecido' if MD['fed'] >= 0 else 'bajado'} un {fmt(abs(MD['fed']), 1)} % en {reglas.FED_SEMANAS} semanas (hace falta un {reglas.FED} %)")
                               + "; " + ("falta la inflación" if MD["nivel_i"] is None else f"inflación interanual, {fmt(MD['nivel_i'], 1)} % (tiene que estar por debajo del {reglas.FED_INFLA} %)"),
                               '<p>Solo cuenta con tendencia bajista y con la bolsa barata: entonces adelanta el primer tercio de la compra, sin esperar al suelo. Nunca hace vender (punto 6).</p>'
                               '<p><b>Comprobación.</b> Con tendencia bajista solo se ha dado en dos crisis: el 26-12-2008, el 20-03-2009 y del 20-03 al 03-04-2020. Son muy pocos casos y siguiendo las reglas no cambia la rentabilidad desde 1929 (12,8 % al año con ella y sin ella). '
                               'En septiembre de 2008 el balance también creció, pero la inflación estaba en el 5,4 % y la bolsa cayó otro 46 %: por eso se pide la inflación baja.</p>'
                               '<p class="nota">Fuente: <a href="https://fred.stlouisfed.org/series/WALCL" target="_blank" rel="noopener">FRED, WALCL</a>.</p>', f"{_con_signo(MD['fed'], 1)}" if MD["fed"] is not None else None,
                               None if D["fed"] is None else "si" if D["fed"] else "no"))
    completa(F_DECIDE, ("Cómo de cara está la bolsa", DECIDEN["bajo"], DECIDEN["paro"], DECIDEN["inflacion"], DECIDEN["curva"], "Peligro", DECIDEN["fase"], DECIDEN["fed"]))
    # ---- Valoración: la tarjeta con el detalle (lo que decide ya está arriba, en el tablero)
    f_ecy = f"{fecha_ecy:%m-%Y}" if fecha_ecy is not None else "sin fecha"
    card_v = tarjeta_rota("Valoración")
    with parte("Tarjeta de valoración"):
        _cape_v = lambda col, desde=None: (lambda s_: (float(s_.iloc[-1]), float((s_ <= s_.iloc[-1]).mean() * 100), s_.index[0].year) if len(s_) else None)(
            sh[col].dropna()[lambda x_: x_.index <= fecha_ecy]) if sh is not None and col in sh and fecha_ecy is not None else None
        c1_, c2_ = _cape_v("CAPE"), _cape_v("CAPE_TR")
        _cp = lambda c_: f"{fmt(c_[0], 1)}<br><span class='nota'>percentil {fmt(c_[1], 0)} desde {c_[2]}</span>" if c_ else "sin dato"
        filas_v = [("ECY", f"<b>{fmt(ecy, 2, ' %')}</b>" if ecy is not None else "sin dato", fmt(em["ecy"], 2, " %") if em is not None else "sin dato"),
                   ("CAPE al precio del viernes", f"<b>{fmt(D['cape'], 1)}</b>" if D["cape"] is not None else "sin dato", "—"),
                   ("CAPE del mes", _cp(c1_), (f"{fmt(cm['cape'], 1)}<br><span class='nota'>percentil {fmt(cm['percentil'], 0)} desde 1980</span>") if cm is not None else "sin dato"),
                   ("CAPE total return", _cp(c2_), "—"),
                   ("Dato de", fd(f_ecy) if ecy is not None else "—", fd(f"{cm['fecha']:%m-%Y}") if cm is not None else "—")]
        det_v = [("Cómo se calcula el ECY", f"1/CAPE menos la rentabilidad real del bono de EE. UU. a 10 años. CAPE: precio del S&P 500 entre la media de sus beneficios reales de 10 años "
                  f"({fmt(cape, 1)} → {fmt(100 / cape if cape else None, 2, ' %')}). Rentabilidad real: la del bono menos la inflación media de los 10 años anteriores. "
                  + ((sh.attrs.get("ecy_como") or "Calculado por esta web con los datos de Shiller (su archivo no trae hoy la columna del ECY), ") if sh is not None and sh.attrs.get("ecy_propio")
                     else "Cifra publicada por Shiller (shillerdata.com), ") + "mensual."),
                 ("CAPE al precio del viernes", "Es el que decide. El CAPE de Shiller del último mes terminado" + (f" ({mes_cape:%m-%Y})" if mes_cape is not None else "") + ", por lo que ha cambiado el S&P 500 desde la media de ese mes hasta el viernes."),
                 ("Mundo: solo consulta", "CAPE de Siblis Research (3.000 empresas de países desarrollados y emergentes, EE. UU. incluido; a fin de mes). ECY con el mismo tipo real que usa Shiller"
                  + (f" ({fmt(em['real'], 2, ' %')} en {cm['fecha']:%m-%Y})" if em is not None else "") + ", para poder compararlos. Los tramos solo se han comprobado con el S&P 500."
                  + (f" Mediana del CAPE mundial desde 1980: {fmt(cm['mediana'], 1)}" + (f"; máximo {fmt(cm['alto'][0], 1)} ({_mes_en(cm['alto'][1])}); mínimo {fmt(cm['bajo'][0], 1)} ({_mes_en(cm['bajo'][1])})"
                     if cm.get("alto") and cm.get("bajo") else "") + "." if cm is not None else "")
                  + (f" En esa misma ventana, el CAPE del S&P 500 está en el percentil {fmt(em['pct_sp_1980'], 0)}." if em is not None and em.get("pct_sp_1980") is not None else ""))]
        card_v = (f'<div class="ind" id="ind-5"><div class="t"><b>Valoración</b>{i("ind_val")}</div><div class="v"><span class="etq {COL_NIVEL.get(NIVEL, "gris")}">{e(("BOLSA EN " if NIVEL == "burbuja" else "BOLSA ") + tablero.NOMBRES[NIVEL].upper() if NIVEL else "SIN DATO")}</span></div>'
                  + (f'<div class="medidor">{svg_medidor(ecy, 0, 7, [(reglas.ECY_MUY_CARA, ROJO), (reglas.ECY_BARATA, AMBAR), (7, VERDE)], marcas=[reglas.ECY_MUY_CARA, reglas.ECY_BARATA], izq="muy cara", der="barata")}</div>'
                     if ecy is not None else "")
                  + '<table class="val"><tr><th></th><th>EE. UU. (decide)</th><th>Mundo (consulta)</th></tr>' + "".join(f"<tr><td>{a_}</td><td>{b_}</td><td>{c_}</td></tr>" for a_, b_, c_ in filas_v) + '</table>'
                  '<div class="ev">La valoración explica buena parte de la rentabilidad a 10 años, pero no el momento (Campbell y Shiller, 1998): por eso se sale poco a poco, y para comprar no basta con que esté barata.</div>'
                  '<details><summary>Cómo se calcula</summary><table>' + "".join(f"<tr><td>{e(a_)}</td><td>{e(b_)}</td></tr>" for a_, b_ in det_v) + '</table></details></div>')

    filas_p, punt, punt_max, falta_c = [], 0, 100, "toda la puntuación"
    with parte("Puntuación") as p_:                               # solo informa: no decide nada (25-12-2026)
        filas_p = F_DECIDE + F_CONTEXTO + F_COMPRA + F_CONSULTA
        punt, punt_max = SUMA["puntos"], SUMA["maximo"]
        _sen = RESULTADO["senales"]
        FALTA_S = [n_ for n_, y in (("la valoración (ECY)", ecy), ("el hundimiento", _sen.get(reglas.HUNDIMIENTO)), ("la recuperación", _sen.get(reglas.RECUPERACION))) if y is None]
        FALTA_S += [n_ for n_, k_ in (("la tendencia", reglas.TENDENCIA), ("la capitulación a largo", reglas.CAPITULACION)) if _sen.get(k_) is None and SUMA["partes"][reglas.CONFIRMACION] is None]
        falta_c = (", ".join(FALTA_S) or "la suma de los puntos") if punt_max > punt else ""
    if p_.fallo:
        punt, punt_max, falta_c = 0, 100, "toda la puntuación"
    # Qué ha cambiado frente a la foto de hace al menos 6 días: primero lo que cambia de estado; después, solo las cifras
    PALABRA = {"Liquidez": {"verde": "favorable", "ambar": "neutral", "rojo": "desfavorable"}, "Valoración (ECY)": {"verde": "barata", "ambar": "cara", "rojo": "muy cara"},
               **{DECIDEN[k_]: {"rojo": "encendida", "no": "apagada"} for k_ in ("paro", "inflacion", "curva")}, DECIDEN["bajo"]: {"rojo": "por debajo", "si": "por encima", "no": "por encima"},
               "Peligro": {"rojo": "sí", "no": "no"}, DECIDEN["fase"]: {**tablero.EN_PEQUENO, "normal": "ni corrección ni tendencia bajista"}, DECIDEN["fed"]: {"si": "la da", "no": "no la da"}}
    _pal = lambda n_, c_: PALABRA.get(n_, {}).get(c_) or {"compra": "se cumple", "si": "se cumple", "no": "no se cumple", "gris": "sin dato"}.get(c_, c_)
    foto = {}
    with parte("Foto del panel"):
        foto = {x["nombre"]: [x["reg"], x["txt"], x["cifra"]] for x in filas_p}
    cambios, cambios_cifra, ref_foto = [], [], None
    ruta_f = os.path.join(CARPETA_DATOS, "panel_fotos.json")
    try:
        fotos = json.load(open(ruta_f, encoding="utf-8")) if os.path.exists(ruta_f) else {}
        previas = sorted(k for k in fotos if pd.Timestamp(k) <= HOY - pd.Timedelta(days=6))
        if previas:
            ref_foto = previas[-1]
            for n_, (c_, _, z_) in foto.items():
                v0 = next((fotos[k][n_] for k in reversed(previas[-10:]) if n_ in fotos[k] and fotos[k][n_][0] != "gris"), None)
                if v0 is None or c_ == "gris":             # un dato que faltó ese día, o que falta hoy, no es un cambio de la señal
                    continue
                if v0[0] != c_:
                    cambios.append(f"{n_}: {_pal(n_, v0[0])} → {_pal(n_, c_)}")
                if len(v0) > 2 and v0[2] and z_ and v0[2] != z_:
                    cambios_cifra.append(f"{n_}: {v0[2]} → {z_}")
        fotos[f"{HOY:%Y-%m-%d}"] = foto
        fotos = {k: fotos[k] for k in sorted(fotos)[-60:]}
        os.makedirs(CARPETA_DATOS, exist_ok=True)
        txt_f = json.dumps(fotos, ensure_ascii=False, indent=0)
        with open(ruta_f, "w", encoding="utf-8") as f_f:
            f_f.write(txt_f)
    except Exception as ex:  # noqa
        AVISOS.append(("Panel de señales", f"no se pudo comparar con la semana anterior: {str(ex)[:80]}",
                       "SIN COMPARACIÓN con la semana anterior"))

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
        _01 = lambda x_: "" if x_ is None else int(bool(x_))
        fila_ = {"datos_hasta": f"{cierre_:%Y-%m-%d}", "leida": f"{AHORA_MADRID:%Y-%m-%d %H:%M}", "puntuacion": punt, "ecy": "" if ecy is None else round(float(ecy), 3),
                 "cape": "" if D["cape"] is None else round(D["cape"], 2), "tramo": NIVEL or "", "peligro": _01(PELIGRO), "suelo": _01(None if D["fase"] is None else D["fase"] in reglas.EN_SUELO), "fase": D["fase"] or "", "curva": "" if MD["curva"] is None else round(MD["curva"], 3)}
        for x_ in filas_p:
            n_a = "".join(ch_ for ch_ in unicodedata.normalize("NFKD", x_["nombre"].lower()) if ord(ch_) < 128)
            fila_["e_" + re.sub(r"[^a-z0-9]+", "_", n_a).strip("_")[:30]] = x_["reg"]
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
        _z = d_["tramo"] if "tramo" in d_ else pd.Series(index=d_.index, dtype=str)
        _uno = lambda c_: d_[c_] == "1" if c_ in d_ else pd.Series(False, index=d_.index)
        grupos_ = [("Todos los días registrados", d_["p"].notna()), ("Bolsa en burbuja o muy cara", _z.isin(["burbuja", "muy cara"])), ("Bolsa cara o intermedia", _z.isin(["cara", "intermedia"])),
                   ("Bolsa barata o muy barata", _z.isin(["barata", "muy barata"])), ("Con peligro", _uno("peligro")), *((x_, (d_["fase"] == k_) if "fase" in d_ else pd.Series(False, index=d_.index)) for k_, x_ in (("correccion", "En una corrección"), ("superada", "Con una corrección superada"), ("bajista", "Con tendencia bajista"))), ("Con suelo", _uno("suelo")),
                   (f"Puntuación de {reglas.NO_VENDER} o más", d_["p"] >= reglas.NO_VENDER), (f"Puntuación de menos de {reglas.NO_VENDER}", d_["p"] < reglas.NO_VENDER)]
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
        hay_v = any(c_[0] for _, _, cs_ in tab_v for c_ in cs_)
        n_t = f"{n_v} {'cierre registrado' if n_v == 1 else 'cierres registrados'} desde el {ini_v:%d-%m-%Y}"
        VIVO_TXT.append(f"REGISTRO DE ACIERTOS EN VIVO (lo que decía la web cada día frente a lo que hizo después el S&P 500 con dividendos): {n_t}."
                        + ("" if hay_v else f" Los primeros resultados, a partir del {prox_v:%d-%m-%Y}."))
        VIVO_HTML = f'<p><b>En vivo</b>{i("vivo")}: {con_fechas(n_t)}. '
        if not hay_v:
            VIVO_HTML += f'Los primeros resultados, a partir del {fd(format(prox_v, "%d-%m-%Y"))}.</p>'
        else:
            con_res = [(nom_, n_g, cs_) for nom_, n_g, cs_ in tab_v if any(c_[0] for c_ in cs_)]
            for nom_, n_g, cs_ in con_res:
                VIVO_TXT.append(f"  · {nom_} ({n_g} {'día' if n_g == 1 else 'días'}): " + " · ".join(
                    f"{etq_}: {fmt(100 * c_[1], 1, ' %')} de media, positivo el {fmt(100 * c_[2], 0, ' %')} ({c_[0]} casos)" for (etq_, _), c_ in zip(HOR_v, cs_) if c_[0]))
            VIVO_HTML += ('Con pocos casos no se puede concluir nada.</p><table><tr><th>Lo que decía la web</th><th>Días</th>' + "".join(f"<th>{etq_} después</th>" for etq_, _ in HOR_v) + '</tr>'
                          + "".join(f"<tr><td>{e(nom_)}</td><td>{n_g}</td>" + "".join(
                              (f"<td>{fmt(100 * c_[1], 1, ' %')}<br><span class='nota'>positivo {fmt(100 * c_[2], 0, ' %')} · {c_[0]} casos</span></td>" if c_[0] else "<td class='nota'>—</td>")
                              for c_ in cs_) + "</tr>" for nom_, n_g, cs_ in con_res) + '</table>')
    except Exception as ex_:
        VIVO_TXT = [f"REGISTRO DE ACIERTOS EN VIVO: no se pudo actualizar hoy ({str(ex_)[:120]})."]
        VIVO_HTML = f'<p><b>En vivo:</b> no se pudo actualizar hoy ({e(str(ex_)[:120])}).</p>'
        AVISOS.append(("Registro de aciertos en vivo", f"no se pudo actualizar: {str(ex_)[:80]}", "SIN ACTUALIZAR"))

    # ===== ÚLTIMA COMPROBACIÓN HISTÓRICA (la hace a mano el botón «Repetir la comprobación»: workflow comprobacion.yml)
    URL_COMP = "https://github.com/PabloJaca89/diagnosticador/actions/workflows/comprobacion.yml"
    COMP_TXT, COMP_HTML = [], ""
    try:
        cj_ = json.load(open(os.path.join(CARPETA_WEB, "comprobacion.json"), encoding="utf-8"))
        res_ = ("ATENCIÓN: " + " ".join(cj_["avisos"])) if cj_.get("avisos") else "todo en orden: ninguna señal que suma puntos ha dejado de funcionar."
        COMP_TXT.append(f"ÚLTIMA COMPROBACIÓN HISTÓRICA DE LAS SEÑALES: hecha el {cj_['hecha_txt']}, con datos hasta el cierre del "
                        f"{cj_['datos_hasta_txt']}: {res_} Detalle: https://pablojaca89.github.io/diagnosticador/comprobacion.html")
        COMP_HTML = (f'hecha el {con_fechas(cj_["hecha_txt"])}, con datos hasta el cierre del {con_fechas(cj_["datos_hasta_txt"])}: '
                     f'<span class="{"det-web mal" if cj_.get("avisos") else "det-web bien"}">{e(res_)}</span> '
                     '<a href="comprobacion.html">Ver la comprobación</a>.')
    except FileNotFoundError:
        COMP_TXT.append("ÚLTIMA COMPROBACIÓN HISTÓRICA DE LAS SEÑALES: todavía no se ha hecho ninguna con el botón.")
        COMP_HTML = 'todavía no se ha hecho ninguna con el botón.'
    except Exception as ex_:
        COMP_TXT.append(f"ÚLTIMA COMPROBACIÓN HISTÓRICA DE LAS SEÑALES: no se pudo leer ({str(ex_)[:80]}).")
        COMP_HTML = f'no se pudo leer la última ({e(str(ex_)[:80])}).'
    COMP_HTML = (f'<h2>¿Siguen funcionando las señales?</h2><p><b>Comprobación histórica</b>{i("comprobacion")}: ' + COMP_HTML
                 + f' <a href="{URL_COMP}" target="_blank" rel="noopener">Repetirla</a> <span class="nota">(en GitHub, con la sesión iniciada, pulsa dos veces «Run workflow»; tarda de 5 a '
                 '15 minutos y se puede hacer una vez al día).</span></p>' + VIVO_HTML)
    # ===== QUÉ TOCA AHORA: las reglas y sus textos están en reglas.py; aquí solo se le dan los datos de hoy
    # Sin la libreta de órdenes o sin las órdenes no se inventa nada: «NO SE PUEDE DECIDIR HOY»
    ruta_est, LIBRETA, ESTADO, ORDEN = os.path.join(CARPETA_DATOS, "estrategia.json"), None, None, None
    TOCA = [("Órdenes de hoy", reglas.FALTA, "No se han podido preparar por un error del programa (ver el detector de fallos). No muevas nada hasta que vuelvan.")]
    with parte("Órdenes de hoy"):
        LIBRETA, av_l = reglas.leer_libreta(ruta_est)
        if av_l:
            AVISOS.append(("Libreta de órdenes", av_l, "SE USA LA COPIA"))
        LIBRETA = reglas.apuntar(LIBRETA, ULTIMO_VIERNES, D)
        ESTADO = LIBRETA["estado"]
        ORDEN, TOCA = reglas.orden_del_mes(HOY, ULTIMO_VIERNES, D, ESTADO), reglas.que_toca(HOY, ULTIMO_VIERNES, D, ESTADO, dxy_r["estado"] if dxy_r else None, sc)      # las dos o ninguna
    RESULTADO.update(datos=D, medidas=MD, tramo=NIVEL, peligro=PELIGRO, ecy=ecy, punt=punt, punt_max=punt_max, suelo=SUELO, falta_c=falta_c, dolar=dxy_r["estado"] if dxy_r else None,
                     corto=sc, toca=TOCA, orden=ORDEN, estado=ESTADO, verif=VERIF, viernes=ULTIMO_VIERNES, hoy=HOY)
    if ESTADO is not None:
        intento("Libreta de órdenes, guardada", reglas.guardar_libreta, ruta_est, LIBRETA)
    # Si un dato de la decisión no viene hoy de su fuente habitual, se dice junto a las órdenes (el resto, en el detector de fallos)
    OJO = []
    with parte("Datos de las órdenes que no vienen de su fuente"):
        OJO = [f"{n_}: hoy no se pudo descargar; copia guardada del {f_:%d-%m-%Y}, comprobado que sigue siendo el dato vigente" for n_, f_ in COPIAS.items() if _decide(n_)]
        OJO += [f"{n_}: hoy no se pudo descargar; {f_}" + (f". {d_[0].upper()}{d_[1:]}" if d_ else "") for n_, (f_, d_) in SEGUNDAS_USADAS.items() if _decide(n_)]
    col_pt = "rojo" if punt < 15 else "gris" if punt < 35 else "amarillo" if punt < reglas.NO_VENDER else "verde" if punt < reglas.COMPRA else "verdeint"
    SIN_T = "sin dato"
    with parte("Suelo completo"):
        _sen, _p = RESULTADO["senales"], SUMA["partes"]
        _no = [x for x, y in (("hundimiento", _p[reglas.HUNDIMIENTO]), (f"recuperación (el {reglas.ESCALONES[-1][0]} % de las empresas)", _p[reglas.RECUPERACION]), ("confirmación", _p[reglas.CONFIRMACION])) if y == 0]
        _tope = reglas.COMPRA - 1 if ecy is not None and ecy > reglas.ECY_NO_VENDER else reglas.NO_VENDER - 1
        SIN_T = ("sí: hundimiento, recuperación y confirmación a la vez." if SUELO else "hoy no se puede saber." if SUELO is None else
                 f"no. Falta: {', '.join(_no)}. Sin él, la puntuación no pasa de {_tope}" + (f" (las señales suman {SUMA['suma']})." if SUMA["suma"] > punt else "."))
    # El tablero (tablero.py): arriba, UNA orden; debajo, las tres preguntas que la deciden
    with parte("Estilo del tablero", H, ""):
        H.append(f"<style>{tablero.CSS}</style>")
    with parte("Qué toca ahora", H, TOCA_ROTA):
        H.append(tablero.orden(ORDEN, TOCA, "; ".join(OJO)) if ORDEN else TOCA_ROTA)
    MAS = {}
    with parte("Explicaciones de las tarjetas"):
        _expl = {x["nombre"]: x for x in F_DECIDE}
        _hoy = lambda n_: f'<p><b>Hoy.</b> {con_fechas(reglas.may(_expl[n_]["hoy"]))}.</p>'      # con la fecha de cada dato
        MAS = {"nivel": _expl["Cómo de cara está la bolsa"]["det"], "peligro": _expl["Peligro"]["det"], "fase": _expl[DECIDEN["fase"]]["det"],
               **{k_: (_hoy(DECIDEN[k_]) if k_ != "bajo" or D[k_] is None else "") + _expl[DECIDEN[k_]]["det"] for k_ in ("bajo", "paro", "inflacion", "curva", "fed")}}
    with parte("Las tres preguntas", H, '<p class="nota"><b>Las tres tarjetas (cómo de cara está la bolsa, peligro y compra):</b> hoy no se pueden enseñar (ver el detector de fallos).</p>'):
        H.append(tablero.tarjetas(D, MD, ESTADO, MAS))
    _tabla_p = lambda filas_, puntos: ('<table class="p-tabla"><tr><th>Señal</th>' + ('<th>Puntos</th>' if puntos else '') + '<th>Hoy</th></tr>' + "".join(x["html"] for x in filas_) + '</table>')
    # Lo que decide sale solo en las tarjetas, con su explicación al pulsar cada línea (petición del autor, 27-12-2026). Aquí, el dólar y lo que ha cambiado
    with parte("Panel de señales", H):
        H.append('<div class="panel-s">' + _tabla_p([x for x in F_CONTEXTO if x["nombre"] == "Dólar (DXY)"], False)
                 + (f'<p class="nota p-cambios"><b>Cambios desde el {fd(format(pd.Timestamp(ref_foto), "%d-%m-%Y"))}:</b> ' + (e(" · ".join(cambios)) if cambios else "ninguno de estado")
                    + (f'. En cifras: {e(" · ".join(cambios_cifra))}' if cambios_cifra else '') + '.</p>' if ref_foto else '') + '</div>')
    # Registro de órdenes: las de este viernes se añaden y ya no se tocan. Si el archivo está dañado, se dice y no se escribe encima
    REG = None
    with parte("Registro de órdenes", H, '<p class="nota"><b>Registro de órdenes:</b> hoy no se puede enseñar (ver el detector de fallos).</p>'):
        ordenes_ = registro.anotar(registro.leer(), ESTADO["historial"], ULTIMO_VIERNES, ecy, D["cape"], punt)
        sp_reg = W["SPY"].dropna() if W.get("SPY") is not None else None
        sp_reg = sp_reg[sp_reg.index <= ULTIMO_VIERNES] if sp_reg is not None else None
        REG = registro.filas(ordenes_, ESTADO, ULTIMO_VIERNES, D, sp_reg)
        H.append(registro.html_registro(REG, registro.antes(min([x["fecha"] for x in ordenes_] or [f"{HOY:%Y-%m-%d}"])), sp_reg))
        registro.guardar(ordenes_)
    with parte("Simulador", H):         # lo que el autor escribe en él no sale de su navegador
        H.append(simulador.html(simulador.datos(HOY, ULTIMO_VIERNES, D, dxy_r["estado"] if dxy_r else None, ESTADO, TOCA)))
    try:
        dudas_html, dudas_pregs = dudas.construir(HOY, D, MD, fecha_ecy, _cape_p, TOCA, ESTADO)
        dudas_html = "<style>" + dudas.CSS + "</style>" + dudas_html
    except Exception as ex:  # noqa
        dudas_html, dudas_pregs = "", []
        AVISOS.append(("Dudas de hoy", f"no se pudieron preparar: {str(ex)[:80]}", "NO SE PUDIERON PREPARAR"))
    with parte("INSTRUCCIONES"):
        H[0] = H[0].replace("<!--INSTRUCCIONES-->", reglas.instrucciones_html() + "<!--PERMANENTE-->" + dudas_html)
    with parte("INSTRUCCIONES de la permanente"):
        H[0] = H[0].replace("<!--PERMANENTE-->", reglas.permanente_html())
    with parte("Puntuación, panel", H):
        H.append(f'<details class="instr punt" id="puntuacion"><summary>PUNTUACIÓN: {punt} de 100 (solo información: no decide nada)</summary><div class="panel-s"><div class="p-punt"><div class="p-punt-n {col_pt}">{punt}<span>/100</span></div>'
                 f'<div><b>Puntuación</b>{i("puntuacion")}<br><span class="nota">{e(TRAMO_PUNT(punt))}</span>'
                 + (f'<br><b>Incompleta:</b> sin dato de {e(falta_c)} (podría llegar a {punt_max}).' if falta_c else '') + f'<br><b>Suelo completo:</b> {e(SIN_T)}</div></div>'
                 + _tabla_p(F_COMPRA, True) + '<h3 class="p-bloque">Señales de consulta: no dan puntos</h3>' + _tabla_p(F_CONSULTA, False)
                 + '<p class="nota">✔ se cumple · ✘ no se cumple · ● es así hoy · ? sin dato. Pulsa una fila con ⓘ para ver qué mide y qué se comprobó.</p></div></details>')
    H.append('<div class="inds">' + card_v + card_c + card_a + '</div>')
    H.extend(D_TEND)
    H.append(COMP_HTML)
    H.append("<!--DETECTOR-->")
    H.append('</section>')
    # ===== PESTAÑA «MACRO Y CRÉDITO»
    H.append('<section id="t4" class="pest">')
    with parte("Datos de apoyo, página", H):
        H.append(bloques.detalle_html())

    VAR_META = {"Estrés de crédito: diferencial Baa − Tesoro 10 años (puntos)": "FRED:BAA10Y", "Cobre / oro": "TIINGO", "Dispersión (DSPX)": "CBOE:DSPX",
                "Correlación implícita (COR3M)": "CBOE:COR3M", "Equiponderado / capitalización (RSP/SPY)": "TIINGO"}
    VAR_META.update({FRED_SERIES[k]: "FRED:" + k for k in ("NFCI", "T10Y3M", "DFII10", "T10YIE")})
    H.append(f'<h2>Variables{i("variables")}</h2><table class="ord"><tr><th>Variable</th><th>Valor</th><th>Fecha del dato</th>'
             f'<th>Publicado</th><th>Estado{i("estado_datos")}</th><th>Percentil histórico</th><th>Cambio reciente</th></tr>')
    for v in macro:
        with parte(f"Fila de {v['nombre']}", H, ""):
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
                     f'<td>{fmt(v["nivel"], 0)} <span class="nota">desde {fd(v["desde"])}</span></td><td>{"+" if round(v["impulso"], 2) > 0 else ""}{fmt(v["impulso"], 2, unidad)} ({per})</td></tr>')
    H.append('</table>')
    with parte("Curvas de futuros de materias primas", H):
        if curvas_mp:
            con_p_mp = len(h_mp) > 1 and (h_mp.index[-1] - h_mp.index[0]).days >= 3 * 365      # sin percentil con menos de 3 años de historia (criterio del autor)
            fte_mp = {}
            CORTO_MP = lambda t_: t_.replace("Petróleo ", "").replace("Gas natural", "Gas")
            H.append(f'<h2>Curvas de futuros de materias primas{i("curvas_mp")}</h2>'
                     '<table><tr><th>Materia</th><th>1.<sup>er</sup> vencimiento</th><th>A unos 12 meses</th><th>Diferencia</th>'
                     '<th>Estructura</th><th>Renovación a 12 meses (si el contado no cambia)</th>' + ('<th>Percentil (histórico propio)</th>' if con_p_mp else '') + '</tr>')
            series_mp, max_m = [], 0
            for cl, *_ in MATERIAS_CURVA:
                if cl not in curvas_mp:
                    continue
                c, rs = curvas_mp[cl], curvas_mp[cl]["res"]
                hc = h_mp[cl].dropna() if cl in h_mp else pd.Series(dtype=float)
                fte_mp.setdefault((c["fuente"], f"{pd.Timestamp(c['fecha']):%d-%m-%Y}"), []).append(CORTO_MP(c["nombre"]))
                uni = e(c["unidad"])
                H.append(f'<tr><td>{e(c["nombre"])}</td><td>{etq_mes(rs["m1"])}: {fmt(rs["p1"], 2)} {uni}</td>'
                         f'<td>{etq_mes(rs["m12"])}: {fmt(rs["p12"], 2)} {uni}</td>'
                         f'<td>{_con_signo(rs["dif"])}</td><td><b>{rs["estado"]}</b></td><td>{_con_signo(rs["renov"])}</td>'
                         + (f'<td>{fmt(pct(hc), 0) if len(hc) else "—"}</td>' if con_p_mp else '') + '</tr>')
                pts_n = [((m.year - rs["m1"].year) * 12 + m.month - rs["m1"].month, (p / rs["p1"] - 1) * 100) for m, p in c["pts"]]
                pts_n = [(x, y) for x, y in pts_n if x <= 13]
                max_m = max(max_m, max(x for x, _ in pts_n))
                series_mp.append((CORTO_MP(c["nombre"]), COLOR_MATERIA.get(cl, "#555"), pts_n, False))
            H.append('</table>')
            H.append(svg_curvas(series_mp, [(k, "1.º" if k == 0 else f"+{k} m") for k in range(0, max_m + 1)], unidad=" %", ref=0))
            H.append('<p class="nota">Precio de cada vencimiento frente al primero, en %. Por encima de la línea discontinua, contango; por debajo, backwardation. Fuentes: '
                     + "; ".join(f'{", ".join(v_)}, {e(f_)}, {fd(d_)}' for (f_, d_), v_ in fte_mp.items()) + '.'
                     + ('' if con_p_mp or not len(h_mp) else f' El percentil saldrá con 3 años de datos ({fd(format(h_mp.index[0] + pd.DateOffset(years=3), "%m-%Y"))}).') + '</p>')
    H.append('</section>')

    # ===== GAMMA: qué se sabe hoy (mismas cifras en la web y en resumen.txt)
    def informe_gamma():
        """(filas de la tabla: fuente, cierre, gamma, percentil, sesión anterior · notas). Cada cifra, con el cierre al que se refiere."""
        bn = lambda v_: ("+" if v_ > 0 else "") + fmt(v_, 1)
        signo = lambda v_: "POSITIVA" if v_ > 0 else "NEGATIVA"
        fs_, L_, sg_sq, sg_il = [], [], None, None
        if sq_ok:
            gx_ = sq["gex"].dropna() / 1e9
            v_ = float(gx_.iloc[-1])
            sg_sq = 1 if v_ > 0 else -1
            fs_.append(("SqueezeMetrics", f"{gx_.index[-1]:%d-%m-%Y}", f"{signo(v_)}, {bn(v_)}", f"{fmt(pct(gx_), 0)} desde {gx_.index[0].year}",
                        f"{bn(float(gx_.iloc[-2]))}, percentil {fmt(pct(gx_.iloc[:-1]), 0)}" if len(gx_) > 1 else "—"))
        elif sq_sf:
            sg_sq = int(sq["signo_sf"].iloc[-1])
            fs_.append(("SquawkFlow (SqueezeMetrics, sin dato hoy)", f"{sq.index[-1]:%d-%m-%Y}, antes de la apertura", f"{signo(sg_sq)} (solo el signo)", "—", "—"))
        else:
            fs_.append(("SqueezeMetrics", "—", "SIN DATO HOY", "—", "—"))
        if ilv:
            v_ = ilv["gex_bn"]
            sg_il = 1 if v_ > 0 else -1
            f0_ = ilv_hist.index[ilv_hist.index < ilv["fecha"]]
            p0_ = ilv_hist.loc[f0_[-1], "pct1a"] if len(f0_) and f0_[-1] >= ilv["fecha"] - pd.Timedelta(days=4) else None
            fs_.append(("I ♡ VOL", f"{ilv['fecha']:%d-%m-%Y}", f"{signo(v_)}, {bn(v_)}", f"{ilv['pct1a']} del último año",
                        (bn(ilv["previo"]) + (f", percentil {int(p0_)}" if p0_ is not None and pd.notna(p0_) else "")) if ilv.get("previo") is not None else "—"))
        else:
            fs_.append(("I ♡ VOL", "—", "SIN DATO HOY", "—", "—"))
        hay = [x for x in (sg_sq, sg_il) if x is not None]
        efecto = {1: "positiva: los creadores de mercado, al cubrirse, amortiguan los movimientos de la bolsa", -1: "negativa: los creadores de mercado, al cubrirse, amplifican los movimientos de la bolsa"}
        if len(set(hay)) == 1:
            L_.append(("Las dos coinciden en que es " if len(hay) == 2 else "Es ") + efecto[hay[0]] + ".")
        elif hay:
            L_.append("No coinciden en el signo: cada una supone de forma distinta qué opciones tienen los creadores de mercado y ninguna es «la buena». Lo más útil es el percentil de cada una.")
        if ilv:
            v_, d7_, d30_ = ilv["gex_bn"], ilv.get("d7"), ilv.get("d30")
            t_ = []
            if ilv.get("racha"):
                n_ = ilv["racha"][1]
                t_.append(f"lleva {n_} {'sesión' if n_ == 1 else 'sesiones seguidas'} {'negativa' if ilv['racha'][0] == 'negative' else 'positiva'}")
            if d7_ is not None and d30_ is not None:
                t_.append(f"lo que vence en 7 días suma {bn(d7_)} y en 30 días, {bn(d30_)}")
            if ilv.get("spx") and ilv.get("flip"):
                d_ = 100 * (ilv["spx"] / ilv["flip"] - 1)
                t_.append(f"cambia de signo en {fmt(ilv['flip'], 0)} puntos del S&P 500 (el cierre, {fmt(ilv['spx'], 0)}, quedó "
                          + ("justo en ese nivel" if abs(d_) < 0.1 else f"un {fmt(abs(d_), 1)} % {'por debajo' if d_ < 0 else 'por encima'}") + ")")
            if t_:
                L_.append("I ♡ VOL: " + "; ".join(t_) + ".")
            if v_ < 0 and d7_ is not None and d7_ < 0 and abs(d7_) >= 0.3 * abs(v_):
                L_.append("Una parte grande de la gamma negativa vence en 7 días: después pesará menos.")
            # Vencimiento mensual que liquida a la apertura de la sesión siguiente (tercer viernes): I ♡ VOL ya no lo cuenta
            sig_ = ilv["fecha"] + pd.offsets.BDay(1)
            if sig_.weekday() == 4 and 15 <= sig_.day <= 21:
                L_.append(f"OJO: la cifra de I ♡ VOL ya no cuenta el vencimiento mensual que se liquida a la apertura del {sig_:%d-%m-%Y} (así lo explica la propia fuente). Contándolo, la gamma "
                          "de ese cierre era más negativa.")
        L_.append("Son cifras de ese cierre, no de hoy: de un día a otro pueden cambiar muchísimo. Cada fuente usa su método, así que no se comparan entre sí ni con las de los bancos "
                  "(Morgan Stanley, Goldman Sachs, JPMorgan…), que no son públicas.")
        L_.append("Solo consulta: en la comprobación histórica no sirvió como señal.")
        return fs_, L_
    try:
        GAMMA_F, GAMMA_L = informe_gamma()
    except Exception as ex_:  # noqa
        GAMMA_F, GAMMA_L = [], [f"No se pudo preparar hoy ({type(ex_).__name__}: {ex_})."]

    # ===== PESTAÑA 2: OPCIONES
    _sf = lambda t_: t_.replace("SquawkFlow", '<a href="https://squawkflow.com" target="_blank" rel="noopener">SquawkFlow</a>')      # enlace obligatorio por su licencia
    H.append('<section id="t2" class="pest">')
    with parte("Gamma", H):
        H.append(f'<h2 class="primero">Gamma de los creadores de mercado{i("gamma")}</h2>'
                 + ('<table><tr><th>Fuente</th><th>Cierre del</th><th>Gamma, mil M$ por cada 1 % que se mueve el S&amp;P 500</th><th>Percentil</th><th>Sesión anterior</th></tr>'
                    + "".join(f'<tr><td>{_sf(e(a_))}</td><td>{con_fechas(b_)}</td><td><b>{e(c_)}</b></td><td>{e(d_)}</td><td>{e(e_)}</td></tr>' for a_, b_, c_, d_, e_ in GAMMA_F)
                    + '</table>' if GAMMA_F else '')
                 + '<ul class="gamma-inf">' + "".join(f"<li>{con_fechas(x_)}</li>" for x_ in GAMMA_L) + '</ul>')
    with parte("Gráfica de la gamma", H):
        if sq_ok:
            H.append(svg_linea((sq["gex"].dropna() / 1e9).iloc[-250:], ref=0, color="#7a3fd1"))
            H.append('<p class="nota">SqueezeMetrics, mil M$ por cada 1 % de movimiento, último año.</p>')
    H.append('<div class="tarjetas">')
    with parte("DIX", H):
        if sq_ok:
            dx = sq["dix"].dropna()
            H.append(f'<div class="tarjeta"><div class="t">DIX (compras en mercados opacos){i("dix")}</div><div class="v">{fmt(100 * dx.iloc[-1], 1, " %")}</div>'
                     f'<div class="s">media de 10 días {fmt(100 * dx.iloc[-10:].mean(), 1, " %")} · percentil {fmt(pct(dx), 0)} desde 2011 · '
                     f'{fd(format(dx.index[-1], "%d-%m-%Y"))}</div></div>')
    with parte("SKEW", H):
        if "SKEW" in cb:
            sk = cb["SKEW"]
            sk1 = sk[sk.index >= sk.index[-1] - pd.Timedelta(days=365)]
            H.append(f'<div class="tarjeta"><div class="t">SKEW{i("skew")}</div><div class="v">{fmt(sk.iloc[-1], 0)}</div>'
                     f'<div class="s">percentil {fmt(pct(sk), 0)} histórico (desde {fd(sk.index[0].year)}) · {fmt(pct(sk1), 0)} último año · '
                     f'{fd(format(sk.index[-1], "%d-%m-%Y"))}</div></div>')
    vx_txt = None
    with parte("Curva de futuros del VIX", H) as p_:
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
    if p_.fallo:
        vx = vx_txt = None
    H.append('</div>')
    with parte("Gráfica de la curva de futuros del VIX", H):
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
                     f'1.<sup>er</sup> ÷ 2.º = {fmt(r12, 3)} · del 4.º al 7.º, {_con_signo(p47)}. <b>{e(est_v)}</b>; {txt_pct}'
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
            if len(ratio_v) >= 20:
                H.append(svg_historico(ratio_v.iloc[-260:], 1.0, "1 = plana", color="#7a3fd1"))
                H.append(f'<p class="nota">1.<sup>er</sup> ÷ 2.º vencimiento desde el {fd(format(ratio_v.index[0], "%d-%m-%Y"))}; por encima de 1, backwardation.</p>')

    with parte("Ratio put/call", H):
        if pc is not None and len(pc):
            con_p = (pc.index[-1] - pc.index[0]).days >= 3 * 365       # sin percentil con menos de 3 años de historia (criterio del autor)
            H.append(f'<h2>Ratio put/call{i("putcall")}</h2><table><tr><th>Tipo</th><th>Último</th><th>Media 5 días</th><th>Media 10 días</th>'
                     + ('<th>Percentil de la media de 10 días</th>' if con_p else '') + '</tr>')
            for col, nom in (("total", "Total"), ("acciones", "Acciones"), ("indices", "Índices"), ("spx", "S&P 500")):
                s = pc[col].dropna() if col in pc.columns else ()
                if not len(s):
                    continue
                m5, m10 = s.rolling(5).mean().dropna(), s.rolling(10).mean().dropna()
                H.append(f'<tr><td>{e(nom)}</td><td>{fmt(s.iloc[-1], 2)}</td><td>{fmt(m5.iloc[-1] if len(m5) else None, 2)}</td><td>{fmt(m10.iloc[-1] if len(m10) else None, 2)}</td>'
                         + (f'<td>{fmt(pct(m10), 0)}</td>' if con_p else '') + '</tr>')
            H.append(f'</table><p class="nota">Dato del {fd(format(pc.index[-1], "%d-%m-%Y"))}; historia propia desde {fd(format(pc.index[0], "%m-%Y"))}. Alto, mucha cobertura (miedo); bajo, '
                     'complacencia.' + ('' if con_p else f' El percentil saldrá con 3 años de datos ({fd(format(pc.index[0] + pd.DateOffset(years=3), "%m-%Y"))}).') + '</p>')
            if "acciones" in pc.columns:
                H.append(svg_linea(pc["acciones"].rolling(10).mean().dropna().iloc[-250:]))
                d10_ = pc["acciones"].rolling(10).mean().dropna().iloc[-250:]
                H.append(f'<p class="nota">Put/call de acciones, media de 10 días, desde el {fd(format(d10_.index[0], "%d-%m-%Y"))}.</p>' if len(d10_) else '')

    with parte("Posicionamiento", H):
        if cot_series:
            H.append(f'<h2>Posicionamiento (CFTC, semanal){i("cot")}</h2><table><tr><th>Mercado · grupo</th><th>Neto (% del interés abierto)</th>'
                     '<th>Cambio 4 semanas</th><th>Percentil 3 años</th><th>Fecha</th></tr>')
            for k, s in cot_series.items():
                s3 = s[s.index >= s.index[-1] - pd.Timedelta(days=3 * 365)]
                ch = s.iloc[-1] - s.iloc[-5] if len(s) > 5 else np.nan
                p3 = round(pct(s3))                       # lo que se resalta es lo que se lee
                cls = "extremo" if (p3 >= 90 or p3 <= 10) else ""
                H.append(f'<tr><td>{e(k)}</td><td>{fmt(s.iloc[-1], 1, " %")}</td><td>{_con_signo(ch, 1, "")}</td>'
                         f'<td class="{cls}">{fmt(p3, 0)}</td><td>{fd(format(s.index[-1], "%d-%m-%Y"))}</td></tr>')
            H.append('</table><p class="nota">Percentil de los últimos 3 años ≥ 90 o ≤ 10 = posicionamiento extremo (resaltado).</p>')
    H.append('</section>')

    # ===== PESTAÑA 3: CALENDARIO
    H.append('<section id="t3" class="pest">')
    H.append(f'<h2 class="primero">Blackout de recompras{i("blackout")}</h2>')
    with parte("Blackout de recompras", H):
        if bk:
            vier = [d for d in sorted(bk["curva"]) if d.weekday() == 4][:10]
            H.append(f'<p>{con_fechas(texto_blackout(bk))}</p><table><tr><th>Viernes</th>' + "".join(f'<th>{fd(format(d, "%d-%m"))}</th>' for d in vier)
                     + '</tr><tr><td>% del S&amp;P 500</td>' + "".join(f'<td class="{"extremo" if bk["curva"][d] >= 50 else ""}">{fmt(bk["curva"][d], 0, " %")}</td>' for d in vier) + '</tr></table>')
        else:
            H.append('<p>Sin dato: no se pudieron obtener las fechas de resultados (ver el detector de fallos).</p>')
    H.append('<h2>Próximos 120 días</h2><table><tr><th>Fecha</th><th>Evento</th><th>Tipo</th></tr>')
    dias_sem = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
    for d, t, c in eventos:
        with parte("Fila del calendario", H, ""):
            H.append(f'<tr><td>{fd(dias_sem[d.weekday()] + " " + format(d, "%d-%m-%Y"))}</td><td>{con_fechas(t)}</td>'
                     f'<td><span class="tipo">{e(c)}</span>{i(c)}</td></tr>')
    H.append('</table>' + ('' if eventos else '<p class="nota">Sin dato hoy (ver el detector de fallos).</p>'))
    _i1 = len(H)
    with parte("Estacionalidad y ciclo presidencial", H):
        if "meses" in est:
            nm = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
            H.append(f'<h3>Estacionalidad del S&amp;P 500 (desde {fd(est["desde"])}){i("estacionalidad")}</h3>'
                     '<table><tr><th>Mes</th><th>Media</th><th>Mediana</th><th>% meses positivos</th></tr>')
            for mes, fila in est["meses"].iterrows():
                marca = ' class="hoy"' if mes in (HOY.month, HOY.month % 12 + 1) else ""
                H.append(f'<tr{marca}><td>{nm[mes - 1]}</td><td>{fmt(fila["media"], 2, " %")}</td>'
                         f'<td>{fmt(fila["mediana"], 2, " %")}</td><td>{fmt(fila["positivos"], 0, " %")}</td></tr>')
            H.append('</table>')
            H.append(f'<h3>Ciclo presidencial (rentabilidad anual){i("ciclo")}</h3><table><tr><th>Año del ciclo</th><th>Media</th><th>Mediana</th><th>% años positivos</th></tr>')
            for nom, me, md, po in est["ciclo"]:
                marca = ' class="hoy"' if nom == est["anio_actual"] else ""
                H.append(f'<tr{marca}><td>{nom}</td><td>{fmt(me, 1, " %")}</td><td>{fmt(md, 1, " %")}</td><td>{fmt(po, 0, " %")}</td></tr>')
            H.append('</table>')
    with parte("Cambio de mes", H):
        if "cambio_mes" in est:
            a, b, desde = est["cambio_mes"]
            H.append(f'<p class="nota">Cambio de mes (último día + 3 primeros, desde {fd(desde)}): media diaria {fmt(a, 3, " %")} frente a {fmt(b, 3, " %")} el resto de días.{i("cambio_mes")}</p>')
    if len(H) > _i1:
        H[_i1:] = ['<details class="detalle"><summary>Estacionalidad y ciclo presidencial (curiosidad: no deciden nada)</summary>' + "".join(H[_i1:]) + '</details>']
    H.append('</section>')

    # ===== Estado de las fuentes
    # Los fallos ya están en el detector; aquí, la fecha y el estado de cada dato (y la fecha de los que no llevan estado propio)
    with parte("Estado de cada serie", H):
        H.append('<section class="fuentes">' + bloques.estado_html([(k_, f_) for k_, (f_, _) in sorted(FECHAS.items())
                                                                   if k_.startswith(("Ratio put/call", "Amplitud", "Posicionamiento", "Futuros"))]) + '</section>')

    # ===== DETECTOR DE FALLOS (petición del autor, 11-12-2026): parte inferior de la pestaña principal

    # ===== Resumen en texto (para lectura automática)
    _que = lambda x_: x_["txt"][2:] if x_ in F_DECIDE else {"✔": "SE CUMPLE", "✘": "no se cumple", "?": "SIN DATO"}.get(x_["txt"][0], "") + (": " if x_["txt"][0] != "●" else "") + x_["txt"][2:]
    R = [f"RESUMEN {HOY:%d-%m-%Y}"]
    with parte("Resumen en texto, órdenes", R, f"QUÉ TOCA AHORA: NO SE PUEDE DECIDIR HOY. {SIN_CALCULO}"):
        R.append(f"QUÉ TOCA AHORA ({(ORDEN or {}).get('titular', 'no se puede decidir hoy').upper()})")
        R += [f"  · {a_}: {b_}. {c_}" for a_, b_, c_ in TOCA] + [f"  · OJO: {x_}." for x_ in OJO]
    with parte("Resumen en texto, lo que decide", R, f"LO QUE DECIDE: {SIN_CALCULO}"):
        R.append(f"LO QUE DECIDE, con el cierre del {reglas.cierre(ULTIMO_VIERNES):%d-%m-%Y}")
        R += [f"  · {x_['nombre']}: {_que(x_)}" for x_ in F_DECIDE]
    with parte("Resumen en texto, puntuación", R, f"  · {SIN_CALCULO}"):
        R.append(f"PUNTUACIÓN (solo información: no decide nada): {punt}/100" + (f" (INCOMPLETA: sin dato de {falta_c}; podría llegar a {punt_max})" if falta_c else "") + f". {TRAMO_PUNT(punt)}")
        R.append(f"  · Suelo completo: {SIN_T}")
        R += [f"  · {x_['nombre']}: " + (f"{x_['pts']} puntos · " if x_['pts'] else "") + _que(x_) for x_ in F_COMPRA]
        R.append("  · Solo consulta, sin puntos: " + " | ".join(f"{x_['nombre']}: {_que(x_)}" for x_ in F_CONSULTA))
    with parte("Resumen en texto, registro de órdenes", R, "REGISTRO DE ÓRDENES: hoy no se puede enseñar."):
        R += registro.texto(REG)
    R.append("CONTEXTO")
    with parte("Resumen en texto, contexto", R, f"  · {SIN_CALCULO}"):
        R += [f"  · {x_['nombre']}: {_que(x_)}" for x_ in F_CONTEXTO] + [f"  · {_mundo[0].upper()}{_mundo[1:]}"]
    with parte("Resumen en texto, amplitud", R, f"  · {SIN_CALCULO}"):
        if amp_r:
            R.append(f"  · Amplitud del S&P 500 (cierre del {amp_r['fecha']:%d-%m-%Y}, {amp_r['fuente']}): {fmt(amp_r['m50'], 1, ' %')} de los valores "
                     f"sobre su media de 50 sesiones y {fmt(amp_r['m200'], 1, ' %')} sobre la de 200; S&P 500 desde su máximo de 12 meses, "
                     f"{_con_signo(amp_r['caida'], 1) if amp_r['caida'] is not None else 'sin dato'}. {amp_r['lect']}")
    with parte("Resumen en texto, Zweig", R, f"  · {SIN_CALCULO}"):
        R.append(f"  · Señal de Zweig (parte especulativa; no decide nada{f'; cierre del {zw['fecha']:%d-%m-%Y}' if zw and zw['media'] is not None else ''}): {'; '.join(x for x in texto_zweig(zw)[1:] if x)}")
    with parte("Resumen en texto, cambios", R, f"  · {SIN_CALCULO}"):
        if ref_foto:
            R.append(f"CAMBIOS DESDE EL {pd.Timestamp(ref_foto):%d-%m-%Y}: " + (" · ".join(cambios) if cambios else "ninguno de estado") + (". En cifras: " + " · ".join(cambios_cifra) if cambios_cifra else "") + ".")
    with parte("Resumen en texto, instrucciones", R, f"  · {SIN_CALCULO}"):
        R += reglas.instrucciones_txt()
    with parte("Resumen en texto, permanente", R, f"  · {SIN_CALCULO}"):
        R += reglas.permanente_txt()
    with parte("Resumen en texto, dudas", R, f"  · {SIN_CALCULO}"):
        if dudas_pregs:
            R += ["DUDAS DE HOY"] + [f"  · {p_} {r_}" for p_, r_ in dudas_pregs]
    with parte("Resumen en texto, tendencia", R, f"  · {SIN_CALCULO}"):
        if tend:
            R.append(f"Tendencia por motor (último cierre semanal de {mes_ref:%m-%Y}: {f_mes_real:%d-%m-%Y}; media de 10 meses + momentum 12 meses): alcista "
                     + (", ".join(x["t"] for x in en_t) or "ninguno") + " · mixta " + (", ".join(x["t"] for x in medias) or "ninguno")
                     + " · bajista " + (", ".join(x["t"] for x in fuera) or "ninguno")
                     + " · en euros: alcista " + (", ".join(x["t"] for x in en_t_eur) or "ninguno")
                     + " · mixta " + (", ".join(x["t"] for x in medias_eur) or "ninguno")
                     + " · bajista " + (", ".join(x["t"] for x in tend if x["est_eur"] == "BAJISTA") or "ninguno"))
    with parte("Resumen en texto, futuros del VIX", R, f"  · {SIN_CALCULO}"):
        if vx_txt:
            R.append(f"Curva de futuros del VIX: {vx_txt}")
    with parte("Resumen en texto, materias primas", R, f"  · {SIN_CALCULO}"):
        if curvas_mp:
            R.append("Curvas de futuros de materias primas: " + "; ".join(f"{c['nombre']}, {c['res']['estado']} ({_con_signo(c['res']['dif'])} a {c['res']['meses']} meses)"
                                                                           for c in curvas_mp.values()))
    R.append("GAMMA DE LOS CREADORES DE MERCADO (mil M$ por cada 1 % que se mueve el S&P 500; usar solo estas cifras y su fecha)")
    with parte("Resumen en texto, gamma", R, f"  · {SIN_CALCULO}"):
        R += [f"  · {a_}, cierre del {b_}: {c_}; percentil {d_}; sesión anterior, {e_}" for a_, b_, c_, d_, e_ in GAMMA_F] + [f"  · {x_}" for x_ in GAMMA_L]
    with parte("Resumen en texto, DIX", R, f"  · {SIN_CALCULO}"):
        if sq_ok:
            R.append(f"DIX (SqueezeMetrics, {sq.index[-1]:%d-%m-%Y}) {fmt(100 * sq['dix'].iloc[-1], 1, ' %')}")
    with parte("Resumen en texto, blackout", R, f"  · {SIN_CALCULO}"):
        R.append("Blackout de recompras (estimado empresa por empresa): " + (texto_blackout(bk) if bk else "sin datos (no se pudieron obtener las fechas de resultados)"))
    R.extend(VIVO_TXT)
    R.extend(COMP_TXT)
    # ===== DETECTOR DE FALLOS (petición del autor, 11-12-2026): parte inferior de la pestaña principal. Lo último, para que vea también lo que ha fallado al preparar la web
    det_html = det_txt = None
    with parte("Detector de fallos"):
        det_html, det_txt = detector_fallos(precios)
    if det_html is None:
        det_html, det_txt = detector_minimo()
    try:
        cupo_html, cupo_txt = consumo_fuentes()
    except Exception as ex_cu:  # noqa
        cupo_html, cupo_txt = "", f"CUPO QUE QUEDA EN LAS FUENTES: no se pudo calcular ({str(ex_cu)[:80]})"
    H[H.index("<!--DETECTOR-->")] = det_html[:det_html.rindex("</div>")] + cupo_html + "</div>"
    R.append(det_txt)
    if FALLOS_LARGOS.get("txt"):
        R.append(FALLOS_LARGOS["txt"])
    R.append(cupo_txt)
    TXT = ([f"DIAGNOSTICADOR DE MERCADOS · actualizado {AHORA_MADRID:%d-%m-%Y %H:%M} (hora peninsular)",
            "Web: https://pablojaca89.github.io/diagnosticador/",
            "AVISO PARA LA IA QUE LEA ESTO: si hoy es un día posterior a esa fecha, esto puede ser una copia antigua. Vuelve a leer la web con la fecha y la hora actuales al final de la dirección: https://pablojaca89.github.io/diagnosticador/?v=AAAAMMDDHHMM"]
           + R + [""] + list(intento("Resumen de los datos de apoyo", bloques.texto_resumen, defecto=["PANORAMA POR BLOQUES: sin dato hoy"])))
    txt_html = ''
    with parte("Resumen en texto dentro de la web"):
        txt_html = ('<details class="resumen-txt"><summary>Resumen completo en texto (para copiar o enviar)'
                    '</summary><pre>'
                    + con_fechas("\n".join(TXT)) + '</pre></details>')
    H[H.index("<!--RESUMEN_TEXTO-->")] = txt_html
    with open(os.path.join(CARPETA_WEB, "resumen.txt"), "w", encoding="utf-8") as f_t:
        f_t.write("\n".join(TXT) + "\n")

    H.append('<div id="modal" class="modal"><div class="caja"><button class="cerrar" aria-label="Cerrar">×</button>'
             '<h3 id="modal-t"></h3><div id="modal-c"></div></div></div>')
    with parte("Explicaciones ⓘ", H, '<script id="info-datos" type="application/json">{}</script>'):
        H.append('<script id="info-datos" type="application/json">' + info_json({html.unescape(x_) for x_ in re.findall(r'data-k="([^"]+)"', "".join(H))}) + '</script>')
    with parte("Gráfica en base 100", H, '<script id="b100-datos" type="application/json">null</script>'):
        H.append('<script id="b100-datos" type="application/json">'
                 + json.dumps(b100, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + '</script>')
    H.append(PIE.replace("<!--FALLOS_LARGOS-->", FALLOS_LARGOS["html"]))
    pagina = "".join(H)
    # Comprobación final automática de los textos publicados: si queda algún hueco (None, nan, «sin fecha»...) se avisa
    # arriba de la web y del resumen, para no dar por buena una frase rota
    probl = intento("Comprobación automática de los textos", comprobar_textos, pagina, "\n".join(TXT), defecto=[]) + [f"etiqueta sin cifra que la respalde: {x_}" for x_ in bloques.SIN_PRUEBA]
    probl += [f"no se pudo preparar: {n_}" for n_, _ in PARTES_ROTAS[len(DETECTADAS):]]          # lo que ha fallado después del detector
    if probl:
        aviso_t = "COMPROBACIÓN AUTOMÁTICA: hay textos con huecos o datos sin rellenar; no los des por buenos: " + " · ".join(probl)
        print(aviso_t)
        pagina = re.sub(r'<div class="(hoy toca[^"]*)">', lambda m_: f'<div class="{m_.group(1)}" style="border:2px solid #c0392b"><b>{e(aviso_t)}</b><br>', pagina, count=1)
        with open(os.path.join(CARPETA_WEB, "resumen.txt"), "w", encoding="utf-8") as f_t:
            f_t.write(aviso_t + "\n" + "\n".join(TXT) + "\n")
    with open(os.path.join(CARPETA_WEB, "index.html"), "w", encoding="utf-8") as f:
        f.write(pagina)
    if PRUEBA_SIN:
        with open("prueba_problemas.txt", "w", encoding="utf-8") as f_p:
            f_p.write("\n".join(probl))
    with parte("Registro de la ejecución"):       # la web ya está escrita
        print("\n".join(R))
        for n, m in ERRORES + PARTES_ROTAS:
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
html{background:var(--pagina);background-attachment:fixed;min-height:100%}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--f);background:transparent;margin:0 auto;padding:14px;max-width:1100px;font-size:15px;line-height:1.4}
header{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px}
h1{font-size:1.25em;margin:0}h2{font-size:1.05em;margin:22px 0 8px}h2.primero{margin-top:6px}
.fecha{color:var(--s);font-size:.85em}
.apariencia{font-size:.8em;color:var(--s)}.apariencia select{font-size:1em;border:1px solid var(--b);border-radius:6px;background:var(--panel);color:var(--f);padding:2px 4px}
.copiar-enlace{font:inherit;font-size:.92em;margin-left:6px;padding:5px 11px;border:1px solid var(--acento);border-radius:8px;background:none;color:var(--acento);cursor:pointer}
nav{display:flex;gap:6px;border-bottom:1px solid var(--b);margin-bottom:14px;flex-wrap:wrap}
nav button{border:0;background:none;padding:9px 14px;font-size:1em;cursor:pointer;color:var(--s);border-bottom:3px solid transparent}
nav button.activa{color:var(--f);border-bottom-color:var(--acento);font-weight:600}
.pest{display:none}.pest.activa{display:block}
table{border-collapse:collapse;width:fit-content;max-width:100%;font-size:.88em;display:block;overflow-x:auto;background:var(--panel);border-radius:8px}
th,td{padding:6px 8px;border-bottom:1px solid var(--b);text-align:left;white-space:nowrap}
th{background:var(--th);font-weight:600;cursor:default;white-space:normal;vertical-align:bottom;min-width:60px}
table.ord th{cursor:pointer}
td.extremo{background:#fff1ec;font-weight:700}
tr.hoy td{background:rgba(47,111,219,.12);font-weight:600}
.nota{color:var(--s);font-size:.82em;margin:6px 0}
b.si{color:#1f7a45}b.no{color:#b03a2e}b.medias{color:#b7791f}
.etq{display:inline-block;padding:2px 10px;border-radius:999px;color:#fff;font-size:.8em;font-weight:700;letter-spacing:.02em;margin:2px 4px 2px 0}
.etq.verde{background:#2e7d32}.etq.ambar{background:#c98a00}.etq.rojo{background:#c0392b}.etq.gris{background:#7d8794}.etq.azul{background:#2f6fdb}
.tipo{background:var(--th);border:1px solid var(--b);border-radius:6px;padding:1px 6px;font-size:.8em}
.tk{border-bottom:1px dotted currentColor;cursor:help}
.chip{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;vertical-align:baseline}
/* desplegables de la cabecera */
details.instr{flex-basis:100%;min-width:0;max-width:100%;box-sizing:border-box;background:var(--panel);border:1px solid var(--b);border-radius:8px;padding:6px 12px}
details.instr>summary{cursor:pointer;font-weight:700;letter-spacing:.04em}
details.instr h4{margin:12px 0 3px;font-size:1em}details.instr ul{margin:3px 0 6px;padding-left:20px}details.instr li{margin:3px 0}
details.instr table{margin:6px 0;display:block;max-width:100%;overflow-x:auto}@media(max-width:600px){details.instr table{font-size:.8em}details.instr td,details.instr th{padding:4px 5px}}
/* qué toca ahora y panel de señales */
.toca{background:var(--panel);border:1px solid var(--b);border-left:5px solid var(--acento);border-radius:12px;padding:8px 14px 6px;margin:6px 0 12px}.toca p{margin:4px 0 8px}
.p-tabla{display:table;width:100%;table-layout:auto;border-collapse:collapse;background:none}.p-tabla td,.p-tabla th{white-space:normal;padding:5px 6px;border-bottom:1px solid var(--b);text-align:left;vertical-align:top}
.toca-t{font-size:.95em}.toca-t tr:last-child td{border-bottom:0}.toca-t td:first-child{font-weight:600;width:21%}.toca-t td:nth-child(2){width:15%}
.t-si td:nth-child(2){color:#1f7a45}.t-si td{background:rgba(46,125,50,.09)}.t-falta td:nth-child(2){color:#c0392b}.t-mira td:nth-child(2){color:var(--acento)}.t-no td:nth-child(2){color:var(--s)}
.panel-s{background:var(--panel);border:1px solid var(--b);border-radius:12px;padding:10px 12px;margin:6px 0 12px}
.p-punt{display:flex;align-items:center;gap:12px;margin:0 0 8px}
.p-punt-n{font-size:2.2em;font-weight:800;color:#fff;border-radius:12px;padding:2px 12px;line-height:1.2;white-space:nowrap}
.p-punt-n span{font-size:.45em;font-weight:600;opacity:.85}.p-punt-n.rojo{background:#c0392b}.p-punt-n.gris{background:#7d8794}.p-punt-n.amarillo{background:#e0b000}.p-punt-n.verde{background:#43a047}.p-punt-n.verdeint{background:#1b5e20}
.p-bloque{margin:12px 0 2px;font-size:1em}.p-pts{white-space:nowrap!important;font-variant-numeric:tabular-nums;width:4.5em}.panel-s .p-tabla td:first-child{width:27%}
.p-ico{font-weight:700;display:inline-block;width:1.1em}
tr.p-no .p-ico,tr.p-gris .p-ico{color:#8a94a1}tr.p-si .p-ico,tr.p-verde .p-ico{color:#2e7d32}tr.p-rojo .p-ico{color:#c0392b}tr.p-ambar .p-ico{color:#c98a00}tr.p-azul .p-ico{color:var(--acento)}
tr.p-compra td{background:#d9f2df;font-weight:700}tr.p-compra .p-ico{color:#1b5e20}
.p-det summary{cursor:pointer;list-style:none}.p-det summary::-webkit-details-marker{display:none}
.p-det summary::after{content:" ⓘ";color:var(--acento);font-size:.9em}.p-det[open] summary::after{content:" ✕"}
.p-det p,.p-det ul{font-size:.92em;margin:6px 0;font-weight:400}.p-det ul{padding-left:18px}
.p-cambios{margin:8px 0 2px}
@media(max-width:600px){.toca-t tr{display:block;border-bottom:1px solid var(--b);padding:5px 4px}.toca-t tr:last-child{border-bottom:0}.toca-t td,.t-si td{display:inline;border:0;padding:0;background:none}
.toca-t td:nth-child(2){margin-left:6px}.toca-t td:last-child{display:block}.t-si{background:rgba(46,125,50,.09)}.panel-s .p-tabla td:first-child{width:36%}}
/* tarjetas */
.inds{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;margin-bottom:14px}
.ind{background:var(--panel);border:1px solid var(--b);border-radius:12px;padding:12px 14px}
.ind .v{font-size:1.2em;margin:4px 0}.ind .ev{font-size:.82em;color:var(--s);margin-top:6px}
.ind details{margin-top:6px;font-size:.82em}.ind table{font-size:.95em}.ind details td{white-space:normal;vertical-align:top}.ind details summary{cursor:pointer}
.val{display:table;width:100%;margin:4px 0}.val td,.val th{white-space:normal;vertical-align:top}.val td.nw{white-space:nowrap}
.medidor{text-align:center;margin:2px 0 6px}.medidor-svg{width:100%;max-width:220px;display:block;margin:0 auto}
.checks{list-style:none;margin:6px 0 4px;padding:0;font-size:.85em}.checks li{display:flex;align-items:center;gap:6px;padding:3px 0;border-bottom:1px dotted var(--b)}
.checks .cb{flex:0 0 16px;height:16px;border:1.5px solid #6b7a8c;border-radius:3px;display:inline-flex;align-items:center;justify-content:center;font-size:12px;line-height:1;background:#fff}
.checks li.on .cb{background:#2e7d32;border-color:#2e7d32;color:#fff}.checks li.on .cn{font-weight:600}.checks .cn{flex:1}.checks .cv{color:var(--s);white-space:nowrap;font-size:.95em}
.tarjetas{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px}
.tarjeta{background:var(--panel);border:1px solid var(--b);border-radius:10px;padding:10px 12px}
.tarjeta .t{font-size:.8em;color:var(--s)}.tarjeta .v{font-size:1.5em;font-weight:700;margin:2px 0}.tarjeta .s{font-size:.8em;color:var(--s)}
.gamma-inf{background:var(--panel);border:1px solid var(--b);border-radius:10px;padding:8px 12px 8px 28px;margin:6px 0 12px;font-size:.9em}.gamma-inf li{margin:3px 0}
details.detalle{margin:6px 0 10px}details.detalle>summary{cursor:pointer;font-weight:600}
.explica-tabla{background:var(--panel);border:1px solid var(--b);border-radius:10px;padding:8px 14px;margin:6px 0;font-size:.9em}
/* detector de fallos, cupo y pie */
.detector{border:2px solid #2e7d32;border-radius:10px;padding:8px 12px;margin:18px 0 6px;background:var(--panel)}.detector.mal{border-color:#c0392b;background:#fdf1ef}.detector.aviso{border-color:#d9a441}.detector.mal .det-orden{color:#b23421}.detector h2{margin:2px 0 6px}
.det-t{display:table;width:100%}.det-t td,.det-t th{white-space:normal;vertical-align:top;overflow-wrap:anywhere}
.det-t tr.fallo td:first-child{border-left:4px solid #8a94a1}.det-t tr.fallo.decide td:first-child{border-left-color:#c0392b}.det-t tr.copia td:first-child{border-left:4px solid #e0a100}.det-t tr.retraso td:first-child{border-left:4px solid #e67e22}
.det-web{margin:2px 0 6px}.det-web:empty{display:none}.det-web.mal{color:#c0392b}.det-web.bien{color:#2e7d32}.det-aviso{background:#c0392b;color:#fff;padding:8px 12px;text-align:center}.det-aviso a{color:#fff;text-decoration:underline}
.fuentes{margin-top:26px;border-top:1px solid var(--b);padding-top:6px;font-size:.88em}.fuentes summary{cursor:pointer}
.pie-web{margin:26px 0 12px;padding-top:10px;border-top:1px solid var(--b);font-size:.82em;color:var(--s)}
.largos{border:1px solid #d9a441;border-left:4px solid #d9a441;border-radius:8px;padding:6px 12px;margin:0 0 12px;font-size:1.1em;color:var(--f)}.largos ul{margin:4px 0;padding-left:20px}
/* gráficos */
.grafico{width:100%;max-width:760px;height:auto;display:block;margin:6px 0;background:var(--panel);border-radius:10px}
.mini{width:100%;max-width:760px;height:auto;display:block;background:var(--panel);border-radius:8px;margin-top:8px}
svg.historico{max-width:760px;width:100%;background:var(--panel);border-radius:8px}
.b100svg .etq2,.b100svg .ytk,.b100svg .fdt{font-size:12px!important}.grafico .etq2{font-size:10.5px;font-weight:600}.grafico .ytk,.grafico .tk{font-size:10.5px;fill:#56677a}
.grafico .fdt{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;font-size:10.5px;fill:var(--fd)}
.vista{display:flex;flex-wrap:wrap;align-items:center;gap:4px 14px;font-size:.88em;margin:2px 0 6px}.vista label{cursor:pointer;white-space:nowrap}
.vista select{font-size:1em;border:1px solid var(--b);border-radius:6px;background:var(--panel);color:var(--f);padding:2px 4px;max-width:100%}
.leyenda{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:.82em;margin:6px 0}.filtros{display:flex;flex-wrap:wrap;gap:4px 10px;font-size:.8em;margin:4px 0}
.b100-rank ol{columns:3 210px;column-gap:18px;margin:4px 0 6px;padding-left:24px;font-size:.84em}
.b100-rank .desde{opacity:.75;font-size:.92em}
.b100-rank li{break-inside:avoid;margin:1px 0}.b100-rank li.ref{font-weight:700}.b100-rank .v{font-variant-numeric:tabular-nums;font-weight:600}
.b100-cor{margin:8px 0}.b100-cor h3{margin:8px 0 2px}.b100-cor .cor-caja{overflow-x:auto;max-width:100%}.b100-cor table{width:auto;display:table;font-size:.82em}
.b100-cor th,.b100-cor td{padding:4px 7px;text-align:center;white-space:nowrap;font-variant-numeric:tabular-nums}.b100-cor tr>th:first-child{text-align:right;position:sticky;left:0;background:var(--panel)}
.b100-rank .mas{color:#1f7a45}.b100-rank .menos{color:#c0392b}
/* ayudas */
.info{border:0;background:none;color:var(--acento);cursor:pointer;font-size:.95em;padding:0 3px;line-height:1;vertical-align:baseline}
#tip{position:fixed;display:none;z-index:60;max-width:300px;background:#1b2a3a;color:#fff;padding:7px 10px;border-radius:7px;font-size:12px;line-height:1.35;pointer-events:none;box-shadow:0 4px 14px rgba(0,0,0,.25)}
.modal{display:none;position:fixed;inset:0;background:rgba(20,30,45,.45);z-index:50;align-items:flex-start;justify-content:center;padding:36px 12px;overflow:auto}
.modal.abierto{display:flex}
.modal .caja{background:#fff;color:#1b2a3a;max-width:640px;width:100%;border-radius:12px;padding:16px 20px;box-shadow:0 10px 30px rgba(0,0,0,.2);position:relative;font-size:.93em;line-height:1.5}
.modal h3{margin:0 28px 8px 0;font-size:1.1em}.modal ul{padding-left:20px}
.modal .cerrar{position:absolute;top:8px;right:12px;border:0;background:none;font-size:1.5em;cursor:pointer;color:#56677a}
.fuentes-info{font-size:.85em;color:#56677a;border-top:1px solid #e3e7ec;padding-top:8px;margin-top:10px}.fuentes-info a{color:#2f6fdb}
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
 var graf=caja.querySelector('.b100-graf'),rank=caja.querySelector('.b100-rank'),cor=caja.querySelector('.b100-cor');
 function num(x,d){return x.toFixed(d).replace('.',',');}
 function pctTxt(v){var p=v-100;return (p>=0?'+':'−')+num(Math.abs(p),1)+'\u00a0%';}
 function fch(iso,dia){var p=iso.split('-');return dia?(p[2]+'-'+p[1]+'-'+p[0]):(p[1]+'-'+p[0]);}
 function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
 var MON=D&&D.se&&D.se[D.refe]?'eur':'usd';function LAR(){return per.value==='todo'&&D&&D.l&&D.l[MON]&&D.l[MON].f.length?D.l[MON]:null;}function S(){var l=LAR();return l?l.s:MON==='eur'?D.se:D.s;}function REF(){return MON==='eur'?D.refe:D.ref;}
 function NOM(t){return (MON==='eur'&&D.ne&&D.ne[t])||D.n[t]||'';}
 function visibles(){var v=[],s=S();document.querySelectorAll('.fm').forEach(function(c){if(c.checked&&s[c.value])v.push(c.value);});return v;}
 function cTxt(v){return v==null?'—':(v>0?'+':v<0?'−':'')+num(Math.abs(v),2);}
 // Correlaciones entre los marcados: ya vienen calculadas del programa (con los precios sin redondear); aquí solo se pintan
 function correl(N){if(!cor)return;var todo=per.value==='todo',K=D&&D.k,q=K&&K[MON]&&K[MON][todo?'todo':N],h='<h3>Correlación entre los marcados</h3>';
  if(!q){cor.innerHTML=h+'<p class="nota">Sin dato hoy.</p>';return;}
  var t=visibles().filter(function(x){return q.m[x];}),fuera=visibles().filter(function(x){return !q.m[x];});
  if(t.length<2){cor.innerHTML=h+'<p class="nota">Marca al menos dos para ver su correlación.</p>';return;}
  var nn=Math.max.apply(null,Object.keys(q.n).map(function(x){return q.n[x];})),az=Math.round(196/Math.sqrt(nn))/100,corto=t.filter(function(x){return q.n[x]<0.95*nn;}),y=K.hasta.split('-');
  h+='<p class="nota">+1: se mueven a la vez · 0: sin relación · −1: al revés. Variaciones semanales de las últimas '+nn+' semanas cerradas, hasta el '+y[2]+'-'+y[1]+'-'+y[0]+(MON==='eur'?', en euros':', en dólares')+'. Entre −'+num(az,2)+' y +'+num(az,2)+' puede ser casualidad.'+
   (todo?' Cada pareja, desde que hay datos de los dos: con menos semanas, la casualidad llega más lejos.':'')+(corto.length?' Con menos semanas: '+corto.map(function(x){return esc(x)+' ('+q.n[x]+')';}).join(', ')+'.':'')+(fuera.length?' Sin correlación en euros: '+fuera.map(esc).join(', ')+', porque es el euro medido en euros.':'')+'</p>';
  h+='<div class="cor-caja"><table><tr><th></th>'+t.map(function(a){return '<th>'+esc(a)+'</th>';}).join('')+'</tr>'+t.map(function(a){return '<tr><th>'+esc(a)+'</th>'+t.map(function(b){
   if(a===b)return '<td>·</td>';var v=q.m[a][b];if(v===undefined)v=q.m[b][a];if(v===undefined)v=null;
   return '<td data-a="'+esc(a)+'" data-b="'+esc(b)+'"'+(v==null?'':' style="background:rgba('+(v>=0?'47,111,219':'224,123,40')+','+(Math.abs(v)*0.55).toFixed(2)+')"')+' data-tip="'+esc(a+' y '+b+': '+cTxt(v)+(v==null?' (menos de '+K.min+' semanas en común)':todo?' ('+Math.min(q.n[a],q.n[b])+' semanas en común)':''))+'">'+cTxt(v)+'</td>';}).join('')+'</tr>';}).join('')+'</table></div>';
  cor.innerHTML=h;}
 function dibujar(){if(caja.hidden)return;correl(String(parseInt(per.value,10)||24));
  if(!D||!D.f||D.f.length<2){graf.innerHTML='<p class="nota">Sin datos suficientes.</p>';rank.innerHTML='';return;}
  var LL=LAR(),N=LL?LL.f.length-1:parseInt(per.value,10)||24,F=LL?LL.f:D.f.slice(-(N+1)),n=F.length;
  var SS=S(),RR=REF(),tks=visibles();if(SS[RR])tks.push(RR);
  var L=[];tks.forEach(function(t){var a=SS[t].slice(-(N+1)),b=null,i0=0;
   for(var i=0;i<a.length;i++){if(a[i]!=null){b=a[i];i0=i;break;}}if(b==null)return;
   var v=a.map(function(x){return x==null?null:x/b*100;}),fin=null;
   for(var j=v.length-1;j>=0;j--){if(v[j]!=null){fin=v[j];break;}}
   L.push({t:t,v:v,i0:i0,fin:fin,ref:t===RR});});
  var lo=100,hi=100;L.forEach(function(l){l.v.forEach(function(x){if(x!=null){if(x<lo)lo=x;if(x>hi)hi=x;}});});
  var ll=Math.log(lo),lh=Math.log(hi),pad=(lh-ll)*0.06||0.02;ll-=pad;lh+=pad;
  // La gráfica se dibuja al tamaño en que se ve, para que la letra no encoja: en el móvil, solo el nombre al final de la línea (la cifra, en la lista de debajo)
  var W=Math.max(300,Math.min(760,graf.clientWidth||760)),movil=W<560,H=movil?400:430,ml=movil?36:44,mr=movil?78:128,mt=12,mb=28;
  var T=F.map(function(x){return Date.parse(x);});
  function X(i){return ml+(LL?(T[i]-T[0])/(T[n-1]-T[0]):i/(n-1))*(W-ml-mr);}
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
  var nx=Math.min(movil?3:5,n);for(var k=0;k<nx;k++){var ix=Math.round(k*(n-1)/(nx-1)),xx=X(ix).toFixed(1);
   o.push('<line x1="'+xx+'" x2="'+xx+'" y1="'+(H-mb)+'" y2="'+(H-mb+4)+'" stroke="#7d8a9c"/>');
   o.push('<text x="'+xx+'" y="'+(H-mb+17)+'" text-anchor="'+(k===0?'start':k===nx-1?'end':'middle')+'" class="fdt">'+fch(F[ix],N<=52)+'</text>');}
  var et=L.map(function(l){return {t:l.t,y:Y(l.fin)};}).sort(function(a,b){return a.y-b.y;}),gap=13;
  for(var q=1;q<et.length;q++)if(et[q].y<et[q-1].y+gap)et[q].y=et[q-1].y+gap;
  if(et.length&&et[et.length-1].y>H-mb){et[et.length-1].y=H-mb;for(q=et.length-2;q>=0;q--)if(et[q].y>et[q+1].y-gap)et[q].y=et[q+1].y-gap;}
  var pos={};et.forEach(function(z){pos[z.t]=z.y;});
  L.sort(function(a,b){return (a.ref?1:0)-(b.ref?1:0);});
  L.forEach(function(l){var d='',pen=false;l.v.forEach(function(x,i){if(x==null){pen=false;return;}
    d+=(pen?'L':'M')+X(i).toFixed(1)+','+Y(x).toFixed(1);pen=true;});
   var col=l.ref?'#1b2a3a':(D.c[l.t]||'#555'),nom=NOM(l.t)||l.t,ye=Y(l.fin),yl=pos[l.t];
   var tip=l.t+' · '+nom+': '+pctTxt(l.fin)+' en el periodo'+(l.i0>0?' (sus datos empiezan más tarde, el '+fch(F[l.i0],true)+')':'')+'.'+(l.ref?' Referencia de liquidez.':'');
   o.push('<g class="serie'+(l.ref?' ref':'')+'"'+(l.ref?'':' data-k="'+esc(l.t)+'"')+' data-tip="'+esc(tip)+'">');
   o.push('<path class="l" d="'+d+'" fill="none" stroke="'+col+'" stroke-width="'+(l.ref?2.2:1.5)+'"'+(l.ref?' stroke-dasharray="6 4"':' stroke-opacity="0.85"')+'/>');
   o.push('<circle cx="'+(W-mr).toFixed(1)+'" cy="'+ye.toFixed(1)+'" r="2" fill="'+col+'"/>');
   if(Math.abs(yl-ye)>1.5)o.push('<line x1="'+(W-mr+3).toFixed(1)+'" y1="'+ye.toFixed(1)+'" x2="'+(W-mr+20).toFixed(1)+'" y2="'+yl.toFixed(1)+'" stroke="'+col+'" stroke-width="0.7" stroke-opacity="0.55" stroke-dasharray="1.5 2"/>');
   o.push('<text x="'+(W-mr+22)+'" y="'+(yl+3.5).toFixed(1)+'" class="etq2" fill="'+col+'">'+esc(l.t)+(movil?'':' '+pctTxt(l.fin))+'</text></g>');});
  o.push('</svg>');graf.innerHTML=o.join('');
  var rl=null;L.forEach(function(l){if(l.ref)rl=l;});
  function liq(l){return rl&&rl.v[l.i0]!=null?rl.fin/rl.v[l.i0]*100:null;}   // la liquidez, desde el primer dato de cada uno
  var R=L.slice().sort(function(a,b){return b.fin-a.fin;});
  rank.innerHTML='<p class="nota">Rentabilidad en el periodo (<span class="fd">'+fch(F[0],true)+'</span> → <span class="fd">'+fch(F[n-1],true)+
   '</span>'+(D.prov?', último dato provisional de la semana en curso':'')+(MON==='eur'?', en euros':', en dólares')+'), de mayor a menor'+(L.some(function(l){return l.i0>0;})?' (los que empiezan más tarde, desde su primer dato)':'')+'. Verde: mejor que '+(MON==='eur'?'la liquidez en euros':'las letras del Tesoro')+'; rojo: peor.</p><ol>'+R.map(function(l){
   var col=l.ref?'#1b2a3a':(D.c[l.t]||'#555'),q=liq(l),cls=l.ref||q==null?'':(l.fin>=q?'mas':'menos');
   return '<li'+(l.ref?' class="ref"':'')+'><span class="chip" style="background:'+col+'"></span><b>'+esc(l.t)+'</b> '+esc(NOM(l.t))+
    ' <span class="v '+cls+'">'+pctTxt(l.fin)+'</span>'+(l.i0>0?' <span class="desde">desde el '+fch(F[l.i0],true)+'</span>':'')+'</li>';}).join('')+'</ol>';
  var nu=document.getElementById('b100-nota-usd'),ne=document.getElementById('b100-nota-eur');if(nu&&ne){nu.hidden=MON==='eur';ne.hidden=MON!=='eur';}
}
 per.addEventListener('change',dibujar);
 document.querySelectorAll('input[name="b100-mon"]').forEach(function(r){r.addEventListener('change',function(){if(r.checked){MON=r.value;
  try{localStorage.setItem('b100-moneda',MON);}catch(e){}dibujar();}});});
 try{if(localStorage.getItem('b100-moneda')==='usd')MON='usd';}catch(e){}
 var rr=document.querySelector('input[name="b100-mon"][value="'+MON+'"]');if(rr)rr.checked=true;
 var ancho=0;window.addEventListener('resize',function(){if(graf.clientWidth&&graf.clientWidth!==ancho){ancho=graf.clientWidth;dibujar();}});
 var pend=false;document.querySelectorAll('.fm').forEach(function(c){c.addEventListener('change',function(){if(pend)return;pend=true;
  requestAnimationFrame(function(){pend=false;dibujar();});});});
 dibujar();})();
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
<footer class="pie-web"><!--FALLOS_LARGOS-->
<p>This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis. (Esta web usa la API de FRED®, pero el Banco de la Reserva Federal de San Luis no la avala ni la certifica.) <a href="https://fred.stlouisfed.org/docs/api/terms_of_use.html" target="_blank" rel="noopener">Condiciones de uso</a></p></footer>
</body></html>
"""

if __name__ == "__main__":
    main()
    try:                        # la web ya está hecha: un fallo al cerrar la grabación no impide publicarla
        grabadora.cerrar(_INI)
    except Exception as ex_g:  # noqa
        print(f"::warning::Grabación no cerrada ({ex_g}): hoy no se podrá rehacer la web sin consultas.")
