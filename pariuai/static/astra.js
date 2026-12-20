/* [ASTRA 02] Pagina „Astra”: starea legăturii cu GPT-6.3 Astra, câmpul mascat pentru cheie, drumul informației.
   Nicio cerere plătită nu pleacă de aici: pagina vorbește numai cu aplicația locală. Cheia nu se afișează niciodată. */
(function () {
  const S = { d: null, timer: 0, mesaj: '', scriu: false };
  const aici = () => page === 'vizual' && tab === 'astra';
  const culoare = s => ({ 'OPRIT': 'astra-gri', 'TEST SINTETIC': 'astra-gri', 'CONFIGURAT FĂRĂ APEL': 'astra-galben', 'API ACTIV ÎN SIMULARE': 'astra-verde', 'INDISPONIBIL': 'astra-rosu' }[s] || 'astra-gri');

  function deseneaza() {
    const d = S.d;
    if (!document.getElementById('astraSus')) show('vizCorp', '<section class="astra"><div id="astraSus"></div><div class="astra-doua"><div id="astraCheie" class="panel"></div><div id="astraDate" class="panel"></div></div><div id="astraDrum" class="panel"></div></section>');
    show('astraSus', '<div class="astra-cap"><span class="astra-sim">SIMULARE</span><div><b>Astra — legătura cu GPT-6.3 Astra (OpenAI)</b>' +
      '<div class="muted">Model: ' + esc(d.model) + ' · sursa datelor: aplicația locală · actualizat ' + new Date(d.acum * 1000).toLocaleTimeString('ro-RO') + ' · apeluri azi: ' + d.apeluri_azi + ' · cost azi: ' + Number(d.cost_azi_usd).toLocaleString('ro-RO', { minimumFractionDigits: 2 }) + ' USD</div></div>' +
      '<span class="astra-stare ' + culoare(d.stare) + '">' + esc(d.stare) + '</span></div><p class="astra-deceu">' + esc(d.de_ce) + '</p>');
    if (!S.scriu) show('astraCheie', '<h3>Cheia OpenAI</h3>' +
      (d.cheie === 'ok' ? '<p><b>Cheia e pusă și protejată pe această stație.</b> Nu se afișează și nu poate fi citită din pagină.</p><button id="astraSterge">Șterge cheia</button>' :
        '<p>Lipește aici cheia creată de tine pe platform.openai.com. Se păstrează criptat pe acest calculator, legată de utilizatorul tău Windows.</p>' +
        '<div class="astra-rand"><input id="astraCamp" type="password" autocomplete="off" spellcheck="false" placeholder="sk-…" aria-label="Cheia OpenAI"><button id="astraSalveaza">Salvează cheia</button></div>') +
      '<p class="muted" id="astraMesaj" role="status">' + esc(S.mesaj || (d.cheie.startsWith('indisponibilă') ? d.cheie : '')) + '</p>' +
      '<p class="muted">Cheia pusă nu pornește nimic: apelurile rămân oprite și plafonul e 0 USD până aprobi tu datele trimise și suma pe zi.</p>');
    show('astraDate', '<h3>Ce pleacă spre Astra și ce nu</h3><div class="astra-doua"><div><b>Pleacă</b><ul>' + d.ce_pleaca.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul></div><div><b>Nu pleacă niciodată</b><ul>' + d.ce_nu_pleaca.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul></div></div>' +
      '<p class="muted">Stări posibile: ' + d.stari_posibile.map(esc).join(' · ') + '</p>');
    show('astraDrum', '<h3>Drumul informației — de la date la un elev care se descurcă fără Astra</h3><div class="astra-drum">' +
      d.legatura.map((x, i) => '<div class="astra-pas ' + (x.stare === 'urmează' ? 'astra-urmeaza' : 'astra-exista') + '"><span class="astra-nr">' + (i + 1) + '</span><b>' + esc(x.pas) + '</b><p>' + esc(x.ce) + '</p><span class="astra-chip">' + esc(x.stare) + '</span></div>').join('<span class="astra-sageata" aria-hidden="true">→</span>') +
      '</div><p class="muted">„Urmează” = încă neconstruit. Pașii se aprind pe măsură ce sunt instalați; nimic de aici nu trimite ordine și nu intră în decizia aplicației.</p>');
  }
  async function incarca() {
    let d; try { d = await get('monitor/astra', 12000); } catch { d = null; }
    if (!aici()) return;
    if (!d) { if (!S.d) show('vizCorp', '<p class="panel muted" role="status">Pagina Astra nu poate fi citită acum (aplicația tocmai repornește sau versiunea nouă nu e încă instalată). Se reîncearcă.</p>'); return; }
    S.d = d; deseneaza();
  }
  async function trimite(metoda, corp) {
    try {
      const r = await fetch('/api/astra/cheie', { method: metoda, headers: { 'Content-Type': 'application/json', 'X-Panou': 'monitor' }, body: corp ? JSON.stringify(corp) : undefined });
      const j = await r.json().catch(() => ({}));
      S.mesaj = r.ok ? (metoda === 'POST' ? 'Cheia a fost salvată și protejată.' : 'Cheia a fost ștearsă.') : (j.eroare || 'Nu a mers (cod ' + r.status + ').');
    } catch { S.mesaj = 'Aplicația nu a răspuns. Cheia nu a fost salvată.'; }
    S.scriu = false; await incarca();
  }
  document.addEventListener('click', e => {
    if (!aici()) return;
    if (e.target.id === 'astraSalveaza') { const c = document.getElementById('astraCamp'); const v = c.value; c.value = ''; if (!v.trim()) { S.mesaj = 'Câmpul e gol.'; deseneaza(); return; } trimite('POST', { cheie: v }); }
    if (e.target.id === 'astraSterge') trimite('DELETE');
  });
  document.addEventListener('focusin', e => { if (e.target.id === 'astraCamp') S.scriu = true; });
  document.addEventListener('focusout', e => { if (e.target.id === 'astraCamp' && !e.target.value) S.scriu = false; });
  window.vizAstra = function () {
    clearInterval(S.timer); S.mesaj = ''; incarca();
    S.timer = setInterval(() => { if (!aici()) { clearInterval(S.timer); return; } if (!document.hidden && !paused && !S.scriu) incarca(); }, 30000);
  };
})();
