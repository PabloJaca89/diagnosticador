# Diagnosticador de mercados

Web: https://pablojaca89.github.io/diagnosticador/ · Texto: [docs/resumen.txt](docs/resumen.txt)

Web personal del autor. Una vez al día descarga datos públicos, calcula unas pocas señales comprobadas con la historia (1929–2026) y dice qué toca hacer con la cartera: una sola orden al mes. Está pensada para durar décadas. El autor no programa: quien la continúe (persona o IA) escribe y sube todo el código, **con el procedimiento de [CLAUDE.md](CLAUDE.md)**.

## Cómo funciona
| Archivo | Qué hace |
|---|---|
| `reglas.py` | **Las reglas de la estrategia**: umbrales, INSTRUCCIONES y «Qué toca ahora». Para cambiar una, los cuatro sitios que dice CLAUDE.md |
| `tablero.py` | Lo primero que se ve: la orden del mes y las tres tarjetas (cómo de cara, peligro y compra). Solo enseña lo que dice `reglas.py` |
| `diagnosticador.py` | Programa principal: descargas, señales, tarjetas y página |
| `bloques.py` | Datos de apoyo por bloques (crédito, inflación, empleo, Europa…): no deciden nada |
| `registro.py` | Registro de órdenes: las que ha dado la web (`datos/ordenes.json`: se añaden y ya no se tocan), si siguen en pie con los datos de hoy y las que habrían salido desde 1998 |
| `simulador.py` | El simulador de la página: el autor escribe lo que tiene, sale lo que le toca y lo baja en PDF. Todo en su navegador: nada se guarda ni se envía |
| `dudas.py` | «Dudas de hoy»: solo las que pueden surgir con los datos de ese día |
| `recompras.py` | Blackout de recompras |
| `archivo.py` | Archivo propio y privado de los datos que deciden, con copia mensual cifrada |
| `grabadora.py` | Rehacer la web sin consultas al cambiar textos o reglas |
| `parada.py` | Último recurso: si la actualización se para entera, pone un aviso rojo arriba de la web |
| `verificacion.py` | **Segundo cálculo, por otro camino, de todo lo que decide.** Si no sale lo mismo, o un dato es imposible, esa señal no decide y la web lo dice |
| `pruebas/` | Las pruebas que tiene que pasar cualquier cambio (abajo) |
| `comprobacion.py` | Comprobación histórica de las señales (a mano, desde Actions) |
| `datos/` | Históricos propios, públicos (`estrategia.json`: la libreta de órdenes, qué se ha ordenado y con qué datos; `estrategia_copia.json`, la del día anterior) · `docs/` es la web publicada |

Automatizaciones (`.github/workflows/`): `actualizar.yml`, una al día desde las 06:00 de Madrid; `comprobar-y-publicar.yml`, al subir un cambio y los domingos, con 0 consultas; `comprobacion.yml`, a mano.

## Ningún cambio llega a la web sin pasar todas las pruebas
Al subir un cambio a main, `comprobar-y-publicar.yml` hace estas pruebas. Si pasan todas, apunta el programa como comprobado (`pruebas/comprobado.json`) y rehace la web. Si falla una, la web no cambia: la actualización diaria solo ejecuta el último programa comprobado, aunque en main haya otro.

