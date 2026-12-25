"""DUDAS DE HOY: las que plantea la situación del día y no se responden solas al leer «QUÉ TOCA AHORA», y un texto listo para Claude.

Sin IA: las respuestas salen de reglas.py y de los datos de la web.
"""
import html

import pandas as pd

import reglas


def texto_cape(sh):
    """« (CAPE 38,3, percentil 98 desde 1881 · CAPE total return 41,0, percentil 97 desde 1881)» del mismo mes que el ECY.
    Percentil = % de los meses de toda la historia de Shiller con un valor igual o inferior al de ese mes."""
    if sh is None or "ECY" not in sh or not sh["ECY"].notna().any():
        return ""
    mes = sh["ECY"].dropna().index[-1]
    partes = []
    for col, nombre in (("CAPE", "CAPE"), ("CAPE_TR", "CAPE total return")):
        s = sh[col].dropna() if col in sh else pd.Series(dtype=float)
        s = s[s.index <= mes]
        if s.empty:
            partes.append(f"{nombre} sin dato")
            continue
        v = float(s.iloc[-1])
        partes.append(f"{nombre} {reglas.n(v, 1)}, percentil {reglas.n(float((s <= v).mean() * 100), 0)} desde {s.index[0]:%Y}"
                      + (f" (dato de {s.index[-1]:%m-%Y})" if s.index[-1] != mes else ""))
    return " (" + " · ".join(partes) + ")"


def _racha_ecy(sh):
    """(desde qué mes, cuántos meses, ¿desde el principio de la serie?) lleva el ECY en la misma situación que hoy."""
    try:
        s = sh["ECY"].dropna()
        cat = [reglas.situacion(float(x)) for x in s]
        k = 0
        while k < len(cat) and cat[-1 - k] == cat[-1]:
            k += 1
        return s.index[-k], k, k == len(cat)
    except Exception:  # noqa
        return None


