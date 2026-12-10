import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 19 — o repornire nu e o pornire la rece: știrile noi din prima citire după repornire rămân live (10.12.2026).

De ce: aplicația repornește la fiecare actualizare (34 de ori în 24 h pe 9–10.12). Prima citire a fiecărei surse după
repornire intra ca arhivă (ora = publicare + 15 min), deși instanța de dinainte citise sursa cu 1–3 minute înainte.
Pe memoria reală (24 h până la 10.12, 13:24 UTC): 301 știri arhivă, dintre care 124 la reporniri (restul, 177, la
pornirea la rece de pe 9.12 după 7 h 18 min de oprire). Exemple reale din date:
- 10:41:50 UTC, repornire: CoinDesk „Live updates: Bitcoin slips under $48,000…” (publicată 09:52:39, întârziată de
  flux) a primit ora 10:07:39 — cu 34 min înainte ca aplicația s-o vadă, deși la 10:07 aplicația citea CoinDesk și
  știrea nu era acolo (informație din viitor în trăsături);
- 12:07:19 UTC, repornire: Crypto Briefing „Bitcoin and Ether spot ETFs log inflows…” (publicată 12:05:09, importanță
  0,8) a primit ora 12:20:09, cu 12,8 min în viitor: pragul căii rapide (engine._news_seen) sărea la 12:20:09 și știrile
  importante live din acel interval nu mai declanșau calea rapidă (18 în 24 h).