| Prueba | Qué comprueba |
|---|---|
| `prueba_ordenes.py` | Un seguidor cumple al pie de la letra las frases de la web (`seguidor.py`) y tiene que acabar cada semana con la misma cartera que una simulación escrita aparte a partir de las INSTRUCCIONES (`simulacion.py`): con las señales reales de 1998 a 2026 y con historias inventadas. Con un dato perdido, ninguna orden que dependa de él, ni un «NO» que podría ser «SÍ»; con cortes de meses, ninguna orden perdida ni repetida. La libreta dañada se detecta. «Qué habría pasado» corresponde a estas reglas. Y con cada uno de los errores metidos a propósito en las reglas (`AVERIAS`), la prueba tiene que fallar |
| `prueba_puntos.py` | La puntuación (que ya solo informa): todas las combinaciones de señales, en los dos cálculos, frente a la tabla aprobada; el hundimiento, la recuperación y la capitulación, con precios inventados, frente a una cuenta día a día, con sus límites uno a uno y con días que faltan |
| `prueba_suelo.py` | En qué fase está la bolsa cada semana (cerca del máximo, corrección, corrección superada, tendencia bajista, suelo con una señal o suelo con las dos), las alarmas de entonces y la señal de la Fed: tres cálculos escritos aparte, con precios y amplitud inventados, con cada límite uno a uno y con alarmas y días del panel que no se saben |
| `escenarios.py` | La web entera en otras situaciones (peligro, burbuja, bolsa muy cara, compra, datos que faltan, cálculos que no coinciden…) y en 31 sábados del pasado, en los que tiene que decidir lo mismo que la simulación (`senales.csv`). «Liquidez» y «Salidas de fondos», que no deciden, pueden cambiar en una semana que estaba en el límite: su fuente rehace cifras ya publicadas (`RETOQUE`) |
| `prueba_registro.py` | Cada orden de «Qué toca ahora» está en el registro el día que sale, y ninguna más; pasada su semana ya no se manda; nunca hay dos órdenes contrarias a la vez; «en pie» dice lo mismo que el simulador; lo apuntado no cambia |
| `prueba_grabadora.py` | Rehacer la web sin consultas parte exactamente de los mismos archivos que la actualización grabada |
| `prueba_simulador.py` | Alguien que rellena el simulador cada sábado, contesta si ha hecho ya lo de este mes y hace lo que sale acaba cada semana con la misma cartera que `simulacion.py`, con mucho y con poco dinero; más unas cuantas situaciones a mano (necesita node) |
| `paginas.py` | Cómo se ve en móvil y en ordenador: sin errores, nada se sale de la pantalla y las órdenes se leen enteras. El simulador se rellena, su PDF se abre y se lee, y no deja nada guardado ni se conecta a nada. Las correlaciones de la gráfica en base 100 se vuelven a calcular aparte y tienen que coincidir |
| `prueba_fallos.py` | Un error provocado en cada instrucción del programa: la web sale igual, lo dice y no cambia ninguna orden |
| `flujos.py` y `ensayo_diaria.py` | Los trabajos automáticos no publican datos privados ni usan un programa sin comprobar. Se ejecutan de verdad, paso a paso, en una copia: un día normal, con un cambio sin comprobar, con el programa parado y la comprobación a mano |
| `publicable.py` | Las órdenes de hoy no cambian, o el cambio lo dice («[cambia órdenes]» en su mensaje), y la web no pierde nada |

La web no sabe ni apunta qué tiene el autor: sus órdenes son generales («si no tienes indexación, nada») y las suyas las calcula él en el simulador.

La tabla «Qué habría pasado» sale de `simulacion.py` con las rentabilidades reales y la regla del dólar: `tabla_web.py`, en la carpeta `claude/tabla-bonos-31-12-2026` del proyecto «Diagnosticador 2» (con sus datos y un segundo cálculo, `segundo.py`). El estudio completo de las reglas está en `claude/estudio-plan-indicadores-25-12-2026`.

**El plan, en cinco líneas** (los detalles, en `reglas.py`, `REGLAS`). El primer viernes de cada mes se hace solo lo primero que se cumpla: 1) peligro (S&P 500 bajo su media de 40 semanas y las alarmas que hacen falta: paro, inflación y curva de tipos; nunca con la bolsa muy barata, ni barata y con suelo): vender en dos veces; 2) burbuja: 1/6 al mes hasta salir; 3) bolsa muy cara: bajar en 4 meses hasta un tercio; 4) la bolsa se ha abaratado: comprar en 3 meses, si hay suelo (en 2 si lo dan las dos señales), o si no hay tendencia bajista y las tres alarmas están apagadas; con tendencia bajista y la bolsa barata se adelanta el primer tercio, sin alarmas o con la señal de la Fed; 5) si no, nada.

