(() => {
  const el=id=>document.getElementById(id);
  const stamp=t=>t?new Date(t).toLocaleString('ro-RO',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}):'—';
  const bani=n=>Number.isFinite(n)?n.toFixed(2)+' USD':'—';
  function tabel(id,antet,rows){
    const t=el(id);
    t.replaceChildren();
    const h=t.createTHead().insertRow();
    for(const k of antet){const th=document.createElement('th'); th.textContent=k; h.appendChild(th);}
    const b=t.createTBody();
    for(const xx of rows){const row=b.insertRow();for(const x of xx){row.insertCell().textContent=x??'—';}}
  }
  async function citeste(){
    try{
      const resp=await fetch('/api/m24',{cache:'no-store'});
      const d=await resp.json();
      if(!resp.ok || !d.control){el('rez24').textContent=d.stare||'Indisponibil'; el('voci24').replaceChildren();el('gen24').replaceChildren();el('zile24').replaceChildren();return;}
      const g=d.generatii[0];
      const stare=d.control.stare==='deja_rulat' ? g?.stare : d.control.stare;
      el('rez24').textContent=[d.stare, 'Ultimul control '+stamp(d.puls),stare,
        'Următorul termen '+stamp(d.urmator),
        'Poziții evaluate '+d.pozitii+(d.termene&&!d.pozitii?' ('+d.termene+(d.termene===1?' termen evaluat, rămas':' termene evaluate, rămase')+' în numerar: nicio idee peste 0 după costuri)':''),
        'Net experimental '+bani(d.net),'Alegerea pieței față de selecția uniformă '+bani(d.selectie),
        d.comparabile+' din '+d.termene+' termene comparabile',
        (()=>{const inc=d.control.incomplete||{},k=Object.keys(inc);return k.length?'Decontări în așteptare: '+k.map(t=>stamp(+t)+' ('+inc[t]+' rezultate încă nematurizate)').join(', '):'Decontări în așteptare: niciuna';})()].join(' · ');
      tabel('voci24',['Voce','Termene cu date','Decizii schimbate','Cu voce minus fără voce'],
        Object.entries(d.voci).map(([v,x])=>[v,x.termene_cu_date,x.schimbari,bani(x.usd)]));
      tabel('zile24',['Ziua maturizării','Termene','Poziții','Direcție cu finanțare','Componentă comună LONG și SHORT','Net'],
        Object.entries(d.pe_zi_de_maturizare||{}).slice(0,14).map(([z,x])=>[z,x.termene,x.pozitii,bani(x.directie_cu_finantare),bani(x.componenta_comuna),bani(x.net)]));
      tabel('gen24',['Termen','Stare','Bare de antrenare','Observații','Piețe','Net','Efectul selecției','Amprentă'],
        d.generatii.map(x=>[stamp(x.t),x.stare,x.bare,x.randuri,x.piete,bani(x.net),bani(x.selectie),x.sha?.slice(0,10)]));
    }catch{el('rez24').textContent='M24 indisponibil. Reîncerc automat.';el('voci24').replaceChildren();el('gen24').replaceChildren();el('zile24').replaceChildren();}
  }
  async function roluri(){
    if(!el('roluriM24').open)return;
    try{
      const data=await (await fetch('/api/m24/control',{cache:'no-store'})).json();
      const f=data.roluri;
      const rows=[];
      for(const [id,a] of Object.entries(f?.agenti||{})){
        const serii=Object.entries(a.serii);
        if(!serii.length)rows.push([id,a.nume,a.motiv||'Fără perechi',0,0,'—','—']);
        for(const [src,r] of serii){
          rows.push([id,a.nume,src,r.perechi,r.modificate,r.schimbari_omise,bani(r.delta_usd)]);
        }
      }
      el('notarol24').textContent=[stamp(data.pana_la),f?.metoda||f?.eroare||f?.stare||data.stare,
        'Sumele sunt standardizate și nu se adună. Reconstituirile și cazurile prospective sunt separate.'].join(' · ');
      tabel('analisti24',['Analist','Rol','Proveniență','Perechi','Modificate','Schimbări omise anterior','Cu minus fără'],rows);
    }catch{el('notarol24').textContent='Roluri indisponibile';el('analisti24').replaceChildren();}
  }
  async function stare(){
    try{
      const d=await (await fetch('/api/m24/stare',{cache:'no-store'})).json();
      const a=d.afisaj||{},v=d.verificare||{},p=d.progres||{},s=d.sanatate||{},c=(d.compensare||{});
      const p90=p['90z']||{};
      el('stare24').textContent=['Versiune instalată '+(a.versiune_instalata||'—'),'ultima antrenare '+stamp(a.ultima_antrenare),
        'următorul termen '+stamp(a.urmatorul_termen)+(a.urmatorul_termen_ro?' ('+a.urmatorul_termen_ro+')':''),
        'verificare: '+(v.stare||'—')+(v.probleme&&v.probleme.length?' ('+v.probleme.slice(0,2).join('; ')+')':''),
        v.urmatoarea_actiune||'',
        'schimbări recente: '+((a.schimbari_recente||[]).slice(0,3).map(x=>x.voce+' '+bani(x.efect_net_usd)).join(', ')||'—'),
        'progres 90 z: '+(p90.zile??0)+' zile, '+(p90.pozitii_mature??0)+' poziții, verdict '+(p.verdict||'—'),
        p.lipsuri?.length?'Verificări rămase '+p.lipsuri.join(', '):'',
        'compensare: diferență − rotație '+bani(c.diferenta_minus_rotatie_usd),
        'ciclu '+(s.durata_ciclu_m24_s??'—')+' s'+(s.presiune?' · presiune pe motor':'')].filter(Boolean).join(' · ');
    }catch{el('stare24').textContent='';}
  }
  async function conturi(){
    if(!el('conturiM24').open)return;
    try{
      const d=await (await fetch('/api/m24/conturi',{cache:'no-store'})).json();
      const r=d.reconciliere||{},c=d.componente||{},t=d.reintrari||{};
      el('notaconturi24').textContent=[stamp(d.calculat_la),r.stare||r.nota||'',c.nota||''].join(' · ');
      const m=d.conversie||{};
      const ac=m.acoperire||{},ex=Object.entries(m.exemple_pe_cauza||{});
      el('nota25').textContent=m.eroare|| (m.nota ? m.nota+' Acoperire: '+(ac.analizate??0)+' analizate din '+(ac.total??0)+' închise ('+(ac.excluse??0)+' excluse'
        +(ac.finantare_lipsa?', '+ac.finantare_lipsa+' cu finanțare neînregistrată':'')+'). '
        +(ex.length?'Cauze: '+ex.map(([k,v])=>k+' (ex. '+v.episod+(v.faze?': '+v.faze.join('→'):'')+')').join('; ')+'. ':'')
        +(m.abatere_registru?'Abaterea registru–numerar '+bani(m.abatere_registru.abatere)+' e în cont, nu în episoade.':'') : 'Se așteaptă primul calcul.');
      tabel('profit25',['Grup','Închise','Sens bun','Sens bun, net ≤ 0','Mișcare','Redimensionare','Execuție','Comisioane','Finanțare','Abatere','Net','Medie netă'],
        Object.entries(m.grupe||{}).map(([k,x])=>[k,x.n,x.directie_favorabila,x.favorabile_fara_profit,bani(x.miscare),
          bani(x.redimensionare),bani(x.executie),bani(x.taxe),bani(x.finantare),bani(x.abatere),bani(x.net),bani(x.medie_net)]));
      const im=d.intrari_m15||{};
      el('notaintr25').textContent=im.nota?('Intrările M15 ('+(im.intrari??0)+'): '+im.nota):'';
      tabel('intr25',['Ieșire','Poziții','Direcție favorabilă','Net'],
        Object.entries(im.sumar||{}).map(([k,x])=>[k==='iesire_efectiva'?'efectivă (registru)':'la '+k+' (estimare)',x.n,
          x.directie_favorabila!=null?Math.round(x.directie_favorabila*100)+'%':'—',bani(x.net)]));
      tabel('rec24',['Ziua (de la '+oraRo(0)+')','Variație capital','Realizat','Comisioane','Finanțare','Hedge','Poziții deschise','Hedge deschis','Externe','Reziduu','Verdict'],
        (r.zile||[]).map(z=>[z.zi+(z.partiala?' (parțială)':''),bani(z.variatie_capital),bani(z.realizat_la_executie),bani(z.comisioane),bani(z.finantare),
          bani(z.hedge_realizat),bani(z.variatie_pozitii_deschise),bani(z.variatie_hedge_deschis),bani(z.externe),bani(z.reziduu),z.verdict||z.stare]));
      tabel('comp24',['Zi decontare','Episoade','Piață','Selecție','Moment','Durată','Alocare','Execuție','Interacțiuni','Comisioane','Finanțare'],
        Object.entries(c.zile||{}).map(([z,x])=>[z,x.episoade,bani(x.piata),bani(x.selectie),bani(x.moment_intrare),bani(x.durata),bani(x.alocare),
          bani(x.executie),bani(x.interactiuni),bani(x.comisioane),bani(x.finantare)]));
      tabel('reintr24',['Reintrare','Episoade','Cu net','Net','Pierderi evitate de refuz','Profit abandonat'],
        Object.entries(t.pe_categorie||{}).map(([k,x])=>[k,x.n,x.cu_net,bani(x.net_usd),bani(x.pierderi_evitate_usd),bani(x.profit_abandonat_usd)]));
    }catch{el('profit25').replaceChildren();el('nota25').textContent='Indisponibil';el('notaconturi24').textContent='Conturile M24 indisponibile';}
  }
  async function agenti(){
    if(!el('agentiM24').open)return;
    try{
      const d=await (await fetch('/api/m24/agenti',{cache:'no-store'})).json();
      el('notaagenti24').textContent=[stamp(d.calculat_la),(d.numar??0)+' agenți, '+(d.cu_usd??0)+' cu efect în USD',d.nota||''].join(' · ');
      const scurt=n=>Number.isFinite(n)?n.toFixed(2):'—';
      tabel('agenti24',['Agent · rol','Versiune','Disp.','Cazuri','Schimb.','Δ pre / post CRO','Δ coloană / sursă / numerar','Interval 95%','Notă'],
        (d.agenti||[]).map(a=>[a.agent+' · '+(a.rol||''),a.versiune,a.disponibil==null?'—':(a.disponibil?'da':'nu'),a.cazuri_comparabile,a.schimbari,
          scurt(a.delta_usd_pre_cro)+' / '+scurt(a.delta_usd_post_cro),
          scurt(a.delta_usd_coloana_m24)+' / '+scurt(a.delta_usd_sursa_totala)+' / '+scurt(a.delta_usd_vs_numerar),
          a.interval_95?a.interval_95.join(' … '):'—',(a.unde_se_opreste||a.motiv_fara_usd||a.motiv_indisponibil||'').slice(0,60)]));
    }catch{el('notaagenti24').textContent='Registrul agenților indisponibil';}
  }
  async function continuare(){
    if(!el('continuareM25').open)return;
    try{
      const d=await (await fetch('/api/m25',{cache:'no-store'})).json();
      const c=d.continuare||{},mo=c.model||{},st=c.stari||{};
      el('rez25c').textContent=[c.versiune||d.stare||'în așteptare',stamp(d.calculat_la),
        'decizii '+(c.decizii??0)+' ('+(c.decizii_tardive??0)+' tardive, executate după scriere)',
        'rezultate '+(c.rezultate??0)+': '+Object.entries(st).map(([k,v])=>v+' '+k).join(', ')+' · revizii '+(c.revizii??0),
        mo.m25?('modele M25 '+mo.m25+(mo.m10?', M10 '+mo.m10:'')+(mo.m13?', M13 '+mo.m13:'')+' pe '+mo.antrenat_pe+' etichete'):
          ('încălzire: '+(mo.antrenat_pe??0)+' din 60 de etichete mature'),
        'verdict '+(c.verdict||'nedovedit'),c.nota||''].join(' · ');
      const B=c.brate||{},nume={'6h_fix':'6 h fix','24h_fix':'24 h fix','jumatate':'jumătate','durata_aleatoare_pe_zi_si_sens':'durată aleatoare',
        'adaptiv_M25':'M25 (martor)','E26_M10':'M10 logistic','E26_M13':'M13 negative','iesi_din_negative':'ieși din negative'};
      tabel('brate25',['Braț','Intrări','Net','Fără 5 zile','Cost +50%','Pierdere extremă','Net / 1.000 USD-ore'],
        Object.entries(B).map(([k,x])=>[nume[k]||k,x.n,bani(x.net),bani(x.fara_5_zile_proprii),bani(x.cost_plus_50),bani(x.pierdere_extrema),
          x.net_la_1000_usd_ore??'—']));
      const N=c.brate_negative_la_decizie||{},R=c.brate_retro||{};
      tabel('gen25',['Braț','Net (numai negative la ora 6)','Net retrospectiv la +6 h (nu se folosește)'],
        Object.keys(B).map(k=>[nume[k]||k,bani((N[k]||{}).net),bani((R[k]||{}).net)]));
      tabel('dec25',['Decizie la +6 h','Activ','Sens','Latent (pb)','M25','M10','M13','Execuție','Știri'],
        (c.ultimele_decizii||[]).map(x=>[stamp(x.decizie_ts),x.simbol,x.sens>0?'LONG':'SHORT',x.latent_pb,
          x.pastreaza==null?'—':(x.pastreaza===1?'tot':x.pastreaza===0?'închide':'jumătate'),x.m10??'—',x.m13??'—',
          (x.la_timp?'la timp ':'tardiv ')+stamp(x.executie_ts),x.stiri??'—']));
    }catch{el('rez25c').textContent='Indisponibil';}
  }
  el('continuareM25').addEventListener('toggle',continuare);
  el('conturiM24').addEventListener('toggle',conturi);
  el('agentiM24').addEventListener('toggle',agenti);
  stare();
  setInterval(stare,60000);
  el('roluriM24').addEventListener('toggle',roluri);
  citeste();
  setInterval(citeste,60000);
  setInterval(roluri,300000);
})();
