# Diagnosticador de mercados

Web: https://pablojaca89.github.io/diagnosticador/ · Texto: [docs/resumen.txt](docs/resumen.txt) · Reglas en una hoja: [docs/manual.html](docs/manual.html)

Web personal del autor. Una vez al día descarga datos públicos, calcula unas pocas señales comprobadas con la historia (1998–2026) y dice qué toca hacer con la cartera. Está pensada para durar décadas. El autor no programa: quien la continúe (persona o IA) escribe y sube todo el código.

## Cómo funciona
| Archivo | Qué hace |
|---|---|
| `reglas.py` | **Las reglas de la estrategia, en un solo sitio**: umbrales, puntos, INSTRUCCIONES, «Qué toca ahora» y plan manual. Para cambiar una regla, solo aquí |
| `diagnosticador.py` | Programa principal: descargas, señales, tarjetas y página |
| `bloques.py` | Datos de apoyo por bloques (crédito, inflación, empleo, Europa…): no deciden nada |
| `dudas.py` | «Dudas de hoy»: solo las que pueden surgir con los datos de ese día |
| `recompras.py` | Blackout de recompras |
| `archivo.py` | Archivo propio y privado de los datos que deciden, con copia mensual cifrada |
| `grabadora.py` | Rehacer la web sin consultas al cambiar textos o reglas |
| `parada.py` | Último recurso: si la actualización se para entera, pone un aviso rojo arriba de la web |
| `prueba_fallos.py` | Prueba: provoca un error en cada instrucción y comprueba que la web sale igual y lo dice |
| `comprobacion.py` | Comprobación histórica de las señales (a mano, desde Actions) |
| `datos/` | Históricos propios, públicos (`estrategia.json`: en qué punto están la venta, la recompra y el chollazo) · `docs/` es la web publicada |

Automatizaciones (`.github/workflows/`): `actualizar.yml`, una al día desde las 06:00 de Madrid; `rehacer.yml`, al subir código, con 0 consultas; `prueba-fallos.yml`, al subir código, con 0 consultas; `comprobacion.yml`, a mano.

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
9. **Un error en una parte no para la web.** Todo el programa principal va dentro de `with parte(...)` o `intento(...)`: lo que falla sale «sin dato» y en el detector, y si afecta a una orden, «NO SE PUEDE DECIDIR HOY». El código nuevo, igual (lo vigila `prueba_fallos.py`).
10. Los fallos se corrigen en su causa, no frase a frase. Fechas en formato dd-mm-aaaa.

## Fuentes de lo que decide
| Dato | Habitual | Si falla |
|---|---|---|
| ECY y CAPE | shillerdata.com | Copia pública `datasets/s-and-p-500` en GitHub → cálculo propio (hasta 12 meses; error máximo ≈ 0,04 puntos por mes, y no se da si queda cerca de un umbral) |
| Regla de Sahm | FRED | Calculada con el paro del BLS |
| Flujos de fondos (Z.1) | FRED | Archivo de la Reserva Federal |
| VIX y VIX3M | Cboe | CNBC |
| Precios | Tiingo | Yahoo Finance |
| DXY | CNBC | Yahoo Finance → calculado con FRED |
| IPC | FRED | BLS |
| Diferencial Baa (26 de los 100 puntos) y liquidez (12) | FRED | **Sin sustituto conocido** |

Si una fuente recorta su historia, la web la completa con su archivo propio.

## Recuperar el archivo privado
`datos/privado.enc` se abre con una de las dos claves:

```
export TIINGO_API_KEY=…      # o FRED_API_KEY
python archivo.py abrir      # deja los datos en privado/
```

Si se cambia una clave en Tiingo o FRED, basta con actualizar el secreto en GitHub: la copia del mes siguiente se cierra con la nueva. No cambiar las dos a la vez.

## Revisión anual (enero)
1. `diagnosticador.py`: fechas de la Fed (`FOMC`, hasta 01-2028) y del IPC (`IPC_EEUU`, hasta 12-2027).
2. `requirements.txt`, versión de Python y de las acciones de GitHub: subirlas y probar antes en una rama.
3. Detector de fallos: fuentes que lleven tiempo caídas. Arreglarlas, cambiarlas o quitarlas.
4. `reglas.py`: fechas y cifras de «Qué habría pasado». `docs/manual.html` se rehace solo cada día con esas reglas.
5. Que los fondos sigan existiendo, con el mismo gestor y los mismos gastos.
6. Repetir la comprobación histórica.

## Montarla de cero en otro sitio
1. Copiar esta carpeta.
2. `pip install -r requirements.txt` con Python 3.12.
3. Definir las dos claves y ejecutar `python archivo.py abrir` y `python diagnosticador.py`.
4. Publicar la carpeta `docs/`. Es una web estática: sirve en cualquier alojamiento.
5. Repetir el paso 3 una vez al día con un programador de tareas, terminando con `python archivo.py cerrar`.
