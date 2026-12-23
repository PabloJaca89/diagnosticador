"""SENCILLO AJUSTADO, escrito dos veces por caminos distintos (ajustado y ajustado_b) para compararlos.
Un día al mes. Aviso = Sahm ≥ 0,5 y S&P 500 bajo su media de 40 semanas, y menos de 40 puntos.
 1. Aviso: el primer mes, la mitad de la indexación a ANTIFRÁGIL; el segundo mes con aviso, el resto (si la mitad no llega al mínimo, todo).
 2. Tras vender no se vuelve hasta que el S&P 500 esté sobre su media. Entonces:
    volver="tercios": con ECY < 1,5 no se vuelve; entre 1,5 y 2,5 vuelve solo lo vendido; por encima de 2,5, todo ANTIFRÁGIL. En 3 meses, solo los meses en que se cumpla.
    volver="sextos": no hay recompra; manda el ECY como siempre (1/6 al mes si es > 2,5).
 3. Sin nada de lo anterior: ECY > 2,5, 1/6 a la indexación; ECY < 1,5, 1/6 a ANTIFRÁGIL (nunca con 40 puntos o más).
 4. reserva: parte del total que se queda en ANTIFRÁGIL aunque la bolsa esté barata; se gasta entera con ECY > 2,5 y 40 puntos."""
from op_ref import Cartera, MINIMO, APORTE, COSTE, BLOQUES
import op_ref as M


