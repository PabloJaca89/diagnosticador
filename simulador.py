"""EL SIMULADOR: el autor escribe en la página lo que tiene en ese momento y sale lo que le toca, en euros, con un PDF para guardar.

Todo pasa en su navegador: lo que escribe no se guarda, no se envía y no lo ve la web. La página solo lleva los datos de mercado y las órdenes que ya son
públicas (datos()). Las cuentas (MOTOR) siguen las INSTRUCCIONES y se comprueban semana a semana contra pruebas/simulacion.py (pruebas/prueba_simulador.py).
"""
import json

import pandas as pd

import reglas


def datos(hoy, viernes, ecy, punt, punt_max, suelo, aviso, dolar, est, toca, sobre):
    """Lo que el simulador necesita saber del mercado. est: el «estado» de la libreta, ya avanzado; suelo: ¿está completo?; toca: lo que da reglas.que_toca; sobre: ¿S&P 500 por encima de su media?"""
    hoy, v = pd.Timestamp(hoy).normalize(), f"{pd.Timestamp(viernes):%Y-%m-%d}"
    d = lambda x: f"{pd.Timestamp(x):%Y-%m-%d}"
    base = {"hoy": d(hoy), "v": v, "falta": [f"{a}: {c}" for a, b, c in toca if b == reglas.FALTA],
            "min": reglas.MINIMO, "aporte": reglas.APORTACION, "tercio": reglas.FIJO, "tope": reglas.TOPE_TERCIO, "partes": reglas.PARTES, "vuelta": reglas.VUELTA, "tramos": reglas.TRAMOS,
            "compra": reglas.COMPRA, "novender": reglas.NO_VENDER, "barata": reglas.ECY_BARATA, "muycara": reglas.ECY_MUY_CARA,
            "fondo": {"caro": reglas.FONDO_ACWI, "barato": reglas.FONDO_SP}.get(dolar)}
    if est is None or base["falta"]:
        return {**base, "falta": base["falta"] or ["No se han podido preparar las órdenes de hoy."]}
    m, pv = est["mes"], reglas.primer_viernes(hoy.year, hoy.month)
    hecho = bool(m) and (m["mes"] == f"{hoy:%Y-%m}" or v == m["viernes"])                                 # como en reglas.que_toca
    if not hecho:                                                                                         # antes del primer viernes: lo que saldría con los datos de hoy
        m = reglas.avanzar(est, max(pv, pd.Timestamp(viernes)), aviso, suelo, punt, ecy, punt_max, sobre)["mes"]
        m = m if m and m["mes"] == f"{hoy:%Y-%m}" else None
    return {**base, "ecy": ecy, "punt": punt, "suelo": bool(suelo), "vende": reglas.hay_venta(aviso, suelo, ecy) is True, "aviso": bool(aviso), "vuelve": bool(sobre), "dolar": dolar,
            "mes": m and {"previsto": not hecho, "fecha": m["viernes"], "ecy": m["ecy"], "vende": m["vende"], "suelo": bool(m["suelo"]), "fuerte": m["fuerte"], "punt": m["punt"], "vuelve": bool(m["sobre"]),
                          "aportacion": m["aportacion"], "van": m["van"], "previa": m["previa"]},
            "prox": d(reglas.proxima_revision(hoy)) if hecho else d(pv), "prox_apor": d(reglas.proxima_aportacion(hoy, despues=hecho))}