def construir(hoy, ecy, ecy_t, fecha_ecy, sh, punt, suelo, aviso, sahm_v, sahm_t, d40_t, toca, est, faltan=(), infla=None, infla_t="sin dato"):
    """Devuelve (html, preguntas). toca: lo que da reglas.que_toca; est: en qué punto está la estrategia."""
    f, n, sit = reglas.f, reglas.n, reglas.situacion(ecy)
    fase = est["venta"]["fase"]
    compra, vende = reglas.senal_compra(suelo, ecy), reglas.hay_venta(aviso, suelo, ecy)
    prox = reglas.proxima_revision(hoy)
    racha = _racha_ecy(sh) if sh is not None and ecy is not None else None
    D = []
    if fase == "normal" and sit in ("bolsa barata", "bolsa muy cara") and aviso is False:
        que = "ANTIFRÁGIL" if sit == "bolsa barata" else "los fondos de indexación. El PIAS se vende entero con el último 1/6"
        if racha and racha[1] > 1:
            D.append((f"La {sit.replace('bolsa', 'bolsa está')} desde {racha[0]:%m-%Y}: ¿llego tarde para empezar el paso?",
                      f"No. Mientras siga así, toca 1/6 cada mes: si no has empezado, el primero es la sexta parte de lo que tengas ahora en {que}."))
        D.append((f"¿Y si 1/6 sale por menos de {n(reglas.MINIMO, 0)} €?",
                  "Se deja para el mes siguiente y se suma. Ejemplo: con 4.800 €, 1/6 son 800; este mes nada y el que viene, 1.600."))
    if ecy is not None:
        for um in (reglas.ECY_MUY_CARA, reglas.ECY_BARATA):
            if abs(ecy - um) <= 0.2:
                D.append((f"El ECY ({n(ecy)}) está cerca de {reglas.u(um)}: ¿me adelanto?", f"No. Cuenta el dato del primer viernes de cada mes; el próximo, el {f(prox)}."))
        if fecha_ecy is not None and (pd.Timestamp(fecha_ecy).year, pd.Timestamp(fecha_ecy).month) != (pd.Timestamp(hoy).year, pd.Timestamp(hoy).month):
            D.append(("¿El ECY está al día?", f"Es el último publicado, de {pd.Timestamp(fecha_ecy):%m-%Y}. El de este mes aún no ha salido."))
    if aviso is False and sahm_v is not None and 0.3 <= sahm_v < reglas.SAHM:
        D.append((f"La regla de Sahm ({sahm_t}) se acerca a {reglas.u(reglas.SAHM)}: ¿vendo algo antes?", "No. Solo cuenta si un primer viernes de mes ha llegado y, a la vez, el S&P 500 está bajo su media de 40 semanas."))
    if aviso is False and infla is not None and 1.5 <= infla < reglas.INFLA:
        D.append((f"La inflación ha subido {infla_t} puntos en {reglas.INFLA_MESES} meses, cerca de {reglas.u(reglas.INFLA)}: ¿vendo algo antes?", f"No. Solo cuenta si además pasa del {reglas.INFLA_MIN} %, un primer viernes de mes ha llegado y, a la vez, el S&P 500 está bajo su media de 40 semanas."))
    if suelo is True and sit == "bolsa muy cara":
        D.append(("El suelo está completo, pero la bolsa está muy cara: ¿compro indexación?", f"No. Hay {punt} puntos y la compra fuerte pide {reglas.COMPRA}: con un ECY por debajo de {reglas.u(reglas.ECY_MUY_CARA)} no se llega. Con {reglas.NO_VENDER} o más solo se deja de vender."))
    elif compra is True and est["mes"] and not est["mes"]["fuerte"] and fase != "fuerte" and not est["venta"].get("comprada"):
        D.append(("Hoy hay señal de compra: ¿empiezo ya a pasar ANTIFRÁGIL a la indexación?", f"No. Solo cuenta la que haya el primer viernes de mes; el próximo, el {f(prox)}."))
    if vende is True and est["mes"] and not est["mes"]["vende"]:
        D.append(("Hoy hay aviso de venta: ¿vendo ya?", f"No. Solo cuenta el que haya el primer viernes de mes; el próximo, el {f(prox)}."))
    if aviso is True and vende is False and sit == "bolsa barata" and not suelo:
        D.append(("Hay aviso de venta: ¿por qué no se vende?", f"Porque la bolsa está muy barata (ECY {n(ecy)}, por encima de {reglas.u(reglas.ECY_NO_VENDER)}): son {punt} puntos, y con {reglas.NO_VENDER} o más no se vende."))
    if fase in ("vendida", "vuelta"):
        D.append(("No vendí nada por el aviso: ¿qué hago?", "Nada mientras haya aviso. Cuando se vaya, para ti manda el ECY como siempre; la vuelta es solo para quien vendió. La web no sabe lo que tienes y "
                  "seguirá dando las órdenes de quien vendió: rellena el simulador y te dirá las tuyas."))
    if faltan:
        D = [("¿Puedo hacer hoy lo que dice «QUÉ TOCA AHORA»?", "Solo lo que no salga como «no se puede decidir». Faltan: " + "; ".join(faltan) + ".")]

    ctx = [f"Hola, Claude. Tengo una duda sobre mi estrategia de cartera (proyecto Diagnosticador 2). Datos de la web a {f(hoy)}:",
           f"- ECY {ecy_t}: {sit}" + (f" desde {racha[0]:%m-%Y}" if racha else "") + ".",
           f"- Puntuación: {punt}/100 (desde {reglas.NO_VENDER} no se vende indexación; desde {reglas.COMPRA}, compra fuerte). Aviso de venta: {'sí' if aviso else 'no se puede comprobar' if aviso is None else 'no'} (Sahm {sahm_t}; inflación, {infla_t} puntos en {reglas.INFLA_MESES} meses; S&P 500 {d40_t} de su media de 40 semanas).",
           "- Qué toca, según la web:"] + [f"  · {a}: {b}. {c}" for a, b, c in toca]
    ctx += ["Las reglas completas están en el resumen de la web (botón «Copiar enlace para la IA»).", "",
            "Mi cartera: fondos de indexación ___ € · PIAS ___ € · GESTIÓN ACTIVA (Tercio ___ €, Gamma Global ___ €) · ANTIFRÁGIL ___ € · Movimientos hechos: ___", "Mi duda: ___"]
    _e = lambda t: html.escape(str(t), quote=False)
    h = ('<details class="instr dudas"><summary>DUDAS DE HOY</summary>'
         + ("<ol>" + "".join(f"<li><b>{_e(p)}</b><br>{_e(r)}</li>" for p, r in D) + "</ol>" if D else "<p>Ninguna con la situación de hoy.</p>")
         + '<p><b>Si te queda una duda</b>, rellena los huecos y pega este texto en Claude:</p>'
         f'<textarea id="dudas-txt" rows="14">{_e(chr(10).join(ctx))}</textarea>'
         '<p><button type="button" id="dudas-copiar" onclick="(function(b){var t=document.getElementById(\'dudas-txt\');'
         'function ok(){b.textContent=\'Copiado\';setTimeout(function(){b.textContent=\'Copiar texto\';},2000);}'
         'if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t.value).then(ok,function(){t.select();'
         'document.execCommand(\'copy\');ok();});}else{t.select();document.execCommand(\'copy\');ok();}})(this)">Copiar texto</button></p></details>')
    return h, D


CSS = ("details.dudas ol{padding-left:22px}details.dudas li{margin:6px 0;text-align:left}"
       "details.dudas textarea{width:100%;box-sizing:border-box;font:inherit;font-size:.85em;background:var(--panel);color:inherit;"
       "border:1px solid var(--b);border-radius:6px;padding:6px}"
       "details.dudas button{cursor:pointer;padding:5px 14px;border:1px solid var(--b);border-radius:6px;background:rgba(47,111,219,.12);"
       "color:inherit;font-weight:600}")
