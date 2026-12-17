"""Sonda 17-12-2026 (4): funciones de amplitud del diagnosticador, fuente habitual y segunda fuente (sin Tiingo)."""
import sys; sys.path.insert(0, ".")
import diagnosticador as d
print("EODData:\n", d.amplitud_eoddata(None))
print("Yahoo:\n", d.amplitud_yahoo(None))
d.PRUEBA_SIN[:] = ["amplitud"]
h = d.actualizar_amplitud(None)
print("AVISOS:", d.AVISOS, "\nERRORES:", d.ERRORES)
print(h)
print(d.resumen_amplitud(h, None))