def ajustado(viernes, ecy, puntos, aviso0, bajo, rend, capital=10000.0, indexacion=0.0, fase=0, volver="tercios", muy=1.5, reserva=0.0, partes=2, veto=True, puntos_vuelven=False, alto=2.5, piso=0.0, piso_g=0.0, adelanto=False):
    # piso: si Tercio baja de esa parte del total, se completa hasta el 10 % (de la indexación si la hay; si no, de ANTIFRÁGIL)
    c = Cartera(capital, indexacion); K = M.COSTE
    fuera, mitades, vendido = False, 0, 0.0      # mitades: ventas hechas; vendido: importe
    adelantada = False
    vuelta = 0                                    # tercios de la vuelta ya hechos
    paso = None
    hechos, serie, flujos = [], [], [(viernes[0], capital)]
    for t, v in enumerate(viernes):
        if t: c.crece(rend[t])
        h = []
        if (v.day - 1) // 7 == fase:
            e, compra = ecy[t], puntos[t] >= 40
            aviso = bool(aviso0[t]) and not (veto and compra)
            sobre = not bajo[t] or (puntos_vuelven and compra); ocupado = False
            if aviso:
                if vuelta: vuelta = 0; fuera, mitades = False, 0
                x = c.x["index"]
                if x >= MINIMO and mitades < partes:
                    m = x / (partes - mitades)
                    if m < MINIMO: m = x
                    c.index_a_anti(m, False); h.append(("venta", m)); vendido = m + (vendido if fuera else 0.0)
                    mitades += 1; fuera, paso = True, None
            elif fuera and sobre:
                if volver == "sextos" or e < muy: fuera, mitades, vuelta, vendido = False, 0, 0, 0.0
                else:
                    ocupado = True
                    tope = c.anti() if e > alto else min(vendido, c.anti())
                    if e > alto and not compra: tope = max(0.0, tope - reserva * c.total())
                    m = tope / (3 - vuelta)
                    if m < MINIMO <= tope: m = tope
                    if m >= MINIMO: c.anti_a_index(m); h.append(("vuelta", m)); vendido = max(0.0, vendido - m)
                    vuelta += 1
                    if vuelta == 3 or tope - m < 1:
                        fuera, mitades, vuelta, vendido = False, 0, 0, 0.0
                        if e > alto: paso = {"dir": "sube", "base": 0.0, "van": 6, "pend": 0.0}
            libre = not aviso and not fuera and not ocupado
            entra = libre and e > alto
            toca = v.month in (3, 10)
            if (toca and not adelantada) or (adelanto and not toca and entra and compra and not adelantada):
                if entra: c.x["index"] += APORTE * (1 - K)
                else: c.al_bloque_menor(APORTE)
                flujos.append((v, APORTE)); h.append(("aportación" if toca else "aportación adelantada", APORTE)); adelantada = not toca
            elif toca: adelantada = False
            if paso and paso["van"] == 6 and not (e > alto if paso["dir"] == "sube" else e < muy): paso = None
            # con la indexación a medio vender y la bolsa muy cara, lo que quede también sale
            d = "sube" if entra else "baja" if e < muy and not compra and not aviso and not ocupado else None
            if d:
                hay = max(0.0, c.anti() - (0.0 if compra else reserva * c.total())) if d == "sube" else c.x["index"]
                if paso is None or paso["dir"] != d: paso = {"dir": d, "base": hay, "van": 0, "pend": 0.0}
                paso["van"] = min(6, paso["van"] + 1)
                if paso["base"] < 1: paso["base"] = hay
                paso["pend"] += paso["base"] / 6
                m = hay if paso["van"] == 6 or (d == "sube" and compra and reserva) else min(paso["pend"], hay)
                if m >= MINIMO:
                    paso["pend"] = 0.0
                    if d == "sube": c.anti_a_index(m); h.append(("sexto a la indexación", m))
                    else: c.index_a_anti(m, False); h.append(("sexto a ANTIFRÁGIL", m))
            if piso and c.x["tercio"] < piso * c.total():
                m = 0.10 * c.total() - c.x["tercio"]
                if m >= MINIMO:
                    if c.x["index"] >= m: c.x["index"] -= m
                    else: m = c.sale_de_anti(m)
                    c.x["tercio"] += m * (1 - K); h.append(("completa Tercio", m))
            if piso_g and c.x["gamma"] < piso_g * c.total():
                m = 0.05 * c.total() - c.x["gamma"]
                if m >= MINIMO:
                    if c.x["index"] >= m: c.x["index"] -= m
                    else: m = c.sale_de_anti(m)
                    c.x["gamma"] += m * (1 - K); h.append(("completa Gamma", m))
            if c.x["tercio"] >= 0.20 * c.total():
                m = c.x["tercio"] - 0.15 * c.total()
                if m >= MINIMO:
                    c.x["tercio"] -= m
                    if entra: c.x["index"] += m * (1 - K)
                    else: c.entra_en_anti(m * (1 - K))
                    h.append(("tope de Tercio", m))
        hechos.append(h); serie.append(c.total())
    return {"cartera": c, "hechos": hechos, "serie": serie, "flujos": flujos}


