"""¿EL SIMULADOR DE LA PÁGINA HACE LO QUE DICEN LAS INSTRUCCIONES? Sin consultas. Uso: python pruebas/prueba_simulador.py [historias]   (necesita node)

1. Alguien que cada sábado rellena el simulador con lo que tiene, contesta con lo que apuntó la vez anterior («Para la próxima vez») y hace lo que sale,
   tiene que acabar cada semana con la misma cartera que la simulación de referencia (simulacion.py): con las señales de 1998 a 2026 y con historias inventadas,
   con mucho y con poco dinero (cuando no se llega al mínimo de 1.001 € y no se vende, el simulador tiene que separarse de las órdenes generales de la web).
2. Unas cuantas situaciones, contadas una a una (CASOS): lo que la simulación de referencia no hace, como el Tercio que sobra al empezar.
3. Las pruebas sirven: con errores metidos a propósito en las cuentas, tienen que fallar.
Cómo se ve, que no guarda ni envía nada y el PDF se prueban en paginas.py.
"""
import datetime as dt
import json
import os
import random
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]
import prueba_ordenes as P  # noqa
import reglas  # noqa
import simulacion as Z  # noqa
import simulador  # noqa

# El que lo usa: contesta con sus notas. Reglas de la ayuda: si dio los seis pasos y la bolsa salió de ese tramo, empieza de cero; lo ya hecho este mes, no se repite.
USUARIO = r"""
var fs=require('fs'),D=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),sal=[];
function respuestas(N,M){
 var ve=M.venta,ga=M.gamma,m=M.mes,r={inicio:'no',mes:!m.previsto&&m.fecha===M.v?'no':'si',adelantada:N.adelantada||'no'};
 if(ve.fase==='vendida'){if(ve.primera===M.v)N.venta='nada';r.venta=N.venta;r.venta_fecha=N.venta_fecha;}
 if(ve.fase==='recompra'&&ve.tramos[0]===M.v){N.recompra=N.venta==='una'||N.venta==='dos'?'0':'no';}
 r.recompra=N.recompra;
 if(ga.fase==='mitad'&&ga.primera===M.v)N.gamma=['mitad','toda','antesmin'].indexOf(N.gamma)>=0?'antes':'nada';
 r.gamma=N.gamma||'nomin';r.debe=['mitad','toda','antesmin'].indexOf(N.gamma)>=0?'si':'no';
 if(m.previsto||m.fecha===M.v){
  var p=N.paso,d=m.ecy>2.5?'sube':'baja';
  if(p&&p.van===6&&!(p.dir==='sube'?m.ecy>2.5:m.ecy<1.5)){p=null;if(!m.previsto)N.paso=null;}
  if(p&&p.dir===d){r.paso_van=String(p.van);r.paso_base=p.base;r.paso_pas=p.pas;}else r.paso_van='0';
  if(N.rec){r.rec_van=String(N.rec.van);r.rec_base=N.rec.base;r.rec_pas=N.rec.pas;}else r.rec_van='0';}
 return r;}
D.forEach(function(h){
 var x=Object.assign({},h.x0),N={},mal=[],movs=0,preg={};
 for(var t=0;t<h.M.length&&mal.length<3;t++){
  if(t)SIM.TODO.forEach(function(k){x[k]*=1+h.r[t][k];});
  var M=h.M[t],R=SIM.calcula(M,{x:x,r:respuestas(N,M),coste:0.001});
  if(!R.ahora){mal.push(M.v+': no contesta: '+JSON.stringify(R));break;}
  R.preguntas.forEach(function(q){preg[q.id]=1;if(q.falta)mal.push(M.v+': pregunta sin respuesta '+q.id);if(q.ops&&!q.ops.some(function(o){return o[0]===respuestas(N,M)[q.id];}))mal.push(M.v+': la respuesta no está entre las opciones de '+q.id);});
  x=Object.assign({},R.ahora);movs+=R.movs.filter(function(z){return z.cuando==='ahora';}).length;
  var q=R.notas.quita_baja;delete R.notas.quita_baja;if(q&&N.paso&&N.paso.dir==='baja')N.paso=null;
  Object.assign(N,R.notas);
  if(h.centimos)['paso','rec'].forEach(function(k){if(N[k])['base','pas'].forEach(function(z){N[k][z]=SIM.lee(SIM.cent(N[k][z]));});});        // como quien copia los números del PDF
  var tot=0,dif=0;SIM.TODO.forEach(function(k,i){tot+=h.ref[t][i];dif=Math.max(dif,Math.abs(x[k]-h.ref[t][i]));});
  if(dif>1e-6*tot+(h.centimos?1:0)){mal.push(M.v+' ('+h.nombre+'): por las INSTRUCCIONES '+JSON.stringify(h.hechos[t])+', por el simulador '+JSON.stringify(R.movs.map(function(z){return [z.que,Math.round(z.imp)];}))+' | '+JSON.stringify(R.avisos));
   SIM.TODO.forEach(function(k,i){x[k]=h.ref[t][i];});}}
 sal.push({nombre:h.nombre,movs:movs,mal:mal,preg:Object.keys(preg)});});
console.log(JSON.stringify(sal));
"""