**En qué fase está la bolsa** (`fases`, en `reglas.py`; `fase_de_la_bolsa`, en `verificacion.py`; `fases`, en `simulacion.py`), con los cierres semanales del S&P 500: corrección, si cae un 10 % desde su máximo; superada, cuando recupera la mitad; tendencia bajista, si cae un 20 %, o un 15 % con alguna alarma encendida; suelo, con la primera de dos señales después de una tendencia bajista: una subida del 15 % desde su mínimo, o el panel (hundimiento, recuperación posterior a ese mínimo, S&P 500 sobre su media de 40 semanas y una alarma como mucho). La fase se llama `suelo` con una señal y `confirmado` con las dos. El panel solo cuenta si es seguro: con días de amplitud dudosos o que faltan se sigue como si no lo confirmara, y la web lo dice. «Tendencia alcista», «alcista en duda» y «con desgaste» (alarma de la inflación o de la curva encendida en plena tendencia alcista) se distinguen solo en la pantalla.

**La PERMANENTE** (`PERMANENTE` y `PERMANENTE_REGLAS`, en `reglas.py`) es la otra estrategia: unos pesos de partida, sin señales y sin ventas; su aportación, en marzo y en octubre, va al producto que menos haya rendido en los últimos 12 meses. En la web solo están sus instrucciones; no da órdenes sobre ella y nada depende de ella. Todo lo demás (órdenes, registro y simulador) es de la otra, la ADAPTATIVA. Sus pesos están escritos aparte en `pruebas/escenarios.py` (`revisa_permanente`): se cambian en los dos sitios. Sus bonos de EE. UU. no son los de la ADAPTATIVA: allí, los normales a más de 20 años, sin cubrir; aquí, los ligados a la inflación (TIPS), con el dólar cubierto (`revisa_bonos`, en el mismo archivo). GloAllo no está en ninguna de las dos: sale solo en la gráfica en base 100 y en las correlaciones, y la misma prueba mira que no esté en ningún otro sitio.

**El PIAS** no es de ninguna de las dos (27-12-2026): el autor decide aparte. Ninguna orden lo toca y el simulador no lo pide.

**La puntuación** no decide nada desde el 25-12-2026: es solo información. Del panel, el hundimiento y la recuperación sí deciden: juntos son la segunda señal del suelo (`confirma_panel`). Está en `reglas.py` (`PESOS`, `VALOR`, `ESCALONES`, `puntuar`) y, escrita aparte, en `verificacion.py` (`puntuar`). Puntúan la valoración (ECY), el hundimiento, la recuperación y la confirmación (tendencia o capitulación a largo); las seis señales de `CONSULTA` se calculan y se enseñan, pero no dan puntos. La señal de hundimiento y la de recuperación necesitan 34 semanas de amplitud: lo anterior al 04-12-2026 se lee de `pruebas/amplitud_1996.csv`, que no se puede borrar.

Secretos de GitHub: `TIINGO_API_KEY` y `FRED_API_KEY`. Las dos cuentas son gratuitas y las claves se pueden volver a ver en ellas.

