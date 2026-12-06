"""Sonda de fuentes nuevas (06-12-2026)."""
import io, json, re, traceback
import requests, pandas as pd
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
     "Accept": "*/*"}
R = {}


def prueba(nombre, fn):
    try:
        R[nombre] = fn()
    except Exception as e:  # noqa
        R[nombre] = "ERROR " + type(e).__name__ + ": " + str(e)[:300]
    print("=====", nombre, "\n", json.dumps(R[nombre], ensure_ascii=False, default=str)[:3000], flush=True)


def kalshi():
    out = {}
    for serie in ("KXFEDDECISION", "KXFED"):
        r = requests.get("https://api.elections.kalshi.com/trade-api/v2/events", headers=H, timeout=30,
                         params={"series_ticker": serie, "status": "open", "with_nested_markets": "true", "limit": 30})
        out[serie + "_status"] = r.status_code
        d = r.json()
        evs = []
        for ev in d.get("events", [])[:8]:
            evs.append({"t": ev.get("event_ticker"), "titulo": ev.get("title"), "sub": ev.get("sub_title"),
                        "m": [(m.get("ticker"), m.get("yes_sub_title"), m.get("last_price"), m.get("yes_bid"), m.get("yes_ask"),
                               m.get("volume"), m.get("close_time")) for m in ev.get("markets", [])][:12]})
        out[serie] = evs
    return out


def pdf_texto(url):
    from pypdf import PdfReader
    r = requests.get(url, headers=H, timeout=60)
    if r.status_code != 200:
        return {"status": r.status_code}
    t = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(r.content)).pages)
    fecha = re.findall(r"([A-Z]{3} \d{1,2}, \d{4}) Index Factsheet", t)
    nombre = re.findall(r"(MSCI [^\n|]{3,60}) \|", t)
    k = t.find("FUNDAMENTALS")
    return {"status": 200, "fecha": fecha[:1], "nombre": nombre[:1], "fund": t[k:k + 700] if k >= 0 else t[:300]}


def msci():
    urls = {
        "world_id": "https://www.msci.com/documents/10199/178e6643-6ae6-47b9-82be-e1fc565ededb",
        "europe_nombre": "https://www.msci.com/documents/10199/255599/msci-europe-index.pdf",
        "europe_nombre_net": "https://www.msci.com/documents/10199/255599/msci-europe-index-net.pdf",
        "europe_id_oct": "https://www.msci.com/documents/10199/db217f4c-cc8c-4e21-9fac-60eb6a47faf0",
        "europe_id_nov": "https://www.msci.com/documents/10199/f6179af3-b1d1-4df0-8ac9-215451f3ac0a",
        "em_nombre": "https://www.msci.com/documents/10199/255599/msci-emerging-markets-index.pdf",
        "em_nombre_net": "https://www.msci.com/documents/10199/255599/msci-emerging-markets-index-usd-net.pdf",
        "em_id": "https://www.msci.com/documents/10199/c0db0a48-01f2-4ba9-ad01-226fd5678111",
        "usa_id": "https://www.msci.com/documents/10199/67a768a1-71d0-4bd0-8d7e-f7b53e8d0d9f",
        "world_nombre": "https://www.msci.com/documents/10199/255599/msci-world-index.pdf",
        "usa_nombre": "https://www.msci.com/documents/10199/255599/msci-usa-index.pdf",
        "acwi_id": "https://www.msci.com/documents/10199/a71b65b5-d0ea-4b5c-a709-24b1213bc3c5",
    }
    out = {}
    for k, u in urls.items():
        try:
            out[k] = pdf_texto(u)
        except Exception as e:  # noqa
            out[k] = "ERROR " + str(e)[:150]
    return out