# Situaciones contadas una a una: (qué es, [(viernes, ecy, puntos, aviso)], día en que se mira, lo que tiene, lo que contesta, [(qué movimiento, euros)], lo que avisa)
_MES, _B4 = {"mes": "no"}, dict(ga=5000, tendencia=5000, neutral=5000, oro=5000)
MUY, CARA = [("2027-02-05", 1.0, 0, False)], [("2027-02-05", 2.0, 0, False)]
AVISO = [("2027-02-05", 2.0, 0, False), ("2027-02-12", 2.0, 0, True)]
CASOS = [
    ("el Tercio que sobra al empezar completa Gamma Global y después va en sextos", MUY, "2027-02-06", dict(tercio=40000, **_B4), {**_MES, "inicio": "si", "ini_van": "0"},
     [("Pasa 3.000 € de Tercio a Gamma Global", 3000), ("Pasa 4.667 € de Tercio a ANTIFRÁGIL", 28000 / 6)], ""),
    ("Tercio, cuarto mes", MUY, "2027-02-06", dict(tercio=22000, gamma=3000, ga=9000, tendencia=9000, neutral=9000, oro=9000), {**_MES, "inicio": "si", "ini_van": "3", "ini_base": 28000, "ini_pas": 14000},
     [("Pasa 4.667 € de Tercio a ANTIFRÁGIL", 28000 / 6)], ""),
    ("Tercio, sexto mes: todo lo que pase del 15 %", MUY, "2027-02-06", dict(tercio=11500, gamma=3000, ga=11500, tendencia=11500, neutral=11500, oro=11000), {**_MES, "inicio": "si", "ini_van": "5", "ini_base": 28000, "ini_pas": 23333},
     [("Pasa todo el Tercio que sobra, 2.500 €, a ANTIFRÁGIL", 2500)], ""),
    ("tope de Tercio", CARA, "2027-02-06", dict(tercio=20000, gamma=5000, index=55000, **_B4), {**_MES, "inicio": "no"}, [("Vende 5.000 € de Tercio y pásalos a ANTIFRÁGIL", 5000)], ""),
    ("tope de Tercio con bolsa barata", [("2027-02-05", 3.0, 0, False)], "2027-02-06", dict(tercio=20000, gamma=5000, index=75000), {**_MES, "inicio": "no"}, [("Vende 5.000 € de Tercio y pásalos a la indexación", 5000)], ""),
    ("Tercio por debajo del tope", CARA, "2027-02-06", dict(tercio=19900, gamma=5000, index=55100, **_B4), {**_MES, "inicio": "no"}, [], ""),
    ("Tercio por debajo del 15 %: ni se vende ni se completa", CARA, "2027-02-06", dict(tercio=4000, gamma=5000, index=71000, **_B4), _MES, [], ""),
    ("con aviso se vende la indexación y no Tercio", AVISO, "2027-02-13", dict(tercio=15000, gamma=5000, index=60000, **_B4), {"venta": "nada", "mes": "si"}, [("Vende la mitad de la indexación", 30000)], ""),
    ("el ejemplo del punto 6 de las INSTRUCCIONES", AVISO, "2027-02-13", dict(index=4000, oro=3100, ga=1800, tendencia=2500, neutral=2600), {"venta": "nada", "mes": "si"},
     [("Vende la mitad de la indexación", 2000, dict(ga=1200, tendencia=500, neutral=300))], ""),
    ("aviso sin indexación", AVISO, "2027-02-13", _B4, {"venta": "nada", "mes": "si"}, [], "no tienes indexación que vender"),
    ("aviso, y la mitad no llega a 1.001 €", AVISO, "2027-02-13", dict(index=2001, **_B4), {"venta": "nada", "mes": "si"}, [], "no llega a 1.001 €"),
    ("aviso, y la mitad llega justo", AVISO, "2027-02-13", dict(index=2002, **_B4), {"venta": "nada", "mes": "si"}, [("Vende la mitad", 1001)], ""),
    ("primera mitad vendida, y no han pasado cuatro semanas", [*AVISO, ("2027-02-19", 2.0, 0, True)], "2027-02-20", dict(index=9000, **_B4), {"venta": "una", "venta_fecha": "2027-02-12", "mes": "si"}, [], "se mira el 12-03-2027"),
    ("a las cuatro semanas ya no hay aviso", [*AVISO, ("2027-03-12", 2.0, 0, False)], "2027-03-13", dict(index=9000, **_B4), {"venta": "una", "mes": "si"}, [], "La otra mitad no se vende"),
    ("a las cuatro semanas sigue", [*AVISO, ("2027-03-12", 2.0, 0, True)], "2027-03-13", dict(index=9000, **_B4), {"venta": "una", "venta_fecha": "2027-02-12", "mes": "si"}, [("Vende la otra mitad", 9000)], ""),
    ("un sexto pequeño espera", MUY, "2027-02-06", dict(index=4800), {**_MES, "paso_van": "0"}, [], "800 € no llega a 1.001 €"),
    ("y al mes siguiente se suma", MUY, "2027-02-06", dict(index=4800), {**_MES, "paso_van": "1", "paso_base": 4800, "paso_pas": 0}, [("Pasa 1.600 € de la indexación", 1600)], ""),
    ("lo de este mes ya está hecho", MUY, "2027-02-20", dict(index=30000), {"mes": "si"}, [], "ya está hecho"),
    ("se hace tarde, con todo igual", [*MUY, ("2027-02-19", 1.1, 0, False)], "2027-02-20", dict(index=30000), {**_MES, "paso_van": "0"}, [("Pasa 5.000 € de la indexación", 5000)], ""),
    ("se hace tarde y el ECY ha cambiado de tramo", [*MUY, ("2027-02-19", 1.6, 0, False)], "2027-02-20", dict(index=30000), _MES, [], "ya no se hace"),
    ("antes del primer viernes sale lo que saldría", [("2027-02-26", 1.0, 0, False)], "2027-03-02", dict(index=30000), {"paso_van": "0"},
     [("Aportación de 1.000 €, a Global Allocation", 1000, None, "2027-03-05"), ("Pasa 5.000 € de la indexación", 5000, None, "2027-03-05")], ""),
    ("se hace tarde y ahora hay señal de compra", [*MUY, ("2027-02-19", 1.0, 45, False)], "2027-02-20", dict(index=30000), _MES, [], "hay señal de compra"),
    ("un chollazo que ya pasó no se hace tarde", [("2027-02-05", 2.0, 0, False), ("2027-02-12", 2.6, 50, False), ("2027-02-19", 2.4, 50, False)], "2027-02-20", dict(gamma=5000, tercio=10000, ga=85000),
     {"gamma": "nada", "mes": "si", "inicio": "no"}, [], "ya ha pasado"),
    ("chollazo", [("2027-02-05", 2.0, 0, False), ("2027-02-12", 2.6, 50, False)], "2027-02-13", dict(gamma=5000, tercio=10000, ga=21250, tendencia=21250, neutral=21250, oro=21250), {"gamma": "nada", "mes": "si", "inicio": "no"},
     [("Pasa la mitad de Gamma Global a la indexación", 2500)], ""),
]


