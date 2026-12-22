"""Archivo propio de los datos que deciden (Pablo, 22-12-2026: que la web dure años aunque una fuente cambie o desaparezca).

Carpeta «privado/»: precios de los fondos, diferencial high yield y las series que deciden (ECY, Baa, VIX, Sahm, liquidez, flujos de la Fed).
NUNCA se publica en claro: Tiingo prohíbe redistribuir sus datos y varias series de FRED son de terceros (Moody's, ICE, Cboe). Vive en la
caché de GitHub y, una vez al mes, se guarda CIFRADA en el repositorio (datos/privado.enc), por si la caché se pierde.
La clave de cifrado está guardada dos veces, cerrada con la clave de Tiingo y con la de FRED: con UNA de las dos se abre.

    python archivo.py abrir     antes de actualizar: si la caché no la trae, descifra la última copia (o recoge los archivos antiguos de datos/)
    python archivo.py cerrar    después: guarda la copia cifrada del mes, comprueba que se abre y solo entonces quita de datos/ lo que no debe ser público
"""
import base64
import datetime as dt
import io
import os
import re
import secrets
import shutil
import subprocess
import sys
import tarfile

CARPETA = "privado"
DATOS = "datos"
CIFRADO = os.path.join(DATOS, "privado.enc")
CLAVES = {"TIINGO_API_KEY": os.path.join(DATOS, "privado_clave_tiingo.enc"), "FRED_API_KEY": os.path.join(DATOS, "privado_clave_fred.enc")}
FECHA = os.path.join(DATOS, "privado_fecha.txt")
PRIVADOS = ("precios_tiingo.csv", "hy.csv")      # archivos que antes estaban en datos/ (públicos)


def ruta(nombre, escribir=False):
    """Dónde está un archivo de datos: los privados en privado/ (o, si aún no se han movido, en datos/); el resto en datos/."""
    if nombre not in PRIVADOS:
        return os.path.join(DATOS, nombre)
    r = os.path.join(CARPETA, nombre)
    if escribir:
        os.makedirs(CARPETA, exist_ok=True)
        return r
    viejo = os.path.join(DATOS, nombre)
    return r if os.path.exists(r) or not os.path.exists(viejo) else viejo


# ------------------------------------------------------------------ series que deciden
def _ruta_serie(nombre):
    return os.path.join(CARPETA, "series", re.sub(r"[^A-Za-z0-9]+", "_", nombre) + ".csv")


def leer(nombre):
    import pandas as pd
    r = _ruta_serie(nombre)
    if not os.path.exists(r):
        return None
    return pd.read_csv(r, parse_dates=["fecha"]).set_index("fecha").sort_index()


def guardar(nombre, df):
    r = _ruta_serie(nombre)
    os.makedirs(os.path.dirname(r), exist_ok=True)
    df = df.copy()
    df.index.name = "fecha"
    df.to_csv(r)


def unir(nombre, s):
    """Guarda la serie y, si la fuente ha recortado su historia (como hizo FRED con el diferencial high yield), la completa con la guardada.
    Devuelve (serie, aviso o None). Solo completa si las dos coinciden en sus fechas comunes."""
    import pandas as pd
    s = s.dropna().sort_index()
    v = leer(nombre)
    aviso = None
    if v is not None and len(v):
        v = v.iloc[:, 0].dropna()
        antes = v[v.index < s.index[0]]
        if len(antes) and (s.index[0] - v.index[0]).days > 366:
            com = v.index.intersection(s.index)
            escala = float(s.std() or 1) or 1.0
            if len(com) < 8 or float((s[com] - v[com]).abs().median()) > 0.05 * escala:
                return s, f"la fuente ha recortado su historia (ahora empieza el {s.index[0]:%d-%m-%Y}) y no cuadra con el archivo propio: no se completa"
            s = pd.concat([antes, s]).rename(s.name)
            aviso = f"la fuente ha recortado su historia: lo anterior al {com[0]:%d-%m-%Y} sale del archivo propio de la web"
    guardar(nombre, s.to_frame("valor"))
    return s, aviso


# ------------------------------------------------------------------ cifrado
def _openssl(datos, clave, abrir=False):
    r = subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-md", "sha256", "-pass", "env:CLAVE_ARCHIVO"] + (["-d"] if abrir else ["-salt"]),
                       input=datos, capture_output=True, env={**os.environ, "CLAVE_ARCHIVO": clave})
    if r.returncode:
        raise RuntimeError("no se puede " + ("abrir" if abrir else "cifrar"))
    return r.stdout


