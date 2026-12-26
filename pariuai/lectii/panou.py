"""Pagina de monitorizare a lecțiilor. Se deschide local, fără server sau resurse externe."""
from __future__ import annotations

import math
import time
from datetime import datetime, timezone
from html import escape

_LIPSA = "—"
_SITUATII = {
    "intrare": "Intrare simulată", "refuz": "Refuz", "fara_urma": "Fără urmă",
    "cerere": "Cerere", "detine": "Poziție existentă", "neexecutat": "Neexecutată",
    "necunoscut": "Necunoscut",
}


def _text(x):
    return escape(str(x), quote=True) if x is not None and x != "" else _LIPSA


def _bun(x):
    return type(x) in (float, int) and -1e300 < x < 1e300 and math.isfinite(x)


def _nr(x, zecimale=0, unitate="", semn=False):
    if not _bun(x):
        return _LIPSA
    x = round(x, zecimale) or 0
    prefix = ("+" if x > 0 else "") if semn else ""
    s = f"{x:,.{zecimale}f}".translate(str.maketrans(",.-", ".,−"))
    return prefix + s + unitate


def _scor(x, limita=1):
    return _nr(x, 5) if _bun(x) and 0 <= x <= limita else _LIPSA


def _ora(t):
    if not _bun(t) or not 0 < t < 253402300800:
        return _LIPSA
    return datetime.fromtimestamp(int(t), timezone.utc).strftime("%d.%m.%Y %H:%M")


def _durata(m):
    if not _bun(m) or m <= 0:
        return _LIPSA
    if m % 1440 == 0:
        return "1 zi" if m == 1440 else _nr(m / 1440, 0, " zile")
    return _nr(m / 60, 0, " h") if m % 60 == 0 else _nr(m, 0, " min")


def _eticheta(scor, martor):
    if _scor(scor) == _LIPSA or _scor(martor) == _LIPSA:
        return _LIPSA
    if round(scor, 5) == round(martor, 5):
        return "Egal"
    if scor < martor:
        return '<span class="bun">Mai mic</span>'
    return '<span class="slab">Mai mare</span>'


def _tabel(titluri, linii, gol="Nu există încă observații pentru această secțiune.", clasa=""):
    """Primește doar celule deja formatate, cu datele dinamice trecute prin _text sau _nr."""
    if not linii:
        return f'<p class="gol">{gol}</p>'
    cap = "".join(f'<th scope="col">{t}</th>' for t in titluri)
    corp = []
    for linie in linii:
        rand = "".join(f'<td data-camp="{k}">{v}</td>' for k, v in zip(titluri, linie))
        corp.append(f"<tr>{rand}</tr>")
    return (f'<div class="tabel {clasa}"><table><thead><tr>{cap}</tr></thead>'
            f'<tbody>{"".join(corp)}</tbody></table></div>')


def _ferestre(lista):
    scoruri, urme = [], []
    for x in lista:
        nume = _text(x.get("nume")) if x.get("nume") else _durata(x.get("minute"))
        n, din_urma = x.get("invatate"), x.get("recuperate")
        directe = n - din_urma if _bun(n) and _bun(din_urma) and 0 <= din_urma <= n else None
        scoruri.append([nume, _nr(x.get("cadre")), _nr(n), _nr(directe), _nr(din_urma),
                        _nr(x.get("evaluate")), _nr(x.get("lipsa")),
                        _scor(x.get("brier")), _scor(x.get("martor"))])
        urme.append([nume, *(_nr(x.get(c)) for c in ("intrari", "refuzate", "cerute", "detinute", "fara_urma", "necunoscute"))])
    scor = _tabel(("Perioadă", "Minute analizate", "Învățate", "În timp real", "Din urmă", "Cu costuri", "Fără rezultat", "Brier", "Martor"), scoruri)
    urma = _tabel(("Perioadă", "Intrări", "Refuzuri", "Cereri", "Deținute", "Fără urmă", "Necunoscute"), urme)
    return scor, urma