def casos(motor):
    mal, lote = [], []
    for que, sem, hoy, x, r, movs, avisa in CASOS:
        est, ent = reglas.libreta_nueva()["estado"], []
        for v, e, p, a in sem:
            est = reglas.avanzar(est, v, a, p >= 40, p, e, p)
            ent.append([v, a, p >= 40, p, e, p])
        M = simulador.datos(hoy, v, e, p, p, p >= 40, a, "caro", est, ent, P.web(reglas, est, dt.date.fromisoformat(v), e, p, p, p >= 40, a, dias=(dt.date.fromisoformat(hoy) - dt.date.fromisoformat(v)).days))
        lote.append({"M": M, "U": {"x": x, "r": r}})
    lote.append({"M": simulador.datos("2027-02-06", "2027-02-05", None, 0, 0, False, False, "caro", est, ent, [("Paso de cada mes", reglas.FALTA, "Falta el ECY de Shiller.")]), "U": {"x": x, "r": {}}})
    sal = node(motor, "var D=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));console.log(JSON.stringify({c:D.map(function(d){return SIM.calcula(d.M,d.U);}),"
                      "l:['','12.345,67','12345,6','12345.67','12.345','1.000.000 €','1,5','12.34.5','-5','abc','1.23.456','1,234.50'].map(SIM.lee)}));", lote)
    for (que, _, _, x, r, movs, avisa), R in zip(CASOS, sal["c"]):
        if "movs" not in R:
            mal.append(f"caso «{que}»: pregunta {[q['t'] for q in R['preguntas'] if q.get('falta')]}")
            continue
        hay = [(m["que"], m["imp"], dict(m["a"]), m["cuando"]) for m in R["movs"]]
        bien = len(hay) == len(movs) and all(h[0].startswith(w[0]) and abs(h[1] - w[1]) < 0.01 and h[3] == (w[3] if len(w) > 3 else "ahora")
                                             and (len(w) < 3 or not w[2] or h[2] == w[2]) for h, w in zip(hay, movs)) and avisa in " | ".join(R["avisos"])
        antes, despues = sum(R["antes"].values()), sum(R["x"].values())
        bien = bien and abs(despues - antes - sum(m[1] for m in hay if "portación" in m[0])) < 0.01                     # no aparece ni desaparece dinero
        if any(len(w) > 3 for w in movs):
            bien = bien and R["ahora"] == R["antes"] and not R["notas"]                                              # lo que aún no ha llegado no cuenta como hecho
        if not bien:
            mal.append(f"caso «{que}»: {hay} {R['avisos']}")
    if "movs" in sal["c"][-1] or not sal["c"][-1].get("falta"):
        mal.append("sin el ECY da órdenes")
    if sal["l"] != [0, 12345.67, 12345.6, 12345.67, 12345, 1000000, 1.5] + [None] * 5:
        mal.append(f"no lee bien las cantidades: {sal['l']}")
    return mal


