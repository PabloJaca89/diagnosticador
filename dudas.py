"""DUDAS DE HOY: las que plantea la situación del día y no se responden solas al leer «QUÉ TOCA AHORA», y un texto listo para Claude.

Sin IA: las respuestas salen de reglas.py y de los datos de la web.
"""
import html

import pandas as pd

import reglas
import tablero


def texto_cape(sh):
    """« (CAPE del mes 38,3, percentil 98 desde 1881 · CAPE total return 41,0, percentil 97 desde 1881)» del mismo mes que el ECY.
    Percentil = % de los meses de toda la historia de Shiller con un valor igual o inferior al de ese mes."""
    if sh is None or "ECY" not in sh or not sh["ECY"].notna().any():
        return ""
    mes = sh["ECY"].dropna().index[-1]
    partes = []
    for col, nombre in (("CAPE", "CAPE del mes"), ("CAPE_TR", "CAPE total return")):
        s = sh[col].dropna() if col in sh else pd.Series(dtype=float)
        s = s[s.index <= mes]
        if s.empty:
            partes.append(f"{nombre} sin dato")
            continue
        v = float(s.iloc[-1])
        partes.append(f"{nombre} {reglas.n(v, 1)}, percentil {reglas.n(float((s <= v).mean() * 100), 0)} desde {s.index[0]:%Y}"
                      + (f" (dato de {s.index[-1]:%m-%Y})" if s.index[-1] != mes else ""))
    return " (" + " · ".join(partes) + ")"


