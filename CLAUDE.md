# Antes de tocar nada

El autor decide con esta web qué hace con su dinero, y no programa: no puede detectar un error del código. Leer también el [README](README.md) y, en los archivos de su proyecto [«Diagnosticador 2»](https://claude.ai/code/project/chan_01NfCFJecM64KVSMY4xrEq64), `claude/diagnosticador-traspaso.md` y `claude/diagnosticador-registro-cambios.md` (si falta alguno, pedírselo al autor).

## Procedimiento obligatorio
1. **Partir siempre de main recién bajado.** Nunca de una copia vieja. Sin push forzado.
2. **Cada cambio, primero en una rama `ensayo-…`.** Al subirla se hacen solas todas las pruebas (`comprobar-y-publicar.yml`, 0 consultas), sin tocar la web. Con todo en verde se lleva a main, donde se repiten y, si pasan, se publica.
3. **Mirar que ha terminado bien** y leer la web publicada antes de decir que está hecho.
4. **Una regla se cambia en cuatro sitios** (y los puntos o las sinergias, también en `verificacion.py`, `puntuar`): `reglas.py`; el simulador (`MOTOR`, en `simulador.py`); `pruebas/simulacion.py`, escrita a partir de las INSTRUCCIONES y sin mirar `reglas.py`; y `pruebas/seguidor.py`, si cambia la frase de una orden. Después se repite la tabla «Qué habría pasado» (README) y se actualiza `pruebas/pasado.json` (`python pruebas/prueba_ordenes.py 1 --huella`).
5. **Un dato o una señal que decida se calcula también en `verificacion.py`**, por otro camino, y se añade a `escenarios.py`.
6. **Un error encontrado se convierte en prueba**: primero la prueba que falla, después el arreglo. Y se busca el mismo error en el resto del programa.
7. **Nunca se quita ni se rebaja una prueba para que pase un cambio.** Si está mal, se corrige y se explica en el registro de cambios.
8. Los `.github/workflows/*.yml` funcionan en cuanto llegan a main: ensayarlos siempre antes en una rama.

## Con el autor
- **No se da un paso sin haber afianzado el anterior.** No se pasa al punto siguiente hasta comprobar que lo hecho funciona, y nunca se da por comprobado lo que no lo está: se dice qué se ha comprobado, cómo y qué queda sin comprobar.
- Respuestas cortas, en español sencillo, sin contar el proceso. Ni halagos ni consejos de inversión personales.
- **No lanzar `actualizar.yml` a mano** para publicar cambios: gasta consultas. Una actualización al día.
- No escribir su nombre ni su cartera en la web, en el código ni en `datos/`: tampoco si tiene o no algo de un fondo. Lo que tiene solo lo escribe él en el simulador, que no guarda ni envía nada. No publicar precios ni nada de `privado/` o `grabacion/`.
- Cada cambio se apunta en el registro de cambios del proyecto «Diagnosticador 2».
