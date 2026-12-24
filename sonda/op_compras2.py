"""SEGUNDO CÁLCULO, escrito aparte y sin usar la simulación: el dinero de cada compra con 40 o más, siguiendo las reglas mes a mes. 0 consultas; solo resultados agregados."""
import sys, io, contextlib, bisect
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_compras as M
import numpy as np
T, sem = M.T, M.sem; R = {k: np.asarray(v, float) for k, v in T.RD.items()}; ecy, pun, sob, dol, avi = np.asarray(T.EC, float), M.n1, list(T.SO), list(T.FO), list(M.AV)
BL = ["ga", "tendencia", "neutral", "oro"]; C = 0.001
def vida(t0, hasta):
    sp, ac = 10000.0, 0.0; an = dict.fromkeys(BL, 0.0)                 # S&P 500, ACWI y los 4 bloques
    vendidas, por_volver, mes_vuelta = 0, 0.0, 0                       # aviso: partes vendidas, lo que falta por volver y mes de la vuelta
    sentido, base, dados, debe = None, 0.0, 0, 0.0                     # paso mensual por el ECY
    en_caso, sin40 = False, 0; serie = []; diario = []
    def a_bolsa(m, t):                                                 # de ANTIFRÁGIL a la indexación: primero de los bloques que más pesan
        nonlocal sp, ac
        meta = (sum(an.values()) - m) / 4; q = m
        for b in sorted(BL, key=lambda z: -an[z]): x = min(max(0.0, an[b] - meta), q); an[b] -= x; q -= x
        tot = sum(an.values())
        if q > 1e-9 and tot > 0:
            for b in BL: an[b] -= an[b] * q / tot
        if dol[t] == "caro": ac += m * (1 - C)
        else: sp += m * (1 - C)
    def a_anti(m):                                                     # de la indexación a ANTIFRÁGIL: de los dos fondos en proporción; primero a los bloques que menos pesan
        nonlocal sp, ac
        tot = sp + ac; sp, ac = sp * (1 - m / tot), ac * (1 - m / tot); q = m * (1 - C); meta = (sum(an.values()) + q) / 4
        for b in sorted(BL, key=lambda z: an[z]): x = min(max(0.0, meta - an[b]), q); an[b] += x; q -= x
        for b in BL: an[b] += q / 4
    for t in range(t0, hasta):
        if t > t0:
            sp *= 1 + R["index"][t]; ac *= 1 + R["acwi"][t]
            for b in BL: an[b] *= 1 + R[b][t]
        if sem[t].day <= 7:
            compra = pun[t] >= 40; aviso = bool(avi[t]) and not compra; e = ecy[t]; ocupado = False
            if en_caso and not compra:
                sin40 += 1
                if sin40 >= 6: en_caso = False
            if compra and not aviso and e >= 1.5:                      # compra fuerte, una vez por caso
                if not en_caso:
                    m = sum(an.values())
                    if m >= 1001: a_bolsa(m, t); diario.append((sem[t], "compra fuerte"))
                    vendidas, por_volver, mes_vuelta = 0, 0.0, 0; sentido, base, dados, debe = ("sube", 0.0, 6, 0.0) if e > 2.5 else (None, 0.0, 0, 0.0); ocupado = True
                en_caso, sin40 = True, 0
            if aviso:
                if mes_vuelta: vendidas, por_volver, mes_vuelta = 0, 0.0, 0
                tot = sp + ac
                if vendidas < 2 and tot >= 1001:
                    m = tot / 2 if vendidas == 0 and tot / 2 >= 1001 else tot; a_anti(m); vendidas += 1; por_volver += m; sentido = None; diario.append((sem[t], "venta"))
                elif vendidas == 1: vendidas = 2
            elif vendidas and not ocupado:
                if e < 1.5: vendidas, por_volver, mes_vuelta = 0, 0.0, 0
                elif sob[t] or compra:
                    ocupado = True; hay = sum(an.values()); m = (hay if e > 2.5 else min(por_volver, hay)) / (3 - mes_vuelta)
                    if m >= 1001: a_bolsa(m, t); por_volver = max(0.0, por_volver - m); diario.append((sem[t], "vuelta"))
                    mes_vuelta += 1
                    if mes_vuelta == 3: vendidas, por_volver, mes_vuelta = 0, 0.0, 0; sentido, base, dados, debe = ("sube", 0.0, 6, 0.0) if e > 2.5 else (None, 0.0, 0, 0.0)
            if not aviso and not vendidas and not ocupado:             # paso del mes por el ECY
                if sentido and dados == 6 and not (e > 2.5 if sentido == "sube" else e < 1.5): sentido = None
                d = "sube" if e > 2.5 else "baja" if e < 1.5 and not compra else None
                if d:
                    hay = sum(an.values()) if d == "sube" else sp + ac
                    if sentido != d: sentido, base, dados, debe = d, hay, 0, 0.0
                    dados = min(6, dados + 1); base = hay if base < 1 else base; debe += base / 6; m = hay if dados == 6 else min(debe, hay)
                    if m >= 1001: debe = 0.0; (a_bolsa(m, t) if d == "sube" else a_anti(m)); diario.append((sem[t], "1/6 a la indexación" if d == "sube" else "1/6 a ANTIFRÁGIL"))
        serie.append((sp + ac + sum(an.values())) / 10000 - 1)
    return np.array(serie), diario
peor = 0.0
for t in M.comp:
    h = min(M.N, t + 521); a, d = vida(t, h); b, mb = M.sigue(t); dif = np.abs((1 + a) / (1 + b) - 1).max(); peor = max(peor, dif)
    print(f"{sem[t]:%d-%m-%Y}", "este cálculo 1/3/5/10:", " ".join(f"{100*M.en(a, k):+.1f}" for k in (1, 3, 5, 10)), "| la simulación:", " ".join(f"{100*M.en(b, k):+.1f}" for k in (1, 3, 5, 10)), f"| diferencia máxima {100*dif:.4f} % | movimientos {len(d)} y {len(mb)}")
print("diferencia máxima de todas:", f"{100*peor:.4f} %")
a, d = vida(M.comp[0], M.comp[0] + 521); print("dinero de 12-1998:", [f"{w:%m-%Y} {q}" for w, q in d])
for k in range(0, 521, 52): print(f"   {sem[M.comp[0]+k]:%d-%m-%Y}: con reglas {100*a[k]:+.0f} %, sin vender {100*M.quieto(M.comp[0])[k]:+.0f} %")