## Normas que no se saltan
1. **Una actualización al día.** Nada de consultas de más: las pruebas se hacen sin red, con lo ya descargado.
2. **Nunca un dato desfasado como si fuera de hoy.** Fuente habitual → segunda fuente → «NO SE PUEDE DECIDIR HOY».
3. **Ninguna afirmación sin su cifra, su fecha y su fuente.**
4. **Pocas señales y comprobadas.** Lo que no aporta, fuera.
5. **Los precios de Tiingo y las series de terceros no se publican.** Tiingo prohíbe redistribuirlos y varias series de FRED son de Moody's, ICE o Cboe. Van en `privado/`, que no se sube.
6. La web no debe salir en buscadores: las páginas llevan `noindex` y los `.txt` y `.json` no se publican (`docs/_config.yml`), solo están aquí. No añadir `.nojekyll` ni quitar esa etiqueta.
7. El aviso de FRED al pie de la web es obligatorio por sus condiciones de uso.
8. **Nada desaparece de la web sin que el autor lo sepa.** Si algo falla 30 días seguidos, sale un mensaje al pie (`datos/fallos_seguidos.json`).
9. **Un error en una parte no para la web.** Todo el programa principal va dentro de `with parte(...)` o `intento(...)`: lo que falla sale «sin dato» y en el detector, y si afecta a una orden, «NO SE PUEDE DECIDIR HOY». El código nuevo, igual (lo vigila `pruebas/prueba_fallos.py`).
10. **Todo lo que decide se calcula dos veces** (`verificacion.py`). Lo nuevo que decida, también.
11. Los fallos se corrigen en su causa, no frase a frase. Fechas en formato dd-mm-aaaa.

## Fuentes de lo que decide
| Dato | Habitual | Si falla |
|---|---|---|
| ECY y CAPE | shillerdata.com | Copia pública `datasets/s-and-p-500` en GitHub → cálculo propio (hasta 12 meses; error máximo ≈ 0,04 puntos por mes, y no se da si queda cerca de un umbral) |
| Regla de Sahm | FRED | Calculada con el paro del BLS |
| Flujos de fondos (Z.1) | FRED | Archivo de la Reserva Federal |
| VIX y VIX3M | Cboe | CNBC |
| Precios | Tiingo | Yahoo Finance |
| DXY | CNBC | Yahoo Finance → calculado con FRED |
| Empresas del S&P 500 sobre su media de 50 sesiones | EODData ($S5FI de Barchart) | Cálculo propio con Yahoo Finance (no se da por seguro si queda a 1,5 puntos o menos del 20 o del 85 %) |
| IPC (alarma de la inflación) | FRED | BLS |
| Curva de tipos (T10Y3M) | FRED | Archivo propio, si llega al final del último mes terminado |
| Diferencial Baa y liquidez (de consulta: no dan puntos) | FRED | **Sin sustituto conocido** |

Si una fuente recorta su historia, la web la completa con su archivo propio.

## Recuperar el archivo privado
`datos/privado.enc` se abre con una de las dos claves:

```
export TIINGO_API_KEY=…      # o FRED_API_KEY
python archivo.py abrir      # deja los datos en privado/
```

Si se cambia una clave en Tiingo o FRED, basta con actualizar el secreto en GitHub: la copia del mes siguiente se cierra con la nueva. No cambiar las dos a la vez.

## Revisión anual (enero)
1. `diagnosticador.py`: fechas de la Fed (`FOMC`, hasta 01-2028), del IPC (`IPC_EEUU`, hasta 12-2027) y del informe de empleo (`PARO_EEUU`, hasta 12-2027; bls.gov/schedule).
2. `requirements.txt`, versión de Python y de las acciones de GitHub: subirlas y probar antes en una rama.
3. Detector de fallos: fuentes que lleven tiempo caídas. Arreglarlas, cambiarlas o quitarlas.
4. `reglas.py`: fechas y cifras de «Qué habría pasado».
5. Que los fondos sigan existiendo, con el mismo gestor y los mismos gastos.
6. Repetir la comprobación histórica.

## Montarla de cero en otro sitio
1. Copiar esta carpeta.
2. `pip install -r requirements.txt` con Python 3.12.
3. Definir las dos claves y ejecutar `python archivo.py abrir` y `python diagnosticador.py`.
4. Publicar la carpeta `docs/`. Es una web estática: sirve en cualquier alojamiento.
5. Repetir el paso 3 una vez al día con un programador de tareas, terminando con `python archivo.py cerrar`.