# Las cuentas. Sin nada de la página: así se pueden probar solas (node). calcula(M, U): M, lo que da datos(); U = {x: euros en cada sitio, r: respuestas,
# coste: solo para las pruebas}. Va preguntando lo que necesita: si falta una respuesta, devuelve las preguntas; si no, el resultado.
MOTOR = r"""
var SIM=(function(){
 var B=['ga','tendencia','neutral','oro'],TODO=['index','pias','tercio','gamma'].concat(B);
 var MES=['','primer mes','segundo mes','tercer mes'],NOM={index:'Indexación (fondos)',pias:'Indexación (PIAS)',tercio:'Tercio Capital',gamma:'Gamma Global',ga:'Global Allocation',tendencia:'DBMFE',neutral:'Market neutral (GEAR y AQR)',oro:'Oro'};
 function f(d){return d.slice(8,10)+'-'+d.slice(5,7)+'-'+d.slice(0,4);}
 function n(x){var s=String(Math.round(Math.abs(x))).replace(/\B(?=(\d{3})+(?!\d))/g,'.');return (Math.round(x)<0?'-':'')+s;}
 function eur(x){return n(x)+' €';}
 function cent(x){var c=Math.round(100*x),d=c%100;return n(Math.floor(c/100))+(d?','+(d<10?'0':'')+d:'')+' €';}      // lo que hay que volver a escribir, con céntimos
 function lee(t){t=String(t).replace(/[\s€\u00a0]/g,'');if(t==='')return 0;
  if(/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(t)||/^\d+(,\d{1,2})?$/.test(t))return parseFloat(t.replace(/\./g,'').replace(',','.'));
  if(/^\d+\.\d{1,2}$/.test(t))return parseFloat(t);return NaN;}
 function calcula(M,U){
  var x={},r=U.r||{},C=U.coste||0,P=[],movs=[],avisos=[],notas={},fase='ahora';
  TODO.forEach(function(k){x[k]=+U.x[k]||0;});
  var antes=Object.assign({},x);
  function Falta(){}
  function pide(q){P.push(q);if(r[q.id]===undefined||r[q.id]===''||r[q.id]===null)q.falta=true;return r[q.id];}
  function para(){if(P.some(function(q){return q.falta;}))throw new Falta();}
  function c(k){return x[k]<0.01?0:Math.round(1e4*x[k]);}                     // en empate (dos bloques vacíos), el orden de siempre
  function anti(){return B.reduce(function(a,b){return a+x[b];},0);}
  function total(){return TODO.reduce(function(a,b){return a+x[b];},0);}
  function mov(que,por,imp,hace){var a=Object.assign({},x);hace();var de=[],a_=[];
   TODO.forEach(function(k){var d=x[k]-a[k];if(d<-0.005)de.push([k,-d]);if(d>0.005)a_.push([k,d]);});movs.push({que:que,por:por,imp:imp,de:de,a:a_,cuando:fase});}
  // punto 6: reparto dentro de ANTIFRÁGIL
  function entra(d){var meta=(anti()+d)/4;B.slice().sort(function(a,b){return c(a)-c(b);}).forEach(function(b){var m=Math.min(Math.max(0,meta-x[b]),d);x[b]+=m;d-=m;});B.forEach(function(b){x[b]+=d/4;});}
  function sale(d){d=Math.min(d,anti());var meta=(anti()-d)/4,q=d;B.slice().sort(function(a,b){return c(b)-c(a);}).forEach(function(b){var m=Math.min(Math.max(0,x[b]-meta),q);x[b]-=m;q-=m;});
   var a=anti();if(q>1e-9&&a>0)B.forEach(function(b){x[b]-=x[b]*q/a;});return d;}
  function aIndex(que,por,m){mov(que,por,m,function(){x.index+=sale(m)*(1-C);});}
  function aAnti(que,por,m,p){mov(que,por,m,function(){if(p){x.index=0;x.pias=0;}else x.index-=m;entra(m*(1-C));});}      // p: con el PIAS, que sale entero y el último
  function sexto(nom,hay,que,fin){                                    // punto 2: un sexto de lo que había al empezar; el sexto mes, todo; por debajo del mínimo se acumula
   var van=+pide({id:nom+'_van',t:que.t,ay:que.ay,ops:que.ops});para();var base=hay,pas=0;
   if(van>0&&van<M.partes&&hay>=1){base=pide({id:nom+'_base',t:que.base,eur:1});pas=pide({id:nom+'_pas',t:que.pas,ay:que.ayp,eur:1});para();base=+base;pas=+pas;}
   return cuenta6(van,base,pas,hay,fin);}
  function cuenta6(van,base,pas,hay,fin){var k=Math.min(M.partes,van+1);if(base<1){base=hay;pas=base*(k-1)/M.partes;}
   var imp=k===M.partes?hay+(fin||0):Math.min(base*k/M.partes-pas,hay),va=imp>=M.min;
   return {van:k,imp:va?imp:0,junta:va?0:imp,nota:{van:k,base:base,pas:va?base*k/M.partes:pas}};}
  try{
   if(M.falta.length)return {falta:M.falta,preguntas:[]};
   // Antes del primer viernes es solo un adelanto de lo que saldría: no cuenta como hecho
   var ya=Object.assign({},x);
   delMes();
   var prev=fase!=='ahora';
   return {preguntas:P,movs:movs,avisos:avisos,notas:prev?{}:notas,antes:antes,ahora:prev?ya:Object.assign({},x),x:x,previsto:prev?fase:null};
  }catch(e){if(e instanceof Falta)return {preguntas:P};throw e;}

  function dec(z){return String(z).replace('.',',');}
  function delMes(){
   var m=M.mes,s,a;if(!m){avisos.push('Falta un dato para saber qué saldrá el próximo primer viernes de mes.');return;}
   if(m.previsto)fase=m.fecha;
   else{a=pide({id:'mes',t:'¿Has hecho ya lo de este mes (lo que salió con el cierre del '+f(m.fecha)+')?',ops:[['no','No'],['si','Sí']]});para();
    if(a==='si'){avisos.push('Lo de este mes ya está hecho.');return;}}
   var pr=m.previa,partes=0,hechas=0,vendido=0,volviendo=false,fuerte=false,parada=false,tarde=!m.previsto&&m.fecha<M.v,sabe=m.ecy!==null,barata=sabe&&m.ecy>M.barata,muycara=sabe&&m.ecy<M.muycara;
   // Se hace tarde: ¿la darían también las reglas con los datos de hoy?
   var tramo=barata?M.ecy>M.barata:muycara?M.ecy<M.muycara:M.ecy>=M.muycara&&M.ecy<=M.barata,sigue=!tarde||tramo&&!M.vende&&!(muycara&&M.suelo);
   if((pr.fase==='vendida'||pr.fase==='vuelta')&&!m.fuerte){       // con una compra fuerte da igual lo que quedara por volver
    partes=+pide({id:'venta',t:'Hubo aviso de venta el '+f(pr.primera)+'. ¿Qué vendiste de la indexación por ese aviso'+(m.previsto?'':', sin contar lo de este mes')+'?',
     ops:[['0','Nada: no tenía, no llegaba al mínimo o no lo hice'],['1','Una parte (la primera orden)'],['2','Las dos partes']]});para();
    if(partes)hechas=pr.hechas||0;
    if(partes&&!(m.vende&&hechas)&&!(muycara&&!m.vende)){vendido=+pide({id:'vendido',t:'¿Cuánto de lo que vendiste por ese aviso no ha vuelto todavía a la indexación?',ay:'Está en tu último PDF.',eur:1});para();}}
   if(m.vende){                                                    // 3. Venta
    if(hechas)partes=hechas=0;                                     // el aviso corta la vuelta: desde el principio
    var tengo=x.index+x.pias,mitad=partes===0&&x.index/2>=M.min,imp=mitad?x.index/2:tengo;
    if(tarde&&!M.vende)avisos.push('La venta del '+f(m.fecha)+' ya no se hace: '+(M.aviso?'ahora hay '+M.punt+' puntos, y con '+M.novender+' o más no se vende.':'ahora no hay aviso.'));
    else if(partes===2)avisos.push('Sigue el aviso de venta, pero ya has vendido las dos partes.');
    else if(tengo>=M.min){
     aAnti(!mitad?'Vende toda la indexación que te queda'+(x.pias>0?', con el PIAS entero,':'')+' y pásala a ANTIFRÁGIL':'Vende la mitad de '+(x.pias>0?'los fondos de indexación y pásala':'la indexación y pásala')+' a ANTIFRÁGIL',
      partes?'Es el segundo mes con aviso de venta.':!mitad?'Hay aviso de venta, y la mitad de los fondos no llega a '+eur(M.min)+'.':'Hay aviso de venta. El resto'+(x.pias>0?' y el PIAS':'')+', el siguiente mes en que haya aviso.',imp,!mitad);
     partes++;vendido+=imp;notas.paso=null;}
    else{avisos.push(tengo<=0?'Aviso de venta: no tienes indexación que vender.':'Aviso de venta: tu indexación no llega a '+eur(M.min)+', así que no se vende.');if(partes)partes=2;}
    notas.partes=partes;notas.vendido=vendido;
   }else if(m.fuerte){                                             // 4. Compra fuerte, en 3 meses; no queda ni vuelta pendiente ni paso empezado
    notas.paso=null;notas.partes=0;notas.vendido=0;
    if(tarde&&!(!M.vende&&M.ecy>=M.muycara&&(M.suelo||m.fuerte>1&&M.vuelve)))avisos.push('La compra fuerte del '+f(m.fecha)+' ya no se hace: '+(M.vende?'ahora hay aviso de venta.':M.ecy<M.muycara?'ahora la bolsa está muy cara.':m.fuerte>1?'los datos han cambiado.':'ahora no hay señal de compra.'));
    else{fuerte=true;var q=anti()/(M.tramos-m.fuerte+1);if(m.fuerte===M.tramos&&barata)notas.paso={dir:'sube',van:M.partes,base:0,pas:0};
     if(q>=M.min)aIndex('Pasa '+(m.fuerte===M.tramos?'todo lo que queda en':eur(q)+' de')+' ANTIFRÁGIL a la indexación','Compra fuerte: '+MES[m.fuerte]+' de '+M.tramos+'. '+(m.suelo?'Hay '+m.punt+' puntos.':'El S&P 500 está por encima de su media de 40 semanas.'),q);
     else avisos.push(q<=0?'Compra fuerte: no tienes nada en ANTIFRÁGIL que pasar.':'Compra fuerte: lo de este mes no llega a '+eur(M.min)+', así que no se mueve'+(m.fuerte<M.tramos?' y se suma al del mes que viene.':'.'));}
   }else if(pr.fase==='fuerte'&&!muycara){                         // compra fuerte empezada, sin señal de compra ni la media
    parada=true;avisos.push('Este mes se espera: la compra fuerte sigue cuando haya '+M.compra+' puntos o el S&P 500 supere su media de 40 semanas.');
   }else if(partes){                                               // 4. Vuelta
    if(muycara){avisos.push('Con la bolsa muy cara no se vuelve: manda el ECY.');partes=vendido=0;}
    else if(m.vuelve){
     if(tarde&&!(sigue&&M.vuelve)){avisos.push('La vuelta del '+f(m.fecha)+' ya no se hace: los datos han cambiado.');}
     else{volviendo=true;
      var todo=barata?anti():Math.min(vendido,anti()),parte=todo/(M.vuelta-hechas);hechas++;
      if(parte>=M.min){aIndex('Pasa '+(hechas===M.vuelta&&barata?'todo lo que queda en':eur(parte)+' de')+' ANTIFRÁGIL a la indexación','Vuelta tras el aviso de venta: '+MES[hechas]+' de '+M.vuelta+'. '+(barata?'Con bolsa barata vuelve todo ANTIFRÁGIL.':'Con bolsa cara vuelve solo lo que vendiste.'),parte);
       vendido=Math.max(0,vendido-parte);}
      else avisos.push('Vuelta: lo de este mes no llega a '+eur(M.min)+'; no se mueve y se suma al del mes que viene.');
      if(hechas===M.vuelta){partes=vendido=0;notas.paso=barata?{dir:'sube',van:M.partes,base:0,pas:0}:null;}}
    }else avisos.push('Este mes se espera: la vuelta empieza o sigue cuando el S&P 500 supere su media de 40 semanas.');
    notas.partes=partes;notas.vendido=vendido;
   }
   var cuenta=!m.vende&&!m.fuerte&&!parada&&!partes&&!volviendo,senal=m.suelo&&!muycara&&(!tarde||M.suelo&&M.ecy>=M.muycara);
   notas.tramo=cuenta?(barata?'sube':muycara?'baja':'nada'):null;
   if(tarde&&cuenta&&!sigue){cuenta=false;avisos.push('Lo del '+f(m.fecha)+' ya no se hace: desde entonces '+(M.vende?'hay aviso de venta.':tramo?'hay '+M.punt+' puntos, y con '+M.novender+' o más no se vende.':'el ECY ha cambiado de tramo.'));}
   var ent=fuerte||senal||barata&&(cuenta||volviendo||m.fuerte&&sigue);
   // 5. Aportación
   if(m.aportacion){
    if(ent)mov('Aportación de '+eur(M.aporte)+', a la indexación',fuerte?'Hay compra fuerte.':senal?'Hay señal de compra.':'Bolsa barata.',M.aporte,function(){x.index+=M.aporte*(1-C);});
    else{var b=B.reduce(function(p,q){return c(q)<c(p)?q:p;});mov('Aportación de '+eur(M.aporte)+', a '+NOM[b],'Es el bloque de ANTIFRÁGIL que menos pesa.',M.aporte,function(){x[b]+=M.aporte;});}}
   // 2. Paso de cada mes
   var OP=[['0','Ninguno: empiezo ahora'],['1','Uno'],['2','Dos'],['3','Tres'],['4','Cuatro'],['5','Cinco'],['6','Los seis']];
   function pregunta(de,a,en){return {t:'Paso de '+de+' a '+a+': ¿cuántos meses de 6 llevas ya, sin contar este?',ops:OP,
     ay:'Cuenta también los meses en que no se movió nada por no llegar al mínimo.'+(m.van?' Quien sigue las órdenes desde el principio lleva '+(m.van-1)+'.':'')+' Si diste los seis y después la bolsa salió de ese tramo, empieza de cero.',
     base:'¿Cuánto había en '+(en||de)+' cuando empezaste ese paso?',pas:'¿Cuánto has pasado ya en ese paso?',ayp:'Los dos números están en tu último PDF.'};}
   function resto(s,de){if(s.junta>0)avisos.push('Paso de este mes: '+(s.van===M.partes?'lo que queda en '+de+' ('+eur(s.junta)+')':eur(s.junta))+' no llega a '+eur(M.min)+'. No se mueve y se suma al del mes que viene.');}
   if(cuenta&&barata){
    if(anti()>=1){s=sexto('paso',anti(),pregunta('ANTIFRÁGIL','la indexación'));}
    else s=cuenta6(+(r.paso_van||0),+(r.paso_base||0),+(r.paso_pas||0),anti());
    notas.paso={dir:'sube',van:s.nota.van,base:s.nota.base,pas:s.nota.pas};
    if(s.imp)aIndex((s.van===M.partes?'Pasa todo lo que queda en ANTIFRÁGIL':'Pasa '+eur(s.imp)+' de ANTIFRÁGIL')+' a la indexación','Bolsa barata: paso '+s.van+' de 6.',s.imp);
    else resto(s,'ANTIFRÁGIL');
   }else if(cuenta&&muycara&&!m.suelo){
    if(x.index>=1||x.pias>=1)s=sexto('paso',x.index,pregunta('la indexación','ANTIFRÁGIL','los fondos de indexación, sin el PIAS,'),x.pias);
    else{s=cuenta6(+(r.paso_van||0),+(r.paso_base||0),+(r.paso_pas||0),x.index);avisos.push('Bolsa muy cara: no tienes indexación que pasar a ANTIFRÁGIL.');}
    notas.paso={dir:'baja',van:s.nota.van,base:s.nota.base,pas:s.nota.pas};
    if(s.van<M.partes&&x.pias>=1)avisos.push('El PIAS no se toca este mes: se vende entero con el último 1/6, y este es el paso '+s.van+' de 6.');
    if(s.imp)aAnti((s.van===M.partes?'Pasa toda la indexación que queda'+(x.pias>0?', con el PIAS entero,':''):'Pasa '+eur(s.imp)+' de la indexación')+' a ANTIFRÁGIL','Bolsa muy cara: paso '+s.van+' de 6.',s.imp,s.van===M.partes);
    else resto(s,'la indexación');
   }else if(m.fuerte)avisos.push('Con la compra fuerte, el ECY no cuenta este mes.');
   else if(sigue)avisos.push(!cuenta?'El ECY no cuenta este mes para ti.':muycara?'Bolsa muy cara, pero con '+M.novender+' puntos o más no se vende indexación.':'Bolsa cara: entre la indexación y ANTIFRÁGIL no se mueve nada.');
   // 8. Tope de Tercio
   var sob=x.tercio-0.01*M.tercio*total();
   if(total()>0&&x.tercio>=0.01*M.tope*total()){
    if(sob>=M.min)mov('Vende '+eur(sob)+' de Tercio y pásalos a '+(ent?'la indexación':'ANTIFRÁGIL'),'Ha llegado al '+M.tope+' % del total: vuelve al '+M.tercio+' %.',sob,function(){x.tercio-=sob;if(ent)x.index+=sob*(1-C);else entra(sob*(1-C));});
    else avisos.push('Tercio ha llegado al '+M.tope+' %, pero lo que sobra no llega a '+eur(M.min)+'; no se mueve.');}
   if(!movs.length&&m.previsto)avisos.push('El '+f(m.fecha)+', con los datos de hoy, no tendrías que mover nada.');
  }
 }
 return {calcula:calcula,lee:lee,eur:eur,cent:cent,f:f,NOM:NOM,B:B,TODO:TODO};
})();
"""


