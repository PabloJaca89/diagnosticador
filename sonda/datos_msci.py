"""Descarga de MSCI World con dividendos netos en dólares (990100 NETR USD), diario y mensual, para la comprobación con MSCI World."""
import requests, pandas as pd
for frec in ("DAILY", "END_OF_MONTH", "MONTHLY"):
    try:
        url = ("https://app2.msci.com/products/service/index/indexmaster/getLevelDataForGraph?currency_symbol=USD&index_variant=NETR"
               f"&start_date=19970101&end_date={pd.Timestamp.today():%Y%m%d}&data_frequency={frec}&index_codes=990100")
        r = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"}); print(frec, r.status_code, r.text[:200])
        lv = r.json()["indexes"]["INDEX_LEVELS"]
        s = pd.Series({pd.to_datetime(str(x["calc_date"]), format="%Y%m%d"): float(x["level_eod"]) for x in lv}).sort_index()
        s.to_csv(f"sonda/cartera/msci_world_{frec.lower()}.csv"); print(frec, s.index[0], s.index[-1], len(s))
    except Exception as e:
        print(frec, "FALLO", e)
