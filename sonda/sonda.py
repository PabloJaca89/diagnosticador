# Sonda (13-12-2026): campos de TreasuryDirect (término original, fecha de subasta) en emisiones nuevas y reaperturas.
import requests, json
UA = {"User-Agent": "Mozilla/5.0"}
for plazo, tipo in (("9-Year 11-Month", "Note"), ("10-Year", "Note"), ("1-Year 11-Month", "Note")):
    d = requests.get("https://www.treasurydirect.gov/TA_WS/securities/search", params={"securityType": tipo, "securityTerm": plazo, "format": "json"}, headers=UA, timeout=60).json()
    x = d[0]
    print(plazo, len(d), {k: x.get(k) for k in ("cusip", "auctionDate", "issueDate", "securityTerm", "originalSecurityTerm", "reopening", "bidToCoverRatio", "highYield", "competitiveAuctionCloseDate")}, flush=True)
    print("  orden: primero", d[0].get("auctionDate"), "último", d[-1].get("auctionDate"), flush=True)
d = requests.get("https://www.treasurydirect.gov/TA_WS/securities/auctioned", params={"format": "json", "days": 45}, headers=UA, timeout=60).json()
print("auctioned 45 días:", [(x.get("auctionDate"), x.get("securityType"), x.get("securityTerm"), x.get("originalSecurityTerm"), x.get("bidToCoverRatio")) for x in d if x.get("securityType") in ("Note", "Bond")], flush=True)
print("claves:", sorted(d[0].keys())[:80], flush=True)
