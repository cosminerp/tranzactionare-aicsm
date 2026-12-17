(() => {
'use strict';
const el = id => document.getElementById(id);
const esc = v => String(v ?? '—').replace(/[<>"'&]/g,c=>({'<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','&':'&amp;'}[c]));
const n = (v, d=0) => Number.isFinite(v) ? v.toLocaleString('ro-RO',{minimumFractionDigits:d,maximumFractionDigits:d}) : '—';
const pct = v => Number.isFinite(v) ? n(v*100,1)+'%' : '—';
const semn = v => v>0?'+':'';
const data = t => new Date(t*1000).toLocaleString('ro-RO',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'});
const cifra = (v,d=1) => '<span class="'+(v>0?'up':v<0?'down':'')+'">'+semn(v)+n(v,d)+'</span>';
let snapshot, pagina=0, alegere, tema='noapte', ocupat=false;
try {tema=localStorage.getItem('ew-tema')||tema;} catch {}
function aplica(){
  document.documentElement.style.colorScheme=tema==='zi'?'light':'dark';
  el('tema').textContent=tema==='zi'?'☾  Temă închisă':'☀  Temă luminoasă';
}
aplica();
el('tema').onclick=()=>{tema=tema==='zi'?'noapte':'zi';aplica();try{localStorage.setItem('ew-tema',tema)}catch{}};
const kpi=(t,v,d)=>'<div><span>'+t+'</span><strong>'+v+'</strong><span>'+d+'</span></div>';
function grafic(val){
  if(!val?.length)return '';
  const min=Math.min(...val), max=Math.max(...val), x=i=>i*390/(val.length-1);
  const pts=val.map((v,i)=>x(i).toFixed(2)+','+(max===min?50:90-80*(v-min)/(max-min)).toFixed(2)).join(' ');
  return '<svg viewBox="0 0 390 102" role="img" aria-label="Prețuri de închidere în ultimele 48 de ore" class="liniePret"><defs><linearGradient id="sp31" x1="0" x2="0" y1="0" y2="1"><stop stop-color="currentColor" stop-opacity=".28"/><stop offset="1" stop-color="currentColor" stop-opacity=".01"/></linearGradient></defs><path d="M0 10H390 M0 50H390 M0 90H390" stroke="var(--edge)" stroke-dasharray="4 5"/><polygon points="0,102 '+pts+' 390,102" fill="url(#sp31)"/><polyline points="'+pts+'" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"/></svg>';
}
function suprapunere(f){
  if(!f?.trecut?.length||!f.acum?.length)return '';
  const val=[...f.acum,...f.trecut], lo=Math.min(...val), hi=Math.max(...val);
  const linie=(v,c,d)=>'<polyline points="'+v.map((a,i)=>(390*i/(v.length-1)).toFixed(1)+','+(lo===hi?50:90-80*(a-lo)/(hi-lo)).toFixed(2)).join(' ')+'" fill="none" stroke="'+c+'" stroke-dasharray="'+d+'" stroke-width="2.1"/>';
  return '<div class="linie31"><b>Suprapunere la 24 h</b><span class="right muted">Studiu</span></div>'+
    '<svg class="liniePret" viewBox="0 0 390 102" role="img" aria-label="Evoluții procentuale cu aceeași bază de pornire"><path d="M0 10H390M0 50H390M0 90H390" stroke="var(--edge)" stroke-dasharray="4 5"/>'+linie(f.trecut,'#eea74c','5 3')+linie(f.acum,'#508fff','none')+'</svg>'+
    '<p class="muted">Albastru · acum '+cifra(f.acum.at(-1),2)+'%　Portocaliu · '+data(f.ora)+' '+cifra(f.trecut.at(-1),2)+'%. Ambele pornesc de la 0%. În cele 6 ore următoare, exemplul istoric a variat cu '+cifra(f.ulterior,2)+'%.</p>'+
    '<p>Probabilitate de creștere pe 6 h după forma traseului · '+pct(f.p)+'</p><p class="muted">'+(f.n?'Brier pe aceleași '+n(f.n)+' ferestre · formă '+n(f.brier,4)+' · model curent '+n(f.reper,4)+'. Mai mic este mai bun.':'Încă nu sunt ferestre comune de test.')+' Fără influență asupra ordinelor.</p>';
}
function detaliu(r){
  if(!r){el('detaliu31').innerHTML='<h2>Analiza pieței</h2><p class="muted">Nicio piață pentru selecția curentă.</p>';return}
  let h='<small>'+esc(r.tip).toUpperCase()+(r.marja?' · MARJĂ DISPONIBILĂ':'')+'</small><div class="linie31"><h2>'+esc(r.nume)+'</h2><b class="right">'+n(r.mid,r.mid<1?6:2)+'</b></div>';
  if(r.tendinta!=null)h+='<div class="motiv31">Următoarea citire · studiu</div><p>Probabilitate de creștere dacă prețul se schimbă · '+pct(r.tendinta)+'. Evaluare pe cotația următoare, la 30–150 s.</p>';
  if(r.proba){
    const t=r.proba;
    h+='<div class="motiv31">Test la 6 h · '+(t.sens===1?'Creștere':t.sens===-1?'Scădere':'Așteptare')+'</div><p>Scădere '+pct(t.jos)+' · zonă de cost '+pct(t.neutru)+' · creștere '+pct(t.sus)+'</p><p class="muted">Intrare teoretică la ora următoare. Prag ±30 pb. Model în evaluare.</p>';
  }
  if(r.p!=null){
    h+='<div class="linie31"><span class="muted">48 de închideri orare</span><span class="right">'+cifra(100*(r.traseu.at(-1)/r.traseu[0]-1),2)+'%</span></div>'+grafic(r.traseu)+suprapunere(r.forma24);
    h+='<div class="linie31"><span class="up">Creștere '+pct(r.p)+'</span><span class="right down">Scădere '+pct(1-r.p)+'</span></div><div class="bal31"><i style="width:'+Math.round(r.p*100)+'%"></i></div>';
    h+='<div class="linie31"><b>Istoric similar</b><span class="right muted">'+n(r.n)+' cazuri</span></div>';
    h+=r.istoric.map(([t,v])=>'<div class="linie31"><span>'+data(t)+'</span><span class="right">'+cifra(v,2)+'% la 6 h</span></div>').join('');
    if(r.regim)h+='<div class="linie31 muted"><span>Regim de volatilitate</span><span class="right">'+(r.regim.ultima?'Schimbat '+data(r.regim.ultima):'Stabil în eșantion')+'</span></div>';
    h+='<div class="motiv31">'+esc(r.motiv)+'</div><p class="muted">Cost estimat '+n(r.cost,1)+' pb · '+n(r.corecte)+' din '+n(r.verificari)+' direcții corecte în testul istoric. Scor Brier '+n(r.brier,3)+' (reper 0,250).</p>';
  } else h+='<div class="motiv31">'+esc(r.motiv)+'</div><p class="muted">Calculăm doar pe intervale închise. Lipsa unei estimări exclude acest specialist din decizie.</p>';
  h+='<p class="muted" style="margin-top:8px">'+esc(r.moment)+'</p>';
  el('detaliu31').innerHTML=h;
}
function tabel(){
  const q=el('cauta31').value.trim().toUpperCase(), tip=el('clasa31').value;
  const rows=(snapshot?.piete||[]).filter(r=>(r.nume+' '+r.cod).toUpperCase().includes(q)&&(tip==='Toate piețele'||r.tip===tip||(tip==='Cu marjă'&&r.marja)));
  const nr=el('studio').classList.contains('catalog31')?16:6;
  pagina=Math.max(0,Math.min(pagina,Math.ceil(rows.length/nr)-1));
  const select=rows.slice(pagina*nr,pagina*nr+nr);
  const r=select.find(x=>x.id===alegere)||select[0];
  el('nr31').textContent=n(rows.length)+' rezultate';
  el('inapoi31').disabled=!pagina;el('dupa31').disabled=(pagina+1)*nr>=rows.length;
  el('tabel31').innerHTML=select.length?'<table><thead><tr><th>Piață</th><th>Sens</th><th>Prob.</th><th>Net estimat</th><th>Evaluare</th></tr></thead><tbody>'+select.map((x,i)=>'<tr data-nr="'+i+'" class="'+(x===r?'ales31':'')+'"><td><button>'+esc(x.nume)+'</button><small>'+esc(x.tip)+'</small></td><td>'+(x.sens===1?'<span class="up">↗ Sus</span>':x.sens===-1?'<span class="down">↘ Jos</span>':'—')+'</td><td>'+pct(x.sens===-1?1-x.p:x.p)+'</td><td>'+(x.net==null?'—':cifra(x.net)+' pb')+'</td><td>'+esc(x.motiv)+'</td></tr>').join('')+'</tbody></table>':'<p class="muted">'+(snapshot?.piete?.length?'Nicio potrivire.':'Se verifică sursele publice și istoricul Kraken…')+'</p>';
  detaliu(r);
  el('tabel31').onclick=e=>{const tr=e.target.closest('tr[data-nr]');if(tr){alegere=select[+tr.dataset.nr].id;tabel()}};
  el('stare31').textContent='Pagina '+(pagina+1)+' din '+Math.max(1,Math.ceil(rows.length/nr))+' · 100 pb = 1%';
}
for(const id of ['cauta31','clasa31'])el(id).oninput=()=>{pagina=0;alegere=null;tabel()};
el('dupa31').onclick=()=>{pagina++;tabel()};el('inapoi31').onclick=()=>{pagina--;tabel()};
async function actualizeaza(){
  if(ocupat||document.hidden||el('studio').closest('[hidden]')||el('pause').getAttribute('aria-pressed')==='true'||location.search.includes('demo'))return;
  ocupat=true;
  try{
    const r=await fetch('/api/monitor/studiu',{cache:'no-store',signal:AbortSignal.timeout(22000)});
    if(!r.ok)throw Error();
    const d=await r.json();snapshot=d;
    const lectii=d.lectii||{},dd=d.varf>0?(d.capital/d.varf-1)*100:null;
    el('ora31').textContent=d.ora?'Actualizat '+data(d.ora):'Colectare în curs';
    el('kpi31').innerHTML=kpi(d.simulare?'Capital simulat':'Capital',n(d.capital,2)+' <small>USD</small>',cifra(dd,2)+'% față de maxim')+
      kpi('Intrări astăzi · UTC',n(d.azi)+' <small>/ '+n(d.limita)+'</small>',n(d.deschise)+' poziții principale deschise')+
      kpi('Piețe urmărite',n(d.piete?.length),n(d.analizate)+' cu estimare · '+n(d.marja)+' cu marjă')+
      kpi('Lecții verificate · 6 h',n(lectii.n),n(lectii.refuzuri)+' din refuzuri · '+n(lectii.asteptare)+' în așteptare');
    const departament=(loc, nume, text)=>'<a href="#'+loc+'"><b>'+nume+'</b><span>'+esc(text)+'</span></a>';
    el('firma31').innerHTML=departament('piete','Observare',n(d.piete?.length)+' instrumente')+
      departament('vizual/retea','Cercetare AI',d.neuronal?.ciclu?'Antrenare · '+n(d.neuronal.ciclu):d.neuronal?.runda?'Runda '+n(d.neuronal.runda):'Pregătire modele')+
      departament('vizual/simplu','Selecție',n(d.motive?.['Candidat pentru verificare']??0)+' din '+n(d.analizate)+' estimări la 6 h')+
      departament('panou/economie/control','Risc',d.pauza?'Pauză':n(d.azi)+' din '+n(d.limita)+' intrări')+
      departament('portofoliu','Portofoliu',n(d.deschise)+' poziții principale')+
      departament('vizual/organigrama','Compania AI','Vezi organigrama ↗');
    const erori=Object.keys(d.erori||{});
    el('note31').innerHTML='<div><b>Paznic de risc</b> · '+(d.pauza?'Intrări suspendate':'Limite active')+' · '+n(d.ordin,2)+'% / poziție · '+n(d.zi,1)+'% / zi · '+n(d.total,1)+'% față de maxim · levier max. '+n(d.levier)+'×</div><div>Specialistul istoric ordonează oportunitățile. Decizia finală rămâne la portofoliu. '+(erori.length?'Surse indisponibile: '+esc(erori.join(', '))+'. ':'')+(d.alerta?'Reconectare în curs.':'')+'</div>';
    const test=d.proba||{}, probe=test.urmarire||{};
    el('testNet31').hidden=!test.probe&&!probe.total;
    if(test.probe||probe.total){
      const medie=x=>Number.isFinite(x)?cifra(x,2)+' pb':'—';
      el('rezumatNet31').innerHTML='Test după costuri · 4 săptămâni &nbsp; '+n(test.selectate)+' selecții din '+n(test.probe)+' cazuri · pe selecție '+medie(test.medie_pb)+' · pe moment '+medie(test.pe_moment_pb)+' · în evaluare';
      el('rezultatNet31').innerHTML='<div class="sapt31">'+(test.ferestre||[]).map((x,i)=>'<div>S'+(i+1)+' · '+n(x.selectate)+' selecții &nbsp; '+medie(x.net_pb)+'</div>').join('')+'</div>'+
        '<p>Contracte perpetue USD · '+n(test.momente)+' momente distincte, fiecare cu buget egal împărțit între semnalele simultane. Brier pe trei clase '+n(test.brier,4)+' față de '+n(test.reper,4)+' pentru frecvențele istorice. Un scor mai mic este mai bun.</p>'+
        '<p>Verificare pe date noi · '+n(probe.verificate)+' din '+n(probe.total)+' prognoze verificate, inclusiv '+n(probe.abtineri)+' abțineri · '+n(probe.lipsa)+' fără cotații la timp · '+n(probe.in_curs)+' în curs.</p>'+
        '<p><b>Date noi · 30 zile · '+(probe.provizoriu?'provizoriu':'lot încheiat')+'</b> · '+n(probe.selectate)+' selecții · '+medie(probe.medie_pb)+' pe selecție. Buget egal în '+n(probe.momente)+' ore · '+medie(probe.pe_moment_pb)+'. Ore parțiale '+n(probe.ore_partiale)+' · doar ore complete '+n(probe.ore_complete)+' · '+medie(probe.pe_ora_completa_pb)+'.</p>'+
        '<p class="muted">Estimări în puncte de bază. Cele două medii descriu ponderări diferite. Capitalul decontat se verifică separat în registru.</p>'+
        '<p class="muted">În testul istoric intrarea este decalată cu o oră, deținerea durează 6 ore. La cost dublu, media devine '+medie(test.stres_pb)+'. Valorile sunt pe selecție, fără reinvestire. 100 pb = 1%. Pe date noi folosim bid și ask plus 20 pb. Nu se trimit ordine.</p>';
    }
    if(d.reconciliat===false){
      const diff=document.createElement('div');diff.className='down';
      diff.textContent='Verificare contabilă · soldul simulat diferă de registru cu '+n(d.abatere_usd,4)+' USD. Rezultatele rămân provizorii.';
      el('note31').prepend(diff);
    }
    const bani=d.financiar||{};
    if(bani.n){
      const perf=document.createElement('div');
      perf.innerHTML='<b>Randament · 14 zile</b> · câștig / pierdere '+n(bani.raport,2)+' · prag de echilibru '+pct(bani.prag)+' · câștigătoare '+pct(bani.rata)+' · medie netă '+cifra(bani.medie,2)+' USD · net '+cifra(bani.net,2)+' USD pe '+n(bani.n)+' închideri';
      el('note31').prepend(perf);
    }
    const trend=d.tendinte||{};
    if(trend.ts){
      const nota=document.createElement('div');
      nota.textContent='Studiu pe toate clasele · '+n(trend.active)+' estimări curente · '+n(trend.n)+' mișcări verificate · '+n(trend.stationare)+' fără schimbare · Brier '+n(trend.brier,4)+' față de '+n(trend.reper,4)+' pentru reperul pe clasă · ultima citire '+data(trend.ts);
      el('note31').append(nota);
    }
    const gpu=d.neuronal||{};
    const info=document.createElement('div');
    info.textContent='Istorice indexate '+n(d.istorice)+' · '+n(d.arhiva?.bare||0)+' bare recuperate · '+n(d.fire)+' fire · '+(gpu.test?
      gpu.dispozitiv+' · ciclu '+n(gpu.ciclu||gpu.runda)+' · '+gpu.stare+' · '+n(gpu.bare)+' bare · precizie în test '+pct(gpu.corecte/gpu.test)+' pe '+n(gpu.test)+' exemple · Brier '+n(gpu.brier,4)+' față de '+n(gpu.reper,4)+' · model în evaluare':
      (gpu.stare||'Se pregătește verificarea neuronală'));
    el('note31').append(info);
    if(d.pauza||d.azi>=d.limita){
      const avertizare=document.createElement('b');
      avertizare.textContent='Paznicul a suspendat intrările. Analiza continuă.';
      el('note31').prepend(avertizare);
    }
    tabel();
  }catch{el('ora31').textContent='Date temporar indisponibile · reîncercare automată'}
  finally{ocupat=false}
}
function afiseaza(){pagina=0;alegere=null;if(snapshot)tabel();actualizeaza()}
window.addEventListener('catalog-kraken',afiseaza);
actualizeaza();setInterval(actualizeaza,15000);window.addEventListener('hashchange',afiseaza);
})();
