"""Rehacer la web SIN CONSULTAS (22-12-2026).

GRABAR=1   (actualización diaria): guarda en «grabacion/» cada respuesta recibida, la hora de inicio y el estado de datos/, copias/ y privado/ ANTES de empezar.
REHACER=1  (al cambiar textos o reglas): repite la ejecución con esas respuestas, esa hora y ese estado. Con la red cortada: 0 consultas.
           Si el código nuevo pide algo que no se grabó, se apunta en FALTAN y la web no se publica (espera a la actualización diaria).
Sin ninguna de las dos variables, no hace nada. Un fallo al grabar nunca detiene la actualización diaria.
La grabación vive en la caché de GitHub (no en el repositorio) y no contiene las claves de las fuentes.
"""
import gzip
import hashlib
import json
import os
import pickle
import re
import shutil
import threading
import time

import pandas as pd
import requests

CARPETA = "grabacion"
VERSION = 1
GRABAR = os.environ.get("GRABAR", "") == "1"
REHACER = os.environ.get("REHACER", "") == "1"
FALTAN = []                    # peticiones que no estaban grabadas
VENCIDOS = []                  # límites de tiempo que saltaron en la ejecución grabada
_CLAVES = re.compile(r"(?i)\b(api_key|apikey|token|registrationkey)=[^&\s'\")]*")
_cerrojo = threading.Lock()
_veces = {}
_errores = []
_ultima = threading.local()     # al rehacer: a qué hora llegó la última respuesta de este hilo
_meta = {}
_get, _post = requests.get, requests.post


def _limpia(t):
    return _CLAVES.sub(r"\1=", str(t))


def _clave(metodo, url, params, k):
    u = requests.Request(metodo, url, params=params).prepare().url
    return _limpia(f"{metodo} {u} {json.dumps(k.get('json'), sort_keys=True, default=str)} {k.get('data')!r}")


def _ruta(clave, n):
    return os.path.join(CARPETA, "respuestas", f"{hashlib.sha256(clave.encode()).hexdigest()[:32]}_{n}.gz")


def _turno(clave):
    with _cerrojo:
        n = _veces.get(clave, 0)
        _veces[clave] = n + 1
    return n


def _guardar(clave, d):
    try:
        with gzip.open(_ruta(clave, _turno(clave)), "wb", compresslevel=4) as f:
            pickle.dump({"clave": clave, "t": time.time(), **d}, f)
    except Exception as ex:  # noqa  (grabar nunca detiene la actualización)
        _errores.append(str(ex)[:120])


def _grabando(metodo, original):
    def pedir(url, params=None, **k):
        try:
            clave = _clave(metodo, url, params, k)
        except Exception as ex:  # noqa
            _errores.append(str(ex)[:120])
            return original(url, params=params, **k)
        try:
            r = original(url, params=params, **k)
        except Exception as ex:
            _guardar(clave, {"error": type(ex).__name__, "texto": _limpia(ex)})
            raise
        _guardar(clave, {"estado": r.status_code, "contenido": r.content, "url": _limpia(r.url), "codificacion": r.encoding, "motivo": r.reason,
                         "cabeceras": {a: b for a, b in r.headers.items() if a.lower() != "set-cookie"}})
        return r
    return pedir


def _repitiendo(metodo):
    def pedir(url, params=None, **k):
        clave = _clave(metodo, url, params, k)
        n = _turno(clave)
        ruta = _ruta(clave, n)
        if not os.path.exists(ruta):
            FALTAN.append(clave[:200])
            raise requests.exceptions.ConnectionError("no se consultó en la última actualización")
        with gzip.open(ruta, "rb") as f:
            d = pickle.load(f)
        _ultima.t = d["t"]
        if "error" in d:
            raise getattr(requests.exceptions, d["error"], requests.exceptions.ConnectionError)(d["texto"])
        r = requests.Response()
        r.status_code, r._content, r.url, r.encoding, r.reason = d["estado"], d["contenido"], d["url"], d["codificacion"], d["motivo"]
        r._content_consumed = True
        r.headers.update(d["cabeceras"])
        return r
    return pedir