# Errores metidos a propósito en las cuentas: (qué, texto, texto cambiado). Todos tienen que ser detectados
AVERIAS = [
    ("vende sin mirar el mínimo", "if(M.vende&&mitad>=M.min){vendio=true", "if(M.vende&&mitad>0){vendio=true"),
    ("vende sin aviso", "if(M.vende&&mitad>=M.min){vendio=true", "if(mitad>=M.min){vendio=true"),
    ("segunda mitad sin aviso", "if(h[1]&&M.vende&&x.index>=M.min)", "if(x.index>=M.min)"),
    ("quien no vendió recompra", "if(a==='no')vendio=false;", "if(a==='nadie')vendio=false;"),
    ("a quien no vendió no le cuenta el ECY", "var cuenta=vendio?m.cuenta:!m.aviso", "var cuenta=m.cuenta"),
    ("recompra un tercio de lo que queda", "mitad=anti()*deb/(3-k);k=hechos;", "mitad=anti()*deb/3;k=hechos;"),
    ("no completa Gamma Global", "if(debe){var g=", "if(false){var g="),
    ("Gamma Global nunca está completa", "<1){debe=false;notas.gamma='ok';}", "<1){debe=false;}"),
    ("chollazo sin mínimo", "if(mitad>=M.min){mov('Pasa la mitad de Gamma", "if(mitad>0){mov('Pasa la mitad de Gamma"),
    ("un sexto de lo que queda", "Math.min(base*k/M.partes-pas,hay)", "Math.min(hay/M.partes,hay)"),
    ("el sexto mes no lo pasa todo", "var imp=k===M.partes?hay:", "var imp="),
    ("con señal de compra vende indexación", "else if(cuenta&&muycara&&!m.compra){", "else if(cuenta&&muycara){"),
    ("nunca adelanta", "else if(ent&&m.compra&&!hecha)", "else if(false)"),
    ("adelanta dos veces", "&&!toca&&raro&&(ap==='adelanto'||!M.adelantada)", "&&!toca&&raro&&false"),
    ("aportación al bloque que más pesa", "return c(q)<c(p)?q:p;", "return c(q)>c(p)?q:p;"),
    ("recupera Gamma con el ECY alto", "&&m.ecy<M.g&&!m.compra", "&&!m.compra"),
    ("tope de Tercio al revés", "if(ent)x.index+=sob*(1-C);else entra", "if(!ent)x.index+=sob*(1-C);else entra"),
    ("reparto a partes iguales", "sort(function(a,b){return c(a)-c(b);})", "sort(function(a,b){return c(b)-c(a);})"),
    ("se hace tarde aunque todo haya cambiado", "sigue=igual&&!M.vende&&!(muycara&&M.compra);", "sigue=true;"),
    ("un chollazo ya pasado se hace tarde", "if(ga.primera!==M.v&&!(M.ecy>M.barata&&M.compra))", "if(false)"),
    ("lo que aún no ha llegado cuenta como hecho", "notas:prev?nya:notas", "notas:notas"),
    ("sigue sin datos", "if(M.falta.length)return {falta:M.falta,preguntas:[]};", ""),
]


