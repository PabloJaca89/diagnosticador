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
import datetime as dt

import numpy as np
import pandas as pd
import requests

import bloques


# ----------------------------------------------------------------------------
# TEXTOS DE AYUDA (ⓘ)
# ----------------------------------------------------------------------------
# Textos de ayuda (ⓘ). Clave -> (título, párrafos/viñetas en HTML, [(fuente, url)])

FRED = "https://fred.stlouisfed.org/series/"

INFO = {
    "decision": ("Decisión · 6 indicadores", """
<p>La página se ha rediseñado (06-12-2026) tras comprobar cada pieza con la historia (1998–2026 y 2004–2026; detalle en el proyecto,
documento «diagnosticador-retro»). Se han quitado las piezas que no superaron la comprobación:</p>
<ul><li><b>Condiciones de indexación</b> (muy malas… muy buenas): no anticipaban la rentabilidad (con «malas», el S&amp;P 500 subió lo mismo que la media).</li>
<li><b>Mapa de rotación, fases y TOP 3</b>: rotar con ellos rindió menos que repartir a partes iguales y era muy sensible a los parámetros.
Sustituidos por el filtro de tendencia de 10 meses.</li>
<li><b>Convicción</b>: el bloque de ciclo económico no aportaba nada y el de estrés iba al revés (el estrés extremo precedió a subidas).
Se conserva solo el de liquidez; el de estrés pasa al indicador de crédito como señal de oportunidad.</li>
<li><b>Agujas, régimen macro y mapa macro</b>: el régimen no acertaba qué activos irían mejor salvo materias primas y energía en sobrecalentamiento.</li>
<li><b>Indexación o stock picking</b>: sin datos para comprobarlo; la evidencia publicada es débil (SPIVA).</li>
<li><b>Veto por crédito</b> y <b>amplitud a corto</b>: sin diferencia clara en la comprobación.</li>
<li>En Datos de apoyo, variables repetidas (FCI-G y estrés de St. Louis repiten el NFCI; VXTLT repite el MOVE). Cobre/oro, equiponderado
frente a capitalización, dispersión y correlación siguen como consulta, sin influir en ninguna decisión.</li></ul>
<p><b>Límites de la comprobación:</b> en dólares, con los fondos elegidos en 2026 y sin costes fiscales. Inclina probabilidades; no asegura.</p>""", []),
    "ind_index": ("Indexación", """
<p>Cuánto indexarse. Orden fijo: 0) <b>grandes salidas de dinero de los fondos de bolsa</b> → todo a la indexación, aunque la bolsa esté cara;
1) <b>capitulación a largo</b> (sentimiento con ECY por debajo de 20) → todo a la indexación; 2) si no, las
<b>señales de entrada</b> del S&amp;P 500 (precio cerca de su media de 200 semanas, crédito girando a la baja desde un pico, VIX vuelve a contango,
RSI semanal en sobreventa) abren tramos de 1/3; 3) el <b>veto/tope por valoración</b> limita cuánto: con ECY por debajo del 1,5 % no se indexa nada
(veto); entre 1,5 % y 3 %, como máximo un tercio de lo que quieras tener indexado; entre 3 % y 4,5 %, dos tercios; por encima del 4,5 %, todo.
Cada tramo es un tercio de ese tope. 4) <b>Confirmación:</b> solo se compra cuando el S&amp;P 500 vuelve a estar por encima de su media
de 40 semanas (unos 9 meses), para no comprar demasiado pronto en caídas largas como 2001 o 2008. Con miedo (sentimiento sin CAPE &lt; 20), construir poco a poco. Nunca se vende de forma automática.</p>
<p><b>Salidas de fondos (Reserva Federal, cuentas financieras Z.1).</b> Compras netas de acciones de los fondos de inversión y ETF de EE. UU.
en el trimestre. Señal: salidas de más de 20 mil millones de dólares de diciembre de 2018, actualizados cada trimestre con la inflación (IPC de EE. UU.),
para que el umbral siga valiendo en el futuro. Se publica unas 10 semanas después de cerrar el trimestre y vale hasta la
siguiente publicación. Mide lo mismo que la gráfica de flujos de BofA (EPFR, de pago), que marca los suelos de 2018, 2020 y 2022.
<b>Comprobación (1993–2026):</b> 8 trimestres (09-2002, 03-2009, 03-2019, 03-2020, 06-2020, 09-2020, 12-2020, 09-2025). Contando desde la
publicación: +13,3 % a 6 meses, +20,1 % a 12 (trimestre cualquiera: +12,1 %), ninguna caída de más del 10 % en los 6 meses siguientes (peores −9 % y −7 %).
Con 20 mil millones fijos saltaba además en 12-2022 (−20,8, con umbral ajustado de 23); con base en 1993 o 2002 el umbral sube más y salta menos
(4 y 6 veces), siempre sin caídas de más del 10 %. Con la inflación aplicada al revés (en dólares de hoy) saltaba antes del covid (12-2019, −23 %).
En un trimestre cualquiera, el 18 % de las veces hubo caídas de más del 10 % en 6 meses.
<b>Cuidado:</b> 8 casos; el mercado crece más que la inflación (la tarjeta muestra qué % del patrimonio supone el umbral hoy y en cada caso); parte de las salidas de los fondos tradicionales es el paso de ahorradores a ETF, no pánico. Con un umbral relativo más amplio habría saltado en
12-2019, antes del covid (−29 %); con el de 20 mil millones, no.</p>
<p><b>Comprobación (S&amp;P 500, 1998–2026):</b> con la entrada abierta, +12,2 % de media el año siguiente y pérdidas el 18 % de las veces; con la
confirmación de tendencia, +15,0 % y pérdidas solo el 4 %. Sin confirmación, el plan entraba en 11-2001 (−16 % y −18 % al año siguiente) y en 06-2008 (−28 %);
con ella, en 03-2003 (+26 %), 05-2009 (+21 %) y 05-2020 (+40 %). Plan completo con confirmación: caída máxima −24 % (sin ella −29 %; S&amp;P 500 −55 %).
Otras confirmaciones probadas y descartadas: crédito mejorando (seguía entrando en 2001) y regla de Sahm (perdía demasiada rentabilidad).
Entrada sin confirmación, a 3 años: +38 % frente a +24 % con la entrada cerrada.
10 aperturas: bien en 2011, 2016, 2018, 2020, 2022, 2023 y 2025; mal en 1999, 2001 y 2008. Plan completo: 7,2 % anual con caída máxima −29 %
(S&amp;P 500: 9,2 % y −55 %). Capitulación a largo: 4 avisos (2002, 2003, 2008, 2020), todos positivos a 3 y 5 años. El antiguo veto por crédito se retiró: solo
31 semanas desde 1998 y sin resultado concluyente.</p>""", []),
    "ind_tend": ("Tendencia por motor", """
<p>Dos señales por motor, con cierres de mes: 1) precio por encima de la media de sus 10 últimos cierres de mes (Faber); 2) rentabilidad de los
últimos 12 meses mayor que la de la liquidez (momentum, Moskowitz, Ooi y Pedersen). Las dos: <b>EN TENDENCIA</b>, posición completa; una:
<b>A MEDIAS</b>, la mitad; ninguna: <b>FUERA</b>, a liquidez. Se revisa una vez al mes.</p>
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
lleva 13 semanas subiendo y a la vez el VIX está invertido (VIX por encima del VIX a 3 meses): crédito empeorando en pleno pánico.</p>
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
sino para fijar el veto/tope por valoración de la indexación.</p>""",
        [("Campbell y Shiller (1998): Valuation Ratios and the Long-Run Stock Market Outlook", "https://doi.org/10.3905/jpm.24.2.11"),
         ("Datos de Shiller", "https://shillerdata.com/")]),
    "ind_tact": ("Táctico", """
<p>Para la parte especulativa de la cartera (rebotes de 1–3 meses): capitulación a corto, 6 o más de 8 indicios diarios de pánico en el S&amp;P 500
y el VIX el mismo día.</p>
<p><b>Comprobación:</b> 14 avisos desde 1997: +5,6 % a un mes y +10,6 % a tres (en un periodo cualquiera, +1,4 % y +3,7 %); a un año, 4 de 14
negativos. La amplitud a corto (sectores sobre su media de 50 sesiones) se retiró: tras sus avisos el mercado hizo lo mismo que cualquier día.</p>""", []),
    "apoyo": ("Datos de apoyo", """
<p>Los bloques de datos (liquidez, crédito, beneficios, valoración, estrés, inflación, empleo, Tesoro, Europa…) con sus fuentes, fechas y estado.
Alimentan o dan contexto a los 6 indicadores. Sus etiquetas son descriptivas: ninguna se ha comprobado como señal por sí sola.</p>""", []),
    # ---------------- DIAGNOSTICADOR: tarjetas y reglas ----------------
    "valoracion": ("Valoración de la bolsa de EE. UU. (ECY)", """
<p><b>Qué es.</b> El <i>Excess CAPE Yield</i> (ECY) de Shiller: la rentabilidad por beneficios ajustada al ciclo (1/CAPE) menos el tipo real del bono a 10 años. Mide cuánta prima ofrece la bolsa de EE. UU. frente a los bonos.</p>
<ul><li>&lt;1,5 %: muy cara · 1,5–3 %: cara · 3–4,5 %: razonable · ≥4,5 %: barata.</li>
<li>Una caída fuerte de la bolsa sube el ECY.</li></ul>
<p><b>Cómo se usa.</b> Solo afecta al S&amp;P 500 y al S&amp;P 500 equiponderado: para que sus condiciones sean "muy buenas" hace falta un ECY de al menos el 3 %.</p>
<p><b>Cuidado.</b> Mide valoración a 10 años; no sirve para elegir el momento a pocos meses. Para Europa, emergentes y MSCI World no hay una medida de valoración gratuita equivalente.</p>""",
        [("Shiller, Black y Jivraj (2020), CAPE and the COVID-19 pandemic effect", "https://spiral.imperial.ac.uk/handle/10044/1/86992"),
         ("Datos de Shiller", "https://shillerdata.com/"),
         ("AAII: ECY y rentabilidades a 10 años", "https://www.aaii.com/investor-update/article/235947-excess-cape-yield-low-ahead-of-potential-interest-rate-cut")]),

    "condiciones": ("Condiciones de indexación", """
<p>Valoración, para cada índice, de si es buen momento para tenerlo indexado. Se decide en este orden:</p>
<ul><li><b>Tendencia</b> (media de 40 semanas): alcista si el precio está por encima de su media y esta sube; bajista si está por debajo y baja; si no, lateral.</li>
<li><b>Muy malas:</b> tendencia bajista y, además, crédito deteriorándose con rapidez o precio todavía a más de un 10 % de su media de 200 semanas (le queda recorrido a la baja).</li>
<li><b>Malas:</b> tendencia alcista pero con señales de fin de ciclo (fase de madurez o giro, o una señal de cansancio de las que cuentan); o sin tendencia, con el impulso débil y lejos de la zona de suelo.</li>
<li><b>Regular-pesimista:</b> bajista pero ya cerca de la zona de suelo, sin señales suficientes; o sin tendencia y con el impulso débil.</li>
<li><b>Regular-optimista:</b> sin tendencia pero con el impulso mejorando; tendencia alcista pero perdiendo fuerza frente a la liquidez (fase de rezagado o suelo en el mapa); o bajista cerca del suelo con la entrada en tramo 2 o más.</li>
<li><b>Buenas:</b> tendencia alcista sana: fase de arranque o aceleración en el mapa y sin señales de fin de ciclo.</li>
<li><b>Muy buenas:</b> lo anterior y, además, precio atractivo: como mucho a un 10 % de su media de 200 semanas y, en los índices de EE. UU., ECY de al menos el 3 %.</li></ul>
<p><b>Plazo.</b> De 6 a 12 meses. Todo se calcula con cierres semanales: la tendencia con la media de 40 semanas (unos 9 meses), la fase del mapa con 26 semanas, la entrada con la media de 200 semanas (unos 4 años) y con una memoria de 13 semanas. No sirven para decidir a días o semanas: para eso está la pestaña Opciones.</p>
<p><b>Entrada:</b> puntos de suelo y tramo que corresponde construir. <b>Cuidado:</b> reglas de criterio propio, no calibradas.</p>""", []),

    "puntos": ("Señales de entrada", """
<p><b>Qué es.</b> Suma de condiciones típicas de suelo de mercado, cumplidas en cualquier orden en las últimas 13 semanas. Se calcula para cada índice:</p>
<ul><li>Precio del índice cerca de su media de 200 semanas: 2 puntos.</li>
<li>Crédito girando a la baja desde su pico: 2 puntos (común a todos).</li>
<li>VIX vuelve a contango tras inversión: 1 punto (común a todos).</li>
<li>RSI semanal del índice en sobreventa: 1 punto.</li></ul>
<p>2, 4 y 6 puntos abren los tramos 1, 2 y 3: construir la posición en tercios. Si una condición deja de cumplirse no se abren tramos nuevos, pero no hay venta automática.</p>
<p><b>Cuidado.</b> Pesos y umbrales son de criterio propio, no calibrados: hay pocos mercados bajistas con datos.</p>""", []),

    "veto": ("Veto por crédito", """
<p><b>Qué es.</b> Freno de emergencia: si el diferencial de crédito (Baa − bono 10 años) sube un 30 % o más en 13 semanas y además acelera, la entrada no pasa del tramo 1.</p>
<p><b>Por qué.</b> En 2001-02 y 2008-09 el S&amp;P 500 perforó su media de 200 semanas y siguió cayendo meses mientras el crédito se deterioraba. El veto evita comprar demasiado pronto en ese escenario.</p>
<p>Se levanta tras 4 semanas seguidas sin cumplirse.</p>
<p><b>En la tarjeta.</b> El diferencial actual en puntos (rentabilidad de los bonos de empresas Baa menos la del bono del Tesoro a 10 años) y su cambio en porcentaje en 13 semanas. Ejemplo: −13 % significa que el diferencial es un 13 % más estrecho que hace 13 semanas (por ejemplo, de 1,80 a 1,57 puntos): menos miedo al crédito. El veto exige +30 % o más.</p>""",
        [("Serie BAA10Y (FRED)", FRED + "BAA10Y")]),

    "conviccion": ("Grado de convicción", """
<p><b>Qué es.</b> Cuántos bloques independientes (ciclo económico, estrés, liquidez y valoración/técnico/sentimiento) apuntan en la misma dirección que el mapa de la renta variable global.</p>
<ul><li><b>Ninguna</b> (0 de 4) y <b>baja</b> (1 de 4) → no construir.</li><li><b>Media</b> (2 de 4) y <b>alta</b> (3 de 4) → completar el tramo en 2–3 meses.</li><li><b>Total</b> (4 de 4) → completar el tramo en 1 mes.</li></ul>
<p><b>Cuidado.</b> Regla de criterio propio. A 6-12 meses ninguna señal tiene gran capacidad predictiva.</p>""", []),

    "dist200": ("Distancia a la media de 200 semanas", """
<p>Se calcula con los <b>cierres semanales sin ajustar por dividendos</b>, como los gráficos habituales (TradingView, por ejemplo), y con la media simple de las últimas 200 semanas.</p>
<ul><li><b>Precio sobre su media:</b> cuánto está el precio por encima de la media, en % de la media: (precio ÷ media − 1).</li>
<li><b>Caída hasta la media:</b> cuánto tendría que caer el precio para tocarla, en % del precio: (1 − media ÷ precio). Es lo que mide la herramienta «regla» de TradingView si se traza desde el precio hasta la media.</li></ul>
<p>Ejemplo: precio 120 y media 100 → el precio está un 20 % por encima, pero bastaría una caída del 16,7 % para tocar la media.</p>
<p>Se usa la última semana cerrada (viernes). Puede diferir unas décimas de un gráfico si este usa otro proveedor o el precio en directo.</p>""", []),
    "c_ma200": ("Precio cerca de la media de 200 semanas", """
<p>La media de 200 semanas (unos 4 años) es una referencia de muy largo plazo. Históricamente los grandes suelos se han formado cerca de ella o por debajo.</p>
<p><b>En esta web.</b> Se cumple si el cierre semanal del índice está como mucho un 5 % por encima de su propia media de 200 semanas, o por debajo, en alguna de las últimas 13 semanas. Al lado se muestra la distancia actual.</p>
<p><b>Cuidado.</b> En 2001-02 y 2008-09 el precio la perforó y siguió cayendo meses (de ahí el veto por crédito).</p>""", []),

    "c_credito": ("Crédito girando a la baja desde su pico", """
<p>Cuando el diferencial de crédito empieza a bajar tras un episodio de estrés, suele indicar que lo peor de la crisis financiera ha pasado.</p>
<p><b>En esta web</b> (serie Baa − bono 10 años), deben cumplirse tres cosas: hubo estrés (máximo de 26 semanas ≥ 1,4 veces el mínimo del año anterior), el diferencial ha bajado un 15 % desde ese máximo y su media de 4 semanas está por debajo de la de 13.</p>""",
        [("Serie BAA10Y (FRED)", FRED + "BAA10Y")]),

    "c_vix": ("VIX vuelve a contango tras inversión", """
<p>Normalmente la volatilidad esperada a 3 meses (VIX3M) es mayor que la de 1 mes (VIX): eso es "contango". En pánicos se invierte (VIX &gt; VIX3M). La vuelta a la normalidad suele acompañar el final de la fase aguda de miedo.</p>
<p><b>En esta web.</b> Al menos una semana con VIX/VIX3M &gt; 1 y después dos cierres semanales seguidos por debajo de 0,95.</p>""",
        [("VIX3M (Macroption)", "https://www.macroption.com/vix3m/")]),

    "c_rsi": ("RSI semanal en sobreventa", """
<p>El RSI (índice de fuerza relativa, J. Welles Wilder, 1978) compara subidas y bajadas recientes en una escala de 0 a 100. Por debajo de 30 se considera sobreventa.</p>
<p><b>En esta web.</b> RSI de 14 semanas de cada índice por debajo de 30 en alguna de las últimas 13 semanas. En datos semanales es una señal rara, típica de caídas fuertes.</p>""", []),

    "b_A": ("Bloque A · Ciclo económico", """
<p>Dirección de la economía. Vota a favor del riesgo si las encuestas industriales de la Fed (Filadelfia y Nueva York) mejoran a 3 meses y las peticiones de subsidio bajan. Vota en contra si la regla de Sahm llega a 0,5 o si ambas empeoran.</p>""", []),
    "b_B": ("Bloque B · Estrés", """
<p>Tensión financiera. A favor del riesgo si el diferencial de crédito baja a 13 semanas y el VIX está en contango. En contra si el diferencial sube y el VIX está invertido.</p>""", []),
    "b_C": ("Bloque C · Liquidez", """
<p>A favor del riesgo si la liquidez neta de la Fed sube a 13 semanas y las condiciones financieras (NFCI) se relajan. En contra si ocurre lo contrario.</p>
<p><b>Cuidado.</b> La relación liquidez-bolsa es una idea muy popular desde 2020, con poca evidencia académica sólida.</p>""", []),
    "b_EFG": ("Bloque E+F+G · Valoración, técnico y sentimiento", """
<p>Usa el sentimiento con ECY (valoración, calma del VIX y distancia del S&amp;P 500 a su media de 200 semanas). Por encima de 80 vota en contra del riesgo (euforia); por debajo de 20, a favor (miedo).</p>""", []),
    "b_D": ("Bloque D · Beta o alfa", """
<p>No vota. Indica si el entorno favorece seleccionar valores o comprar el índice.</p>
<ul><li>Dispersión alta (DSPX) y correlación baja (COR3M): los valores se mueven distinto entre sí → más margen para la selección (alfa).</li>
<li>Lo contrario: todo se mueve junto → el índice (beta) es más eficiente.</li></ul>
<p><b>Umbrales.</b> Favorable a selección si la dispersión está por encima de su percentil 60 y la correlación por debajo del 40; al revés, favorable al índice. Percentiles sobre toda su historia: DSPX desde 2014 y COR3M desde 2006.</p>
<p><b>Cuidado.</b> Es el bloque con evidencia más débil: los informes SPIVA muestran que la mayoría de gestores activos no bate al índice a largo plazo.</p>""",
        [("Cboe: correlación implícita", "https://cboe.com/us/indices/implied/"),
         ("Cboe: índice de dispersión", "https://www.cboe.com/us/indices/dispersion")]),
    "sentimiento": ("Sentimiento sin CAPE", """
<p><b>Qué es.</b> Media de dos percentiles, cada uno sobre toda su historia disponible: calma (VIX invertido, desde 1990) y distancia del S&amp;P 500 a su media de 200 semanas (desde 1997). Cierres semanales. De 0 (miedo) a 100 (euforia).</p>
<p><b>Por qué sin CAPE.</b> Desde 2016 la bolsa de EE. UU. está siempre entre el 10&nbsp;% más cara de su historia: con el CAPE dentro, el indicador no bajaba de 29–42 ni en los suelos de 2018, 2020, 2022 o 2025. La valoración ya tiene su propio bloque.</p>
<p><b>Miedo (por debajo de 20) → construir poco a poco.</b> Desde 1997, 17 avisos: rentabilidad mediana del S&amp;P 500 a 12 meses del +20,9&nbsp;% (una semana cualquiera: +13,7&nbsp;%).</p>
<p><b>Cuidado.</b> 6 de esos 17 avisos llegaron dentro de los mercados bajistas de 2000–2002 y 2008: la bolsa siguió cayendo hasta un 45&nbsp;% más y tardó hasta 3 años en recuperar. A 5 años, la mediana fue peor que la de una semana cualquiera (+48,9&nbsp;% frente a +65,3&nbsp;%). Por eso no sirve para entrar de golpe.</p>""", []),
    "agujas": ("Resumen en agujas", """
<p>Cada aguja resume, de rojo (desfavorable) a verde (favorable), lo que ya dicen las reglas de la web. En las de dos opciones (renta fija o variable, indexación o stock picking) los colores son neutros: ningún extremo es malo.</p>
<ul><li><b>Liquidez ↔ invertir:</b> suma de los 4 votos de la convicción (a favor +1, neutral 0, en contra −1) más la dirección del mapa de la bolsa mundial (ACWI). Con capitulación a largo, verde total; con el veto por crédito activo, no pasa de la zona roja; con convicción ninguna o baja (el plan dice no construir), no pasa de 40 (lado liquidez). Es la única regla nueva.</li>
<li><b>Renta fija ↔ renta variable:</b> fase en el mapa de rotación de la bolsa mundial (ACWI) frente a los bonos del Tesoro a 7–10 años (IEF), con el mismo cálculo que los motores.</li>
<li><b>RV EE. UU., Europa y emergentes:</b> el veredicto de "Condiciones de indexación" del S&amp;P 500, de Europa (VGK) y de emergentes (IEMG), de muy malas a muy buenas. En EE. UU., la capitulación a largo lleva la aguja al verde total.</li>
<li><b>Bonos largos y cortos:</b> fase frente a la liquidez de TLT (20 años o más) y SHY (1–3 años): aceleración (verde) → arranque → madurez → suelo → giro → bajista frente a la liquidez (rojo).</li>
<li><b>Indexación ↔ stock picking:</b> media de la dispersión entre acciones del S&amp;P 500 (DSPX) y de la correlación implícita invertida (COR3M), en percentiles. Dispersión alta y correlación baja favorecen elegir valores; lo contrario, el índice.</li></ul>
<p><b>Cuidado.</b> Son resúmenes de reglas de criterio propio, no predicciones. El detalle de cada una está en su apartado.</p>""", []),
    "plan": ("Plan de entrada", """
<p>Resume, en un orden fijo, qué hacer con la indexación:</p>
<ul><li><b>1. Capitulación a largo.</b> Si está activa, manda sobre todo lo demás: todo a la indexación (aceptando que aún podría caer un 30–40&nbsp;% más, como en 2008).</li>
<li><b>2. Cuánto (entrada).</b> Si no hay capitulación a largo, la entrada de cada índice dice cuántos tercios de la posición se pueden construir.</li>
<li><b>3. A qué ritmo (convicción).</b> Cuántos bloques coinciden con la dirección del mapa: 0–1 no construir; 2–3 completar el tramo en 2–3 meses; 4 en 1 mes.</li>
<li><b>Apoyo: miedo.</b> Sentimiento sin CAPE por debajo de 20: refuerza la entrada, pero solo para construir poco a poco.</li>
<li><b>Freno: veto por crédito.</b> Si está activo, la entrada no pasa del tramo 1.</li></ul>
<p>La capitulación a corto no forma parte del plan: es para la parte especulativa (apartado Táctico).</p>""", []),
    "cap_corto": ("Capitulación a corto (rebote)", """
<p><b>Qué es.</b> Se activa cuando el mismo día se cumplen al menos 6 de estos 8 indicios de pánico en el S&amp;P 500 (cierres diarios):</p>
<ul><li>VIX de 30 o más.</li>
<li>VIX al menos 1,5 veces su media de 50 sesiones (pico de miedo).</li>
<li>RSI diario por debajo de 30.</li>
<li>RSI semanal por debajo de 30.</li>
<li>Caída del 10&nbsp;% o más en 20 sesiones.</li>
<li>Precio un 8&nbsp;% o más por debajo de su media de 50 sesiones.</li>
<li>Sentimiento sin CAPE (con cierres diarios) por debajo de 20.</li>
<li>Ese sentimiento cae 1,5 desviaciones típicas o más en 20 sesiones.</li></ul>
<p><b>Qué ha pasado después (14 avisos desde 1997):</b></p>
<ul><li><b>A 3 meses: de media, +10,6&nbsp;%</b> (mediana +10,8&nbsp;%; subió en el 79&nbsp;% de los casos). Una semana cualquiera: +3,7&nbsp;%.</li>
<li>A 1 mes: de media +5,6&nbsp;% (subió en el 86&nbsp;% de los casos). Una semana cualquiera: +1,4&nbsp;%.</li></ul>
<p><b>⚠ Peligroso a un año vista en tendencias bajistas.</b> 4 de los 14 avisos acabaron en pérdidas a 12 meses (octubre 2000: −18&nbsp;%; septiembre 2001: −15&nbsp;%; enero 2008: −34&nbsp;%; septiembre 2008: −2&nbsp;%), todos dentro de los mercados bajistas largos de 2000–2002 y 2008. Es una señal para rebotes de 1 a 3 meses con la parte especulativa de la cartera, no para quedarse.</p>
<p><b>Fallos a corto.</b> Septiembre 2008: −16&nbsp;% al mes, llegando a −25&nbsp;%. Marzo 2020: llegó a −18&nbsp;% antes de rebotar (+18,6&nbsp;% a 3 meses).</p>
<p><b>Cuidado.</b> Muestra pequeña (14 casos) y el umbral de 6 se eligió viendo los resultados. Solo se ha medido vender a 1 o 3 meses; no se han probado stops ni otras salidas.</p>""", []),
    "cap_largo": ("Capitulación a largo (todo a la indexación)", """
<p><b>Qué es.</b> Sentimiento con ECY por debajo de 20. Media de tres percentiles sobre toda su historia: valoración (ECY de Shiller invertido: ECY bajo = cara), calma (VIX invertido) y distancia del S&amp;P 500 a su media de 200 semanas. Cierres semanales.</p>
<p><b>Qué ha pasado después (4 avisos desde 1997: septiembre 2002, febrero 2003, octubre 2008 y marzo 2020).</b> Todos en positivo a 3 y 5 años. Rentabilidad mediana a 5 años: +81&nbsp;% (una semana cualquiera: +65&nbsp;%).</p>
<p><b>⚠ Cuidado.</b> En octubre de 2008 la bolsa aún cayó un 37&nbsp;% más y tardó un año en volver al precio del aviso: un "todo de golpe" exige aguantar eso. Con 4 casos en 30 años, la regla es prometedora pero no está probada.</p>""",
        [("Shiller: datos del ECY", "https://shillerdata.com/")]),

    # ---------------- Mapas ----------------
    "mapa": ("Mapa de rotación de motores", """
<p>Versión abierta y aproximada de los <i>Relative Rotation Graphs</i> de Julius de Kempenaer. Cada punto es un motor de rentabilidad, comparado con las letras del Tesoro (BIL).</p>
<ul><li><b>Eje horizontal (fuerza a largo plazo):</b> 100 = su comportamiento medio frente a la liquidez en los últimos 6 meses. 103 significa un 3 % mejor que esa media; 97, un 3 % peor.</li>
<li><b>Eje vertical (fuerza a corto plazo):</b> 100 = la fuerza a largo plazo no ha cambiado en 8 semanas. 102 significa que ha mejorado un 2 % en esas 8 semanas; 98, que ha empeorado un 2 %.</li>
<li>La escala se ajusta a los motores que tengas marcados. Por defecto solo aparece el S&amp;P 500 (SPY).</li>
<li>El giro habitual es en sentido horario: mejorando → liderando → debilitándose → rezagado.</li>
<li>La cola muestra las últimas 24 semanas (cierres semanales): el cuadrado es el punto de partida y el círculo grande, el momento actual.</li>
<li>Los colores indican la familia del motor (renta variable, renta fija, materias primas…), no su fase. Puedes ocultar familias o motores con las casillas.</li>
<li><b>Pulsa sobre un motor</b> (o elígelo en la lista de debajo) para leer su recorrido y su tendencia explicados con palabras.</li>
<li>El selector de vista cambia el mapa por una gráfica en base 100 que compara la evolución de los motores entre sí y con las letras del Tesoro.</li></ul>
<p><b>Cuidado.</b> Los proxies son fondos cotizados en dólares; no reproduce exactamente el RRG comercial (es una marca registrada).</p>""",
        [("StockCharts ChartSchool: RRG", "https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-types/relative-rotation-graphs-rrg-charts"),
         ("StockCharts: patrón de rotación", "https://c.stockcharts.com/articles/chartwatchers/2019/04/when-tails-remain-on-one-side-of-a-relative-rotation-graph-what-does-that-mean.html")]),
    "base100": ("Evolución en base 100", """
<p>Cada línea muestra en cuánto se ha convertido lo que valía 100 al inicio del periodo elegido, con los dividendos reinvertidos. Todas parten del mismo punto, así que se comparan directamente.</p>
<ul><li><b>Línea negra discontinua:</b> las letras del Tesoro (BIL), la referencia de liquidez. Lo que queda por debajo lo ha hecho peor que tener el dinero en liquidez.</li>
<li><b>Escala logarítmica:</b> la misma distancia vertical equivale al mismo porcentaje de subida o bajada, esté la línea arriba o abajo.</li>
<li>Debajo, la rentabilidad de cada motor en el periodo, de mayor a menor.</li>
</ul>
<p><b>Cuidado.</b> Todo en dólares: para un inversor en euros, el efecto divisa se ve con FXE (euro).</p>""", []),
    "fuerza": ("Fuerza a largo plazo", """
<p>Compara el motor con las letras del Tesoro (liquidez en dólares): se divide su precio entre el de las letras y se mira si esa relación está por encima o por debajo de su media de 26 semanas (6 meses).</p>
<p><b>Lectura.</b> Por encima de 100, el motor está batiendo a la liquidez en su tendencia reciente; por debajo de 100, lo hace peor que tener el dinero en liquidez.</p>""", []),
    "impulso": ("Fuerza a corto plazo", """
<p>Cómo ha cambiado la fuerza a largo plazo en las últimas 8 semanas. En la práctica: si en esas 8 semanas el motor ha batido a la liquidez más o menos de lo que marca su media de 6 meses.</p>
<p><b>Lectura.</b> Por encima de 100, mejora (acelera); por debajo, empeora (frena). Gira antes que la fuerza a largo plazo: por eso anticipa las rotaciones.
En los mapas RRG originales se llama «impulso» (momentum).</p>
<p><b>Plazo.</b> 8 semanas por decisión de Pablo (06-12-2026; antes 4): menos falsas alarmas a cambio de avisar algo más tarde. Criterio, no calibrado.</p>""", []),
    "agotamiento": ("Señales de agotamiento", """
<p>Cuatro señales de extremo, en las dos direcciones. <b>Solo cuentan para la fase las que han funcionado</b> en una comprobación con los precios de cada fondo desde su creación (rentabilidad a 12 meses después de la señal frente a la de una semana cualquiera):</p>
<ul><li><b>Cansancio de la subida:</b> cuenta el RSI semanal por encima de 75 solo en bonos largos (TLT) y la divergencia bajista en bolsa (renta variable y factores).</li>
<li><b>Agotamiento de la caída:</b> cuentan el RSI semanal por debajo de 30 y la divergencia alcista en bolsa, y el RSI por debajo de 30 en renta fija y crédito.</li>
<li><b>Materias primas, divisas y alternativos:</b> no cuenta ninguna.</li>
<li>Con <b>1 señal que cuente</b>, la fase pasa a madurez (o a suelo). Las demás se muestran como información.</li></ul>
<p><b>Por qué.</b> A 1–12 meses las tendencias suelen continuar: estar muy estirado al alza no ha anticipado caídas en bolsa ni en materias primas (después rindieron igual o más). La sobreventa, en cambio, sí ha anticipado rebotes en bolsa (RSI &lt; 30: unos 10 puntos más de rentabilidad a 12 meses que lo normal, mejor en 11 de 13 motores).</p>
<p><b>Las cuatro señales:</b></p>
<ul><li>RSI semanal por encima de 75 (alcista) o por debajo de 30 (bajista). El listón es asimétrico a propósito: en tendencia alcista la sobrecompra puede durar mucho (un RSI de 70 se ha dado en el 12,6 % de las semanas del SPY desde 1993; uno de 75, en el 5,0 %), mientras que la sobreventa tiene más poder como señal de rebote. Comprobación histórica (SPY desde 1993, 16 episodios): un RSI semanal por encima de 75 no ha anticipado caídas a 6-12 meses en la bolsa; sí en los bonos largos (TLT, 6 episodios).</li>
<li>Distancia a su media de 40 semanas entre el 10 % más alto (alcista) o más bajo (bajista) de toda la historia del fondo.</li>
<li>Fuerza frente a la liquidez por encima de su percentil 90 (alcista) o por debajo del 10 (bajista), sobre toda la historia del fondo.</li>
<li><b>Divergencia:</b> el precio está en la zona de máximos de 26 semanas (a menos de un 2 %) pero el RSI ya está 10 puntos o más por debajo de su máximo de esas 26 semanas: sube, pero con menos fuerza. En el lenguaje técnico habitual es una <i>divergencia bajista</i> y cuenta como señal de cansancio de la subida. La simétrica en mínimos es una <i>divergencia alcista</i> y cuenta como agotamiento de la caída.</li></ul>
<p><b>Cuidado.</b> Muestras pequeñas (entre 1 y 23 episodios por fondo) y periodo mayoritariamente alcista: inclinan las probabilidades, no aseguran. Umbrales de criterio propio, no calibrados.</p>""",
        [("Moskowitz, Ooi y Pedersen (2012): Time series momentum, Journal of Financial Economics", "https://papers.ssrn.com/abstract=2089463")]),
    "direccion": ("Dirección del mapa (RV global)", """
<p>Fase en la que está el ACWI (bolsa mundial) en el mapa de rotación. Suelo, arranque o aceleración cuentan como dirección favorable al riesgo; madurez, giro o rezagado, como desfavorable. La convicción mide cuántos bloques coinciden con esta dirección.</p>""", []),
    "top_salir": ("Cerca de fin de ciclo · ir saliendo", """
<p>Motores en fase de <b>giro</b> (fuerza a largo plazo alta pero fuerza a corto plazo ya por debajo de 100) o de <b>madurez</b> (fuerza a corto plazo bajando 3 semanas o una señal de cansancio de las que cuentan).</p>
<p>Orden: primero los que están en giro y, dentro de cada fase, el que más ha caído su fuerza a corto plazo en el último mes.</p>
<p>No incluye volatilidad (VIXY), managed futures (DBMF) ni anti-beta (BTAL): son coberturas o estrategias, no motores que se roten por tendencia. Siguen en el mapa y en la tabla como referencia.</p>""", []),
    "top_ampliar": ("Tendencia alcista con recorrido · ampliar", """
<p>Motores en fase de <b>aceleración</b> (fuerza a largo y a corto plazo por encima de 100, sin frenar) y sin señales de cansancio de las que cuentan: la tendencia está viva.</p>
<p>Orden: de mayor a menor fuerza a corto plazo. No incluye volatilidad, managed futures ni anti-beta.</p>""", []),
    "top_construir": ("Podrían iniciar tendencia alcista · empezar a construir", """
<p>Motores en fase de <b>arranque</b>: todavía lo hacen peor que la liquidez (fuerza a largo plazo por debajo de 100), pero su fuerza a corto plazo ya está por encima de 100. Es donde está el margen: al principio del ciclo.</p>
<p>Orden: de mayor a menor fuerza a corto plazo. Recuerda construir poco a poco: muchos arranques fallan. No incluye volatilidad, managed futures ni anti-beta.</p>""", []),
    "vista_eur": ("Vista en euros", """
<p>Los motores se miden con fondos cotizados en dólares frente a las letras del Tesoro de EE. UU. Para un inversor en euros, lo que cuenta es el
resultado en euros: si los bonos de EE. UU. suben un 3 % pero el dólar cae un 5 %, en euros se pierde.</p>
<p>Esta vista pasa el precio de cada fondo a euros con el cambio de referencia diario del BCE y lo compara con la liquidez en euros (€STR; antes de
octubre de 2019, EONIA). Las fases se calculan con las mismas reglas que en dólares (fuerza a largo plazo de 6 meses, a corto de 8 semanas,
señales de agotamiento con el precio en euros).</p>
<p><b>Cuidado.</b> Es información: las reglas, la entrada y el TOP 3 principal siguen en dólares. Si inviertes con cobertura de divisa, la vista
en dólares es la que se parece a tu resultado (menos el coste de la cobertura, que se ve en «Treasury para un inversor en euros»).</p>""", []),
    "top_porque": ("TOP 3 · por qué", """
<p>Para cada motor: en qué lista del TOP 3 está y en qué puesto, o por qué no entra. Muestra los valores que deciden su fase (fuerza a largo y a corto
plazo frente a 100, fuerza a corto plazo bajando 3 semanas, señales de cansancio que cuentan) y el criterio de orden de cada lista: <b>salir</b>, giro antes que madurez y
después el que más ha caído su fuerza a corto plazo en el último mes; <b>ampliar</b> y <b>construir</b>, de mayor a menor fuerza a corto plazo. Fases y columnas con la semana cerrada.</p>""", []),
    "nivel_macro": ("Nivel (percentil histórico)", """
<p>Qué parte de <b>toda la historia</b> de la variable queda por debajo de su valor actual. 0 = mínimo histórico, 100 = máximo histórico, 50 = su valor típico (mediana).</p>
<p>Cada variable empieza en un año distinto: la tabla de variables indica desde cuándo. El rastro del mapa solo enseña por dónde ha pasado en las últimas 24 semanas, pero cada punto se compara siempre con toda la historia.</p>""", []),
    "impulso_macro": ("Impulso de una variable macro", """
<p>Cambio de la variable en las últimas 13 semanas (datos semanales y diarios) o en los últimos 6 meses (datos mensuales). En el mapa se expresa como percentil de ese cambio sobre <b>todos los cambios de su historia</b>: por encima de 50, la variable sube más deprisa de lo habitual; por debajo, baja o sube menos de lo habitual.</p>""", []),
    "fases": ("Fases y qué hacer", """
<p>Fuerza a largo plazo (6 meses) y a corto plazo (8 semanas), ambas frente a la liquidez; 100 = neutro.</p>
<ul><li><b>Suelo:</b> las dos por debajo de 100, pero la de corto plazo sube 3 semanas o hay una señal de agotamiento de la caída de las que cuentan → vigilar.</li>
<li><b>Arranque:</b> largo plazo por debajo de 100, corto plazo por encima → construir poco a poco (el margen está al principio).</li>
<li><b>Aceleración:</b> las dos por encima de 100 → mantener.</li>
<li><b>Madurez:</b> las dos por encima de 100, pero la de corto plazo baja 3 semanas, o hay una señal de cansancio de las que cuentan → empezar a salir antes del clímax.</li>
<li><b>Giro a la baja:</b> largo plazo por encima de 100, corto plazo por debajo: se acaba la tendencia alcista → salir.</li>
<li><b>Bajista frente a la liquidez:</b> las dos por debajo de 100 sin señal de suelo → no tocar.</li></ul>
<p>El giro al alza (inicio de tendencia alcista) es el <b>arranque</b>; el <b>suelo</b> es la fase previa, todavía sin confirmar.</p>
<p><b>Agotamiento que cuenta:</b> señales de cansancio de la subida o de agotamiento de la caída que cuentan para la fase en ese tipo de activo (ver la ⓘ de agotamiento); "+n sin validar" son señales activas que solo se muestran como información.</p>
<p><b>Distancia a la media de 40 semanas:</b> cuánto está el precio por encima (+) o por debajo (−) de su media de unos 9 meses. Se resalta (▲ o ▼) cuando está en el 10 % más extremo de toda la historia del fondo; pasa el cursor para ver desde qué año.</p>
<p><b>Divergencia:</b> <i>bajista</i> = el precio marca máximos de 6 meses pero el RSI ya no (la subida pierde fuerza); <i>alcista</i> = el precio marca mínimos de 6 meses pero el RSI ya no (la caída pierde fuerza).</p>""", []),
    "mapa_macro": ("Mapa macro", """
<p>Sitúa cada variable por su <b>nivel</b> (percentil histórico, eje horizontal) y su <b>impulso</b> (percentil de su cambio reciente, eje vertical). Sirve para ver en qué fase está cada pata del régimen: si está alta y todavía subiendo, alta y frenando, etc.</p>
<p>Una variable alta y subiendo puede estar cerca de su clímax: el margen está en anticipar el giro, no en seguirla.</p>
<p><b>Ejes de 0 a 100.</b> Son percentiles sobre toda la historia de cada variable (no sobre las últimas 24 semanas): el rastro solo enseña el camino reciente.</p>
<p><b>Pulsa sobre una variable</b> (o elígela en la lista de debajo) para leer qué significa para el mercado.</p>""", []),
    "regimen": ("Régimen macro", """
<p>Combina la <b>dirección del crecimiento</b> (encuestas industriales de la Fed) y la <b>dirección de la inflación</b> (IPC interanual) en cuatro entornos, siguiendo el «reloj de inversión» de Merrill Lynch:</p>
<ul><li><b>Recuperación</b> (crecimiento ↑, inflación ↓): históricamente lo mejor para la bolsa.</li>
<li><b>Sobrecalentamiento</b> (↑, ↑): materias primas y energía; sufren los bonos. Las buenas noticias pueden ser malas porque alejan las bajadas de tipos.</li>
<li><b>Estanflación</b> (↓, ↑): lo peor para bolsa y bonos; aguantan liquidez, materias primas, oro y estrategias de tendencia.</li>
<li><b>Desaceleración</b> (↓, ↓): bonos del Tesoro. Los datos flojos pueden ser buenos para la bolsa mientras no haya recesión.</li></ul>
<p><b>Por qué las noticias buenas pueden ser malas.</b> Un dato económico mezcla dos mensajes: beneficios futuros y tipos de interés futuros. En expansión pesa más el de los tipos, así que un dato flojo suele subir la bolsa; en recesión pesa más el de los beneficios y ocurre lo contrario (Boyd, Hu y Jagannathan, 2005). Con la inflación por encima del objetivo, un dato fuerte se lee como «más tipos».</p>
<p><b>Cuidado.</b> Son tendencias históricas, no leyes. Aquí el crecimiento se aproxima con encuestas regionales de la Fed y se usa la dirección (cambio a 6 meses), no el nivel frente a su tendencia como en el estudio original. El umbral del 3 % de inflación es de criterio propio.</p>""",
        [("Merrill Lynch (2004): The Investment Clock (Greetham y Hartnett)", "https://ks3-cn-beijing.ksyun.com/attachment/114caaf9991619a15e81a0a4b590837f"),
         ("Boyd, Hu y Jagannathan (2005), Journal of Finance", "https://doi.org/10.1111/j.1540-6261.2005.00742.x"),
         ("Neville, Draaisma, Funnell, Harvey y Van Hemert (2021), The Best Strategies for Inflationary Times", "https://ssrn.com/abstract=3813202")]),
    "variables": ("Variables", """
<p><b>Percentil histórico:</b> qué parte de toda su historia, desde el año indicado, queda por debajo del valor actual (100 = máximo histórico).</p>
<p><b>Cambio reciente:</b> 13 semanas para los datos rápidos y 6 meses para los mensuales.</p>
<p><b>Fase:</b> misma lógica que los motores, aplicada a nivel e impulso. "Madurez" = nivel alto (percentil &gt;80) con el impulso frenando.</p>
<p>⚠ = el dato lleva más tiempo del normal sin actualizarse.</p>""", []),

    # ---------------- Variables macro ----------------
    "Inflación (IPC interanual, %)": ("Inflación (IPC interanual)", """
<p>Variación anual del índice de precios al consumo de EE. UU. (todos los artículos, desestacionalizado). Mensual, con unas 2 semanas de retraso.</p>
<p><b>Lectura.</b> Lo relevante no es el nivel sino la dirección: inflación acelerando favorece activos reales (materias primas, energía); frenando favorece bonos y crecimiento.</p>""",
        [("Serie CPIAUCSL (FRED)", FRED + "CPIAUCSL")]),
    "Crecimiento (encuestas Fed, media 3 meses)": ("Crecimiento (encuestas industriales de la Fed)", """
<p>Media de las encuestas manufactureras de la Fed de Filadelfia y la de Nueva York (Empire State), suavizada a 3 meses. Son índices de difusión: por encima de 0, más empresas ven mejora que empeoramiento.</p>
<p><b>Por qué estas.</b> Sustituyen al ISM manufacturero, que no está disponible en descarga gratuita.</p>""",
        [("Fed Filadelfia (FRED)", "https://fred.stlouisfed.org/data/GACDFSA066MSFRBPHI"),
         ("Fed Nueva York (FRED)", FRED + "GACDISA066MSFRBNY")]),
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
    "Estrés financiero (St. Louis Fed)": ("Estrés financiero (St. Louis Fed)", """
<p>Índice semanal construido con 18 series de tipos de interés, diferenciales y otros indicadores. Cero = estrés normal.</p>
<p><b>Lectura.</b> Positivo = estrés por encima de la media; negativo = por debajo.</p>""",
        [("Serie STLFSI4 (FRED)", FRED + "STLFSI4")]),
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
    "Peticiones de subsidio (media 4 semanas)": ("Peticiones iniciales de subsidio por desempleo", """
<p>Nuevas solicitudes semanales de prestación por desempleo en EE. UU. (media de 4 semanas). Es de los datos de empleo más rápidos.</p>
<p><b>Lectura.</b> Subidas sostenidas suelen anticipar deterioro del mercado laboral. Ojo: el percentil compara con una historia desde 1967, con una población mucho menor.</p>""",
        [("Serie ICSA (FRED)", FRED + "ICSA")]),
    "Regla de Sahm": ("Regla de Sahm", """
<p>Compara la media de 3 meses del paro con su mínimo de los 12 meses anteriores. Si la diferencia llega a 0,50 puntos, marca el inicio de una recesión.</p>
<p><b>Lectura.</b> Es una señal de confirmación temprana, no de anticipación: salta cuando la recesión ya ha empezado.</p>""",
        [("Serie SAHMREALTIME (FRED)", FRED + "SAHMREALTIME")]),
    "Condiciones financieras FCI-G (Fed)": ("Condiciones financieras FCI-G (Reserva Federal)", """
<p>Índice de la Reserva Federal que traduce siete variables (tipos oficiales, bono a 10 años, hipotecas, bonos corporativos BBB, bolsa, vivienda y dólar) en su efecto sobre el PIB del año siguiente.</p>
<p><b>Lectura.</b> Positivo = viento en contra del crecimiento; negativo = viento a favor. Un valor de 1 equivale a restar (o sumar) un punto de crecimiento. Es mensual y se publica con retraso.</p>""",
        [("Reserva Federal (Ajello y otros, 2023)", "https://www.federalreserve.gov/econres/notes/feds-notes/a-new-index-to-measure-us-financial-conditions-20230630.html")]),
    "Cobre / oro": ("Ratio cobre / oro", """
<p>Precio del cobre (metal industrial, sensible al crecimiento) frente al oro (refugio).</p>
<p><b>Lectura.</b> Subiendo suele acompañar expectativas de más crecimiento y tipos más altos; bajando, de menos crecimiento o miedo.</p>
<p><b>Cuidado.</b> Es una heurística de mercado sin respaldo académico sólido. Aquí se mide con dos fondos cotizados (CPER y GLD), con historia desde 2011.</p>""", []),
    "Volatilidad de los bonos largos (Cboe VXTLT)": ("Volatilidad de los bonos largos (Cboe VXTLT)", """
<p><b>Qué es.</b> Volatilidad implícita a 30 días en las opciones del fondo de bonos del Tesoro a más de 20 años (TLT), calculada por Cboe con el mismo método que el VIX. Desde 2004. Cuanto más alta, más miedo a movimientos bruscos de los tipos de interés.</p>
<p><b>Diferencia con el MOVE.</b> El MOVE (ver su gráfica) mide la volatilidad de los tipos de interés del Tesoro en puntos básicos y en varios plazos; el VXTLT, la del precio del bono largo, en %. Suelen moverse juntos, pero tienen otra escala: el umbral de 98 del MOVE no se aplica aquí. El VXTLT tiene historia desde 2004; el MOVE gratuito, solo desde octubre de 2019.</p>
<p><b>Sobre el MOVE por encima de 98.</b> Coincidió con las caídas de 2008, 2011, 2020, 2022 y abril de 2025, pero no con agosto de 2015, febrero de 2016 ni 2018 (máximo de 2018: 69,9). No es condición necesaria para una crisis bursátil.</p>
<p><b>Tramos.</b> Se fijan con su propia historia (percentiles desde 2004), porque no hay umbrales oficiales:</p>
<ul><li><b>Tranquilidad:</b> por debajo de su percentil 25.</li>
<li><b>Normal:</b> entre los percentiles 25 y 75.</li>
<li><b>Tensión:</b> por encima del percentil 75.</li>
<li><b>Tensión alta:</b> por encima del percentil 90.</li></ul>
<!--TRAMOS_VXTLT-->
<p>Solo información: no cambia ninguna regla.</p>""", [("Cboe: VXTLT", "https://www.cboe.com/us/indices/dashboard/vxtlt/")]),
    "Volatilidad de los tipos (MOVE)": ("Volatilidad de los tipos del Tesoro (MOVE)", """
<p><b>Qué es.</b> Índice ICE BofA MOVE: volatilidad implícita a 1 mes en las opciones sobre bonos del Tesoro de EE. UU. a 2, 5, 10 y 30 años, en puntos básicos. Es el «VIX de los bonos».</p>
<p><b>Sobre el MOVE por encima de 98.</b> Coincidió con las caídas de 2008 (264), 2011 (117,8), 2020 (164), 2022 (≈160) y abril de 2025 (139,9), pero no con agosto de 2015, febrero de 2016 (96,3) ni 2018 (máximo del año 69,9). No es condición necesaria para una crisis bursátil.</p>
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
<p><b>Lectura.</b> Por debajo de 1 (contango) es lo normal. Por encima de 1 (inversión) indica miedo agudo a corto plazo. La vuelta por debajo de 0,95 tras una inversión cuenta como punto en la entrada.</p>""",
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
<p><b>Lectura.</b> Subiendo = la subida se extiende a más empresas (amplitud sana). Bajando = mandan unas pocas grandes (concentración). Sustituye a las medidas de amplitud y concentración, que no tienen fuente gratuita.</p>""", []),

    # ---------------- OPCIONES ----------------
    "gamma": ("Gamma de los creadores de mercado (SqueezeMetrics)", """
<p><b>Qué es.</b> Cuánto tendrían que comprar o vender los creadores de mercado de opciones del S&amp;P 500 por cada 1 % que se mueva el índice
para mantener cubiertas sus posiciones. Dato diario gratuito de SqueezeMetrics (GEX), con histórico desde 2011; se actualiza al día siguiente.</p>
<ul><li><b>Positiva:</b> compran en las caídas y venden en las subidas → amortiguan los movimientos.</li>
<li><b>Negativa:</b> venden en las caídas y compran en las subidas → amplifican los movimientos.</li></ul>
<p><b>Comprobación (2011–2026):</b> con la gamma negativa, la volatilidad de los 5 días siguientes fue más del doble (28 % frente a 12 %), pero el VIX
<b>bajó</b> de media 1,9 puntos en 5 días y 4,5 en 20, y el fondo de futuros del VIX (VIXY) subió solo el 43 % de las veces. La gamma negativa
llega cuando el susto ya ha empezado: no sirve como señal para comprar volatilidad. Solo información.</p>
<p>Sustituye al cálculo propio anterior, que usaba un supuesto simplificado y lo contradecía Citadel Securities (el mayor creador de mercado).</p>""",
        [("SqueezeMetrics: monitor de DIX y GEX", "https://squeezemetrics.com/monitor/dix"),
         ("SqueezeMetrics: informe técnico de la GEX", "https://squeezemetrics.com/download/white_paper.pdf")]),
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
<p><b>Cuidado.</b> No hay dato oficial ni obligación legal: es una práctica de las empresas. Aquí se estima como una franja por trimestre.</p>""",
        [("Goldman Sachs (Kostin), vía Business Insider", "https://www.businessinsider.in/goldman-were-blaming-the-stock-market-sell-off-on-a-pullback-in-buybacks/articleshow/44889114.cms"),
         ("Goldman Sachs: las 48 horas posteriores, vía MarketWatch", "https://macdailynews.com/2015/03/24/goldman-sachs-buy-apple-during-buyback-blackout-period/"),
         ("Goldman Sachs: peso de las recompras, vía Bloomberg", "https://www.bloombergquint.com/markets/goldman-considers-a-world-without-buybacks-it-looks-ominous")]),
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
    "Recompras": ("Recompras", """<p>Inicio y fin estimados del blackout de recompras de cada trimestre. Ver la tarjeta "Blackout de recompras".</p>""", []),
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
INFO["vx_curva"] = ("Curva de futuros del VIX", """
<p><b>Qué es.</b> El precio de liquidación diario de cada vencimiento mensual de los futuros del VIX (Cboe, mercado CFE), de más cercano a más lejano. Es la curva oficial, gratuita, que publica el propio mercado cada tarde.</p>
<ul><li><b>Contango</b> (lo normal en calma): cada vencimiento vale más que el anterior. El mercado espera que la volatilidad de ahora suba con el tiempo hacia su media.</li>
<li><b>Backwardation</b> (inversión): el primer vencimiento vale más que el segundo. Aparece en pánicos: se paga más por protegerse ya que dentro de meses.</li></ul>
<p><b>En esta web.</b> Primer vencimiento ÷ segundo: 1,02 o más, backwardation (miedo agudo); entre 0,98 y 1,02, plana (los dos vencimientos a menos de un 2 % entre sí: tensión); 0,98 o menos, contango. Al lado, el percentil de esa ratio en el último año (histórico propio, desde que la web guarda la curva): percentil alto = contango más débil de lo habitual, más tensión. También se muestra la pendiente del 4.º al 7.º vencimiento, menos ruidosa.</p>
<p><b>Diferencia con VIX/VIX3M.</b> VIX y VIX3M son índices calculados con opciones del S&amp;P 500 (volatilidad esperada a 1 y 3 meses); los futuros son contratos que cotizan y además reflejan la prima que cobra el mercado por asegurar. Suelen decir lo mismo; cuando discrepan, los futuros muestran dónde se cubre de verdad el dinero.</p>
<p><b>Cuidado.</b> En los días previos al vencimiento (miércoles a mitad de mes) el primer contrato converge al VIX de contado y la ratio da saltos. Por eso conviene mirar también el 4→7. Solo información: no cambia ninguna regla.</p>""",
    [("Cboe: liquidaciones diarias (CSV por fecha)", "https://www.cboe.com/us/futures/market_statistics/settlement/"),
     ("VIX Central: curva e histórico (gratis)", "http://vixcentral.com/"),
     ("Cboe: especificaciones de los futuros VX", "https://www.cboe.com/tradable_products/vix/vix_futures/")])

INFO["curvas_mp"] = ("Curvas de futuros de materias primas", """
<p><b>Qué es.</b> El precio de cada vencimiento de los futuros, ordenado en el tiempo. Se compara el primer vencimiento con el del mismo mes del año siguiente (así se elimina la estacionalidad del gas, que es más caro en invierno).</p>
<ul><li><b>Backwardation</b> (el futuro lejano más barato): el mercado paga más por tener la materia ya. Suele indicar escasez y existencias bajas.</li>
<li><b>Contango</b> (el futuro lejano más caro): hay oferta de sobra y cuesta almacenarla y financiarla.</li></ul>
<p><b>Por qué importa para la cartera.</b> Un fondo de materias primas (DBC, CPER, USO...) no tiene la materia: tiene futuros y los renueva. Con backwardation, cada renovación compra más barato y suma rentabilidad; con contango, la resta. Aproximación de esa ganancia o pérdida en un año <b>si el contado no cambia</b>: precio del 1.<sup>er</sup> vencimiento ÷ precio a 12 meses − 1. DBC no usa siempre el primer vencimiento (elige el contrato con mejor renovación), así que su coste real puede ser menor.</p>
<p><b>En esta web.</b> Diferencia del primer vencimiento al de 12 meses después: por debajo de −2 %, backwardation; por encima de +2 %, contango; entre medias, plana (umbral de criterio, solo descriptivo). La columna «Renovación a 12 meses» es la ganancia o pérdida aproximada de renovar durante un año <b>si el contado no cambia</b>. Al lado, el percentil de esa diferencia en el histórico propio (se guarda cada día desde el 27-11-2026). Solo información: no cambia ninguna regla.</p>
<p><b>Datos.</b> Brent, WTI, gas de EE. UU. (Henry Hub) y cobre: precio de liquidación oficial de cada vencimiento (publicado por el mercado y difundido por CNBC). Gas europeo (TTF): último precio negociado del día en ICE Endex, con 15 minutos de retraso, gratuito según la política de datos de ICE. Si CNBC falla, el Brent se toma de ICE.</p>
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

MESES_COD = "FGHJKMNQUVXZ"
CME_PAGINAS = [("petróleo WTI", "energy/crude-oil/light-sweet-crude.settlements.html"),
               ("Brent", "energy/crude-oil/brent-crude-oil.settlements.html"),
               ("gas natural", "energy/natural-gas/natural-gas.settlements.html"),
               ("cobre", "metals/base/copper.settlements.html")]
MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]



CARPETA_WEB = "docs"
CARPETA_DATOS = "datos"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}

AHORA = pd.Timestamp.now(tz="UTC").tz_convert(None)
HOY = AHORA.normalize()
# Datos completos hasta ayer; última semana cerrada = último viernes <= ayer
_REF = HOY - pd.Timedelta(days=1)
ULTIMO_VIERNES = _REF - pd.Timedelta(days=(_REF.weekday() - 4) % 7)
_NY = pd.Timestamp.now(tz="America/New_York")
HOY_NY = _NY.tz_localize(None).normalize()
# Sesión de hoy en EE. UU. ya cerrada (la web se actualiza a las 22:30 de España, después del cierre)
SESION_CERRADA = _NY.weekday() < 5 and (_NY.hour, _NY.minute) >= (16, 20)

MOTORES = [
    ("ACWI", "RV global"), ("SPY", "RV EE. UU."), ("RSP", "RV EE. UU. equiponderada"),
    ("VGK", "RV Europa"), ("EEM", "RV emergentes"), ("QQQ", "Nasdaq"),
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
INDICES_COND = [("URTH", "MSCI World", False), ("SPY", "S&P 500", True),
                ("RSP", "S&P 500 equiponderado", True), ("QQQ", "Nasdaq 100", True), ("VGK", "Europa", False),
                ("IEMG", "Emergentes (MSCI EM IMI)", False)]

GRUPO = {
    "ACWI": "Renta variable", "SPY": "Renta variable", "RSP": "Renta variable", "VGK": "Renta variable",
    "EEM": "Renta variable", "QQQ": "Renta variable", "IWM": "Renta variable",
    "VTV": "Factores", "VUG": "Factores", "MTUM": "Factores", "QUAL": "Factores",
    "TLT": "Renta fija", "IEF": "Renta fija", "TIP": "Renta fija", "HYG": "Crédito",
    "DBC": "Materias primas", "XLE": "Materias primas", "GLD": "Materias primas", "URA": "Materias primas",
    "UUP": "Divisas", "FXE": "Divisas", "BTAL": "Alternativos", "DBMF": "Alternativos", "VIXY": "Alternativos",
}
COLOR_GRUPO = {"Renta variable": "#2f6fdb", "Factores": "#8e44ad", "Renta fija": "#1f9d55",
               "Crédito": "#a0672a", "Materias primas": "#e67e22", "Divisas": "#c0392b",
               "Alternativos": "#16a085"}
# Familias que no entran en el TOP 3 (coberturas y estrategias, no motores para rotar por tendencia)
EXCLUIR_TOP = {"Alternativos"}
MOTOR_INICIAL = "SPY"
IMPULSO_SEM = 8           # fuerza a corto plazo: cambio de la fuerza a largo plazo en 8 semanas (decisión de Pablo, 06-12-2026; antes 4)
RSI_SOBRECOMPRA = 75        # señal de cansancio de la subida (asimétrica: la sobreventa sigue en 30)
RSI_SOBREVENTA = 30
# Señales de agotamiento que CUENTAN para la fase (las que han funcionado en la comprobación con datos
# del 22-11-2026). Clave: ticker o familia. rsi · dist · rs · div. Las demás solo se muestran como información.
SENALES_VALIDAS = {
    "alc": {"TLT": {"rsi"}, "Renta variable": {"div"}, "Factores": {"div"}},
    "baj": {"Renta variable": {"rsi", "div"}, "Factores": {"rsi", "div"}, "Renta fija": {"rsi"}, "Crédito": {"rsi"}},
}
FAMILIA_EXTRA = {"URTH": "Renta variable", "IEMG": "Renta variable", "SHY": "Renta fija"}   # índices de las condiciones que no son motores
NOMBRE_SENAL = {"rsi": "RSI", "dist": "distancia a la media", "rs": "fuerza extrema", "div": "divergencia"}


def senales_validas(t, lado):
    d = SENALES_VALIDAS[lado]
    if t in d:
        return d[t]
    return d.get(GRUPO.get(t) or FAMILIA_EXTRA.get(t, ""), set())       # único motor marcado al abrir la página
B100_SEMANAS = 260          # historia máxima de la vista en base 100 (5 años)
DESC = {
    "ACWI": "iShares MSCI ACWI: bolsa mundial, países desarrollados y emergentes.",
    "SPY": "SPDR S&P 500: las 500 mayores empresas de EE. UU., ponderadas por tamaño.",
    "RSP": "Invesco S&P 500 Equal Weight: las mismas 500 empresas, todas con el mismo peso.",
    "VGK": "Vanguard FTSE Europe: bolsa de Europa desarrollada.",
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
    "ICSA": "Peticiones de subsidio",
    "SAHMREALTIME": "Regla de Sahm",
    "GACDFSA066MSFRBPHI": "Encuesta Fed Filadelfia",
    "GACDISA066MSFRBNY": "Encuesta Fed Nueva York",
    "BAA10Y": "Diferencial Baa − bono 10 años",
    "BAMLH0A0HYM2": "Diferencial high yield (ICE BofA)",
    "T10Y3M": "Curva 10 años − 3 meses",
    "NFCI": "Condiciones financieras (Chicago Fed)",
    "STLFSI4": "Estrés financiero (St. Louis Fed)",
    "WALCL": "Balance de la Fed",
    "WTREGEN": "Cuenta del Tesoro",
    "RRPONTSYD": "Repo inverso",
    "DTWEXBGS": "Dólar (índice amplio)",
    "M2SL": "Masa monetaria M2",
}

CBOE_INDICES = ["VIX", "VIX3M", "COR3M", "DSPX", "SKEW", "VXTLT"]

# Calendarios oficiales (revisar cada año)
FOMC = [
    ("2026-12-08", "2026-12-09"),
    ("2027-01-26", "2027-01-27"), ("2027-03-16", "2027-03-17"),
    ("2027-04-27", "2027-04-28"), ("2027-06-08", "2027-06-09"),
    ("2027-07-27", "2027-07-28"), ("2027-09-14", "2027-09-15"),
    ("2027-10-26", "2027-10-27"), ("2027-11-16", "2027-11-17"),
]
IPC_EEUU = [
    "2026-12-10", "2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13",
    "2027-05-12", "2027-06-10", "2027-07-14", "2027-08-11", "2027-09-14",
    "2027-10-14", "2027-11-10", "2027-12-10",
]

ERRORES = []   # (fuente, mensaje)
BRUTO = {}     # ticker -> cierres sin ajustar (para enlazar el precio provisional con la serie ajustada)
AVISOS = []    # (fuente, mensaje) datos tomados de la copia guardada
TIINGO_LIMITE_HORA = 50
TIINGO_USO = []   # momentos (UTC) de las peticiones a Tiingo de esta ejecución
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
            if r.status_code == 200:
                SERVIDOR_FALLOS[host] = 0
                return r
            if r.status_code == 404:
                raise NoEncontrado("HTTP 404")
            if r.status_code == 429:          # límite de peticiones: no insistir
                SERVIDOR_CAIDO.add(host)
                raise RuntimeError("HTTP 429 (límite de peticiones)")
            ultimo = f"HTTP {r.status_code}"
            if 400 <= r.status_code < 500:
                raise RuntimeError(ultimo)
        except (NoEncontrado, RuntimeError):
            raise
        except Exception as e:  # noqa  (tiempo agotado, conexión cortada...)
            ultimo = str(e)[:120]
        if i < intentos - 1:
            time.sleep(espera)
    SERVIDOR_FALLOS[host] = SERVIDOR_FALLOS.get(host, 0) + 1
    if SERVIDOR_FALLOS[host] >= 2:
        SERVIDOR_CAIDO.add(host)
    raise RuntimeError(ultimo)


def seguro(nombre, fn, *a, **k):
    if time.time() > LIMITE_DESCARGAS:
        ERRORES.append((nombre, "sin tiempo"))
        print(f"[{time.time() - INICIO:5.0f}s] {nombre}: SALTADO (sin tiempo)", flush=True)
        return None
    t0 = time.time()
    try:
        r = fn(*a, **k)
        print(f"[{time.time() - INICIO:5.0f}s] {nombre}: ok ({time.time() - t0:.0f}s)", flush=True)
        return r
    except Exception as e:  # noqa
        ERRORES.append((nombre, str(e)[:180]))
        print(f"[{time.time() - INICIO:5.0f}s] {nombre}: FALLO ({time.time() - t0:.0f}s) {str(e)[:120]}", flush=True)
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
        FECHAS[nombre] = s.index[-1]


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


def cboe_indice(nombre):
    url = f"https://cdn-api.cboe.com/api/global/us_indices/daily_prices/{nombre}_History.csv"
    df = pd.read_csv(io.StringIO(get(url).text))
    s = pd.Series(pd.to_numeric(df.iloc[:, -1], errors="coerce").values,
                  index=pd.to_datetime(df.iloc[:, 0], format="%m/%d/%Y", errors="coerce"))
    s = s[s.index.notna()].dropna().sort_index()
    if len(s) == 0:
        raise RuntimeError("serie vacía")
    return s.rename(nombre)


def tiingo(ticker, frecuencia="weekly"):
    clave = os.environ.get("TIINGO_API_KEY", "").strip()
    if not clave:
        raise RuntimeError("falta la clave de Tiingo")
    TIINGO_USO.append(pd.Timestamp.now(tz="UTC").tz_convert(None))
    r = get(f"https://api.tiingo.com/tiingo/daily/{ticker}/prices",
            params={"startDate": "1990-01-01", "resampleFreq": frecuencia, "token": clave}, intentos=1)
    d = r.json()
    if not isinstance(d, list) or not d:
        raise RuntimeError(str(d)[:120])
    df = pd.DataFrame(d)
    idx = pd.to_datetime(df["date"], utc=True).dt.tz_convert(None).dt.normalize()
    s = pd.Series(df["adjClose"].astype(float).values, index=idx).sort_index()
    if "close" in df.columns:
        BRUTO[ticker] = pd.Series(df["close"].astype(float).values, index=idx).sort_index()
    return s.rename(ticker)


def iex_ultimos():
    """Último precio de cada valor (Tiingo IEX, una sola petición para todos). ticker -> (fecha en Nueva York, precio)."""
    clave = os.environ.get("TIINGO_API_KEY", "").strip()
    if not clave:
        raise RuntimeError("falta la clave de Tiingo")
    TIINGO_USO.append(pd.Timestamp.now(tz="UTC").tz_convert(None))
    d = get("https://api.tiingo.com/iex", params={"token": clave}, intentos=1, timeout=(10, 60)).json()
    if not isinstance(d, list) or not d:
        raise RuntimeError(str(d)[:120])
    queremos = {t.upper() for t, _ in MOTORES} | {REFERENCIA}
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
    e_col = col(3).values                      # E: beneficios por acción de los últimos 12 meses
    pe = pd.Series(col(1).values / e_col).replace([np.inf, -np.inf], np.nan).dropna()
    if len(pe) and 3 < pe.iloc[-1] < 150:
        out["E"] = e_col
    infl10 = (out["CPI"] / out["CPI"].shift(120)) ** 0.1 - 1
    out["ECY"] = 100 / out["CAPE"] - (out["GS10"] - 100 * infl10)
    if k_ecy is not None:                      # cifra publicada por Shiller, si existe
        out["ECY"] = col(k_ecy).values * 100
    out = out[~out.index.duplicated(keep="last")].sort_index()
    ult = out["ECY"].dropna()
    if ult.empty or not (-5 <= ult.iloc[-1] <= 15):
        raise RuntimeError("valor de ECY fuera de rango")
    return out


def fcig():
    url = "https://www.federalreserve.gov/econres/notes/feds-notes/fci_g_public_monthly_3yr.csv"
    df = pd.read_csv(io.StringIO(get(url).text))
    cols = [c for c in df.columns[1:] if "fci" in str(c).lower()]
    col = cols[0] if cols else df.columns[1]
    s = pd.Series(pd.to_numeric(df[col], errors="coerce").values,
                  index=pd.to_datetime(df.iloc[:, 0], errors="coerce"))
    s = s[s.index.notna()].dropna().sort_index()
    if len(s) == 0:
        raise RuntimeError("serie vacía")
    return s.rename("FCIG")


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
    u = pd.concat([viejo, pd.Series(TIINGO_USO, dtype="datetime64[ns]")])
    u = u[u >= AHORA - pd.Timedelta(hours=3)].sort_values()
    pd.DataFrame({"momento": u.dt.strftime("%Y-%m-%d %H:%M:%S")}).to_csv(ruta, index=False)


def copia_precios_leer():
    """Copia guardada de los precios de Tiingo: ticker -> (ajustado, sin ajustar)."""
    ruta = os.path.join(CARPETA_DATOS, "precios_tiingo.csv")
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
    df.reset_index()[["fecha", "ticker", "adj", "close"]].to_csv(os.path.join(CARPETA_DATOS, "precios_tiingo.csv"), index=False,
                                                                  date_format="%Y-%m-%d")


def leer_hist(nombre):
    ruta = os.path.join(CARPETA_DATOS, nombre)
    if os.path.exists(ruta):
        df = pd.read_csv(ruta, parse_dates=["fecha"]).set_index("fecha").sort_index()
        return df[~df.index.duplicated(keep="last")]
    return pd.DataFrame()


def guardar_hist(nombre, df):
    os.makedirs(CARPETA_DATOS, exist_ok=True)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df.index.name = "fecha"
    df.to_csv(os.path.join(CARPETA_DATOS, nombre))


PC_CLAVES = {
    "total": "TOTAL PUT/CALL RATIO",
    "acciones": "EQUITY PUT/CALL RATIO",
    "indices": "INDEX PUT/CALL RATIO",
    "spx": "SPX",
}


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
        if time.time() > limite:
            break
        try:
            fila = putcall_dia(d)
        except Exception:  # noqa  servidor caído: dejarlo para mañana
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
        if time.time() > limite:
            break
        try:
            curva = vx_dia(d)
        except NoEncontrado:
            curva = None
        except Exception:  # noqa  servidor caído o formato nuevo: dejarlo para mañana
            if not filas and not len(hist):
                raise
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


def cnbc_curvas(raices, n=13):
    """Liquidación oficial del día de los vencimientos 1 a n de cada raíz (CNBC): {raíz: {"fecha", "fuente", "pts"}}."""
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
        dia_liq = pd.to_datetime(q.get("settleDate"), errors="coerce")
        dia_ult = pd.to_datetime(str(q.get("last_time", ""))[:10], errors="coerce")
        p_liq, p_ult = _num(q.get("settlePrice")), _num(q.get("last"))
        if p_liq and pd.notna(dia_liq) and (pd.isna(dia_ult) or dia_liq >= dia_ult):
            precio, dia, tipo = p_liq, dia_liq, "liquidación"
        elif p_ult and pd.notna(dia_ult):
            precio, dia, tipo = p_ult, dia_ult, "último precio"
        else:
            continue
        out.setdefault(m.group(1), []).append((cm, precio, dia.normalize(), tipo))
    res = {}
    for raiz, pts in out.items():
        f_max = max(d for _, _, d, _ in pts)
        vivos = sorted({cm: p for cm, p, d, _ in pts if d == f_max}.items())
        tipos = {t for _, _, d, t in pts if d == f_max}
        if len(vivos) >= 3:
            res[raiz] = {"fecha": f_max, "pts": vivos,
                         "fuente": "CNBC · " + ("liquidación oficial" if tipos == {"liquidación"} else "último precio")}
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


def _gamma_bs(S, K, T, iv):
    sq = np.sqrt(T)
    d1 = (np.log(S / K) + 0.5 * iv ** 2 * T) / (iv * sq)
    return np.exp(-0.5 * d1 ** 2) / np.sqrt(2 * np.pi) / (S * iv * sq)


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


def gamma_spx(spy_ultimo=None):
    d = get("https://cdn-api.cboe.com/api/global/delayed_quotes/options/_SPX.json", timeout=120,
            cabeceras={"Referer": "https://www.cboe.com/delayed_quotes/spx/quote_table", "Origin": "https://www.cboe.com",
                       "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}).json()
    datos = d["data"]
    op = pd.DataFrame(datos["options"])
    m = op["option"].str.extract(r"^([A-Z]+)(\d{6})([CP])(\d{8})$")
    op["vto"] = pd.to_datetime(m[1], format="%y%m%d", errors="coerce") + pd.Timedelta(hours=21)
    op["tipo"] = m[2]
    op["K"] = pd.to_numeric(m[3], errors="coerce") / 1000
    for c in ["iv", "open_interest", "bid", "ask"]:
        op[c] = pd.to_numeric(op[c], errors="coerce")
    op = op.dropna(subset=["vto", "tipo", "K"])
    op["T"] = (op["vto"] - AHORA).dt.total_seconds() / (365 * 86400)
    op = op[op["T"] > 0]

    spot = None
    for clave in ("current_price", "close", "last_trade_price", "price"):
        v = datos.get(clave) if isinstance(datos, dict) else None
        try:
            if v and float(v) > 0:
                spot = float(v)
                break
        except Exception:  # noqa
            pass
    if spot is None:   # paridad put-call en el vencimiento más cercano
        cerc = op[op["vto"] == op["vto"].min()].copy()
        cerc["mid"] = (cerc["bid"] + cerc["ask"]) / 2
        tabla = cerc.pivot_table(index="K", columns="tipo", values="mid").dropna()
        tabla = tabla[(tabla["C"] > 0) & (tabla["P"] > 0)]
        k = (tabla["C"] - tabla["P"]).abs().idxmin()
        spot = float(k + tabla.loc[k, "C"] - tabla.loc[k, "P"])

    if spy_ultimo:
        if abs(spot / (spy_ultimo * 10) - 1) > 0.04:
            raise RuntimeError("precio del S&P 500 incoherente")
    op = op[(op["open_interest"] > 0) & (op["iv"] > 0.01) & (op["T"] > 1 / 365) & (op["T"] < 1.5)]
    signo = np.where(op["tipo"].values == "C", 1.0, -1.0)
    K = op["K"].values
    T = op["T"].values
    iv = op["iv"].values
    oi = op["open_interest"].values

    def gex(S):
        g = _gamma_bs(S, K, T, iv)
        return float(np.nansum(signo * g * oi * 100 * S * S * 0.01))

    actual = gex(spot)
    rejilla = np.linspace(spot * 0.85, spot * 1.15, 121)
    perfil = np.array([gex(s) for s in rejilla])
    giro = None
    cambios = np.where(np.diff(np.sign(perfil)) != 0)[0]
    if len(cambios):
        mejores = sorted(cambios, key=lambda i: abs(rejilla[i] - spot))
        i = mejores[0]
        x0, x1, y0, y1 = rejilla[i], rejilla[i + 1], perfil[i], perfil[i + 1]
        giro = float(x0 - y0 * (x1 - x0) / (y1 - y0))

    cerca = op[op["T"] < 70 / 365]
    calls = cerca[cerca["tipo"] == "C"].groupby("K")["open_interest"].sum()
    puts = cerca[cerca["tipo"] == "P"].groupby("K")["open_interest"].sum()
    muro_call = float(calls[calls.index >= spot].idxmax()) if len(calls[calls.index >= spot]) else None
    muro_put = float(puts[puts.index <= spot].idxmax()) if len(puts[puts.index <= spot]) else None

    res = {"spot": spot, "gex_mm": actual / 1e9, "giro": giro,
           "muro_call": muro_call, "muro_put": muro_put,
           "fecha": str(d.get("timestamp", AHORA))}
    hist = leer_hist("gamma.csv")
    fila = pd.DataFrame({"gex_mm": [res["gex_mm"]],
                         "dist_giro_pct": [((spot / giro - 1) * 100) if giro else np.nan]},
                        index=[HOY])
    hist = pd.concat([hist, fila])
    guardar_hist("gamma.csv", hist)
    res["hist"] = hist.sort_index()
    return res


# ----------------------------------------------------------------------------
# CÁLCULOS DEL DIAGNOSTICADOR
# ----------------------------------------------------------------------------

def rrg(precio_w, ref_w):
    df = pd.concat([precio_w, ref_w], axis=1, join="inner").dropna()
    rs = df.iloc[:, 0] / df.iloc[:, 1]
    X = 100 * rs / rs.rolling(26).mean()
    Y = 100 * X / X.shift(IMPULSO_SEM)
    return rs, X.dropna(), Y.dropna()


def fase_motor(precio_w, rs, X, Y, t=None):
    x, y = X.iloc[-1], Y.iloc[-1]
    dy = Y.diff().iloc[-3:]
    sube3 = bool((dy > 0).all())
    baja3 = bool((dy < 0).all())
    rr = rsi(precio_w)
    r = rr.iloc[-1]
    dist = (precio_w / precio_w.rolling(40).mean() - 1).dropna()
    pd_ = pct(dist)
    prs = pct(rs)
    # 4.ª señal: divergencia. Precio en la zona de máximos (mínimos) de 26 semanas con el RSI ya
    # 10 puntos por debajo (encima) de su máximo (mínimo) de esas 26 semanas.
    c26, r26 = precio_w.iloc[-26:], rr.iloc[-26:]
    div_alc = bool(precio_w.iloc[-1] >= 0.98 * c26.max() and r <= r26.max() - 10)
    div_baj = bool(precio_w.iloc[-1] <= 1.02 * c26.min() and r >= r26.min() + 10)
    desde = precio_w.index[0].year
    s_alc = [n for n, ok in (
        (f"RSI semanal por encima de {RSI_SOBRECOMPRA} ({fmt(r, 0)})", r > RSI_SOBRECOMPRA),
        (f"precio muy alejado por encima de su media de 40 semanas (10 % más extremo desde {desde})", pd_ >= 90),
        (f"fuerza frente a la liquidez en máximos (percentil {fmt(prs, 0)} desde {desde})", prs > 90),
        ("divergencia bajista: precio en máximos de 6 meses, pero con el RSI ya más bajo que en el pico", div_alc)) if ok]
    s_baj = [n for n, ok in (
        (f"RSI semanal por debajo de 30 ({fmt(r, 0)})", r < 30),
        (f"precio muy alejado por debajo de su media de 40 semanas (10 % más extremo desde {desde})", pd_ <= 10),
        (f"fuerza frente a la liquidez en mínimos (percentil {fmt(prs, 0)} desde {desde})", prs < 10),
        ("divergencia alcista: precio en mínimos de 6 meses, pero con el RSI ya más alto que en el fondo", div_baj)) if ok]
    alc, baj = len(s_alc), len(s_baj)
    f_alc = {"rsi": bool(r > RSI_SOBRECOMPRA), "dist": bool(pd_ >= 90), "rs": bool(prs > 90), "div": div_alc}
    f_baj = {"rsi": bool(r < RSI_SOBREVENTA), "dist": bool(pd_ <= 10), "rs": bool(prs < 10), "div": div_baj}
    v_alc, v_baj = senales_validas(t, "alc"), senales_validas(t, "baj")
    c_alc = [k for k in sorted(v_alc) if f_alc[k]]
    c_baj = [k for k in sorted(v_baj) if f_baj[k]]
    if x >= 100 and y < 100:
        f = "GIRO"
    elif x >= 100:
        f = "MADUREZ" if (baja3 or c_alc) else "ACELERACIÓN"
    elif y >= 100:
        f = "ARRANQUE"
    else:
        f = "SUELO" if (sube3 or c_baj) else "REZAGADO"
    return f, {"rsi": r, "alc": alc, "baj": baj, "s_alc": s_alc, "s_baj": s_baj,
               "c_alc": c_alc, "c_baj": c_baj, "v_alc": sorted(v_alc), "v_baj": sorted(v_baj), "f_alc": f_alc, "f_baj": f_baj,
               "dist40": float(dist.iloc[-1]) * 100, "p_dist40": pd_, "desde": desde, "p_rs": prs,
               "div_alc": div_alc, "div_baj": div_baj,
               "div": "bajista" if div_alc else "alcista" if div_baj else None}


CLAVE_COND = {"Precio cerca de la media de 200 semanas": "c_ma200",
              "Crédito girando a la baja desde su pico": "c_credito",
              "VIX vuelve a contango tras inversión": "c_vix",
              "RSI semanal en sobreventa": "c_rsi"}
CLAVE_BLOQUE = {"A · Ciclo económico": "b_A", "B · Estrés": "b_B", "C · Liquidez": "b_C",
                "E+F+G · Valoración, técnico y sentimiento": "b_EFG"}

ACCION = {
    "SUELO": "Vigilar", "ARRANQUE": "Construir poco a poco", "ACELERACIÓN": "Mantener",
    "MADUREZ": "Empezar a salir", "GIRO": "Salir", "REZAGADO": "No tocar",
}
NOMBRE_FASE = {"GIRO": "GIRO A LA BAJA", "REZAGADO": "BAJISTA FRENTE A LA LIQUIDEZ"}


def nombre_fase(f):
    """Nombre visible de una fase (internamente se conservan las claves de las reglas)."""
    return NOMBRE_FASE.get(f, f)


def nombre_fase_macro(f):
    """En las variables macro no hay liquidez de referencia: nivel e impulso bajos = tendencia bajista."""
    return "TENDENCIA BAJISTA" if f == "REZAGADO" else nombre_fase(f)


COLOR_FASE = {
    "SUELO": "#6b7a90", "ARRANQUE": "#2f6fdb", "ACELERACIÓN": "#1f9d55",
    "MADUREZ": "#d9a400", "GIRO": "#e0661b", "REZAGADO": "#c0392b",
}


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
    imp = (s / s.shift(periodos) - 1) * 100 if modo == "pct" else s - s.shift(periodos)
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


NIVELES = ["MUY MALAS", "MALAS", "REGULAR-PESIMISTA", "REGULAR-OPTIMISTA", "BUENAS", "MUY BUENAS"]
COLOR_NIVEL = {"MUY MALAS": "#8e1b1b", "MALAS": "#d9534f", "REGULAR-PESIMISTA": "#e0a33a",
               "REGULAR-OPTIMISTA": "#9cbf4a", "BUENAS": "#2e9d55", "MUY BUENAS": "#146b37"}


def condicion_indice(px_w, ref_w, comun, ecy, es_eeuu, pr_w=None, t=None):
    """px_w: cierres ajustados (fuerza relativa); pr_w: cierres sin ajustar (medias, RSI, distancias)."""
    if px_w is None or len(px_w) < 60:
        return None
    pr_w = px_w if pr_w is None else pr_w
    ma40 = pr_w.rolling(40).mean()
    pendiente = ma40.iloc[-1] / ma40.iloc[-5] - 1
    cierre = pr_w.iloc[-1]
    if cierre > ma40.iloc[-1] and pendiente > 0:
        tend = "alcista"
    elif cierre < ma40.iloc[-1] and pendiente < 0:
        tend = "bajista"
    else:
        tend = "lateral"
    fase, extra, Yv = None, {"alc": 0, "c_alc": []}, 100.0
    if ref_w is not None:
        rs, X, Y = rrg(px_w, ref_w)
        XY = pd.concat([X, Y], axis=1).dropna()
        if len(XY) >= 12:
            fase, extra = fase_motor(pr_w.loc[:rs.index[-1]], rs, XY.iloc[:, 0], XY.iloc[:, 1], t)
            Yv = float(XY.iloc[-1, 1])
    pu = puerta_indice(pr_w, comun)
    dist = pu["dist"]
    lejos = dist is None or dist > 10
    valor_ok = (not es_eeuu) or (ecy is not None and ecy >= 3)
    atractivo = (not lejos) and valor_ok
    if tend == "bajista":
        if comun["veto"]:
            n, m = "MUY MALAS", "Tendencia bajista confirmada y crédito deteriorándose con rapidez"
        elif lejos:
            n, m = "MUY MALAS", "Tendencia bajista confirmada y precio aún lejos de su media de 200 semanas"
        elif pu["tramo"] >= 2:
            n, m = "REGULAR-OPTIMISTA", "Bajista, pero cerca de la zona de suelo y con señales de suelo acumulándose"
        else:
            n, m = "REGULAR-PESIMISTA", "Bajista, cerca de la zona de suelo: esperar señales"
    elif tend == "alcista":
        if fase in ("MADUREZ", "GIRO") or extra.get("c_alc"):
            n, m = "MALAS", f"Tendencia alcista con señales de fin de ciclo (fase {fase.lower() if fase else 'sin dato'})"
        elif fase in ("REZAGADO", "SUELO"):
            n, m = "REGULAR-OPTIMISTA", "Tendencia alcista, pero perdiendo fuerza frente a la liquidez"
        elif atractivo:
            n, m = "MUY BUENAS", "Tendencia alcista sana y precio atractivo"
        else:
            n, m = "BUENAS", "Tendencia alcista sana"
            if lejos:
                m += ", aunque el precio está lejos de su media de 200 semanas"
    else:
        if lejos and fase in ("GIRO", "REZAGADO"):
            n, m = "MALAS", "Sin tendencia, impulso débil y lejos de la zona de suelo"
        elif fase in ("ARRANQUE", "SUELO") or Yv >= 100:
            n, m = "REGULAR-OPTIMISTA", "Sin tendencia clara, pero el impulso mejora"
        else:
            n, m = "REGULAR-PESIMISTA", "Sin tendencia clara y con el impulso débil"
    if es_eeuu and ecy is not None and ecy < 1.5 and n in ("BUENAS", "MUY BUENAS"):
        m += " · valoración muy exigente (ECY bajo)"
    return {"nivel": n, "motivo": m, "tend": tend, "fase": fase, "dist": dist,
            "puntos": pu["puntos"], "tramo": pu["tramo"], "pu": pu}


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
            # Blackout estimado de recompras
            if mes in (3, 6, 9, 12):
                fin_t = dt.date(anio + (mes // 12), mes % 12 + 1, 1) - dt.timedelta(days=1)
                ini_b = fin_t - dt.timedelta(days=20)
                fin_b = fin_t + dt.timedelta(days=24)
                ev.append((ini_b, "Empieza el blackout de recompras (estimado)", "Recompras"))
                ev.append((fin_b, "Termina el blackout de recompras (estimado)", "Recompras"))
        ev.append((ultimo_viernes(anio, 6), "Reconstitución Russell (junio), efectiva al cierre", "Índices"))
        ev.append((segundo_viernes(anio, 12), "Reconstitución Russell (diciembre), efectiva al cierre", "Índices"))
        ev.append((ultimo_habil(anio, 4), "Russell: día de referencia (junio)", "Índices"))
        ev.append((ultimo_habil(anio, 10), "Russell: día de referencia (diciembre)", "Índices"))
        ev.append((dt.date(anio, 3, 31), "Fin del año fiscal en Japón", "Fiscal"))
        ev.append((dt.date(anio, 4, 15), "Día de impuestos en EE. UU.", "Fiscal"))
        ev.append((dt.date(anio, 10, 31), "Fin del ejercicio fiscal de muchos fondos estadounidenses", "Fiscal"))
        ev.append((dt.date(anio, 12, 1), "Empieza la ventana de ventas por pérdidas fiscales", "Fiscal"))
    for a, b in FOMC:
        ev.append((dt.date.fromisoformat(b), f"Reunión de la Fed (FOMC): decisión; empieza el {a[8:]}-{a[5:7]}", "Fed"))
    for f in IPC_EEUU:
        ev.append((dt.date.fromisoformat(f), "IPC EE. UU.", "Datos"))
    ev = sorted({(d, t, c) for d, t, c in ev if hoy <= d <= fin})
    # ¿Estamos en blackout estimado?
    en_blackout = False
    for anio in (hoy.year - 1, hoy.year):
        for mes in (3, 6, 9, 12):
            fin_t = dt.date(anio + (mes // 12), mes % 12 + 1, 1) - dt.timedelta(days=1)
            if fin_t - dt.timedelta(days=20) <= hoy <= fin_t + dt.timedelta(days=24):
                en_blackout = True
    return ev, en_blackout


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


PUNTOS_NIVEL = {"MUY MALAS": 8, "MALAS": 25, "REGULAR-PESIMISTA": 42, "REGULAR-OPTIMISTA": 58, "BUENAS": 75, "MUY BUENAS": 92}
PUNTOS_FASE = {"REZAGADO": 10, "GIRO": 25, "SUELO": 45, "MADUREZ": 55, "ARRANQUE": 70, "ACELERACIÓN": 88}
COLORES_AGUJA = {"rv": ["#c0392b", "#e67e22", "#f1c40f", "#8bc34a", "#2e7d32"],
                 "neutro": ["#2f6db5", "#7f9fcc", "#b9bec6", "#ab8fcb", "#7d4fb0"]}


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


def svg_aguja(valor, paleta="rv", izq="", der=""):
    """Semicírculo de 5 tramos y aguja; valor de 0 (izquierda) a 100 (derecha)."""
    import math
    cx, cy, r, g = 80, 78, 62, 13

    def punto(ang, rad):
        a = math.radians(ang)
        return cx + rad * math.cos(a), cy - rad * math.sin(a)
    partes = [f'<svg class="aguja-svg" viewBox="0 0 160 100" role="img">']
    for k, col in enumerate(COLORES_AGUJA[paleta]):
        a1, a2 = 180 - 36 * k, 180 - 36 * (k + 1)
        x1, y1 = punto(a1 - (0 if k == 0 else 0.6), r)
        x2, y2 = punto(a2 + (0 if k == 4 else 0.6), r)
        partes.append(f'<path d="M{x1:.1f},{y1:.1f} A{r},{r} 0 0 1 {x2:.1f},{y2:.1f}" stroke="{col}" stroke-width="{g}" fill="none"/>')
    if valor is not None:
        v = max(0.0, min(100.0, float(valor)))
        xt, yt = punto(180 - 1.8 * v, r - 6)
        partes.append(f'<line x1="{cx}" y1="{cy}" x2="{xt:.1f}" y2="{yt:.1f}" stroke="#1d2733" stroke-width="3" stroke-linecap="round"/>')
        partes.append(f'<circle cx="{cx}" cy="{cy}" r="5" fill="#1d2733"/>')
    if izq:
        partes.append(f'<text x="12" y="96" font-size="9" fill="#5b6776">{e(izq)}</text>')
    if der:
        partes.append(f'<text x="148" y="96" font-size="9" fill="#5b6776" text-anchor="end">{e(der)}</text>')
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

CUAD_MOTOR = ("LIDERANDO", "DEBILITÁNDOSE", "REZAGADO", "MEJORANDO")
CUAD_MACRO = ("ALTO Y SUBIENDO", "ALTO Y BAJANDO", "BAJO Y BAJANDO", "BAJO Y SUBIENDO")

# (cuadrante actual, ¿impulso subiendo en 4 semanas?) -> (tendencia, resumen en lenguaje llano)
VEREDICTO_MOTOR = {
    ("LIDERANDO", True): ("ALCISTA Y ACELERANDO",
                          "Lo está haciendo mejor que la liquidez y la ventaja se amplía."),
    ("LIDERANDO", False): ("ALCISTA, PERDIENDO EMPUJE",
                           "Sigue haciéndolo mejor que la liquidez, pero la ventaja crece cada vez más despacio."),
    ("DEBILITÁNDOSE", False): ("ALCISTA AGOTÁNDOSE",
                               "Ha ido mejor que la liquidez, pero ahora devuelve parte de esa ventaja semana a semana."),
    ("DEBILITÁNDOSE", True): ("PAUSA DENTRO DE UNA SUBIDA",
                              "Ha cedido parte de su ventaja, pero en el último mes vuelve a coger fuerza."),
    ("REZAGADO", False): ("BAJISTA Y EMPEORANDO",
                          "Lo está haciendo peor que la liquidez y cada vez peor."),
    ("REZAGADO", True): ("BAJISTA, PERO FRENANDO",
                         "Sigue haciéndolo peor que la liquidez, pero la caída relativa se frena."),
    ("MEJORANDO", True): ("ALCISTA EN FORMACIÓN",
                          "Todavía va por detrás de la liquidez, pero está recuperando terreno con fuerza."),
    ("MEJORANDO", False): ("MEJORA QUE PIERDE FUELLE",
                           "Está recuperando terreno frente a la liquidez, pero cada vez más despacio."),
}

TRAMO_MOTOR = {"LIDERANDO": "por delante de la liquidez y ganando ventaja",
               "DEBILITÁNDOSE": "por delante de la liquidez, pero perdiendo ventaja",
               "REZAGADO": "por detrás de la liquidez y perdiendo terreno",
               "MEJORANDO": "por detrás de la liquidez, pero recuperando"}
TRAMO_MACRO = {"ALTO Y SUBIENDO": "por encima de su nivel típico y subiendo más deprisa de lo habitual",
               "ALTO Y BAJANDO": "por encima de su nivel típico, pero bajando o subiendo menos de lo habitual",
               "BAJO Y BAJANDO": "por debajo de su nivel típico y bajando o subiendo menos de lo habitual",
               "BAJO Y SUBIENDO": "por debajo de su nivel típico, pero subiendo más deprisa de lo habitual"}

QUE_HACER = {
    "SUELO": "Vigilar: puede estar formando suelo, pero aún no hay confirmación.",
    "ARRANQUE": "Construir poco a poco: es el principio del ciclo, donde está el margen, pero muchos arranques fallan.",
    "ACELERACIÓN": "Mantener: la tendencia está viva.",
    "MADUREZ": "Empezar a salir: la subida da señales de cansancio antes del clímax.",
    "GIRO": "Salir: la tendencia alcista frente a la liquidez se está acabando.",
    "REZAGADO": "No tocar: está en tendencia bajista frente a la liquidez y no hay señales de suelo.",
}

# Qué suele significar para el mercado que cada motor vaya mejor (fuerte) o peor (débil) que la liquidez.
LECTURA_MOTOR = {
    "ACWI": ("El mercado premia tener acciones de todo el mundo frente a tener liquidez: apetito por el riesgo.",
             "La bolsa mundial pierde atractivo frente a la liquidez: el mercado está reduciendo riesgo."),
    "SPY": ("Apetito por la bolsa de EE. UU., sobre todo por las grandes empresas que más pesan en el índice.",
            "La bolsa de EE. UU. pierde atractivo frente a la liquidez: el mercado reduce riesgo o duda de las grandes empresas."),
    "RSP": ("La subida es amplia: participan muchas empresas, no solo las grandes. Suele ser señal de mercado sano.",
            "La empresa media de EE. UU. va peor que la liquidez: o el mercado baja, o la subida es estrecha y depende de pocas grandes compañías."),
    "VGK": ("El dinero busca Europa: suele coincidir con un euro firme, mejora del ciclo europeo o salida de dinero desde EE. UU.",
            "Europa pierde atractivo: el dinero prefiere otros mercados o la liquidez."),
    "EEM": ("Apetito por los emergentes: suele coincidir con dólar débil, materias primas firmes y crecimiento global.",
            "Los emergentes pierden: suele coincidir con dólar fuerte, tipos altos en EE. UU. o miedo al crecimiento global."),
    "QQQ": ("Apetito por la tecnología: suele coincidir con tipos a la baja o entusiasmo por los beneficios del sector.",
            "La tecnología pierde fuerza: suele coincidir con tipos al alza o dudas sobre sus valoraciones."),
    "IWM": ("Las empresas pequeñas lideran: el mercado apuesta por la economía de EE. UU. y por tipos más bajos (dependen más del crédito).",
            "Las pequeñas sufren: dudas sobre la economía de EE. UU. o crédito caro."),
    "VTV": ("El estilo value lidera: suele darse con tipos o inflación al alza y con rotación desde la tecnología.",
            "Value pierde terreno: el mercado prefiere crecimiento o refugio."),
    "VUG": ("El crecimiento lidera: suele darse con tipos a la baja y confianza en los beneficios futuros.",
            "Growth pierde terreno: suele coincidir con tipos al alza o recogida de beneficios en las grandes tecnológicas."),
    "MTUM": ("Las tendencias del mercado se mantienen: lo que más ha subido sigue subiendo.",
             "El momentum falla: suele indicar un cambio de liderazgo en el mercado."),
    "QUAL": ("El mercado prefiere empresas sólidas y poco endeudadas: actitud prudente, típica de fases maduras del ciclo.",
             "La calidad queda atrás: el mercado busca más riesgo (inicio de ciclo) o todo cae a la vez."),
    "BTAL": ("Las acciones defensivas baten a las arriesgadas: suele coincidir con caídas de la bolsa o con miedo.",
             "Las acciones arriesgadas baten a las defensivas: mercado con apetito por el riesgo."),
    "TLT": ("Los bonos largos suben, es decir, sus tipos bajan: el mercado descuenta bajadas de tipos, menos inflación o busca refugio.",
            "Los bonos largos caen, es decir, sus tipos suben: presión de inflación, de déficit público o de tipos altos durante más tiempo. "
            "Tipos largos al alza también pesan sobre la bolsa cara."),
    "IEF": ("Los bonos a 7-10 años suben: el mercado espera tipos más bajos o busca refugio.",
            "Los bonos a 7-10 años caen: el mercado espera tipos altos durante más tiempo."),
    "TIP": ("Los bonos ligados a la inflación lideran: el mercado se protege frente a la inflación o espera tipos reales más bajos.",
            "Los bonos ligados a la inflación pierden: tipos reales al alza o menos miedo a la inflación."),
    "HYG": ("El crédito de peor calidad va bien: confianza en las empresas y poco miedo a impagos. Suele acompañar a una bolsa alcista.",
            "El crédito de peor calidad sufre: el mercado teme impagos. Históricamente suele anticipar o acompañar caídas de la bolsa."),
    "DBC": ("Las materias primas lideran: presión inflacionista o demanda global fuerte.",
            "Las materias primas pierden: menos inflación o miedo a la demanda global."),
    "XLE": ("La energía lidera: petróleo y gas al alza, presión inflacionista.",
            "La energía pierde: petróleo débil y menos presión de precios."),
    "GLD": ("El oro lidera: demanda de refugio, desconfianza en las divisas o expectativa de tipos reales más bajos.",
            "El oro pierde frente a la liquidez: tipos reales altos o menos miedo."),
    "URA": ("El uranio lidera: entra dinero en un tema estructural (energía nuclear), muy volátil.",
            "El uranio pierde fuerza: sale dinero de un tema muy volátil."),
    "UUP": ("Dólar fuerte: endurece las condiciones financieras globales y suele perjudicar a emergentes y materias primas. "
            "Para un inversor en euros, sube el valor de lo que tiene en dólares.",
            "Dólar débil: suele favorecer a emergentes y materias primas. Para un inversor en euros, resta rentabilidad a lo que tiene en dólares."),
    "FXE": ("Euro fuerte frente al dólar: para un inversor en euros, lo que tiene en dólares rinde menos.",
            "Euro débil frente al dólar: para un inversor en euros, lo que tiene en dólares rinde más."),
    "DBMF": ("Las estrategias de tendencia ganan: hay tendencias claras y duraderas en tipos, divisas o materias primas, al alza o a la baja.",
             "Las estrategias de tendencia sufren: mercados sin dirección o con giros bruscos."),
    "VIXY": ("La volatilidad sube: aumenta el miedo en el mercado.",
             "La volatilidad cae o está dormida: mercado tranquilo (VIXY pierde valor con el tiempo en esa situación)."),
}


def cuadrante(x, y, centro, nombres):
    if x >= centro:
        return nombres[0] if y >= centro else nombres[1]
    return nombres[3] if y >= centro else nombres[2]


def _tramos(qs):
    """Agrupa la secuencia de cuadrantes en tramos [cuadrante, inicio, duración].
    Una escapada de un solo periodo entre dos tramos del mismo cuadrante se considera ruido."""
    runs = []
    for k, q in enumerate(qs):
        if runs and runs[-1][0] == q:
            runs[-1][2] += 1
        else:
            runs.append([q, k, 1])
    j = 1
    while j < len(runs) - 1:
        if runs[j][2] == 1 and runs[j - 1][0] == runs[j + 1][0]:
            runs[j - 1][2] += 1 + runs[j + 1][2]
            del runs[j:j + 2]
            j = max(1, j - 1)
        else:
            j += 1
    return runs


def _recorrido(runs, fechas, fmt_f, sg, pl, nombres, frases, mensual=False, provisional=False):
    """Lista en lenguaje llano por dónde ha pasado, con fechas, y si ha seguido el ciclo normal."""
    def u(L):
        return f"{L} {sg if L == 1 else pl}"
    items = []
    for q, k, L in runs:
        fin = fechas[k + L - 1]
        if k + L == len(fechas) and provisional and L == 1:
            tramo = f"Semana en curso, hasta el {fd(fmt_f(fechas[k]))} (provisional)"
        elif k + L == len(fechas) and provisional:
            tramo = f"Desde el {fd(fmt_f(fechas[k]))}, con la semana en curso (provisional)"
        elif k + L == len(fechas):
            tramo = f"{'Desde' if mensual else 'Desde el'} {fd(fmt_f(fechas[k]))}"
        elif L == 1:
            tramo = f"{'Mes de' if mensual else 'Semana del'} {fd(fmt_f(fechas[k]))}"
        else:
            tramo = f"{fd(fmt_f(fechas[k]))} → {fd(fmt_f(fin))}"
        items.append(f"<li>{tramo} ({u(L)}): {frases[q]}.</li>")
    txt = "<ul class=\"exp-lista\">" + "".join(items) + "</ul>"
    if len(runs) >= 3:
        ciclo = [nombres[3], nombres[0], nombres[1], nombres[2]]
        h = a = 0
        for (q1, _, _), (q2, _, _) in zip(runs[:-1], runs[1:]):
            d = (ciclo.index(q2) - ciclo.index(q1)) % 4
            h += d == 1
            a += d != 1
        if a == 0:
            txt += "<p>Ha seguido el orden normal del ciclo, sin pasos atrás.</p>"
        elif a >= h:
            txt += "<p>Ha ido y venido sin un orden claro: la tendencia es poco fiable.</p>"
        else:
            txt += "<p>En general ha seguido el orden normal del ciclo, con algún paso atrás.</p>"
    return txt


def _con_signo(x, dec=1, suf=" %"):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "—"
    return ("+" if x >= 0 else "−") + fmt(abs(x), dec, suf)


def narrativa_motor(m):
    """Texto en lenguaje de mercado con la dinámica de un motor en el mapa de rotación."""
    t, xs, ys, fechas = m["t"], m["xs"], m["ys"], m["fechas"]
    n = len(xs)
    if n < 6:
        return ""
    f_ = (lambda d: f"{d:%d-%m-%Y}")
    qs = [cuadrante(x, y, 100, CUAD_MOTOR) for x, y in zip(xs, ys)]
    runs = _tramos(qs)
    q = qs[-1]
    dx, dy = xs[-1] - xs[-5], ys[-1] - ys[-5]
    tit, resumen = VEREDICTO_MOTOR[(q, dy > 0)]
    color = COLOR_GRUPO.get(GRUPO.get(t, ""), "#555")
    alternativo = GRUPO.get(t) in EXCLUIR_TOP
    P = [f'<h3><span class="chip" style="background:{color}"></span>{e(t)} · {e(m["nombre"])}</h3>',
         f'<p class="exp-ver"><b>En pocas palabras.</b> {resumen}<br>Tendencia frente a la liquidez: <b>{tit}</b>.</p>']
    # Qué dice del mercado
    fuerte, debil = LECTURA_MOTOR.get(t, ("", ""))
    if fuerte:
        if q in ("LIDERANDO",):
            lec = fuerte
        elif q == "REZAGADO":
            lec = debil
        elif q == "MEJORANDO":
            lec = f"{debil} <i>Si la recuperación continúa:</i> {fuerte[0].lower() + fuerte[1:]}"
        else:
            lec = f"{fuerte} <i>Si sigue perdiendo ventaja:</i> {debil[0].lower() + debil[1:]}"
        P.append(f'<p><span class="et">Qué dice del mercado</span> {lec}</p>')
    # Qué hacer
    hacer = ("Solo referencia: es una cobertura o una estrategia, no un motor que se rote por tendencia."
             if alternativo else QUE_HACER[m["fase"]])
    avisos = []
    if math.hypot(xs[-1] - 100, ys[-1] - 100) < 1.0:
        avisos.append("Está muy cerca del punto neutro: señal débil, puede cambiar de situación con poco movimiento.")
    elif math.hypot(dx, dy) < 0.4:
        avisos.append("Casi sin movimiento en el último mes: señal débil.")
    extra_prov = ""
    if m.get("prov"):
        extra_prov = (f' Las reglas usan solo semanas cerradas (la última, la del {fd(f_(m["fecha_cerrada"]))}).'
                      + (f' Con los datos provisionales hasta el {fd(f_(fechas[-1]))} pasaría a fase <b>{nombre_fase(m["fase_prov"]).lower()}</b>: '
                         'se confirmará o no con el cierre del viernes.'
                         if m.get("fase_prov") and m["fase_prov"] != m["fase"] else
                         f' Con los datos provisionales hasta el {fd(f_(fechas[-1]))} seguiría en la misma fase.'))
    P.append(f'<p><span class="et">Qué hacer según las reglas</span> Fase {nombre_fase(m["fase"]).lower()}. {hacer}{extra_prov}</p>')
    if avisos:
        P.append('<p class="exp-aviso">' + "<br>".join(avisos) + "</p>")
    P.append(_senales_html(m))
    # Rentabilidades
    rents = m.get("rents") or {}
    if rents:
        nombres_p = {4: "Último mes", 13: "3 meses", 26: "6 meses"}
        filas = "".join(f"<tr><td>{nombres_p[k]}</td><td>{_con_signo(a)}</td><td>{_con_signo(b)}</td>"
                        f"<td><b>{_con_signo(a - b, 1, '')}</b></td></tr>" for k, (a, b) in sorted(rents.items()))
        P.append(f'<p><span class="et">Rentabilidad hasta el {fd(f_(fechas[-1]))}{" (provisional)" if m.get("prov") else ""}</span></p>'
                 f'<table class="exp-tabla"><tr><th></th><th>{e(t)}</th><th>Liquidez (BIL)</th><th>Diferencia (puntos)</th></tr>{filas}</table>')
    # Recorrido
    P.append(f'<p><span class="et">Cómo ha llegado hasta aquí (últimas 24 semanas)</span></p>'
             + _recorrido(runs, fechas, f_, "semana", "semanas", CUAD_MOTOR, TRAMO_MOTOR, provisional=bool(m.get("prov"))))
    if t in NOTA_ALTERNATIVO:
        P.append(f'<p class="nota">{NOTA_ALTERNATIVO[t]}</p>')
    if m.get("prov"):
        P.append(f'<p class="nota">El último punto ({fd(f_(fechas[-1]))}) es provisional: es el último cierre disponible de la semana en curso.</p>')
    P.append(f'<p class="nota">"Por delante" o "por detrás" de la liquidez compara su evolución reciente frente a las letras del Tesoro '
             f'con su media de los últimos 6 meses. Fuerza a largo plazo ahora {fmt(xs[-1], 1)} (100 = esa media); fuerza a corto plazo {fmt(ys[-1], 1)} '
             f'(100 = sin cambio en {IMPULSO_SEM} semanas; hace 4 semanas, {fmt(ys[-5], 1)}).</p>')
    return "".join(P)


def _senales_html(m):
    """Las 4 señales de agotamiento con su valor actual, su umbral y si cuentan para la fase en este motor."""
    if m.get("rsi") is None or "f_alc" not in m:
        return ""
    subida = m.get("alc", 0) > 0 or (m.get("baj", 0) == 0 and m["xs"][-1] >= 100)
    r, d, pd_, prs, dsd = m["rsi"], m.get("dist40"), m.get("p_dist40"), m.get("p_rs"), m.get("desde")
    lado = "alc" if subida else "baj"
    activas, validas = m["f_" + lado], set(m["v_" + lado])

    def fila(k, nombre, como, valor):
        cuenta = '<b>cuenta</b>' if k in validas else '<span class="nota">solo información</span>'
        return (f'<tr><td>{"✔" if activas[k] else "—"}</td><td><b>{nombre}</b><br><span class="nota">{como}</span></td>'
                f'<td>{valor}<br>{cuenta}</td></tr>')
    if subida:
        tit = "Señales de cansancio de la subida"
        filas = [fila("rsi", "RSI semanal muy alto", f"RSI de 14 semanas por encima de {RSI_SOBRECOMPRA}", f"RSI {fmt(r, 0)}"),
                 fila("dist", "Precio muy alejado por encima de su media",
                      f"distancia a la media de 40 semanas entre el 10 % más alto de su historia (desde {dsd})",
                      f"{_con_signo(d)} · percentil {fmt(pd_, 0)}"),
                 fila("rs", "Fuerza frente a la liquidez en máximos",
                      f"cociente motor ÷ letras del Tesoro por encima de su percentil 90 (desde {dsd})", f"percentil {fmt(prs, 0)}"),
                 fila("div", "Divergencia bajista",
                      "precio a menos de un 2 % de su máximo de 26 semanas y RSI 10 puntos o más por debajo de su máximo de 26 semanas",
                      "sí" if activas["div"] else "no")]
    else:
        tit = "Señales de agotamiento de la caída"
        filas = [fila("rsi", "RSI semanal muy bajo", f"RSI de 14 semanas por debajo de {RSI_SOBREVENTA}", f"RSI {fmt(r, 0)}"),
                 fila("dist", "Precio muy alejado por debajo de su media",
                      f"distancia a la media de 40 semanas entre el 10 % más bajo de su historia (desde {dsd})",
                      f"{_con_signo(d)} · percentil {fmt(pd_, 0)}"),
                 fila("rs", "Fuerza frente a la liquidez en mínimos",
                      f"cociente motor ÷ letras del Tesoro por debajo de su percentil 10 (desde {dsd})", f"percentil {fmt(prs, 0)}"),
                 fila("div", "Divergencia alcista",
                      "precio a menos de un 2 % de su mínimo de 26 semanas y RSI 10 puntos o más por encima de su mínimo de 26 semanas",
                      "sí" if activas["div"] else "no")]
    n_c = len(m["c_" + lado])
    if validas:
        resumen = (f'· Cuentan para la fase en este tipo de activo: {len(validas)} de 4 (activas ahora: {n_c}). '
                   f'Con 1 activa, la fase pasa a {"madurez" if subida else "suelo"}.')
    else:
        resumen = '· En este tipo de activo no cuenta ninguna para la fase: no han funcionado en las pruebas con datos.'
    return (f'<p><span class="et">{tit}</span> <span class="nota">{resumen} Semana cerrada, precio sin dividendos.</span></p>'
            f'<table class="exp-tabla senales">{"".join(filas)}</table>')


NOTA_ALTERNATIVO = {
    "VIXY": "En la volatilidad, una tendencia alcista significa que aumenta el miedo en el mercado.",
    "BTAL": "En el anti-beta, una tendencia alcista suele coincidir con caídas de la bolsa o con rotación hacia valores defensivos.",
}


# ----------------------------------------------------------------------------
# RÉGIMEN MACRO (crecimiento × inflación) y lectura de cada variable
# ----------------------------------------------------------------------------

REGIMENES = {
    (True, False): ("RECUPERACIÓN", "crecimiento mejorando e inflación bajando",
                    "Históricamente, el mejor entorno para la bolsa. Los bonos aguantan.",
                    "Favorece: bolsa, sobre todo cíclica; crédito. Penaliza: poco."),
    (True, True): ("SOBRECALENTAMIENTO", "crecimiento mejorando e inflación subiendo",
                   "Suelen ir mejor las materias primas y la energía; los bonos largos sufren. Aquí las buenas noticias económicas "
                   "pueden ser malas para el mercado: alejan las bajadas de tipos.",
                   "Favorece: materias primas, energía, value. Penaliza: bonos largos; bolsa cara si suben los tipos."),
    (False, True): ("ESTANFLACIÓN", "crecimiento empeorando e inflación subiendo",
                    "El peor entorno para la bolsa y los bonos a la vez. Históricamente aguantan mejor la liquidez, las materias primas, "
                    "el oro y las estrategias de tendencia.",
                    "Favorece: liquidez, materias primas, oro, tendencia (managed futures). Penaliza: bolsa y bonos."),
    (False, False): ("DESACELERACIÓN", "crecimiento empeorando e inflación bajando",
                     "Suelen ir mejor los bonos del Tesoro. Al principio, los datos económicos flojos pueden ser buenos para la bolsa "
                     "porque anticipan bajadas de tipos; si la economía entra en recesión, dejan de serlo.",
                     "Favorece: bonos del Tesoro, calidad. Penaliza: materias primas; bolsa cíclica si llega la recesión."),
}
INFLACION_ALTA = 3.0   # % interanual: por encima, la Fed tiene poco margen (objetivo 2 %). Criterio.


def regimen_macro(mac, clave):
    inf, cre = mac.get(clave[0]), mac.get(clave[1])
    if not inf or not cre:
        return None
    sube_c, sube_i = cre["impulso"] > 0, inf["impulso"] > 0
    nom, desc, lectura, favor = REGIMENES[(sube_c, sube_i)]
    return {"nombre": nom, "desc": desc, "lectura": lectura, "favor": favor, "sube_c": sube_c, "sube_i": sube_i,
            "inf": inf["valor"], "inf_alta": inf["valor"] >= INFLACION_ALTA, "cre": cre["valor"],
            "f_inf": inf["fecha"], "f_cre": cre["fecha"]}


def lectura_macro(corto, v, reg):
    """Qué suele significar para el mercado el movimiento actual de la variable, según el régimen."""
    sube = v["impulso"] > 0
    niv = v["nivel"]
    if corto == "Inflación":
        if sube:
            t = "Malo para los bonos: más inflación suele traer tipos más altos durante más tiempo."
            if v["valor"] >= INFLACION_ALTA:
                t += (f" Con la inflación en {fmt(v['valor'], 1)} %, por encima del objetivo del 2 % de la Fed, hay poco margen para "
                      "bajar tipos, lo que también pesa sobre la bolsa cara.")
            t += " Históricamente favorece a materias primas, energía y estrategias de tendencia."
        else:
            t = "Favorable para los bonos y, si el crecimiento aguanta, para la bolsa: abre la puerta a bajadas de tipos."
            if v["valor"] >= INFLACION_ALTA:
                t += f" Aun así sigue en {fmt(v['valor'], 1)} %, por encima del objetivo del 2 %: la Fed puede tardar en reaccionar."
        return t
    if corto == "Crecimiento":
        zona = "en terreno de expansión (por encima de 0)" if v["valor"] > 0 else "en terreno de contracción (por debajo de 0)"
        if reg is None:
            return f"Las encuestas están {zona}."
        if sube and (reg["sube_i"] or reg["inf_alta"]):
            t = ("Buena noticia para los beneficios empresariales, pero con la inflación "
                 f"{'subiendo' if reg['sube_i'] else 'todavía alta'} puede ser mala noticia para el mercado: aleja las bajadas de tipos "
                 "y presiona a los bonos. Es el caso típico de «las buenas noticias son malas».")
        elif sube:
            t = "Favorable para la bolsa y el crédito: más beneficios sin presión de tipos."
        elif reg["sube_i"]:
            t = "Combinación de riesgo: la economía se enfría mientras la inflación sube (estanflación). Malo para la bolsa y los bonos a la vez."
        else:
            t = ("Mientras la economía siga en expansión, un enfriamiento puede ser buena noticia para la bolsa a corto plazo porque "
                 "anticipa bajadas de tipos: es el caso típico de «las malas noticias son buenas». Si deriva en recesión deja de serlo, "
                 "porque caen los beneficios. Favorable para los bonos del Tesoro.")
        return f"Las encuestas están {zona}. {t}"
    if corto == "Crédito (estrés)":
        if sube:
            t = ("El mercado exige más interés por prestar a empresas: crece el miedo a impagos. Suele anticipar o acompañar caídas "
                 "de la bolsa y del high yield.")
            if niv >= 80:
                t += " Además está en zona alta para su historia: estrés serio."
        else:
            t = "Menos miedo a impagos: entorno favorable para la bolsa y el crédito."
            if niv >= 80:
                t += (" El diferencial sigue alto pero ya baja: es la señal típica de que lo peor del estrés ha pasado "
                      "(condición «crédito girando» de la entrada).")
            elif niv <= 20:
                t += " Pero está muy bajo para su historia: complacencia, queda poco margen de mejora."
        return t
    if corto == "Liquidez":
        if sube:
            return ("La Fed deja más dinero en el sistema financiero: suele apoyar a los activos de riesgo. "
                    "Relación muy seguida por el mercado, pero con poca evidencia académica sólida.")
        return ("La Fed retira dinero del sistema financiero: viento en contra para los activos de riesgo. "
                "Relación muy seguida por el mercado, pero con poca evidencia académica sólida.")
    return ""


def _ritmo_hist(imp, p):
    if imp > 0 and p >= 90:
        return "de las subidas más fuertes de su historia"
    if imp > 0 and p >= 70:
        return "subida mayor de lo habitual"
    if imp < 0 and p <= 10:
        return "de las bajadas más fuertes de su historia"
    if imp < 0 and p <= 30:
        return "bajada mayor de lo habitual"
    return "ritmo dentro de lo habitual"


UNIDAD_MACRO = {"Inflación": " %", "Crecimiento": "", "Crédito (estrés)": " puntos", "Liquidez": " billones $"}


def narrativa_macro(corto, v, color, reg):
    """Texto en lenguaje de mercado con la dinámica de una variable del mapa macro."""
    fechas, n = v["fechas"], len(v["rx"])
    if n < 2:
        return ""
    mensual = v["frecuencia"] == "m"
    f_ = (lambda d: f"{d:%m-%Y}") if mensual else (lambda d: f"{d:%d-%m-%Y}")
    sg, pl = ("mes", "meses") if mensual else ("semana", "semanas")
    qs = [cuadrante(x, y, 50, CUAD_MACRO) for x, y in zip(v["rx"], v["ry"])]
    runs = _tramos(qs)
    imp = v["impulso"]
    if imp > 0:
        tit = ("SUBIENDO CADA VEZ MÁS DEPRISA" if v["acelera3"] else
               "SUBIENDO, PERO CADA VEZ MÁS DESPACIO" if v["frenando3"] else "SUBIENDO")
    elif imp < 0:
        tit = ("BAJANDO CADA VEZ MÁS DEPRISA" if v["acelera3"] else
               "BAJANDO, PERO CADA VEZ MÁS DESPACIO" if v["frenando3"] else "BAJANDO")
    else:
        tit = "SIN CAMBIOS"
    dec = 0 if abs(v["valor"]) >= 1000 else 2
    uni = UNIDAD_MACRO.get(corto, "")
    per = f'{v["periodos"]} {"meses" if mensual else "semanas"}'
    cambio = _con_signo(imp, 2, " %" if v["modo"] == "pct" else " puntos")
    niv = v["nivel"]
    pista = ""
    if niv >= 80 and imp > 0 and v["frenando3"]:
        pista = " Alta y subiendo cada vez más despacio: es lo típico cerca de un techo."
    elif niv <= 20 and imp < 0 and v["frenando3"]:
        pista = " Baja y cayendo cada vez más despacio: es lo típico cerca de un suelo."
    P = [f'<h3><span class="chip" style="background:{color}"></span>{e(corto)}</h3>',
         f'<p class="exp-ver"><b>En pocas palabras.</b> Está en {fmt(v["valor"], dec)}{uni} ({fd(f_(v["fecha"]))}) y '
         f'{"sube" if imp > 0 else "baja" if imp < 0 else "no cambia"}: {cambio} en {per}, {_ritmo_hist(imp, v["nivel_imp"])}.{pista}'
         f'<br>Tendencia: <b>{tit}</b>.</p>',
         f'<p><span class="et">Qué significa para el mercado</span> {lectura_macro(corto, v, reg)}</p>',
         f'<p><span class="et">Frente a su historia</span> Percentil {fmt(niv, 0)} de toda su historia (desde {fd(v["desde"])}): '
         f'más alta que el {fmt(niv, 0)} % de los datos desde entonces. Hace 24 semanas estaba en {fmt(v["vals"][0], dec)}{uni} '
         f'(percentil {fmt(v["rx"][0], 0)}).</p>',
         f'<p><span class="et">Cómo ha llegado hasta aquí (últimas 24 semanas)</span></p>'
         + _recorrido(runs, fechas, f_, sg, pl, CUAD_MACRO, TRAMO_MACRO, mensual),
         f'<p class="nota">Fase según las reglas: {nombre_fase_macro(v["fase"]).lower()}. "Nivel típico" = su mediana histórica (percentil 50). '
         f'{"Dato mensual: un punto por mes." if mensual else "Cierres semanales."}</p>']
    return "".join(P)


# ----------------------------------------------------------------------------
# PROGRAMA PRINCIPAL
# ----------------------------------------------------------------------------

def main():
    os.makedirs(CARPETA_WEB, exist_ok=True)
    open(os.path.join(CARPETA_WEB, ".nojekyll"), "w").close()

    # --- Descargas
    precios = {}
    # Orden por importancia: la referencia y los índices de las condiciones primero
    primero = [REFERENCIA, "SPY", "URTH", "IEMG", "RSP", "QQQ", "VGK", "ACWI"]
    orden = primero + [t for t in [m for m, _ in MOTORES] + OTROS_TIINGO if t not in primero]
    copia = copia_precios_leer()
    disponibles = TIINGO_LIMITE_HORA - tiingo_usadas_ultima_hora() - 1   # 1 de margen
    for t in orden:
        s = None
        if disponibles >= 2:          # siempre queda 1 para los precios de la semana en curso
            disponibles -= 1
            s = seguro(f"Precio {t}", tiingo, t, "daily" if t in DIARIOS_TIINGO else "weekly")
            if s is not None:
                copia[t] = (s, BRUTO.get(t, s))
            time.sleep(0.5)
        if s is None and t in copia:
            s, bruto = copia[t]
            BRUTO[t] = bruto
            motivo = "límite horario de Tiingo" if disponibles < 2 else "descarga fallida"
            AVISOS.append((f"Precio {t}", f"{motivo}; copia guardada con último dato del {s.index[-1]:%d-%m-%Y}"))
        if s is not None:
            precios[t] = s
            registrar(f"Precio {t}", s[s.index <= HOY])
    copia_precios_guardar({t: v for t, v in copia.items() if t in orden})
    fr = {}
    for sid in FRED_SERIES:
        s = seguro(FRED_SERIES[sid], fred, sid)
        if s is not None:
            fr[sid] = s
            registrar(FRED_SERIES[sid], s)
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
                    AVISOS.append((f"Cboe {n} de hoy", f"cotización del cierre no disponible ({str(ex)[:60]}); se usa el último cierre publicado"))
            cb[n] = s
            registrar(f"Cboe {n}", s)
    sh = seguro("CAPE / ECY (Shiller)", shiller)
    if sh is not None:
        registrar("CAPE / ECY (Shiller)", sh["CAPE"].dropna())
    fci = seguro("FCI-G (Reserva Federal)", fcig)
    registrar("FCI-G (Reserva Federal)", fci)
    pc = seguro("Ratio put/call (Cboe)", actualizar_putcall)
    if pc is not None:
        registrar("Ratio put/call (Cboe)", pc)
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
    # --- Bloques ampliados (ronda 13) y estado de cada dato
    bloques.iniciar(globals())
    for n, s_ in cb.items():
        bloques.meta_simple(f"CBOE:{n}", "Cboe", s_.index[-1], "D", publicacion=f"Índice {n}",
                            url=f"https://www.cboe.com/us/indices/dashboard/{n.lower()}/")
    if move is not None:
        bloques.meta_simple("CNBC:MOVE", "CNBC", move.index[-1], "D", publicacion="ICE BofA MOVE", url="https://www.cnbc.com/quotes/.MOVE")
    if fci is not None:
        bloques.meta_simple("FED:FCIG", "Reserva Federal", fci.index[-1], "M", publicacion="FCI-G",
                            url="https://www.federalreserve.gov/econres/notes/feds-notes/a-new-index-to-measure-us-financial-conditions-20230630.html")
    if sh is not None:
        bloques.meta_simple("SHILLER", "Robert Shiller", sh["CAPE"].dropna().index[-1], "M", publicacion="CAPE y ECY",
                            url="https://shillerdata.com/")
    if precios:
        bloques.meta_simple("TIINGO", "Tiingo", min(s_.index[-1] for s_ in precios.values()), "W",
                            publicacion=f"Precios de {len(precios)} fondos cotizados (cierre semanal)", url="https://www.tiingo.com/")
    DB = bloques.descargar(fr)
    # --- Series semanales (solo semanas cerradas: las reglas usan siempre estas)
    W = {t: semanal(s) for t, s in precios.items()}
    ref_w = W.get(REFERENCIA)

    # --- Semana en curso (provisional): último cierre disponible, solo para mapas, explicaciones y base 100
    PROV = {}   # ticker -> (fecha real, valor ajustado)
    ult = None
    if ref_w is not None and disponibles >= 1:
        ult = seguro("Precios de la semana en curso (Tiingo IEX)", iex_ultimos)
    elif ref_w is not None:
        AVISOS.append(("Precios de la semana en curso", "límite horario de Tiingo: hoy solo semanas cerradas"))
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
    sq = seguro("Gamma de los creadores de mercado (SqueezeMetrics)", squeeze_gex)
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

    def precio_ext(t):
        if t in PROV_B:
            return pd.concat([precio(t), pd.Series([PROV_B[t]], index=[ETQ_PROV])])
        return precio(t)

    def extendida(t):
        if t in PROV:
            return pd.concat([W[t], pd.Series([PROV[t][1]], index=[ETQ_PROV])])
        return W[t]
    ref_p = extendida(REFERENCIA) if ref_w is not None else None

    # --- Mapa de rotación de motores
    motores = []
    if ref_w is not None:
        for t, nombre in MOTORES:
            if t not in W or W[t] is None:
                continue
            rs, X, Y = rrg(W[t], ref_w)
            if len(Y) < 12:
                continue
            XY = pd.concat([X, Y], axis=1).dropna()
            X, Y = XY.iloc[:, 0], XY.iloc[:, 1]
            f, extra = fase_motor(precio(t).loc[:rs.index[-1]], rs, X, Y, t)
            prov = t in PROV
            f_prov = None
            if prov:
                rs_p, X_p, Y_p = rrg(extendida(t), ref_p)
                XYp = pd.concat([X_p, Y_p], axis=1).dropna()
                if len(XYp) and XYp.index[-1] == ETQ_PROV:
                    X_v, Y_v = XYp.iloc[:, 0], XYp.iloc[:, 1]
                    f_prov = fase_motor(precio_ext(t).loc[:rs_p.index[-1]], rs_p, X_v, Y_v, t)[0]
                else:
                    prov = False
            if not prov:
                X_v, Y_v = X, Y
            fechas = list(X_v.index[-24:])
            if prov:
                fechas[-1] = PROV[t][0]
            r_m = r_ref = None
            try:
                r_m = (W[t].loc[fechas[-1]] / W[t].loc[fechas[0]] - 1) * 100
                r_ref = (ref_w.loc[fechas[-1]] / ref_w.loc[fechas[0]] - 1) * 100
            except Exception:  # noqa
                pass
            # Rentabilidades a 4, 13 y 26 semanas (motor y letras), hasta el último dato (provisional si lo hay)
            rents = {}
            pm_, pr_ = (extendida(t), ref_p) if prov else (W[t], ref_w)
            for k in (4, 13, 26):
                if len(pm_) > k and len(pr_) > k:
                    rents[k] = ((pm_.iloc[-1] / pm_.iloc[-1 - k] - 1) * 100, (pr_.iloc[-1] / pr_.iloc[-1 - k] - 1) * 100)
            motores.append({"t": t, "nombre": nombre, "X": X.iloc[-1], "Y": Y.iloc[-1],
                            "xs": list(X_v.iloc[-24:].values), "ys": list(Y_v.iloc[-24:].values),
                            "fechas": fechas, "r_m": r_m, "r_ref": r_ref, "rents": rents,
                            "prov": prov, "fase_prov": f_prov, "fecha_cerrada": X.index[-1],
                            "dy4": float(Y.iloc[-1] - Y.iloc[-5]),
                            "baja3": bool((Y.diff().iloc[-3:] < 0).all()),
                            "fase": f, "rsi": extra["rsi"], "alc": extra["alc"], "baj": extra["baj"],
                            "s_alc": extra["s_alc"], "s_baj": extra["s_baj"], "c_alc": extra["c_alc"], "c_baj": extra["c_baj"],
                            "v_alc": extra["v_alc"], "v_baj": extra["v_baj"], "f_alc": extra["f_alc"], "f_baj": extra["f_baj"],
                            "dist40": extra["dist40"], "p_dist40": extra["p_dist40"], "desde": extra["desde"], "div": extra["div"],
                            "p_rs": extra["p_rs"], "div_alc": extra["div_alc"], "div_baj": extra["div_baj"],
                            "fecha": X.index[-1]})

    # --- Vista en euros: motores pasados a euros y comparados con la liquidez en euros (€STR; antes de 10-2019, EONIA)
    motores_eur = []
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
        eurusd_w = semanal(eur_d["usd"])
        for t, nombre in MOTORES:
            if t == "FXE" or W.get(t) is None or caja_eur is None:
                continue
            fx = eurusd_w.reindex(W[t].index).ffill()
            px = (W[t] / fx).dropna()
            pb = (precio(t) / fx).dropna()
            if len(px) < 60:
                continue
            rs, X, Y = rrg(px, caja_eur)
            XY = pd.concat([X, Y], axis=1).dropna()
            if len(XY) < 12:
                continue
            X, Y = XY.iloc[:, 0], XY.iloc[:, 1]
            f, extra = fase_motor(pb.loc[:rs.index[-1]], rs, X, Y, t)
            m_usd = next((m for m in motores if m["t"] == t), None)
            motores_eur.append({"t": t, "nombre": nombre, "X": X.iloc[-1], "Y": Y.iloc[-1], "fase": f, "c_alc": extra["c_alc"],
                                "xs": list(X.iloc[-24:].values), "ys": list(Y.iloc[-24:].values), "fecha": X.index[-1],
                                "dy4": float(Y.iloc[-1] - Y.iloc[-5]), "fase_usd": m_usd["fase"] if m_usd else None})

    def tops(lista):
        cand = [m for m in lista if GRUPO.get(m["t"]) not in EXCLUIR_TOP]
        return (sorted([m for m in cand if m["fase"] in ("GIRO", "MADUREZ")], key=lambda z: (0 if z["fase"] == "GIRO" else 1, z["dy4"]))[:3],
                sorted([m for m in cand if m["fase"] == "ACELERACIÓN" and not m["c_alc"]], key=lambda z: -z["Y"])[:3],
                sorted([m for m in cand if m["fase"] == "ARRANQUE"], key=lambda z: -z["Y"])[:3])
    top_eur = tops(motores_eur) if motores_eur else ([], [], [])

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
    comun = puerta_comun(baa_w, ratio_vix_w)
    conds = []
    for t, nom, eeuu in INDICES_COND:
        c = condicion_indice(W.get(t), ref_w, comun, ecy, eeuu, precio(t) if W.get(t) is not None else None, t)
        if c:
            c.update({"t": t, "nombre": nom})
            conds.append(c)
    if ecy is None:
        val_txt = "sin dato"
    elif ecy < 1.5:
        val_txt = "MUY CARA"
    elif ecy < 3:
        val_txt = "CARA"
    elif ecy < 4.5:
        val_txt = "RAZONABLE"
    else:
        val_txt = "BARATA"

    # TOP 3 (sin coberturas ni estrategias: volatilidad, managed futures, anti-beta)
    cand_top = [m for m in motores if GRUPO.get(m["t"]) not in EXCLUIR_TOP]
    top_salir = sorted([m for m in cand_top if m["fase"] in ("GIRO", "MADUREZ")],
                       key=lambda z: (0 if z["fase"] == "GIRO" else 1, z["dy4"]))[:3]
    top_ampliar = sorted([m for m in cand_top if m["fase"] == "ACELERACIÓN" and not m["c_alc"]],
                         key=lambda z: -z["Y"])[:3]
    top_construir = sorted([m for m in cand_top if m["fase"] == "ARRANQUE"], key=lambda z: -z["Y"])[:3]

    # Por qué está (o no) cada motor en el TOP 3
    def motivo_fase(m):
        X_, Y_ = fmt(m["X"], 1), fmt(m["Y"], 1)
        if m["fase"] == "GIRO":
            return f"largo plazo {X_} (≥ 100: mejor que la liquidez) pero corto plazo {Y_} (< 100: se da la vuelta)"
        if m["fase"] == "MADUREZ":
            por = []
            if m.get("baja3"):
                por.append("corto plazo bajando 3 semanas seguidas")
            if m["c_alc"]:
                por.append("cansancio que cuenta: " + ", ".join(NOMBRE_SENAL[k] for k in m["c_alc"]))
            return f"largo plazo {X_} y corto plazo {Y_} (≥ 100), pero " + " y ".join(por)
        if m["fase"] == "ACELERACIÓN":
            return f"largo plazo {X_} y corto plazo {Y_} (≥ 100), sin frenar 3 semanas y sin cansancio que cuente"
        if m["fase"] == "ARRANQUE":
            return f"largo plazo {X_} (< 100: aún peor que la liquidez) pero corto plazo {Y_} (≥ 100: mejorando)"
        if m["fase"] == "SUELO":
            return f"largo plazo {X_} y corto plazo {Y_} (< 100) con señal de suelo; falta que el corto plazo pase de 100"
        return f"largo plazo {X_} y corto plazo {Y_} (< 100) sin señal de suelo"

    def cambio_cp(m):
        d = m["dy4"]
        if abs(d) < 0.05:
            return "en el último mes su fuerza a corto plazo apenas ha cambiado"
        return (f'en el último mes su fuerza a corto plazo ha {"subido" if d > 0 else "bajado"} {fmt(abs(d), 2)} puntos '
                f'({"se recupera" if d > 0 else "se deteriora"})')

    TOP_MOTIVO = {}
    for nom_top, lista, orden_txt in (
            ("Salir", top_salir, lambda m: (f'orden: {"en giro (va antes que los que están en madurez)" if m["fase"] == "GIRO" else "en madurez (va detrás de los que están en giro)"}; '
                        + cambio_cp(m) + '; en la lista va antes el que más cae')),
            ("Ampliar", top_ampliar, lambda m: f'orden: mayor fuerza a corto plazo ({fmt(m["Y"], 1)})'),
            ("Construir", top_construir, lambda m: f'orden: mayor fuerza a corto plazo ({fmt(m["Y"], 1)})')):
        for k, m in enumerate(lista, 1):
            TOP_MOTIVO[m["t"]] = (f"{nom_top} · n.º {k}", motivo_fase(m) + "; " + orden_txt(m))
    for m in motores:
        if m["t"] in TOP_MOTIVO:
            continue
        if GRUPO.get(m["t"]) in EXCLUIR_TOP:
            TOP_MOTIVO[m["t"]] = ("No entra", "cobertura o estrategia: solo referencia")
        elif m["fase"] in ("GIRO", "MADUREZ"):
            TOP_MOTIVO[m["t"]] = ("Fuera (salir)", motivo_fase(m) + '; ' + cambio_cp(m) + '; hay 3 que caen más deprisa o están en giro')
        elif m["fase"] in ("ACELERACIÓN", "ARRANQUE"):
            TOP_MOTIVO[m["t"]] = (f'Fuera ({"ampliar" if m["fase"] == "ACELERACIÓN" else "construir"})',
                                  motivo_fase(m) + '; hay 3 con más fuerza a corto plazo')
        else:
            TOP_MOTIVO[m["t"]] = ("No entra", motivo_fase(m))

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
        b100 = {"f": fechas_b, "s": ser, "ref": REFERENCIA, "prov": con_prov,
                "c": {m["t"]: COLOR_GRUPO.get(GRUPO.get(m["t"], ""), "#555") for m in motores},
                "n": {**{m["t"]: m["nombre"] for m in motores}, REFERENCIA: "Letras del Tesoro"}}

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
        add(variable_macro("Inflación (IPC interanual, %)", (cpi_m / cpi_m.shift(12) - 1).dropna() * 100, "m", 6))
    enc = [mensual(fr[k]) for k in ("GACDFSA066MSFRBPHI", "GACDISA066MSFRBNY") if k in fr]
    if enc:
        crec = pd.concat(enc, axis=1).dropna().mean(axis=1).rolling(3).mean().dropna()
        add(variable_macro("Crecimiento (encuestas Fed, media 3 meses)", crec, "m", 6))
    if baa_w is not None:
        add(variable_macro("Estrés de crédito: diferencial Baa − Tesoro 10 años (puntos)", baa_w, "s", 13))
    if liq_w is not None:
        add(variable_macro("Liquidez neta de la Fed (billones $)", liq_w, "s", 13, "pct"))
    for sid, per in (("NFCI", 13), ("T10Y3M", 13), ("DFII10", 13), ("T10YIE", 13)):
        if sid in fr:
            add(variable_macro(FRED_SERIES[sid], semanal(fr[sid]), "s", per))
    if "DTWEXBGS" in fr:
        add(variable_macro("Dólar (índice amplio)", semanal(fr["DTWEXBGS"]), "s", 13, "pct"))
    if "ICSA" in fr:
        add(variable_macro("Peticiones de subsidio (media 4 semanas)", semanal(fr["ICSA"]).rolling(4).mean().dropna(), "s", 13, "pct"))
    if "SAHMREALTIME" in fr:
        add(variable_macro("Regla de Sahm", mensual(fr["SAHMREALTIME"]), "m", 6))
    if fci is not None:
        pass  # FCI-G retirado de la vista (redundante con el NFCI)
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
    vxtlt_w = semanal(cb["VXTLT"]) if "VXTLT" in cb else None
    if vxtlt_w is not None:
        pass  # VXTLT retirado (redundante con el MOVE)
    move_w = semanal(move) if move is not None else None
    if move_w is not None:
        add(variable_macro("Volatilidad de los tipos (MOVE)", move_w, "s", 13))
    m2_yoy = None
    if "M2SL" in fr:
        m2_m = mensual(fr["M2SL"])
        m2_yoy = ((m2_m / m2_m.shift(12) - 1) * 100).dropna()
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
        AVISOS.append(("Capitulación a corto", f"no se pudo calcular: {ex}"))

    # --- Convicción
    votos = {}
    crec_v = mac.get("Crecimiento (encuestas Fed, media 3 meses)")
    sub_v = mac.get("Peticiones de subsidio (media 4 semanas)")
    sahm = fr["SAHMREALTIME"].iloc[-1] if "SAHMREALTIME" in fr else None
    if crec_v and sub_v:
        mejora_c = crec_v["impulso"] > 0
        mejora_s = sub_v["impulso"] < 0
        if (sahm is not None and sahm >= 0.5) or (not mejora_c and not mejora_s):
            votos["A · Ciclo económico"] = -1
        elif mejora_c and mejora_s:
            votos["A · Ciclo económico"] = 1
        else:
            votos["A · Ciclo económico"] = 0
    if baa_w is not None and ratio_vix_w is not None and len(baa_w) > 14:
        sube = baa_w.iloc[-1] > baa_w.iloc[-14]
        rv = ratio_vix_w.iloc[-1]
        votos["B · Estrés"] = 1 if (not sube and rv < 1) else -1 if (sube and rv > 1) else 0
    if liq_w is not None and "NFCI" in fr:
        nf = semanal(fr["NFCI"])
        l_sube = liq_w.iloc[-1] > liq_w.iloc[-14]
        n_baja = nf.iloc[-1] < nf.iloc[-14]
        votos["C · Liquidez"] = 1 if (l_sube and n_baja) else -1 if (not l_sube and not n_baja) else 0
    if sent_ecy is not None:
        votos["E+F+G · Valoración, técnico y sentimiento"] = -1 if sent_ecy > 80 else 1 if sent_ecy < 20 else 0
    fase_acwi = next((m["fase"] for m in motores if m["t"] == "ACWI"), None)
    direccion = None
    if fase_acwi:
        direccion = 1 if fase_acwi in ("SUELO", "ARRANQUE", "ACELERACIÓN") else -1
    coinciden = sum(1 for v in votos.values() if direccion is not None and v == direccion)
    conv = ["NINGUNA", "BAJA", "MEDIA", "ALTA", "TOTAL"][min(coinciden, 4)]
    ritmo = ("No construir" if coinciden <= 1 else "Completar el tramo en 2–3 meses" if coinciden <= 3
             else "Completar el tramo en 1 mes")
    conv_n = min(coinciden, 4)
    d_txt = d_txt_html = None
    if "DSPX" in cb and "COR3M" in cb:
        p_d, p_c = pct(cb["DSPX"]), pct(cb["COR3M"])
        d_txt = ("Favorable a selección de valores (alfa)" if (p_d > 60 and p_c < 40)
                 else "Favorable a índice (beta)" if (p_d < 40 and p_c > 60) else "Neutral")
        d_txt_html = (f'{e(d_txt)} <span class="nota">· dispersión: percentil {fmt(p_d, 0)} (desde {fd(cb["DSPX"].index[0].year)}) · '
                      f'correlación: percentil {fmt(p_c, 0)} (desde {fd(cb["COR3M"].index[0].year)})</span>')

    # --- Calendario y estacionalidad
    eventos, en_blackout = calendario()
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
    bloques.FASE_LIQ = nombre_fase_macro(_liq["fase"]) if _liq else None
    bloques.calcular(DB, fr, W, sh, move)
    H = []
    rrg_datos = {}
    H.append(CABECERA.replace("{{FECHA}}", f"{AHORA + pd.Timedelta(hours=1):%d-%m-%Y %H:%M}")
             .replace("</style>", bloques.CSS + "</style>"))
    H.append("<!--RESUMEN_TEXTO-->")

    # ===== PESTAÑA 1: DECISIÓN (pocos indicadores, todos comprobados con la historia; ver claude/diagnosticador-retro.md)
    H.append('<section id="t1" class="pest activa">')
    cap_l = sent_ecy is not None and sent_ecy < 20
    miedo = sent is not None and sent < 20
    cond_t = {c["t"]: c for c in conds}
    exp_motores = {}
    BLQ = {b["id"]: b for b in bloques.BLOQUES}

    def techo_ecy(x):
        if x is None:
            return None, "sin dato"
        return (0, "NADA") if x < 1.5 else (1 / 3, "1/3") if x < 3 else (2 / 3, "2/3") if x < 4.5 else (1, "TODO")

    # --- Salidas de dinero de fondos y ETF de bolsa de EE. UU. (Fed, cuentas financieras Z.1, trimestral; ~10 semanas de retraso)
    flujos = None
    try:
        _z = {k: seguro(f"Fed Z.1 {k}", fred, k) for k in ("BOGZ1FA653064100Q", "BOGZ1FA563064100Q", "BOGZ1LM653064100Q", "BOGZ1LM563064100Q")}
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
    except Exception as ex:
        print("Flujos Z.1:", ex)
    sal_fondos = bool(flujos and flujos["senal"])

    # --- 1. Indexación
    t_val, t_txt = techo_ecy(ecy)
    c_spy = cond_t.get("SPY")
    tramo_spy = c_spy["tramo"] if c_spy else 0
    spy_pr = precio("SPY") if W.get("SPY") is not None else None
    tend_ok = bool(spy_pr is not None and len(spy_pr) > 41 and spy_pr.iloc[-1] > spy_pr.rolling(40).mean().iloc[-1])
    dist40 = (spy_pr.iloc[-1] / spy_pr.rolling(40).mean().iloc[-1] - 1) * 100 if spy_pr is not None and len(spy_pr) > 41 else None
    if sal_fondos:
        ind1_v = "TODO A LA INDEXACIÓN"
        ind1_a = (f"Grandes salidas de dinero de los fondos de bolsa ({_con_signo(flujos['flujo'], 0, '')} mil M$ en el trimestre que acabó en "
                  f"{flujos['ult']:%m-%Y}): históricamente, suelo de mercado. Completar la posición aunque la bolsa esté cara. Vigente hasta la "
                  f"próxima publicación (hacia {flujos['proxima']:%d-%m-%Y}).")
    elif cap_l:
        ind1_v, ind1_a = "TODO A LA INDEXACIÓN", "Capitulación a largo: entrar aunque pueda caer un 30–40 % más (2008)."
    elif tramo_spy and t_val and not tend_ok:
        ind1_v = "ENTRADA ABIERTA · ESPERAR A LA TENDENCIA"
        ind1_a = (f"Hay señales de entrada (tramo {tramo_spy}), pero el S&P 500 sigue por debajo de su media de 40 semanas: esperar a que la supere "
                  "para no comprar demasiado pronto (2001, 2008).")
    elif tramo_spy and t_val:
        objetivo = t_val * tramo_spy / 3
        ind1_v = f"TRAMO {tramo_spy} DE 3"
        ind1_a = (f"Indexar hasta el {fmt(100 * objetivo, 0)} % de lo que quieras tener indexado (veto/tope por valoración: {t_txt})"
                  + (" · miedo: construir poco a poco" if miedo else "") + ".")
    elif tramo_spy:
        ind1_v, ind1_a = "ENTRADA ABIERTA, PERO DEMASIADO CARO", (f"Hay señales de entrada (tramo {tramo_spy}), pero con la bolsa de EE. UU. tan cara "
                                                              "(ECY por debajo del 1,5 %) la regla no deja indexar nada: no ampliar.")
    else:
        ind1_v = "NO AMPLIAR"
        ind1_a = ("Entrada cerrada (0 de 3 tramos): no hay señales de suelo."
                  + (" Y aunque se abriera, con la bolsa de EE. UU. tan cara (ECY por debajo del 1,5 %) la regla no deja indexar nada." if t_val == 0
                     else f" Cuando se abra, el veto/tope por valoración permite como máximo {t_txt} de lo que quieras tener indexado."))
    ind1_ev = ("Salidas de fondos (1993–2026, umbral de 20 mil M$ de 2018 actualizado con la inflación, 8 trimestres): contando desde que se "
               "publica el dato, el S&P 500 subió de media un 13,3 % en 6 meses y un 20,1 % en 12 (un trimestre cualquiera, 12,1 %), sin ninguna "
               "caída de más del 10 % en esos 6 meses (peores: −9 % en 2002 y −7 % en 2025). En 2008 no saltó durante la caída, sino en marzo de 2009. "
               "1998–2026: con la entrada abierta, el S&P 500 subió de media un 12,2 % el año siguiente y acabó en pérdidas el 18 % de las "
               "veces; esperando además a que recupere su media de 40 semanas, un 15,0 % y solo el 4 %. Esperar evitó las entradas de 2001 y "
               "2008 (−16 % a −28 % al año siguiente). Plan completo: caída máxima −24 % frente a −55 % del S&P 500. Capitulación a largo: "
               "4 de 4 avisos positivos a 3–5 años.")
    ind1_det = [("Entrada del S&P 500", f'{c_spy["puntos"]}/6 puntos · tramo {tramo_spy} de 3' if c_spy else "sin dato"),
                ("Confirmación: S&P 500 sobre su media de 40 semanas", f"{'SÍ' if tend_ok else 'no'} ({_con_signo(dist40)})"),
                ("Valoración EE. UU. (ECY) y veto/tope por valoración", f"{fmt(ecy, 2, ' %')} · {val_txt} · máximo: {t_txt} de lo que quieras tener indexado"),
                ("Capitulación a largo (sentimiento con ECY < 20)", f"{fmt(sent_ecy, 0)} · {'SÍ' if cap_l else 'no'}"),
                ("Miedo (sentimiento sin CAPE < 20)", f"{fmt(sent, 0)} · {'SÍ' if miedo else 'no'}")]
    if flujos:
        ind1_det.append(("Salidas de fondos y ETF de bolsa de EE. UU. (Fed, trimestral)",
                         f"último trimestre publicado ({flujos['ult']:%m-%Y}): {_con_signo(flujos['flujo'], 0, '')} mil M$ · umbral: salidas de más de "
                         f"{fmt(flujos['umbral'], 1)} mil M$ (20 mil M$ de diciembre de 2018 actualizados con la inflación) · señal: "
                         f"{'SÍ' if flujos['senal'] else 'no'} · el umbral es hoy el {fmt(flujos['pct_hoy'], 2, ' %')} del patrimonio en bolsa de esos "
                         f"fondos · próxima publicación hacia {flujos['proxima']:%d-%m-%Y}"))
        ind1_det.append(("Veces que saltó (umbral de entonces y su % del patrimonio)",
                         " · ".join(f"{f:%m-%Y}: {_con_signo(v, 0, '')} mil M$ (umbral {fmt(u, 1)} = {fmt(p, 2, ' %')})" for f, v, u, p in flujos["casos"])))
    ind1_det += [(f"Entrada de {c['nombre']}", f"{c['puntos']}/6 · tramo {c['tramo']}") for c in conds if c["t"] != "SPY"]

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
            return {2: "EN TENDENCIA", 1: "A MEDIAS", 0: "FUERA"}[n]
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
    PESO = {"EN TENDENCIA": 100, "A MEDIAS": 50, "FUERA": 0}
    en_t = [x for x in tend if x["est"] == "EN TENDENCIA"]
    medias = [x for x in tend if x["est"] == "A MEDIAS"]
    fuera = [x for x in tend if x["est"] == "FUERA"]
    en_t_eur = [x for x in tend if x["est_eur"] == "EN TENDENCIA"]
    medias_eur = [x for x in tend if x["est_eur"] == "A MEDIAS"]
    mes_ref = tend[0]["mes"] if tend else None
    ind2_v = f"{len(en_t)} EN TENDENCIA · {len(medias)} A MEDIAS · {len(fuera)} FUERA" if tend else "sin dato"
    ind2_a = ("Cada motor: en tendencia, posición completa; a medias, la mitad; fuera, a liquidez. Revisar una vez al mes, con el cierre de mes."
              + (f" En euros: {len(en_t_eur)} en tendencia y {len(medias_eur)} a medias de {len(tend)}." if fx_w is not None else ""))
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
                         f"{'sube' if liq_w.iloc[-1] > liq_w.iloc[-14] else 'baja'} en 13 semanas"))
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
        ind4_v = "ESTRÉS EXTREMO · COMPRAR" if extremo else "SIN SEÑAL"
        ind4_a = ("El crédito lleva 13 semanas empeorando y el VIX está invertido (pánico): señal de compra. Puede seguir cayendo antes "
                  "de girarse (hasta un 22 % en 2020)." if extremo else
                  "Sin estrés extremo. Fuera de ese caso, el crédito no ha marcado diferencias claras: no cambia nada.")
        ind4_det = [("Diferencial Baa − Tesoro 10 años", f"{fmt(baa_w.iloc[-1], 2)} puntos · media de 40 semanas {fmt(ma40b.iloc[-1], 2)} · "
                     f"percentil {fmt(pct(baa_w), 0)} desde 1986"),
                    ("Estructura del VIX (VIX/VIX3M)", fmt(ratio_vix_w.iloc[-1], 2) if ratio_vix_w is not None else "sin dato")]
        for bid, nom in (("b-estres", "Estrés financiero y high yield"), ("b-riesgo", "Morosidad por tipo de préstamo"),
                         ("b-transmision", "Transmisión del crédito bancario")):
            if bid in BLQ:
                ind4_det.append((nom, BLQ[bid]["etiqueta"]))
    ind4_ev = ("2009–2026 (no hay VIX a 3 meses antes, así que 2008 no se puede comprobar): 16 episodios de estrés extremo. El S&P 500 "
               "subió de media un 25 % al año siguiente, frente al 15 % de una semana cualquiera, y ninguna vez acabó en pérdidas a un año "
               "(el peor caso, noviembre de 2010, quedó plano: −0,1 %). Antes de subir, cayó un 12–13 % más en 2011, 2018, 2022 y 2025, y un "
               "22 % en 2020. Fuera del estrés extremo, la posición del diferencial frente a su media de 40 semanas no daba una diferencia clara "
               "(+13,9 % frente a +9,7 % a un año, 1998–2026).")

    # --- 5. Valoración (rentabilidad esperada a 10 años)
    partes5 = [f"EE. UU. {val_txt.lower()} (ECY {fmt(ecy, 2, ' %')})"]
    msci = DB.get("msci") or {}
    u_ = msci.get("ultimo", {}) if isinstance(msci, dict) else {}
    usa_ = u_.get("EE. UU.")
    for reg_ in ("Europa", "Emergentes"):
        if usa_ and reg_ in u_:
            partes5.append(f"{reg_} {_con_signo((u_[reg_]['per_fwd'] / usa_['per_fwd'] - 1) * 100, 0)} de PER esperado")
    real10 = fr["DFII10"].iloc[-1] if "DFII10" in fr else None
    if real10 is not None:
        partes5.append(f"bono de EE. UU. a 10 años con rentabilidad real {fmt(real10, 2, ' %')} (percentil {fmt(pct(fr['DFII10']), 0)} desde 2003)")
    ind5_v = f"BOLSA EE. UU. {val_txt}" + (" · BONOS CON RENTABILIDAD REAL ALTA" if real10 is not None and pct(fr["DFII10"]) >= 80 else "")
    ind5_a = "Para 10 años: " + "; ".join(partes5) + "."
    ind5_ev = ("La valoración explica buena parte de la rentabilidad a 10 años, pero no sirve para elegir el momento (Campbell y Shiller, "
               "1998). Con un ECY entre el 1 % y el 2 %, el S&P 500 rindió de media un 4,2 % real anual los 10 años siguientes, frente al 6,7 % "
               "histórico (AAII con datos de Shiller). Por eso fija el veto/tope por valoración de la indexación.")
    ind5_det = [("Bolsa por regiones (MSCI)", BLQ["b-valoracion"]["linea"] if "b-valoracion" in BLQ else "sin dato"),
                ("Treasury para un inversor en euros", BLQ["b-cobertura"]["etiqueta"] if "b-cobertura" in BLQ else "sin dato")]

    # --- 6. Táctico (1–3 meses, solo la parte especulativa)
    sc = bool(cap_c and cap_c["n"] >= 6)
    ind6_v = "SEÑAL DE REBOTE" if sc else "SIN SEÑAL"
    ind6_a = ("Capitulación a corto: posible rebote de 1–3 meses. Solo la parte especulativa." if sc else
              f"Capitulación a corto: {cap_c['n'] if cap_c else '—'} de 8 indicios de pánico (hacen falta 6).")
    ind6_ev = ("14 avisos desde 1997: a 3 meses +10,6 % de media (en un periodo cualquiera, +3,7 %), pero 4 de 14 negativos a un año.")

    INDS = [("1", "Indexación", "largo plazo", "ind_index", ind1_v, ind1_a, ind1_ev, ind1_det, ind1_v not in ("NO AMPLIAR", "ENTRADA ABIERTA, PERO DEMASIADO CARO")),
            ("2", "Tendencia por motor", "medio plazo · revisión mensual", "ind_tend", ind2_v, ind2_a, ind2_ev, None, False),
            ("3", "Liquidez", "6–12 meses", "ind_liq", ind3_v, ind3_a, ind3_ev, ind3_det, vc == -1),
            ("4", "Crédito", "6–12 meses", "ind_cred", ind4_v, ind4_a, ind4_ev, ind4_det, False),
            ("5", "Valoración", "10 años", "ind_val", ind5_v, ind5_a, ind5_ev, ind5_det, False),
            ("6", "Táctico", "1–3 meses · parte especulativa", "ind_tact", ind6_v, ind6_a, ind6_ev, None, sc)]
    VERDE, AMBAR, ROJO, GRIS = "#2e7d32", "#e0a100", "#c0392b", "#b9bec6"
    # Color de la etiqueta de cada indicador (verde favorable · ámbar a medias / esperar · rojo desfavorable · gris sin señal)
    if ind1_v.startswith("TODO") or ind1_v.startswith("TRAMO"):
        col1 = "verde"
    elif ind1_v.startswith("ENTRADA ABIERTA"):
        col1 = "ambar"
    else:
        col1 = "rojo"
    col3 = {"FAVORABLE": "verde", "NEUTRAL": "ambar", "DESFAVORABLE": "rojo"}.get(ind3_v, "gris")
    col4 = "verde" if extremo else "rojo" if ind4_v == "SIN SEÑAL" else "gris"
    col5 = {"MUY CARA": "rojo", "CARA": "ambar", "RAZONABLE": "verde", "BARATA": "verde"}.get(val_txt, "gris")
    col6 = "verde" if sc else "rojo"
    ETQ = {"1": col1, "3": col3, "4": col4, "5": col5, "6": col6}
    if tend:
        ETQ["2"] = None
        v2_html = (f'<span class="etq verde">{len(en_t)} EN TENDENCIA</span> <span class="etq ambar">{len(medias)} A MEDIAS</span> '
                   f'<span class="etq rojo">{len(fuera)} FUERA</span>')
    MED = {}
    if ecy is not None:
        MED["5"] = (svg_medidor(ecy, 0, 7, [(1.5, ROJO), (3, AMBAR), (4.5, "#8bc34a"), (7, VERDE)], marcas=[1.5, 3, 4.5],
                                izq="quieto", der="comprar"),
                    f"ECY {fmt(ecy, 2, ' %')} · veto/tope: por debajo de 1,5 nada, 1/3 hasta 3, 2/3 hasta 4,5, todo por encima")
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
        c_ = [f'<div class="ind {"alerta" if alerta else ""}"><div class="t"><b>{e(nom)}</b> <span class="nota">· {e(plazo)}</span>{i(clave_i)}</div>'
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
                 'fondo que la representa. Para cada uno se hacen dos preguntas sencillas con el precio del último cierre de mes '
                 f'({fd(format(mes_ref, "%m-%Y"))}):</p><ol>'
                 '<li><b>¿Está por encima de su precio medio de los últimos 10 meses?</b> Si sí (✔), el precio va hacia arriba.</li>'
                 '<li><b>¿Ha ganado en el último año más que la liquidez?</b> La liquidez (letras del Tesoro, como un depósito) ganó '
                 f'{fmt(liq12, 1, " %")} en esos 12 meses. Si el fondo ganó más (✔), ha merecido la pena tenerlo.</li></ol>'
                 '<p><b>Resultado:</b> dos ✔ = <b class="si">EN TENDENCIA</b> → posición completa · un ✔ = <b class="medias">A MEDIAS</b> → '
                 'la mitad · ningún ✔ = <b class="no">FUERA</b> → a liquidez. Se mira una vez al mes; entre medias no se toca nada.</p>'
                 '<p class="nota">«Precio hoy» repite la pregunta 1 con el último cierre de la semana: es solo un avance de cómo puede salir el '
                 'próximo cierre de mes. Las columnas en euros hacen lo mismo con el precio pasado a euros (si no cubres la divisa, es lo que '
                 'de verdad ganas o pierdes).</p></div>')
        COL = {"EN TENDENCIA": "si", "A MEDIAS": "medias", "FUERA": "no"}
        H.append('<table class="ord"><tr><th>Tipo de inversión</th><th>Fondo que la mide</th><th>Resultado (en dólares)</th>'
                 '<th>1 · Precio frente a su media de 10 meses</th><th>Precio hoy frente a esa media (avance)</th>'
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
                 '<option value="52" selected>1 año</option><option value="156">3 años</option><option value="260">5 años</option></select></div>')
        H.append('<p class="nota">Cuánto vale hoy lo que valía 100 al inicio del periodo (dividendos incluidos, en dólares). '
                 'Línea negra discontinua: letras del Tesoro (BIL). Escala logarítmica. Marca o desmarca motores o grupos enteros.</p>')
        grupos_presentes = [g for g in COLOR_GRUPO if any(GRUPO.get(m["t"]) == g for m in motores)]
        H.append('<div class="leyenda">' + "".join(
            f'<label><input type="checkbox" class="fg" value="{e(g)}"> <span class="chip" style="background:{COLOR_GRUPO[g]}"></span>{e(g)}</label>'
            for g in grupos_presentes) + '</div>')
        H.append('<div class="filtros">' + "".join(
            f'<label data-tip="{e(m["t"] + " · " + DESC.get(m["t"], ""))}"><input type="checkbox" class="fm" value="{m["t"]}" '
            f'data-g="{e(GRUPO.get(m["t"], ""))}"{" checked" if m["t"] == MOTOR_INICIAL else ""}> {e(m["t"])}</label>' for m in motores) + '</div>')
        H.append('<div id="b100"><div class="b100-graf"></div><div class="b100-rank"></div></div>')

    _i1 = len(H)
    # Detalle: capitulación a corto (indicios)
    if cap_c:
        H.append(f'<details class="detalle"><summary>Táctico · indicios de capitulación a corto ({cap_c["n"]} de 8)</summary><table class="indicios">'
                 '<tr><th></th><th>Indicio</th><th>Ahora</th></tr>')
        for nombre, valor, ok in cap_c["crit"]:
            H.append(f'<tr><td class="{"si" if ok else ""}">{"✔" if ok else "—"}</td><td>{e(nombre)}</td><td>{valor}</td></tr>')
        H.append(f'</table><p class="nota">S&amp;P 500 y VIX, cierre del {fd(format(cap_c["fecha"], "%d-%m-%Y"))}. Se activa con 6 o más.</p></details>')

    _i2 = len(H)
    # Detalle: entrada por índice
    def si_no(v, dato=""):
        if v is None:
            return "<td>sin dato</td>"
        return f'<td class="{"si" if v else ""}">{"SÍ" if v else "no"}{(" · " + dato) if dato else ""}</td>'
    H.append(f'<details class="detalle"><summary>Indexación · señales de entrada por índice</summary>'
             f'<table><tr><th>Índice</th><th>Cerca de la media de 200 sem. (2){i("c_ma200")}</th>'
             f'<th>Crédito girando (2){i("c_credito")}</th><th>VIX vuelve a contango (1){i("c_vix")}</th>'
             f'<th>RSI semanal en sobreventa (1){i("c_rsi")}</th><th>Puntos</th><th>Tramo</th></tr>')
    for c in conds:
        pu = c["pu"]
        H.append(f'<tr><td>{e(c["nombre"])}</td>{si_no(pu["ma200"], "a " + fmt(pu["dist"], 1, " %"))}'
                 f'{si_no(comun["credito"])}{si_no(comun["vix"])}{si_no(pu["rsi"], "RSI " + fmt(pu["rsi_v"], 0))}'
                 f'<td><b>{c["puntos"]}/6</b></td><td>{c["tramo"]} de 3</td></tr>')
    H.append('</table><p class="nota">Señales de entrada. La comprobación histórica se hizo con el S&amp;P 500; los demás índices, como referencia. Cada condición cuenta '
             'si se cumplió en las últimas 13 semanas. 2, 4 y 6 puntos abren los tramos 1, 2 y 3.</p></details>')
    _i3 = len(H)
    if baa_w is not None and len(baa_w.loc["2008":]) > 20:
        b08 = baa_w.loc["2008":]
        H.append(f'<details class="detalle"><summary>Crédito · diferencial Baa − Tesoro 10 años desde 2008</summary>'
                 + svg_historico(b08, float(b08.mean()), f"media {fmt(float(b08.mean()), 2)}") + '</details>')
    _i4 = len(H)
    D_TEND, D_CAP, D_ENTRADA, D_BAA = H[_i0:_i1], H[_i1:_i2], H[_i2:_i3], H[_i3:_i4]
    del H[_i0:]
    GRUPOS = [("Largo plazo", "Núcleo indexado: cuándo y cuánto indexarse. Se compra en las caídas aunque la tendencia esté en contra, y no se "
               "vende de forma automática. La valoración marca hasta dónde.", ["1", "5"], D_ENTRADA),
              ("Medio plazo", "Resto de motores: cada mes, posición completa, la mitad o liquidez según su tendencia. Liquidez y crédito no deciden: "
               "avisan de si el entorno acompaña.", ["2", "3", "4"], D_TEND + D_BAA),
              ("Corto plazo", "Solo la parte especulativa: rebotes de 1 a 3 meses tras una capitulación.", ["6"], D_CAP)]
    H.append(f'<p class="nota" style="margin-top:4px">Seis indicadores, cada uno con su comprobación histórica, ordenados por plazo. Cada plazo manda '
             f'en una parte distinta de la cartera: no tienen que coincidir.{i("decision")}</p>')
    for k_, (tit_g, txt_g, nums, det_g) in enumerate(GRUPOS):
        H.append(f'<h2 class="{"primero" if k_ == 0 else ""}">{tit_g}</h2><p class="nota">{e(txt_g)}</p><div class="inds">'
                 + "".join(CARDS[n] for n in nums) + '</div>')
        H.extend(det_g)
    H.append('</section>')
    # ===== PESTAÑA «MACRO Y CRÉDITO»
    H.append('<section id="t4" class="pest">')
    H.append(f'<h2 class="primero">Datos de apoyo{i("apoyo")}</h2><p class="nota">Los datos que alimentan los 6 indicadores, por bloques. Lecturas descriptivas: no deciden nada por sí solas.</p>')
    H.append(bloques.detalle_html())
    exp_macro = {}

    VAR_META = {"Inflación (IPC interanual, %)": "FRED:CPIAUCSL", "Crecimiento (encuestas Fed, media 3 meses)": "FRED:GACDFSA066MSFRBPHI",
                "Estrés de crédito: diferencial Baa − Tesoro 10 años (puntos)": "FRED:BAA10Y", "Liquidez neta de la Fed (billones $)": "FRED:WALCL",
                "Dólar (índice amplio)": "FRED:DTWEXBGS", "Peticiones de subsidio (media 4 semanas)": "FRED:ICSA",
                "Regla de Sahm": "FRED:SAHMREALTIME", "Condiciones financieras FCI-G (Fed)": "FED:FCIG", "Cobre / oro": "TIINGO",
                "Estructura del VIX (VIX/VIX3M)": "CBOE:VIX3M", "Dispersión (DSPX)": "CBOE:DSPX", "Correlación implícita (COR3M)": "CBOE:COR3M",
                "Diferencial high yield (solo 3 años)": "FRED:BAMLH0A0HYM2", "Equiponderado / capitalización (RSP/SPY)": "TIINGO",
                "Volatilidad de los bonos largos (Cboe VXTLT)": "CBOE:VXTLT", "Volatilidad de los tipos (MOVE)": "CNBC:MOVE",
                "Masa monetaria M2 (crecimiento interanual, %)": "FRED:M2SL"}
    VAR_META.update({FRED_SERIES[k]: "FRED:" + k for k in ("NFCI", "STLFSI4", "T10Y3M", "DFII10", "T10YIE")})
    H.append(f'<h2>Variables{i("variables")}</h2><table class="ord"><tr><th>Variable</th><th>Valor</th><th>Fecha del dato</th>'
             f'<th>Publicado</th><th>Estado{i("estado_datos")}</th><th>Percentil histórico{i("nivel_macro")}</th><th>Cambio reciente{i("impulso_macro")}</th></tr>')
    for v in macro:
        f_ref = v["fecha"] + pd.offsets.MonthEnd(0) if v["frecuencia"] == "m" else v["fecha"]
        viejo = not antiguedad_ok(f_ref, "m" if v["frecuencia"] == "m" else "s")
        unidad = " %" if v["modo"] == "pct" else ""
        per = f'{v["periodos"]} {"meses" if v["frecuencia"] == "m" else "sem."}'
        H.append(f'<tr><td>{e(v["nombre"])}{i(v["nombre"])}</td><td>{fmt(v["valor"], 0 if abs(v["valor"]) >= 1000 else 2)}</td>'
                 f'<td>{fd(format(v["fecha"], "%m-%Y" if v["frecuencia"] == "m" else "%d-%m-%Y"))}</td>'
                 f'<td>{fd(bloques.f_pub(bloques.META.get(VAR_META.get(v["nombre"]), {})))}</td>'
                 f'<td>{bloques.chips(bloques.META.get(VAR_META.get(v["nombre"])))}</td>'
                 f'<td>{fmt(v["nivel"], 0)} <span class="nota">desde {fd(v["desde"])}</span></td><td>{fmt(v["impulso"], 2, unidad)} ({per})</td></tr>')
    H.append('</table><p class="nota">Fecha del dato: semana (viernes) o mes al que se refiere. Publicado: día en que la fuente lo publicó por '
             'primera vez (en las series diarias, última actualización). Estado: ver ⓘ.</p>')
    if False and vxtlt_w is not None and len(vxtlt_w) > 50:   # VXTLT retirado (redundante con el MOVE)
        mv = float(vxtlt_w.mean())
        q25, q75, q90 = (float(vxtlt_w.quantile(q)) for q in (0.25, 0.75, 0.90))
        ahora = float(vxtlt_w.iloc[-1])
        tramo = ("TENSIÓN ALTA" if ahora > q90 else "TENSIÓN" if ahora > q75 else "TRANQUILIDAD" if ahora < q25 else "NORMAL")
        clave_v = "Volatilidad de los bonos largos (Cboe VXTLT)"
        tit_v, cuerpo_v, fu_v = INFO[clave_v]
        INFO[clave_v] = (tit_v, cuerpo_v.replace("<!--TRAMOS_VXTLT-->",
            f'<p>Con los datos desde {vxtlt_w.index[0].year}: tranquilidad por debajo de {fmt(q25, 1)}; normal entre {fmt(q25, 1)} y {fmt(q75, 1)}; '
            f'tensión por encima de {fmt(q75, 1)}; tensión alta por encima de {fmt(q90, 1)}. Ahora: {fmt(ahora, 1)} ({tramo.lower()}).</p>'), fu_v)
        H.append(f'<h2>Volatilidad de los bonos largos (Cboe VXTLT){i(clave_v)}</h2>'
                 f'<p class="nota">Cierres semanales desde {fd(vxtlt_w.index[0].year)}. Ahora {fmt(ahora, 1)} '
                 f'({fd(format(vxtlt_w.index[-1], "%d-%m-%Y"))}): <b>{tramo}</b>. Tranquilidad por debajo de {fmt(q25, 1)} · '
                 f'normal hasta {fmt(q75, 1)} · tensión por encima de {fmt(q75, 1)} · tensión alta por encima de {fmt(q90, 1)} '
                 f'(percentiles 25, 75 y 90 desde {fd(vxtlt_w.index[0].year)}); media {fmt(mv, 1)}. '
                 'No es el MOVE: otra escala (su umbral de 98 no se aplica).</p>')
        H.append(svg_historico(vxtlt_w, mv, f"media {fmt(mv, 1)}"))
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

    # ===== PESTAÑA 2: OPCIONES
    H.append('<section id="t2" class="pest">')
    H.append('<p class="nota">Señales de días a semanas: sirven para elegir el momento de cada tramo, no para el régimen.</p>')
    H.append('<div class="tarjetas">')
    if sq is not None and len(sq) > 250:
        gx = sq["gex"].dropna()
        signo = "POSITIVA" if gx.iloc[-1] > 0 else "NEGATIVA"
        efecto = "amortigua los movimientos" if gx.iloc[-1] > 0 else "amplifica los movimientos"
        H.append(f'<div class="tarjeta {"alerta" if gx.iloc[-1] < 0 else ""}"><div class="t">Gamma de los creadores de mercado (SqueezeMetrics){i("gamma")}</div>'
                 f'<div class="v">{signo}</div><div class="s">{fmt(gx.iloc[-1] / 1e9, 1)} mil M$ por 1 % · {efecto} · percentil {fmt(pct(gx), 0)} '
                 f'desde 2011 · {fd(format(gx.index[-1], "%d-%m-%Y"))}</div></div>')
        dx = sq["dix"].dropna()
        H.append(f'<div class="tarjeta"><div class="t">DIX (compras en mercados opacos){i("dix")}</div><div class="v">{fmt(100 * dx.iloc[-1], 1, " %")}</div>'
                 f'<div class="s">media de 10 días {fmt(100 * dx.iloc[-10:].mean(), 1, " %")} · percentil {fmt(pct(dx), 0)} desde 2011</div></div>')
    else:
        H.append('<div class="tarjeta"><div class="t">Gamma de los creadores de mercado</div><div class="v">sin dato</div></div>')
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
        est_v = estado_vx(r12)
        ratio_v = pd.Series({f: c[0][1] / c[1][1] for f, c in vx.items()}).sort_index()
        ratio_1a = ratio_v[ratio_v.index >= f_v - pd.Timedelta(days=365)]
        pct_v = pct(ratio_1a) if len(ratio_1a) >= 120 else None
        txt_pct = f"percentil {fmt(pct_v, 0)} del último año" if pct_v is not None else "historia aún corta para el percentil"
        vx_txt = f"{est_v} (1.º/2.º {fmt(r12, 3)}; {txt_pct}; 4→7 {fmt(p47, 1)} %)"
        H.append(f'<div class="tarjeta {"alerta" if r12 > 0.98 else ""}"><div class="t">Curva de futuros del VIX{i("vx_curva")}</div>'
                 f'<div class="v" style="font-size:1.1em">{e(est_v.split(" (")[0])}</div>'
                 f'<div class="s">1.<sup>er</sup> ÷ 2.º vencimiento {fmt(r12, 3)} · {txt_pct} · {fd(format(f_v, "%d-%m-%Y"))}</div></div>')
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
                 f'pendiente 1→2 {_con_signo((c_v[1][1] / c_v[0][1] - 1) * 100)} · 4→7 {_con_signo(p47)}. <b>{e(est_v)}</b>; {txt_pct}.</p>')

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
        H.append(f'<h2>Ratio put/call{i("putcall")}</h2><table><tr><th>Tipo</th><th>Último</th><th>Media 10 días</th><th>Percentil (media 10 d.) sobre su histórico propio</th></tr>')
        nombres_pc = {"total": "Total", "acciones": "Acciones", "indices": "Índices", "spx": "S&P 500"}
        for col, nom in nombres_pc.items():
            if col not in pc.columns:
                continue
            s = pc[col].dropna()
            if not len(s):
                continue
            m10 = s.rolling(10).mean().dropna()
            pp = fmt(pct(m10), 0) if len(m10) >= 60 else "historia corta"
            H.append(f'<tr><td>{nom}</td><td>{fmt(s.iloc[-1], 2)}</td><td>{fmt(m10.iloc[-1] if len(m10) else None, 2)}</td><td>{pp}</td></tr>')
        H.append(f'</table><p class="nota">Último dato: {fd(format(pc.index[-1], "%d-%m-%Y"))}. Percentil alto = mucha cobertura (miedo); '
                 f'bajo = complacencia. Historia desde {fd(format(pc.index[0], "%m-%Y"))}.</p>')
        if "acciones" in pc.columns:
            H.append(svg_linea(pc["acciones"].rolling(10).mean().dropna().iloc[-250:]))
            H.append('<p class="nota">Put/call de acciones, media de 10 días, último año.</p>')
    if sq is not None and len(sq) > 250:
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
    H.append(f'<div class="tarjetas"><div class="tarjeta {"alerta" if en_blackout else ""}"><div class="t">Blackout de recompras (estimado){i("blackout")}</div>'
             f'<div class="v">{"SÍ" if en_blackout else "NO"}</div><div class="s">estimación, no dato oficial</div></div>')
    if "anio_actual" in est:
        H.append(f'<div class="tarjeta"><div class="t">Ciclo presidencial{i("ciclo")}</div><div class="v" style="font-size:1.1em">{e(est["anio_actual"])}</div></div>')
    H.append('</div>')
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
        H.append('<p class="nota"><b>Datos de la copia guardada:</b> ' + "; ".join(e(f"{n} ({m})") for n, m in AVISOS) + '</p>')
    if not ERRORES and not AVISOS:
        H.append('<p>Todas las fuentes se han descargado correctamente.</p>')
    if ERRORES:
        H.append('<details><summary>Detalle de los fallos</summary><ul>'
                 + "".join(f'<li>{e(n)}: <code>{e(m)}</code></li>' for n, m in ERRORES) + '</ul></details>')
    H.append(bloques.estado_html())
    H.append('<details><summary>Última fecha de cada fuente</summary><table>')
    for k in sorted(FECHAS):
        H.append(f'<tr><td>{e(k)}</td><td>{fd(format(pd.Timestamp(FECHAS[k]), "%d-%m-%Y"))}</td></tr>')
    H.append('</table></details></section>')

    # ===== Resumen en texto (para lectura automática)
    R = [f"RESUMEN {HOY:%d-%m-%Y} · 6 INDICADORES POR PLAZO (todos comprobados con la historia)"]
    IND_N = {x[0]: x for x in INDS}
    for tit_g, txt_g, nums, _ in GRUPOS:
        R.append(f"{tit_g.upper()} ({txt_g})")
        for n in nums:
            num, nom, plazo, clave_i, v, a_, ev, det, alerta = IND_N[n]
            R.append(f"- {nom} ({plazo}) = {v}: {a_}" + (" [" + "; ".join(f"{k}: {x}" for k, x in det) + "]" if det else ""))
    if tend:
        R.append(f"Tendencia por motor (cierre de {mes_ref:%m-%Y}; media de 10 meses + momentum 12 meses): en tendencia "
                 + (", ".join(x["t"] for x in en_t) or "ninguno") + " · a medias " + (", ".join(x["t"] for x in medias) or "ninguno")
                 + " · fuera " + (", ".join(x["t"] for x in fuera) or "ninguno")
                 + " · en euros: en tendencia " + (", ".join(x["t"] for x in en_t_eur) or "ninguno")
                 + " · a medias " + (", ".join(x["t"] for x in medias_eur) or "ninguno"))
    if cap_c:
        R.append(f"Capitulación a corto: {cap_c['n']} de 8 indicios")
    if vx_txt:
        R.append(f"Curva VIX={vx_txt}")
    if curvas_mp:
        R.append("Curvas materias: " + "; ".join(f"{cl}={c['res']['estado']} ({fmt(c['res']['dif'], 1)} % a {c['res']['meses']} meses)"
                                                for cl, c in curvas_mp.items()))
    if move is not None:
        R.append(f"MOVE={fmt(float(move.iloc[-1]), 1)} ({move.index[-1]:%d-%m-%Y})")
    if gm:
        pass
    if sq is not None and len(sq):
        R.append(f"Gamma de los creadores de mercado (SqueezeMetrics, {sq.index[-1]:%d-%m-%Y}) = {fmt(sq['gex'].iloc[-1] / 1e9, 1)} mil M$ por 1 % "
                 f"({'positiva' if sq['gex'].iloc[-1] > 0 else 'negativa'}); DIX {fmt(100 * sq['dix'].iloc[-1], 1, ' %')}")
    R.append(f"Blackout estimado={'sí' if en_blackout else 'no'}")
    if ERRORES:
        R.append("Fallos: " + ", ".join(n for n, _ in ERRORES))
    TXT = ([f"DIAGNOSTICADOR DE MERCADOS · actualizado {AHORA + pd.Timedelta(hours=1):%d-%m-%Y %H:%M} (hora peninsular aprox.)",
            "Web: https://pablojaca89.github.io/diagnosticador/ · texto: https://pablojaca89.github.io/diagnosticador/resumen.txt"]
           + R + [""] + bloques.texto_resumen())
    txt_html = ('<details class="resumen-txt"><summary>Resumen completo en texto (para copiar o enviar; también en '
                '<a href="resumen.txt">resumen.txt</a> y <a href="datos.json">datos.json</a>)</summary><pre>'
                + con_fechas("\n".join(TXT)) + '</pre></details>')
    H[H.index("<!--RESUMEN_TEXTO-->")] = txt_html
    with open(os.path.join(CARPETA_WEB, "resumen.txt"), "w", encoding="utf-8") as f_t:
        f_t.write("\n".join(TXT) + "\n")
    with open(os.path.join(CARPETA_WEB, "datos.json"), "w", encoding="utf-8") as f_j:
        f_j.write(bloques.datos_json({"resumen": TXT}))

    H.append('<div id="modal" class="modal"><div class="caja"><button class="cerrar" aria-label="Cerrar">×</button>'
             '<h3 id="modal-t"></h3><div id="modal-c"></div></div></div>')
    H.append('<script id="info-datos" type="application/json">' + info_json() + '</script>')
    H.append('<script id="rrg-datos" type="application/json">'
             + json.dumps(rrg_datos, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + '</script>')
    H.append('<script id="exp-datos" type="application/json">'
             + json.dumps({"mapa-motores": exp_motores, "mapa-macro": exp_macro}, ensure_ascii=False).replace("</", "<\\/")
             + '</script>')
    H.append('<script id="b100-datos" type="application/json">'
             + json.dumps(b100, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + '</script>')
    H.append(PIE)
    with open(os.path.join(CARPETA_WEB, "index.html"), "w", encoding="utf-8") as f:
        f.write("".join(H))
    print("\n".join(R))
    for n, m in ERRORES:
        print("FALLO", n, m)


CABECERA = """<!DOCTYPE html>
<html lang="es" class="tema-azul"><head><meta charset="utf-8">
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
.medidor{text-align:center;margin:2px 0 6px}.medidor-svg{width:100%;max-width:220px;display:block;margin:0 auto}.medidor .nota{font-size:.78em}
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
.nota{color:var(--s);font-size:.82em;margin:6px 0}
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
.b100-rank .mas{color:#1f7a45}.b100-rank .menos{color:#c0392b}
</style>
<script>try{var t=localStorage.getItem('tema');if(t){document.documentElement.className='tema-'+t;}}catch(e){}</script>
</head><body>
<header><h1>Diagnosticador de mercados</h1>
<span class="fecha">Actualizado <span class="fd">{{FECHA}}</span> (hora peninsular aprox.)</span>
<label class="apariencia">Apariencia
<select id="tema"><option value="azul">Azul suave</option><option value="gris">Gris claro</option><option value="arena">Arena</option><option value="blanco">Blanco</option></select></label>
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
document.querySelectorAll('.rastros').forEach(function(c){c.addEventListener('change',function(){
 var m=document.getElementById(c.getAttribute('data-mapa'));if(m)m.classList.toggle('sin-rastro',!c.checked);});});
document.addEventListener('click',function(ev){var p=ev.target.closest&&ev.target.closest('.pan');if(!p)return;
 var b=document.querySelector('nav button[data-t="t4"]');if(b)b.click();var d=document.getElementById(p.getAttribute('data-ir'));
 if(d){d.open=true;setTimeout(function(){d.scrollIntoView({behavior:'smooth',block:'start'});},60);}});
document.querySelectorAll('nav button').forEach(function(b){b.addEventListener('click',function(){
 document.querySelectorAll('nav button').forEach(function(x){x.classList.remove('activa')});
 document.querySelectorAll('.pest').forEach(function(x){x.classList.remove('activa')});
 b.classList.add('activa');document.getElementById(b.dataset.t).classList.add('activa');});});
// ---- Mapas de rotación (motores y macro), con escalas numéricas
(function(){var R={};try{R=JSON.parse(document.getElementById('rrg-datos').textContent)||{};}catch(e){}
 function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
 function num(v){return String(+v.toFixed(2)).replace('.',',');}
 function paso(m){var c=[0.5,1,2,2.5,5,10,20,25,50];for(var i=0;i<c.length;i++)if(m/c[i]<=4)return c[i];return 100;}
 function dibujar(id){var cont=document.getElementById(id),D=R[id];if(!cont||!D)return;
  if(id==='mapa-motores'&&window.MONEDA_EUR&&R['mapa-motores-eur'])D=R['mapa-motores-eur'];
  var ser=D.s||[];
  if(id==='mapa-motores'){var vis={};document.querySelectorAll('.fm').forEach(function(c){if(c.checked)vis[c.value]=1;});
   ser=ser.filter(function(z){return vis[z.k];});}
  if(!ser.length){cont.innerHTML='<p class="nota">Marca algún motor en las casillas de arriba.</p>';return;}
  var c=D.c,x0,x1,y0,y1;
  if(D.rango){x0=D.rango[0];x1=D.rango[1];y0=D.rango[2];y1=D.rango[3];}
  else{var dx=2,dy=2;ser.forEach(function(z){z.x.forEach(function(v){dx=Math.max(dx,Math.abs(v-c));});
    z.y.forEach(function(v){dy=Math.max(dy,Math.abs(v-c));});});dx*=1.15;dy*=1.15;x0=c-dx;x1=c+dx;y0=c-dy;y1=c+dy;}
  var W=680,H=520,ml=56,mr=16,mt=16,mb=52;
  function X(v){return ml+(v-x0)/(x1-x0)*(W-ml-mr);}function Y(v){return H-mb-(v-y0)/(y1-y0)*(H-mt-mb);}
  var cx=X(c),cy=Y(c),o=['<svg viewBox="0 0 '+W+' '+H+'" class="grafico" role="img">'];
  o.push('<rect x="'+cx+'" y="'+mt+'" width="'+(W-mr-cx)+'" height="'+(cy-mt)+'" fill="#e8f6ee"/>');
  o.push('<rect x="'+cx+'" y="'+cy+'" width="'+(W-mr-cx)+'" height="'+(H-mb-cy)+'" fill="#fdf5dc"/>');
  o.push('<rect x="'+ml+'" y="'+cy+'" width="'+(cx-ml)+'" height="'+(H-mb-cy)+'" fill="#fbe9e7"/>');
  o.push('<rect x="'+ml+'" y="'+mt+'" width="'+(cx-ml)+'" height="'+(cy-mt)+'" fill="#e7effc"/>');
  var sx=D.rango?10:paso(x1-c),sy=D.rango?10:paso(y1-c),t;
  for(t=Math.ceil(x0/sx-1e-9)*sx;t<=x1+1e-9;t+=sx){if(D.rango&&(t<0||t>100))continue;var px=X(t).toFixed(1);
   o.push('<line x1="'+px+'" y1="'+mt+'" x2="'+px+'" y2="'+(H-mb)+'" stroke="#ffffff" stroke-width="1"/>');
   o.push('<line x1="'+px+'" y1="'+(H-mb)+'" x2="'+px+'" y2="'+(H-mb+4)+'" stroke="#8a97a8"/>');
   o.push('<text x="'+px+'" y="'+(H-mb+16)+'" text-anchor="middle" class="tk">'+num(t)+'</text>');}
  for(t=Math.ceil(y0/sy-1e-9)*sy;t<=y1+1e-9;t+=sy){if(D.rango&&(t<0||t>100))continue;var py=Y(t).toFixed(1);
   o.push('<line x1="'+ml+'" y1="'+py+'" x2="'+(W-mr)+'" y2="'+py+'" stroke="#ffffff" stroke-width="1"/>');
   o.push('<line x1="'+(ml-4)+'" y1="'+py+'" x2="'+ml+'" y2="'+py+'" stroke="#8a97a8"/>');
   o.push('<text x="'+(ml-7)+'" y="'+(+py+3.5)+'" text-anchor="end" class="tk">'+num(t)+'</text>');}
  o.push('<line x1="'+cx+'" y1="'+mt+'" x2="'+cx+'" y2="'+(H-mb)+'" stroke="#999"/>');
  o.push('<line x1="'+ml+'" y1="'+cy+'" x2="'+(W-mr)+'" y2="'+cy+'" stroke="#999"/>');
  var q=D.q;[[q[0],W-mr-6,mt+16,'end','#1f7a45'],[q[1],W-mr-6,H-mb-8,'end','#9a7400'],[q[2],ml+6,H-mb-8,'start','#a33'],
   [q[3],ml+6,mt+16,'start','#2457b0']].forEach(function(a){o.push('<text x="'+a[1]+'" y="'+a[2]+'" text-anchor="'+a[3]+'" class="cuad" fill="'+a[4]+'">'+esc(a[0])+'</text>');});
  o.push('<text x="'+(ml+(W-ml-mr)/2)+'" y="'+(H-10)+'" text-anchor="middle" class="eje">'+esc(D.tx)+' →</text>');
  o.push('<text x="13" y="'+((mt+H-mb)/2)+'" text-anchor="middle" class="eje" transform="rotate(-90 13 '+((mt+H-mb)/2)+')">'+esc(D.ty)+' →</text>');
  ser.forEach(function(z){var col=z.c,n=z.x.length;
   o.push('<g class="serie" data-t="'+esc(z.k)+'" data-k="'+esc(z.k)+'" data-g="'+esc(z.g)+'" data-tip="'+esc(z.tip)+'">');
   var nl=z.p&&n>1?n-1:n;
   o.push('<polyline class="r" points="'+z.x.slice(0,nl).map(function(v,i){return X(v).toFixed(1)+','+Y(z.y[i]).toFixed(1);}).join(' ')+
    '" fill="none" stroke="'+col+'" stroke-width="1.6" stroke-opacity="0.55"/>');
   if(nl<n)o.push('<line class="r" x1="'+X(z.x[n-2]).toFixed(1)+'" y1="'+Y(z.y[n-2]).toFixed(1)+'" x2="'+X(z.x[n-1]).toFixed(1)+'" y2="'+Y(z.y[n-1]).toFixed(1)+
    '" stroke="'+col+'" stroke-width="1.6" stroke-dasharray="3 3"/>');
   for(var i=1;i<n-1;i++)o.push('<circle class="r" cx="'+X(z.x[i]).toFixed(1)+'" cy="'+Y(z.y[i]).toFixed(1)+'" r="1.6" fill="'+col+'" fill-opacity="0.45"/>');
   o.push('<rect class="r" x="'+(X(z.x[0])-3.5).toFixed(1)+'" y="'+(Y(z.y[0])-3.5).toFixed(1)+'" width="7" height="7" fill="#fff" stroke="'+col+'" stroke-width="1.6"/>');
   var a=X(z.x[n-1]),b=Y(z.y[n-1]);
   o.push(z.p?'<circle cx="'+a.toFixed(1)+'" cy="'+b.toFixed(1)+'" r="4.5" fill="#fff" stroke="'+col+'" stroke-width="2.2"/>'
    :'<circle cx="'+a.toFixed(1)+'" cy="'+b.toFixed(1)+'" r="4.5" fill="'+col+'"/>');
   o.push(a>W-110?'<text x="'+(a-6).toFixed(1)+'" y="'+(b-5).toFixed(1)+'" text-anchor="end" class="etq">'+esc(z.k)+'</text>'
    :'<text x="'+(a+6).toFixed(1)+'" y="'+(b-5).toFixed(1)+'" class="etq">'+esc(z.k)+'</text>');
   o.push('</g>');});
  o.push('</svg>');cont.innerHTML=o.join('');
  var cj=document.getElementById('exp-'+id);if(cj&&!cj.hidden&&window.expFijar)window.expFijar(id,cj.getAttribute('data-k'));}
 window.rrgDibujar=dibujar;dibujar('mapa-motores');dibujar('mapa-macro');
 document.querySelectorAll('input[name="moneda"]').forEach(function(r){r.addEventListener('change',function(){
  window.MONEDA_EUR=(r.value==='eur'&&r.checked);dibujar('mapa-motores');});});
 var pend=false;document.querySelectorAll('.fm').forEach(function(ch){ch.addEventListener('change',function(){if(pend)return;pend=true;
  requestAnimationFrame(function(){pend=false;dibujar('mapa-motores');});});});})();
document.querySelectorAll('table.ord').forEach(function(tb){tb.querySelectorAll('th').forEach(function(th,i){
 th.addEventListener('click',function(){var filas=Array.from(tb.querySelectorAll('tr')).slice(1);
  var asc=th.dataset.asc!=='1';th.dataset.asc=asc?'1':'0';
  filas.sort(function(a,b){var x=a.children[i].innerText,y=b.children[i].innerText;
   var nx=parseFloat(x.replace(/\./g,'').replace(',','.').replace('\u2212','-')),ny=parseFloat(y.replace(/\./g,'').replace(',','.').replace('\u2212','-'));
   if(!isNaN(nx)&&!isNaN(ny))return asc?nx-ny:ny-nx;return asc?x.localeCompare(y):y.localeCompare(x);});
  filas.forEach(function(f){f.parentNode.appendChild(f);});});});});
// ---- Explicación de la dinámica al pulsar un vector
(function(){var EXP={};try{EXP=JSON.parse(document.getElementById('exp-datos').textContent)||{};}catch(e){}
 function fijar(mapa,k){document.querySelectorAll('[data-exp="'+mapa+'"] svg.grafico').forEach(function(svg){
   svg.classList.toggle('fijando',!!k);
   svg.querySelectorAll('g.serie').forEach(function(g){g.classList.toggle('fija',!!k&&g.getAttribute('data-k')===k);});});}
 function sel(mapa){return document.querySelector('select.exp-sel[data-mapa="'+mapa+'"]');}
 function mostrar(mapa,k){var caja=document.getElementById('exp-'+mapa);var d=(EXP[mapa]||{})[k];if(!caja||!d)return;
  caja.innerHTML='<button class="cerrar-exp" aria-label="Cerrar">×</button>'+d;caja.hidden=false;caja.setAttribute('data-k',k);
  var s=sel(mapa);if(s)s.value=k;fijar(mapa,k);
  var r=caja.getBoundingClientRect();if(r.top<0||r.bottom>window.innerHeight)caja.scrollIntoView({behavior:'smooth',block:'nearest'});}
 function cerrar(mapa){var caja=document.getElementById('exp-'+mapa);if(caja){caja.hidden=true;caja.removeAttribute('data-k');}
  var s=sel(mapa);if(s)s.value='';fijar(mapa,null);}
 window.expFijar=fijar;
 // Serie más cercana al cursor (punto actual, rastro o línea), no la que esté dibujada encima
 function nums(s){return s.trim().split(/[\s,]+/).map(Number);}
 function trozos(g){var out={pt:null,lin:[]},c=g.querySelector('circle[r="4.5"]'),pl=g.querySelector('polyline.r'),pa=g.querySelector('path.l');
  if(c)out.pt=[+c.getAttribute('cx'),+c.getAttribute('cy')];
  if(pl&&!g.closest('.sin-rastro')){var v=nums(pl.getAttribute('points')),a=[];for(var i=0;i+1<v.length;i+=2)a.push([v[i],v[i+1]]);out.lin.push(a);}
  if(pa){pa.getAttribute('d').split('M').forEach(function(sp){if(!sp.trim())return;var a=[];
   sp.split('L').forEach(function(q){var v=nums(q);if(v.length>=2)a.push([v[0],v[1]]);});out.lin.push(a);});}
  return out;}
 function dseg(p,a,b){var dx=b[0]-a[0],dy=b[1]-a[1],L=dx*dx+dy*dy,t=L?((p[0]-a[0])*dx+(p[1]-a[1])*dy)/L:0;
  t=Math.max(0,Math.min(1,t));var x=a[0]+t*dx-p[0],y=a[1]+t*dy-p[1];return Math.sqrt(x*x+y*y);}
 function cercana(svg,ev,gEtq){var m=svg.getScreenCTM();if(!m)return null;var pt=svg.createSVGPoint();pt.x=ev.clientX;pt.y=ev.clientY;
  var p=pt.matrixTransform(m.inverse()),p2=[p.x,p.y],esc=Math.abs(m.a||1),gP=null,dP=Infinity,gL=null,dL=Infinity;
  svg.querySelectorAll('g.serie').forEach(function(g){if(g.style.display==='none')return;var z=trozos(g);
   if(z.pt){var d=Math.hypot(z.pt[0]-p2[0],z.pt[1]-p2[1]);if(d<dP){dP=d;gP=g;}}
   z.lin.forEach(function(a){for(var i=1;i<a.length;i++){var d=dseg(p2,a[i-1],a[i]);if(d<dL){dL=d;gL=g;}}});});
  // Prioridad: punto actual (círculo grande), etiqueta pulsada, rastros y líneas
  if(gP&&dP*esc<=9)return gP;if(gEtq)return gEtq;if(gL&&dL*esc<=14)return gL;if(gP&&dP*esc<=14)return gP;return null;}
 function serieEn(ev){var t=ev.target;if(!t.closest)return null;var c=t.closest('[data-exp]');if(!c)return null;
  var svg=t.closest('svg.grafico')||c.querySelector('svg.grafico');if(!svg)return null;
  var g=t.closest('g.serie'),etq=(g&&t.tagName.toLowerCase()==='text')?g:null;return {c:c,svg:svg,g:cercana(svg,ev,etq)};}
 var tip=null,mostrandoTip=false;
 document.querySelectorAll('[data-exp]').forEach(function(c){
  c.addEventListener('mousemove',function(ev){var r=serieEn(ev);if(!r)return;tip=tip||document.getElementById('tip');
   r.svg.querySelectorAll('g.serie.activa').forEach(function(x){if(x!==r.g)x.classList.remove('activa');});
   if(r.g){r.svg.classList.add('resaltando');r.g.classList.add('activa');
    if(tip){tip.textContent=r.g.getAttribute('data-tip')||'';tip.style.display='block';mostrandoTip=true;}}
   else{r.svg.classList.remove('resaltando');if(tip&&mostrandoTip){tip.style.display='none';mostrandoTip=false;}}});
  c.addEventListener('mouseleave',function(){c.querySelectorAll('svg.grafico').forEach(function(s){s.classList.remove('resaltando');
   s.querySelectorAll('g.serie.activa').forEach(function(x){x.classList.remove('activa');});});
   if(tip&&mostrandoTip){tip.style.display='none';mostrandoTip=false;}});
  c.addEventListener('click',function(ev){var t0=document.getElementById('tip');if(t0)t0.style.display='none';mostrandoTip=false;
   var r=serieEn(ev);if(!r||!r.g)return;var k=r.g.getAttribute('data-k');if(!k)return;
   var mapa=c.getAttribute('data-exp'),caja=document.getElementById('exp-'+mapa);
   if(caja&&!caja.hidden&&caja.getAttribute('data-k')===k)cerrar(mapa);else mostrar(mapa,k);});});
 document.addEventListener('click',function(ev){if(!ev.target.closest)return;
  var x=ev.target.closest('.cerrar-exp');if(x)cerrar(x.parentNode.getAttribute('data-mapa'));});
 window.addEventListener('scroll',function(){var t0=document.getElementById('tip');if(t0)t0.style.display='none';mostrandoTip=false;},{passive:true});
 document.querySelectorAll('select.exp-sel').forEach(function(s){s.addEventListener('change',function(){
  var mapa=s.getAttribute('data-mapa');if(s.value)mostrar(mapa,s.value);else cerrar(mapa);});});})();
// ---- Vista en base 100
(function(){var D=null;try{D=JSON.parse(document.getElementById('b100-datos').textContent);}catch(e){}
 var caja=document.getElementById('b100'),per=document.getElementById('b100-per');if(!caja||!per)return;
 var graf=caja.querySelector('.b100-graf'),rank=caja.querySelector('.b100-rank');
 function num(x,d){return x.toFixed(d).replace('.',',');}
 function pctTxt(v){var p=v-100;return (p>=0?'+':'−')+num(Math.abs(p),1)+'\u00a0%';}
 function fch(iso,dia){var p=iso.split('-');return dia?(p[2]+'-'+p[1]+'-'+p[0]):(p[1]+'-'+p[0]);}
 function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
 function visibles(){var v=[];document.querySelectorAll('.fm').forEach(function(c){if(c.checked&&D.s[c.value])v.push(c.value);});return v;}
 function dibujar(){if(caja.hidden)return;
  if(!D||!D.f||D.f.length<2){graf.innerHTML='<p class="nota">Sin datos suficientes.</p>';rank.innerHTML='';return;}
  var N=parseInt(per.value,10)||24,F=D.f.slice(-(N+1)),n=F.length;
  var tks=visibles();if(D.s[D.ref])tks.push(D.ref);
  var L=[];tks.forEach(function(t){var a=D.s[t].slice(-(N+1)),b=null,i0=0;
   for(var i=0;i<a.length;i++){if(a[i]!=null){b=a[i];i0=i;break;}}if(b==null)return;
   var v=a.map(function(x){return x==null?null:x/b*100;}),fin=null;
   for(var j=v.length-1;j>=0;j--){if(v[j]!=null){fin=v[j];break;}}
   L.push({t:t,v:v,i0:i0,fin:fin,ref:t===D.ref});});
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
   var col=l.ref?'#1b2a3a':(D.c[l.t]||'#555'),nom=D.n[l.t]||l.t,ye=Y(l.fin),yl=pos[l.t];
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
   '</span>'+(D.prov?', último dato provisional de la semana en curso':'')+'), de mayor a menor. Verde: mejor que las letras del Tesoro; rojo: peor.</p><ol>'+R.map(function(l){
   var col=l.ref?'#1b2a3a':(D.c[l.t]||'#555'),cls=l.ref||refFin==null?'':(l.fin>=refFin?'mas':'menos');
   return '<li'+(l.ref?' class="ref"':'')+'><span class="chip" style="background:'+col+'"></span><b>'+esc(l.t)+'</b> '+esc(D.n[l.t]||'')+
    ' <span class="v '+cls+'">'+pctTxt(l.fin)+'</span></li>';}).join('')+'</ol>';
  var c=document.getElementById('exp-mapa-motores');if(c&&!c.hidden&&window.expFijar)window.expFijar('mapa-motores',c.getAttribute('data-k'));}
 function vista(v){var b=v==='b100';
  document.querySelectorAll('.solo-mapa').forEach(function(x){x.hidden=b;});
  document.querySelectorAll('.solo-b100').forEach(function(x){x.hidden=!b;});
  var p=document.querySelector('.vista .periodo');if(p)p.hidden=!b;if(b)dibujar();}
 document.querySelectorAll('input[name="vista-motores"]').forEach(function(r){r.addEventListener('change',function(){if(r.checked)vista(r.value);});});
 per.addEventListener('change',dibujar);
 var pend=false;document.querySelectorAll('.fm').forEach(function(c){c.addEventListener('change',function(){if(pend)return;pend=true;
  requestAnimationFrame(function(){pend=false;dibujar();});});});
 var r0=document.querySelector('input[name="vista-motores"]:checked');if(r0&&r0.value==='b100')vista('b100');
 else if(!r0)dibujar();})();
</script>
</body></html>
"""

if __name__ == "__main__":
    main()
