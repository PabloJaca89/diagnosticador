# Sonda (13-12-2026): prueba de las correcciones (subastas con reaperturas y comprobación; curvas de CNBC con un solo tipo de precio).
import sys
sys.path.insert(0, "sonda")
import diagnosticador as dg, bloques
bloques.iniciar(vars(dg))
import requests
for pl in ("9-Year 8-Month", "1-Year 11-Month"):
    d = requests.get("https://www.treasurydirect.gov/TA_WS/securities/search", params={"securityType": "Note", "securityTerm": pl, "format": "json"}, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).json()
    print("CAMPOS", pl, {k: d[0].get(k) for k in ("type", "securityType", "inflationIndexSecurity", "floatingRate", "competitiveAuctionCloseDate", "highYield")}, flush=True)
df = bloques.subastas_tesoro()
for nom in ("2 años", "10 años", "30 años"):
    x = df[df.plazo == nom].tail(3)
    print(nom, [(str(f.date()), c, r, ra) for f, c, r, ra in zip(x.fecha, x.cobertura, x.rent, x.reapertura)], flush=True)
print("ERRORES", dg.ERRORES, "AVISOS", dg.AVISOS, flush=True)
c = dg.curvas_materias()
for k, v in c.items():
    rs = dg.resumen_curva(v["pts"])
    print(k, v["fecha"].date(), v["fuente"], rs and round(rs["dif"], 1), flush=True)