def _descifrar():
    maestra = None
    for var, r in CLAVES.items():
        k = os.environ.get(var, "").strip()
        if not k or not os.path.exists(r):
            continue
        try:
            maestra = _openssl(base64.b64decode(open(r, "rb").read()), k, abrir=True).decode()
            if re.fullmatch(r"[0-9a-f]{64}", maestra):
                break
            maestra = None
        except Exception:  # noqa  (esa clave ha cambiado: se prueba la otra)
            maestra = None
    if maestra is None:
        raise RuntimeError("ninguna de las dos claves abre la copia cifrada")
    return _openssl(open(CIFRADO, "rb").read(), maestra, abrir=True)


def _contenido(tar_b):
    with tarfile.open(fileobj=io.BytesIO(tar_b), mode="r:xz") as t:
        return {m.name: t.extractfile(m).read() for m in t.getmembers() if m.isfile()}


def _lista():
    out = {}
    for d, _, fs in os.walk(CARPETA):
        for f in fs:
            p = os.path.join(d, f)
            out[os.path.relpath(p, CARPETA).replace(os.sep, "/")] = open(p, "rb").read()
    return out


def abrir():
    if os.path.exists(os.path.join(CARPETA, "precios_tiingo.csv")):
        print("Archivo privado: el de la caché.")
    elif os.path.exists(CIFRADO):
        try:
            for n, b in _contenido(_descifrar()).items():
                p = os.path.normpath(os.path.join(CARPETA, n))
                if not p.startswith(CARPETA + os.sep):
                    continue
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "wb").write(b)
            print("Archivo privado: recuperado de la copia cifrada.")
        except Exception as ex:  # noqa  (sin archivo: los precios se vuelven a descargar enteros)
            print(f"::warning::Archivo privado no recuperado: {ex}")
    for n in PRIVADOS:                       # primera vez: recoge lo que estaba en datos/
        a, b = os.path.join(DATOS, n), os.path.join(CARPETA, n)
        if os.path.exists(a) and not os.path.exists(b):
            os.makedirs(CARPETA, exist_ok=True)
            shutil.copy2(a, b)
            print(f"Archivo privado: recogido {n}.")


def cerrar(hoy=None):
    hoy = hoy or dt.date.today()
    if not os.path.exists(os.path.join(CARPETA, "precios_tiingo.csv")):
        print("Archivo privado: no hay nada que guardar.")
        return
    mes = open(FECHA).read()[:7] if os.path.exists(FECHA) else ""
    if mes != f"{hoy:%Y-%m}" or not os.path.exists(CIFRADO):
        claves = {v: os.environ.get(v, "").strip() for v in CLAVES}
        if not all(claves.values()):
            print("::warning::Copia cifrada no hecha: falta una clave. No se quita nada.")
            return
        dentro = _lista()
        mem = io.BytesIO()
        with tarfile.open(fileobj=mem, mode="w:xz") as t:
            for n in sorted(dentro):
                inf = tarfile.TarInfo(n)
                inf.size = len(dentro[n])
                t.addfile(inf, io.BytesIO(dentro[n]))
        maestra = secrets.token_hex(32)
        copia = {r: open(r, "rb").read() for r in (CIFRADO, FECHA, *CLAVES.values()) if os.path.exists(r)}
        try:
            open(CIFRADO, "wb").write(_openssl(mem.getvalue(), maestra))
            for v, r in CLAVES.items():
                open(r, "wb").write(base64.b64encode(_openssl(maestra.encode(), claves[v])))
            open(FECHA, "w").write(f"{hoy:%Y-%m-%d}\n")
            for v in CLAVES:                     # se comprueba que se abre con cada clave por separado y que está todo
                otra = {x: os.environ.pop(x, None) for x in CLAVES if x != v}
                try:
                    if _contenido(_descifrar()) != dentro:
                        raise RuntimeError("la copia cifrada no coincide con lo guardado")
                finally:
                    os.environ.update({x: y for x, y in otra.items() if y is not None})
            print(f"Copia cifrada del mes guardada y comprobada ({os.path.getsize(CIFRADO) // 1024} KB).")
        except Exception as ex:  # noqa  (se deja todo como estaba)
            for r in (CIFRADO, FECHA, *CLAVES.values()):
                if r in copia:
                    open(r, "wb").write(copia[r])
                elif os.path.exists(r):
                    os.remove(r)
            print(f"::warning::Copia cifrada no hecha: {ex}. No se quita nada.")
            return
    for n in PRIVADOS:
        r = os.path.join(DATOS, n)
        if os.path.exists(r) and os.path.exists(os.path.join(CARPETA, n)):
            os.remove(r)
            print(f"Quitado de la parte pública: {n}")


if __name__ == "__main__":
    {"abrir": abrir, "cerrar": cerrar}[sys.argv[1]]()