# Un PDF escrito a mano, sin bibliotecas de fuera: letra Helvetica, que traen todos los lectores. hazPDF(titulo, bloques) devuelve sus bytes.
PDF = r"""
var hazPDF=(function(){
 var W=[278,278,355,556,556,889,667,191,333,333,389,584,278,333,278,278,556,556,556,556,556,556,556,556,556,556,278,278,584,584,584,556,1015,667,667,722,722,667,611,778,722,278,500,667,556,833,722,778,667,778,722,667,611,722,667,944,667,667,611,278,278,278,469,556,333,556,556,500,556,556,278,556,556,222,222,500,222,833,556,556,556,556,333,500,278,556,500,722,500,500,500,334,260,334,584],
  N=[278,333,474,556,556,889,722,238,333,333,389,584,278,333,278,278,556,556,556,556,556,556,556,556,556,556,333,333,584,584,584,611,975,722,722,722,722,667,611,778,722,278,556,722,611,833,722,778,667,778,722,667,611,722,667,944,667,667,611,333,278,333,584,556,333,556,611,556,611,556,333,611,611,278,278,556,278,889,611,611,611,611,389,556,333,611,556,778,556,556,500,389,280,389,584],
  RARAS={'€':0x80,'…':0x85,'‘':0x91,'’':0x92,'“':0x93,'”':0x94,'•':0x95,'–':0x96,'—':0x97};
 function limpia(t){return String(t).replace(/\u2212/g,'-').replace(/≥/g,'>=').replace(/≤/g,'<=').replace(/[\u00a0\u202f]/g,' ');}
 function bytes(t){return limpia(t).split('').map(function(c){var k=c.charCodeAt(0);return RARAS[c]?String.fromCharCode(RARAS[c]):k<256?c:'?';}).join('').replace(/[\\()]/g,'\\$&');}
 function ancho(t,tam,neg){var a=0;limpia(t).normalize('NFD').split('').forEach(function(c){var k=c.charCodeAt(0);if(k>=0x300&&k<0x370)return;a+=k>=32&&k<127?(neg?N:W)[k-32]:556;});return a*tam/1000;}
 function parte(t,tam,neg,max){var l=[],y='';limpia(t).split(' ').forEach(function(p){var q=y?y+' '+p:p;if(y&&ancho(q,tam,neg)>max){l.push(y);y=p;}else y=q;});l.push(y);return l;}
 return function(titulo,bloques){                                 // bloques: {t, tam, neg, x, gris, sep} o {fila:[…], neg}
  var IZ=54,AN=487,pag=[],y=0,c='';
  function nueva(){if(c)pag.push(c);c='';y=800;}
  function pon(t,x,tam,neg,gris){c+='BT /F'+(neg?2:1)+' '+tam+' Tf '+(gris?'0.36 0.42 0.5':'0.1 0.16 0.24')+' rg '+x.toFixed(1)+' '+y.toFixed(1)+' Td ('+bytes(t)+') Tj ET\n';}
  nueva();
  bloques.forEach(function(b){
   if(b.fila){if(y<70)nueva();y-=16;b.fila.forEach(function(t,i){var x=i?IZ+260+i*75-ancho(t,10,b.neg):IZ;pon(t,x,10,b.neg);});c+='0.8 0.85 0.9 RG 0.5 w '+IZ+' '+(y-4.5).toFixed(1)+' m '+(IZ+471)+' '+(y-4.5).toFixed(1)+' l S\n';return;}
   var tam=b.tam||10.5,x=IZ+(b.x||0),l=parte(b.t,tam,b.neg,AN-(b.x||0));y-=b.sep||0;
   if(b.junto&&y<130)nueva();
   l.forEach(function(t){if(y<48)nueva();y-=tam*1.36;pon(t,x,tam,b.neg,b.gris);});});
  nueva();
  var o=[],num=pag.length;                                        // 1 catálogo, 2 páginas, 3 y 4 letras, 5 título; después, cada página y su contenido
  o.push('<</Type/Catalog/Pages 2 0 R/Lang(es)>>','<</Type/Pages/Count '+num+'/Kids['+pag.map(function(_,i){return (6+2*i)+' 0 R';}).join(' ')+']>>',
   '<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>','<</Type/Font/Subtype/Type1/BaseFont/Helvetica-Bold/Encoding/WinAnsiEncoding>>','<</Title('+bytes(titulo)+')>>');
  pag.forEach(function(p,i){if(num>1){y=26;c='';pon((i+1)+' de '+num,IZ+AN-30,9,false,true);p+=c;}
   o.push('<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Resources<</Font<</F1 3 0 R/F2 4 0 R>>>>/Contents '+(7+2*i)+' 0 R>>','<</Length '+p.length+'>>\nstream\n'+p+'\nendstream');});
  var s='%PDF-1.4\n%\u00e2\u00e3\u00cf\u00d3\n',pos=[];
  o.forEach(function(z,i){pos.push(s.length);s+=(i+1)+' 0 obj\n'+z+'\nendobj\n';});
  var x=s.length;s+='xref\n0 '+(o.length+1)+'\n0000000000 65535 f \n'+pos.map(function(q){return ('0000000000'+q).slice(-10)+' 00000 n \n';}).join('')+'trailer\n<</Size '+(o.length+1)+'/Root 1 0 R/Info 5 0 R>>\nstartxref\n'+x+'\n%%EOF\n';
  var u=new Uint8Array(s.length);for(var i=0;i<s.length;i++)u[i]=s.charCodeAt(i);return u;};
})();
"""