def ahora():
    """Hora UTC (con zona). Al rehacer, la hora a la que empezó la actualización grabada."""
    return pd.Timestamp(_meta["inicio"]) if REHACER else pd.Timestamp.now(tz="UTC")


def hora():
    """time.time() de la última consulta. Al rehacer, la hora real a la que se hizo (para contar bien las consultas por minuto)."""
    return getattr(_ultima, "t", None) or time.time() if REHACER else time.time()


def nota():
    """Texto de la cabecera: al rehacer, dice que solo han cambiado textos o reglas (la hora de los datos es la de su descarga)."""
    if not REHACER:
        return ""
    return f" · textos y reglas al {pd.Timestamp.now(tz='UTC').tz_convert('Europe/Madrid'):%d-%m-%Y %H:%M}, con esos mismos datos"


def vencido(limite, nombre):
    """¿Ha pasado el límite de tiempo? Al rehacer, responde lo mismo que en la actualización grabada."""
    if REHACER:
        return nombre in _meta["vencidos"]
    v = time.time() > limite
    if v:
        VENCIDOS.append(nombre)
    return v


def cerrar(inicio):
    """Al terminar bien: da la grabación por completa, o dice si faltaba alguna respuesta."""
    if GRABAR:
        if _errores:
            print(f"GRABACIÓN INCOMPLETA ({len(_errores)} fallos): {_errores[0]}. Hoy no se podrá rehacer la web sin consultas.")
            shutil.rmtree(CARPETA, ignore_errors=True)
            return
        with open(os.path.join(CARPETA, "meta.json"), "w", encoding="utf-8") as f:
            json.dump({"version": VERSION, "inicio": inicio.isoformat(), "vencidos": VENCIDOS}, f)
        print(f"GRABACIÓN COMPLETA: {sum(_veces.values())} respuestas.")
    if REHACER:
        print(f"REHECHA SIN CONSULTAS: {sum(_veces.values()) - len(FALTAN)} respuestas grabadas, {len(FALTAN)} que faltan.")
        with open("rehacer_faltan.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(FALTAN))


def _sin_red(*a, **k):
    raise OSError("red cortada: la web se está rehaciendo sin consultas")


if GRABAR and REHACER:
    raise SystemExit("GRABAR y REHACER a la vez: no")
if GRABAR:
    try:
        shutil.rmtree(CARPETA, ignore_errors=True)
        os.makedirs(os.path.join(CARPETA, "respuestas"))
        for c_ in ("datos", "copias", "privado"):
            if os.path.isdir(c_):
                shutil.copytree(c_, os.path.join(CARPETA, c_))
        requests.get, requests.post = _grabando("GET", _get), _grabando("POST", _post)
    except Exception as ex_:  # noqa
        print(f"No se puede grabar ({ex_}): la actualización sigue sin grabar.")
        GRABAR = False
if REHACER:
    import socket
    _meta = json.load(open(os.path.join(CARPETA, "meta.json"), encoding="utf-8"))
    if _meta["version"] != VERSION:
        raise SystemExit("La grabación es de otra versión: espera a la actualización diaria.")
    for c_ in ("datos", "copias", "privado"):          # exactamente como estaban al empezar: sin los archivos que creó la actualización
        shutil.rmtree(c_, ignore_errors=True)
        if os.path.isdir(os.path.join(CARPETA, c_)):
            shutil.copytree(os.path.join(CARPETA, c_), c_, dirs_exist_ok=True)
    requests.get, requests.post = _repitiendo("GET"), _repitiendo("POST")
    socket.socket.connect = _sin_red
    socket.create_connection = _sin_red
    socket.getaddrinfo = _sin_red
    time.sleep = lambda s: None
