import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[ȘTIRI] 32 — Ora publicării, a recepției și a reviziei pe fiecare articol (S5 = mandatul 06 §3 P3; rularea 36, 11.12.2026).

Pe copia din 10.12 (3.439 de rânduri din `news`): 170 (4,9%) erau versiuni ulterioare ale unui articol deja recepționat
(aceeași sursă + URL), 149 intrate ca știri proaspete, 40 porneau o poveste nouă; fluxurile nu păstrau decât o oră pe
titlu (`published` SAU `updated`). Verificări:
1) `stiri_surse.ore_flux` / `parseaza`: publicarea, revizia (`updated`, `dc:modified`) și ghidul, numai când fluxul le dă
   cu adevărat (feedparser mapează `updated_parsed` -> `published_parsed`); `ts` neschimbat;
2) `stiri_ore.Registru`: versiunea 1 = prima recepție (și `first_seen` din `stiri_vazute` pentru titlurile de dinainte),
   revizii „titlu” / „ora_rev” / „ora_pub”, nimic la recitirea aceluiași articol, arhiva la pornirea la rece, aceeași
   numerotare după repornire, `id_prima_versiune`;
3) `raport` (registru + retro pe `news`): reviziile intrate ca știri noi, decalajul, ora mutată, poveștile noi false;
4) `NewsBrain.collect` cap-coadă: registrul se umple, iar `news` e identic cu / fără registru (influență zero).
Pică pe codul vechi (lipsesc `stiri_ore`, `ore_flux`) și trece pe cel nou.
Rulează: python tests/test_stiri_32.py"""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri32_")
os.environ["PARIUAI_DATA"] = str(Path(TMP) / "date")
(Path(TMP) / "date").mkdir(parents=True, exist_ok=True)
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import news as N  # noqa: E402
from pariuai import stiri_surse as ss  # noqa: E402
from pariuai import stiri_ore as O  # noqa: E402
from pariuai.store import Store  # noqa: E402

H = 3_600_000
M = 60_000
n_ok = 0
deschise = []


def ok(cond, msg):
    global n_ok
    if not cond:
        print("PICAT:", msg)
        for s in deschise:
            try:
                s.conn.close()
            except Exception:
                pass
        sys.exit(1)
    n_ok += 1
    print("ok:", msg)


def rfc(ms):
    return time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime(ms / 1000))


def iso(ms):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms / 1000))


_ACUM_H = (int(time.time() * 1000) // H) * H
T0 = _ACUM_H - 6 * H
# [ȘTIRI] r38: `news._id` depinde de ziua UTC; scenariul folosește [T0 − 1 h, T0 + 6 h]. Între 01:00 și 06:59 UTC
# intervalul traversa miezul nopții și verificarea `id_prima_versiune` pica determinist (respinsese 574156aec493
# [RADAR] la 03:20:56 RO). Atunci scenariul se mută ieri la 12:00 UTC: aceeași zi UTC, tot în trecut (≤ 19 h).
if (T0 - H) // (24 * H) != (T0 + 6 * H) // (24 * H):
    T0 = (_ACUM_H // (24 * H)) * (24 * H) - 12 * H

# ---------- 1) orele din flux ----------
rss = (f'<?xml version="1.0"?><rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" '
       f'xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><title>x</title>'
       f'<item><title>Alpha only pubdate</title><link>https://a.test/a?utm_source=rss</link><guid isPermaLink="false">'
       f'g-a</guid><pubDate>{rfc(T0)}</pubDate></item>'
       f'<item><title>Beta updated later</title><link>https://a.test/b</link><pubDate>{rfc(T0)}</pubDate>'
       f'<atom:updated>{iso(T0 + 2 * H)}</atom:updated></item>'
       f'<item><title>Gamma dc modified</title><link>https://a.test/c</link><pubDate>{rfc(T0)}</pubDate>'
       f'<dc:modified>{iso(T0 + 3 * H)}</dc:modified></item>'
       f'<item><title>Delta only dc date</title><link>https://a.test/d</link><dc:date>{iso(T0 + H)}</dc:date></item>'
       f'</channel></rss>').encode()
it = {x["title"]: x for x in ss.parseaza(rss, "application/rss+xml", "Sursa A")}
ok(it["Alpha only pubdate"]["pub_flux"] == T0 and it["Alpha only pubdate"]["rev_flux"] is None
   and it["Alpha only pubdate"]["ghid"] == "g-a" and it["Alpha only pubdate"]["ts"] == T0,
   "numai pubDate: publicarea = ts, fără revizie (nu ia `published` mapat sub `updated`), ghidul")
ok(it["Beta updated later"]["pub_flux"] == T0 and it["Beta updated later"]["rev_flux"] == T0 + 2 * H
   and it["Beta updated later"]["ts"] == T0, "atom:updated: revizia separată, ts rămâne ora publicării")
ok(it["Gamma dc modified"]["rev_flux"] == T0 + 3 * H, "dc:modified: revizia")
ok(it["Delta only dc date"]["pub_flux"] is None and it["Delta only dc date"]["rev_flux"] == T0 + H
   and it["Delta only dc date"]["ts"] == T0 + H, "numai dc:date: publicarea lipsă (ts ca înainte)")
atom = (f'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>t</title><entry><title>Epsilon atom</title>'
        f'<id>urn:e</id><link href="https://a.test/e"/><published>{iso(T0)}</published><updated>{iso(T0 + H)}</updated>'
        f'</entry></feed>').encode()
e = ss.parseaza(atom, "application/atom+xml", "Sursa A")[0]
ok(e["pub_flux"] == T0 and e["rev_flux"] == T0 + H and e["ghid"] == "urn:e" and e["ts"] == T0, "Atom: published / updated / id")
ok(O.norm_url("http://www.A.test/x/?utm_source=rss&id=3#top") == "https://a.test/x?id=3"
   and O.grup_sursa("Bing coindesk.com") == "Bing" and O.grup_sursa("Yahoo Finance (AAPL)") == "Yahoo Finance",
   "URL normalizat (fără urmărire, www, fragment), sursele pe grup")

# ---------- 2) registrul ----------
st = Store(Path(TMP) / "date" / "memorie.db")
deschise.append(st)
st.execute("CREATE TABLE IF NOT EXISTS stiri_vazute (id TEXT, sursa TEXT, ts INTEGER, first_seen INTEGER, titlu TEXT, "
           "simboluri TEXT, legata INTEGER, rezumat TEXT, PRIMARY KEY (id, sursa))")
# un titlu văzut cu 50 de minute înainte de instalare: prima recepție reală = first_seen
vechi_t = "Old article seen before install"
st.execute("INSERT INTO stiri_vazute VALUES (?,?,?,?,?,?,?,?)",
           (N._id(vechi_t, T0 - H), "Sursa A", T0 - H, T0 - 50 * M, vechi_t, "", 0, ""))


def item(titlu, url, pub, rev=None, ghid="", sursa="Sursa A", rss_=True, **k):
    d = {"title": titlu, "source": sursa, "url": url, "ts": pub, "summary": "", "sentiment": None, "cheie": sursa}
    if rss_:
        d.update({"pub_flux": pub, "rev_flux": rev, "ghid": ghid})
    d.update(k)
    return d


R = O.Registru()
t1 = T0 + 10 * M
lot1 = [item("Bitcoin ETF approved by regulator", "https://a.test/etf", T0),
        item("Market wrap: stocks rise", "https://a.test/wrap", T0 + M),
        item("Coin upgrade ships", "https://a.test/up", T0, rev=T0),
        item(vechi_t, "https://a.test/old", T0 - H),
        item("Bing piece", "https://b.test/x", T0, sursa="Bing b.test", rss_=False)]
s1 = R.observa(st, lot1, t1)
ok(s1 == {"articole_noi": 5, "versiuni_noi": 0}, "prima citire: 5 articole, versiunea 1")
v = {r[0]: r for r in st.query(f"SELECT titlu, versiune, receptie_ts, arhiva, tip FROM {O.TABEL}")}
ok(v[vechi_t][2] == T0 - 50 * M and v[vechi_t][3] == 0 and v["Market wrap: stocks rise"][2] == t1,
   "prima recepție: first_seen din stiri_vazute pentru titlul de dinainte, altfel acum")
# a doua citire: aceleași articole, neschimbate -> nimic
s2 = R.observa(st, [dict(x) for x in lot1], t1 + 2 * M)
ok(s2["versiuni_noi"] == 0 and s2["articole_noi"] == 0, "recitirea aceluiași articol: nicio versiune")
# a treia citire: titlul wrap-ului schimbat (ora din flux mutată), revizie nouă la upgrade, ETF re-datat, ghid nou la etf
t3 = t1 + 3 * H
lot3 = [item("Bitcoin ETF approved by regulator", "https://a.test/etf?utm_medium=x", T0 + 2 * H, ghid="nou"),
        item("Market wrap: stocks fall as tech slides", "https://a.test/wrap", T0 + 3 * H),
        item("Coin upgrade ships", "https://a.test/up/", T0, rev=T0 + 2 * H),
        item("Bing piece", "https://b.test/x", T0 + 2 * H, sursa="Bing b.test", rss_=False)]
s3 = R.observa(st, lot3, t3)
tip = {r[0]: r[1] for r in st.query(f"SELECT titlu, tip FROM {O.TABEL} WHERE versiune=2")}
ok(s3["versiuni_noi"] == 3 and tip == {"Market wrap: stocks fall as tech slides": "titlu", "Coin upgrade ships": "ora_rev",
                                       "Bitcoin ETF approved by regulator": "ora_pub"},
   "revizii: titlu schimbat / oră de revizie nouă / oră de publicare mutată (URL cu urmărire și ghid nou = același articol)")
ok(not st.query(f"SELECT 1 FROM {O.TABEL} WHERE sursa='Bing b.test' AND versiune>1"),
   "fără ora publicării din flux (Bing): ora mutată nu e revizie")
ok(lot3[1].get("s5_revizie_a") == N._id("Market wrap: stocks rise", T0 + M) and lot3[1]["s5_versiune"] == 2,
   "titlul revizuit arată spre prima versiune (deduplicarea pe articol)")
# pornire la rece: prima citire marcată arhivă
s4 = R.observa(st, [item("Cold start archive piece", "https://a.test/cold", T0, prima_citire=True)], t3 + M)
ok(st.query(f"SELECT arhiva FROM {O.TABEL} WHERE titlu='Cold start archive piece'")[0][0] == 1,
   "prima citire după pornirea la rece: arhivă (ora recepției nesigură)")
# repornirea: un registru nou continuă numerotarea, fără dubluri
R2 = O.Registru()
s5 = R2.observa(st, [item("Market wrap: stocks fall as tech slides", "https://a.test/wrap", T0 + 3 * H),
                     item("Market wrap: stocks rebound late", "https://a.test/wrap", T0 + 5 * H)], t3 + H)
ok(s5 == {"articole_noi": 0, "versiuni_noi": 1}
   and st.query(f"SELECT MAX(versiune) FROM {O.TABEL} WHERE url='https://a.test/wrap'")[0][0] == 3,
   "după repornire: același articol continuă (versiunea 3), fără articol nou")
# ora din flux (T0 + 5 h) e după momentul observării (t3 + 1 h = T0 + 4 h 10 min): id-ul din `news` și din registru
# folosește ora plafonată, min(ts, acum), exact ca `news.ingest`
id_reb = N._id("Market wrap: stocks rebound late", min(T0 + 5 * H, t3 + H))
mp = O.id_prima_versiune(st, [id_reb, N._id("Bitcoin ETF approved by regulator", T0 + 2 * H), "necunoscut"])
id1 = N._id("Market wrap: stocks rise", T0 + M)
ok(mp == {id_reb: id1,
          N._id("Bitcoin ETF approved by regulator", T0 + 2 * H): N._id("Bitcoin ETF approved by regulator", T0)}
   if N._id("Bitcoin ETF approved by regulator", T0 + 2 * H) != N._id("Bitcoin ETF approved by regulator", T0)
   else mp == {id_reb: id1},
   "id_prima_versiune: revizia -> prima versiune; necunoscutul lipsește")

# ---------- 3) raportul ----------
# `news`: v1 și v2 ale wrap-ului, ambele intrate (v2 live), plus o știre fără revizii
rows = [(id1, T0 + M, "Market wrap: stocks rise", "Sursa A", "https://a.test/wrap", "MACRO", 0.0, "macro", 0.9, t1, t1),
        (N._id("Market wrap: stocks fall as tech slides", T0 + 3 * H), T0 + 3 * H, "Market wrap: stocks fall as tech slides",
         "Sursa A", "https://a.test/wrap", "MACRO", 0.0, "macro", 0.9, t3, t3),
        (N._id("Coin upgrade ships", T0), T0, "Coin upgrade ships", "Sursa A", "https://a.test/up", "COIN/USD:USD", 0.0,
         "lansare", 0.5, t1, t1)]
st.executemany("INSERT OR IGNORE INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
rap = O.raport(st, t3 + 2 * H)
sa = next(r for r in rap["registru"]["surse"] if r["sursa"] == "Sursa A")
ok(sa["revizii"] == {"titlu": 2, "ora_rev": 1, "ora_pub": 1} and sa["articole_revizuite"] == 3
   and sa["revizii_intrate_ca_stiri_noi"] == 1 and sa["dintre_care_live"] == 1,
   "raportul pe sursă: reviziile pe tip, articolele revizuite, revizia intrată ca știre nouă live")
ok(sa["latenta_publicare_receptie_min"]["n"] >= 3 and sa["decalaj_revizie_h"]["mediana"] is not None
   and rap["registru"]["total"]["surse_cu_ora_reviziei"] >= 1, "latența publicare -> recepție, decalajul reviziei")
rn = rap["retro_news"]
ok(rn["versiuni_ulterioare"] == 1 and rn["cu_titlu_schimbat"] == 1 and rn["intrate_live"] == 1
   and rn["ora_din_flux_mutata"] == 1 and rn["in_24h"] == 1 and rn["pe_sursa"] == {"Sursa A": 1},
   "retro pe `news` (după URL): versiunea ulterioară, live, ora mutată")
ok(rn["in_24h_poveste_noua"] + rn["in_24h_unite_cu_v1"] == 1, "retro: poveste nouă sau unită cu prima versiune")
d = Path(TMP) / "rapoarte_test"
f = O.scrie_raport(st, d, t3 + 2 * H)
ok(f.exists() and json.loads(f.read_text(encoding="utf-8"))["versiune"] == O.VERSIUNE, "rapoarte/stiri_ore.json scris atomic")
ok(O.dosar_rapoarte(st) is None, "pe o bază de test nu se scrie în rapoartele aplicației")

# ---------- 4) NewsBrain.collect cap-coadă, influență zero ----------


def colecteaza(cu_registru: bool, cale: Path):
    s = Store(cale)
    deschise.append(s)
    nb = N.NewsBrain(s, lambda: {})
    nb.set_markets([{"base": "BTC", "symbol": "BTC/USD:USD"}, {"base": "ETH", "symbol": "ETH/USD:USD"}])
    loturi = [[item("Bitcoin rallies past resistance", "https://c.test/1", T0, ghid="c1"),
               item("Ether slips as fees fall", "https://c.test/2", T0 + M)],
              [item("Bitcoin rallies past resistance, extends gains", "https://c.test/1", T0 + H, ghid="c1"),
               item("Ether slips as fees fall", "https://c.test/2", T0 + M)]]
    vechi_fetch, vechi_pas = nb.fetch_rss, O.pas
    if not cu_registru:
        O.pas = lambda *a, **k: {"stare": "oprit"}
    try:
        for lot in loturi:
            nb.fetch_rss = lambda lot=lot: [dict(x) for x in lot]
            nb.collect()
    finally:
        O.pas = vechi_pas
    news = s.query("SELECT id, ts, title, source, url, symbols, category, importance FROM news ORDER BY id")
    ver = s.query(f"SELECT versiune, tip FROM {O.TABEL} ORDER BY articol, versiune") if cu_registru else []
    s.conn.close()
    return news, ver, nb


(Path(TMP) / "c1").mkdir()
(Path(TMP) / "c2").mkdir()
news_a, ver_a, nb_a = colecteaza(True, Path(TMP) / "c1" / "memorie.db")
news_b, _, _ = colecteaza(False, Path(TMP) / "c2" / "memorie.db")
ok([t for _, t in ver_a].count("titlu") == 1 and len(ver_a) == 3
   and nb_a.ore.get("versiuni_noi") == 1, "collect: registrul se umple (2 articole, 1 revizie de titlu)")
ok(news_a == news_b and len(news_a) == 3, "influență zero: `news` identic cu / fără registru (revizia intră ca înainte)")

for s in deschise:
    try:
        s.conn.close()
    except Exception:
        pass
shutil.rmtree(TMP, ignore_errors=True)
print(f"test_stiri_32: toate cele {n_ok} verificări au trecut")