CSS = """details.sim{margin:0 0 12px;font-size:.95em;border-left:5px solid var(--acento)}details.sim .sim-x{display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));gap:8px 14px;margin:8px 0}
details.sim label{display:block;font-size:.93em}details.sim label b{display:block;font-weight:600}
details.sim input,details.sim select{width:100%;box-sizing:border-box;font:inherit;font-size:16px;padding:6px 8px;border:1px solid var(--b);border-radius:6px;background:#fff;color:#1b2a3a;margin-top:2px}
details.sim .sim-q{margin:9px 0;max-width:620px}details.sim .sim-ay{display:block;font-size:.86em;color:var(--s);margin-top:2px}details.sim .sim-mal input,details.sim .sim-mal select{border:2px solid #c0392b}
details.sim button{cursor:pointer;padding:8px 16px;border:1px solid var(--acento);border-radius:6px;background:rgba(47,111,219,.12);color:inherit;font:inherit;font-weight:600;margin:4px 8px 6px 0}
details.sim .sim-e{color:#c0392b;font-weight:600;margin:6px 0}details.sim #sim-r{border-top:1px solid var(--b);margin-top:8px;padding-top:4px}details.sim #sim-r:empty{display:none}
details.sim #sim-r li{margin:7px 0}details.sim #sim-r h4{margin:12px 0 4px}details.sim #sim-r table{display:table;width:100%;max-width:560px;font-size:.93em}details.sim #sim-r td,details.sim #sim-r th{padding:4px 5px;white-space:normal}details.sim #sim-r td+td,details.sim #sim-r th+th{text-align:right;white-space:nowrap}"""