# ------------------------------------------------ segunda escritura: primero se decide el modo del mes; después se mueve el dinero
def ajustado_b(viernes, ecy, puntos, aviso0, bajo, rend, capital=10000.0, indexacion=0.0, fase=0, volver="tercios", piso=0.0, piso_g=0.0, adelanto=False, puntos_vuelven=False):
    hucha = 1          # aportaciones del semestre que quedan por hacer
    I, T, G, B = capital * indexacion, capital * .15, capital * .05, [capital * (.80 - indexacion) / 4] * 4
    N = ["ga", "tendencia", "neutral", "oro"]; K = M.COSTE
    modo, ventas, quitado, vueltas = "normal", 0, 0.0, 0
    sentido, base, mes, debe = "", 0.0, 0, 0.0
    serie = []

    def mete(B, x):                       # rellena de menor a mayor hasta igualar
        meta = (sum(B) + x) / 4; falta = [max(0.0, meta - b) for b in B]; o = sorted(range(4), key=lambda i: B[i]); B = B[:]
        for i in o:
            y = min(falta[i], x); B[i] += y; x -= y
        return [b + x / 4 for b in B]

    def saca(B, x):
        s = sum(B); x = min(x, s); meta = (s - x) / 4; o = sorted(range(4), key=lambda i: -B[i]); B = B[:]; q = x
        for i in o:
            y = min(max(0.0, B[i] - meta), q); B[i] -= y; q -= y
        s = sum(B); return ([b - b * q / s for b in B] if q > 1e-9 and s > 0 else B), x

    for t, v in enumerate(viernes):
        if t:
            r = rend[t]; I *= 1 + r["index"]; T *= 1 + r["tercio"]; G *= 1 + r["gamma"]; B = [b * (1 + r[n]) for b, n in zip(B, N)]
        if 7 * fase < v.day <= 7 * fase + 7:
            barata, muycara, compra = ecy[t] > 2.5, ecy[t] < 1.5, puntos[t] >= 40
            alarma = aviso0[t] and not compra
            que = "nada"
            if alarma:
                if modo == "volviendo": modo, ventas, vueltas = "normal", 0, 0
                if I >= MINIMO and ventas < 2: que = "vender"
            elif modo in ("vendido", "volviendo") and (not bajo[t] or (puntos_vuelven and compra)):
                if volver == "sextos" or muycara: modo, ventas, vueltas, quitado = "normal", 0, 0, 0.0; que = "ecy"
                else: que = "volver"
            elif modo == "normal": que = "ecy"
            elif muycara: que = "ecy"
            entra = que == "ecy" and barata and modo == "normal"
            if que == "vender":
                x = I if ventas == 1 or I / 2 < MINIMO else I / 2
                quitado = x + (quitado if modo == "vendido" else 0.0)
                I -= x; B = mete(B, x * (1 - K)); ventas += 1; modo = "vendido"; sentido = ""
            if que == "volver":
                todo = sum(B) if barata else min(quitado, sum(B)); x = todo / (3 - vueltas)
                if x < MINIMO and todo >= MINIMO: x = todo
                if x >= MINIMO: B, y = saca(B, x); I += y * (1 - K); quitado = max(0.0, quitado - x)
                vueltas += 1; modo = "volviendo"
                if vueltas == 3 or todo - x < 1:
                    modo, ventas, vueltas, quitado = "normal", 0, 0, 0.0
                    if barata: sentido, base, mes, debe = "+", 0.0, 6, 0.0
            fecha = v.month in (3, 10)
            if hucha and (fecha or (adelanto and entra and compra)):
                if entra: I += 1000 * (1 - K)
                else: B[B.index(min(B))] += 1000
                hucha = 0
            if fecha: hucha = 1
            if mes == 6 and ((sentido == "+" and not barata) or (sentido == "-" and not muycara)): sentido = ""
            s = "+" if entra else "-" if que == "ecy" and muycara and not compra else ""
            if s:
                hay = sum(B) if s == "+" else I
                if s != sentido: sentido, base, mes, debe = s, hay, 0, 0.0
                mes = min(mes + 1, 6)
                if base < 1: base = hay
                debe += base / 6; x = hay if mes == 6 else min(debe, hay)
                if x >= MINIMO:
                    debe = 0.0
                    if s == "+": B, y = saca(B, x); I += y * (1 - K)
                    else: I -= x; B = mete(B, x * (1 - K))
            tot = I + T + G + sum(B)
            for quien, lim, meta in (("T", piso, .10), ("G", piso_g, .05)):
                tot = I + T + G + sum(B); hay = T if quien == "T" else G; x = meta * tot - hay
                if lim and hay < lim * tot and x >= MINIMO:
                    if I >= x: I -= x
                    else: B, x = saca(B, x)
                    if quien == "T": T += x * (1 - K)
                    else: G += x * (1 - K)
            tot = I + T + G + sum(B)
            if T >= .2 * tot and T - .15 * tot >= MINIMO:
                x = T - .15 * tot; T -= x
                if entra: I += x * (1 - K)
                else: B = mete(B, x * (1 - K))
        serie.append(I + T + G + sum(B))
    return serie