def averias():
    libres = []
    for que, a, b in AVERIAS:
        if simulador.MOTOR.count(a) != 1:
            libres.append(f"{que} (el texto de la avería ya no está: hay que ponerla al día)")
            continue
        m = simulador.MOTOR.replace(a, b)
        try:
            mal = casos(m) or [x for h in contra_referencia(m, 14, corto=True) for x in h["mal"]]
        except Exception as ex:  # noqa
            mal = [str(ex)]
        if not mal:
            libres.append(que)
    return len(AVERIAS), libres


def node(motor, resto, datos):
    with tempfile.TemporaryDirectory() as d:
        js, dj = os.path.join(d, "s.js"), os.path.join(d, "d.json")
        open(js, "w", encoding="utf-8").write(motor + "\n" + resto)
        json.dump(datos, open(dj, "w", encoding="utf-8"))
        r = subprocess.run(["node", js, dj], capture_output=True, text=True, timeout=900)
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])
    return json.loads(r.stdout)


def semanas(v, e, p, a, hasta=None):
    """Lo que sabría el simulador cada sábado."""
    est, ent, M = reglas.libreta_nueva()["estado"], [], []
    for t in range(hasta or len(v)):
        compra = p[t] >= 40
        est = reglas.avanzar(est, v[t], a[t], compra, p[t], e[t], p[t])
        ent.append([P.fecha(v[t]), a[t], compra, p[t], e[t], p[t]])
        M.append(simulador.datos(v[t] + dt.timedelta(days=1), v[t], e[t], p[t], p[t], compra, a[t], "caro", est, ent[-80:], []))
    return M