def construir(hoy, d, md, fecha_ecy, cape_t, toca, est):
    """Devuelve (html, preguntas). d: lo que decide hoy (reglas.DATOS); md: sus cifras; toca: lo que da reglas.que_toca; est: en qué punto está la estrategia."""
    f, n, u, z, p, m = reglas.f, reglas.n, reglas.u, reglas.nivel(d), reglas.peligro(d), est["mes"]
    prox, si = reglas.con_festivo(reglas.proxima_revision(hoy)), reglas.encendidas(d)
    no = f"No. Solo cuenta lo que haya el primer viernes de cada mes. El próximo, el {prox}."
    D, compra = [], reglas.compraria(est, d)
    if m and reglas.hay_orden(m) and m["que"] != "peligro":
        D.append(("No hice la orden de este mes, o la de otros meses: ¿llego tarde?", "Mira si la de este mes sigue en pie: lo dice «Qué toca ahora». Si sigue, hazla. Las de meses anteriores no se recuperan: cada orden es una parte de lo que te queda, así que "
                  "las siguientes salen mayores y el final es el mismo."))
    if m and m["que"] == "burbuja" and reglas.hay_orden(m):
        D.append((f"¿Y si la parte de este mes no llega a {n(reglas.MINIMO, 0)} €?", "Este mes no se mueve nada. Ejemplo con 4.800 €: el primer mes, un sexto son 800 €, nada; el segundo, un quinto son 960 €, nada; el tercero, un cuarto son 1.200 €, y ya se mueven."))
    if d["bajo"] and p is False:
        k = reglas.hacen_falta(z, d["fase"] in reglas.EN_SUELO) if z else None
        D.append(("El S&P 500 está por debajo de su media de 40 semanas: ¿por qué no hay peligro?", f"Porque {reglas.NO_SE_VENDE[z]}" + (
                  ", aunque haya alarmas encendidas: es justo lo que hace falta para comprar. Si un primer viernes ya no está barata o ya no hay suelo, el peligro vuelve a contar." if z == "barata" else ".") if z and k is None else
                  f"Porque eso solo no basta: {'hace falta también una alarma encendida' if k == 1 else 'hacen falta también dos alarmas encendidas'} (paro, inflación o curva de tipos), y hoy {'no hay ninguna' if not si else 'solo está la de ' + si[0]}.".replace("la de el ", "la del ")))
    if p and m and m["que"] != "peligro":
        D.append(("Hoy hay peligro: ¿vendo ya?", no))
    if d["fase"] == "bajista" and m and m["que"] != "peligro":
        D.append(("Hay tendencia bajista: ¿vendo?", "No por eso. Solo dice que un suelo ya es posible. Vender depende del peligro (punto 3) y de lo cara que esté la bolsa (puntos 4 y 5): desde 1929, vender en cuanto empieza una tendencia bajista habría dado peor resultado."))
    if d["fase"] in (*reglas.EN_SUELO, "superada") and compra is False and z and not (est and est["abaratada"]):
        D.append(("Hay suelo: ¿por qué no toca comprar?" if d["fase"] in reglas.EN_SUELO else "La corrección está superada: ¿por qué no toca comprar?", "Porque la bolsa no se ha abaratado desde la última vez que estuvo muy cara o en burbuja. Hacen falta las dos cosas." + (" Desde 1929, comprar tras una corrección superada con la bolsa muy cara o en burbuja salió bien en 1998 y mal en 1999, 2000 y 2022." if d["fase"] == "superada" and z in ("burbuja", "muy cara") else "")))
    if compra is True and m and m["que"] != "compra":
        D.append(("Hoy se cumple lo que hace falta para comprar: ¿empiezo ya?", no))
    for nombre, v, cerca, umbrales in (("ECY", d["ecy"], .2, (reglas.ECY_MUY_CARA, reglas.ECY_BARATA, reglas.ECY_MUY_BARATA)), ("CAPE", d["cape"], 1, (reglas.CAPE_CARA, reglas.CAPE_MUY_CARA))):
        for um in umbrales:
            if v is not None and abs(v - um) <= cerca:
                D.append((f"El {nombre} ({n(v, 2 if nombre == 'ECY' else 1)}) está cerca de {u(um)}: ¿me adelanto?", no))
    if fecha_ecy is not None and (pd.Timestamp(fecha_ecy).year, pd.Timestamp(fecha_ecy).month) != (pd.Timestamp(hoy).year, pd.Timestamp(hoy).month):
        D.append(("¿El ECY está al día?", f"Es el último publicado, de {pd.Timestamp(fecha_ecy):%m-%Y}. El de este mes aún no ha salido."))
    for que, v, desde, hasta, dice in (("paro", md["sahm"], .3, reglas.SAHM, f"La regla de Sahm ({n(md['sahm'] or 0)}) se acerca a {u(reglas.SAHM)}"),
                                       ("inflacion", md["infla"], 1.5, reglas.INFLA, f"La inflación ha subido {n(md['infla'] or 0, 1)} puntos en {reglas.INFLA_MESES} meses, cerca de {u(reglas.INFLA)}")):
        if d[que] is False and v is not None and desde <= v < hasta:
            D.append((f"{dice}: ¿vendo algo antes?", "No. La alarma todavía está apagada y, aunque se encienda, solo cuenta con el S&P 500 por debajo de su media de 40 semanas y un primer viernes de mes."))
    faltan = [c for _, b, c in toca if b == reglas.FALTA]
    if faltan:
        D = [("¿Puedo hacer hoy lo que dice «QUÉ TOCA AHORA»?", "Solo lo que no salga como «no se puede decidir». " + faltan[0])]

    num = lambda x, k=2: "sin dato" if x is None else n(x, k)
    ctx = [f"Hola, Claude. Tengo una duda sobre mi estrategia de cartera (proyecto Diagnosticador 2). Datos de la web a {f(hoy)}:",
           f"- {reglas.FRASE_NIVEL[z]}: ECY {num(d['ecy'])}{cape_t}; CAPE al precio del viernes, {num(d['cape'], 1)}.",
           f"- ¿Hay peligro? {'Sí' if p else 'No se sabe' if p is None else 'No'}. Alarmas encendidas: {reglas.y_(si) if si else 'ninguna'} (Sahm, {num(md['sahm'])}; inflación, {num(md['infla'], 1)} puntos en {reglas.INFLA_MESES} meses; curva de tipos, "
           f"{num(md['curva'])} en su punto más bajo de 12 meses). S&P 500, {num(md['dist40'], 1)} % respecto a su media de {reglas.MEDIA} semanas.",
           f"- {reglas.FRASE_FASE[d['fase']]}." + (f" {tablero.explica_fase(d, md)}" if d["fase"] else "") + f" Señal de la Fed: {'sí' if d['fed'] else 'no se sabe' if d['fed'] is None else 'no'} (balance, {num(md['fed'], 1)} % en {reglas.FED_SEMANAS} semanas).",
           "- Qué toca, según la web:"] + [f"  · {a}: {b}. {c}" for a, b, c in toca]
    ctx += ["Las reglas completas están en el resumen de la web (botón «Copiar enlace para la IA»).", "",
            "Lo que tengo en la ADAPTATIVA: BETA (fondos de indexación ___ €, Tercio ___ €, Gamma Global ___ €) · ANTIFRÁGIL ___ € · En la PERMANENTE: ___ · Movimientos hechos: ___", "Mi duda: ___"]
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