def _praguri(lista):
    if not any("estimate_n" in x for x in lista):
        return ""
    linii = []
    for x in lista:
        nume = _text(x.get("nume")) if x.get("nume") else _durata(x.get("minute"))
        n, eroare = x.get("direct_n"), x.get("erori_abs")
        medie = _nr(eroare / n, 2, " USD") if _bun(eroare) and _bun(n) and n > 0 else _LIPSA
        perechi = [f'{_nr(x.get("plus"+k))} / {_nr(x.get("minus"+k))}' for k in ("20", "50", "100")]
        linii.append([nume, _nr(x.get("estimate_n")), *perechi, _nr(n), medie])
    tabel = _tabel(("Perioadă", "Sensuri evaluate", "±20 USD", "±50 USD", "±100 USD", "În timp real", "Eroare medie"), linii)
    return f"""<section><h2>Câte rezultate ar fi atins pragurile</h2>
    <p>În fiecare pereche de numere, primul arată câte alternative ar fi câștigat cel puțin suma indicată,
    iar al doilea câte ar fi pierdut cel puțin atât. Fiecare folosește separat 1.500 USD virtuali.
    Pragurile includ toate sensurile cu rezultat net calculabil, inclusiv cele recuperate din urmă.</p>{tabel}
    <p class="nota">Pragurile sunt cumulative. Un câștig simulat de 110 USD apare la toate trei.
    Eroarea medie se calculează numai pentru anticipările în timp real și arată diferența absolută medie față de simularea de la termen.</p></section>"""


def _progres(lista):
    if not any("brier_fix" in x for x in lista):
        return ""
    rows=[]
    for x in lista:
        mobil, fix=x.get("brier"),x.get("brier_fix")
        verdict="Încă fără comparație"
        if _bun(mobil) and _bun(fix):
            if round(mobil,5)==round(fix,5):
                verdict="Egal la 5 zecimale"
            elif mobil<fix:
                verdict="Actualizarea a redus eroarea"
            else:
                verdict="Actualizarea a mărit eroarea"
        rows.append([_text(x.get("nume")),_scor(mobil),_scor(fix),verdict])
    tabel=_tabel(("Perioadă","Cu actualizări","Fixat la începutul zilei","Pe aceleași cazuri"),rows)
    return f"""<section><h2>Îl ajută ce învață pe parcursul zilei?</h2>
    <p>Înaintea primei actualizări din fiecare zi UTC, Pascal păstrează o copie a modelului. Ambele versiuni
    estimează direcția pe aceleași piețe și la aceleași ore. Le comparăm când aflăm rezultatul.</p>
    {tabel}<p class="nota">O eroare mai mică înseamnă o estimare mai bună a direcției în această probă.
    Diferența se poate datora întâmplării. Nu măsoară câștigul în dolari.</p></section>"""


def _alegeri(lista):
    if not lista:
        return ""
    randuri=[]
    for x in lista:
        randuri.append([_durata(x["minute"]), *(_nr(x[k]) for k in ("scadente","verificate","pozitive","plus20","minus20","noi")), _nr(x["medie"],2," USD",True)])
    tabel=_tabel(("Perioadă","La termen","Verificate","Pe plus","≥ +20 USD","≤ −20 USD","Refuz sau fără urmă ≥ +20 USD","Net mediu"),randuri)
    return f"""<section><h2>Ar fi ales bine înainte să se miște prețul?</h2>
    <p>În fiecare minut păstrăm prima ipoteză din clasament dacă netul anticipat e pozitiv. O fixăm atunci, cu sensul și durata ei. Dacă îi lipsesc date la termen, nu o înlocuim cu o altă piață.</p>
    {tabel}<p class="nota">Numărăm după termenul de ieșire. Media include numai ipotezele verificate.
    Scenariile se pot suprapune. O ipoteză fără urmă sau refuzată este o ocazie de analizat, fără dovada că se putea executa în cont.</p></section>"""


def _orizonturi(lista):
    linii = []
    for x in lista:
        b, m = x.get("brier"), x.get("martor")
        g = x.get("nimerite")
        linii.append([_durata(x.get("minute")), _nr(x.get("n")), _nr(g, 1, "%") if _bun(g) and 0 <= g <= 100 else _LIPSA, _scor(b), _eticheta(b, m), "da" if _bun(x.get("dovedit")) else "încă nu"])
    return _tabel(("Orizont", "Cazuri", "A avut dreptate", "Brier", "Față de 0,25", "Dovedit"), linii,
                  "Scorurile apar când se încheie primele intervale.", "scoruri")