def eurostat():
    out = {}
    for geo in ("EA20", "EU27_2020"):
        r = requests.get("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/ei_bssi_m_r2", headers=H, timeout=60,
                         params={"geo": geo, "indic": "BS-ESI-I", "s_adj": "SA", "format": "JSON", "lang": "EN"})
        d = r.json()
        if "value" not in d:
            out[geo] = {"status": r.status_code, "resp": str(d)[:300]}
            continue
        tiempos = d["dimension"]["time"]["category"]["index"]
        inv = {v: k for k, v in tiempos.items()}
        vals = sorted((inv[int(i)], v) for i, v in d["value"].items())
        out[geo] = {"n": len(vals), "primero": vals[0], "ultimos": vals[-4:], "dims": list(d["dimension"].keys())}
    # otros indicadores del mismo conjunto
    r = requests.get("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/ei_bssi_m_r2", headers=H, timeout=60,
                     params={"geo": "EA20", "s_adj": "SA", "format": "JSON", "lang": "EN", "sinceTimePeriod": "2026-09"})
    d = r.json()
    out["indicadores"] = list(d.get("dimension", {}).get("indic", {}).get("category", {}).get("label", {}).items())[:30]
    return out


def finra():
    r = requests.get("https://www.finra.org/sites/default/files/2021-03/margin-statistics.xlsx", headers=H, timeout=60)
    out = {"status": r.status_code, "tipo": r.headers.get("content-type"), "bytes": len(r.content)}
    if r.status_code == 200:
        x = pd.read_excel(io.BytesIO(r.content), sheet_name=None)
        for hoja, df in x.items():
            out[hoja] = {"cols": [str(c) for c in df.columns][:8], "primeras": df.head(3).astype(str).values.tolist(),
                         "ultimas": df.tail(3).astype(str).values.tolist(), "n": len(df)}
    return out


def subastas_fiscal():
    r = requests.get("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query", headers=H, timeout=60,
                     params={"filter": "auction_date:gte:2026-10-15", "sort": "-auction_date", "page[size]": 30,
                             "fields": "auction_date,security_type,security_term,bid_to_cover_ratio,high_yield,indirect_bidder_accepted,direct_bidder_accepted,primary_dealer_accepted,total_accepted,offering_amt"})
    d = r.json()
    return {"status": r.status_code, "n": len(d.get("data", [])), "data": d.get("data", [])[:30]}


def subastas_td():
    r = requests.get("https://www.treasurydirect.gov/TA_WS/securities/auctioned", headers=H, timeout=60,
                     params={"format": "json", "days": 45})
    d = r.json()
    campos = ["auctionDate", "securityType", "securityTerm", "bidToCoverRatio", "highYield", "averageMedianYield",
              "indirectBidderAccepted", "directBidderAccepted", "primaryDealerAccepted", "totalAccepted", "offeringAmount"]
    sal = [{c: x.get(c) for c in campos} for x in d if x.get("securityType") in ("Note", "Bond")]
    return {"status": r.status_code, "n": len(d), "notas_bonos": sal[:15]}


def ecb():
    out = {}
    for k in ("FM/D.U2.EUR.4F.MM.EONIA.HSTA", "FM/D.U2.EUR.4F.KR.DFR.LEV", "FM/B.U2.EUR.4F.KR.DFR.LEV", "EST/B.EU000A2X2A25.WT"):
        r = requests.get("https://data-api.ecb.europa.eu/service/data/" + k, headers=H, timeout=60,
                         params={"format": "csvdata", "startPeriod": "1999-01"})
        if r.status_code != 200:
            out[k] = r.status_code
            continue
        df = pd.read_csv(io.StringIO(r.text))
        out[k] = {"n": len(df), "primero": df[["TIME_PERIOD", "OBS_VALUE"]].iloc[0].tolist(),
                  "ultimo": df[["TIME_PERIOD", "OBS_VALUE"]].iloc[-1].tolist()}
    return out


for n, f in (("kalshi", kalshi), ("msci", msci), ("eurostat", eurostat), ("finra", finra), ("subastas_fiscal", subastas_fiscal),
             ("subastas_td", subastas_td), ("ecb", ecb)):
    prueba(n, f)
json.dump(R, open("sonda/r.json", "w"), ensure_ascii=False, indent=1, default=str)
