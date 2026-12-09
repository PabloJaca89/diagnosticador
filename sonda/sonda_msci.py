"""Sonda: formato de la respuesta de MSCI (niveles diarios)."""
import requests, json
for url in ("https://app2.msci.com/products/service/index/indexmaster/getLevelDataForGraph?currency_symbol=USD&index_variant=NETR&start_date=19961231&end_date=20261204&data_frequency=DAILY&index_codes=990100",
            "https://app2.msci.com/products/service/index/indexmaster/getLevelDataForGraph?currency_symbol=USD&index_variant=NETR&start_date=19961231&end_date=20261204&data_frequency=END_OF_MONTH&index_codes=990100"):
    try:
        r = requests.get(url, timeout=60)
        print(r.status_code, r.headers.get("content-type"), len(r.text)); print(r.text[:800])
    except Exception as ex:
        print("error", ex)
