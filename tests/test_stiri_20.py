import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 20 — continuarea după repornire se aplică și la citirea din pornire (engine.bootstrap) (10.12.2026).

De ce: rularea 23 a făcut ca prima citire a unei surse după o repornire să fie continuare (live), nu arhivă, dar numai
pe ramura `live`. La repornire însă prima citire e `engine.bootstrap` -> `news.collect(backfill=True)`, adică
`ingest(live=False)`, deci regula nu se aplica niciodată. Verificat pe calculator după instalarea din 10.12, 16:02:34
(ora României): Yahoo „BlackRock Just Added $300 Million of Nebius…” (NBIS, publicată 13:45:55 UTC, importanță 0,8,
nevăzută înainte, cu grupul Yahoo citit de instanța de dinainte) a primit tot arhiva: disponibilă la 14:00:55 UTC,
cu 1,9 min înainte ca aplicația s-o citească (14:02:51). Fiind sub pragul căii rapide (ora pornirii), nici calea rapidă
n-a văzut-o. Reluat pe 24 h (35 de reporniri): 109 știri din prima citire erau continuare; 66 aveau ora dinaintea
citirii (-> 1), 17 erau numărate la o bară la care aplicația nu le avea (-> 0), 25 importante sărite de calea rapidă
(-> 0).
Rulează: python tests/test_stiri_20.py"""
import calendar
import inspect
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri20_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_surse as ss  # noqa: E402
from pariuai.news import HIST_DELAY_MS, NewsBrain, _id  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
BAZE = ["BTC", "ETH", "NBIS", "GOOGLX", "ANTX", "SOL"]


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
    def __init__(self, t_ms):
        self.t = t_ms / 1000.0
        self._orig = time.time

    def __enter__(self):
        time.time = lambda: self.t
        return self

    def __exit__(self, *a):
        time.time = self._orig


def yahoo_nbis():
    """(cheie, url) grupului Yahoo care conține NBIS, cum îl construiește aplicația pentru aceste piețe."""
    for nume, url, _, _ in ss.surse_yahoo(BAZE):
        if "NBIS" in url:
            return ss.Cititor.cheie(nume, url), url
    raise AssertionError("grupul Yahoo cu NBIS lipsește")


def instanta(db: str, citiri: dict, vazute=()):
    """Memoria lăsată de instanța de dinainte (surse_stiri + stiri_vazute), apoi o instanță nouă pe ea (repornire)."""
    st = Store(Path(TMP) / db)
    NewsBrain(st, lambda: {})  # creează tabelele
    for cheie, (url, t) in citiri.items():
        st.execute("INSERT OR REPLACE INTO surse_stiri VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (cheie, cheie.split(" (")[0], url, 40, 40, t, t, 200, "", 20, t - 60_000, 900))
    for nid, sursa, ts, fs, titlu in vazute:
        st.execute("INSERT INTO stiri_vazute (id, sursa, ts, first_seen, titlu, simboluri, legata) VALUES (?,?,?,?,?,?,?)",
                   (nid, sursa, ts, fs, titlu, "", 0))
    nb = NewsBrain(st, lambda: {})
    nb.set_markets([{"base": b, "symbol": f"{b}/USD:USD"} for b in BAZE])
    return st, nb


def pornire(nb, ceas_ms, dupa_url: dict):
    """Exact citirea din engine.bootstrap: news.collect(backfill=True)."""
    def fals(url, timeout=None):
        for cheie, items in dupa_url.items():
            if cheie in url:
                return 200, rss(items), "application/rss+xml"
        return 200, GOL, "application/rss+xml"
    real = ss.descarca
    ss.descarca = fals
    try:
        with Ceas(ceas_ms):
            nb.collect(backfill=True)
    finally:
        ss.descarca = real


def stire(st, inceput):
    r = st.query("SELECT ts, avail_ts, received_ts, importance FROM news WHERE title LIKE ?", (inceput + "%",))
    assert len(r) == 1, (inceput, r)
    return r[0]


# ---- repornirea reală din 10.12, 16:02:34 ora României (14:02:34 UTC); citirea din pornire la 14:02:51 UTC ----
PORNIRE = ms("2026-12-10 14:02:34")
CITIRE = ms("2026-12-10 14:02:51")
NBIS = ("BlackRock Just Added $300 Million of Nebius Which is Enough to Keep Me Adding", ms("2026-12-10 13:45:55"))
GOOG = ("Alphabet May End in the Red This Year. Here's Why 2027 May Be Different.", ms("2026-12-10 13:50:02"))
VAZUTA = ("Nebius Group Stock Rises After Microsoft Capacity Deal Expansion", ms("2026-12-10 12:40:00"))


def test_bootstrap_dupa_repornire_e_continuare():
    k, url = yahoo_nbis()
    vaz = [(_id(VAZUTA[0], VAZUTA[1]), "Yahoo Finance", VAZUTA[1], ms("2026-12-10 12:44:10"), VAZUTA[0])]
    st, nb = instanta("a.db", {k: (url, CITIRE - 120_000)}, vaz)
    assert nb.cititor.inainte.get(k) == CITIRE - 120_000
    pornire(nb, CITIRE, {"NBIS": [NBIS, GOOG, VAZUTA]})
    ts, av, rc, imp = stire(st, "BlackRock Just Added $300 Million of Nebius")
    assert ts == NBIS[1] and rc == CITIRE
    assert av == CITIRE, ("NBIS: arhivă la pornire, disponibilă înainte de citire (vechi: 14:00:55)",
                          (CITIRE - av) / 60_000)
    ts, av, rc, _ = stire(st, "Alphabet May End in the Red")
    assert av == rc == CITIRE
    ts, av, rc, _ = stire(st, "Nebius Group Stock Rises")  # văzută înainte de repornire: rămâne arhivă
    assert av == ts + HIST_DELAY_MS < rc, (av, ts)
    # calea rapidă (aceeași interogare ca engine.check_important_news; pragul pornește de la ora pornirii)
    rows = st.query("SELECT symbols, avail_ts FROM news WHERE avail_ts > ? AND importance >= 0.8", (PORNIRE,))
    assert any("NBIS" in r[0] for r in rows), ("știrea importantă NBIS nu ajunge la calea rapidă", rows, imp)
    ok("pornirea după repornirea de la 16:02:34: NBIS (importanță 0,8) disponibilă la citire (14:02:51 UTC, vechi "
       "14:00:55) și văzută de calea rapidă; titlul văzut înainte de repornire rămâne arhivă")


def test_pornirea_la_rece_ramane_arhiva():
    k, url = yahoo_nbis()
    now = ms("2026-12-09 15:59:30")
    vechi = ("Nebius signs new multi-year GPU capacity agreement", now - 5 * 3_600_000)
    proaspata = ("Nebius shares jump in premarket trading", now - 120_000)
    st, nb = instanta("b.db", {k: (url, now - 438 * 60_000)})  # ultima citire acum 7 h 18 min
    pornire(nb, now, {"NBIS": [vechi, proaspata]})
    ts, av, rc, _ = stire(st, "Nebius signs new multi-year")
    assert av == ts + HIST_DELAY_MS < rc, "pornirea la rece: arhivă (publicare + 15 min), ca înainte"
    ts, av, rc, _ = stire(st, "Nebius shares jump")
    assert av == rc == now, "fără oră din viitor"
    for av, rc in st.query("SELECT avail_ts, received_ts FROM news"):
        assert av <= rc
    ok("pornirea la rece (7 h 18 min fără citire): arhivă, ca înainte; nicio oră din viitor")


def test_arhivele_fara_steag_raman_arhiva_si_calea_e_bootstrap():
    st, nb = instanta("c.db", {})
    now = ms("2026-12-10 14:10:00")
    with Ceas(now):  # AlphaVantage / GDELT / CSV: ingest(live=False), fără steagul `continuare`
        nb.ingest([{"title": "Bitcoin ETF inflows top $1 billion as BTC rebounds", "ts": now - 3_600_000,
                    "source": "AlphaVantage", "summary": "", "sentiment": 0.2}], live=False)
        nb.ingest([{"title": "Ethereum upgrade goes live on mainnet", "ts": now - 2_400_000, "source": "GDELT",
                    "summary": "", "sentiment": 0.1, "prima_citire": True}], live=False)
    ts, av, rc, _ = stire(st, "Bitcoin ETF inflows top")
    assert av == ts + HIST_DELAY_MS < rc, "arhiva AlphaVantage rămâne arhivă"
    ts, av, rc, _ = stire(st, "Ethereum upgrade goes live")
    assert av == ts + HIST_DELAY_MS < rc, "prima citire fără continuare rămâne arhivă"
    from pariuai import engine
    src = inspect.getsource(engine.Engine.bootstrap) if hasattr(engine, "Engine") else inspect.getsource(engine)
    assert "collect(backfill=True)" in src, "testul urmează calea reală a pornirii"
    ok("arhivele fără steag (AlphaVantage, GDELT, prima citire la rece) rămân arhivă; pornirea citește prin "
       "collect(backfill=True), calea testată mai sus")


if __name__ == "__main__":
    print("[ȘTIRI] 20 — continuarea după repornire și la citirea din pornire (bootstrap)")
    test_bootstrap_dupa_repornire_e_continuare()
    test_pornirea_la_rece_ramane_arhiva()
    test_arhivele_fara_steag_raman_arhiva_si_calea_e_bootstrap()
    print(f"OK: {len(PASSED)} verificări")
