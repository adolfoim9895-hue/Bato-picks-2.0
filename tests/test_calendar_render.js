const fs=require('fs');
const vm=require('vm');
const assert=require('assert');
function makeData(){
  const start=new Date('2026-12-08T18:00:00Z');
  const t=(i)=> new Date(start.getTime()+ (i%174)*86400000).toISOString();
  const make=(i,insuff=false)=>({marcador:['1-1','2-0','3-1','0-0'][Math.floor(i/174)%4],id:'fixture'+i,local:'Local '+i,visita:'Visitante '+i,liga:'Liga A',pais:'México',fecha:t(i),probabilidades:{local:48,empate:30,visita:22},confianza:'media',advertencias:[],marcadores:[],forma:{local:[],visita:[]},h2h:[],fuentes:[],cuotas:{},noticias:{},muestra:{},rival:{},validacion:{},motivo:'No favorito',detalle:'-',goles_esperados:{local:1,visita:1}});
  return {inicio:'2026-12-08',actualizado:'2026-12-09T03:00:00Z',estado:'ok',mensaje:'Real',cobertura:{ligas_con_datos:10,partidos_programados:1953},partidos:Array.from({length:1184},(_,i)=>make(i)),datos_insuficientes:Array.from({length:769},(_,i)=>make(i+1184,true))};
}
const nodes=new Map();
const events={};
function node(id){if(!nodes.has(id))nodes.set(id,{innerHTML:'',textContent:'',value:'',style:{},scrollLeft:0,offsetLeft:0,clientWidth:300,offsetWidth:50,classList:{toggle(){},remove(){},add(){}},addEventListener(type,fn){events[id+':'+type]=fn;},setAttribute(){},dataset:{},disabled:false});return nodes.get(id);}
let calls=0;
const src=fs.readFileSync(process.argv[2],'utf8');
const doc={addEventListener(){},querySelector(sel){return sel==='#days .day.active'?null:node(sel)},querySelectorAll(){return []}};
const dataset=makeData();
class FixedDate extends Date {
  constructor(...args){super(...(args.length?args:['2026-12-08T20:00:00Z']));}
  static now(){return Date.parse('2026-12-08T20:00:00Z');}
}
const ctx={document:doc,navigator:{},location:{protocol:'file:'},URL,Date:FixedDate,Intl,console,localStorage:{getItem(){return null;}},fetch:async()=>({ok:true,json:async()=>dataset}),setTimeout,clearTimeout};
const time=process.hrtime.bigint();
vm.runInNewContext(src,ctx);
setTimeout(()=>{
  const elapsed=Number(process.hrtime.bigint()-time)/1e6;
  console.log('render load ms',elapsed.toFixed(2),'calendar buttons', (node('#days').innerHTML.match(/data-date/g)||[]).length,'fixtures', (node('#fixtures').innerHTML.match(/class="fixture"/g)||[]).length,'count',node('#totalCount').textContent);
  assert.equal(Number(node('#totalCount').textContent),49);
  assert.equal((node('#days').innerHTML.match(/data-date/g)||[]).length,7);
  assert.equal((node('#fixtures').innerHTML.match(/class="fixture"/g)||[]).length,7);
  assert(node('#scorePills').innerHTML.includes('data-score="1-1"'), 'debe listar 1-1 del día');
  assert(node('#scorePills').innerHTML.includes('data-score="2-0"'), 'debe listar 2-0 del día');
  assert(node('#scorePills').innerHTML.includes('data-score="0-0"'), 'debe listar 0-0 del día');
  const allDay=dataset.partidos.filter(m => new Date(m.fecha).getUTCDate()===8);
  const firstDayScores = (node('#fixtures').innerHTML.match(/Marcador más probable: <b>2-0<\/b>/g)||[]).length;
  events['#scorePills:click']({target:{closest:()=>({dataset:{score:'2-0'}})}});
  assert.equal((node('#fixtures').innerHTML.match(/class="fixture"/g)||[]).length,firstDayScores,'el filtro 2-0 debe mostrar solo esos partidos');
  assert(node('#scorePills').innerHTML.includes('class="score-pill active" data-score="2-0"'));
  events['#scorePills:click']({target:{closest:()=>({dataset:{score:''}})}});
  assert.equal((node('#fixtures').innerHTML.match(/class="fixture"/g)||[]).length,7,'Todos restaura los partidos');
  // El buscador acepta sintaxis natural «1 vs 1» y aplica el filtro.
  events['#scoreSearch:input']({target:{value:'1 vs 1'}});
  setTimeout(()=>{
    const filtered = node('#fixtures').innerHTML;
    assert(filtered.includes('Marcador más probable: <b>1-1</b>'));
    assert(!filtered.includes('Marcador más probable: <b>2-0</b>'));
    // Al cambiar de fecha, no debe quedar un filtro heredado de ayer.
    events['#dayNext:click']();
    assert.equal(node('#scoreSearch').value,'');
    assert.equal(node('#dayCount').textContent,'7 partidos');
    console.log('OK: marcadores del día, 2-0, Todos, buscar 1 vs 1 y cambio de fecha');
  },150);
},50);
