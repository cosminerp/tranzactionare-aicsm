(() => {
'use strict';
const $ = id => document.getElementById(id);
const esc = v => String(v ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const show = (id, html) => { if ($(id).innerHTML !== html) $(id).innerHTML = html; };
const txt = (id, value) => { if ($(id).textContent !== value) $(id).textContent = value; };
const num = (v, d=0) => Number.isFinite(v) ? v.toLocaleString('ro-RO',{maximumFractionDigits:d,minimumFractionDigits:d}) : '—';
const signed = (v, d=1) => (v>0?'+':'') + num(v,d);
const pct = v => Number.isFinite(v) ? num(v*100,1)+'%' : '—';
const tone = n => n>0?'up':n<0?'down':'';
const value = (n, d=1, unit='') => n==null?'—':'<span class="'+tone(n)+'">'+signed(n,d)+unit+'</span>';
const date = t => t ? new Date(t<1e11?t*1000:t) : null;
const time = t => date(t)?.toLocaleTimeString('ro-RO',{hour12:false}) ?? '—';
const when = t => t ? date(t).toLocaleString('ro-RO',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}) : '—';
const normalized = t => String(t??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
const state = s => ({fara_date:'fără date',oprit:'oprit',activ:'activ',eroare:'eroare',warn:'avertisment',info:'informare',error:'eroare',asteapta_date:'așteaptă date',lucreaza:'lucrează',activ_umbra:'activ în simulare',in_coada:'în coadă',in_examinare:'în examinare',propus:'propus',ipoteza_noua:'ipoteză nouă',salt_ratat:'salt ratat',promovat_cercetare:'promovat în cercetare'})[s]||String(s||'—').replaceAll('_',' ');
const tag = (s,cl='') => '<span class="tag '+cl+'">'+esc(s)+'</span>';
const note = s => '<p class="note">'+esc(s)+'</p>';
const empty = s => '<div class="empty">'+esc(s)+'</div>';
const lead = s => '<p class="lead">'+esc(s)+'</p>';
const fact = (k,v) => '<div class="fact"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';
const event = (t,s) => '<div class="event"><small>'+esc(when(t))+'</small>'+esc(s)+'</div>';
const iconPaths = {
  monitor:'M3 12h4l3-9 4 18 3-9h4',piete:'M5 4v3m0 9v4m-2-13h4v9H3zM12 2v3m0 7v7m-2-14h4v7h-4zM19 6v4m0 8v4m-2-12h4v8h-4z',
  companie:'M9 3h6v5H9zM3 16h6v5H3zM15 16h6v5h-6zM12 8v4m-6 4v-4h12v4',
  modele:'M12 2 2 7l10 5 10-5zM2 12l10 5 10-5M2 17l10 5 10-5',
  portofoliu:'M3 6h18v14H3zM9 6V3h6v3M3 12h18m-10 0v2h2v-2',
  jurnal:'M5 3h14v18H5zM9 8h6m-6 4h6m-6 4h4',
  search:'M18 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M16 15l5 6',
  agent:'M8 11a4 4 0 1 1 8 0 4 4 0 1 1-8 0M5 22a7 5 0 0 1 14 0M4 13H2V3h8v2M14 5V3h8v10h-2',
  history:'M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l4 2',
  group:'M9 7a3 3 0 1 1-6 0 3 3 0 1 1 6 0M1 19v-2a5 5 0 0 1 10 0v2M16 4a3 3 0 1 1 0 6m-2 2h3a5 5 0 0 1 5 5v2',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  building:'M3 21h18M5 21V3h9v18m0-14h5v14M8 7h3m-3 4h3m-3 4h3',
  arrow:'M4 12h16m-6-6 6 6-6 6',
  external:'M12 5H4v15h15v-8M14 3h7v7M21 3 10 14',
  pause:'M8 5v14M16 5v14',play:'M6 4l13 8-13 8z',
  scan:'M12 3a9 9 0 1 0 9 9M12 7a5 5 0 1 0 5 5M12 12l8-8',
  check:'M21 12a9 9 0 1 1-9-9m-4 9 4 4 9-11',
  settings:'M3 6h6m4 0h8M3 12h10m4 0h4M3 18h4m4 0h10M9 4h4v4H9zM13 10h4v4h-4zM7 16h4v4H7z'
};
const icon = k => '<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="'+iconPaths[k]+'"/></svg>';
// ziua contabilă a motorului începe la miezul nopții UTC; pe ecran se scrie ora României (02:00 iarna, 03:00 vara)
const oraZi = () => new Date(Math.floor(Date.now()/864e5)*864e5).toLocaleTimeString('ro-RO',{hour:'2-digit',minute:'2-digit'});
const acum = s => s<5400?'acum '+num(s/60)+' min':s<172800?'acum '+num(s/3600)+' ore':'acum '+num(s/86400,1)+' zile';
const stats = rows => rows.map(([k,v,s,ic])=>'<div class="stat"><div class="k">'+(ic?icon(ic):'')+esc(k)+'</div><b>'+esc(v)+'</b>'+(s?'<small>'+esc(s)+'</small>':'')+'</div>').join('');
const pages = {monitor:'Privire de ansamblu',piete:'Piețe',companie:'Companie AI',modele:'Modele AI',portofoliu:'Portofoliu',jurnal:'Jurnal',panou:'Panou complet',vizual:'Vizual'};
// Panou complet: fiecare secțiune a paginii clasice are un loc fix aici (testat în tests/test_monitor_panou.py).
const PANOU = {
  economie:['Economie și capital',{rezumat:['Pe scurt',['secKpi','jDet','secM15']],capital:['Capital, P&L, poziții',['secCapital']],progres:['Progres economic',['secM18']],paralele:['Portofolii paralele',['secM17']],azi:['Astăzi',['secAzi']],executie:['Execuție',['secExe']],pozitii:['De ce e deschisă fiecare poziție',['secPoz']],control:['CRO · CFO · Audit',['secCtl']]}],
  decizii:['Decizii și direcție',{ciclu:['Ultimul ciclu de decizie',['secCiclu']],directie:['Tranzacții și direcția pe voce',['secTrz']],radar:['Radarul piețelor',['secRadar','detaliu']],miscari:['Ce a mișcat piața',['secMiscari']],probabilitate:['Probabilitate și știri',['secProb']]}],
  invatare:['Învățare, creiere, rețea',{m24:['Învățare la 6 ore (M24)',['secM24']],m26:['Observă la secundă (M26)',['secM26']],retea:['Rețeaua neuronală',['secRetea']],generatii:['Generațiile care concurează',['secGen']],creier:['Cum învață · creierul · laborator',['secInvata']],m20:['Laborator M20',['secM20']],m21:['Portofoliu prospectiv M21',['secM21']]}],
  firma:['Compania completă',{academie:['Academia și cei 200',['secAcad']],ceo:['Pagina CEO',['secCeo']],umbra:['Compania în umbră',['secComp']],receptie:['Recepția 24 h',['secRecp']],lipsa:['Cine lipsește din 200',['secRec']]}]
};
const groups = {
  companie:{birouri:'Birouri',analisti:'Analiști',arbore:'Genealogia agenților',unitati:'Birouri virtuale și departamente',istorie:'Istoric departamente'},
  modele:{fluxuri:'Ce învață',voci:'Vocile AI',variante:'Generații M26',episoade:'Mișcări ratate'},
  portofoliu:{pozitii:'Poziții deschise',inchise:'Ultimele închideri',semnale:'Semnale principale'},
  jurnal:{mesaje:'Motor',evenimente:'Academie'},
  panou:Object.fromEntries(Object.entries(PANOU).map(([k,v])=>[k,v[0]])),
  vizual:{decizii:'Decizii și dovezi',trend:'Trend săptămânal',model:'Model antrenat',grafic:'Grafic cu figuri',viu:'Rețeaua vie · cum circulă informația',scalp:'Scalping · reguli măsurate și registru de predicții',astra:'Astra · legătura cu GPT-6.3 Astra, în simulare',simplu:'Cum lucrează firma',organigrama:'Organigramă',harta:'Compania ca rețea',retea:'Rețeaua neuronală'}
};
let panouTab='', panouGata=false;
function panouIds(){const g=PANOU[tab];if(!g)return [];const t=g[1][panouTab]||Object.values(g[1])[0];return t[1]}
function panou(view2){
  const g=PANOU[tab][1];
  panouTab=Object.hasOwn(g,view2)?view2:Object.keys(g)[0];
  show('panouTabs',Object.entries(g).map(([k,v])=>'<button data-ptab="'+k+'" aria-pressed="'+(k===panouTab)+'">'+esc(v[0])+'</button>').join(''));
  const f=$('panouCadru');
  if(!f.getAttribute('src')){panouGata=false;f.src='/clasic?incorporat=1&arata='+panouIds().join(',');}
  else if(panouGata)f.contentWindow.postMessage({tip:'tai-arata',ids:panouIds()},location.origin);
}
function panouInchide(){const f=$('panouCadru');if(f.getAttribute('src')){f.src='about:blank';f.removeAttribute('src');panouGata=false}}
$('panouTabs').onclick=e=>{const k=e.target.closest('[data-ptab]')?.dataset.ptab;if(k)location.hash='panou/'+tab+'/'+k};
window.addEventListener('message',e=>{
  if(e.origin!==location.origin||!e.data||e.data.tip!=='tai-clasic')return;
  if(e.data.gata){panouGata=true;if(page==='panou')$('panouCadru').contentWindow.postMessage({tip:'tai-arata',ids:panouIds()},location.origin);return}
  if(e.data.mergi){for(const [g,v] of Object.entries(PANOU))for(const [k,t] of Object.entries(v[1]))if(t[1].includes(e.data.mergi)){
    location.hash='panou/'+g+'/'+k;setTimeout(()=>{if(panouGata)$('panouCadru').contentWindow.postMessage({tip:'tai-arata',ids:t[1],tinta:e.data.tinta},location.origin)},80);return}}
});
const demo = null; // furnizat exclusiv de demonstrația offline
let page='', tab='', pulse=null, lots={}, chosen='', lot='acum', order='net', pg=0, series=2;
let paused=false, timer, live=false, lastData='', loading=false, requested='', offline=false;
let cache={}, rows=[], items=[], columns=[], detailId='', detailToken=0, requestToken=0, sourceLabel='', activeItem=null;
const buttonText = (id, ic, label) => show(id,icon(ic)+label);
document.querySelectorAll('.find span').forEach(el=>{el.innerHTML=icon('search')});
buttonText('pause','pause','Pauză afișaj');
if (demo) $('classic').hidden=true;
else show('classic',icon('external')+'Panou clasic');
async function get(path, ms=25000){
  if (demo) return demo[path]??{};
  const controller=new AbortController(), id=setTimeout(()=>controller.abort(),ms);
  try{
    const r=await fetch('/api/'+path,{cache:'no-store',priority:path==='monitor/puls'?'high':'auto',signal:controller.signal,headers:{'X-Panou':'monitor'}});
    if(!r.ok) throw Error('HTTP '+r.status);
    const data=await r.json();
    if(data.eroare && path!=='monitor/puls') throw Error('Raport indisponibil');
    const v=Number(r.headers.get('X-Cache-Varsta'));
    if(Number.isFinite(v)&&data&&typeof data==='object'&&!Array.isArray(data)) Object.defineProperty(data,'_varsta',{value:v,enumerable:false});
    return data;
  } finally {clearTimeout(id)}
}
const isMarket=()=>page==='monitor'||page==='piete';
function badge(id,label,cls=''){
  $(id).className=(id==='observer'?'badge ':id==='mode'?'mode ':'')+cls;
  txt(id,label);
}
function status(){
  if(paused) badge('sync','Afișaj înghețat','warn');
  else if(demo) badge('sync','Exemplu offline','');
  else if(offline) badge('sync','Deconectat','down');
  else badge('sync',pulse?'Conectat':'Conectare',pulse?'up':'');
  if(offline) badge('observer','Deconectat','down');
  else if(paused) badge('observer','În pauză pe ecran','warn');
  let s='';
  if(offline) s='Conexiune întreruptă. Ultimele valori sunt păstrate, cu ora citirii.';
  else if(paused) s='Actualizarea ecranului este suspendată. Motorul nu a primit nicio comandă.';
  else if(pulse){
    const p=pulse, age=p.ts-(p.pasi.at(-1)?.[0]||0);
    if(p.mod==='real') s='Cont în modul real. Comenzile sunt în Panou complet. M26 este o simulare separată.';
    else if(p.stop||p.pauza) s=p.stop?'Stop total activ.':'Tranzacționare în pauză până la '+p.pauza+'.';
    else if(p.integritate?.baza==='anomalie') s='Integritate · anomalie în registrele simulării. Verifică jurnalul.';
    else if(p.control?.stopuri_in_asteptare) s='Stopuri simulate declanșate în așteptarea salvării · '+num(p.control.stopuri_in_asteptare)+'. Intrările noi așteaptă.';
    else if(p.control?.eroare==='CotatiiInsuficiente' && p.ts-p.control.incercare<=6) s='Aștept cotații recente · '+num(p.control.lipsa)+' poziții sau acoperiri fără preț · ultima încercare '+time(p.control.incercare)+' · ultimul control complet '+(p.control.ts?time(p.control.ts):'în așteptare')+'. Intrările noi așteaptă.';
    else if(p.mod==='simulare' && p.tic && p.ts-p.tic>12) s='Controlul pozițiilor întârzie de '+num(p.ts-p.tic)+' s. '+(p.control?.cauza==='SQLITE_BUSY'?'Baza este ocupată. ':'')+'Intrările noi așteaptă verificarea.';
    else if(p.control?.eroare) s='Control incomplet · '+(p.control.cauza||p.control.eroare)+' · intrările noi așteaptă.';
    else if(p.eroare) s='Observatorul a raportat o eroare ('+p.eroare+'). Verifică jurnalul.';
    else if(p.activ && p.pasi.length && age>4) s='Observator întârziat. Ultimul pas a fost acum '+num(age)+' s. Valorile sunt istorice.';
    else if(!p.activ && p.pasi.length) s='Observator oprit. Sunt afișate ultimele măsurători.';
    else if(p.erori.length) s='Erori la procesare în M26 · '+p.erori.join(', ');
    else if(p.tic && p.ts-p.tic>30) s='Ultima verificare reușită a buclei principale a fost acum '+num(p.ts-p.tic)+' s.';
    if(isMarket() && p.emis && p.ts-p.emis>125) s+=' Prognoza afișată este veche.';
  }
  $('notice').hidden=!s;
  txt('notice',s);
}
function graph(p){
  const steps=p.pasi, last=steps.at(-1);
  if(!last){ show('graph',empty('Graficul începe la prima verificare a piețelor.'));return; }
  const hi=series===2?Math.max(4,4*Math.ceil(Math.max(...steps.map(x=>x[1]))/4)):Math.max(1,Math.ceil(Math.max(...steps.map(x=>x[3]))));
  const end=last[0], dx=800/59, points=steps.filter(x=>x[0]>end-60);
  let lines='',areas='',marks='',current='',start=0,prev;
  function flush(){
    if(!current)return;
    lines+=current;
    areas+=current+'L'+prev.x+' 120H'+start+'Z';
    current='';
  }
  for(const s of points){
    const x=Math.round((s[0]-end+59)*dx*10)/10, y=+(120-120*s[series]/hi).toFixed(2);
    if(!prev || s[0]!==prev.t+1) flush();
    if(!current){start=x;marks+='<circle cx="'+x+'" cy="'+y+'" r="2" fill="var(--a)"/>';}
    current+=(current?'L':'M')+x+' '+y;
    prev={x,y,t:s[0]};
  }
  flush();
  const ticks=[0,1,2,3,4];
  const acoperire=series===2?points.map((s,i)=>((i&&s[0]===points[i-1][0]+1)?'L':'M')+((s[0]-end+59)*dx).toFixed(2)+' '+(120-120*s[1]/hi).toFixed(2)).join(''):'';
  show('graph','<div class="plot"><svg role="img" aria-label="'+esc(series===2?'Piețe cu date noi pe secundă':'Durata verificării în milisecunde')+'" viewBox="0 0 800 120" preserveAspectRatio="none">'+
    '<defs><linearGradient id="fade" x2="0" y2="1"><stop stop-color="#1989f5" stop-opacity=".29"/><stop offset="1" stop-color="#1989f5" stop-opacity=".01"/></linearGradient></defs>'+
    '<path d="'+ticks.map(t=>'M0 '+t*30+'H800').join('')+'" stroke="#d7dde6" stroke-dasharray="3 4" fill="none"/>'+
    '<path d="'+acoperire+'" stroke="#36b99b" stroke-width="2.4" fill="none" vector-effect="non-scaling-stroke"/>'+
    '<path d="'+areas+'" fill="url(#fade)"/><path d="'+lines+'" fill="none" stroke="var(--a)" stroke-width="2.3" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>'+marks+
    '<circle cx="800" cy="'+prev.y+'" r="4" fill="var(--a)"/></svg>'+
    ticks.map(t=>'<span class="axis" style="top:'+t*25+'%">'+num(hi*(4-t)/4,hi%4!==0?2:0)+'</span>').join('')+'</div>'+
    '<div class="axis x">'+ticks.map(t=>'<span>'+time(end-Math.round(59*(4-t)/4))+'</span>').join('')+'</div>');
}
let istoricPlaca=[];
function graficPlaca(g,acum){
  if(g.ts && g.vram_folosit_mb!=null && g.ts<=acum+2 && g.ts> (istoricPlaca.at(-1)?.ts||0))istoricPlaca.push(g);
  istoricPlaca=istoricPlaca.filter(x=>x.ts>=acum-180);
  if(istoricPlaca.length<2)return note('Istoric GPU · așteptăm două citiri distincte');
  const v=istoricPlaca.map(x=>x.vram_folosit_mb), min=Math.min(...v), max=Math.max(...v);
  const traseu=(culoare,functie)=>{
    let ultim=0;
    const d=istoricPlaca.map(g=>{
      const y=functie(g);if(y==null){ultim=0;return ''}
      const pas=(ultim && g.ts-ultim<=9?'L':'M')+Math.min(360,360+2*(g.ts-acum)).toFixed(1)+' '+(46-42*y).toFixed(2);
      ultim=g.ts;return pas;
    }).join('');
    return '<path d="'+d+'" stroke="'+culoare+'" stroke-width="1.8" fill="none" vector-effect="non-scaling-stroke"/>';
  };
  return '<svg viewBox="0 0 360 50" role="img" aria-label="Încărcarea GPU și memoria video ocupată în ultimele trei minute" style="width:100%;height:50px" preserveAspectRatio="none"><path d="M0 4H360M0 25H360M0 46H360" stroke="var(--edge)" stroke-dasharray="4 4"/>'+
    traseu('#26bc92',g=>g.util==null?null:g.util/100)+traseu('#518ff8',g=>min===max ? .5 : (g.vram_folosit_mb-min)/(max-min))+
    '</svg>'+note('3 min · verde GPU 0–100% · albastru VRAM '+num(min)+(min===max?' constant':'–'+num(max))+' MiB');
}
function machine(p){
  const r=p.pc, g=r.gpu||{};
  txt('cores',r.nuclee?num(r.nuclee)+' nuclee logice':'Fără citire');
  const meter=(name,v,label,extra)=>'<div class="meter"><div class="line"><b>'+name+'</b><span class="muted">'+esc(extra)+'</span><b class="right">'+esc(label)+'</b></div>'+
     '<div class="track"><i style="width:'+Math.min(100,Math.max(0,Number(v)||0))+'%"></i></div></div>';
  show('meters',meter('CPU',r.cpu,r.cpu==null?'—':num(r.cpu,1)+'%',r.proces==null?'':'Pascal '+num(r.proces,1)+'%')+
    meter('RAM',r.ram?100*r.ocupat/r.ram:0,r.ram?num(r.ocupat,1)+' / '+num(r.ram,1)+' GiB':'—',r.rss==null?'':'Pascal '+num(r.rss,2)+' GiB')+
    meter('GPU',g.util,g.util==null?'—':num(g.util)+'%',g.temp==null?'':num(g.temp)+' °C')+
    meter('VRAM',g.vram_total_mb?100*g.vram_folosit_mb/g.vram_total_mb:0,g.vram_folosit_mb==null?'—':num(g.vram_folosit_mb)+' / '+num(g.vram_total_mb)+' MiB',''));
  show('machine',note((g.model?g.model+' · '+time(g.ts)+(p.ts-g.ts>12?' · citire veche':''):'GPU indisponibil')+' · '+num(r.disc,1)+' GiB liberi')+
    note('Pascal · proces principal · '+num(r.fire)+' fire · GPU la 3 s')+graficPlaca(g,p.ts));
}
function learning(p){
  // [audit §6] ce se execută, ce așteaptă date, ultima învățare confirmată, următorul termen și motivul întârzierii
  const v=p.invatare||{};
  const ult=v.termen?when(v.termen)+' · '+num(v.antrenate)+' antrenate'+(v.fara_date?' · '+num(v.fara_date)+' fără date':'')+(v.nasteri?' · '+num(v.nasteri)+' variante noi':''):'încă niciun termen';
  const motiv=v.amanat||v.asteapta||'';
  const m=v.marime_m15;
  const rows=[['Generația de 6 h',ult],['Următorul termen',v.urmator?when(v.urmator):'—',motiv?'Așteaptă: '+motiv:''],
    ['Creiere în concurs / de control',(v.concurenti??'—')+' / '+(v.martori??'—')]];
  const sp=v.spot;
  if(sp)rows.push(['Spot (doar observare)',num(sp.piete)+' piețe',(num(sp.legate)+' legate de derivate · '+num(sp.invatat)+' exemple învățate'+(sp.interval>1?' · rărit la '+sp.interval+' s':'')+(sp.eroare?' · '+sp.eroare:''))]);
  const pt=sp&&sp.portofoliu;
  if(pt)rows.push(['Portofoliu spot (simulare)',num(pt.deschise)+' deschise',num(pt.inchise)+' închise · net '+num(pt.net_usd,2)+' USD după '+num(pt.taxe_usd,2)+' USD taxe · fără levier, numai LONG']);
  const cs=v.cercetare;
  if(cs)rows.push(['Cercetare pe istoric',num(cs.experimente)+' experimente',num(cs.cpu_ore,1)+' ore de procesor · '+num(cs.promitatoare)+' variante promițătoare (încă de confirmat pe date noi)'+(cs.lucratori?' · '+cs.lucratori+'/'+cs.maxim+' lucrători, aleși de AI'+(cs.decizie?' ('+cs.decizie+')':''):'')+(cs.calculat?' · '+when(cs.calculat):'')]);
  if(m)rows.push(['Mărimea pozițiilor aleasă de AI','×'+num(m.k,2),(m.motiv||'')+(m.varsta_s!=null?' · calculat '+acum(m.varsta_s)+(m.varsta_s>172800?', deci vechi':''):'')]);
  show('learn',stats(rows));
}
function debit31(p){
  const v=p.cercetare31||{}, pasi=p.pasi||[], ultim=pasi.at(-1), proaspat=p.activ&&ultim&&p.ts-ultim[0]<=4;
  const sec=pasi.filter(x=>x[0]>p.ts-60), nr=sec.reduce((a,x)=>a+x[2],0), pc=p.pc||{}, gpu=pc.gpu||{};
  const box=(label,val)=>'<div><small>'+label+'</small><b>'+esc(val)+'</b></div>';
  const r=p.rapid||{}, recent=r.ts&&p.ts-r.ts<=4, exemple=Object.entries(r.exemple||{});
  const urm=recent&&!r.eroare?'<div class="instant31"><b>Următoarea mișcare · studiu</b> '+num(r.noi)+' mișcări noi · '+num(r.active)+' prognoze active · '+num(r.verificate)+' verificate · Brier '+num(r.brier,4)+' (reper 0,2500)'+
    (r.ferme?' · medie indicativă '+num(r.net_pb,2)+' pb după costuri pe '+num(r.ferme)+' estimări cu probabilitate ≥ 60%':'')+
    '<small>'+exemple.map(([k,v])=>esc(k)+' '+(v===.5?'echilibru':(v>.5?'↑ ':'↓ ')+num(Math.max(v,1-v)*100,1)+'%')).join('　')+' · prima schimbare observată în maximum 60 s</small></div>':
    '<div class="instant31">Următoarea mișcare · '+esc(r.eroare||'în așteptarea cotațiilor noi')+'</div>';
  const flux=p.fluxuri||{}, sp=flux.spot||{}, st=flux.stiri||{}, ft=flux.futures||{}, lot=sp.pasi||[];
  const secSpot=lot.filter(x=>x[0]>p.ts-60), nrSpot=secSpot.reduce((a,x)=>a+x[2],0);
  const c=p.control||{}, varsta=p.tic?p.ts-p.tic:null, m=v.tendinte||{};
  const gpuVechi=gpu.ts&&p.ts-gpu.ts>12, citire=gpuVechi?' · vechi':'';
  const surse='<div class="instant31"><b>Kraken Futures</b> '+num(nr)+' cotații noi în 60 s · '+num(ft.prognoze)+' estimări la 1 h　'+
    '<b>Kraken Spot</b> '+num(nrSpot)+' cotații noi în 60 s · '+num(sp.prognoze)+' estimări la 1 h · ultimul pas '+time(lot.at(-1)?.[0])+
    '<small>Știri · '+(st.ts?num(st.noi)+' noi și '+num(st.corectii)+' corectate în lotul de la '+time(st.ts):'așteptăm prima indexare')+
    (flux.colectare?.ts?' · ultima colectare '+time(flux.colectare.ts):'')+(flux.qwen?.stare?' · Qwen în evaluare · '+esc(flux.qwen.stare)+' · '+num(flux.qwen.analizate||0)+' comparate · '+num(flux.qwen.diferente||0)+' dezacorduri':'')+' · Analiză pe toate clasele · '+num(m.active)+' estimări la următoarea citire · '+num(m.n)+' verificate</small></div>';
  show('debit31',box('Control poziții',varsta==null?'Pornire':num(varsta,1)+' s în urmă')+
    box('Verificate · Futures',proaspat?num(ultim[1])+' piețe':'În așteptare')+
    box('Istoric recuperat',v.bare==null?num(v.istorice)+' serii':num(v.bare)+' bare')+
    box('Învățare online',num(p.actualizari)+' exemple')+box('CPU · GPU'+citire,(pc.cpu==null?'—':num(pc.cpu)+'%')+' · '+(gpu.util==null?'—':num(gpu.util)+'%'))+
    box('VRAM'+citire,gpu.vram_folosit_mb==null?'Aștept citirea':num(gpu.vram_folosit_mb)+' / '+num(gpu.vram_total_mb)+' MiB')+
    box('Control · p95',c.p95_s==null?'Se măsoară':num(c.p95_s,2)+' s')+
    box('Rețea · runda '+num(v.ciclu||v.runda),v.stare||'Se inițializează')+
    surse+urm+'<p>Albastru · Futures　Verde · Spot　Portocaliu · știri indexate. Un punct de piață grupează până la 10 cotații. Legăturile interne ilustrează etapele, fără a număra mesaje individuale.</p>');
}
let port32=null,cerere32=false,citit32=0;
function compara32(d){
  const box=$('calibrare32');
  if(!box)return;
  box.hidden=false;
  if(!d || d.eroare || !d.short || !d.long){
    txt('titluCalibrare32',d?.eroare?'Prognoze · evaluare indisponibilă, reîncerc automat':'Prognoze · calculez rezultatele după costuri');
    show('detaliiCalibrare32','');
    return;
  }
  const bani=v=>signed(v,2)+' USD';
  const rand=(n,v)=>'<div><span>'+esc(n)+'</span><strong>'+esc(v)+'</strong></div>';
  const sectiune=(n,t)=>{
    let rez=rand('Estimare cumulată',bani(t.prognozat))+rand('Net înregistrat',bani(t.net));
    if(t.examene){
      rez+=rand('Eroare medie absolută',num(t.eroare_pb,1)+' → '+num(t.ajustat_pb,1)+' pb')+
        rand('Închideri comparate',num(t.examene)+' din '+num(t.ore_test)+' ore')+
        rand('Net pe lotul comparat',bani(t.net_test))+
        rand('Net dacă păstram doar estimările pozitive',t.pastrate?bani(t.net_pas):'Nicio selecție')+
        rand('Câștiguri omise / pierderi evitate',num(t.castiguri_omise)+' / '+num(t.pierderi_evitate));
    }
    const actual=t.corectie_pb==null?'Așteaptă date · '+num(t.ore)+' din 8 ore eligibile':'Ajustare în studiu · '+signed(t.corectie_pb,1)+' pb';
    return '<section><h3>'+n+' · '+num(t.cazuri)+' închideri</h3>'+rez+'<p>'+esc(actual)+'</p></section>';
  };
  txt('titluCalibrare32','Prognoză și rezultat net · '+num(d.short.cazuri+d.long.cazuri)+' închideri · studiu');
  show('detaliiCalibrare32','<div class="pereche32">'+sectiune('Scădere',d.short)+sectiune('Creștere',d.long)+'</div>'+
    '<p>Intrări cu avantaj estimat și costuri înregistrate din ultimele 30 de zile. Fiecare oră are aceeași pondere la învățare. Săgeata arată eroarea înainte și după ajustare. 100 pb înseamnă 1%. Studiul nu trimite ordine. Calcul la '+esc(time(d.ts))+'.</p>');
}
function rezumatLevier(d){
  if(!d.leviere)return '';
  const lot=Object.entries(d.leviere).map(([v,n])=>n+' la '+num(Number(v))+'×').join(', ');
  const a=d.alocare||{},frane=[['long','creștere'],['short','scădere']].filter(([k])=>a[k]?.recent?.frana).map(([,s])=>s);
  return 'Levier automat la intrări noi · '+(d.adaptive===1?'o poziție adaptivă':num(d.adaptive)+' poziții adaptive')+(lot?' · toate pozițiile deschise, '+lot:'')+
    ' · marjă estimată la intrare '+num(d.garantie,2)+' USD.'+
    (d.abatere!=null&&Math.abs(d.abatere)<=.01?' Numerar reconciliat.':'')+
    (frane.length?' Expunere redusă pe '+frane.join(' și ')+'.':'')+
    (a.marite!=null?' Ultima selecție · '+num(a.marite)+' majorate, '+num(a.reduse)+' reduse.':'');
}
function impact32(){
  if(!port32)return;
  const m=Number($('scara32').value),v=port32.notional*m;
  const net=port32.net;
  show('impact32','<p>La '+num(v,2)+' USD valoare totală, o mișcare de ±1% față de intrări ar fi însemnat ±'+num(v*.01,2)+' USD brut, dacă toate pozițiile se mișcau simultan în favoarea sau împotriva lor.</p>'+
    (net==null?'':'<p>La aceeași scară, rezultatul celor '+num(port32.confirmate)+' închideri confirmate ar fi fost <b>'+signed(net*m,2)+' USD</b> net, cu costuri proporționale.</p>')+
    '<small>Exercițiu de sensibilitate. Nu trimite ordine și nu modifică levierul. Exclude acoperirea BTC, modificarea lichidității, cerințele de marjă și lichidarea forțată.</small>');
}
if($('scara32'))$('scara32').onchange=impact32;
async function expunere32(p){
  if(!$('expunere32'))return;
  $('expunere32').hidden=!!demo||p.mod!=='simulare'||!p.editie;
  if($('expunere32').hidden||page!=='monitor'||cerere32||Date.now()-citit32<15000)return;
  cerere32=true;citit32=Date.now();
  try{
    const d=await get('monitor/portofoliu',18000);
    port32=d;
    compara32(d.calibrare);
    txt('rezumatExpunere',(d.pozitii.length===1?'O poziție deschisă · ':num(d.pozitii.length)+' poziții deschise · ')+num(d.notional,2)+' USD la intrare · '+(d.net==null?'în verificare':signed(d.net,2)+' USD net la ultimele '+num(d.confirmate)+' închideri'));
    const a=d.alocare||{};
    txt('indicatii32',rezumatLevier(d)+' Calcul la '+time(d.ts)+' · expunere la intrare / capital '+(d.levier_intrari==null?'—':num(d.levier_intrari,3)+'×')+
        (a.baza==null?' · se așteaptă prima selecție.':' · risc de bază '+num(a.baza,2)+' USD pe loc · semnale după stres '+num(a.eligibile)+' · doar la studiu '+num(a.virtuale)+'.')+
        (Math.abs(d.abatere)>.01?' Diferență de registru '+signed(d.abatere,4)+' USD. Creșterea automată a riscului este suspendată.':''));
    impact32();
  }catch{txt('rezumatExpunere','Portofoliu · citire întârziată, reîncerc automat')}
  finally{cerere32=false}
}
function updatePulse(){
  const p=pulse;
  if(!p)return;
  expunere32(p);
  if($('fereastra26')){
    const f=p.fluxuri?.futures,s=p.fluxuri?.spot;
    const lipsesc=[f?.emis&&f.prognoze===0?'Futures':'',s?.emis&&s.prognoze===0?'Spot':''].filter(Boolean);
    $('fereastra26').hidden=!lipsesc.length;
    if(lipsesc.length)txt('fereastra26','M26 · '+lipsesc.join(' și ')+' · Fără prognoze eligibile. Pentru fiecare piață sunt necesare minimum 45 de minute valide din ultima oră, o referință de preț și un spread recent. Cercetarea E2 este măsurată separat.');
  }
  if(p.editie && $('editie')){
    txt('editie',p.editie==='M32-E2.8'?p.editie:'Reîncarcă pagina');
    $('editie').title='Motor '+p.editie+' · interfață M32-E2.8 · '+location.host;
  }
  badge('mode',demo?'Date sintetice':p.mod==='simulare'?'Simulare':p.mod==='real'?'Bani reali':'Mod necunoscut',p.mod==='real'?'down':'');
  txt('clock',time(p.ts));
  const diag=p.fluxuri?.diagnostic;
  if($('ritm32')){
    const e=p.e2||{},gr=e.orizonturi||{},n=Object.values(gr).reduce((a,v)=>a+(v.n||0),0);
    $('ritm32').hidden=!e.ts;
    if(e.ts){
      txt('status32','Cercetare E2 · '+(p.ts-e.ts>120?'Date întârziate':e.stare)+' · '+num(e.piete)+' piețe · '+num(n)+' exemple mature pe orizonturi · '+time(e.ts));
      show('lectii32',[5,15,60].map(h=>{
        const z=gr[h]; if(!z) return '';
        return '<p><b>'+h+' minute</b> · '+num(z.runde)+' actualizări · '+num(z.n)+' exemple mature · direcție corectă '+(z.notate?pct(z.Corecte/z.notate):'în așteptare')+' · '+num(z.profitabile)+' din '+num(z.selectii)+' selecții virtuale pozitive · net mediu '+(z.selectii?num(z.net_pb/z.selectii,2)+' pb':'—')+' · '+num(z.necunoscute)+' fără preț · '+num(z.fara_finantare)+' cu finanțare incompletă.</p>';
      }).join('')+'<p class="muted">Studii independente la 5, 15 și 60 de minute. Decizia se înregistrează înainte de rezultat, cu intrare după un minut. Costuri estimate din bid/ask, comisioane, alunecare și finanțarea observată. Nicio comandă către cont.</p>');
    }
  }
  txt('engine','Motor · '+(p.etapa||'—')+' · '+(p.stop?'stop total':p.pauza?'pauză':p.pornit?(p.mod==='simulare'?'simulare activă':'tranzacționare activată'):'intrări dezactivate')+' · control poziții '+time(p.tic)+(p.control?.p95_s!=null?' · interval p95 '+num(p.control.p95_s,2)+' s · maxim '+num(p.control.maxim_s,2)+' s · ultimele '+num(Math.min(150,p.control.cicluri-1))+' intervale':'')+(p.control?.masurari_in_asteptare?' · arhivare în așteptare '+num(p.control.masurari_in_asteptare):'')+(p.control?.eroare_masurare?' · arhivare în reîncercare la '+p.control.eroare_masurare:'')+(p.control?.reincercari_masurare?' · reîncercări arhivare '+num(p.control.reincercari_masurare):'')+(p.integritate?.stare?' · Integritate '+p.integritate.stare+' · registre '+(p.integritate.baza||'în verificare'):'')+(diag?.durata?' · ultimul blocaj '+num(diag.durata,1)+' s la '+time(diag.ts):''));
  const ac=p.fluxuri?.academie||{};
  if(ac.stare) $('engine').textContent+=' · Academia · '+ac.stare+' la '+time(ac.ts)+(ac.secunde!=null?' · '+num(ac.secunde,1)+' s · '+num(ac.bare)+' bare noi · '+num(ac.prognoze)+' prognoze · '+num(ac.scoruri)+' evaluări':'');
  const qw=p.fluxuri?.qwen||{};
  const qtext=qw.stare?'Qwen · '+qw.stare+' · '+num(qw.analizate||0)+' comparate, '+num(qw.diferente||0)+' dezacorduri, '+num(qw.erori||0)+' excluse · fără ordine':'';
  show('jobs',icon('monitor')+'<b>Activități raportate</b><span>'+esc([p.activ?'Observator M26':'',qtext,...p.sarcini].filter(Boolean).join('  ·  ')||'Niciun proces raportat')+'</span><a class="right" href="#modele">Ce învață AI-ul '+icon('arrow')+'</a>');
  if(page==='vizual')debit31(p);
  if(page!=='monitor')return;
  const last=p.pasi.at(-1), active=p.activ && last && p.ts-last[0]<=4 && !p.eroare;
  const stage=p.eroare?'Eroare':!p.activ?(p.configurat?'În așteptare':'Dezactivat'):!last?'Așteaptă date':!active?'Întârziere':last[2]?'Verifică piețele':'Fără cotații noi';
  badge('observer',stage,active&&last[2]?'up':'warn');
  show('reading','<strong>'+(last?(series===2?num(last[2]):num(last[3],2)+' ms'):'—')+'</strong><span>'+
    (series===2?'cu date noi din '+num(last?.[1])+' urmărite · verde = total urmărit':'durata ultimului pas')+'</span><span class="right">'+
    (series===2?num(last?.[3],2)+' ms / pas':num(last?.[2])+' cotații noi')+' · ultimele 60 s</span>');
  graph(p);
  show('steps',stats([['Ultimul pas',time(last?.[0])],['Prognoză la 1 h',time(p.emis)],
    ['Ultima învățare',time(p.invatat)],['Exemple învățate',num(p.actualizari)]]));
  $('steps').children[3].title='Ultima actualizare a modelului la '+when(p.invatat);
  learning(p);
  machine(p);
}
// [Statistici] prima pagină: evoluția direcției, vocile acum vs. ieri, rezultatul și capitalul pe zile, eroarea prognozelor
let statsT=0;
function linie(vals,{min,max,ref,culoare='var(--a)',h=70}={}){
  const v=vals.filter(Number.isFinite);
  if(v.length<2)return '<div class="muted small">prea puține zile</div>';
  const lo=min??Math.min(...v), hi=max??Math.max(...v), span=(hi-lo)||1, W=300;
  const pts=vals.map((x,i)=>Number.isFinite(x)?[i*W/(vals.length-1),h-4-(x-lo)/span*(h-8)]:null).filter(Boolean);
  const r=Number.isFinite(ref)?'<line x1="0" x2="'+W+'" y1="'+(h-4-(ref-lo)/span*(h-8))+'" y2="'+(h-4-(ref-lo)/span*(h-8))+'" stroke="var(--edge)" stroke-dasharray="4 4"/>':'';
  const u=pts[pts.length-1];
  return '<svg viewBox="0 0 '+W+' '+h+'" preserveAspectRatio="none" class="mini">'+r+'<polyline fill="none" stroke="'+culoare+'" stroke-width="2" vector-effect="non-scaling-stroke" points="'+pts.map(p=>p.join(',')).join(' ')+'"/></svg>'+
    '<div class="mini-ax"><span>min '+num(Math.min(...v),v.every(x=>Math.abs(x)<10)?3:1)+'</span><span>max '+num(Math.max(...v),v.every(x=>Math.abs(x)<10)?3:1)+'</span></div>';
}
function bare(vals,h=70){
  const v=vals.filter(Number.isFinite); if(!v.length)return '<div class="muted small">fără tranzacții închise</div>';
  const m=Math.max(...v.map(Math.abs))||1, W=300, w=W/vals.length;
  return '<svg viewBox="0 0 '+W+' '+h+'" preserveAspectRatio="none" class="mini"><line x1="0" x2="'+W+'" y1="'+h/2+'" y2="'+h/2+'" stroke="var(--edge)"/>'+
    vals.map((x,i)=>{if(!Number.isFinite(x))return '';const hh=Math.abs(x)/m*(h/2-3);return '<rect x="'+(i*w+1)+'" width="'+Math.max(1,w-2)+'" y="'+(x>=0?h/2-hh:h/2)+'" height="'+hh+'" fill="'+(x>=0?'var(--ok,#1a7f37)':'var(--bad,#c62828)')+'"/>'}).join('')+'</svg>';
}
function card(titlu,valoare,sub,grafic){
  if(valoare==='—')return '<div class="scard gol"><small>'+esc(titlu)+'</small><small class="muted">încă fără date · '+sub+'</small></div>';   // fără căsuțe goale mari
  return '<div class="scard"><small>'+esc(titlu)+'</small><b>'+valoare+'</b>'+grafic+'<small class="muted">'+sub+'</small></div>'}
// Graficul mare al direcției: axă cu procente, linia de 50%, câte un punct cu valoare pe zi, verde peste 50% și roșu sub.
const PUTINE=20;   // sub atâtea rezultate într-o zi, procentul nu spune nimic: ziua apare gri, cu numărul ei, fără să tragă scara și linia
function graficDirectie(zile,ref=50,nota='Linia întreruptă = 50% (cât ai nimeri dând cu banul). Punct verde = zi peste 50%, roșu = zi sub 50%.'){
  const z=zile.filter(x=>Number.isFinite(x.corect_pct)); if(!z.length)return '<p class="muted">Încă nu există decizii verificate.</p>';
  const ing=innerWidth<700, lat=innerWidth>=1500, W=ing?360:lat?900:640,H=ing?230:lat?290:210,st=40,dr=26,sus=22,jos=30, mic=x=>Number.isFinite(x.n)&&x.n<PUTINE, mari=z.filter(x=>!mic(x)), v=(mari.length?mari:z).map(x=>x.corect_pct);
  const lo=Math.max(0,Math.min(40,Math.floor((Math.min(...v,ref)-3)/5)*5)), hi=Math.min(100,Math.max(60,Math.ceil((Math.max(...v,ref)+3)/5)*5));
  const X=i=>z.length===1?(st+W-dr)/2:st+i*(W-st-dr)/(z.length-1), Y=p=>sus+(hi-Math.max(lo,Math.min(hi,p)))/(hi-lo)*(H-sus-jos);
  let g='';
  for(let p=lo;p<=hi;p+=(hi-lo)>40?10:5)g+='<line x1="'+st+'" x2="'+(W-dr)+'" y1="'+Y(p)+'" y2="'+Y(p)+'" class="grila"/><text x="'+(st-6)+'" y="'+(Y(p)+4)+'" text-anchor="end" class="ax">'+p+'%</text>';
  g+='<rect x="'+st+'" y="'+Y(hi)+'" width="'+(W-st-dr)+'" height="'+(Y(ref)-Y(hi))+'" class="zona-buna"/><line x1="'+st+'" x2="'+(W-dr)+'" y1="'+Y(ref)+'" y2="'+Y(ref)+'" class="ref"/>';
  if(mari.length>1)g+='<polyline fill="none" class="lin" points="'+z.map((x,i)=>mic(x)?'':X(i)+','+Y(x.corect_pct)).filter(Boolean).join(' ')+'"/>';
  const pas=Math.max(1,Math.ceil(z.length/(ing?4:10)));
  z.forEach((x,i)=>{if(mic(x)){const k=Math.round(x.n*x.corect_pct/100);g+='<circle cx="'+X(i)+'" cy="'+Y(ref)+'" r="4" class="putine"><title>'+esc(x.zi)+': '+num(k)+' din '+num(x.n)+', prea puține pentru un procent</title></circle><text x="'+X(i)+'" y="'+(Y(ref)-9)+'" text-anchor="middle" class="ax">'+num(k)+' din '+num(x.n)+'</text><text x="'+X(i)+'" y="'+(H-10)+'" text-anchor="middle" class="ax">'+esc(String(x.zi).slice(8,10)+'.'+String(x.zi).slice(5,7))+'</text>';return}
    const bun=x.corect_pct>=ref, et=i%pas===0||i===z.length-1;
    g+='<circle cx="'+X(i)+'" cy="'+Y(x.corect_pct)+'" r="'+(i===z.length-1?6:4)+'" class="'+(bun?'pb':'pr')+'"><title>'+esc(x.zi)+': '+num(x.corect_pct,1)+'% din '+num(x.n)+'</title></circle>';
    if(et)g+='<text x="'+X(i)+'" y="'+(Y(x.corect_pct)-9)+'" text-anchor="middle" class="val '+(bun?'b':'r')+'">'+num(x.corect_pct,0)+'%</text><text x="'+X(i)+'" y="'+(H-10)+'" text-anchor="middle" class="ax">'+esc(String(x.zi).slice(8,10)+'.'+String(x.zi).slice(5,7))+'</text>'});
  return '<svg viewBox="0 0 '+W+' '+H+'" class="gdir" role="img" aria-label="Direcția calculată corect pe zile, față de 50%">'+g+'</svg>'+
    '<small class="muted">'+nota+(z.some(mic)?' Zilele cu mai puțin de '+PUTINE+' tranzacții apar gri, cu numărul lor, fără procent.':'')+'</small>';
}
function erou(d,L){
  // „Direcția corectă” în înțelesul proprietarului: câte dintre tranzacțiile închise au ieșit pe plus.
  const rez=L(d.rezultat), cap=L(d.capital), dir=L(d.directie);
  const n=rez.reduce((a,x)=>a+(x.tranzactii||0),0), ok=rez.reduce((a,x)=>a+(x.castigatoare??Math.round((x.tranzactii||0)*(x.castigatoare_pct||0)/100)),0), pct=n?100*ok/n:null;
  const plus=rez.reduce((a,x)=>a+(x.suma_castiguri||0),0), minus=-rez.reduce((a,x)=>a+(x.suma_pierderi||0),0), net=rez.reduce((a,x)=>a+(x.net_usd||0),0);
  const zero=rez.reduce((a,x)=>a+(x.zero||0),0), excl=rez.reduce((a,x)=>a+(x.excluse_jurnal||0),0), pierd=n-ok-zero;
  const cm=ok?plus/ok:null, pm=pierd?minus/pierd:null;
  const prag=cm!=null&&pm!=null&&cm+pm>0?100*(n-zero)/n*pm/(cm+pm):null;
  const stare=!n?['neutru','fără episoade verificabile']:net>0?['bun','net pozitiv']:net<0?['rau','net negativ']:['neutru','rezultat zero'];
  const nd=dir.reduce((a,x)=>a+(x.n||0),0), pd_=nd?100*dir.reduce((a,x)=>a+(x.n||0)*(x.corect_pct||0)/100,0)/nd:null, c1=cap[cap.length-1]?.capital, c0=cap[0]?.capital;
  const kpi=(t,v,s,cls)=>'<div class="kpi"><small>'+t+'</small><b class="'+(cls||'')+'">'+v+'</b><small class="muted">'+s+'</small></div>';
  show('hero','<div class="erou-sus"><div><small>Episoade închise pe plus în registru · '+esc(d.mod||'')+' · ultimele '+num(d.zile||rez.length)+' zile</small>'+
      '<div class="erou-nr"><b class="'+stare[0]+'">'+(pct==null?'—':num(pct,1)+'%')+'</b><span class="eticheta '+stare[0]+'">'+stare[1]+'</span></div>'+
      '<small class="muted">'+(n?num(ok)+' pe plus, '+num(pierd)+' pe minus, '+num(zero)+' la zero din '+num(n)+' episoade':'Fără rezultate disponibile')+
        ' · excluse cu jurnal incomplet '+num(excl)+(prag==null?'':' · prag retrospectiv '+num(prag,1)+'%')+
        ' · toate strategiile din acest mod, fără acoperire. Include finanțarea înregistrată până la citire.</small></div>'+
    '<div class="erou-kpi">'+kpi('Net pe episoade',n?(net>=0?'+':'')+num(net,2)+' USD':'—','După costurile înregistrate',!n?'neutru':net>=0?'bun':'rau')+
      kpi('Câștig mediu / pierdere medie',cm!=null&&pm!=null?num(cm,2)+' / '+num(pm,2)+' USD':'—',cm!=null&&pm!=null?(cm>=pm?'câștigurile sunt mai mari decât pierderile':'pierderile sunt mai mari decât câștigurile'):'apare după primele câștiguri și pierderi',cm!=null&&pm!=null?(cm>=pm?'bun':'rau'):'')+
      kpi('Direcția la 6 ore, votul vocilor',pd_!=null?num(pd_,1)+'%':'—',pd_!=null?'corectă în '+num(d.zile||dir.length)+' zile, din '+num(nd)+' prognoze verificate (50% = la întâmplare)':'apare după primele verificări',pd_==null?'':pd_>50?'bun':'rau')+'</div></div>'+
    graficDirectie(rez.map(x=>({zi:x.zi,corect_pct:x.castigatoare_pct,n:x.tranzactii})),prag??50,
      prag==null?'Procent pe zile (o zi începe la '+oraZi()+'). Linia de 50% este doar un reper.':'Procent pe zile (o zi începe la '+oraZi()+'). Linia folosește câștigul, pierderea și proporția de rezultate zero din perioada afișată.'));
}

// [Tipare §8] secțiunea „decizii” din „Ce merită tranzacționat?”: rânduri selectabile (clic = dovezile), filtre păstrate între reîmprospătări
window.cmSel=window.cmSel||{g:'',s:'',n:'12'};
window.cmF=function(){const g=(document.getElementById('cmG')||{}).value||'',s=(document.getElementById('cmS')||{}).value||'',n=(document.getElementById('cmN')||{}).value||'12';window.cmSel={g:g,s:s,n:n};
  document.querySelectorAll('#cmTab tbody tr').forEach(tr=>{const ok=(g?tr.dataset.g===g:tr.dataset.g!=='ISTORIC')&&(!s||!tr.dataset.s||tr.dataset.s===s)&&(n==='toate'||tr.dataset.x!=='1');if(tr.classList.contains('cmD'))tr.style.display='none';else tr.style.display=ok?'':'none';});};
window.cmT=function(tr){const d=tr.nextElementSibling;if(d&&d.classList.contains('cmD'))d.style.display=d.style.display==='none'?'':'none';};
function cmDecizii(cm){
  const D=cm.decizii||{}, R=Array.isArray(D.randuri)?D.randuri:[], S=D.stare_date||{}, sel=window.cmSel||{g:'',s:''};
  const sg=v=>v==null?'—':(v>0?'+':'')+num(v,2), cl=v=>v>0?'up':v<0?'down':'';
  const ora=t=>t?new Date(t).toLocaleString('ro-RO',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}):'—';
  const ns={laborator:'Laborator R07',oglinda:'Oglindă',cercetare:'Cercetare'};
  const lim=sel.n==='toate'?1e9:12;
  const vis=(x,k)=>(sel.g?x.grup===sel.g:x.grup!=='ISTORIC')&&(!sel.s||x.studiu===sel.s)&&k<lim;
  const grupuri=['SIMULARE ÎN TIMP REAL','DATE INSUFICIENTE','ISTORIC'];
  let h='';
  grupuri.forEach(g=>{const v=R.filter(x=>x.grup===g);if(!v.length)return;
    h+='<tr data-g="'+g+'" style="'+((sel.g?sel.g===g:g!=='ISTORIC')?'':'display:none')+'"><td colspan="6" class="muted"><b>'+g+'</b> · '+num(v.length)+'</td></tr>';
    v.forEach((x,k)=>{const est=[x.estimare_pb==null?'—':sg(x.estimare_pb),x.cost_pb==null?'—':num(x.cost_pb,1),x.marja_prudenta_pb==null?'—':num(x.marja_prudenta_pb,1)].join(' / ');
      const dv=Object.entries(x.dovezi||{}).map(([k,y])=>esc(k)+' '+esc(typeof y==='number'?num(y,3):String(y))).join(' · ');
      h+='<tr data-g="'+esc(x.grup)+'" data-s="'+esc(x.studiu)+'" data-x="'+(k>=12?1:0)+'" onclick="cmT(this)" style="cursor:pointer;'+(vis(x,k)?'':'display:none')+'"><td>'+ora(x.ts)+'</td><td><b>'+esc(x.piata)+'</b><br><span class="small muted">'+esc(ns[x.studiu]||x.studiu)+' · '+esc(x.strategie)+'</span></td><td>'+esc(x.semnal)+'</td><td class="num">'+est+'</td><td>'+esc(x.alegere)+(x.motiv?'<br><span class="small muted">'+esc(x.motiv)+'</span>':'')+'</td><td class="'+cl(x.net_usd)+'">'+esc(x.rezultat)+(x.net_usd!=null?' '+sg(x.net_usd)+' USD':'')+(x.martor_usd!=null?'<br><span class="small muted">martor '+sg(x.martor_usd)+' USD</span>':'')+'</td></tr>'+
        '<tr class="cmD" style="display:none"><td colspan="6" class="small muted">'+(dv?'Dovezi: '+dv+'. ':'')+esc(x.nota||'')+'</td></tr>';});});
  const L=S.laborator||{}, O=S.oglinda||{}, er=(cm.erori||[]).concat(D.erori||[]);
  const opt=(v,t,c)=>'<option value="'+v+'"'+(c===v?' selected':'')+'>'+t+'</option>';
  return '<p class="small" style="margin:10px 0 4px"><b>Decizii</b> · filtre: <select id="cmG" onchange="cmF()">'+opt('','deciziile în timp real',sel.g)+grupuri.map(g=>opt(g,g,sel.g)).join('')+'</select> '+
    '<select id="cmS" onchange="cmF()">'+opt('','toate studiile',sel.s)+opt('laborator','Laborator R07',sel.s)+opt('oglinda','Oglindă',sel.s)+opt('cercetare','Cercetare',sel.s)+'</select> '+
    '<select id="cmN" onchange="cmF()">'+opt('12','ultimele 12 pe grupă',sel.n||'12')+opt('toate','toate',sel.n||'12')+'</select> · clic pe un rând = dovezile</p>'+
    '<style>#cmTab,#cmSum{table-layout:fixed;width:100%}#cmTab td,#cmTab th,#cmSum td,#cmSum th{white-space:normal;overflow-wrap:anywhere}</style>'+
    '<table class="vtab" id="cmTab"><colgroup><col style="width:8%"><col style="width:19%"><col style="width:6%"><col style="width:12%"><col style="width:25%"><col style="width:30%"></colgroup><thead><tr><th>Ora</th><th>Piața · strategie</th><th>Semnal</th><th class="num">Estimare / cost / marjă (pb)</th><th>Alegere · motiv</th><th>Rezultat</th></tr></thead><tbody>'+(h||'<tr><td colspan="6" class="muted">încă nicio decizie înghețată</td></tr>')+'</tbody></table>'+
    '<p class="small muted" style="margin:4px 0 0">Ultima decizie înghețată: laborator '+ora(L.ultima_decizie_ms)+', oglindă '+ora(O.ultima_decizie_ms)+' · ultima observație '+ora(L.ultima_observatie_ms)+' · ultima cotație folosită '+ora(L.ultima_cotatie_ms)+
    ' · vârsta datelor '+(S.varsta_datelor_s==null?'—':num(Math.round(S.varsta_datelor_s/60))+' min')+' · în maturizare: laborator '+num(L.in_maturizare||0)+', oglindă '+num(O.in_maturizare||0)+' · erori: '+(er.length?esc(er.join('; ')):'niciuna')+'</p>';
}
// Casetele late din „Statistici” (24.12): se vede titlul, conținutul se deschide la cerere, iar starea rămâne cum a lăsat-o omul.
const ORDINE_LATE=['Ce merită','Portofoliul de trend','Regula VWAP','Încasarea finanțării','Registrul oportunităților','Momentul sau','Laboratorul virtual','Laboratorul-oglindă','Selecția pe netul','Selecția intrărilor','Vocile','Unde sunt','De ce s-a','Mișcări mari','Lecții'];
const cuteDeschise=new Set((()=>{try{return JSON.parse(sessionStorage.getItem('ansambluDeschise')||'[]')}catch{return []}})());
$('stats').addEventListener('toggle',e=>{const k=e.target.dataset?.cuta;if(!k)return;cuteDeschise[e.target.open?'add':'delete'](k);try{sessionStorage.setItem('ansambluDeschise',JSON.stringify([...cuteDeschise]))}catch{}},true);
const cuta=x=>{
  const m=/^<div class="scard wide"><small>([\s\S]*?)<\/small>([\s\S]+)<\/div>$/.exec(x);if(!m)return x;
  const nume=/^(.*?)(?= — | · |: | \(|$)/.exec(m[1])[1], restul=m[1].slice(nume.length).replace(/^( — | · |: | )/,'');
  return '<details class="scard wide" data-cuta="'+nume+'"'+(cuteDeschise.has(nume)?' open':'')+'><summary><b>'+nume+'</b><small class="muted">'+restul+'</small></summary>'+m[2]+'</details>';
};
async function loadStats(force){
  if(page!=='monitor'||document.hidden)return;
  if(!force&&Date.now()-statsT<300000)return;
  statsT=Date.now();
  const [d,lc,tr,vw,fz,sl,sn,lv,lo,cm,ro,pv]=await Promise.all([get('monitor/statistici',5000).catch(()=>null),get('monitor/lectii',5000).catch(()=>null),get('monitor/trend',5000).catch(()=>null),get('monitor/vwap',5000).catch(()=>null),get('monitor/finantare',5000).catch(()=>null),get('monitor/selectie',5000).catch(()=>null),get('monitor/selectie_net',5000).catch(()=>null),get('monitor/laborator',5000).catch(()=>null),get('monitor/oglinda',5000).catch(()=>null),get('monitor/ce_merita',5000).catch(()=>null),get('monitor/oportunitati',5000).catch(()=>null),get('monitor/plan_pv',5000).catch(()=>null)]);
  if(!d){statsT=Date.now()-290000;return}
  if(d.se_calculeaza&&!d.rezultat){show('hero','<p class="muted">Statisticile se calculează acum pe toată baza de date (prima dată durează până la câteva minute). Pagina le afișează singură când sunt gata.</p>');statsT=Date.now()-280000;return}
  // registrele de trend și VWAP: dacă unul n-a răspuns la timp (pornire la rece), se recitește în 15 s, nu în 5 minute
  if(d.se_calculeaza||!lc||lc.se_calculeaza||lc.eroare_actualizare||!tr||!vw||tr.se_calculeaza||vw.se_calculeaza||!fz)statsT=Date.now()-285000;
  const L=a=>Array.isArray(a)?a:[];
  const dir=L(d.directie), rez=L(d.rezultat), cap=L(d.capital), m26=L(d.m26), voci=L(d.voci);
  const ult=dir[dir.length-1]||{};
  erou(d,L);
  const c=[];
  // [Tipare §8] „Ce merită tranzacționat?”: rezumatul tuturor studiilor, cu martorul fiecăruia și verdictul cu regulă fixă (numai citire)
  if(cm&&Array.isArray(cm.randuri)){
    const sg=v=>v==null?'—':(v>0?'+':'')+num(v,2), cl=v=>v>0?'up':v<0?'down':'';
    const ns={oglinda:'Oglindă',laborator:'Laborator R07',finantare:'Finanțare',m43_net:'M43-net',martor:'—'};
    const vc=v=>v==='candidat: de confirmat'?'up':v==='pierde'?'down':'muted';
    const rc=x=>'<tr><td><b>'+esc(x.nume)+'</b>'+(x.istoric?'<br><span class="small muted">istoric: '+esc(x.istoric)+'</span>':'')+'</td><td>'+esc(ns[x.studiu]||x.studiu)+'</td><td class="num">'+(x.mature==null?'—':num(x.mature))+'</td><td class="num '+cl(x.net_usd)+'">'+sg(x.net_usd)+'</td><td class="num '+cl(x.fata_de_martor_usd)+'">'+sg(x.fata_de_martor_usd)+(x.martor&&x.martor!=='—'?'<br><span class="small muted">vs '+esc(x.martor)+'</span>':'')+'</td><td class="num">'+(x.economie_neta_usd==null?'—':sg(x.evitat_usd)+' / '+sg(-x.ratat_usd))+'</td><td class="'+vc(x.verdict)+'">'+esc(x.verdict)+'</td></tr>';
    c.push('<div class="scard wide"><small>Ce merită tranzacționat? · toate studiile, pe rezultate mature, fiecare față de martorul lui · simulare cu cotații reale, bani virtuali</small>'+
      '<p style="margin:6px 0"><b>'+esc(cm.concluzie||'')+'</b></p>'+
      '<table class="vtab" id="cmSum"><colgroup><col style="width:34%"><col style="width:9%"><col style="width:7%"><col style="width:9%"><col style="width:11%"><col style="width:12%"><col style="width:18%"></colgroup><thead><tr><th>Strategie</th><th>Studiu</th><th class="num">Mature</th><th class="num">Net USD</th><th class="num">Față de martor</th><th class="num">Evitat / ratat</th><th>Verdict</th></tr></thead><tbody>'+
      cm.randuri.map(rc).join('')+'</tbody></table>'+
      cmDecizii(cm)+
      '<p class="small muted" style="margin:6px 0 0">Regula, fixată înainte: sub '+num((cm.regula||{}).min_episoade||100)+' rezultate mature (sau '+num((cm.regula||{}).min_zile||30)+' zile finale la finanțare) = „în colectare”; apoi net < 0 = „pierde”, net = 0 = „egal cu numerarul”, fără avantaj față de martor = „nu bate martorul”, altfel „candidat: de confirmat” (etapa următoare cere limite inferioare pozitive față de martor și față de numerar). Nimic nu se activează automat și nimic nu atinge contul principal.</p></div>');
  }
  // [22.12] registrul oportunităților: toate oportunitățile dinaintea alegerii, imediat / limită / numerar, cu levierul automat (numai citire)
  if(ro&&ro.ferestre){
    const F=ro.ferestre['de la T0']||{}, sg=v=>v==null?'—':(v>0?'+':'')+num(v,2), cl=v=>v>0?'up':v<0?'down':'', o=ro.oportunitati||[];
    const S=ro.sensuri, sr=k=>((S.propus_fata_de_maxim||{})[k]||{}), op=S?sr('opus'):{}, h1=S?(S.prima_cotatie_fata_de_ora||{}):{};
    const sensuriRO=S?'<p style="margin:6px 0"><b>Sensul propus de motor față de cel cu estimarea mai mare:</b> la fel '+num(sr('acord').n||0)+' · invers '+num(op.n||0)+' · egalitate '+num(sr('egalitate').n||0)+' · deschise în cont '+num(S.cu_pozitie_in_cont||0)+
      '<br>Unde diferă ('+num(op.perechi_cu_sens_propus||0)+' mature), mișcarea brută: sensul estimării '+sg(op.mijloc_sens_maxim_pe_perechi_pb)+' pb, sensul propus '+sg(op.mijloc_sens_propus_pe_perechi_pb)+' pb.'+
      '<br>Intrare la prima cotație față de începutul orei ('+num(h1.gata||0)+' mature): '+sg(h1.brut_prima_cotatie_pb)+' pb față de '+sg(h1.brut_deschiderea_orei_iesire_comuna_pb)+' pb.</p>':'';
    const rand=(nume,g)=>{g=g||{};const im=(g.imediat||{}).inchise||{}, li=(g.limita||{}).toate_intentiile||{}, mk=(g.limita||{}).scenariu_maker_2pb||{};
      return '<tr><td><b>'+nume+'</b></td><td class="num">'+num(g.oportunitati||0)+'</td><td class="num">'+num(im.n||0)+'</td><td class="num '+cl(im.net_mediu_pb)+'">'+sg(im.net_mediu_pb)+'</td><td class="num '+cl(li.net_mediu_pb)+'">'+sg(li.net_mediu_pb)+'<br><span class="small muted">umplute '+((g.limita||{}).umplute_pct==null?'—':num((g.limita||{}).umplute_pct,0)+'%')+'</span></td><td class="num '+cl(g.limita_minus_imediat_pb)+'">'+sg(g.limita_minus_imediat_pb)+'</td><td class="num '+cl(im.net_usd_cu_levier_automat)+'">'+sg(im.net_usd_cu_levier_automat)+'<br><span class="small muted">levier mediu '+(im.levier_mediu==null?'—':num(im.levier_mediu,2)+'×')+'</span></td><td class="num '+cl(mk.net_mediu_pb)+'">'+sg(mk.net_mediu_pb)+'</td></tr>';};
    c.push('<div class="scard wide"><small>Registrul oportunităților · toate oportunitățile dinaintea alegerii (și cele refuzate) · aceleași semnale: intrare la piață, ordin limită, numerar · simulare, bani virtuali</small>'+
      '<p style="margin:6px 0"><b>'+num(o[0]||0)+' oportunități</b> · '+num(o[1]||0)+' cu estimare pozitivă · levierul automat: 0 la estimare negativă, estimare / 50 pb, plafonat la levierul tău maxim</p>'+
      '<style>#roTab{table-layout:fixed;width:100%}#roTab td,#roTab th{white-space:normal;overflow-wrap:anywhere}</style>'+
      '<table class="vtab" id="roTab"><thead><tr><th>Grupă</th><th class="num">Oportunități</th><th class="num">Mature</th><th class="num">La piață, net pb</th><th class="num">Limită, net pb (toate)</th><th class="num">Limită − piață, pb</th><th class="num">USD cu levier automat</th><th class="num">Limită, ipoteză maker 2 pb</th></tr></thead><tbody>'+
      rand('Estimare pozitivă (ar intra)',F.estimare_pozitiva)+rand('Estimare negativă (refuzate, ipotetic)',F.estimare_negativa_ipotetic)+rand('Toate',F.toate)+
      '<tr><td><b>Numerar</b></td><td class="num">—</td><td class="num">—</td><td class="num">0,00</td><td class="num">0,00</td><td class="num">—</td><td class="num">0,00</td><td class="num">0,00</td></tr></tbody></table>'+
      sensuriRO+'<p class="small muted" style="margin:6px 0 0">Rezultatele apar după 6 ore de la fiecare decizie (orizontul comun). Limita se consideră umplută numai când piața trece strict prin preț; atingerile se numără separat ('+num(((F.toate||{}).limita||{}).neumplute_atinse_netraversate||0)+'), iar o fereastră fără cotații înseamnă date insuficiente ('+num((((F.toate||{}).limita||{}).stari||{})['date insuficiente']||0)+'), nu zero. Neumplutele intră cu 0. USD la 1.000 USD virtuali pe oportunitate. Nimic de aici nu schimbă contul principal.</p></div>');
  }
  if(pv&&pv.protocol){
    const st=pv.stari||{}, pr=pv.protocol, zi=t=>new Date(t).toLocaleDateString('ro-RO');
    c.push('<div class="scard wide"><small>Momentul sau direcția? · testul modelului cu preț și volum · simulare, bani virtuali, separat de cont</small>'+
      '<p style="margin:6px 0"><b>'+num(pv.selectii_mature||0)+' selecții mature</b> din minimum '+num(pr.min_selectii)+' · '+num(pv.zile_cu_selectii||0)+' zile din minimum '+num(pr.min_zile)+' · '+num(pv.momente||0)+' momente de decizie · '+num(st['date insuficiente']||0)+' cazuri fără cotații</p>'+
      '<p class="small muted" style="margin:0">Pornește la '+zi(pr.T0_ms)+'. Compară, pe aceleași momente, direcția modelului cu o regulă simplă de revenire, iar momentele alese de model cu altele la întâmplare din aceeași zi. Rezultatele se deschid o singură dată, la '+zi(pr.termen_ms)+', ca să nu influențeze nimic pe parcurs.</p>'+
      (pv.evaluare?'<p style="margin:6px 0 0"><b>Verdict:</b> '+esc(pv.evaluare.verdict)+'</p>':'')+'</div>');
  }
  // [M38] portofoliul de trend: registru prospectiv separat (reguli fixe, numai zilele de după pornire)
  if(tr&&L(tr.strategii).length){
    const st=L(tr.strategii), t0=st.find(x=>x.id==='trend')||st[0];
    const rt=x=>'<tr><td><b>'+esc(x.nume)+'</b></td><td class="num">'+num(x.zile)+'</td><td class="num '+(x.total_pct>0?'up':x.total_pct<0?'down':'')+'">'+(x.total_pct>0?'+':'')+num(x.total_pct,2)+'%</td><td class="num">'+num(x.capital,2)+'</td><td class="num">'+(x.ultima_zi_usd==null?'—':(x.ultima_zi_usd>0?'+':'')+num(x.ultima_zi_usd,2))+'</td><td class="num">'+num(x.lung)+' / '+num(x.scurt)+'</td><td>'+(x.dovedit?'<b class="up">dovedit</b>':x.scor_t==null?'prea devreme':'scor '+num(x.scor_t,2)+' din 2')+'</td></tr>';
    c.push('<div class="scard wide"><small>Portofoliul de trend — registru separat, pornit '+(tr.prima_zi?when(tr.prima_zi):'—')+' · capital de test '+num(tr.capital_initial)+' USD · cost '+num(tr.cost_pb,1)+' pb la fiecare schimbare</small>'+
      '<table class="vtab"><thead><tr><th>Strategie</th><th class="num">Zile</th><th class="num">Total</th><th class="num">Capital USD</th><th class="num">Ultima zi USD</th><th class="num">LONG / SHORT</th><th>Dovadă</th></tr></thead><tbody>'+st.map(rt).join('')+'</tbody></table>'+
      '<p class="small muted" style="margin:6px 0 0">Poziții ținute zile, schimbate o dată pe zi, mărime după volatilitate. Se numără numai zilele de după pornire; un rând scris nu se mai schimbă. Acum: '+num(t0.pozitii)+' poziții, '+num(t0.expunere_usd,0)+' USD expunere'+(L(t0.cele_mai_mari).length?' · cele mai mari: '+L(t0.cele_mai_mari).slice(0,4).map(x=>esc(String(x.simbol).split('/')[0])+' '+(x.sens>0?'LONG':'SHORT')+' '+num(x.usd,0)).join(', '):'')+'. Nu trimite ordine.</p></div>');
  }
  // încasarea finanțării v2 (mandatul „Tipare” 21.12): registru prospectiv separat; scrie firul motorului, pagina doar citește
  if(fz&&L(fz.strategii).length){
    const sgn=v=>v==null?'—':(v>0?'+':'')+num(v,2);
    const rf=x=>'<tr><td><b>'+esc(x.nume)+'</b></td><td class="num">'+num(x.zile_finale)+(x.zile_provizorii?' <span class="muted">+ '+num(x.zile_provizorii)+' provizorii</span>':'')+'</td><td class="num '+(x.total_pct>0?'up':x.total_pct<0?'down':'')+'">'+(x.total_pct>0?'+':'')+num(x.total_pct,2)+'%</td><td class="num">'+num(x.capital,2)+'</td><td class="num">'+sgn(x.finantare_usd)+'</td><td class="num">'+sgn(x.pret_usd)+'</td><td class="num">'+sgn(x.cost_usd==null?null:-x.cost_usd)+'</td><td class="num">'+(x.lichidare_usd==null?'—':num(x.lichidare_usd,2))+'</td><td class="num">'+num(x.lung)+' / '+num(x.scurt)+'</td><td>'+(x.t_brut_cercetare==null?'prea devreme':'t brut '+num(x.t_brut_cercetare,2))+(x.decizii_ratate?' · '+num(x.decizii_ratate)+' ratate':'')+'</td></tr>';
    c.push('<div class="scard wide"><small>Încasarea finanțării — registru separat '+(fz.clasa?esc(fz.clasa):'')+', prima graniță '+(fz.prima_granita?when(fz.prima_granita):'—')+' · capital de test '+num(fz.capital_initial)+' USD pe fiecare rând · '+esc(fz.cost||'')+' · verdict: <b>'+esc(fz.verdict||'avantaj nedovedit')+'</b></small>'+
      '<table class="vtab"><thead><tr><th>Strategie</th><th class="num">Zile</th><th class="num">Total</th><th class="num">Capital USD</th><th class="num">Finanțare USD</th><th class="num">Preț USD</th><th class="num">Cost USD</th><th class="num">Ieșire acum USD</th><th class="num">LONG / SHORT</th><th>Cercetare</th></tr></thead><tbody>'+L(fz.strategii).map(rf).join('')+'</tbody></table>'+
      '<p class="small muted" style="margin:6px 0 0">Ține poziții pe partea care încasează finanțarea și iese numai când avantajul dispare. Hotărârea se scrie la '+oraZi()+', ora României, și se execută după, la bid/ask; finanțarea se decontează oră cu oră; o zi cu lipsuri rămâne provizorie. „Ieșire acum” = costul închiderii tuturor pozițiilor. Simulare: nu trimite ordine la bursă.</p></div>');
  } else if(fz&&fz.stare==='neînceput')c.push('<div class="scard wide"><small>Încasarea finanțării — registru separat</small><p class="muted" style="margin:6px 0 0">Pornește la prima oră '+oraZi()+' (ora României) de după instalare. Primul rând apare după închiderea acelei zile.</p></div>');
  // [Tipare §3] selecția intrărilor: A (decizia curentă), B (fără E_net < −15 pb), C (cont selectiv), copia de stop 1,25×
  if(sl&&sl.ferestre){
    const sg=v=>v==null?'—':(v>0?'+':'')+num(v,2);
    const rand=(nume,x,ref)=>'<tr><td><b>'+nume+'</b></td><td class="num">'+num(x.tranzactii||0)+'</td><td class="num '+((x.net_usd||0)>0?'up':(x.net_usd||0)<0?'down':'')+'">'+sg(x.net_usd)+'</td><td class="num">'+sg(x.pe_zi_usd)+'</td><td class="num">'+(x.pe_plus_pct==null?'—':num(x.pe_plus_pct,1)+'%')+'</td><td class="num">'+(ref?num(x.refuzate):'—')+'</td><td class="num">'+(ref?sg(x.pierderi_evitate_usd):'—')+'</td><td class="num">'+(ref?sg(-x.castiguri_ratate_usd):'—')+'</td><td class="num">'+(ref?sg(x.efect_fata_de_A_usd):'—')+'</td></tr>';
    const bloc=(titlu,f)=>{if(!f)return'';const v=f.variante||{},st=f.stop||{};
      return '<tr><td colspan="9" class="muted"><b>'+titlu+'</b></td></tr>'+(v.A?rand('A · decizia curentă',v.A,false)+rand('&nbsp;&nbsp;din care exerciții',v.A.exercitii||{},false)+rand('&nbsp;&nbsp;din care „avantaj”',v.A.avantaj||{},false):'')+
        (v.B?rand('B · refuză E_net &lt; −15 pb',v.B,true):'')+(v.C?rand('C · numai cu marjă dovedită',v.C,true):'')+
        (st.tranzactii?'<tr><td><b>Stop 1,25× (același risc)</b></td><td class="num">'+num(st.tranzactii)+'</td><td class="num '+(st.diferenta_usd>0?'up':st.diferenta_usd<0?'down':'')+'">'+sg(st.diferenta_usd)+'</td><td class="num" colspan="6">față de stopul actual (simulat pe aceleași intrări: '+sg(st.original_usd)+' → '+sg(st.copie_1_25_usd)+' USD; pe plus în '+num(st.zile_pe_plus)+' din '+num(st.zile)+' zile'+(st.t_zile!=null?', t '+num(st.t_zile,2):'')+')</td></tr>':'');};
    const F=sl.ferestre;
    c.push('<div class="scard wide"><small>Selecția intrărilor, socoteala veche (M43) — numai ultima închidere, fără comisionul de intrare și fără finanțare; cifra completă e la „Selecția pe netul contabil” · calibrarea C înghețată la '+(sl.inghetat_la?when(sl.inghetat_la/1000):'—')+' · nu schimbă contul principal</small>'+
      '<table class="vtab"><thead><tr><th>Variantă</th><th class="num">Tranzacții</th><th class="num">Ultima închidere USD</th><th class="num">Pe zi</th><th class="num">Pe plus</th><th class="num">Refuzate</th><th class="num">Pierderi evitate</th><th class="num">Câștiguri ratate</th><th class="num">Față de A</th></tr></thead><tbody>'+
      bloc('De la înghețare (prospectiv)',F.PROSPECTIV)+bloc('Ultimele 24 h',F['24 h'])+bloc('Istoric (retrospectiv, nu e test)',F.ISTORIC)+'</tbody></table>'+
      '<p class="small muted" style="margin:6px 0 0">B și C sunt ipoteze: o intrare refuzată se decontează cu rezultatul ei real, iar banii eliberați nu se mută la alte poziții. '+
      (F.ISTORIC&&F.ISTORIC.variante&&F.ISTORIC.variante.B&&F.ISTORIC.variante.B.calitate?'Pe istoric, B câștigă prin volum (păstrează '+num(F.ISTORIC.variante.B.volum.notional_pastrat_pct,1)+'% din noțional), nu prin selecție: net mediu '+num(F.ISTORIC.variante.B.calitate.net_mediu_pb_pastrate,1)+' pb pe tranzacțiile păstrate față de '+num(F.ISTORIC.variante.B.calitate.net_mediu_pb_refuzate,1)+' pb pe cele refuzate. ':'')+
      'Stopul principal nu se schimbă.</p></div>');
  } else if(sl&&sl.stare)c.push('<div class="scard wide"><small>Selecția intrărilor — registre ipotetice</small><p class="muted" style="margin:6px 0 0">'+esc(sl.stare)+'</p></div>');
  // [Rev. 2] Laboratorul virtual: R07 orar și martorii lui pe cotații reale, execuții și rezultate simulate
  if(lv&&lv.portofolii){
    const sg=v=>v==null?'—':(v>0?'+':'')+num(v,2), cl=v=>v>0?'up':v<0?'down':'';
    const nume={R07:'R07 (control înghețat)',R07_invers:'Sens invers',R07_aleator:'Sens aleator',R07_invatare:'Candidat de învățare',R07_volum:'Volum relativ ≥ 1,5 (H-V1)'};
    const rand=(k,x,cap)=>'<tr><td><b>'+(nume[k]||k)+'</b></td><td class="num">'+num(x.intrari)+'</td><td class="num">'+num(x.refuzuri_ipotetice)+'</td><td class="num">'+num(x.deschise)+'</td><td class="num">'+num(x.mature_eligibile)+'</td><td class="num '+cl(x.net_usd)+'">'+sg(x.net_usd)+'</td><td class="num">'+(x.net_pb==null?'—':sg(x.net_pb))+'</td><td class="num">'+(x.pe_plus_pct==null?'—':num(x.pe_plus_pct,1)+'%')+'</td><td class="num">'+sg(x.ipotetic_net_usd)+'</td><td class="num">'+(cap?num(cap.capital_marcat,0)+' / '+num(cap.scadere_maxima_pct,2)+'%':'—')+'</td><td class="num">'+(x.latenta_ms&&x.latenta_ms.p50!=null?num(x.latenta_ms.p50/1000,1)+' / '+num(x.latenta_ms.p95/1000,1)+' s':'—')+'</td></tr>';
    const F=lv.portofolii['de la T0']||{}, ob=lv.observatii||{}, uo=lv.ultima_observatie||[];
    c.push('<div class="scard wide"><small>Laboratorul virtual · R07 pe o oră, universul de 40 + lista suplimentară separată · T0 '+(lv.T0_ms?when(lv.T0_ms/1000):'—')+' · ultima oră observată '+(uo[0]?when(uo[0]/1000+3600):'—')+' · piețe cu cotație utilizabilă: '+num(lv.piete_cu_cotatie_utilizabila||0)+'</small>'+
      '<table class="vtab"><thead><tr><th>Portofoliu (10.000 USD virtuali)</th><th class="num">Intrări</th><th class="num">Refuzuri (ipotetic)</th><th class="num">Deschise</th><th class="num">Mature</th><th class="num">Net USD</th><th class="num">Net pb</th><th class="num">Pe plus</th><th class="num">Ipotetic USD</th><th class="num">Capital / scădere</th><th class="num">Latență p50 / p95</th></tr></thead><tbody>'+
      Object.keys(nume).map(k=>F[k]?rand(k,F[k],(lv.capital||{})[k]):'').join('')+'<tr><td><b>Numerar</b></td><td class="num" colspan="10">0 prin construcție (martor)</td></tr></tbody></table>'+
      '<p class="small muted" style="margin:6px 0 0">Observații: '+Object.entries(ob).map(([k,v])=>esc(k)+' '+num(v)).join(' · ')+'. Prețurile sunt cotațiile reale observate; intrările, ieșirile și rezultatele sunt simulate (comision 5 pb pe latură, finanțarea pe ore). Nimic nu trimite ordine și nimic nu preia strategia principală.</p></div>');
  } else if(lv&&lv.stare)c.push('<div class="scard wide"><small>Laboratorul virtual (R07 orar)</small><p class="muted" style="margin:6px 0 0">'+esc(lv.stare)+'</p></div>');
  // [Rev. 2] Laboratorul-oglindă: portofolii virtuale pe intrările contului principal, de la T0
  if(lo&&lo.ferestre){
    const sg=v=>v==null?'—':(v>0?'+':'')+num(v,2), cl=v=>v>0?'up':v<0?'down':'';
    const nume={politica_actuala:'Politica actuală (martor înghețat)',B:'B · refuză E_net < −15 pb',A_traseu:'A refăcut pe 1 minut',A_mic:'A cu mărimea copiei',stop_1_25:'Stop 1,25× (același risc)'};
    const F=lo.ferestre['de la T0']||{}, dc=F.descompunere_stop||{}, cs=F.control_simulator||{}, g5=F.grup_notional_500||{};
    const rand=k=>{const x=F[k];if(!x)return '';return '<tr><td><b>'+nume[k]+'</b></td><td class="num">'+num(x.acceptate)+'</td><td class="num">'+num(x.refuzate)+'</td><td class="num">'+num(x.mature)+'</td><td class="num">'+num(x.in_asteptare)+'</td><td class="num '+cl(x.net_virtual_usd)+'">'+sg(x.net_virtual_usd)+'</td><td class="num">'+(x.pe_plus_pct==null?'—':num(x.pe_plus_pct,1)+'%')+'</td><td class="num">'+(x.pierderi_evitate_usd==null?'—':sg(x.pierderi_evitate_usd)+' / '+sg(-x.castiguri_ratate_usd))+'</td></tr>';};
    c.push('<div class="scard wide"><small>Laboratorul-oglindă · intrările contului principal de la '+(lo.T0_ms?when(lo.T0_ms/1000):'—')+' · buget egal pe intrare (10.000 USD virtuali)</small>'+
      '<table class="vtab"><thead><tr><th>Portofoliu</th><th class="num">Acceptate</th><th class="num">Refuzate</th><th class="num">Mature</th><th class="num">În așteptare</th><th class="num">Net USD (virtual)</th><th class="num">Pe plus</th><th class="num">Evitat / ratat</th></tr></thead><tbody>'+
      Object.keys(nume).map(rand).join('')+'<tr><td><b>Numerar</b></td><td class="num" colspan="7">0 prin construcție</td></tr></tbody></table>'+
      '<p class="small muted" style="margin:6px 0 0">Stopul 1,25× pe '+num(dc.perechi||0)+' intrări: mărimea '+sg(dc.marime_usd)+' USD, mutarea stopului '+sg(dc.mutarea_stopului_usd)+' USD. Controlul simulatorului de traseu: real '+sg(cs.real_usd)+' vs refăcut '+sg(cs.traseu_usd)+' USD ('+num(cs.perechi||0)+' perechi). '+
      (F.B_fara_estimare?'B acceptă implicit '+num(F.B_fara_estimare)+' intrări fără estimare M43 / M23 (pentru ele seria diferă de B istoric). ':'')+(g5.prag_usd?'Intrări ≥ 500 USD noțional (diagnostic, nu prag): '+num(g5.intrari_ge_500||0)+' · martor '+sg(((g5.ge_500||{}).politica_actuala||{}).net_virtual_usd)+' / sub 500 '+sg(((g5.sub_500||{}).politica_actuala||{}).net_virtual_usd)+' USD. ':'')+'Decizii scrise o dată, cu informația de la intrare; nimic nu schimbă contul principal.</p></div>');
  } else if(lo&&lo.stare)c.push('<div class="scard wide"><small>Laboratorul-oglindă</small><p class="muted" style="margin:6px 0 0">'+esc(lo.stare)+'</p></div>');
  // [R07/Net §1] M43-net: aceeași selecție pe netul contabil al episodului (A vechi / B net pe aceeași bază / C net pe noționalul inițial)
  if(sn&&sn.ferestre_inchidere){
    const sg=v=>v==null?'—':(v>0?'+':'')+num(v,2), cl=v=>v>0?'up':v<0?'down':'';
    const r3=(titlu,f)=>{const t=f&&f.trei_coloane;if(!t||!t.episoade)return '<tr><td>'+titlu+'</td><td class="num" colspan="7">fără episoade închise</td></tr>';const s=f.schimbari_semn||{};
      return '<tr><td><b>'+titlu+'</b></td><td class="num">'+num(t.episoade)+'</td><td class="num '+cl(t.A.usd)+'">'+sg(t.A.usd)+'</td><td class="num '+cl(t.B.usd)+'">'+sg(t.B.usd)+'</td><td class="num">'+sg(t.A.pb_mediu)+' / '+sg(t.B.pb_mediu)+' / '+sg(t.C.pb_mediu)+'</td><td class="num">'+(t.C.R_mediu==null?'—':sg(t.C.R_mediu))+'</td><td class="num">'+num(s.plus_devenit_minus||0)+' / '+num(s.minus_devenit_plus||0)+'</td><td class="num">'+num(Object.values(f.excluse||{}).length?f.variante.excluse_din_lectii:0)+'</td></tr>';};
    const F=sn.ferestre_inchidere, V=(F.PROSPECTIV&&F.PROSPECTIV.variante&&F.PROSPECTIV.variante.A&&F.PROSPECTIV.variante.A.tranzactii)?F.PROSPECTIV.variante:(F.ISTORIC||{}).variante||{};
    const rv=(n,x)=>!x?'':x.stare?'<tr><td>'+n+'</td><td class="num" colspan="5">'+esc(x.stare)+'</td></tr>':'<tr><td>'+n+'</td><td class="num">'+num(x.tranzactii||0)+'</td><td class="num '+cl(x.net_usd)+'">'+sg(x.net_usd)+'</td><td class="num">'+(x.refuzate==null?'—':num(x.refuzate))+'</td><td class="num">'+(x.fata_de_A_usd==null?'—':sg(x.fata_de_A_usd))+'</td><td class="num">'+(x.pb_C_pastrate==null&&x.pb_C_refuzate==null?'—':sg(x.pb_C_pastrate)+' / '+sg(x.pb_C_refuzate))+'</td></tr>';
    c.push('<div class="scard wide"><small>Selecția pe netul contabil (M43-net) · netul episodului = rezultat + ambele comisioane + finanțarea · C-net calibrat la '+(sn.T0_net?when(sn.T0_net/1000):'—')+'</small>'+
      '<table class="vtab"><thead><tr><th>Închise în</th><th class="num">Episoade</th><th class="num">A: ultima închidere USD</th><th class="num">Net contabil USD</th><th class="num">pb mediu A / B / C</th><th class="num">R mediu</th><th class="num">Semn + → − / − → +</th><th class="num">Fără lecții</th></tr></thead><tbody>'+
      r3('De la calibrare',F.PROSPECTIV)+r3('Ultimele 24 h',F['24 h'])+r3('Istoric (retrospectiv)',F.ISTORIC)+'</tbody></table>'+
      '<table class="vtab" style="margin-top:6px"><thead><tr><th>Pe net ('+((F.PROSPECTIV&&F.PROSPECTIV.variante&&F.PROSPECTIV.variante.A&&F.PROSPECTIV.variante.A.tranzactii)?'prospectiv':'istoric')+')</th><th class="num">Păstrate</th><th class="num">Net USD</th><th class="num">Refuzate</th><th class="num">Față de A</th><th class="num">pb păstrate / refuzate</th></tr></thead><tbody>'+
      rv('A · toate cu date complete',V.A)+rv('B vechi (martor)',V.B_vechi_martor)+rv('C vechi (martor)',V.C_vechi_martor)+rv('C-net (calibrare nouă)',V.C_net)+'</tbody></table>'+
      '<p class="small muted" style="margin:6px 0 0">A = coloana veche (ultima închidere pe size × entry). B = netul contabil pe aceeași bază. C = netul pe noționalul inițial (prima execuție, confruntată cu intenția); R = net pe riscul inițial. '+
      'Episoadele cu jurnal incomplet, ore de finanțare fără rată, comisioane fără execuții sau revizii tardive nu dau lecții. Nimic nu se activează automat.</p></div>');
  } else if(sn&&sn.stare)c.push('<div class="scard wide"><small>Selecția pe netul contabil (M43-net)</small><p class="muted" style="margin:6px 0 0">'+esc(sn.stare)+'</p></div>');
  // registrele nu dispar din pagină cât se recalculează după o repornire: rămâne locul lor, cu starea
  const asteapta=(nume,x)=>'<div class="scard wide"><small>'+nume+' — registru separat</small><p class="muted" style="margin:6px 0 0">'+(x&&x.eroare?'Nu se poate citi acum: '+esc(String(x.eroare).slice(0,160)):x&&!x.se_calculeaza?'Încă fără rânduri.':'Se recalculează după repornirea aplicației; apare aici singur, în câteva secunde sau minute.')+'</p></div>';
  if(!(tr&&L(tr.strategii).length))c.push(asteapta('Portofoliul de trend',tr));
  if(!(vw&&L(vw.carti).length))c.push(asteapta('Regula VWAP + trend, stop și țintă fixe',vw));
  if(!fz)c.push(asteapta('Încasarea finanțării',fz));
  // [M39] regula „VWAP + trend, stop și țintă fixe”: puține poziții, mari; registru separat, cu martor pe dos
  if(vw&&L(vw.carti).length){
    const usd=(x,z)=>x==null?'—':(x>0?'+':'')+num(x,z==null?2:z);
    const cl=x=>x>0?'up':x<0?'down':'';
    const rv=x=>'<tr><td><b>'+esc(x.nume)+'</b>'+(x.ordine_puse!=null?' <span class="muted small">'+num(x.ordine_executate)+' din '+num(x.ordine_puse)+' ordine executate</span>':'')+'</td><td class="num">'+num(x.tranzactii)+'</td><td class="num">'+(x.castigate_pct==null?'—':num(x.castigate_pct,1)+'%')+'</td><td class="num up">'+usd(x.castig_mediu_usd)+'</td><td class="num down">'+usd(x.pierdere_medie_usd)+'</td><td class="num '+cl(x.brut_usd)+'">'+usd(x.brut_usd)+'</td><td class="num">'+num(x.cost_usd,2)+'</td><td class="num '+cl(x.net_usd)+'"><b>'+usd(x.net_usd)+'</b></td><td class="num">'+num(x.capital,2)+'</td><td>'+(x.dovedit?'<b class="up">dovedit</b>':x.scor_t==null?'prea devreme':'scor '+num(x.scor_t,2)+' din 2')+'</td></tr>';
    const v0=L(vw.carti).find(x=>x.id==='clip')||vw.carti[0];
    const des=L(v0.deschise).map(x=>esc(String(x.simbol).split('/')[0])+' '+(x.sens>0?'LONG':'SHORT')+' '+num(x.usd,0)+' USD').join(' · ');
    const ult=L(v0.ultimele).slice(0,5).map(x=>esc(String(x.simbol).split('/')[0])+' '+(x.sens>0?'LONG':'SHORT')+' <b class="'+cl(x.net_usd)+'">'+usd(x.net_usd)+'</b> ('+esc(x.cum)+')').join(' · ');
    c.push('<div class="scard wide"><small>Regula VWAP + trend, stop și țintă fixe — registru separat, pornit '+(vw.pornit?when(vw.pornit):'—')+' · capital de test '+num(vw.capital_initial)+' USD pe fiecare carte · cel mult '+num(vw.max_pozitii)+' poziții odată · cost '+num(vw.cost_pb,1)+' pb la piață, '+num(vw.cost_limita_pb,1)+' pb la ordin limită</small>'+
      '<table class="vtab"><thead><tr><th>Carte</th><th class="num">Tranzacții</th><th class="num">Câștigate</th><th class="num">Câștig mediu</th><th class="num">Pierdere medie</th><th class="num">Brut USD</th><th class="num">Cost USD</th><th class="num">Net USD</th><th class="num">Capital</th><th>Dovadă</th></tr></thead><tbody>'+L(vw.carti).map(rv).join('')+'</tbody></table>'+
      '<p class="small muted" style="margin:6px 0 0">Peste VWAP cumpără, sub VWAP vinde, numai în sensul trendului; riscă 1 ca să câștige 1,5. Deschise acum: '+(des||'niciuna')+'.'+(ult?' Ultimele: '+ult+'.':'')+' Ordine limită'+(vw.limita_in_asteptare?' ('+num(vw.limita_in_asteptare)+' în așteptare)':'')+': un ordin stă '+num(vw.valabil_min)+' minute și se execută numai dacă prețul trece de el. Simulare: nu trimite ordine la bursă.</p></div>');
  }
  // [M29] autopsia: cum a calculat compania direcția, fereastră cu fereastră, și de ce s-a înșelat
  const au=(d.autopsie||{}).m26, bl=L(au?.blocuri), ub=bl[bl.length-1]||{};
  if(au){
    c.push(card('Direcția M26 la o oră · ultima fereastră de 6 ore',ub.corect_pct!=null?num(ub.corect_pct,1)+'% corect':'—',
      (ub.n?num(ub.n)+' prognoze verificate în ultima fereastră ('+when(ub.t0)+') · ':'')+'peste linia punctată (50%) = mai bine decât datul cu banul',
      linie(bl.map(x=>x.corect_pct),{min:35,max:65,ref:50})));
    const top=L(au.ultimul?.top).filter(x=>x.exces>0).slice(0,4), mot=L(au.motive);
    const rand=m=>'<tr><td>'+esc(m.text)+'</td><td class="num">'+num(m.confirmate)+' / '+num(m.teste)+'</td><td>'+(m.real?'<b class="up">motiv real'+(m.intrare?' → dat modelului la concurs':'')+'</b>':m.teste<(au.reguli?.teste_min||12)?'<span class="muted">în verificare</span>':'<span class="muted">neconfirmat</span>')+'</td></tr>';
    c.push('<div class="scard wide"><small>De ce s-a înșelat AI-ul — '+num(au.candidate)+' motive urmărite, '+num(au.testate)+' puse la probă, <b>'+num(au.reale)+' confirmate</b></small>'+
      (top.length?'<p class="small"><b>Ultima fereastră:</b> a greșit mai mult când: '+top.map(x=>esc(x.text)+(x.optimism>0.02?' (prea optimist)':x.optimism<-0.02?' (prea pesimist)':'')).join(' · ')+'</p>':'')+
      (mot.length?'<table class="vtab"><thead><tr><th>Motiv</th><th class="num">Confirmat pe ferestre nevăzute</th><th>Stare</th></tr></thead><tbody>'+mot.slice(0,8).map(rand).join('')+'</tbody></table>'
        :'<p class="muted small">Motivele se pun la probă după primele 4 ferestre (o zi) de istorie și se confirmă după cel puțin '+num(au.reguli?.teste_min||12)+' teste.</p>')+
      '<small class="muted">Un motiv e găsit pe trecut, apoi verificat pe următoarea fereastră, pe care nu a văzut-o. Numai cele confirmate ajung la model.</small></div>');
    const sl=au.selectie, tr=L(sl?.trepte);
    if(tr.length){
      const bune=tr.filter(x=>x.net_pb>0), sus=tr[tr.length-1], toate_n=tr.reduce((a,x)=>a+x.n,0), toate_net=tr.reduce((a,x)=>a+x.n*x.net_pb,0)/toate_n;
      c.push('<div class="scard wide"><small>Unde sunt deciziile profitabile — prognozele pe 60 de minute, împărțite în 10 trepte după cât de sigur era AI-ul (treapta 10 = cele mai sigure)</small>'+
        '<p class="small" style="margin:4px 0">'+(bune.length?'<b class="up">Profitabile după costuri: treptele '+bune.map(x=>x.treapta).join(', ')+'.</b> ':'<b class="down">Deocamdată nicio treaptă nu e profitabilă după costuri.</b> ')+
          'Toate la un loc: '+(toate_net>=0?'+':'')+num(toate_net,1)+' pb pe decizie. Cele mai sigure 10%: '+num(sus.corect_pct,1)+'% direcție corectă, '+(sus.net_pb>=0?'+':'')+num(sus.net_pb,1)+' pb pe decizie.</p>'+
        '<table class="vtab"><thead><tr><th>Treapta</th>'+tr.map(x=>'<th class="num">'+x.treapta+'</th>').join('')+'</tr></thead><tbody>'+
        '<tr><td>Direcție corectă</td>'+tr.map(x=>'<td class="num '+(x.corect_pct>=50?'up':'down')+'">'+num(x.corect_pct,0)+'%</td>').join('')+'</tr>'+
        '<tr><td>Câștig după costuri (pb)</td>'+tr.map(x=>'<td class="num '+(x.net_pb>0?'up':'down')+'">'+(x.net_pb>0?'+':'')+num(x.net_pb,1)+'</td>').join('')+'</tr></tbody></table>'+
        '<small class="muted">100 pb = 1%. Costul scăzut: '+num(sl.cost_pb,0)+' pb dus-întors. Calcul pe '+num(toate_n)+' prognoze verificate din ultimele '+num(sl.ferestre)+' ferestre de 6 ore; e o măsurătoare, nu tranzacții făcute.</small></div>');
    }
    const rt=au.ratari;
    if(rt&&rt.n_mari){
      const ratate=100-rt.anuntate_pct;
      c.push('<div class="scard wide"><small>Mișcări mari ratate — din '+num(rt.n_mari)+' mișcări mari, AI-ul anunțase dinainte <b class="'+(rt.anuntate_pct>rt.reper_orb_pct?'up':'down')+'">'+num(rt.anuntate_pct,1)+'%</b> (un model aleatoriu ar anunța '+num(rt.reper_orb_pct,0)+'%) și a ratat <b>'+num(ratate,1)+'%</b>; la cele mari a calculat corect direcția în '+num(rt.directie_pct,1)+'% din cazuri</small>'+
        linie(L(rt.ferestre).map(x=>x.anuntate_pct),{ref:rt.reper_orb_pct})+
        (L(rt.ultimele_motive).length?'<p class="small"><b>Ce aveau în comun mișcările ratate din ultima fereastră:</b> '+rt.ultimele_motive.map(m=>esc(m.text)+' (de '+num(m.de_cate_ori,1)+'× mai des)').join(' · ')+'</p>':'')+
        '<small class="muted">Linia = cât la sută din mișcările mari fuseseră anunțate, pe ferestre de 6 ore. Motivele mișcărilor ratate intră în aceeași probă ca motivele greșelilor.</small></div>');
    }
  }
  if(!lc||lc.eroare_actualizare||lc.se_calculeaza){
    const mesaj=lc?.se_calculeaza?'Se actualizează lecțiile din tranzacții.':'Actualizarea lecțiilor nu a reușit. Se reîncearcă automat.';
    c.push('<div class="scard wide"><small>'+mesaj+(lc?.calculat_la?' Ultimul calcul a început la '+time(lc.calculat_la)+'.':'')+'</small></div>');
  }
  if(lc&&lc.n){
    const bune=new Set(['curata','iesire_buna','stop_a_salvat']);
    const rl=a=>'<tr><td><b>'+esc(a.titlu)+'</b><br><span class="muted small">'+esc(a.explicatie)+'</span></td><td class="num">'+num(a.cazuri)+'<br><span class="muted small">'+num(a.pondere_pct,0)+'%</span></td><td class="num '+(bune.has(a.id)?'up':'down')+'">'+num(a.efect_usd,0)+' USD</td></tr>';
    const ut=L(lc.tranzactii).slice(0,6).map(t=>'<tr><td>'+esc(t.simbol)+' '+(t.sens>0?'LONG':'SHORT')+'<br><span class="muted small">'+when(t.ts_iesire/1000)+'</span></td><td class="num '+(t.net>=0?'up':'down')+'">'+(t.net>=0?'+':'')+num(t.net,2)+'</td><td class="small">'+(L(t.unghiuri).map(u=>esc(u.titlu)).join(' · ')||'<span class="muted">nimic de reproșat, nimic de lăudat</span>')+'</td></tr>').join('');
    c.push('<div class="scard wide"><small>Lecții din tranzacții — '+num(lc.n)+' tranzacții închise privite din '+num(lc.unghiuri_urmarite)+' unghiuri ('+num(lc.castiguri)+' câștiguri, '+num(lc.n-lc.castiguri)+' pierderi)</small>'+
      '<table class="vtab"><thead><tr><th>Lecția</th><th class="num">De câte ori</th><th class="num">Cât a însemnat</th></tr></thead><tbody>'+L(lc.lectii).slice(0,7).map(rl).join('')+'</tbody></table>'+
      '<p class="small" style="margin:8px 0 4px"><b>Ultimele tranzacții și ce am învățat din fiecare</b></p><table class="vtab"><tbody>'+ut+'</tbody></table>'+
      '<small class="muted">Și câștigurile sunt judecate: noroc, ieșire prea devreme, bani lăsați pe masă. '+(lc.remedii?num(lc.remedii.corectii_validate||0)+' corecții validate și active în simulare, '+num(lc.remedii.lectii_folosite||0)+' decizii schimbate de o lecție.':'')+'</small></div>');
  }
  const net=rez.reduce((a,x)=>a+(x.net_usd||0),0), nt=rez.reduce((a,x)=>a+(x.tranzactii||0),0);
  const nl=rez.reduce((a,x)=>a+(x.long||0),0), ns=rez.reduce((a,x)=>a+(x.short||0),0);
  c.push(card('Rezultatul fiecărei zile',num(rez.filter(x=>x.net_usd>0).length)+' din '+num(rez.length)+' zile pe plus',num(nt)+' tranzacții, net '+(net>=0?'+':'')+num(net,2)+' USD · LONG '+num(nl)+' / SHORT '+num(ns),bare(rez.map(x=>x.net_usd))));
  const c0=cap[0]?.capital, c1=cap[cap.length-1]?.capital;
  c.push(card('Capitalul în '+num(cap.length)+' zile',c0!=null&&c1!=null?((c1-c0)>=0?'+':'')+num((c1/c0-1)*100,2)+'%':'—',c0!=null&&c1!=null?'de la '+num(c0,0)+' la '+num(c1,0)+' USD':'—',linie(cap.map(x=>x.capital))));
  const mu=m26[m26.length-1]||{};
  c.push(card('Eroarea prognozelor pe 60 de minute',mu.brier!=null?num(mu.brier,3):'—',(mu.exemple?num(mu.exemple)+' exemple notate în ultima zi · mai mic = mai bine':'încă fără scoruri'),linie(m26.map(x=>x.brier),{culoare:'var(--b,#7a4cc2)'})));
  const cr=L(d.creiere), crA=cr.filter(x=>Number.isFinite(x.auc)), cu=crA[crA.length-1]||{};
  c.push(card('Calitatea creierului principal',cu.auc!=null?num(cu.auc,3):'—',num(cr.length)+' versiuni'+(cu.versiune!=null?' · v'+cu.versiune+' în folosire'+(cu.eticheta?', '+esc(String(cu.eticheta).replace(/^(campion|candidat) /,'')):''):'')+' · 0,5 = la întâmplare, 1 = perfect',linie(crA.map(x=>x.auc),{ref:0.5,culoare:'var(--b,#7a4cc2)'})));
  const sp=L(d.m26_spot), su=sp[sp.length-1]||{};
  if(sp.length)c.push(card('Eroarea prognozelor spot',num(su.brier,3),num(su.exemple)+' exemple notate în ultima zi',linie(sp.map(x=>x.brier))));
  const vv=voci.filter(v=>v.corect_pct!=null).slice(0,10).map(v=>{
    const d_=(v.corect_inainte_pct!=null)?v.corect_pct-v.corect_inainte_pct:null;
    return '<tr><td>'+esc(v.nume)+'</td><td class="num">'+num(v.corect_pct,1)+'%</td><td class="num '+(d_==null?'':d_>=0?'up':'down')+'">'+(d_==null?'—':(d_>=0?'▲ +':'▼ ')+num(d_,1))+'</td><td class="num">'+num(v.n)+'</td></tr>'}).join('');
  c.push('<div class="scard wide"><small>Vocile: direcția corectă acum (24 h) față de cele 24 h dinainte</small><table class="vtab"><thead><tr><th>Voce</th><th class="num">Corect</th><th class="num">Evoluție</th><th class="num">Cazuri</th></tr></thead><tbody>'+(vv||'<tr><td colspan="4" class="muted">încă fără date</td></tr>')+'</tbody></table></div>');
  // căsuțele mici întâi, pe un rând plin; cele late dedesubt, pe grupe, ca rânduri care se deschid la cerere
  const late=c.filter(x=>x.includes('scard wide')), grup=(titlu,l)=>l.length?'<h3 class="scap">'+titlu+'</h3>'+l.map(cuta).join(''):'';
  const loc=x=>{const i=ORDINE_LATE.findIndex(t=>x.startsWith('<div class="scard wide"><small>'+t));return i<0?99:i};
  late.sort((x,y)=>loc(x)-loc(y));
  show('stats',c.filter(x=>!x.includes('scard wide')).join('')+grup('Încercări cu bani virtuali · apasă un rând ca să-l deschizi',late.filter(x=>loc(x)<10))+grup('Cât de bine calculează AI-ul',late.filter(x=>loc(x)>=10)));
  txt('statsAge','actualizat '+when(d.calculat_la));
}
// ---------------------------------------------------------------- Vizual: organigrama și rețeaua neuronală
// Ultima bară a Academiei. Folosește răspunsul existent, fără interogări suplimentare.
function panouEmisii(ac) {
  const a = ac?.astazi, desks = Array.isArray(ac?.birouri) ? ac.birouri : [];
  const gol = mesaj => '<section class="ew30" role="status">'+mesaj+'</section>';
  if (ac?.pornita === false) return gol('Academia așteaptă primul ciclu.');
  if (!a || !a.ultima_bara || !desks.length) return gol('Ultima bară a Academiei este indisponibilă.');
  if (desks.some(b => !b?.emisii_ultima)) return gol('Raportul curent nu separă prognozele de control pe birouri.');
  const valid = n => Number.isSafeInteger(n) && n >= 0;
  const total = field => desks.reduce((s,b)=>s+b.emisii_ultima[field],0);
  const x = a.au_emis_la_ultima_bara, y = a.cu_model_antrenat_la_ultima_bara, z = a.doar_martor_la_ultima_bara;
  if (![x,y,z,a.definiti].every(valid) || x > a.definiti || x !== y+z || x !== total('emise') ||
      y !== total('cu_model') || z !== total('numai_martor') || desks.some(b => {
        const u=b.emisii_ultima;
        return ![u.emise,u.cu_model,u.numai_martor,b.definite].every(valid) ||
          u.emise > b.definite || u.emise !== u.cu_model + u.numai_martor;
      })) return gol('Totaluri incompatibile. Verifică raportul Academiei.');
  const stamp = ms => Number.isFinite(ms) && ms > 0 && ms < 8640000000000000
    ? new Date(ms).toLocaleString('ro-RO',{timeZone:'Europe/Bucharest',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'}) : '—';
  const recent = a.program_pornit === true && a.date_proaspete === true;
  const stare = a.date_proaspete !== true ? 'Bară veche sau timp incert' :
     (a.program_pornit === true ? 'Actualizare recentă' : 'Puls neconfirmat');
  const stat = (k,v) => '<div><dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd></div>';
  const rows = desks.map(b=>{
    const u=b.emisii_ultima, id=String(b.desk||'');
    const nume = esc(id)+' · '+esc(b.nume);
    const link = /^[CEIRS][0-9]{2}$/.test(id) ? '<a href="#companie/birouri/'+id+'">'+nume+'</a>' : nume;
    return '<tr data-bloc="'+(b.blocaj?'da':'nu')+'" data-control="'+(u.numai_martor>0?'da':'nu')+'" data-fara="'+(u.emise===0?'da':'nu')+'">'+
      '<th scope="row">'+link+'</th><td>'+num(u.emise)+' / '+num(b.definite)+'</td><td>'+num(u.cu_model)+'</td><td>'+num(u.numai_martor)+'</td><td>'+esc(b.blocaj||'—')+'</td></tr>';
  }).join('');
  return '<section class="ew30" aria-label="Activitatea birourilor">'+
    '<div class="ew30-h"><h2>Ce au emis birourile</h2><span class="'+(recent?'ok':'warn')+'">'+stare+'</span></div>'+
    '<p>Bară din '+stamp(a.ultima_bara)+' · Ultimul pas '+stamp(a.ultimul_pas)+' · Citire '+stamp(ac.as_of)+' RO</p>'+
    '<dl>'+stat('Roluri definite',num(a.definiti))+stat('Au emis',num(x))+stat('Cu model candidat',num(y))+stat('Doar martori',num(z))+'</dl>'+
    (valid(a.autori_declarati) && a.autori_declarati!==x ? '<p class="warn">Motorul a declarat '+num(a.autori_declarati)+' autori. Au rămas prognoze pentru '+num(x)+'.</p>' : '')+
    '<p>Fiecare autor se numără o dată. Emiterea unei prognoze nu dovedește că a schimbat o decizie.</p>'+
    '<details><summary>Verifică birourile ('+num(desks.length)+')</summary>'+
    '<div class="ew30-f"><input type="search" aria-label="Caută în birouri" placeholder="Nume, cod sau motiv"><select aria-label="Filtrează birourile">'+
    '<option value="">Toate birourile</option><option value="bloc">Cu blocaj raportat</option><option value="control">Cu autori doar martori</option><option value="fara">Fără emiteri</option></select>'+
    '<span aria-live="polite">'+num(desks.length)+' / '+num(desks.length)+'</span></div>'+
    '<div class="ew30-t" tabindex="0" role="region" aria-label="Emiteri la ultima bară"><table><thead><tr><th>Birou</th><th>Emis / definite</th><th>Cu model</th><th>Doar martori</th><th>Exemplu de blocaj</th></tr></thead><tbody>'+rows+'</tbody></table></div></details></section>';
}
function filtreEmisii(root) {
  const p = root.querySelector('.ew30 details');
  if (!p) return;
  const q = p.querySelector('input'), f=p.querySelector('select');
  const norm = s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim();
  function filter() {
    const rows = p.querySelectorAll('tbody tr'), needle = norm(q.value);
    let count=0;
    for (const tr of rows) {
      tr.hidden = !norm(tr.textContent).includes(needle) || !!(f.value && tr.dataset[f.value] !== 'da');
      if (!tr.hidden) count++;
    }
    p.querySelector('[aria-live]').textContent = count+' / '+rows.length;
  }
  q.oninput=filter;
  f.onchange=filter;
}

const ORG=[
  // [id, nivel, coloana(0..6), titlu, ce face, sursa cifrei]
  ['surse',0,0,'Surse de date','Kraken Futures (WebSocket, la secundă), Kraken spot, știri, finanțare, cărți de ordine.'],
  ['obs',1,0,'Observatorul M26','Verifică fiecare piață în fiecare secundă: cotații, anomalii, bare de minut. Scrie totul în registru.'],
  ['spot',1,2,'Departamentul spot','Aceeași observare pe piețele spot cotate în USD; leagă fiecare pereche de contractul cu aceeași monedă.'],
  ['retea',2,0,'Rețelele neuronale','Rețeaua „oră” (6 h) și „minut” (60 min) învață din prețuri și cresc neuron cu neuron. În umbră: prognoza lor se măsoară, dar nu votează.'],
  ['birouri',2,1,'20 de birouri · 200 de analiști','Fiecare birou (piață sau tip de strategie) are 10 analiști care emit prognoze și sunt examinați zilnic. În umbră: prognozele lor se măsoară, dar nu votează.'],
  ['voci',2,2,'Vocile','Votează în decizie: fiecare spune LONG, SHORT sau nimic pentru fiecare piață.'],
  ['ceo',3,1,'Coordonatorul (CEO)','Combină vocile într-o singură decizie pe piață; alege sensul și refuză ce nu acoperă costurile.'],
  ['cro',3,2,'CRO · CFO · Audit','Riscul: limitele tale (risc pe tranzacție, levier, stopuri); CFO: contabilitatea; auditul: identitățile.'],
  ['port',4,1,'Portofoliul simulat (100 de locuri)','Deschide până la 100 de poziții LONG și SHORT pe perpetue, mărimea decisă de AI (M15).'],
  ['portspot',4,2,'Portofoliul spot','Completează locurile libere: numai LONG, fără levier, după toate costurile spot.'],
  ['verif',5,1,'Verificarea','După 60 min / 6 h fiecare prognoză și fiecare poziție e comparată cu ce s-a întâmplat (fără prețuri inventate).'],
  ['inv',6,0,'Învățarea online','Modelul M26 se actualizează cu fiecare exemplu ajuns la maturitate (o singură dată pe exemplu).'],
  ['gen',6,1,'Generațiile (la 6 h)','Variante noi se nasc, se antrenează și concurează cu campionul pe date noi; câștigătorul e promovat.'],
  ['cerc',6,2,'Cercetarea pe istoric','Proces separat, în timpul liber: testează variante pe zilele trecute și dă prioritate celor promițătoare.']
];
const FLUX=[['surse','obs'],['surse','spot'],['obs','retea'],['obs','birouri'],['obs','voci'],['retea','ceo','umbra'],['birouri','ceo','umbra'],['voci','ceo'],
  ['ceo','cro'],['cro','port'],['ceo','port'],['spot','portspot'],['port','verif'],['portspot','verif'],['obs','verif'],['verif','inv'],['verif','gen'],
  ['gen','cerc'],['inv','obs'],['gen','obs'],['cerc','gen']];
let vizSel='ceo';
async function vizual(t){
  show('vizCorp','<p class="panel muted" role="status">Se citesc indicatorii companiei…</p>');
  // Scalping și Astra au antetul lor: banda de activitate a rețelei nu se repetă acolo
  $('vizual').classList.toggle('fara-debit',t==='scalp'||t==='astra'||t==='decizii'||t==='trend'||t==='model'||t==='grafic');
  show('vizTabs',Object.entries(groups.vizual).map(([k,v])=>'<button data-vtab="'+k+'" aria-pressed="'+(k===t)+'">'+esc(v)+'</button>').join(''));
  // paginile din fișiere separate (viu.js, scalp.js) se încarcă după acest fișier: la prima deschidere se așteaptă până apar
  if(t==='viu'||t==='scalp'||t==='astra'||t==='decizii'||t==='trend'||t==='model'||t==='grafic'){const f=window[{viu:'vizViu',scalp:'vizScalp',astra:'vizAstra',decizii:'vizDecizii',trend:'vizDecizii',model:'vizModel',grafic:'vizGrafic'}[t]];if(f)return f();return setTimeout(()=>{if(page==='vizual'&&tab===t)vizual(t)},200)}
  if(t==='simplu')return vizSimplu();
  if(t==='retea')return vizRetea();
  if(t==='harta')return vizHarta();
  let o={},ac={};
  try{[o,ac]=await Promise.all([get('monitor/organigrama',20000).catch(()=>({})),get('academie',30000).catch(()=>({}))])}catch{}
  if(page!=='vizual'||tab!=='organigrama')return;
  const vie={surse:(o.observator?.piete!=null?num(o.observator.piete)+' observate':'Kraken')+(o.spot?.piete?' + '+o.spot.piete+' spot':''),
    obs:o.observator?num(o.observator.piete)+' piețe · '+num(o.observator.actualizari_online)+' exemple învățate':'',
    spot:o.spot?num(o.spot.piete)+' piețe · '+num(o.spot.legate)+' legate':'nepornit încă',
    birouri:ac.astazi?.ultima_bara && ac.birouri?.[0]?.emisii_ultima ? num(ac.astazi.au_emis_la_ultima_bara)+' autori la ultima bară':'Emiteri neconfirmate',
    voci:(o.voci||[]).length+' voci',
    port:o.portofoliu?(o.portofoliu.pozitii===1?'o poziție':num(o.portofoliu.pozitii)+' poziții')+' · LONG '+num(o.portofoliu.long)+' / SHORT '+num(o.portofoliu.short):'',
    portspot:o.spot?.portofoliu?num(o.spot.portofoliu.deschise)+' deschise · net '+num(o.spot.portofoliu.net_usd,2)+' USD':'',
    gen:o.generatii?num(o.generatii.concurenti)+' concurenți · '+num(o.generatii.martori)+' martori':'',
    cerc:o.cercetare?num(o.cercetare.experimente)+' experimente':''};
  const W=1000,H=660,cx=c=>20+c*330,cy=l=>20+l*90,bw=300,bh=58,poz={};
  ORG.forEach(([id,l,c])=>poz[id]=[cx(c),cy(l)]);
  const sag=FLUX.map(([a,b,umbra])=>{const [x1,y1]=poz[a],[x2,y2]=poz[b];const sus=y2<y1;
    const ya=sus?y1:y1+bh, yb=sus?y2+bh:y2; const xa=x1+bw/2, xb=x2+bw/2;
    return '<path class="'+(umbra?'fara-vot':'fx')+'"'+(umbra?' stroke-dasharray="5 5"':'')+' data-a="'+a+'" data-b="'+b+'" data-tip="'+(sus?'i':'d')+'" d="M'+xa+','+ya+' C'+xa+','+(ya+(yb-ya)/2)+' '+xb+','+(ya+(yb-ya)/2)+' '+xb+','+yb+'" fill="none" stroke="'+(sus?'#9b59b6':'#8aa4c2')+'" stroke-width="1.6" marker-end="url(#sag'+(sus?'2':'')+')" opacity=".8"/>'}).join('');
  const noduri=ORG.map(([id,l,c,t])=>{const [x,y]=poz[id];
    return '<g class="nod'+(id===vizSel?' sel':'')+'" data-nod="'+id+'" tabindex="0" role="button" aria-label="'+esc(t)+'"><rect x="'+x+'" y="'+y+'" width="'+bw+'" height="'+bh+'" rx="8"/>'+
      '<text x="'+(x+12)+'" y="'+(y+24)+'" class="t">'+esc(t)+'</text><text x="'+(x+12)+'" y="'+(y+44)+'" class="v">'+esc(vie[id]||'')+'</text></g>'}).join('');
  const d=ORG.find(x=>x[0]===vizSel)||ORG[0];
  setTimeout(()=>animatie('org'),0);
  let extra='';
  if(vizSel==='birouri')extra='<p>Vezi emiterile pe birouri deasupra organigramei.</p>';
  if(vizSel==='voci'&&(o.voci||[]).length)extra='<p>'+o.voci.map(v=>esc(v.nume)).join(' · ')+'</p>';
  const nume=(f,k)=>ORG.find(x=>x[0]===f[k])[3]+(f[2]?' (în umbră)':''), intra=FLUX.filter(f=>f[1]===d[0]).map(f=>nume(f,0)), iese=FLUX.filter(f=>f[0]===d[0]).map(f=>nume(f,1));
  show('vizCorp',panouEmisii(ac)+'<div class="org"><div class="org-graf"><svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Organigrama companiei și circulația informației">'+
    '<defs><marker id="sag" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#8aa4c2"/></marker>'+
    '<marker id="sag2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#9b59b6"/></marker></defs>'+sag+noduri+'<g class="particule"></g></svg>'+
    '<div class="flux-live" id="fluxLive"></div>'+
    '<small class="muted">Linie plină: informația ajunge în decizie. Linie întreruptă: în umbră, se măsoară, dar nu votează. Selectează un nod pentru detalii.</small></div>'+
    '<aside class="org-det"><h3>'+esc(d[3])+'</h3><p>'+esc(d[4])+'</p>'+(vie[d[0]]?'<p><b>Ultimul raport</b> · '+esc(vie[d[0]])+'</p>':'')+
    '<p><b>Primește de la:</b> '+(intra.map(esc).join(', ')||'—')+'</p><p><b>Trimite către:</b> '+(iese.map(esc).join(', ')||'—')+'</p>'+extra+'</aside></div>');
  filtreEmisii($('vizCorp'));
}
$('vizTabs').onclick=e=>{const k=e.target.closest('[data-vtab]')?.dataset.vtab;if(k)location.hash='vizual/'+k};
$('vizCorp').onclick=e=>{const q=e.target.closest('[data-st]');if(q){stSel=q.dataset.st;vizSimplu();return}
  const g=e.target.closest('[data-nod]');if(g){vizSel=g.dataset.nod;vizual('organigrama');return}
  const h=e.target.closest('[data-hn]');if(h){hartaSel=hartaSel===h.dataset.hn?null:h.dataset.hn;vizHarta()}};
$('vizCorp').onkeydown=e=>{const q=e.target.closest('[data-st]');if(q&&(e.key==='Enter'||e.key===' ')){e.preventDefault();stSel=q.dataset.st;vizSimplu();return}
  const g=e.target.closest('[data-nod]');if(g&&(e.key==='Enter'||e.key===' ')){e.preventDefault();vizSel=g.dataset.nod;vizual('organigrama')}};
// Compania ca rețea: straturi ca la o rețea neuronală — surse → birouri → cei 200 de agenți → coordonator/control →
// portofolii → verificare → învățare; liniile arată pe unde circulă informația. Fiecare nod se poate selecta.
let hartaSel=null, hartaFiltru='';
// ---------------------------------------------------------------- Vederea simplă: firma ca o linie de fabricație
// Opt stații, în ordinea în care trece informația. Bilele pornesc din aceleași evenimente reale ca în celelalte vederi.
const STATII=[
 ['piata','🌍','Piața','De aici vin prețurile, în fiecare secundă.','Piața este locul unde oamenii din toată lumea cumpără și vând. Noi doar ne uităm la prețuri: cât costă fiecare lucru chiar acum.','piete'],
 ['ochi','👀','Observatorii','Se uită la fiecare piață și notează tot ce văd.','Observatorii sunt ochii firmei. Nu dorm niciodată: verifică fiecare piață în fiecare secundă și scriu într-un caiet ce s-a schimbat.','piete'],
 ['creier','🧠','Creierele','Calculează direcția și probabilitatea pe orizonturi diferite.','Modelele orare urmăresc piața la secundă. Specialistul istoric compară tiparele de preț și volatilitate la 6 ore. Rețeaua în evaluare nu poate deschide poziții.','modele'],
 ['vot','🗳️','Votul','Mai multe voci votează. Mergem doar dacă sunt de acord.','Nu ne luăm după un singur creier. Mai multe voci, fiecare cu felul ei de a gândi, votează. Dacă nu se înțeleg, nu facem nimic.','panou/decizii'],
 ['paznic','🛡️','Paznicul','Are grijă să nu riscăm prea mult. Poate spune NU.','Paznicul verifică regulile tale: cât avem voie să pierdem la o tranzacție și într-o zi. Dacă o idee e prea riscantă, o oprește.','panou/economie'],
 ['cos','💼','Portofoliul','Cumpără sau vinde — deocamdată doar în simulare.','Aici se fac tranzacțiile. Acum firma lucrează în simulare: prețurile sunt reale, dar banii nu. Așa învață fără să riște.','portofoliu'],
 ['ceas','⏱️','Verificarea','Verificăm direcția calculată la scadență.','La 1 sau 6 ore comparăm fiecare prognoză cu prețul observat. O direcție corectă poate produce pierderi după costuri.','piete'],
 ['scoala','🎓','Școala','Creierele învață din greșeli și devin mai bune.','Notele merg la școală. Creierele care au greșit se corectează, iar din când în când apar creiere noi; cele mai bune rămân, cele slabe pleacă.','panou/invatare']];
const DRUM=[['piata','ochi','tic'],['ochi','creier','emis'],['creier','vot','emis'],['vot','paznic','bara'],['paznic','cos','bara'],['cos','ceas','bara'],['ceas','scoala','invat'],['scoala','creier','invat']];
const ST_CUL={tic:'#1f6feb',emis:'#2e7d32',bara:'#e36209',invat:'#9b59b6'};
let stSel='';
let fluxDate={}, fluxSec=0, fluxLoading=false;
async function vizSimplu(){
  const o=fluxDate.o||{}, d=fluxDate.d||{}, ob=o.observator||{}, net=d.neuronal||{}, l=d.lectii||{};
  const nume=['Piețe Kraken','Observare','Prognoză AI','Selecție','Control de risc','Portofoliu','Verificare','Învățare'];
  const subt=['Instrumente în catalog','Serii orare indexate','Estimări pe 6 ore','Candidați după filtre','Intrări de la '+oraZi(),'Poziții principale','Prognoze verificate','Runde neuronale'];
  const cifre=[num(d.piete?.length),num(d.istorice),num(d.analizate),num(d.piete?.filter(x=>x.motiv==='Candidat pentru verificare').length),
    d.azi!=null?num(d.azi)+' / '+num(d.limita):'—',num(d.deschise),num(l.n),num(net.runda||net.ciclu)];
  const detalii=[
    'Catalogul include piețele spot, activele tokenizate și derivatele. Instrumentele fără cotații rămân vizibile pentru studiu.',
    'Colectorul verifică prețurile, ecartul dintre cumpărare și vânzare și continuitatea seriilor. O oră neîncheiată nu intră în istoric.',
    'Analistul compară impulsul, volatilitatea și mișcarea Bitcoin cu situații trecute. Modelul la o oră și cel la șase ore se evaluează separat.',
    'Selecție la 6 h. '+Object.entries(d.motive||{}).filter(([k])=>k!=='Candidat pentru verificare').sort((a,b)=>b[1]-a[1]).slice(0,4).map(([k,n])=>k+' · '+num(n)).join('　'),
    'Paznicul poate refuza intrări și creșteri de expunere. Opririle, reducerile și ieșirile de protecție rămân disponibile.',
    'Motorul urmărește pozițiile simulate. Registrul de închideri separă rezultatul de comisioane și finanțare.',
    'Comparăm rezultatul observat la scadență cu prognoza fixată înainte. Păstrăm și cazurile refuzate de specialistul istoric.',
    'Rețeaua se antrenează pe ferestre diferite. Evaluarea compară probabilitățile cu un reper simplu. Acest model nu lansează ordine.'
  ];
  const tinta=['piete','companie/birouri','vizual/retea','panou/decizii','panou/economie/control','portofoliu','jurnal','modele'];
  const cul=['#64b5f6','#64b5f6','#aa99ff','#aa99ff','#ffbf6a','#48d4ad','#48d4ad','#aa99ff'];
  const ico=['M3 19V9m6 10V4m6 15v-7m6 7V6','M2 12Q12 -3 22 12Q12 27 2 12M15 12a3 3 0 1 1-6 0a3 3 0 1 1 6 0','M4 5L12 12L4 19M12 12L20 5M12 12L20 19M4 5v14M20 5v14M4 5h16M4 19h16','M3 4H21L14 12V19L10 21V12Z','M12 2L21 6V12Q20 19 12 22Q4 19 3 12V6ZM8 12l3 3 5-6','M3 7H21V20H3ZM8 7V4H16V7M3 12H21M10 12V14H14V12','M21 12a9 9 0 1 1-9-9M8 11l4 4 9-11','M4 9a9 9 0 0 1 16-2l1 3M21 4v6h-6M20 15a9 9 0 0 1-16 2l-1-3M3 20v-6h6'];
  const route=['M240 110H303','M520 110H583','M800 110H863','M975 182V285','M865 358H802','M585 358H522','M305 358H242','M135 286V253Q135 234 154 234H676Q695 234 695 215V183'];
  const sel=Math.max(0,STATII.findIndex(v=>v[0]===(stSel||'creier')));
  const fire=DRUM.map(([a,b,g],i)=>'<path d="'+route[i]+'" class="fx" data-a="'+a+'" data-b="'+b+'" data-g="'+g+'" data-tip="'+(i===7?'i':'d')+'" fill="none" stroke="'+cul[i]+'" stroke-opacity=".72" stroke-width="2" marker-end="url(#sageata31)"/>').join('');
  const etape=STATII.map(([id],i)=>{
    const x=25+(i<4?i:7-i)*280,y=i<4?38:286;
    return '<g data-st="'+id+'" class="etapa31" role="button" aria-pressed="'+(i===sel)+'" aria-label="'+esc(nume[i])+'" tabindex="0" transform="translate('+x+' '+y+')" style="--accent:'+cul[i]+'">'+
      '<rect class="nod31" width="215" height="144" rx="14"/><rect x="16" y="16" width="34" height="34" rx="10" fill="var(--accent)" opacity=".12"/>'+
      '<path transform="translate(21 21)" d="'+ico[i]+'" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" stroke="var(--accent)"/>'+
      '<text x="60" y="39" class="tit31">'+nume[i]+'</text><text x="17" y="90" class="valoare31">'+esc(cifre[i])+'</text>'+
      '<text x="17" y="119" class="camp31">'+subt[i]+'</text><text x="196" y="89" text-anchor="end" class="etnr31">0'+(i+1)+'</text></g>';
  }).join('');
  const html='<div class="flux31"><div class="fluxCap31"><div><small>CIRCUITUL DECIZIEI</small><h2>De la cotație la rezultat</h2></div><div class="right" id="fluxLive" role="status">Se verifică activitatea motorului…</div></div>'+
    '<div class="schema31"><svg viewBox="0 0 1105 458" role="group" aria-label="Cum lucrează firma: opt etape conectate"><defs><marker id="sageata31" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10Z" fill="var(--muted)"/></marker></defs>'+
    fire+'<text x="381" y="222" class="camp31" text-anchor="middle">Recalibrare pe rezultate verificate</text>'+etape+'<g class="particule"></g></svg></div>'+
    '<div class="explic31"><div><small>ETAPA 0'+(sel+1)+' / 08</small><h2>'+nume[sel]+'</h2></div><p>'+esc(detalii[sel])+'</p><a href="#'+tinta[sel]+'">Deschide detaliile ↗</a></div></div>'+
    '<div class="rez31"><span>Ultima actualizare '+time(d.ora)+'</span><span>Rotația orară · '+num(d.procesate)+' / '+num(d.piete?.length)+'</span><span>Observator la 1 h · '+num(ob.actualizari_online)+' exemple învățate</span><span>Orizont 6 h · '+num(l.asteptare)+' în așteptare</span><span>'+esc(net.dispozitiv||'Calcul neuronal')+' · '+esc(net.stare||'se inițializează')+'</span></div>';
  if(page!=='vizual'||tab!=='simplu')return;
  show('vizCorp',html);setTimeout(()=>animatie('simplu'),0);
  if(!fluxLoading&&Date.now()-fluxSec>12000){
    fluxLoading=true;
    const [org,st]=await Promise.all([get('monitor/organigrama',12000).catch(()=>null),get('monitor/studiu',18000).catch(()=>null)]);
    fluxDate={o:org||fluxDate.o,d:st||fluxDate.d};fluxSec=Date.now();fluxLoading=false;
    if(page==='vizual'&&tab==='simplu')vizSimplu();
  }
}
setInterval(()=>{if(!paused&&!document.hidden&&page==='vizual'&&tab==='simplu'&&!fluxLoading)vizSimplu()},20000);
async function vizHarta(){
  let o={},ac={},ag={};
  try{[o,ac,ag]=await Promise.all([get('monitor/organigrama',20000).catch(()=>({})),get('academie',30000).catch(()=>({})),get('m24/agenti',30000).catch(()=>({}))])}catch{}
  if(page!=='vizual'||tab!=='harta')return;
  const birouri=(ac.birouri||[]).map(b=>({id:'B:'+b.desk,t:b.desk+' · '+b.nume,d:num(b.lucreaza)+' din '+num(b.definite)+' cu stare de emitere la ultimul raport'+(b.blocaj?' · blocaj: '+b.blocaj:''),x:b}));
  const agenti=(ag.agenti||[]).map(a=>({id:'A:'+a.agent,t:a.agent+' · '+(a.nume||''),birou:a.birou,stare:a.stare,x:a,
    d:(a.tip_agent||'agent')+' · generația '+(a.generatie??'—')+' · '+(a.stare||'')+(a.delta_usd_post_cro!=null?' · efect '+num(a.delta_usd_post_cro,2)+' USD':'')}));
  const straturi=[
    {t:'Surse',n:[{id:'S:perp',t:'Kraken Futures',d:'cotații la secundă, finanțare, cărți de ordine'},{id:'S:spot',t:'Kraken spot',d:o.spot?num(o.spot.piete)+' piețe':'—'},{id:'S:stiri',t:'Știri',d:'evenimente cu ora disponibilității'}]},
    {t:'Observare',n:[{id:'O:m26',t:'Observatorul M26',d:o.observator?num(o.observator.piete)+' piețe':''},{id:'O:spot',t:'Observatorul spot',d:''},{id:'O:nn',t:'Rețelele neuronale',d:'oră și minut'}]},
    {t:'Birouri',n:birouri},
    {t:'Agenți ('+agenti.length+')',n:agenti,mic:true},
    {t:'Voci',n:(o.voci||[]).map(v=>({id:'V:'+v.k,t:v.nume,d:'votează LONG / SHORT / nimic'}))},
    {t:'Decizie și control',n:[{id:'D:ceo',t:'Coordonatorul (CEO)',d:'combină vocile'},{id:'D:cro',t:'CRO · CFO · Audit',d:'limitele, contabilitatea, auditul'}]},
    {t:'Execuție simulată',n:[{id:'P:m15',t:'Portofoliul (100 locuri)',d:o.portofoliu?(o.portofoliu.pozitii===1?'o poziție':num(o.portofoliu.pozitii)+' poziții'):''},{id:'P:spot',t:'Portofoliul spot',d:o.spot?.portofoliu?num(o.spot.portofoliu.deschise)+' deschise':''}]},
    {t:'Verificare și învățare',n:[{id:'L:verif',t:'Verificarea (60 min / 6 h)',d:''},{id:'L:online',t:'Învățarea online',d:''},{id:'L:gen',t:'Generațiile',d:o.generatii?num(o.generatii.concurenti)+' concurenți':''},{id:'L:cerc',t:'Cercetarea pe istoric',d:o.cercetare?num(o.cercetare.experimente)+' experimente':''}]}];
  const W=1400,H=860,poz={};
  straturi.forEach((L,i)=>{const x=60+i*(W-220)/(straturi.length-1), n=L.n.length;
    L.n.forEach((nd,j)=>{poz[nd.id]=[x,(L.mic?30:60)+(n>1?j*(H-(L.mic?60:120))/(n-1):(H-120)/2)]})});
  const muchii=[];
  const leg=(a,b,tip)=>{if(poz[a]&&poz[b])muchii.push([a,b,tip])};
  ['O:m26','O:nn'].forEach(x=>leg('S:perp',x,'d'));leg('S:spot','O:spot','d');leg('S:stiri','O:m26','d');
  birouri.forEach(b=>{leg('O:m26',b.id,'d');leg('O:nn',b.id,'d')});
  agenti.forEach(a=>leg('B:'+a.birou,a.id,'d'));
  const voci=(o.voci||[]).map(v=>'V:'+v.k);
  agenti.forEach(a=>leg(a.id,'D:ceo','u'));leg('O:nn','D:ceo','u');
  voci.forEach(v=>{leg('O:m26',v,'d');leg(v,'D:ceo','d')});leg('O:nn','V:retea','d');
  leg('D:ceo','D:cro','d');leg('D:cro','P:m15','d');leg('O:spot','P:spot','d');
  leg('P:m15','L:verif','d');leg('P:spot','L:verif','d');leg('O:m26','L:verif','d');
  leg('L:verif','L:online','i');leg('L:verif','L:gen','i');leg('L:cerc','L:gen','i');
  const sel=hartaSel, vecini=new Set(sel?muchii.filter(m=>m[0]===sel||m[1]===sel).flatMap(m=>[m[0],m[1]]):[]);
  const f=hartaFiltru.toLowerCase();
  const toate=straturi.flatMap(L=>L.n.map(nd=>({...nd,mic:L.mic})));
  const potr=nd=>!f||(nd.t+' '+(nd.d||'')).toLowerCase().includes(f);
  const lin=muchii.map(([a,b,tip])=>{const [x1,y1]=poz[a],[x2,y2]=poz[b];const act=sel&&(a===sel||b===sel);
    return '<line class="'+(tip==='u'?'fara-vot':'fx')+'" data-a="'+esc(a)+'" data-b="'+esc(b)+'" data-tip="'+tip+'" x1="'+x1+'" y1="'+y1+'" x2="'+x2+'" y2="'+y2+'" stroke="'+(tip==='i'?'#9b59b6':act?'#1f6feb':'#b8c7da')+'" stroke-width="'+(act?1.6:0.5)+'" opacity="'+(sel&&!act?0.12:act?0.95:0.45)+'"'+(tip==='u'?' stroke-dasharray="3 5"':'')+'/>'}).join('');
  const culoare=nd=>nd.stare==='lucreaza'?'#2e7d32':nd.stare?'#e0a800':nd.id[0]==='B'?'#1f6feb':nd.id[0]==='V'?'#7a4cc2':nd.id[0]==='L'?'#9b59b6':nd.id[0]==='P'?'#e36209':'#476582';
  const nod=toate.map(nd=>{const [x,y]=poz[nd.id];const r=nd.mic?3.2:9, viz=potr(nd), s=nd.id===sel, v=vecini.has(nd.id);
    return '<g class="hn" data-hn="'+esc(nd.id)+'" opacity="'+(!viz||(sel&&!s&&!v)?0.2:1)+'"><circle cx="'+x+'" cy="'+y+'" r="'+(s?r+4:r)+'" fill="'+culoare(nd)+'" stroke="'+(s?'#000':'#fff')+'" stroke-width="'+(s?2:1)+'"><title>'+esc(nd.t+' — '+(nd.d||''))+'</title></circle>'+
      (nd.mic?'':'<text x="'+(x+12)+'" y="'+(y+4)+'" class="hl">'+esc(nd.t.length>28?nd.t.slice(0,27)+'…':nd.t)+'</text>')+'</g>'}).join('');
  const cap=straturi.map((L,i)=>'<text x="'+(60+i*(W-220)/(straturi.length-1))+'" y="16" text-anchor="middle" class="hc">'+esc(L.t)+'</text>').join('');
  const d=toate.find(x=>x.id===sel);
  const intra=muchii.filter(m=>m[1]===sel).map(m=>toate.find(x=>x.id===m[0])?.t).filter(Boolean), iese=muchii.filter(m=>m[0]===sel).map(m=>toate.find(x=>x.id===m[1])?.t).filter(Boolean);
  show('vizCorp','<div class="line"><input id="hartaCauta" placeholder="Caută un birou, un agent, o voce…" value="'+esc(hartaFiltru)+'"><span class="muted small right">'+num(toate.length)+' noduri · '+num(muchii.length)+' legături · verde = lucrează, galben = așteaptă / în examinare</span></div>'+
    '<div class="org"><div class="org-graf harta"><svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Compania ca rețea: '+num(toate.length)+' noduri">'+cap+lin+nod+'<g class="particule"></g></svg><div class="flux-live" id="fluxLive"></div>'+
    '<small class="muted">Informația curge de la stânga la dreapta; liniile mov sunt întoarcerea învățării, cele întrerupte sunt prognoze în umbră, fără vot. Atinge un nod: se aprind legăturile lui.</small></div>'+
    '<aside class="org-det">'+(d?'<h3>'+esc(d.t)+'</h3><p>'+esc(d.d||'')+'</p>'+
      (d.x&&d.x.agent?'<p><b>Birou:</b> '+esc(d.x.birou)+' · <b>Rol:</b> '+esc(d.x.rol||'')+' · <b>Versiune:</b> '+esc(d.x.versiune||'')+'</p><p><b>Părinte:</b> '+esc(d.x.parinte||'—')+' · <b>Origine:</b> '+esc(d.x.origine||'')+'</p><p><b>Schimbări de decizie:</b> '+num(d.x.schimbari)+' · <b>Cazuri comparabile:</b> '+num(d.x.cazuri_comparabile)+'</p><p><a href="#companie/analisti/'+esc(d.x.agent)+'">Fișa completă a agentului</a></p>':'')+
      '<p><b>Primește de la ('+intra.length+'):</b> '+esc(intra.slice(0,12).join(', '))+(intra.length>12?' …':'')+'</p><p><b>Trimite către ('+iese.length+'):</b> '+esc(iese.slice(0,12).join(', '))+(iese.length>12?' …':'')+'</p>'
      :'<h3>Selectează un nod</h3><p>Fiecare punct mic e un agent (analist); cele mari sunt birourile, vocile, coordonatorul, portofoliile și modulele de învățare.</p>')+'</aside></div>');
  setTimeout(()=>animatie('harta'),0);
  const inp=$('hartaCauta'); if(inp){inp.oninput=e=>{hartaFiltru=e.target.value;clearTimeout(inp._t);inp._t=setTimeout(()=>{vizHarta().then(()=>{const i2=$('hartaCauta');if(i2){i2.focus();i2.setSelectionRange(i2.value.length,i2.value.length)}})},250)}}
}
// ---------------------------------------------------------------- Animația circulației informației (toate cele trei moduri)
// Particulele pornesc din EVENIMENTE REALE citite din pulsul aplicației (o dată pe secundă):
//  • o secundă verificată de observator → informația pleacă din surse spre observatoare;
//  • prognoze noi (minutul emis s-a schimbat) → observator → birouri / agenți / voci / rețea;
//  • o bară nouă (decizia orară) → coordonator → control → portofolii;
//  • exemple noi învățate / notate → verificare → învățare și înapoi (mov).
// Între evenimente, un flux de fond slab arată traseele. Fără mișcare dacă sistemul cere „mișcare redusă”.
const ANIM={tip:null,raf:0,part:[],ult:{},ev:[]};
function grupaEv(tip,id){
  id=String(id);
  if(tip==='simplu')return (DRUM.find(d=>d[0]===id)||[])[2]||'emis';
  if(tip==='retea')return id[0]==='i'?'emis':id[0]==='h'?'emis':'emis';
  if(tip==='harta')return ({S:'tic',O:'emis',B:'emis',A:'emis',V:'emis',D:'bara',P:'bara',L:'invat'})[id[0]]||'emis';
  return ({surse:'tic',obs:'emis',spot:'tic',retea:'emis',birouri:'emis',voci:'emis',ceo:'bara',cro:'bara',port:'bara',portspot:'bara',verif:'invat',inv:'invat',gen:'invat',cerc:'invat'})[id]||'emis';
}
function trimite(fx,culoare,durata){
  const svg=fx.ownerSVGElement, g=svg&&svg.querySelector('.particule'); if(!g||ANIM.part.length>220)return;
  let L; try{L=fx.getTotalLength()}catch{return}
  const c=document.createElementNS('http://www.w3.org/2000/svg','circle');
  c.setAttribute('r',fx.closest('.net')?2.6:3.6);c.setAttribute('fill',culoare);c.setAttribute('class','pt');g.appendChild(c);
  if(ANIM.tip==='retea'){c.setAttribute('r',3.2)}
  if(ANIM.tip==='simplu'){c.setAttribute('r',3);c.setAttribute('fill',ST_CUL[fx.dataset.g]||culoare);durata=fx.dataset.g==='tic'?610:1150}
  ANIM.part.push({el:c,fx,L,t0:performance.now(),dur:durata||1400});
}
function salva(grup,n,tipMuchie){
  const svg=$('vizCorp'); if(!svg)return 0;
  let fx=[...svg.querySelectorAll('.fx')].filter(e=>grupaEv(ANIM.tip,e.dataset.a)===grup&&(!tipMuchie||e.dataset.tip===tipMuchie));
  if(!fx.length)return 0;
  for(let k=0;k<n;k++){const e=fx[Math.floor(Math.random()*fx.length)];trimite(e,e.dataset.tip==='i'?'#9b59b6':grup==='bara'?'#e36209':grup==='tic'?'#1f6feb':'#2e7d32',e.dataset.tip==='i'?1800:1200+Math.random()*600)}
  return fx.length;
}
const EV_SIMPLU={emis:'Prognoze noi emise',bara:'Selecție actualizată',invat:'Model actualizat după verificare',notat:'Prognoze verificate',start:'Monitorizare evenimente'};
function evLive(text,cheie){
  if(ANIM.tip==='simplu'){const el=$('fluxLive');if(el&&(EV_SIMPLU[cheie]||!el.textContent))el.textContent=EV_SIMPLU[cheie]||EV_SIMPLU.start;return}
  ANIM.ev.unshift([Date.now(),text]);ANIM.ev=ANIM.ev.slice(0,5);
  const el=$('fluxLive'); if(el)el.innerHTML='<b>Acum:</b> '+ANIM.ev.map(([t,x],i)=>'<span style="opacity:'+(1-i*0.17)+'">'+esc(new Date(t).toLocaleTimeString('ro-RO'))+' · '+esc(x)+'</span>').join('');
}
// Un val prin rețea: intrările se aprind, pachetele pleacă pe legături (mai des pe cele puternice), neuronii se aprind la sosire,
// apoi semnalul ajunge la ieșire. `tare` = val mare, la prognoze noi reale.
function unda(tare){
  document.querySelectorAll('#vizCorp .net.cine:not(.m3d) svg').forEach(svg=>{
    const alege=(sel,n)=>{const L=[...svg.querySelectorAll(sel)];const out=[];
      for(let k=0;k<n&&L.length;k++){const tot=L.reduce((a,e)=>a+(+e.dataset.w||0.05),0);let r=Math.random()*tot,i=0;while(i<L.length-1&&(r-=(+L[i].dataset.w||0.05))>0)i++;out.push(L.splice(i,1)[0])}return out};
    const cul=e=>e.dataset.s==='1'?'#8ff3ff':'#ff9cc0';
    const unu=alege('.fx[data-b^="h"]',tare?46:20);
    new Set(unu.map(e=>e.dataset.a)).forEach(a=>{const n=svg.querySelector('[data-n="'+a+'"]');if(n){n.classList.remove('puls');void n.getBBox();n.classList.add('puls')}});
    unu.forEach(e=>trimite(e,cul(e),850+Math.random()*250));
    const tinte=new Set(unu.map(e=>e.dataset.b));
    setTimeout(()=>{if(page!=='vizual')return;[...svg.querySelectorAll('.fx[data-b="o"]')].filter(e=>tinte.has(e.dataset.a)).forEach(e=>trimite(e,cul(e),750+Math.random()*200))},1000);
  });
}
function evenimente(){
  if(paused||offline||document.hidden)return;
  const p=pulse||{}, u=ANIM.ult, mare=ANIM.tip==='harta'?8:ANIM.tip==='retea'?14:4;
  if(ANIM.tip==='retea'){
    const nou=p.emis&&p.emis!==u.emis&&u.emis!==undefined;
    ANIM.nr=(ANIM.nr||0)+1;
    if(nou){unda(true);Object.values(N3).forEach(n=>val3D(n,true));evLive('val de prognoze noi: semnalul trece prin rețea ('+when(p.emis)+')')}else if(p.pasi?.at(-1)?.[2]&&p.ts-p.pasi.at(-1)[0]<=4&&ANIM.nr%3===0)unda(false);
    ANIM.ult={...u,emis:p.emis};return;
  }
  const flux=p.fluxuri||{}, st=flux.stiri||{};
  const anim=(sursa,n,culoare)=>{
    if(!n)return;
    const dest=sursa==='spot'?'spot':'obs', cod=sursa==='perp'?'O:m26':sursa==='spot'?'O:spot':'O:m26';
    const linii=[...document.querySelectorAll('#vizCorp .fx')].filter(e=>
      ANIM.tip==='harta'?e.dataset.a==='S:'+sursa&&e.dataset.b===cod:
      ANIM.tip==='org'?e.dataset.a==='surse'&&e.dataset.b===dest:e.dataset.a==='piata'&&e.dataset.b==='ochi');
    const cnt=Math.min(60,Math.ceil(n/(sursa==='stiri'?1:10)));
    for(let i=0;i<cnt&&linii.length;i++){
      const linie=linii[i%linii.length];
      setTimeout(()=>{if(!paused&&!offline&&linie.isConnected&&page==='vizual'&&!document.hidden)trimite(linie,culoare,890)},i*900/cnt);
    }
  };
  for(const [src,liste,teinta] of [['perp',p.pasi,'#4ab6ff'],['spot',flux.spot?.pasi,'#39d8b5']]){
    const fereastra=src==='spot'?Math.max(4,(flux.spot?.interval||1)+2):4;
    const noi=(liste||[]).filter(x=>x[0]>(ANIM[src]||p.ts-fereastra)&&p.ts-x[0]<=fereastra&&Date.now()/1000-x[0]<=fereastra+2);
    if(noi.length){
      ANIM[src]=noi.at(-1)[0];
      anim(src,noi.reduce((s,x)=>s+x[2],0),teinta);
    }
  }
  if(st.ts&&st.ts!==ANIM.stiri){
    if(ANIM.stiri!==undefined&&p.ts-st.ts<10)anim('stiri',st.noi+st.corectii,'#ffb347');
    ANIM.stiri=st.ts;
  }
  if(p.emis&&p.emis!==u.emis&&u.emis!==undefined){salva('emis',mare*2);evLive('prognoze noi emise pentru minutul '+when(p.emis),'emis');}
  if(p.ultima_bara&&p.ultima_bara!==u.bara&&u.bara!==undefined){salva('bara',mare);evLive('decizie la bara de '+when(p.ultima_bara/1000),'bara');}
  const inv=(p.actualizari??p.invatat);
  if(inv!=null&&inv!==u.inv&&u.inv!==undefined){salva('invat',mare,'i');salva('invat',2);evLive('modelul a învățat din exemple noi ajunse la verificare','invat');}
  if(p.notat&&p.notat!==u.notat&&u.notat!==undefined){salva('invat',3);evLive('prognoze verificate la maturitate (60 min)','notat');}
  ANIM.ult={tic:p.tic,emis:p.emis,bara:p.ultima_bara,inv,notat:p.notat};
  // Fără puncte aleatorii de fundal. Doar evenimentele noi produc trafic.
}
function cadru(now){
  ANIM.part=ANIM.part.filter(q=>{const k=(now-q.t0)/q.dur;if(k>=1||!q.el.isConnected){q.el.remove();if(k>=1&&q.fx.ownerSVGElement){const n=q.fx.ownerSVGElement.querySelector('[data-st="'+q.fx.dataset.b+'"],[data-n="'+q.fx.dataset.b+'"]');if(n){n.classList.remove('puls');void n.getBBox();n.classList.add('puls')}}return false}
    const pt=q.fx.getPointAtLength(k*q.L);q.el.setAttribute('cx',pt.x);q.el.setAttribute('cy',pt.y);q.el.setAttribute('opacity',k<0.1?k*10:k>0.85?(1-k)/0.15:1);return true});
  if(page==='vizual'&&!document.hidden){
    if(!ANIM.ultEv||now-ANIM.ultEv>1000){ANIM.ultEv=now;evenimente()}
    ANIM.raf=requestAnimationFrame(cadru);
  }else{ANIM.raf=0;ANIM.part.forEach(q=>q.el.remove());ANIM.part=[]}
}
function animatie(tip){
  ANIM.tip=tip;
  if(matchMedia('(prefers-reduced-motion: reduce)').matches){evLive('animația e oprită (setarea „mișcare redusă” a sistemului)');return}
  if(!ANIM.raf)ANIM.raf=requestAnimationFrame(cadru);
  if(!ANIM.ev.length)evLive('urmăresc circulația informației în timp real');else evLive('vedere: '+({org:'arhitectură',harta:'rețeaua companiei',retea:'rețeaua neuronală'})[tip]);
}
// ---------------------------------------------------------------- Rețeaua în 3D (desenată direct, fără biblioteci externe)
// Intrările stau pe un cerc în stânga, neuronii ascunși pe o sferă în mijloc, prognoza în dreapta. Se rotește cu degetul /
// mouse-ul, se apropie cu rotița sau cu două degete. Legăturile, grosimea și culoarea sunt cele reale. Neuronii prin care
// semnalul NU ajunge la prognoză sunt gri cu contur roșu; intrările nefolosite sunt gri.
const N3={};
function diagRetea(r){
  const g=r.diagnostic; if(!g)return '';
  const p=[];
  if(g.valori_stricate)p.push(['down','<b>'+num(g.valori_stricate)+' valori stricate</b> în rețea (trebuie reantrenată)']);
  if(g.neuroni_fara_efect)p.push(['warn','<b>'+num(g.neuroni_fara_efect)+' neuroni</b> din '+num(r.neuroni)+' au o pondere de ieșire sub 2% din maxim. Efectul depinde și de activare.']);
  if(g.neuroni_fara_intrare)p.push(['down','<b>'+num(g.neuroni_fara_intrare)+' neuroni</b> nu primesc nimic de la intrări']);
  if((g.intrari_nefolosite||[]).length)p.push(['warn','intrări aproape nefolosite: <b>'+g.intrari_nefolosite.map(esc).join(', ')+'</b>']);
  if(g.drum_dominant&&g.drum_dominant.pondere_pct>=25)p.push(['warn','un singur drum duce <b>'+num(g.drum_dominant.pondere_pct,0)+'%</b> din semnal ('+esc(g.drum_dominant.intrare)+' → un neuron → prognoză): rețeaua depinde prea mult de el']);
  return '<div class="net-diag">'+(p.length?p.map(([c,t])=>'<span class="'+c+'">⚠ '+t+'</span>').join(''):'<span class="up">✓ Nicio problemă: toate intrările sunt folosite și semnalul ajunge la prognoză pe multe drumuri.</span>')+'</div>';
}
function porneste3D(retele){
  Object.keys(N3).forEach(k=>delete N3[k]);
  document.querySelectorAll('#vizCorp .net.cine[data-retea]').forEach(box=>{
    const r=retele[box.dataset.retea], cv=box.querySelector('canvas'); if(!r||r.eroare||!cv)return;
    const ni=r.intrari.length, nh=r.a.length, P=[], E=[];
    const mi=Math.max(...r.importanta)||1, ma=Math.max(...r.a.map(Math.abs))||1, mx=Math.max(...r.W.flat().map(Math.abs))||1;
    for(let i=0;i<ni;i++){const u=i/ni*2*Math.PI;P.push({x:-1.25,y:0.85*Math.cos(u),z:0.85*Math.sin(u),r:3+6*r.importanta[i]/mi,c:'#4aa3ff',t:r.intrari[i]+' · '+num(r.importanta[i]*100,0)+'%',mort:r.importanta[i]<0.01,g:0})}
    for(let j=0;j<nh;j++){const y=1-2*(j+0.5)/nh, q=Math.sqrt(1-y*y), u=j*2.399963;P.push({x:0.42*q*Math.cos(u),y:0.9*y,z:0.9*q*Math.sin(u),r:3.5+3*Math.abs(r.a[j])/ma,c:'#b388ff',mort:Math.abs(r.a[j])<0.02*ma,g:0})}
    P.push({x:1.35,y:0,z:0,r:11,c:'#ffb347',t:'Prognoza',g:0});
    for(let i=0;i<ni;i++)for(let j=0;j<nh;j++){const w=r.W[i][j];if(Math.abs(w)>=mx*0.2)E.push({a:i,b:ni+j,w:Math.abs(w)/mx,s:w>0})}
    for(let j=0;j<nh;j++)E.push({a:ni+j,b:ni+nh,w:Math.abs(r.a[j])/ma,s:r.a[j]>0,ies:1});
    const n={cv,box,P,E,ni,nh,yaw:-0.5,pitch:0.18,zoom:1,auto:true,pk:[],tval:0};
    N3[box.dataset.retea]=n;
    let d0=null, pin=null; const pts=new Map();
    cv.onpointerdown=e=>{cv.setPointerCapture(e.pointerId);pts.set(e.pointerId,[e.clientX,e.clientY]);n.auto=false;d0=[e.clientX,e.clientY];
      if(pts.size===2){const [a,b]=[...pts.values()];pin=Math.hypot(a[0]-b[0],a[1]-b[1])}};
    cv.onpointermove=e=>{if(!pts.has(e.pointerId))return;pts.set(e.pointerId,[e.clientX,e.clientY]);
      if(pts.size===2&&pin){const [a,b]=[...pts.values()],q=Math.hypot(a[0]-b[0],a[1]-b[1]);n.zoom=Math.min(3,Math.max(0.5,n.zoom*q/pin));pin=q;return}
      n.yaw+=(e.clientX-d0[0])*0.008;n.pitch=Math.max(-1.4,Math.min(1.4,n.pitch+(e.clientY-d0[1])*0.008));d0=[e.clientX,e.clientY]};
    cv.onpointerup=cv.onpointercancel=e=>{pts.delete(e.pointerId);pin=null};
    cv.onwheel=e=>{e.preventDefault();n.zoom=Math.min(3,Math.max(0.5,n.zoom*(e.deltaY<0?1.1:0.9)))};
    cv.ondblclick=()=>{n.auto=true;n.zoom=1;n.pitch=0.18};
  });
  if(!porneste3D.raf)porneste3D.raf=requestAnimationFrame(cadru3D);
}
function val3D(n,tare){
  const now=performance.now(), intr=n.E.filter(e=>!e.ies), k=tare?60:24, alese=new Set();
  if(!intr.length)return;
  const tot=intr.reduce((a,e)=>a+e.w,0);
  for(let q=0;q<k;q++){let r=Math.random()*tot,i=0;while(i<intr.length-1&&(r-=intr[i].w)>0)i++;alese.add(intr[i])}
  alese.forEach(e=>{n.P[e.a].g=1;n.pk.push({e,t0:now+Math.random()*150,dur:900})});
  const tinte=new Set([...alese].map(e=>e.b));
  n.E.filter(e=>e.ies&&tinte.has(e.a)&&e.w>0).forEach(e=>n.pk.push({e,t0:now+1050+Math.random()*150,dur:800}));
}
function cadru3D(now){
  if(page!=='vizual'||tab!=='retea'||!Object.keys(N3).length){porneste3D.raf=0;return}
  const redus=matchMedia('(prefers-reduced-motion: reduce)').matches;
  for(const n of Object.values(N3)){
    const cv=n.cv; if(!cv.isConnected||!n.box.classList.contains('m3d')||document.hidden)continue;
    const w=cv.clientWidth, h=Math.round(Math.min(600,Math.max(320,w*(w<600?0.95:0.6)))), dpr=Math.min(2,devicePixelRatio||1);
    if(cv.width!==Math.round(w*dpr)||cv.height!==Math.round(h*dpr)){cv.width=Math.round(w*dpr);cv.height=Math.round(h*dpr);cv.style.height=h+'px'}
    const g=cv.getContext('2d'); g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h);
    if(n.auto&&!redus)n.yaw+=0.0025;
    // Impulsurile sunt declanșate numai de evenimente observate.
    const cy=Math.cos(n.yaw), sy=Math.sin(n.yaw), cp=Math.cos(n.pitch), sp=Math.sin(n.pitch), S=Math.min(w/3.6,h/2.5)*n.zoom;
    const pr=p=>{const x=p.x*cy+p.z*sy, z0=-p.x*sy+p.z*cy, y=p.y*cp-z0*sp, z=p.y*sp+z0*cp, f=3.2/(3.2+z);return [w/2+x*S*f,h/2-y*S*f,z,f]};
    const Q=n.P.map(pr);
    g.lineCap='round';
    for(const e of n.E){const a=Q[e.a], b=Q[e.b], ad=(a[3]+b[3])/2, mort=n.P[e.a].mort||n.P[e.b].mort;
      g.strokeStyle=mort?'rgba(140,150,170,'+(0.10*ad)+')':(e.s?'rgba(57,213,255,':'rgba(255,92,147,')+Math.min(0.75,(0.10+0.42*e.w)*ad)+')';
      g.lineWidth=(0.4+2.1*e.w)*ad;g.beginPath();g.moveTo(a[0],a[1]);g.lineTo(b[0],b[1]);g.stroke()}
    n.pk=n.pk.filter(q=>{const k=(now-q.t0)/q.dur;if(k<0)return true;if(k>=1){n.P[q.e.b].g=1;return false}
      const a=Q[q.e.a], b=Q[q.e.b], x=a[0]+(b[0]-a[0])*k, y=a[1]+(b[1]-a[1])*k, f=a[3]+(b[3]-a[3])*k;
      g.fillStyle=q.e.s?'#b9f6ff':'#ffc2d8';g.shadowColor=q.e.s?'#39d5ff':'#ff5c93';g.shadowBlur=10;g.beginPath();g.arc(x,y,2.6*f,0,6.283);g.fill();g.shadowBlur=0;return true});
    const ord=n.P.map((p,i)=>i).sort((a,b)=>Q[b][2]-Q[a][2]);
    g.font='12px system-ui,sans-serif';g.textBaseline='middle';
    for(const i of ord){const p=n.P[i], q=Q[i], rr=p.r*q[3]*(1+0.9*p.g);
      g.shadowColor=p.mort?'transparent':p.c;g.shadowBlur=p.mort?0:8+22*p.g;
      g.fillStyle=p.mort?'#5d6679':p.g>0.05?'#ffffff':p.c;g.beginPath();g.arc(q[0],q[1],rr,0,6.283);g.fill();g.shadowBlur=0;
      if(p.mort){g.strokeStyle='#ff5c5c';g.lineWidth=1.4;g.beginPath();g.arc(q[0],q[1],rr+2,0,6.283);g.stroke()}
      if(p.t){g.fillStyle=p.mort?'#8a93a6':'rgba(215,228,255,'+Math.min(1,0.45+0.6*(q[3]-0.7))+')';const st=q[0]<w/2&&i<n.ni;g.textAlign=st?'right':'left';g.fillText(p.t+(p.mort?' (pondere mică)':''),q[0]+(st?-rr-6:rr+6),q[1])}
      p.g*=0.93}
  }
  porneste3D.raf=requestAnimationFrame(cadru3D);
}
$('vizCorp').addEventListener('click',e=>{const b=e.target.closest('[data-net3d]');if(!b)return;const box=b.closest('.net.cine');
  box.classList.toggle('m3d',b.dataset.net3d==='1');box.querySelectorAll('[data-net3d]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)))});
async function vizRetea(){
  let d;try{d=await get('monitor/retea',30000)}catch{show('vizCorp','<p class="muted">Rețeaua nu poate fi citită acum.</p>');return}
  if(page!=='vizual'||tab!=='retea')return;
  const html=Object.values(d.retele||{}).map(r=>{
    if(r.eroare)return '<article class="panel"><h2>Rețeaua „'+esc(r.nume)+'”</h2><p class="muted">'+esc(r.eroare)+'</p></article>';
    const ni=r.intrari.length, nh=r.a.length, W=900, H=Math.max(360,ni*30+40), xi=170, xh=470, xo=800;
    const yi=i=>30+i*(H-60)/Math.max(1,ni-1), yh=j=>20+j*(H-40)/Math.max(1,nh-1), yo=H/2;
    const mx=Math.max(...r.W.flat().map(Math.abs))||1, ma=Math.max(...r.a.map(Math.abs))||1;
    let l='';
    for(let i=0;i<ni;i++)for(let j=0;j<nh;j++){const w=r.W[i][j];if(Math.abs(w)<mx*0.25)continue;
      l+='<line class="fx" data-a="i'+i+'" data-b="h'+j+'" data-tip="d" x1="'+xi+'" y1="'+yi(i)+'" x2="'+xh+'" y2="'+yh(j)+'" data-w="'+(Math.abs(w)/mx).toFixed(3)+'" data-s="'+(w>0?1:-1)+'" stroke="'+(w>0?'#39d5ff':'#ff5c93')+'" stroke-width="'+(0.3+2.2*Math.abs(w)/mx).toFixed(2)+'" opacity=".28"/>'}
    for(let j=0;j<nh;j++){const a=r.a[j];l+='<line class="fx" data-a="h'+j+'" data-b="o" data-tip="d" x1="'+xh+'" y1="'+yh(j)+'" x2="'+xo+'" y2="'+yo+'" data-w="'+(Math.abs(a)/ma).toFixed(3)+'" data-s="'+(a>0?1:-1)+'" stroke="'+(a>0?'#39d5ff':'#ff5c93')+'" stroke-width="'+(0.4+3*Math.abs(a)/ma).toFixed(2)+'" opacity=".4"/>'}
    const imp=r.importanta, mi=Math.max(...imp)||1;
    const ins=r.intrari.map((t,i)=>'<circle class="nrn" data-n="i'+i+'" cx="'+xi+'" cy="'+yi(i)+'" r="'+(4+8*imp[i]/mi).toFixed(1)+'" fill="#4aa3ff"/><text x="'+(xi-12)+'" y="'+(yi(i)+4)+'" text-anchor="end" class="lbl">'+esc(t)+' · '+num(imp[i]*100,0)+'%</text>').join('');
    const hs=r.a.map((a,j)=>'<circle class="nrn" data-n="h'+j+'" cx="'+xh+'" cy="'+yh(j)+'" r="5.5" fill="#b388ff"/>').join('');
    const ist=r.istoric||[], u=ist[ist.length-1]||{};
    return '<article class="panel"><div class="line"><h2>Rețeaua „'+esc(r.nume)+'” · prezice '+esc(r.orizont)+'</h2><span class="right muted">'+num(r.neuroni)+' neuroni ascunși'+(nh<r.neuroni?' (desenați cei mai importanți '+nh+')':'')+'</span></div>'+
      diagRetea(r)+'<div class="net cine m3d" data-retea="'+esc(r.nume)+'"><div class="net-bar"><button data-net3d="1" aria-pressed="true">3D · rotește cu degetul</button><button data-net3d="0" aria-pressed="false">Plat</button></div>'+
      '<canvas class="net3d" aria-label="Rețeaua neuronală '+esc(r.nume)+' în 3D"></canvas><svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Rețeaua neuronală '+esc(r.nume)+'">'+
      '<defs><filter id="glow'+esc(r.nume)+'" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="3.2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>'+
      '<text x="'+xi+'" y="14" text-anchor="middle" class="strat">CE VEDE</text><text x="'+xh+'" y="14" text-anchor="middle" class="strat">CUM GÂNDEȘTE</text><text x="'+xo+'" y="14" text-anchor="middle" class="strat">CE SPUNE</text>'+
      l+'<g filter="url(#glow'+esc(r.nume)+')">'+ins+hs+'<circle class="nrn" data-n="o" cx="'+xo+'" cy="'+yo+'" r="13" fill="#ffb347"/><g class="particule"></g></g>'+
      '<text x="'+(xo+20)+'" y="'+(yo+4)+'" class="lbl">Prognoza</text></svg>'+
      '<small>Legăturile și grosimea lor sunt cele reale ale rețelei (albastru = împinge prognoza în sus, roz = în jos). Impulsurile arată drumul semnalului: pornesc la fiecare val de prognoze noi și mai des pe legăturile puternice.</small></div>'+
      '<div class="stats-grid">'+card('Neuroni în timp',num(r.neuroni),num(ist.length)+' pași înregistrați · '+num(r.incercari)+' neuroni încercați',linie(ist.map(x=>x.neuroni)))+
      card('Calitatea pe date nevăzute (IC)',u.ic_validare!=null?num(u.ic_validare,3):'—','corelația de rang; peste 0 = ordonează corect piețele',linie(ist.map(x=>x.ic_validare),{ref:0}))+
      card('Calitatea live, 24 h (IC)',u.ic_live!=null?num(u.ic_live,3):'—','pe prognozele deja verificate',linie(ist.map(x=>x.ic_live),{ref:0,culoare:'var(--b,#7a4cc2)'}))+
      card('Direcția corectă live, 24 h',u.directie_live!=null?num(u.directie_live*(u.directie_live<=1?100:1),1)+'%':'—','linia punctată = 50%',linie(ist.map(x=>x.directie_live!=null?x.directie_live*(x.directie_live<=1?100:1):null),{ref:50}))+'</div></article>'}).join('');
  show('vizCorp','<p class="muted small">'+esc(d.nota||'')+'</p><div class="flux-live" id="fluxLive"></div>'+html);
  setTimeout(()=>{animatie('retea');porneste3D(d.retele||{})},0);
}
async function tick(){
  clearTimeout(timer);
  if(paused||document.hidden||live)return;
  live=true;
  try{
    const p=await get('monitor/puls',4000);
    if(paused||document.hidden)return;
    pulse=p;offline=false;
    updatePulse();
    if(isMarket()) loadMarkets();
    loadStats();
  }catch{offline=true}
  finally{
    live=false;status();
    if(!demo&&!paused&&!document.hidden) timer=setTimeout(tick,offline?4000:(page==='monitor'||page==='vizual')?1000:3000);
  }
}
function pause(){
  paused=!paused;
  buttonText('pause',paused?'play':'pause',paused?'Reia afișajul':'Pauză afișaj');
  $('pause').setAttribute('aria-pressed',String(paused));
  if(paused) clearTimeout(timer);
  else tick();
  status();
}
$('pause').onclick=pause;
document.addEventListener('visibilitychange',()=>{
  clearTimeout(timer);
  if(!document.hidden){
    tick();
    if(page==='vizual'&&ANIM.tip&&!ANIM.raf)animatie(ANIM.tip);
  }
});


// Prognoze fixe la emitere. Netul este estimat, rezultatul la o oră este mișcarea brută.
const verdict = r => r.motiv===3?'Date insuficiente':r.sens===1?'LONG':r.sens===-1?'SHORT':'Refuz';
const net = r => r.net_long==null||r.net_short==null?null:Math.max(r.net_long,r.net_short);
const reasons = [null,
  'După costuri, niciun sens nu are net estimat pozitiv.',
  'Probabilitățile salturilor nu confirmă sensul cu net estimat pozitiv.',
  'Istoricul sau cotațiile sunt insuficiente. Modelul nu a emis probabilități valide.'];
function table(head,body){
  return '<div class="scroller"><table><thead><tr>'+head.map(h=>'<th scope="col">'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+body+'</tbody></table></div>';
}
const tr = (key, selected, title, cells, sub='', level=0) => '<tr class="'+(selected?'selected':'')+'" data-key="'+esc(key)+'"><td style="padding-left:'+(7+Math.min(level,6)*15)+'px"><button aria-pressed="'+selected+'">'+esc(title)+'</button>'+
  (sub?'<span class="desc muted">'+esc(sub)+'</span>':'')+'</td>'+cells.map(c=>'<td>'+c+'</td>').join('')+'</tr>';
const simple = (head,arr) => arr?.length?table(head,arr.map(row=>'<tr>'+row.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')):'';
function pickRow(id,key){
  const prev=$(id).querySelector('tr.selected');
  if(prev){prev.classList.remove('selected');prev.querySelector('button').setAttribute('aria-pressed','false')}
  const row=Array.from($(id).querySelectorAll('tr[data-key]')).find(el=>el.dataset.key===key);
  if(row){row.classList.add('selected');row.querySelector('button').setAttribute('aria-pressed','true')}
}
const featureNames={
  r5:'Variație la 5 min',r15:'Variație la 15 min',r60:'Variație la 1 h',rv60:'Volatilitate la 1 h',
  compresie:'Volatilitate relativă',spread_pb:'Spread',spread_rel:'Spread relativ',activ:'Activitatea pieței',
  vol_rel:'Volum relativ',piata_r60:'Mediana celorlalte piețe',dispersie:'Dispersia piețelor',btc_r60:'Variația BTC',
  rel_btc:'Diferență față de BTC',ctx_sigma:'Volatilitate de referință',anomalii_1h:'Alerte la 1 h',
  stiri_n:'Număr de știri',stiri_ton:'Tonul știrilor',carte:'Dezechilibrul ordinelor',lider_r15_lag:'BTC la 15 min, decalat'
};
function influences(r,batch){
  const m=r.mediana;
  if(!m)return '<h3>Contribuții indisponibile</h3>'+note('Parametrii de la emitere nu mai sunt în memorie (lot restaurat după repornire sau sumă nevalidată). Restul fișei rămâne valabil.');
  const parts=Object.entries(m.factori);
  const max=Math.max(.01,...parts.map(([,v])=>Math.abs(v)));
  const feature=k=>k==='lider_r15_lag' && batch.permutat?'Lider permutat':featureNames[k]||k;
  const bars=parts.map(([k,v])=>'<div class="factor"><span>'+esc(feature(k))+'</span><div aria-hidden="true"><i style="width:'+
    49*Math.abs(v)/max+'%;'+(v>0?'left:50%':'right:50%')+'"></i></div><b>'+signed(v,2)+' pb</b></div>').join('');
  return '<h3>Ce a influențat estimarea</h3>'+(bars||note('Niciun factor cu aport măsurabil.'))+
    fact('Bază / alți factori',signed(m.baza,2)+' / '+signed(m.rest,2)+' pb')+
    fact('Variație mediană estimată',signed(r.q50,2)+' pb')+fact('Cost estimat',num(r.q50-r.net_long,2)+' pb')+
    note('Contribuții la estimarea modelului, în puncte de bază. 100 pb = 1%.');
}
function explain(r){
  const expanded=activeItem?.simbol===r?.simbol && $('why').querySelector('details')?.open;
  activeItem=r;
  if(!r){show('why',empty('Selectează o piață pentru a urmări analiza.'));return;}
  const batch=lots[lot], then=lot==='anterior';
  const why=r.motiv===0?'După costuri, estimarea pentru '+verdict(r)+' este '+signed(net(r))+' pb. Probabilitatea unui salt '+(r.sens>0?'în sus':'în jos')+' este '+pct(r.sens>0?r.p_sus_mare:r.p_jos_mare)+', față de '+pct(r.sens>0?r.p_jos_mare:r.p_sus_mare)+' în sens opus.':reasons[r.motiv];
  let html='<div class="line"><h2>'+esc(r.simbol.split(':')[0])+'</h2>'+tag(verdict(r),tone(r.sens))+'<span class="right muted">Simulare · 1 h</span></div>'+
    '<h3>De ce '+(r.sens?verdict(r):'se abține')+'?</h3>'+lead(why||'Motiv neînregistrat.')+
    note('Emisă '+when(batch.ts)+' · termen '+when(batch.ts+3600)+' · '+batch.versiune);
  if(then) html+=fact('Mișcare brută la 60 min',r.realizat==null?'Fără rezultat valid':signed(r.realizat)+' pb');
  if(r.motiv!==3){
    html+=influences(r,batch)+'<h3>Ce a observat</h3>'+fact('Mișcare 5 / 15 / 60 min',[r.r5,r.r15,r.r60].map(n=>signed(n)).join(' / ')+' pb')+
      fact('Spread mediu pe 5 min',num(r.spread_pb,2)+' pb')+
      '<h3>Probabilități la termen</h3><div class="probs">'+[r.p_sus_mare,r.p_rest,r.p_jos_mare].map(v=>'<i style="width:'+Math.max(0,100*v)+'%"></i>').join('')+'</div>'+
      '<div class="legend"><span class="up">Salt ↑ '+pct(r.p_sus_mare)+'</span><span>Sub prag '+pct(r.p_rest)+'</span><span class="down">Salt ↓ '+pct(r.p_jos_mare)+'</span></div>'+
      note('Prag de salt ±'+num(r.prag,1)+' pb · 100 pb = 1%')+
      fact('Net LONG / SHORT',signed(r.net_long)+' / '+signed(r.net_short)+' pb')+
      '<details'+(expanded?' open':'')+'><summary>Alte date și intervalul prognozei</summary>'+
      fact('Piață, mediană 60 min',signed(r.piata_r60)+' pb')+fact('Volatilitate 60 min',num(r.rv60,1)+' pb')+
      fact('Activitate',pct(r.activ))+fact('Știri / ton',num(r.stiri_n)+' / '+num(r.stiri_ton,2))+
      fact('Dezechilibru în carte',num(r.carte,2))+fact('Probabilitate creștere',pct(r.p_crestere))+
      fact('P10 / mediană / P90',[r.q10,r.q50,r.q90].map(n=>signed(n)).join(' / ')+' pb')+
      note('Date disponibile la emitere. Unele valori pot fi folosite doar de alte versiuni.')+
      (batch.intrari?'<h3>Intrările versiunii '+esc(batch.versiune)+'</h3>'+chips(batch.intrari.map(k=>featureNames[k]||k)):'')+'</details>';
  }
  show('why',html+note('Simulare M26, fără ordine. Netul afișat este estimativ.'));
}
function markets(keep=false){
  const batch=lots[lot], verified=lot==='anterior', q=normalized($('query').value.trim()), side=$('side').value;
  const list=(batch?.randuri||[]).filter(r=>normalized(r.simbol).includes(q)&&(!side||side===verdict(r)));
  const score=r=>order==='jump'?(r.p_rest==null?null:1-r.p_rest):order==='move'?(r.r60==null?null:Math.abs(r.r60)):net(r);
  list.sort((a,b)=>(order==='symbol'?0:(score(b)??-Infinity)-(score(a)??-Infinity))||a.simbol.localeCompare(b.simbol));
  const size=page==='monitor'?6:20, pages=Math.max(1,Math.ceil(list.length/size));
  if(keep && chosen){
    const idx=list.findIndex(r=>r.simbol===chosen);
    if(idx>=0)pg=Math.floor(idx/size);
  }
  pg=Math.min(pages-1,Math.max(0,pg));
  const part=list.slice(pg*size,(pg+1)*size);
  const selected=part.find(r=>r.simbol===chosen)||part[0];
  chosen=selected?.simbol||'';
  txt('emitted',batch?when(batch.ts)+' · M26':'M26');
  const msg=batch?'Nicio piață pentru filtrele alese.':verified?'Nu există o evaluare în sesiunea curentă. Prima necesită o prognoză ajunsă la termen.':'Nu există încă un lot M26 în sesiunea curentă.';
  show('markets',part.length?table(['Piață','Decizie','Variație 1 h','P(creștere)','Net estimat',verified?'Realizat':'Spread'],
    part.map(r=>tr(r.simbol,r.simbol===chosen,r.simbol.split(':')[0],[
      tag(verdict(r),tone(r.sens)),value(r.r60,1,' pb'),pct(r.p_crestere),value(net(r),1,' pb'),
      verified?value(r.realizat,1,' pb'):r.spread_pb==null?'—':num(r.spread_pb,1)+' pb'])).join('')):empty(msg));
  txt('count',num(list.length)+' din '+num(batch?.randuri.length||0)+' piețe · 100 pb = 1%');
  $('prev').disabled=pg===0;$('next').disabled=pg===pages-1;txt('page',(pg+1)+' / '+pages);
  explain(selected);
}
async function loadMarkets(){
  const key=[pulse.emis,pulse.notat].join('/');
  if(loading||key===lastData)return;
  loading=true;
  try{
    const b=key==='/'?{}:await get('monitor/piete',10000);
    if(paused||document.hidden||!isMarket())return;
    lots=b;lastData=key;markets(true);
  }catch{
    lastData='';lots={};markets();show('markets',empty('Prognozele nu pot fi citite. Reîncerc automat.'));
  }finally{loading=false}
}
function focusSelection(id){
  if(matchMedia('(max-width: 1030px)').matches){
    $(id).focus({preventScroll:true});
    $(id).scrollIntoView({block:'start'});
  }
}
$('markets').onclick=e=>{
  const k=e.target.closest('tr[data-key]')?.dataset.key;
  if(!k||window.getSelection()?.toString())return;
  chosen=k;pickRow('markets',k);explain(lots[lot].randuri.find(r=>r.simbol===k));
  focusSelection('why');
};
$('query').oninput=$('order').onchange=$('side').onchange=()=>{order=$('order').value;pg=0;markets()};
$('prev').onclick=()=>{pg--;markets()};$('next').onclick=()=>{pg++;markets()};
function switches(attr,fn){
  const all=document.querySelectorAll('[data-'+attr+']');
  all.forEach(b=>b.onclick=()=>{all.forEach(a=>a.setAttribute('aria-pressed',String(a===b)));fn(b.dataset[attr])});
}
switches('lot',v=>{lot=v;pg=0;markets(true)});
switches('series',v=>{series=Number(v);updatePulse()});


// Fiecare registru se citește la cerere. Rolurile fixe, ipotezele și unitățile au numărători diferite.
const records = {
  birouri:'academie',analisti:'m24/agenti',arbore:'radar/arbore',unitati:'radar/organizare',
  istorie:'radar/organizare',fluxuri:'radar/invata',voci:'stare',variante:'m26',episoade:'m26',
  pozitii:'stare',inchise:'stare',semnale:'stare',mesaje:'stare',evenimente:'academie/evenimente?pagina=0&pe_pagina=100'
};
const indicators=s=>['activ','lucreaza','calificat','promovat_cercetare','activ_umbra'].includes(s)?'up':
  ['oprit','eroare','respins','retras','arhivat','error'].includes(s)?'down':'';
const label=s=>tag(state(s),indicators(s));
const link=(to,id,name)=>'<button class="link" data-go="'+esc(to)+'" data-id="'+esc(id)+'">'+esc(name)+'</button>';
const chips=a=>(a||[]).map(x=>'<span class="chip">'+esc(x)+'</span>').join('')||'—';
const pair=(n,t)=>num(n)+' / '+num(t);
const nameVoice=k=>({trend:'Trend',revenire:'Revenire',relatii:'Relații',stiri:'Știri',maestri:'Maeștri',ml:'Model complet',istoric:'15 ani',kronos:'Kronos',retea:'Rețea'})[k]||k;
function growth(units){
  const events=units.filter(x=>x.creat_la).map(x=>[+date(x.creat_la),x.tip]).sort((a,b)=>a[0]-b[0]);
  if(!events.length)return '';
  const days=[];
  let offices=0,depts=0;
  for(const [t,type] of events){
    const stamp=new Date(t).toLocaleDateString('ro-RO',{day:'2-digit',month:'2-digit',year:'2-digit'});
    if(type==='departament')depts++;else offices++;
    if(days.at(-1)?.stamp===stamp)days.pop();
    days.push({stamp,offices,depts});
  }
  const sample=days.length>8?Array.from({length:8},(_,i)=>days[Math.round(i*(days.length-1)/7)]):days;
  return '<h3>Unități create până la fiecare dată</h3><div class="growth">'+sample.map(x=>
    '<div><strong>'+num(x.offices+x.depts)+'</strong><div class="bar" aria-label="'+x.offices+' birouri virtuale și '+x.depts+' departamente">'+
    '<i style="height:'+x.depts*78/events.length+'px"></i><i style="height:'+x.offices*78/events.length+'px"></i></div>'+
    '<small>'+x.stamp+'</small></div>').join('')+'</div><div class="growth-key"><span>Birouri virtuale</span><span>Departamente</span></div>'+
    note('Total cumulativ pentru unitățile din registru, inclusiv cele inactive. Sunt marcate numai date de înființare.');
}
function build(d){
  let summary=[], list=[], visual='', info='', filterLabel='Toate stările', reason=d.mesaj||d.motiv, stamp=d.as_of||d.calculat_la||d.acum||(d.editie&&d.ts);
  const row=(x,id,title,sub,group,cells,level=0)=>list.push({x,id:String(id),title,sub,group:state(group),cells,level});
  const a=d.astazi||{}, n=d.numaratori||{}, l=d.locuri||{}, b=d.creier||{}, g=d.generatii||{}, r=d.raport||{};
  switch(tab){
    case 'birouri':
      columns=['Birou','Au emis / definite','Așteaptă','Candidați','Predicții noi'];
      summary=[['Birouri de bază',d.birouri?.length],['Roluri definite',num(a.definiti)],['Au emis la ultima închidere',num(a.au_emis_la_ultima_bara)],['Cu model candidat',d.birouri?.[0]?.emisii_ultima ? num(a.cu_model_antrenat_la_ultima_bara) : '—']];
      info='Academie · ultimul interval închis la '+when(a.ultima_bara)+' · '+(a.urmatorul_job||'Se așteaptă raportul.');
      info+=' · Cercetarea pe Kraken Spot și active tokenizate estimează separat mișcarea dintre orele următoare. Transferul folosește piețe înrudite.';
      for(const x of d.birouri||[]){
        const studiu=pulse?.fluxuri?.birouri?.birouri?.[x.desk];
        row(x,x.desk,x.nume,x.desk+(studiu?' · '+(studiu.transfer||studiu.stare):''),x.blocaj?'Blocaj raportat':x.asteapta?'Așteaptă date':x.emisii_ultima?.emise?'Au emis':'Fără emiteri confirmate',
        [x.emisii_ultima?pair(x.emisii_ultima.emise,x.definite):"—",num(x.asteapta),num(x.in_examinare),num(studiu?.prognoze)]);
      }
      break;
    case 'analisti':{
      const data=(d.agenti||[]).filter(x=>x.tip_agent==='analist academie');
      columns=['Analist','Birou','Stare','Generație','Schimbări'];
      summary=[['Roluri în registru',num(data.length)],['Lucrează',num(data.filter(x=>x.stare==='lucreaza').length)],['Indisponibili',num(data.filter(x=>x.disponibil===false).length)],['Cu generație nouă',num(data.filter(x=>x.generatie>1).length)]];
      info='Registrul M24 · rolurile unui birou pot testa mai multe ipoteze. Poți căuta și după codul biroului.';
      for(const x of data) row(x,x.agent,x.nume,x.agent,x.stare,[esc(x.birou),label(x.stare),num(x.generatie),num(x.schimbari)]);
      reason='Registrul M24 nu are încă analiști. Poți deschide un rol direct din Birouri.';break;
    }
    case 'arbore':
      columns=['Agent și părinte','Gen.','Stare','Prognoze','Verificate'];
      summary=[['Agenți unici',num(n.agenti_unici)],['Activi în simulare',num(n.activi_umbra)],['Generații',num(n.generatii)],['Locuri de calcul libere',pair(l.libere,l.total)]];
      info='Ultimul pas '+when(d.ultimul_pas)+' · limita de descendenți '+num(l.max_descendenti)+' · agenții sunt politici evaluate în lot, fără ordine.';
      for(const x of d.noduri||[]) if(x.tip==='agent') row(x,x.id,x.nume||x.id,'din '+x.parinte,x.stare,
        [num(x.generatie),label(x.stare),num(x.emisii),num(x.mature)],Math.max(0,x.nivel-1));
      break;
    case 'unitati':
    case 'istorie':{
      const units=[...(d.departamente||[]),...(d.birouri_virtuale||[])];
      summary=[['Ipoteze automate',num(n.nascute_automat)],['Birouri virtuale',num(n.birouri_virtuale)],['Departamente',num(n.departamente)],['Calificate',num(n.departamente_calificate)]];
      info=d.conditie_departament?.text||'Registrul unităților create de companie.';
      reason=reason||'Încă nu sunt unități în registru. Pentru un departament sunt necesare cel puțin două birouri virtuale calificate din aceeași familie.';
      if(tab==='unitati'){
        columns=['Misiune','Tip','Membri','Stare'];filterLabel='Toate tipurile';
        for(const x of units) row(x,x.unitate_id,x.misiune,x.unitate_id,x.tip,[esc(state(x.tip)),num(x.membri.length),label(x.stare)]);
      }else{
        visual=growth(units);
        columns=['Activitate','Dată','Stare'];
        const changes=units.flatMap(u=>(u.istoric||[]).map(x=>({...x,u})));
        for(const x of d.refuzuri||[]) changes.push({ts:x.zi*86400000,stare:'refuzat',motiv:x.motiv,u:{unitate_id:x.candidat,misiune:x.misiune}});
        changes.sort((a,b)=>b.ts-a.ts).forEach((x,i)=>row(x,i,x.u.misiune,x.u.unitate_id,x.stare,[when(x.ts),label(x.stare)]));
        info='Istoricul stărilor unităților și ultimele refuzuri. În Jurnal găsești și evenimentele analiștilor.';
      }
      break;
    }
    case 'fluxuri':{
      columns=['Model sau sarcină','Stare','Piețe','Obs. / min','Goluri'];
      const P=pulse, ps=(P?.pasi||[]).filter(x=>P.ts-x[0]<=60);
      if(P&&(P.activ||P.pasi?.length)) row({m26:true,P},'m26','Observator M26 · secundă → oră','procesor',P.activ?'activ':'oprit',
        [label(P.activ?'activ':'oprit'),num(ps.at(-1)?.[1]),num(ps.reduce((a,x)=>a+x[2],0)),pct(1-Math.min(60,ps.length)/60)]);
      summary=[['Fluxuri active',pair(d.activ,d.randuri?.length)],['Sarcini în curs',num(d.lucrari?.in_lucru?.length)],['În coadă',num(d.lucrari?.coada)],['GPU mediu · 1 h',d.gpu_1h?.util_medie==null?'—':num(d.gpu_1h.util_medie,1)+'%']];
      info='Activitatea este stabilită pentru fiecare flux după propriul interval. Observații pe minut = rânduri valide în ultima oră împărțite la 60.';
      const mn=P?.fluxuri?.minut;
      if(mn?.stare)info+=' · Rețeaua la minut · '+mn.stare+' · '+when(mn.ts)+' · '+num(mn.lumanari_noi)+' lumânări · '+num(mn.exemple)+' exemple.';
      (d.randuri||[]).forEach((x,i)=>row(x,x.id+':'+i,x.sarcina,x.dispozitiv?.text,x.stare,
        [label(x.stare),num(x.simboluri?.procesate??x.simboluri?.urmarite),num(x.obs_min?.valoare,1),pct(x.goluri?.rata)]));
      break;}
    case 'voci':{
      columns=['Voce','Pondere','AUC','Stare'];
      const w=Object.entries(b.ponderi||{}), sum=w.reduce((s,[,v])=>s+v,0);
      summary=[['Model principal',b.versiune],['Voci',w.length],['Ultima antrenare',when(b.ultima_antrenare)],['Validare',b.validat?'Validat':'Nevalidat']];
      info='Ponderi normalizate pentru regimul curent · '+(d.regim||'—')+'. Semnalele principale se văd în Portofoliu.';
      for(const [k,v] of w){
        const x=b.experti?.[k]||{}, s=x.motiv?'Fără vot':v?'Cu pondere':'Pondere zero';
        row({k,v,x,b,sum},k,nameVoice(k),k,s,[pct(sum?v/sum:null),num(x.auc,3),tag(s)]);
      }break;
    }
    case 'variante':
      stamp=g.calculat_la;
      columns=['Versiune și părinte','Stare','Exemple','Brier','Alegeri'];
      summary=[['Variante încercate',num(g.variante_incercate)],['Active la termen',num(g.ultimul_termen?.active)],['Actualizări online',num(d.stare?.actualizari_online)],['Următorul termen',when(d.stare?.urmatorul_termen)]];
      for(const x of g.candidati||[])row(x,x.id,numeCandidat(x.id),x.parinte?'din '+x.parinte:x.tip,x.stare,[label(x.stare),num(x.exemple),num(x.brier,4),num(x.alegeri)]);
      info='Ultimii 40 de candidați M26. Scor Brier mai mic înseamnă o prognoză mai bună pe exemple comparabile.';break;
    case 'episoade':
      stamp=r.calculat_la;
      columns=['Piață','La emitere','Mișcare','P(salt)'];
      (r.episoade?.ratate||[]).forEach((x,i)=>row(x,i,x.simbol,state(x.tip),x.tip,[when(x.minut),value(x.miscare_pb,1,' pb'),pct(x.p_salt)]));
      info='Episoade din prognozele de la minutul 00, cu ore care nu se suprapun.';break;
    case 'pozitii':
    case 'inchise':
    case 'semnale':{
      const s=d.setari||{};
      summary=[['Capital',num(d.capital,2)+' USD'],['Azi, de la '+oraZi(),d.capital!=null&&d.inceput_zi!=null?signed(d.capital-d.inceput_zi,2)+' USD':'—'],['Poziții',num(d.pozitii?.length)],['Închise total',num(d.statistici?.nr)]];
      info='Contul principal: pozițiile și închiderile sunt execuții înregistrate în registrul contabil; semnalele sunt intenții ale modelului principal, neexecutate; alegerile M26 (Piețe) sunt virtuale, fără ordine. · '+state(s.mod)+' · ultima bară '+when(d.ultima_bara)+'. '+(tab==='semnale'?'Primele 30 de oportunități din ultimul ciclu. Un semnal nu confirmă o execuție.':tab==='inchise'?'Ultimele 30 de închideri. Registrul integral se află în Panou complet.':'Rezultatul deschis variază cu prețul de marcare.');
      if(d.editie && tab!=='semnale'){
        summary=[['Capital simulat',num(d.capital,2)+' USD'],['Intrări deschise',num(d.notional,2)+' USD'],
          ['Expunere / capital',num(d.levier_intrari,3)+'×'],['Net · '+num(d.confirmate)+' închideri',d.net==null?'—':signed(d.net,2)+' USD']];
        const a=d.alocare||{},nr=d.tranzactii.length;
        info=(tab==='inchise'?'Ultimele '+nr+' închideri · netul include comisioanele, finanțarea înregistrată și ieșirile parțiale. Suma de la intrare include adăugările.':'Valoarea la intrare a pozițiilor rămase, fără acoperirea BTC. Rezultatul deschis este brut, la ultimul preț.')+
          ' O mișcare de 1% în favoarea sau împotriva fiecărei poziții deschise înseamnă aproximativ ±'+num(d.valoare_1pct,2)+' USD la valoarea de intrare, înainte de costuri.'+
          ' '+rezumatLevier(d)+ (d.confirmate<nr?' Închideri cu date incomplete, excluse din netul de mai sus · '+(nr-d.confirmate)+'.':'')+
          (Math.abs(d.abatere)>.01?' Diferență numerar față de registru '+signed(d.abatere,4)+' USD. Majorarea riscului este blocată.':'')+
          (a.buget!=null?' Buget de risc '+num(a.buget,2)+' USD · bază pe loc '+num(a.baza,2)+' USD · ultima evaluare '+time(a.ts)+' · '+num(a.eligibile)+' semnale rezistă la costuri majorate · '+num(a.virtuale)+' rămân la studiu.':'');
      }
      columns=tab==='semnale'?['Instrument','Semnal','Consens','Net estimat','Cost']:['Instrument','Sens','Intrare',tab==='inchise'?'Ieșire':'Preț','Valoare USD',d.editie?(tab==='inchise'?'Net USD':'Brut USD'):'P&L USD'];
      filterLabel='Toate sensurile';
      const data=(tab==='pozitii'?d.pozitii:tab==='inchise'?d.tranzactii:d.oportunitati)||[];
      data.forEach((x,i)=>{
        const dir=tab==='semnale'?Math.sign(x.semnal):typeof x.side==='number'?x.side:String(x.side||x.directie).toUpperCase()==='LONG'?1:-1;
        const side=dir>0?'LONG':dir<0?'SHORT':'Neutru';
        row(x,i,x.simbol||x.symbol,tab==='inchise'?when(x.exit_ts):x.clasa,side,tab==='semnale'?[value(x.semnal,3),num(x.consens),value(x.e_net_pb,1,' pb'),num(x.cost_pb,1)+' pb']:[tag(side+((x.levier??x.leverage)?' · '+num(x.levier??x.leverage)+'×':''),tone(dir)),num(x.intrare??x.entry,5),num(x.pret??x.exit,5),x.notional==null?'—':num(x.notional,2),x.pnl==null?'—':value(x.pnl,2)]);
      });break;
    }
    case 'mesaje':
    case 'evenimente':
      columns=['Eveniment','Ora locală','Tip'];filterLabel='Toate tipurile';
      info='Ultimele '+num((d.mesaje||d.evenimente||[]).length)+(tab==='mesaje'?' mesaje ale motorului, de la cel mai recent.':' evenimente ale academiei din '+num(d.total)+' înregistrate.');
      (d.mesaje||d.evenimente||[]).forEach((x,i)=>row(x,i,x.msg||x.text,x.analyst_id,x.tip||x.nivel,[when(x.ts),label(x.tip||x.nivel)]));break;
  }
  rows=list;
  show('summary',(summary.length?'<div class="stats">'+stats(summary)+'</div>':'')+(info?'<p class="note" style="margin-top:'+(summary.length?12:0)+'px">'+esc(info)+'</p>':'')+visual);
  const age=d._varsta;
  sourceLabel=(stamp?'Raport '+when(stamp):'Citit la '+time(cache[records[tab]]?.ts))+(Number.isFinite(age)&&age>=60?' · din memorie, de acum '+num(age/60)+' min':'');
  txt('source',sourceLabel);
  const old=$('filter').value;
  const types=[...new Set(rows.map(r=>r.group))];
  $('filter').replaceChildren(new Option(filterLabel,''),...types.map(s=>new Option(s,s)));
  if(types.includes(old))$('filter').value=old;
  $('filter').hidden=types.length<2;
  if(!rows.length&&requested&&tab==='analisti'){openAnalyst(requested);return;}
  if(!rows.length){show('list',empty(reason||'Nu sunt înregistrări în acest raport.'));show('details',note('Nicio selecție.'));return;}
  renderList();
}

function analyst(f){
  if(!f.pornita)return empty(f.mesaj||'Analistul nu are încă fișă în academie.');
  const s=f.stare||{},ex=f.exemplu, trials=f.incercari||[];
  const results=trials.slice(-10).reverse().map(t=>[num(t.generatie),t.model,state(t.stare),signed(t.rezultat?.diferenta,3),num(t.rezultat?.bare)]);
  const last=trials.at(-1), now=f.acum;
  return '<div class="line"><h2>'+esc(f.nume)+'</h2>'+label(s.stare)+'</div>'+note(f.analyst_id+' · '+f.birou+' · '+when(f.as_of))+
    (s.blocaj?lead('Blocaj · '+s.blocaj):'')+lead(f.ce_produce)+'<h3>Intrări urmărite</h3>'+chips(f.ce_observa)+
    note('Comparație cu '+f.martor)+fact('Orizonturi',(f.orizonturi||[]).join(' / ')+' h')+
    fact('Ultima prognoză',when(s.ultima_prognoza))+fact('Ultima antrenare',when(s.ultimul_antrenament))+
    (now?'<h3>Ultimele previziuni</h3>'+simple(['Piață','Model','Sens','Ore'],now.prognoze.slice(0,8).map(x=>[x.symbol,x.model,x.tip==='abtinere'?'Refuz':x.sens>0?'LONG':x.sens<0?'SHORT':state(x.tip),x.h])):'')+
    '<h3>Istoric de testare</h3>'+(last?fact('Părinte',last.parinte)+note(last.ipoteza||last.motiv||'Ipoteză nespecificată')+
      simple(['Gen.','Model','Stare','Δ reper','Bare'],results)+note(f.unitate)+note(last.decizie||'Fără verdict înregistrat.'):note('Încă nu există încercări.'))+
    (ex?'<h3>Ultimul rezultat verificat</h3>'+note(when(ex.ts)+' → '+when(ex.maturizat_la))+
      simple(['Model','Scor','Etichete'],(ex.scor||[]).map(x=>[x.model,num(x.valoare,4),num(x.n_etichete)]))+
      simple(['Piață','Model','Net observat'],(ex.prognoze||[]).filter(x=>x.tip==='idee'&&x.sens).slice(0,6).map(x=>[x.symbol,x.model,signed(x.sens>0?x.net_long_pb:x.net_short_pb)+' pb'])):note('Fără exemplu ajuns la termen.'))+
    (f.evenimente||[]).slice(0,3).map(x=>event(x.ts,x.text)).join('')+link('birouri',f.desk,'Vezi biroul '+f.desk);
}
async function inspect(item){
  const x=item.x;
  switch(tab){
    case 'birouri':{
      const data=await get('academie/birou/'+encodeURIComponent(x.desk));
      const f=pulse?.fluxuri?.birouri?.birouri?.[x.desk];
      const cercetare=f?'<h3>Modelul biroului · studiu 1 h</h3>'+note((f.transfer||'Instrumente proprii')+' · '+f.stare+' · '+when(f.ora))+
        fact('Piețe cu istoric',num(f.piete))+fact('Exemple de antrenare',num(f.exemple))+fact('Rezultate istorice separate',num(f.test))+
        fact('Brier istoric · model / reper',f.brier==null?'—':num(f.brier,4)+' / '+num(f.reper,4))+
        fact('Prognoze salvate în această oră',num(f.prognoze))+fact('Verificate ulterior',num(f.verificate))+
        (f.verificate?fact('Brier ulterior · model / reper',num(f.scor_nou,4)+' / '+num(f.reper_nou,4)):'')+
        (f.exemple_azi?.length?simple(['Instrument','Șansă de creștere'],f.exemple_azi.map(([k,p])=>[esc(k),pct(p)])):'')+
        note('Estimare pentru ora care începe la '+when(f.ora+3600)+'. Sunt evaluate separat mișcările cu preț schimbat. Un Brier mai mic este mai bun. Cercetare fără ordine.'):'';
      return '<h2>'+esc(x.nume)+'</h2>'+cercetare+note(x.desk+' · '+num(x.lucreaza)+' din '+num(x.definite)+' cu stare de emitere · '+when(data.ultima_bara))+
        (x.blocaj?lead(x.blocaj):'')+'<h3>Roluri și generații</h3>'+note('G indică ultima ipoteză încercată. Promovarea cere minimum 14 zile și un avantaj măsurat pe aceleași perioade.')+
        ((data.analisti||[]).map(a=>'<div class="fact"><div>'+link('analisti',a.analyst_id,a.nume)+'</div><b>'+esc('G'+num(a.generatie))+' · '+esc(state(a.stare))+'</b></div>').join('')||note('Niciun rol raportat.'))+
        '<h3>Piețe eligibile</h3>'+chips(data.instrumente_eligibile)+fact('Candidați retrași',num(x.retrase));
    }
    case 'analisti':{
      const f=await get('academie/analist/'+encodeURIComponent(x.agent));
      return analyst(f)+(x.cazuri_comparabile?'<h3>Contribuție în simulare</h3>'+
        fact('Decizii schimbate',pair(x.schimbari,x.cazuri_comparabile))+fact('Δ după controlul riscului',signed(x.delta_usd_post_cro,2)+' USD')+
        note('Comparație cu / fără rol, la 1.000 USD pe birou.'):note(x.motiv_fara_usd||x.unde_se_opreste||'Nu există comparație de contribuție.'));
    }
    case 'arbore':{
      const f=await get('radar/agent?id='+encodeURIComponent(x.id));
      const b=f.nastere||{}, u=f.examen||{}, c=f.contraexemplu;
      const person=k=>{
        const agent=rows.find(y=>y.id===k);
        return agent?link('arbore',k,agent.title===k?k:k+' · '+agent.title):esc(k);
      };
      return '<h2>'+esc(x.nume)+'</h2>'+note(x.id+' · generația '+x.generatie+' · '+when(x.creat_la))+
        lead(b.ipoteza||x.motiv||f.motiv||'Ipoteză nedisponibilă.')+
        '<div class="line">'+label(x.stare)+'</div><h3>Linie de origine</h3><div class="family">'+person(x.parinte)+
        '<div><strong>'+esc(x.id)+'</strong>'+((f.copii||[]).map(k=>'<div>'+person(k)+'</div>').join('')||note('Niciun descendent înregistrat.'))+'</div></div>'+
        fact('Model',b.model)+fact('Date',b.date)+fact('Prognoze verificate',pair(x.mature,x.emisii))+
        fact('Zile prospective',pair(u.zile_prospective??x.zile_prospective,u.zile_cerute))+
        '<h3>Condiție de respingere</h3>'+note(b.criteriu_respingere||'—')+lead(u.text||'Niciun examen programat.')+
        simple(['Piață','P estimată','Net','Tip'],(f.predictii||[]).map(y=>[y.symbol,pct(y.p),y.matur?signed(y.net_pb)+' pb':'Așteaptă',state(y.provenienta)]))+
        (c?'<h3>Contraexemplu</h3>'+event(c.emis_la,c.symbol+' · '+pct(c.p)+' · '+state(c.actiune)+' · '+signed(c.net_pb)+' pb')+note(c.regula):'')+note('Rezultate din simulare. Reluările istorice sunt separate de prognozele prospective.');
    }
    case 'istorie':
      return '<h2>'+esc(x.u.misiune)+'</h2>'+event(x.ts,state(x.stare))+lead(x.motiv||'Fără explicație consemnată.')+
        (x.u.tip?link('unitati',x.u.unitate_id,'Deschide unitatea'):note(x.u.unitate_id));
    case 'unitati':{
      const c=x.coordonare?.de_la_infiintare?.shadow_prospectiv;
      return '<h2>'+esc(x.misiune)+'</h2>'+note(x.unitate_id+' · '+state(x.tip))+
        fact('Creat la',when(x.creat_la))+fact('Părinte',x.parinte)+fact('Stare',state(x.stare))+lead(x.motiv||'Fără verdict.')+
        '<h3>Componență</h3>'+(x.membri||[]).map(k=>'<div>'+link(x.tip==='departament'?'unitati':'analisti',k.split('|')[0],k)+'</div>').join('')+
        (c?'<h3>De la înființare · prospectiv</h3>'+fact('Decizii schimbate',pair(c.schimbate,c.perechi))+fact('Mai bune / mai slabe',pair(c.mai_bune,c.mai_proaste))+
          fact('Diferență simulată',c.schimbate_mature?signed(c.dif_pb)+' pb':'Fără rezultate'):fact('Zile cu decizie diferită',pair(x.zile_diferite,x.zile?.length)))+
        '<h3>Istoricul unității</h3>'+(x.istoric||[]).slice(-12).reverse().map(y=>event(y.ts,state(y.stare)+' · '+(y.motiv||'—'))).join('');
    }
    case 'fluxuri':{
      if(x.m26){
        const P=x.P;
        return '<h2>Observator M26</h2>'+lead('Verifică toate piețele în fiecare secundă, prezice ora următoare în fiecare minut și învață din fiecare prognoză ajunsă la termen (o singură actualizare pe etichetă). Simulare, fără ordine.')+
          note('Procesor · '+(P.sursa||'sursă necunoscută'))+fact('Ultimul pas',time(P.pasi?.at(-1)?.[0]))+fact('Ultima prognoză emisă',when(P.emis))+
          fact('Ultima prognoză notată',when(P.notat))+fact('Ultima învățare',when(P.invatat))+fact('Exemple învățate',num(P.actualizari))+
          fact('Versiunea modelului',P.versiune||'—')+fact('Secunde fără verificare (total)',num(P.ratate))+
          note('Obs. / min = cotații noi în ultimele 60 s; goluri = secunde fără pas în ultimele 60 s.')+'<a class="link" href="#modele/variante">Generații M26 '+icon('arrow')+'</a>';
      }
      const c=x.comparat, p=x.prognoza, u=x.urmatoarea;
      return '<h2>'+esc(x.sarcina)+'</h2>'+lead(x.ce_invata||x.eroare)+note(x.dispozitiv?.text||'Dispozitiv necunoscut')+
        fact('Ultimul pas',x.durata_s==null?'—':num(x.durata_s,2)+' s')+fact('Observații valide în 1 h',num(x.obs_min?.n))+
        note(x.goluri?.definitie||x.nota||'')+fact('Ultima prognoză verificată',when(p?.ts))+
        (p?.cu_sens?fact('Direcții corecte',pair(p.nimerite,p.cu_sens)):'')+
        (c?'<h3>Ce a testat</h3>'+event(c.ts,c.ce)+(c.neuroni!=null?fact('Neuroni / încercări',pair(c.neuroni,c.incercari))+
          fact('Neuron nou',c.acceptat?'Păstrat':'Respins')+fact('IC validare / 24 h',num(c.ic_validare,3)+' / '+num(c.ic_live_24h,3)):'')+
          (c.analist?link('analisti',c.analist,c.analist+' · '+state(c.stare))+note(c.decizie||c.model):'')+
          (c.specialist?fact('Specialist',c.specialist)+fact('Brier / reper',num(c.brier,4)+' / '+num(c.brier_reper,4)):''):note('Fără comparații consecutive.'))+
        fact('Următoarea rulare',when(u?.ts))+note(u?.cum||'Moment neprecizat.');
    }
    case 'voci':
      return '<h2>'+esc(nameVoice(x.k))+'</h2>'+lead(x.x.motiv||'Pondere în combinația modelului principal · '+pct(x.sum?x.v/x.sum:null))+
        fact('AUC',num(x.x.auc,4))+fact('Sharpe',num(x.x.sr,3))+fact('Pondere brută',num(x.v,3))+
        '<h3>Versiuni ale ansamblului</h3>'+simple(['Model','Antrenare','Exemple','AUC','Stare'],(x.b.modele||[]).map(m=>[m.version,when(m.ts),num(m.n_rows),num(m.auc,3),m.eticheta||'—']))+
        note('Ponderea arată influența relativă în model. Acuratețea și profitul se verifică separat.');
    case 'variante':
      return '<h2>'+esc(numeCandidat(x.id))+'</h2>'+note(x.id+' · creat '+when(x.nascut)+' · '+state(x.tip))+lead(x.ipoteza||x.motiv||'Versiune de referință')+
        fact('Părinte',x.parinte)+fact('Stare',state(x.stare))+fact('Ore de calcul',num(x.ore_calcul,3))+
        fact('Net estimat',x.alegeri?signed(x.net_estimat_pb)+' pb':'Fără alegeri')+note('Estimare pe cohorta 00, la mijlocul cotației, fără execuție.')+
        '<h3>Ce s-a modificat</h3>'+(Object.entries(x.schimbat||{}).map(([k,v])=>fact(k,JSON.stringify(v))).join('')||note('Nu există modificări declarate.'))+note(x.motiv||'');
    case 'episoade':
      return '<h2>'+esc(x.simbol)+'</h2>'+lead(state(x.tip))+fact('Prag',num(x.prag_pb,1)+' pb')+fact('Prima alertă',when(x.prima_alerta))+
        fact('Prima atingere',when(x.prima_atingere))+fact('Cauză verificată',x.cauza||'Necunoscută')+'<h3>Ipoteze de verificat</h3>'+chips(x.ipoteze);
    case 'semnale':
      return '<h2>'+esc(x.simbol)+'</h2>'+fact('Semnal combinat',signed(x.semnal,3))+fact('Mișcare estimată',signed(x.miscare_pct,2)+'%')+
        fact('Cost',num(x.cost_pb,2)+' pb')+fact('Net estimat',signed(x.e_net_pb,2)+' pb')+'<h3>Semnalele vocilor</h3>'+
        Object.entries(x.voci||{}).map(([k,v])=>fact(nameVoice(k),signed(v,2))).join('');
    case 'pozitii':
    case 'inchise':
      return '<h2>'+esc(x.simbol||x.symbol)+'</h2>'+lead(x.motiv||x.reason||'Motiv neînregistrat.')+
        fact('Levier la intrare',num(x.levier??x.leverage)+'×')+
          (x.plan?fact('Decizia automată',x.plan.motiv)+fact('Avantaj după stres',num(x.plan.avantaj_pb,2)+' pb')+
          fact('Plafon după lichiditate și risc',num(x.plan.plafon_usd,2)+' USD'):'')+
        (x.notional!=null?fact('Valoare la intrare',num(x.notional,2)+' USD'):'')+
        (x.risc!=null?fact('Risc planificat',num(x.risc,2)+' USD'):'')+
        (x.complet?fact('Comisioane',signed(x.comisioane,4)+' USD')+fact('Finanțare',signed(x.finantare,4)+' USD')+fact('Ieșiri parțiale',num(x.partiale)):'')+
        fact(x.complet?'Net în registru':'Rezultat',x.pnl==null?'Date incomplete':signed(x.pnl,4)+' USD')+
        (tab==='pozitii'?fact('Stop',num(x.stop,5)):fact('Închidere',when(x.exit_ts)));
    default:
      return '<h2>'+esc(state(x.tip||x.nivel))+'</h2>'+event(x.ts,x.text||x.msg)+
        (x.analyst_id?link('analisti',x.analyst_id,x.analyst_id):'');
  }
}

async function openAnalyst(id){
  const token=++detailToken;
  show('list',note('Fișă individuală din academie · registrul agregat nu conține acest rol.')+link('birouri',id.split('-')[0],'Înapoi la birou'));
  show('details',note('Se citește fișa…'));
  try{
    const f=await get('academie/analist/'+encodeURIComponent(id));
    if(token===detailToken)show('details',analyst(f));
  }catch{if(token===detailToken)show('details',empty('Fișă indisponibilă.'))}
}
async function choose(item){
  const token=++detailToken;
  activeItem=item;
  detailId=item?.id||'';
  if(!item){show('details',empty('Selectează o înregistrare.'));return;}
  pickRow('list',detailId);
  show('details',note('Se citește fișa…'));
  try{
    const html=await inspect(item);
    if(token===detailToken) show('details',html);
  }catch{if(token===detailToken)show('details',empty('Fișa nu este disponibilă. Reîncearcă selectând rândul.'))}
}
const numeCandidat=id=>String(id??'—').replace(/^inghetat@(\d+)$/,(_,t)=>'Campionul înghețat la '+when(+t));
function renderList(){
  $('list').classList.toggle('jurnal',page==='jurnal');
  const q=normalized($('search').value.trim()),type=$('filter').value;
  items=rows.filter(r=>(!type||r.group===type)&&normalized([r.id,r.title,r.sub,r.group,r.x.birou,r.x.parinte,r.x.motiv].join(' ')).includes(q));
  const pick=items.find(r=>r.id===(requested||detailId))||items[0];
  const direct=requested;
  requested='';
  show('list',items.length?table(columns,items.map(r=>tr(r.id,r===pick,r.title,r.cells,r.sub,r.level)).join(''))+note(num(items.length)+' din '+num(rows.length)+' înregistrări'):empty('Niciun rezultat. Schimbă filtrul sau termenul căutat.'));
  if(direct&&tab==='analisti'&&!items.some(r=>r.id===direct)){openAnalyst(direct);return;}
  if(pick===activeItem&&pick)return;
  choose(pick).then(()=>{if(direct && pick===activeItem)focusSelection('details')});
  if(direct) {
    const row=$('list').querySelector('.selected');
    if(row)row.closest('.scroller').scrollTop=Math.max(0,row.offsetTop-row.closest('table').offsetTop-48);
  }
}
async function readReport(force=false){
  const rapid=!demo&&['pozitii','inchise'].includes(tab)&&pulse?.mod!=='real';
  const key=rapid?'monitor/portofoliu':records[tab],token=++requestToken;
  const old=cache[key];
  activeItem=null;
  ++detailToken;
  show('source','');show('list',empty('Se citește raportul… La primul acces, calculul poate dura până la un minut.'));show('details','');show('summary','');
  $('filter').disabled=$('search').disabled=$('refresh').disabled=true;
  rows=[];items=[];
  try{
    if(!old||force||rapid||Date.now()-old.ts>60000){
      const data=await get(key,rapid?20000:75000);
      if(token!==requestToken)return;
      cache[key]={data,ts:demo?demo['monitor/puls'].ts*1000:Date.now()};
    }
    build(cache[key].data);
  }catch{
    if(token===requestToken){
      if(tab==='analisti'&&requested)openAnalyst(requested);
      else show('list',empty('Raport indisponibil. Încearcă din nou folosind Actualizează.'));
    }
  }finally{if(token===requestToken)$('filter').disabled=$('search').disabled=$('refresh').disabled=false}
}
$('list').addEventListener('click',e=>{
  const id=e.target.closest('tr[data-key]')?.dataset.key;
  if(id&&!window.getSelection()?.toString())choose(items.find(x=>x.id===id)).then(()=>focusSelection('details'));
});
$('explore').addEventListener('click',e=>{
  const b=e.target.closest('[data-go]');
  if(!b)return;
  const target='#companie/'+b.dataset.go+'/'+encodeURIComponent(b.dataset.id);
  if(location.hash===target)navigate();else location.hash=target;
});
$('refresh').onclick=()=>readReport(true);
let debounce;
$('search').oninput=()=>{clearTimeout(debounce);debounce=setTimeout(renderList,180)};
$('filter').onchange=renderList;
const menu=[
  ['Portofolii',[['monitor','Ansamblu','grid'],['portofoliu','Portofoliu'],['vizual/trend','Trend săptămânal','monitor'],['vizual/model','Model antrenat','modele']]],
  ['Piețe și decizii',[['piete','Piețe'],['vizual/grafic','Grafic cu figuri','monitor'],['vizual/decizii','Decizii și dovezi','check'],['jurnal','Jurnal']]],
  ['Hărți vii',[['vizual/viu','Rețeaua vie','scan'],['vizual/organigrama','Organigramă','companie'],['vizual/harta','Compania ca rețea','group'],['vizual/retea','Rețeaua neuronală','modele']]]
], rest=[
  ['Companie și cercetare',[['companie/birouri','Birouri','building'],['companie/analisti','Analiști','agent'],['companie/arbore','Genealogie','companie'],['companie/unitati','Departamente','modele','companie/arbore'],['companie/istorie','Istoric departamente','history','companie/arbore'],['modele','Modele AI'],['vizual/simplu','Cum lucrează firma','grid'],['vizual/scalp','Scalping','piete'],['vizual/astra','Astra','search']]],
  ['Panou complet',[['panou/economie','Economie','portofoliu'],['panou/decizii','Decizii și direcție','check'],['panou/invatare','Învățare și creiere','modele'],['panou/firma','Compania completă','companie']]]
];
let restDeschis=false;
$('nav').onclick=e=>{if(e.target.closest('summary'))restDeschis=!$('totRestul').open};
function navigate(){
  const [name,view,key]=location.hash.slice(1).split('/');
  page=Object.hasOwn(pages,name)?name:'monitor';
  ++requestToken;++detailToken;clearTimeout(debounce);
  detailId='';requested='';
  if(key){try{requested=decodeURIComponent(key)}catch{}}
  const sub=groups[page];
  tab=sub?(Object.hasOwn(sub,view)?view:Object.keys(sub)[0]):'';
  const route=page==='companie'||page==='panou'||page==='vizual'?page+'/'+tab:page;
  // Meniul (24.12): 12 intrări la vedere, pe grupe; restul stă sub „Tot restul”. Paginile fără intrare proprie (al patrulea câmp: rândul care le ține) se deschid din filele lor.
  const activ=k=>k===route||menu.concat(rest).some(g=>g[1].some(x=>x[0]===route&&x[3]===k));
  const grupe=l=>l.map(([g,r])=>'<div>'+g+'</div>'+r.filter(x=>!x[3]).map(([k,v,i])=>'<a href="#'+k+'" '+(activ(k)?'aria-current="page"':'')+'>'+icon(i||k)+v+'</a>').join('')).join('');
  const nrRest=rest.reduce((n,g)=>n+g[1].filter(x=>!x[3]).length,0), inRest=rest.some(g=>g[1].some(x=>x[0]===route));
  show('compact',menu.concat(rest).map(([g,r])=>'<optgroup label="'+g+'">'+r.map(([k,v])=>'<option value="'+k+'" '+(route===k?'selected':'')+'>'+v+'</option>').join('')+'</optgroup>').join(''));
  $('compact').value=route;
  show('nav',grupe(menu)+'<details id="totRestul"'+(restDeschis||inRest?' open':'')+'><summary>'+icon('settings')+'Tot restul<small>'+nrRest+'</small></summary>'+grupe(rest)+'</details>');
  txt('title',page==='companie'||page==='panou'||page==='vizual'?sub[tab]:pages[page]);
  $('overview').hidden=page!=='monitor';
  const studio=$('studio');
  if(studio){
    if(page==='piete')$('market').before(studio);
    else $('overview').prepend(studio);
    studio.classList.toggle('catalog31',page==='piete');
    if(page==='piete')window.dispatchEvent(new Event('catalog-kraken'));
  }
  // curățenia 21.12: tabelele piețelor (direcția la 6 h și prognozele M26) stau numai în pagina Piețe; Ansamblu are legătura spre ele
  $('market').hidden=page!=='piete';
  $('explore').hidden=isMarket()||page==='panou'||page==='vizual';
  $('vizual').hidden=page!=='vizual';
  if(page==='vizual')vizual(tab);
  $('panou').hidden=page!=='panou';
  document.body.classList.toggle('cu-panou',page==='panou');
  if(page==='panou')panou(key||'');
  else panouInchide();
  if(page==='panou'||page==='vizual'){}
  else if(isMarket()){
    txt('marketTitle',page==='monitor'?'Prognoze pe piețe':'Prognoze la o oră · M26');
    markets(true);
  }else{
    const file=page==='companie'?['arbore','unitati','istorie']:null; // departamentele și istoricul lor stau ca file lângă genealogie
    $('subnav').hidden=!!file&&!file.includes(tab);
    show('subnav',Object.entries(sub).filter(([k])=>!file||file.includes(k)).map(([k,v])=>'<button data-tab="'+k+'" aria-pressed="'+(k===tab)+'">'+esc(v)+'</button>').join(''));
    $('search').value='';$('filter').value='';
    txt('listTitle',({birouri:'Birouri de bază',analisti:'Registrul analiștilor',arbore:'Agenți și generații',unitati:'Structura companiei',istorie:'Istoricul schimbărilor'})[tab]||sub[tab]);
    readReport();
  }
  updatePulse();status();tick();
  window.scrollTo(0,0);
}
$('compact').onchange=e=>{location.hash=e.target.value};
$('subnav').onclick=e=>{if(e.target.dataset.tab)location.hash=page+'/'+e.target.dataset.tab};
// puntea pentru paginile din fișiere separate: starea curentă (numai citire) și cele patru unelte comune
Object.defineProperties(window,{page:{get:()=>page,configurable:true},tab:{get:()=>tab,configurable:true},paused:{get:()=>paused,configurable:true},pulse:{get:()=>pulse,configurable:true},cerut:{get:()=>requested,configurable:true}});
Object.assign(window,{get,show,esc,when});
window.addEventListener('hashchange',navigate);
navigate();
})();