def _clasament(lista, sursa):
    if sursa != "captura":
        return ""
    linii = []
    for x in lista:
        p = x.get("probabilitate")
        sens = x.get("sens")
        linii.append([_text(x.get("piata")), sens if sens in ("LONG", "SHORT") else _LIPSA,
                      _durata(x.get("minute")), _nr(x.get("n")),
                      _nr(100 * p, 1, "%") if _bun(p) and 0 <= p <= 1 else _LIPSA,
                      _nr(x.get("estimat"), 2, " USD", True)])
    tabel = _tabel(("Piață", "Sens", "Orizont", "Cazuri", "Probabilitate", "Net anticipat"), linii,
                   "Niciun orizont nu și-a dovedit încă priceperea. Cere cel puțin cinci zile de prognoze la timp, mai bune decât banul, cu t de cel puțin 2.")
    return f"""<section><h2>Ipoteze de urmărit</h2>
    <p>Aici intră numai orizonturile dovedite pe viu. Netul e mișcarea așteptată față de celelalte piețe, minus costurile știute acum, la 1.500 USD virtuali.
    Probabilitatea privește mișcarea favorabilă a prețului mediu dintre cumpărare și vânzare.
    Inclusiv prima ipoteză poate avea rezultat negativ.</p>{tabel}
    <p class="nota">Clasamentul este experimental. Nu declanșează tranzacții.</p></section>"""


def _lectii(lista):
    linii = []
    for x in lista:
        net, p = x.get("net"), x.get("probabilitate")
        culoare = "bun" if _bun(net) and net > 0 else "slab" if _bun(net) and net < 0 else ""
        sens = x.get("sens")
        motiv = _text(x.get("motiv"))
        statut = _SITUATII.get(x.get("statut"), "Necunoscut")
        moment = _ora(x.get("t")) + (" · din urmă" if x.get("regim") == "recuperat" else "")
        linii.append([_text(x.get("piata")), moment, _durata(x.get("minute")),
                      sens if sens in ("LONG", "SHORT") else _LIPSA, statut,
                      _nr(100 * p, 1, "%") if _bun(p) and 0 <= p <= 1 else _LIPSA,
                      _nr(x.get("estimat"), 2, " USD", True),
                      f'<strong class="{culoare}">{_nr(net, 2, " USD", True)}</strong>', motiv])
    return _tabel(("Piață", "Decizie UTC", "Orizont", "Sens", "Urmă", "Probabilitate", "Net anticipat", "Net simulat", "Motiv"),
                  linii, "Nu există încă exemple cu date suficiente pentru estimarea costurilor.", "lung")


def _istoric(h):
    randuri = [[_text(x.get("piata")), _ora(x.get("t")), _nr(x.get("pct"), 2, "%", True), _text(x.get("urma"))]
               for x in (h.get("exemple") or [])]
    tabel = _tabel(("Piață", "Reper UTC", "Variație", "Urmă în registru"), randuri, clasa="arhiva") if randuri else ""
    if h.get("stare") != "gata":
        return f'<p class="gol">{_text(h.get("text") or "Încă nu există o analiză istorică disponibilă.")}</p>'
    return f"""
    <p>{_text(h.get("text"))}</p>
    <dl class="cifre">
      <div><dt>Cazuri istorice</dt><dd>{_nr(h.get('cazuri'))}</dd></div>
      <div><dt>Piețe</dt><dd>{_nr(h.get('piete'))}</dd></div>
      <div><dt>Brier</dt><dd>{_scor(h.get('brier'), 2)}</dd></div>
      <div><dt>Martor</dt><dd>{_scor(h.get('brier_martor'), 2)}</dd></div>
    </dl>
    <p class="nota">Sursa &nbsp;{_text(h.get('sursa'))} &nbsp;·&nbsp; Ultima bară &nbsp;{_ora(h.get('pana_la'))} UTC</p>
    {tabel}
    <p class="nota">În arhivă distingem creșteri, scăderi și stagnări. Scorurile cu trei clase se compară
    doar cu martorul din arhivă. Exemplele sunt variații extreme, selectate după rezultat.</p>"""


def _stare(d):
    if d.get("demo"):
        return "demo", "Demonstrație · date sintetice"
    acum = time.time()
    date = d.get("t"), d.get("acum")
    if any(_ora(t) == _LIPSA for t in date):
        return "atentie", "Oră lipsă sau invalidă"
    if max(date) > acum or date[0] > date[1]:
        return "atentie", "Oră în viitor sau neconcordanță"
    if acum - min(date) > 150:
        return "atentie", "Date vechi · verifică procesul"
    if d.get("sursa") not in ("captura", "marcaje"):
        return "atentie", "În așteptarea datelor"
    if not _bun(d.get("valide")) or d["valide"] < 1:
        return "atentie", "Fără piețe valide"
    return "activ", "Date recente"


