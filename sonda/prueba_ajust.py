import sys, random, datetime as dt
sys.path.insert(0,"sonda")
from op_ajust import *
V=[dt.date(1998,1,2)+dt.timedelta(days=7*k) for k in range(900)]
P=["index","tercio","gamma","ga","tendencia","neutral","oro"]
mal=n=0; tipos={}
for s in range(1500):
    R=random.Random(s); e=R.uniform(0,4); av=ba=False; p=0; E=[];Pu=[];A=[];Bj=[];r=[]
    pr=R.choice([.02,.06,.15])
    for t in V:
        e=min(6,max(-1,e+R.gauss(0,.15*R.choice([1,1,3]))))
        if R.random()<pr: ba=not ba
        if R.random()<pr: av=not av
        if R.random()<pr: p=R.choice([0,14,38,40,60])
        E.append(e);Pu.append(p);A.append(av and ba);Bj.append(ba);r.append({k:R.gauss(.001,.025) for k in P})
    for vol in("tercios","sextos"):
        cap=R.choice([1e4,3e4,1e5]);ix=R.choice([0,.4,.85]);f=R.randrange(4)
        kw=dict(volver=vol,piso=R.choice([0,.08]),piso_g=R.choice([0,.04]),adelanto=R.random()<.5,puntos_vuelven=R.random()<.6); a=ajustado(V,E,Pu,A,Bj,r,cap,ix,f,**kw); b=ajustado_b(V,E,Pu,A,Bj,r,cap,ix,f,**kw)
        n+=1
        d=[i for i,(x,y) in enumerate(zip(a["serie"],b)) if abs(x-y)>1e-6*x]
        if d: mal+=1; (print(s,vol,V[d[0]],a["serie"][d[0]],b[d[0]]) if mal<6 else 0)
        for i,h in enumerate(a["hechos"]):
            for q,m in h: tipos[q]=tipos.get(q,0)+1
            q={x for x,_ in h}
            assert not({"venta","sexto a ANTIFRÁGIL"}&q and Pu[i]>=40)
            assert not({"vuelta","sexto a la indexación"}&q and (E[i]<1.5 or (A[i] and Pu[i]<40)))
            assert all(m>=1000 for _,m in h)
print(n,"historias, distintas",mal,tipos)