# La página: pinta el formulario, las preguntas y el resultado, y lo baja en PDF. No guarda ni envía nada: todo vive en variables que se pierden al cerrar.
PANTALLA = r"""
(function(){
 var M=JSON.parse(document.getElementById('sim-datos').textContent),$=function(i){return document.getElementById(i);},caja=$('sim'),E={},Q={},r={},ult=null;
 function el(t,c,x){var z=document.createElement(t);if(c)z.className=c;if(x!==undefined)z.textContent=x;return z;}
 function campo(){var i=el('input');i.type='text';i.inputMode='decimal';i.autocomplete='off';i.placeholder='0';i.setAttribute('data-lpignore','true');return i;}
 function dale(i){var v=SIM.lee(i.value);if(!isNaN(v)&&i.value.trim()!=='')i.value=SIM.cent(v).replace(' €','');}
 var ET={index:'BETA, indexación: fondos S&P 500 y ACWI',pias:'BETA, indexación: seguro PIAS',tercio:'BETA, GESTIÓN ACTIVA: Tercio Capital',gamma:'BETA, GESTIÓN ACTIVA: Gamma Global',ga:'ANTIFRÁGIL: Global Allocation',tendencia:'ANTIFRÁGIL: DBMFE',neutral:'ANTIFRÁGIL: GEAR y AQR, juntos',oro:'ANTIFRÁGIL: oro'};
 SIM.TODO.forEach(function(k){var l=el('label'),i=campo();l.appendChild(el('b','',ET[k]+', €'));l.appendChild(i);i.id='sim-'+k;E[k]=i;$('sim-x').appendChild(l);
  i.addEventListener('input',cambia);i.addEventListener('blur',function(){dale(i);});});
 function euros(){var x={},mal=false,s=0;SIM.TODO.forEach(function(k){var v=SIM.lee(E[k].value),m=isNaN(v);E[k].parentNode.className=m?'sim-mal':'';if(m)mal=true;else{x[k]=v;s+=v;}});return {x:x,mal:mal,total:s};}
 function respuestas(){var o={};Object.keys(r).forEach(function(k){if(!Q[k])return;var v=r[k];if(Q[k].eur){v=SIM.lee(v);if(isNaN(v)||String(r[k]).trim()==='')return;}if(v!=='')o[k]=v;});return o;}
 function cuentas(){var e=euros(),R=null;                          // las preguntas salen según lo que se va contestando
  if(!e.mal&&e.total>0){for(var v=0;v<12;v++){R=SIM.calcula(M,{x:e.x,r:respuestas()});var ids=R.preguntas.map(function(q){return q.id;}),igual=ids.join()===Object.keys(Q).filter(function(k){return Q[k].on;}).join();pon(R.preguntas);if(igual)break;}}
  else pon([]);
  $('sim-t').textContent=e.total>0?'Total: '+SIM.eur(e.total)+' · BETA: '+SIM.eur((e.x.index||0)+(e.x.pias||0)+(e.x.tercio||0)+(e.x.gamma||0))+' (indexación, '+SIM.eur((e.x.index||0)+(e.x.pias||0))+'; GESTIÓN ACTIVA, '+SIM.eur((e.x.tercio||0)+(e.x.gamma||0))+') · ANTIFRÁGIL: '+SIM.eur(SIM.B.reduce(function(a,b){return a+(e.x[b]||0);},0)):'';
  return {e:e,R:R};}
 function pon(ps){var ids=ps.map(function(q){return q.id;});
  Object.keys(Q).forEach(function(k){if(ids.indexOf(k)<0){Q[k].n.remove();delete Q[k];}});
  ps.forEach(function(q){var firma=JSON.stringify([q.t,q.ay,q.ops]);if(Q[q.id]&&Q[q.id].firma===firma)return;
   if(Q[q.id]){Q[q.id].n.remove();delete r[q.id];}
   var l=el('label','sim-q'),c;l.appendChild(el('b','',q.t));
   if(q.eur){c=campo();c.placeholder='€';c.addEventListener('blur',function(){dale(c);r[q.id]=c.value;});}
   else{c=el('select');c.autocomplete='off';c.appendChild(new Option('— elige —',''));q.ops.forEach(function(o){c.appendChild(new Option(o[1],o[0]));});}
   c.id='sim-q-'+q.id;c.value=r[q.id]===undefined?'':r[q.id];c.addEventListener(q.eur?'input':'change',function(){r[q.id]=c.value;l.classList.remove('sim-mal');cambia();});
   l.appendChild(c);if(q.ay)l.appendChild(el('span','sim-ay',q.ay));Q[q.id]={n:l,c:c,firma:firma,eur:q.eur,t:q.t};});
  ps.forEach(function(q){Q[q.id].on=1;var z=$('sim-q'),i=ids.indexOf(q.id);if(z.children[i]!==Q[q.id].n)z.insertBefore(Q[q.id].n,z.children[i]||null);});}
 function cambia(){ult=null;$('sim-r').textContent='';$('sim-e').textContent='';cuentas();}
 function que(m){return m.que+'.';}
 function donde(l){return l.map(function(z){return SIM.NOM[z[0]]+' '+SIM.eur(z[1]);}).join(' · ');}
 function notas(N,R){var o=[],s=function(p,q,w){return q+': llevas '+(p.van===1?'1 mes':p.van+' meses')+' de 6; '+(p.base>=1?w+' '+SIM.cent(p.base)+'; has pasado '+SIM.cent(p.pas)+'.':'todavía no has pasado nada.');};
  if(N.partes)o.push('Aviso de venta: has vendido '+(N.partes===1?'una parte':'las dos partes')+'; sin volver a la indexación, '+SIM.cent(N.vendido)+'.');
  if(N.paso&&(N.paso.base>=1||N.paso.dir==='baja'&&R.x.pias>=1))o.push(s(N.paso,N.paso.dir==='sube'?'Paso de ANTIFRÁGIL a la indexación':'Paso de la indexación a ANTIFRÁGIL',N.paso.dir==='sube'?'al empezar había':'al empezar había en los fondos'));
  return o;}
 function mercado(){return 'Datos del cierre del '+SIM.f(M.v)+': ECY '+String(Math.round(100*M.ecy)/100).replace('.',',')+' (bolsa '+(M.ecy>M.barata?'barata':M.ecy<M.muycara?'muy cara':'cara')+'), '+M.punt+' puntos, '+(M.vende?'con aviso de venta':M.aviso?'con un aviso de venta que no cuenta':'sin aviso de venta')+(M.dolar?', dólar '+M.dolar:'')+'.';}
 function calcula(){
  $('sim-r').textContent='';ult=null;var z=cuentas(),err=$('sim-e');
  if(z.e.mal){err.textContent='Hay una cantidad que no entiendo. Escribe, por ejemplo, 12.500 o 12.500,50.';return;}
  if(!z.e.total){err.textContent='Escribe primero lo que tienes.';return;}
  if(!z.R.movs){z.R.preguntas.forEach(function(q){if(q.falta)Q[q.id].n.classList.add('sim-mal');});err.textContent='Falta contestar lo marcado en rojo.';return;}
  err.textContent='';var R=z.R,D=$('sim-r'),L=[],a=function(t,o){L.push(Object.assign({t:t},o||{}));};
  var ahora=R.movs.filter(function(m){return m.cuando==='ahora';}),luego=R.movs.filter(function(m){return m.cuando!=='ahora';}),N=notas(R.notas,R),ya=new Date();
  function lista(tit,ms,vacio){D.appendChild(el('h4','',tit));a(tit,{tam:13,neg:1,sep:12,junto:1});if(!ms.length){D.appendChild(el('p','',vacio));a(vacio);return;}
   var ol=el('ol');ms.forEach(function(m,i){var li=el('li');li.appendChild(el('b','',que(m)));li.appendChild(document.createTextNode(' '+m.por));a((i+1)+'. '+que(m),{neg:1,sep:6,junto:1});a(m.por,{x:14});
    var fondo=m.a.some(function(q){return q[0]==='index';}),t='Sale de: '+(donde(m.de)||'tu cuenta')+'. Entra en: '+donde(m.a)+'.'+(fondo?' '+(M.fondo?'Fondo: '+M.fondo+'.':'El fondo, según la regla del dólar (hoy falta el dato).'):'');
    li.appendChild(el('span','sim-ay',t));a(t,{x:14,gris:1});ol.appendChild(li);});D.appendChild(ol);}
  lista('Qué te toca ahora',ahora,'Nada que mover.');
  if(R.previsto)lista('El '+SIM.f(R.previsto)+', si los datos siguen como hoy',luego,'Nada que mover.');
  if(R.avisos.length){var ul=el('ul');a('A tener en cuenta',{tam:13,neg:1,sep:12,junto:1});D.appendChild(el('h4','','A tener en cuenta'));R.avisos.forEach(function(t){ul.appendChild(el('li','',t));a('· '+t,{sep:2});});D.appendChild(ul);}
  D.appendChild(el('h4','','Cómo queda'));a('Cómo queda',{tam:13,neg:1,sep:12,junto:1});
  var tb=el('table'),fila=function(c,h){var tr=el('tr');c.forEach(function(t){tr.appendChild(el(h?'th':'td','',t));});tb.appendChild(tr);L.push({fila:c,neg:h});},t0=0,t1=0;
  SIM.TODO.forEach(function(k){t0+=R.antes[k];t1+=R.x[k];});
  fila(['','Antes','Después','Peso'],1);SIM.TODO.forEach(function(k){fila([SIM.NOM[k],SIM.eur(R.antes[k]),SIM.eur(R.x[k]),String(Math.round(1000*R.x[k]/t1)/10).replace('.',',')+' %']);});
  fila(['Total',SIM.eur(t0),SIM.eur(t1),''],1);D.appendChild(tb);
  if(N.length){D.appendChild(el('h4','','Para la próxima vez'));a('Para la próxima vez',{tam:13,neg:1,sep:14,junto:1});a('Contando con que haces lo de arriba. El simulador te lo preguntará.',{gris:1});
   var un=el('ul');N.forEach(function(t){un.appendChild(el('li','',t));a('· '+t,{sep:2});});D.appendChild(un);}
  var px=(R.previsto?'Esto último es un adelanto: rellénalo otra vez cuando salga el cierre del '+SIM.f(R.previsto)+'. ':'')+'Próxima revisión mensual: '+SIM.f(M.prox)+'. Próxima aportación: '+SIM.f(M.prox_apor)+'. Entre medias no hay nada que mirar.';
  D.appendChild(el('p','nota',px));
  var dd=function(v){return (v<10?'0':'')+v;},hoy=dd(ya.getDate())+'-'+dd(ya.getMonth()+1)+'-'+ya.getFullYear();
  var cab=[{t:'Simulador de la cartera',tam:18,neg:1},{t:'Hecho el '+hoy+' a las '+dd(ya.getHours())+':'+dd(ya.getMinutes())+'.',gris:1},{t:mercado(),sep:4},{t:'Lo que has escrito',tam:13,neg:1,sep:12}];
  SIM.TODO.forEach(function(k){cab.push({t:'· '+ET[k]+': '+SIM.cent(z.e.x[k])});});
  R.preguntas.forEach(function(q){var v=Q[q.id].c;cab.push({t:'· '+q.t+' '+(q.eur?SIM.cent(SIM.lee(v.value)):v.options[v.selectedIndex].text+(/[.]$/.test(v.options[v.selectedIndex].text)?'':'.')),sep:2});});
  L.push({t:px,sep:12},{t:'Cuentas hechas en tu navegador con las reglas de la web; cantidades redondeadas al euro. La web no guarda este documento ni lo que has escrito.',gris:1,tam:9,sep:8});
  ult={n:'simulador '+hoy+'.pdf',b:cab.concat(L)};
  var b=el('button','','Descargar en PDF');b.type='button';b.id='sim-pdf';b.addEventListener('click',baja);D.appendChild(b);}
 function baja(){if(!ult)return;var u=URL.createObjectURL(new Blob([hazPDF('Simulador de la cartera',ult.b)],{type:'application/pdf'})),a=el('a');a.href=u;a.download=ult.n;document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(u);},60000);}
 function borra(){r={};SIM.TODO.forEach(function(k){E[k].value='';});cambia();}
 if(M.falta.length){$('sim-f').textContent='';$('sim-f').appendChild(el('p','sim-e','Hoy no se puede calcular: '+M.falta.join(' ')));return;}
 $('sim-m').textContent=mercado();$('sim-ver').addEventListener('click',calcula);$('sim-borra').addEventListener('click',borra);
 window.addEventListener('pageshow',borra);window.addEventListener('pagehide',borra);borra();
 if(Date.now()-new Date(M.v+'T00:00:00Z')>9*864e5)$('sim-e').textContent='Esta página tiene datos antiguos: recárgala antes de usarlo.';
})();
"""


def html(d):
    """El simulador entero, cerrado: se abre al pulsarlo."""
    j = json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")
    return ('<style>' + CSS + '</style><details class="instr sim" id="sim"><summary>SIMULADOR: escribe lo que tienes y te dice qué hacer</summary>'
            '<div id="sim-f"><p class="nota">Rellénalo antes de mover nada, solo con lo que sigue esta estrategia. Lo que quede en blanco cuenta como 0. Lo que escribas no se guarda ni se envía: se borra al cerrar o recargar la página.</p>'
            '<p class="nota" id="sim-m"></p><div class="sim-x" id="sim-x"></div><p class="nota" id="sim-t"></p><div id="sim-q"></div><p class="sim-e" id="sim-e" role="alert"></p>'
            '<button type="button" id="sim-ver">Ver qué me toca</button><button type="button" id="sim-borra">Borrar todo</button><div id="sim-r"></div></div></details>'
            f'<script id="sim-datos" type="application/json">{j}</script><script>(function(){{{MOTOR}{PDF}{PANTALLA}}})();</script>')