def pagina(d: dict) -> str:
    """Instantaneu HTML fără acces la rețea sau la registrele contului."""
    clasa, stare = _stare(d)
    f = d.get("ferestre") or []
    scor, urma = _ferestre(f)
    h = next((x for x in f if x.get("minute") == 60), None)
    if h is None:
        h = next((x for x in f if "oră" in str(x.get("nume", "")).lower()), {})
    r = d.get("resurse") or {}
    sursa = d.get("sursa")
    provenienta = {"captura": "Cotații capturate", "marcaje": "Doar prețuri de marcaj"}.get(sursa, "Sursă în așteptare")
    alerta = ""
    if d.get("alerta"):
        alerta += f'<p class="alerta">{_text(d["alerta"])}</p>'
    if sursa == "marcaje":
        alerta += '<p class="alerta">Prețurile de marcaj permit analiza direcției. O execuție la acel preț rămâne neverificată.</p>'
    if _bun(d.get("pierdute")) and d["pierdute"] > 0:
        alerta += '<p class="alerta">Există capturi pierdute. Acoperirea este incompletă.</p>'
    surse = " ".join(f'data-{k}="{int(d[k]) if _ora(d.get(k)) != _LIPSA else 0}"' for k in ("t", "acum"))
    if d.get("demo"):
        script, control = "", ""
    else:
        script = f"<script>{_CEAS}</script>"
        control = '<button type="button" id="pauza" hidden>Oprește reîncărcarea</button>'
    return f"""<!doctype html>
<html lang="ro"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Cum învață Pascal · Simulare</title>
<style>{_STIL}</style></head>
<body><main>
<header><div class="marca">Pascal <span>/</span> Cercetare</div>
  <div id="ceas" class="stare {clasa}" role="status" {surse}>{stare}</div></header>
<h1>Cum învață Pascal</h1>
<p class="introducere">Simulare cu bani virtuali &nbsp;·&nbsp; {provenienta} &nbsp;·&nbsp; Ultimele date &nbsp;{_ora(d.get('t'))} UTC</p>
{alerta}
<dl class="rezumat">
 <div><dt>Piețe valide</dt><dd>{_nr(d.get('valide'))} <small>din {_nr(d.get('total'))}</small></dd></div>
 <div><dt>Estimări LONG și SHORT</dt><dd>{_nr(d.get('estimari'))}</dd></div>
 <div><dt>Cazuri învățate în ultima oră</dt><dd>{_nr(h.get('invatate'))}</dd></div>
 <div><dt>Capturi pierdute</dt><dd>{_nr(d.get('pierdute'))}</dd></div>
</dl>
<section><h2>Ce a învățat din observațiile la minut</h2>
<p>Perioadele se termină la ora ultimelor date, în UTC. Un caz înseamnă o piață observată la un minut dat, pentru un anumit orizont.
Ambele sensuri se numără împreună. Totalul învățat include atât observațiile în timp real, cât și pe cele recuperate din urmă.
„Fără rezultat” indică observații inițiale pe care nu le-am putut verifica la termen.</p>
{scor}
<p class="nota">Scorul Brier măsoară eroarea probabilităților privind direcția prețului de mijloc, numai pentru anticipările în timp real. Mai mic înseamnă mai bine. Valoarea 0,25 corespunde unei estimări constante de 50%.
Un preț neschimbat contează jumătate în fiecare sens. Perioadele se suprapun. Cazurile pot fi corelate.</p></section>
{_progres(f)}
{_alegeri(d.get('selectia') or [])}
{_praguri(f)}
<section><h2>Ce a făcut Pascal</h2>
<p>Numărăm separat fiecare sens pentru care s-au putut estima costurile. „Fără urmă” înseamnă că nu apare un semnal în datele disponibile.</p>
{urma}<p class="nota">{_text(d.get('acoperire') or 'Numărăm doar sensurile cu finanțare cunoscută și volum suficient la cel mai bun preț.')}</p></section>
{_clasament(d.get('clasament') or [], sursa)}
<section><h2>Ce s-ar fi întâmplat după decizie</h2>
<p>Exemple extreme din ultima oră, selectate după rezultat pentru fiecare categorie. Fiecare folosește separat 1.500 USD virtuali. Probabilitatea de la momentul observației privește direcția prețului după intrarea decalată. Estimările de mai jos nu se adună și nu reprezintă profitul contului.</p>
{_lectii(d.get('lectii') or [])}
<p class="nota">{_text(d.get('costuri') or 'Costuri neverificate.')}</p></section>
<div class="coloane">
<section><h2>Orizonturi · ultimele 24 de ore</h2>
<p>Numărul de cazuri și scorurile includ doar anticipările în timp real. Le comparăm cu martorul de 50% pentru fiecare durată.</p>
{_orizonturi(d.get('orizonturi') or [])}</section>
<section><h2>Ce se vede în urmă</h2>
{_istoric(d.get('istoric') or {})}</section>
</div>
<section><h2>Resursele procesului de învățare</h2>
<dl class="cifre">
<div><dt>Durata procesării</dt><dd>{_nr(d.get('proces_ms'), 1, " ms")}</dd></div>
<div><dt>CPU · un nucleu</dt><dd>{_nr(r.get('cpu'), 1, "%")}</dd></div>
<div><dt>Memorie</dt><dd>{_nr(r.get('ram'), 1, " MB")}</dd></div>
<div><dt>Procesoare logice</dt><dd>{_nr(r.get('fire'))}</dd></div>
</dl><p class="nota">GPU &nbsp;{_text(r.get('gpu'))}</p></section>
<footer><span>Generat la {_ora(d.get('acum'))} UTC &nbsp;·&nbsp; „—” indică date indisponibile</span>{control}</footer>
</main>{script}</body></html>"""


