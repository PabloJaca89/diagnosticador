"""Decirle a la web algo que no puede saber: qué hay de verdad en la cartera. Se añade a la libreta de órdenes (datos/estrategia.json), no se borra nada.

  python pruebas/anotar.py indexacion si|no     hay (o no hay) algo en los fondos de indexación
  python pruebas/anotar.py sin-venta            el último aviso no hizo vender nada (no había indexación, o la mitad no llegaba al mínimo): vuelve a mandar el ECY
Después, subir datos/estrategia.json a main: la web lo tiene en cuenta desde la siguiente actualización diaria. Solo cuando lo diga el autor.
"""
import datetime as dt
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
import reglas  # noqa


def anotar(lib, que, dia=None):
    est = lib["estado"]
    if que in (["indexacion", "si"], ["indexacion", "no"]):
        cambio = {"indexacion": que[1] == "si"}
        if que[1] == "no" and est["paso"] and est["paso"]["dir"] == "baja":             # no hay sextos que sacar
            cambio["paso"] = None
            if est["mes"] and est["mes"]["paso"] == "baja":
                cambio["mes"] = {**est["mes"], "paso": None}
    elif que == ["sin-venta"] and est["venta"]["fase"] == "vendida":
        cambio = {"venta": {"fase": "normal"}, "indexacion": False}
    else:
        raise SystemExit(__doc__)
    nueva = {**lib, "entradas": [*lib["entradas"], [dia or f"{dt.date.today():%Y-%m-%d}", "corrige", cambio]]}
    nueva["estado"] = reglas.rehacer(nueva)
    return nueva


if __name__ == "__main__":
    ruta = os.path.join(RAIZ, "datos", "estrategia.json")
    lib, aviso = reglas.leer_libreta(ruta)
    lib = anotar(lib, sys.argv[1:])
    reglas.guardar_libreta(ruta, lib)
    print(aviso or "Anotado.", reglas.leer_libreta(ruta)[0]["entradas"][-1])