Regula nouă: dacă instanța de dinainte a citit cu succes aceeași sursă cu cel mult 3 h în urmă (`surse_stiri`), prima
citire e o continuare: un titlu care nu e în `stiri_vazute` a apărut în flux după ultima citire, deci e live (ora =
acum). Pornirea la rece rămâne arhivă, iar arhiva nu primește niciodată o oră din viitor.
Rulează: python tests/test_stiri_19.py"""
import calendar
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri19_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_surse as ss  # noqa: E402
from pariuai.news import HIST_DELAY_MS, NewsBrain, _id  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
BAZE = ["BTC", "ETH", "NVDAX", "ONDO", "CRCLX", "XMR", "SOL", "DOGE", "AMZNX", "GOOGLX"]
URL = {nume: url for nume, url, _, _ in ss.SURSE}


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def ms(s: str) -> int:
    return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M:%S")) * 1000


def rfc(t_ms: int) -> str:
    return time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime(t_ms / 1000))


def rss(items):
    x = "".join(f"<item><title>{t}</title><link>https://ex.com/{i}</link><pubDate>{rfc(p)}</pubDate></item>"
                for i, (t, p) in enumerate(items))
    return f"<?xml version='1.0'?><rss version='2.0'><channel><title>t</title>{x}</channel></rss>".encode()


GOL = b"<?xml version='1.0'?><rss version='2.0'><channel><title>t</title></channel></rss>"


class Ceas:
    """time.time fix (aplicația și firele de citire văd aceeași oră)."""

    def __init__(self, t_ms):
        self.t = t_ms / 1000.0
        self._orig = time.time

    def __enter__(self):
        time.time = lambda: self.t
        return self

    def __exit__(self, *a):
        time.time = self._orig


def fluxuri(dupa_url: dict):
    def fals(url, timeout=None):
        if url in dupa_url:
            return 200, rss(dupa_url[url]), "application/rss+xml"
        return 200, GOL, "application/rss+xml"
    return fals


def instanta(db: str):
    st = Store(Path(TMP) / db)
    nb = NewsBrain(st, lambda: {})
    nb.set_markets([{"base": b, "symbol": f"{b}/USD:USD"} for b in BAZE])
    return st, nb


def instanta_de_dinainte(db: str, citiri: dict, vazute=()):
    """Memoria lăsată de instanța care rula înainte de repornire: `surse_stiri` (ultima citire reușită a fiecărei
    surse) și titlurile deja văzute (`stiri_vazute`)."""
    st, _ = instanta(db)
    for nume, t in citiri.items():
        st.execute("INSERT OR REPLACE INTO surse_stiri VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (nume, nume, URL.get(nume, ""), 40, 40, t, t, 200, "", 25, t - 60_000, 500))
    for nid, sursa, ts, fs, titlu in vazute:
        st.execute("INSERT INTO stiri_vazute (id, sursa, ts, first_seen, titlu, simboluri, legata) VALUES (?,?,?,?,?,?,?)",
                   (nid, sursa, ts, fs, titlu, "", 0))
    return st


def colecteaza(nb, ceas_ms, dupa_url):
    real = ss.descarca
    ss.descarca = fluxuri(dupa_url)
    try:
        with Ceas(ceas_ms):
            nb.collect()
    finally:
        ss.descarca = real


def stire(st, inceput):
    r = st.query("SELECT ts, avail_ts, received_ts, importance FROM news WHERE title LIKE ?", (inceput + "%",))
    assert len(r) == 1, (inceput, r)
    return r[0]


# ---- scenariul A: repornirea de la 10:41:50 UTC (date reale) ----
A_NOW = ms("2026-12-10 10:41:50")
A_COINDESK = ("Live updates: Bitcoin slips under $48,000 as traders brace for CPI after Fed hike", ms("2026-12-10 09:52:39"))
A_DECRYPT = ("Nvidia Cuts Jensen Huang's Pay to $1, Warns of 'Material' Fines Over Taiwan Deliveries",
             ms("2026-12-10 10:39:26"))


def test_repornirea_e_continuare():
    st = instanta_de_dinainte("a.db", {"CoinDesk": A_NOW - 150_000, "Decrypt": A_NOW - 150_000})
    nb = NewsBrain(st, lambda: {})  # repornire: instanță nouă pe aceeași memorie
    nb.set_markets([{"base": b, "symbol": f"{b}/USD:USD"} for b in BAZE])
    assert nb.cititor.inainte.get("CoinDesk") == A_NOW - 150_000
    colecteaza(nb, A_NOW, {URL["CoinDesk"]: [A_COINDESK], URL["Decrypt"]: [A_DECRYPT]})
    ts, av, rc, _ = stire(st, "Live updates: Bitcoin slips under $48,000")
    assert ts == A_COINDESK[1] and rc == A_NOW
    assert av == A_NOW, ("CoinDesk: disponibilă înainte ca aplicația s-o vadă (vechi: 10:07:39)", av)
    ts, av, rc, _ = stire(st, "Nvidia Cuts Jensen Huang")
    assert av == rc == A_NOW, ("Decrypt: ora din viitor (vechi: 10:54:26)", av)
    ok("repornirea de la 10:41:50: CoinDesk disponibilă la 10:41:50 (vechi 10:07:39, cu 34 min înainte de citire); "
       "Decrypt la 10:41:50 (vechi 10:54:26, în viitor)")


# ---- scenariul B: repornirea de la 12:07:19 UTC (date reale) + un titlu văzut înainte de repornire ----
B_NOW = ms("2026-12-10 12:07:19")
B_ETF = ("Bitcoin and Ether spot ETFs log inflows while Solana funds see outflows", ms("2026-12-10 12:05:09"))
B_KOBEISSI = ("Kobeissi Letter Says BTC Futures Longs Near a Record 12% as Bitcoin Loses $50K", ms("2026-12-10 11:34:50"))
B_VAZUTA = ("Dogecoin Price Prediction: DOGE Must Break the $0.055 Trendline Before Any Run to $0.06",
            ms("2026-12-10 10:29:26"))


def test_titlu_vazut_inainte_si_calea_rapida():
    vaz = [(_id(B_VAZUTA[0], B_VAZUTA[1]), "CryptoDaily", B_VAZUTA[1], ms("2026-12-10 11:04:44"), B_VAZUTA[0])]
    citiri = {k: B_NOW - 120_000 for k in ("Crypto Briefing", "CryptoDaily")}
    st = instanta_de_dinainte("b.db", citiri, vaz)
    nb = NewsBrain(st, lambda: {})
    nb.set_markets([{"base": b, "symbol": f"{b}/USD:USD"} for b in BAZE])
    news_seen = B_NOW - 60_000  # engine: pragul căii rapide la repornire (aproximativ ora pornirii)
    colecteaza(nb, B_NOW, {URL["Crypto Briefing"]: [B_ETF], URL["CryptoDaily"]: [B_KOBEISSI, B_VAZUTA]})
    ts, av, rc, imp = stire(st, "Bitcoin and Ether spot ETFs")
    assert av == rc == B_NOW and imp >= 0.8, ("ETF: ora din viitor (vechi: 12:20:09)", av - B_NOW, imp)
    ts, av, rc, _ = stire(st, "Kobeissi Letter")
    assert av == rc == B_NOW, ("Kobeissi: disponibilă înainte de citire (vechi: 11:49:50)", av - B_NOW)
    ts, av, rc, _ = stire(st, "Dogecoin Price Prediction")  # văzută înainte de repornire (nelegată atunci): arhivă
    assert av == ts + HIST_DELAY_MS < rc, (av, ts)
    # calea rapidă (aceeași interogare ca engine.check_important_news): știrea ETF o declanșează, iar pragul nu sare în
    # viitor, deci o știre importantă live la 12:12 o declanșează și ea
    rows = st.query("SELECT symbols, avail_ts FROM news WHERE avail_ts > ? AND importance >= 0.8", (news_seen,))
    assert any("BTC" in r[0] for r in rows), rows
    news_seen = max(r[1] for r in rows)
    assert news_seen <= B_NOW, ("pragul căii rapide a sărit în viitor", news_seen - B_NOW)
    k = ss.Cititor.cheie("Crypto Briefing", URL["Crypto Briefing"])
    nb.cititor.stare[k]["ultima_incercare"] = 0
    t2 = B_NOW + 5 * 60_000
    colecteaza(nb, t2, {URL["Crypto Briefing"]: [B_ETF, ("Bitcoin ETF outflows hit record as BTC drops 6%", t2 - 30_000)]})
    rows2 = st.query("SELECT title, avail_ts FROM news WHERE avail_ts > ? AND importance >= 0.8", (news_seen,))
    assert any(r[0].startswith("Bitcoin ETF outflows") for r in rows2), ("știrea importantă live a fost sărită", rows2)
    ok("repornirea de la 12:07:19: ETF (importanță 0,8) și Kobeissi live; titlul văzut înainte rămâne arhivă; pragul "
       "căii rapide rămâne ≤ acum, iar știrea importantă de la 12:12 nu e sărită")


# ---- scenariul C: pornirea la rece (9.12, 17:59 local, după 7 h 18 min de oprire) ----
def test_pornirea_la_rece_ramane_arhiva():
    now = ms("2026-12-09 15:59:30")
    vechi = ("Ethereum developers set date for next network upgrade", now - 5 * 3_600_000)
    proaspata = ("Solana network halts block production for 40 minutes", now - 120_000)
    st = instanta_de_dinainte("c.db", {"Decrypt": now - 438 * 60_000})  # ultima citire acum 7 h 18 min
    nb = NewsBrain(st, lambda: {})
    nb.set_markets([{"base": b, "symbol": f"{b}/USD:USD"} for b in BAZE])
    colecteaza(nb, now, {URL["Decrypt"]: [vechi, proaspata], URL["The Block"]: [vechi]})  # The Block: nicio citire
    ts, av, rc, _ = stire(st, "Ethereum developers set date")
    assert av == ts + HIST_DELAY_MS and av < rc, "pornirea la rece: arhivă (publicare + 15 min), ca înainte"
    ts, av, rc, _ = stire(st, "Solana network halts")
    assert av == rc == now, ("știrea de acum 2 min: disponibilă acum, nu în viitor", av - now)
    for av, rc in st.query("SELECT avail_ts, received_ts FROM news"):
        assert av <= rc, "nicio știre nu e disponibilă după citire + 0 (ora din viitor)"
    ok("pornirea la rece (7 h 18 min de oprire, sursă nouă): arhivă, ca înainte; știrea de acum 2 min disponibilă acum, "
       "nu peste 13 min")


def test_pragul_continuarii():
    c = ss.Cititor()
    now = ms("2026-12-10 13:00:00")
    c.inainte = {"Bing (zcash)": now - 100 * 60_000, "Bing (monero)": now - 4 * 3_600_000, "Decrypt": now + 1}
    assert c.continuare("Bing (zcash)", now), "rotația Bing (~99 min pe grup) + repornirea: continuare"
    assert not c.continuare("Bing (monero)", now), "4 h fără citire: pornire la rece"
    assert not c.continuare("Decrypt", now), "o citire din viitor nu e o continuare"
    assert not c.continuare("CoinDesk", now), "sursă necitită niciodată: pornire la rece"
    assert ss.CONTINUARE_MS == 3 * 3_600_000
    ok("pragul: 100 min (rotația Bing) = continuare; 4 h, sursă nouă sau oră din viitor = pornire la rece")


if __name__ == "__main__":
    print("[ȘTIRI] 19 — repornirea nu e pornire la rece: știrile noi rămân live")
    test_repornirea_e_continuare()
    test_titlu_vazut_inainte_si_calea_rapida()
    test_pornirea_la_rece_ramane_arhiva()
    test_pragul_continuarii()
    print(f"OK: {len(PASSED)} verificări")
