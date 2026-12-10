"""Petición de Pablo (10-12-2026): Tercio no recibe aportaciones (no se amplía nunca); solo se vende con el aviso de venta.
(a) Reglas progresivas con lo que espera repartido entre AQR, GEAR y DBMFE (18,5 / 8,6; Global Allocation sin datos).
(b) Una posición fija en Tercio (equivalente) de 10.000 € en 1998: mantenerla siempre frente a venderla con el aviso
    (mitad y mitad a las 4 semanas si sigue; lo vendido 50 % DBMFE y 50 % letras; en la recompra, al S&P 500 en tercios)."""
import os, json, runpy
import pandas as pd
os.environ.setdefault("RECORTE", "0.5")
ns = runpy.run_path("sonda/retro_cartera3.py", run_name="x")
sim, medir, PESO, R, f, semw, PXW, COSTE, LET, mfin, M, twr, TRAMOS = (ns[k] for k in ("sim", "medir", "PESO", "R", "f", "semw", "PXW", "COSTE", "LET", "mfin", "M", "twr", "TRAMOS"))
PESO.clear(); PESO.update({"T": 0.0, "A": 18.5 / 27.1, "D": 8.6 / 27.1})
OUT = {"recorte": os.environ["RECORTE"], "a_reglas_sin_aportar_a_tercio": {
    "De golpe": medir(sim()),
    "Progresivo (6 meses, venta en mitades, recompra en tercios)": medir(sim(n_paso=6, venta_mitades=True, recompra_tercios=True))}}
# (b) Tercio como posición fija
def tercio_fijo(regla):
    t, sp, d, l, a_ = 10000.0, 0.0, 0.0, 0.0, 0.0; fuera = False; vp = None; rp = []; serie = []
    for i, w in enumerate(semw):
        if i > 0:
            t *= 1 + R["T"][w]; d *= 1 + R["D"][w]; l *= 1 + LET[w]; a_ *= 1 + R["A"][w]; sp *= PXW[w] / PXW[semw[i - 1]]
        if regla:
            verde = f.at[w, "compra"] >= 40; aviso = bool(f.at[w, "aviso_venta"]) and not verde
            def vende(fr):
                nonlocal t, d, l, sp, a_
                # Pablo, 10-12-2026, noche: lo vendido 1/3 DBMFE, 1/3 Global Allocation, 1/3 market neutral (Global Allocation sin datos: su tercio, a medias)
                x = (t + sp) * fr * (1 - COSTE); t -= t * fr; sp -= sp * fr; d += x / 2; a_ += x / 2
            def compra(fr):
                nonlocal d, l, sp, a_
                x = (d + l + a_) * fr; d -= d * fr; l -= l * fr; a_ -= a_ * fr; sp += x * (1 - COSTE)
            if aviso and not fuera and (t + sp) > 0:
                fuera = True; rp = []; vende(0.5); vp = w + pd.Timedelta(weeks=4)
            elif vp is not None and w >= vp:
                if aviso: vende(1.0)
                vp = None
            if fuera and not aviso and verde:
                fuera = False; vp = None; compra(1 / 3); rp = [(w + pd.Timedelta(weeks=4), 0.5), (w + pd.Timedelta(weeks=8), 1.0)]
            if rp and w >= rp[0][0] and not aviso:
                compra(rp[0][1]); rp.pop(0)
        serie.append(t + sp + d + l + a_)
    s = mfin(pd.Series(serie, index=semw)).reindex(M); r = s.pct_change().fillna(0); ix = (1 + r).cumprod()
    return {"valor_final": round(float(s.iloc[-1])), "anual_%": round(100 * (float(ix.iloc[-1]) ** (12 / (len(ix) - 1)) - 1), 2),
            "peor_caida_%": round(100 * float((ix / ix.cummax() - 1).min()), 1),
            "tramos_%": {k: round(100 * float(ix[b] / ix[a] - 1), 1) for k, (a, b) in list(TRAMOS.items())[:4]}}
OUT["b_tercio_10000_en_1998"] = {"Mantener siempre": tercio_fijo(False), "Vender con el aviso y recomprar S&P 500 (que sigue las mismas reglas)": tercio_fijo(True)}
json.dump(OUT, open(f"sonda/cartera/resultado4_recorte{os.environ['RECORTE']}.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(OUT, indent=1, ensure_ascii=False))
