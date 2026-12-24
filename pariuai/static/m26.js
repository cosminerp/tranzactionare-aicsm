(() => {
  const el=id=>document.getElementById(id);
  const ora=t=>t?new Date((t>1e11?t:t*1000)).toLocaleString('ro-RO',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}):'—';
  const nr=(x,d=2)=>Number.isFinite(x)?x.toFixed(d):'—';
  function tabel(id,antet,rows){
    const t=el(id); if(!t)return;
    t.replaceChildren();
    const h=t.createTHead().insertRow();
    for(const k of antet){const th=document.createElement('th'); th.textContent=k; h.appendChild(th);}
    const b=t.createTBody();
    for(const xx of rows){const row=b.insertRow();for(const x of xx){row.insertCell().textContent=(x===undefined||x===null||x==='')?'—':x;}}
  }
  let D=null;
  async function citeste(){
    try{D=await (await fetch('/api/m26',{cache:'no-store'})).json();}catch{D=null;}
    const s=(D&&D.stare)||null;
    if(!s){el('rez26').textContent='Ciclul M26 pornește la următorul pas al motorului (numai în simulare).';return;}
    const viu=s.scris_la&&(Date.now()/1000-s.scris_la)<180;
    el('rez26').textContent=[viu?'rulează':'oprit (ultima stare '+ora(s.scris_la)+')',
      s.piete+' piețe verificate la secundă ('+s.sursa+')',
      'ultima învățare '+ora(s.ultima_invatare),'versiune '+(s.versiune||'—'),
      'următorul termen de 6 h '+ora(s.urmatorul_termen),
      Object.keys(s.erori||{}).filter(k=>!k.endsWith('_durata_s')).length?('erori: '+Object.entries(s.erori).filter(([k])=>!k.endsWith('_durata_s')).map(([k,v])=>k+': '+v).join('; ')):'fără erori'].join(' · ');
    deschise();
  }
  function deschise(){
    if(!D||!D.stare)return;
    const s=D.stare,R=D.raport||{},G=D.generatii||{};
    if(el('m26flux').open){
      const f=s.flux||{},rs=(f.respinse)||{},ct=s.cotatii||{};
      el('flux26').textContent=['piețe '+s.piete+' (catalog v'+s.catalog_v+')',
        'secunde cu cotație nouă în ultimul minut '+nr(100*(s.secunde_cu_date_ultimul_minut||0),1)+'%',
        'pas p95 '+nr(s.p95_ms)+' ms, p99 '+nr(s.p99_ms)+' ms; minutul complet '+nr(s.minut_ms,1)+' ms',
        'întârziere p99 '+nr(s.intarziere_p99_s,3)+' s','secunde ratate '+(s.secunde_ratate??0),
        'alegerea cotației: '+(ct.ws??0)+' flux, '+(ct.rest??0)+' REST',
        'respinse: '+Object.entries(Object.assign({},rs,ct.respinse||{})).map(([k,v])=>k+' '+v).join(', '),
        'cartea de ordine: '+(f.carte??0)+' piețe','alerte '+(s.alerte??0)+' (prag înghețat pe zi: '+nr(s.prag_alerta_sesiune,1)+')',
        'stocare azi '+nr((s.octeti_azi||0)/1e6,1)+' MB'].join(' · ');
    }
    if(el('m26prog').open){
      el('prog26').textContent=['prognoze în așteptarea etichetei: '+(s.prognoze_in_asteptare??0),'ultima emitere notată '+ora(s.cursor),
        'execuții virtuale în curs (cohorta 00): '+(s.executii_virtuale_in_curs??0),
        'Brier pe 3 clase: mai mic = mai bun; martorul creșterii = frecvența cumulată'].join(' · ');
      const C=R.calitate||{},rows=[];
      for(const [z,v] of Object.entries(C).slice(-7)) for(const [k,x] of Object.entries(v))
        rows.push([z,k,x.n,nr(x.brier3,4),nr(x.brier_crestere,4),nr(x.brier_martor,4),x.salturi,x.salturi_prinse,x.salturi_ratate,x.alarme_false]);
      tabel('cal26',['Zi','Cohortă','Exemple','Brier 3 clase','Brier creștere','Martor','Salturi','Prinse','Ratate','Alarme false'],rows);
    }
    if(el('m26rat').open){
      const E=R.episoade||{};
      el('notarat26').textContent='Numai cohorta 00 (fără ferestre suprapuse). Cauza verificabilă (date, execuție) înaintea ipotezelor de model; nicio explicație din titluri apărute ulterior.';
      tabel('rat26',['Ora','Piață','Tip','Mișcare (pb)','Prag','P(salt)','Prima alertă','Prima atingere','Cauză / ipoteze'],
        (E.ratate||[]).slice(0,15).map(x=>[ora(x.minut),x.simbol,x.tip,nr(x.miscare_pb,0),nr(x.prag_pb,0),nr(x.p_salt,2),ora(x.prima_alerta),
          ora(x.prima_atingere),(x.cauza||(x.ipoteze||[]).join('; ')).slice(0,90)]));
    }
    if(el('m26inv').open){
      const E=R.episoade||{},V=D.voci||{};
      el('inv26').textContent=['actualizări online (o dată pe etichetă) '+(s.actualizari_online??0),'ultima '+ora(s.ultima_invatare),
        'reacție după alertă: '+(R.reactie?((R.reactie.continua??0)+' din '+(R.reactie.alerte_evaluate??0)+' au continuat'):'—'),
        s.restaurat_din?('restaurat din '+s.restaurat_din):'fără restaurări'].join(' · ');
      tabel('lectii26',['Fișe pe tip','Număr'],Object.entries(E.tipuri||{}).concat(Object.entries(E.ipoteze||{}).slice(0,6).map(([k,v])=>['ipoteză: '+k,v])));
      tabel('voci26',['Voce (E26-M49)','USD cu − fără','Eroare std.','Decizii schimbate','Net cu','Net fără'],
        Object.entries(V.voci||{}).slice(0,12).map(([k,x])=>[k,nr(x.usd),nr(x.eroare_standard_usd),x.decizii_schimbate,nr(x.net_cu),nr(x.net_fara)]));
    }
    if(el('m26gen').open){
      const u=G.ultimul_termen||{};
      el('gen26').textContent=['ultimul termen '+ora(u.slot),'variante încercate în total '+(G.variante_incercate??0),
        'active '+(u.active??'—'),'evaluator '+(u.evaluator_sha||'—'),u.antrenare||'',
        'promovări numai la termenul fix săptămânal (Holm)',(u.promovari||[]).length?('promovat: '+u.promovari.join(', ')):''].filter(Boolean).join(' · ');
      tabel('cand26',['Candidat','Tip','Stare','Schimbare','Exemple','Brier','Net estimat (pb)','Verdict / motiv'],
        (G.candidati||[]).slice(0,16).map(x=>[x.id.split('@')[0],x.tip,x.stare,JSON.stringify(x.schimbat||{}).slice(0,40),x.exemple,nr(x.brier,4),
          nr(x.net_estimat_pb,0),(((u.verdicte||{})[x.id]||{}).verdict||x.motiv||x.ipoteza||'').slice(0,60)]));
    }
    if(el('m26cost').open){
      const e=R.economic||{},n=e.net_pb||{};
      el('cost26').textContent=[e.stare||('ore '+(e.ore??0)+', oportunități '+(e.oportunitati??0)+', poziții '+((e.pozitii_long??0)+(e.pozitii_short??0))),
        'verdict '+(e.verdict||'nedovedit'),e.motiv||'',e.nota||''].join(' · ');
      const nume={model:'Modelul',numerar:'Numerar',impuls_toate:'Impuls (toate)',inversare_toate:'Inversare (toate)',
        selectie_aleatoare_acelasi_numar_pe_sens:'Selecție aleatoare (același număr pe sens)',refuz_aleator_aceeasi_activitate:'Refuz aleator (aceeași activitate)'};
      tabel('econ26',['Regula','Net (pb însumate)','USD la 1.000/poziție'],Object.entries(n).map(([k,v])=>[nume[k]||k,nr(v,1),nr(v/10,2)]));
    }
    if(el('m26met').open){
      const M=R.metode||{},Vf=R.verificare||{};
      el('met26').textContent='Stări: '+Object.entries(M.sumar||{}).map(([k,v])=>v+' '+k).join(', ')+'. O intrare în registru nu e implementare.';
      tabel('metode26',['Metodă','Nume','Stare','Modul / motiv'],(M.lista||[]).filter(x=>x.stare!=='propus').map(x=>[x.id,x.nume,x.stare,(x.modul||x.motiv||'').slice(0,70)]));
      tabel('verif26',['Verificare','Stare','Detalii'],Object.entries(Vf).filter(([k])=>!['sumar','active'].includes(k))
        .map(([k,v])=>[k,v.stare,JSON.stringify(v.detalii||{}).slice(0,110)]));
    }
  }
  for(const id of ['m26flux','m26prog','m26rat','m26inv','m26gen','m26cost','m26met']) el(id).addEventListener('toggle',deschise);
  citeste();
  setInterval(citeste,30000);
})();