class Cartera(Z.Cartera):
    """Cuando dos bloques de ANTIFRÁGIL pesan lo mismo salvo restos de millonésimas (vacíos, por ejemplo), las INSTRUCCIONES no dicen cuál va antes: el orden de siempre."""
    def _iguala(self):
        for b in Z.BLOQUES:
            self.x[b] = 0.0 if self.x[b] < 0.01 else round(self.x[b], 4)

    def entra_en_anti(self, dinero):
        self._iguala()
        super().entra_en_anti(dinero)

    def sale_de_anti(self, dinero):
        self._iguala()
        return super().sale_de_anti(dinero)

    def al_bloque_menor(self, dinero):
        self._iguala()
        super().al_bloque_menor(dinero)


def historias(cuantas, corto=False):
    Z.Cartera = Cartera           # simular() la usa
    v, e, p, a = P.reales()
    lote = [(f"desde {ini}", v[i:], e[i:], p[i:], a[i:], ini, 1.0) for ini in ((1998, 2003, 2009, 2015) if not corto else ()) for i in [next(k for k, x in enumerate(v) if x.year >= ini and x.day <= 7)]]
    for s in range(cuantas):
        R = random.Random(s)
        lote.append((f"inventada {s}", *P.historia(R, 520), s, R.choice([1.0, 1.0, 1.6])))
    for nom, v, e, p, a, s, viva in lote:
        r, M = P.rentas(len(v), s, viva), semanas(v, e, p, a)
        for cap in ((1e6, 1e5, 3e4, 1e4) if not corto else (1e5, 1e4)):
            ref, hechos = [], []

            def dentro(t, c, h):
                ref.append([c.x[k] for k in ("index", "tercio", "gamma", *Z.BLOQUES)])
                hechos.append([(q, round(m)) for q, m in h])
            c = Z.Cartera(cap)
            x0 = dict(c.x)
            Z.simular(v, e, p, a, r, cap, 0.0, dentro)
            yield {"nombre": f"{nom}, {cap:.0f} €", "x0": x0, "M": M, "r": r, "ref": ref, "hechos": hechos, "centimos": cap == 3e4}


def _cache(cuantas, guardado={}):
    if cuantas not in guardado:
        guardado[cuantas] = list(historias(cuantas, True))
    return guardado[cuantas]


def contra_referencia(motor, cuantas, trozo=8, corto=False):
    todo, lote = [], []
    for h in _cache(cuantas) if corto else historias(cuantas):
        lote.append(h)
        if len(lote) == trozo:
            todo += node(motor, USUARIO, lote)
            lote = []
    return todo + (node(motor, USUARIO, lote) if lote else [])


if __name__ == "__main__":
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    s = contra_referencia(simulador.MOTOR, N)
    mal = [x for h in s for x in h["mal"]] + casos(simulador.MOTOR)
    usadas = {q for h in s for q in h["preg"]}
    mal += [f"la pregunta «{q}» no se ha probado" for q in {"venta", "venta_fecha", "recompra", "gamma", "debe", "mes", "adelantada", "paso_van", "paso_base", "paso_pas", "rec_van", "rec_base", "rec_pas", "inicio"} - usadas]
    print(f"Simulador: {sum(h['movs'] for h in s)} movimientos en {len(s)} historias y {len(CASOS)} casos; fallos: {len(mal)}")
    for x in mal[:12]:
        print("  ·", x[:900])
    n, libres = averias()
    print(f"Averías metidas a propósito: {n}; sin detectar: {len(libres)}")
    for x in libres:
        print("  ·", x)
    sys.exit(1 if mal or libres else 0)
