# Petición de Pablo (10-12-2026): estrategia final con ANTIFRÁGIL (25 % GA, 25 % DBMFE, 12,5 % GEAR, 12,5 % AQR, 25 % letras), año a año y movimientos.
import os, json, runpy, sys
os.environ["RECORTE"]="0.5"
sys.argv=["x"]
src=open("sonda/retro_cartera6.py").read()
cut=src.index("OUT = {\"recorte\"")
ns={}
exec(compile(src[:cut],"r6","exec"),ns)
sim,medir,f,M=ns["sim"],ns["medir"],ns["f"],ns["M"]
DEST_PABLO = {"sin GA": {"A": 0.5, "D": 0.5}, "sinGA": {"A": 0.5, "D": 0.5}, "GA como letras": {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3}, "GAletras": {"A": 1 / 3, "D": 1 / 3, "L": 1 / 3}}  # Pablo, 10-12-2026, noche: lo vendido 1/3 DBMFE, 1/3 GA, 1/3 market neutral
import pandas as pd, numpy as np
t_ini=37.74/78.1
out={}
# Pablo, 10-12-2026, noche: ANTIFRÁGIL = 1/3 Global Allocation, 1/3 DBMFE, 1/3 market neutral (sin letras); GA sin datos: a medias entre DBMFE y market neutral, o como letras (prudente)
for nv,pe in (("sinGA",{"A":0.5,"D":0.5}),("GAletras",{"A":1/3,"D":1/3,"L":1/3})):
    ini={"T":t_ini,**{k:(1-t_ini)*p for k,p in pe.items()}}
    ev=[];reg=[];s,fl=sim(True,10000,registro=reg,ev=ev,minimo=1001, destino_venta=DEST_PABLO[nv],peso=pe,inicial=ini)
    res,ix,v=medir(s,fl)
    B=pd.DataFrame(reg).set_index("fecha");tot=B.sum(axis=1)
    ap=f["aporte_formula"].cumsum()+10000
    an=[]
    for y in range(1998,2027):
        m=ix[ix.index.year==y]; i0=float(ix[ix.index.year==y-1].iloc[-1]) if y>1998 else 1.0
        dd=float((m/np.maximum.accumulate(np.r_[i0,m.values])[1:]-1).min())
        fin=B[B.index.year==y].iloc[-1];t=fin.sum()
        lim=M[-1] if y==2026 else pd.Timestamp(f"{y}-12-31")
        an.append({"año":y,"rentab":round(100*(float(m.iloc[-1])/i0-1),1),"caida":round(100*dd,1),"valor":round(float(v[v.index.year==y].iloc[-1])),
          "aportado":round(float(ap[ap.index<=lim].iloc[-1])),"SP":round(100*fin["SP"]/t,1),"T":round(100*fin["T"]/t,1),
          "anti":round(100*(fin["A"]+fin["D"]+fin["L"])/t,1),"A":round(100*fin["A"]/t,1),"D":round(100*fin["D"]/t,1),"L":round(100*fin["L"]/t,1),
          "ecy":round(float(f["ecy"][f.index.year==y].iloc[-1]),2)})
    mov=[{"fecha":str(w.date()),"mov":txt,"importe":round(x),"aportado":round(float(ap[w])),"valor":round(float(tot[w])),"ecy":round(float(f.at[w,"ecy"]),2),
          "punt":round(float(f.at[w,"compra"])),"aviso":bool(f.at[w,"aviso_venta"])} for w,txt,x in ev]
    out[nv]={"resumen":res,"anios":an,"mov":mov}
json.dump(out,open("sonda/cartera/resultado7_recorte0.5.json","w"),ensure_ascii=False,indent=1)
for k in out: print(k,out[k]["resumen"]["valor_final"],out[k]["resumen"]["TIR_%"],out[k]["resumen"]["rentab_anual_%"],out[k]["resumen"]["peor_caida_%"],len(out[k]["mov"]))