_CEAS = """
(function () {
  const eticheta = document.getElementById('ceas');
  const t = +eticheta.dataset.t, creat = +eticheta.dataset.acum;
  function verifica() {
    const acum = Date.now()/1000;
    let mesaj = '';
    if (!t || !creat) mesaj = 'Oră lipsă sau invalidă';
    else if (t>creat || creat>acum) mesaj = 'Oră în viitor sau neconcordanță';
    else if (acum - Math.min(t,creat)>150) mesaj = 'Date vechi · verifică procesul';
    if (mesaj) { eticheta.textContent=mesaj; eticheta.className='stare atentie'; }
  }
  verifica();
  setInterval(verifica, 5000);
  const buton=document.getElementById('pauza');
  let pauza=false;
  buton.hidden=false;
  buton.onclick=()=>{pauza=!pauza; buton.textContent=pauza?'Reia reîncărcarea':'Oprește reîncărcarea';};
  setInterval(()=>{if(!pauza) location.reload();},60000);
})();
"""

_STIL = """
:root {color-scheme:light;--text:#142c3c;--calm:#4b6170;--accent:#005e60;--fundal:#f2f5f7;--panou:#fff;--linie:#d8e1e5;--verde:#09644f;--rosu:#9a3426;--semn:#853c11;--avert:#fff1df}
*{box-sizing:border-box}
body{margin:0;color:var(--text);background:var(--fundal);font:15px/1.48 -apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1220px,94%);margin:auto;padding-bottom:24px}
header,footer{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{border-bottom:1px solid var(--linie);padding:19px 0}
.marca{font-weight:750;color:var(--accent);text-transform:uppercase;letter-spacing:1.6px;font-size:12px}.marca span{margin:0 .55em;color:var(--calm)}
.stare,.alerta{font-weight:650;padding:.42rem .8rem;border-radius:6px;color:var(--semn);background:var(--avert)}
.stare{font-size:13px}.activ{background:#dff5e9;color:#125a44}.demo{background:#ffe5a7;color:#652603}
h1,h2,p,dl,dd{margin:0}h1,h2,dd{line-height:1.17}
h1{font-size:clamp(2rem,4vw,3rem);letter-spacing:-.043em;font-weight:720;margin:28px 0 8px}
h2{font-size:clamp(1.11rem,2.4vw,1.35rem);letter-spacing:-.026em}
p,dt,footer{color:var(--calm)}p{margin-top:10px;max-width:92ch}
.introducere{margin:0 0 22px}.nota,dt,footer{font-size:13px}.nota{margin-top:14px}
.alerta{max-width:none;margin-bottom:12px;overflow-wrap:anywhere}
.rezumat,.cifre{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px}
.rezumat{padding:24px 26px;background:#113646;color:white;border-radius:12px}
.rezumat dt{color:#c6e1ea}.rezumat small{font-size:.53em;font-weight:500;color:#c6e1ea}
.rezumat dd{font-size:clamp(1.6rem,3.8vw,2.4rem);letter-spacing:-.032em}
dd{font-size:1.18rem;font-weight:700;margin-top:8px;overflow-wrap:anywhere}
.cifre{margin-top:18px}.cifre dt{font-size:12px}
section{min-width:0;margin-top:16px;border:1px solid var(--linie);border-radius:12px;padding:22px 24px;background:var(--panou);overflow-wrap:anywhere}
.coloane{display:grid;grid-template-columns:1fr 1fr;gap:16px}.coloane .cifre{grid-template-columns:1fr 1fr}
.tabel{margin-top:18px;overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}
td,th{border-bottom:1px solid var(--linie);text-align:right;padding:10px 9px;white-space:nowrap;vertical-align:top}
th{font-size:12px;color:var(--calm);font-weight:650;background:var(--fundal)}
td:first-child,th:first-child{text-align:left;font-weight:650}
tr:last-child td{border:none}.arhiva td,.lung td{font-size:13px}
.lung td:last-child,.arhiva td:last-child,.arhiva td:first-child,.lung td:first-child{white-space:normal;overflow-wrap:anywhere;text-align:left}
.lung td:last-child{width:24%;min-width:11em}.lung th:last-child,.arhiva th:last-child{text-align:left}
.bun{color:var(--verde)}.slab{color:var(--rosu)}.bun,.slab{font-weight:650}
.gol{margin-top:16px;padding:16px;border-radius:6px;background:var(--fundal);font-size:14px;max-width:none}
footer{padding-top:18px}button{background:none;border:1px solid var(--linie);padding:.6em 1em;color:var(--accent);font:inherit;border-radius:6px;cursor:pointer}
@media (max-width:1100px){
  .coloane{display:block}.coloane .cifre{grid-template-columns:repeat(4,minmax(0,1fr))}
  .lung table,.lung tbody,.lung tr,.lung td{display:block}
  .lung thead{display:none}.lung tr{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px 14px;padding:12px 0;border-top:1px solid var(--linie)}
  .lung tr td,.lung tr td:first-child,.lung tr td:last-child{text-align:left;width:auto;min-width:0;white-space:normal;padding:0;border:none;font-size:14px}
  .lung td:before{content:attr(data-camp);display:block;color:var(--calm);font-size:12px;font-weight:500}
}
@media (max-width:760px){
  main{width:calc(100% - 28px)}section,.rezumat{padding:17px 15px}
  .rezumat,.cifre,.coloane .cifre{grid-template-columns:repeat(2,minmax(0,1fr))}
  .rezumat div{display:flex;flex-direction:column;justify-content:space-between}
  h1{margin-top:22px}.marca{font-size:11px}.nota,dt{font-size:12.5px}p{font-size:14px}
  .tabel:not(.scoruri) table,.tabel:not(.scoruri) tbody{display:block}
  .tabel:not(.scoruri) thead{display:none}
  .tabel:not(.scoruri) tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px 12px;padding:14px 0;border-top:1px solid var(--linie)}
  .tabel:not(.scoruri) tr td,.tabel:not(.scoruri) tr td:last-child{width:auto;min-width:0;display:block;text-align:left;white-space:normal;padding:0;border:none;font-size:14px}
  .tabel:not(.scoruri) td:before{content:attr(data-camp);display:block;color:var(--calm);font-size:12px;font-weight:500}
  .tabel:not(.scoruri) td:first-child{grid-column:span 3;font-size:16px;color:var(--accent)}
  .tabel:not(.scoruri) td:first-child:before{display:none}
  .tabel.lung tr td:last-child,.tabel:not(.scoruri):not(.lung) tr td:nth-child(6):last-child{grid-column:span 2}
  .scoruri th,.scoruri td{font-size:12px;padding:8px 4px}
}
@media (max-width:435px){
  .tabel:not(.scoruri) tr,.tabel.lung tr{grid-template-columns:repeat(2,minmax(0,1fr))}
  .tabel:not(.scoruri) td:first-child,.tabel.lung tr td:last-child{grid-column:span 2}.scoruri th,.scoruri td{font-size:11px;padding:8px 2px;letter-spacing:-.01em}.scoruri th{white-space:normal;vertical-align:bottom}
}
@media (prefers-color-scheme:dark) {
 :root{color-scheme:dark;--text:#e6edf2;--calm:#b0c2cf;--accent:#79daca;--fundal:#0c1822;--panou:#122332;--linie:#2c4458;--verde:#7ce6bc;--rosu:#ffafa2;--semn:#ffd2ae;--avert:#4a2d18}
}
@media print{body{background:white;color:#111;font-size:11pt}button{display:none}header,h2{break-after:avoid}tr{break-inside:avoid}.tabel{overflow:visible}.coloane{display:block}}
"""
