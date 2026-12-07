"""Sonda 11: ¿hay historial gratuito de participaciones en circulación de los grandes ETF de bolsa (para estimar flujos)?"""
import importlib.util, io, json, sys
import pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
U = {
 "SPY_ssga": "https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/navhist-us-en-spy.xlsx",
 "IVV_ishares": "https://www.ishares.com/us/products/239726/ishares-core-sp-500-etf/1467271812596.ajax?fileType=xls&fileName=iShares-Core-SP-500-ETF_fund&dataType=fund",
 "ACWI_ishares": "https://www.ishares.com/us/products/239600/ishares-msci-acwi-etf/1467271812596.ajax?fileType=xls&fileName=iShares-MSCI-ACWI-ETF_fund&dataType=fund",
}
res = {}
for k, u in U.items():
    try:
        r = dg.get(u, timeout=(10, 90)); c = r.content
        info = {"bytes": len(c), "inicio": c[:200].decode("latin-1", "replace")}
        try:
            x = pd.read_excel(io.BytesIO(c), sheet_name=None, header=None)
            info["hojas"] = {h: {"filas": len(v), "muestra": [list(map(str, v.iloc[i, :8].tolist())) for i in list(range(min(6, len(v)))) + list(range(max(0, len(v) - 3), len(v)))]} for h, v in x.items()}
        except Exception as ex:
            info["lectura_excel"] = str(ex)[:150]
            if b"<ss:Workbook" in c[:3000] or b"Workbook" in c[:3000]:
                txt = c.decode("utf-8", "replace")
                i = txt.find("Historical"); info["xml_hist"] = txt[i:i + 1500] if i >= 0 else "sin hoja Historical"
                j = txt.rfind("<ss:Row"); info["xml_final"] = txt[j:j + 600]
        res[k] = info
    except Exception as ex:
        res[k] = f"error: {str(ex)[:150]}"
for sid in ["WRMFNS", "WRMFSL", "WIMFSL", "MMMFFAQ027S"]:
    try:
        s = dg.fred(sid); res[sid] = [str(s.index[0].date()), str(s.index[-1].date()), float(s.iloc[-1])]
    except Exception as ex:
        res[sid] = f"error {str(ex)[:80]}"
json.dump(res, open("sonda/retro11.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(res, indent=1, ensure_ascii=False)[:6000])
