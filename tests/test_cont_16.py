import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 16 — A8, pasul 3: lumânările barei și reacțiile la știri în firele lor; etapele barei măsurate.

Pe stație (10.12, după pasul 2, ferestrele 14:30–14:40 UTC): stopurile se verifică la ~2 s (max 2,6–4,4 s), dar bara
(`on_bar`) ține bucla 12–21 s o dată pe oră (13:00 UTC: 21,3 s, decizia la 13,1 s după începutul barei), iar reacțiile la
știri (`news.update_reactions`) 1,6–6,5 s. Prima parte a barei e descărcarea lumânărilor (~178 de piețe, prin rețea).
Pe codul vechi testul pică: descărcarea rulează în `on_bar`, în firul buclei, deci nicio verificare a stopurilor nu
are loc cât durează. Pe codul nou descărcarea rulează în firul ei, bucla verifică stopurile între timp, iar `on_bar`
pornește când lumânările sunt gata, fără să le descarce a doua oară. Rulează: python tests/test_cont_16.py"""
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_cont16_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
DURATA_LUMANARI_S = 3.0
DURATA_REACTII_S = 2.0


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _engine(nume):
    from pariuai.engine import Engine
    from pariuai.exchange import SyntheticExchange
    ex = SyntheticExchange(n_crypto=5, n_stocks=1, bars=900, seed=16)
    ex.cursor = 820
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, f"{nume}.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name(f"sim_{nume}.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name(f"stare_{nume}.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name(f"lab_{nume}.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    ex.advance(1)
    return eng, ex


def _bucla_izolata(eng, fir_bucla):
    """Bucla reală (`Engine.run`) fără bootstrap / antrenare / rutina zilnică / studiu; știrile oprite."""
    eng.bootstrap = lambda: fir_bucla.setdefault("fir", threading.current_thread())
    eng.news.collect = lambda backfill=False: 0
    eng.check_important_news = lambda: None
    eng.universe.update_all = lambda *a, **k: None
    eng._neuronal = lambda: None
    eng._companie = lambda: None
    eng._daily_busy = True
    eng.brain.last_train = time.time()
    eng.brain.struggling = False
    eng.last_bar_ts = None            # bucla e în urmă: prima trecere pornește bara


def test_bara_nu_tine_stopurile():
    config.save({"capital_simulare": 10000.0, "pornit": True, "mod": "simulare", "notificari": False})
    eng, ex = _engine("bucla")
    fir_bucla = {}
    _bucla_izolata(eng, fir_bucla)
    ticks, descarcari, bare, reactii = [], [], [], []
    orig_tick, orig_upd, orig_bar = eng.tick, eng.update_candles, eng.on_bar

    def tick():
        ticks.append(time.monotonic())
        return orig_tick()

    def update_candles():
        t0 = time.monotonic()
        eng._force_decide.set()       # o știre cere decizia cât timp se descarcă: nu se pornește a doua descărcare
        time.sleep(DURATA_LUMANARI_S)
        orig_upd()
        descarcari.append((threading.current_thread(), t0, time.monotonic()))

    def on_bar():
        n0 = len(descarcari)
        bare.append([threading.current_thread(), time.monotonic(), None, n0])
        try:
            return orig_bar()
        finally:
            bare[-1][2] = time.monotonic()
            bare[-1].append(len(descarcari) - n0)

    def update_reactions(*a, **k):
        reactii.append(threading.current_thread())
        time.sleep(DURATA_REACTII_S)
        return 0

    eng.tick, eng.update_candles, eng.on_bar = tick, update_candles, on_bar
    eng.news.update_reactions = update_reactions
    # [CONT] r30: fereastra de 10 minute a cronometrului e pe ceasul real; dacă testul trecea peste o limită (ex. 02:50:00),
    # `scrie()` golea `_probe` și verificarea de mai jos pica (respingerea lui 574156aec493, 12.12 02:50:01). Fereastră fixă aici.
    from pariuai import contabilitate_performanta as _cpf
    _fer_orig = _cpf.Cronometru._fereastra
    _cpf.Cronometru._fereastra = lambda self, acum_s: 0
    th = threading.Thread(target=eng.run, daemon=True)
    th.start()
    t_stop = time.monotonic() + 30.0
    while time.monotonic() < t_stop and not (bare and bare[-1][2] is not None):
        time.sleep(0.1)
    time.sleep(4.5)                   # încă două treceri după bară
    eng._stop.set()
    th.join(timeout=30)
    _cpf.Cronometru._fereastra = _fer_orig
    assert not th.is_alive(), "bucla nu s-a oprit"
    fb = fir_bucla["fir"]
    fir_d, d0, d1 = descarcari[0]
    assert fir_d is not fb, "lumânările barei se descarcă în firul buclei: stopurile așteaptă după bară"
    assert len(descarcari) == 1, f"o singură descărcare (și cu decizia cerută între timp), nu {len(descarcari)}"
    assert len(bare) == 1 and bare[0][0] is fb, "bara (decizia, tranzacționarea) rămâne în firul buclei, o dată"
    assert bare[0][4] == 0, "`on_bar` a descărcat lumânările a doua oară"
    assert bare[0][1] >= d1 - 0.01, "bara a pornit înainte de sfârșitul descărcării"
    assert bare[0][1] - d1 < 0.6, f"bara a pornit la {bare[0][1] - d1:.2f} s după descărcare (decizia nu trebuie să întârzie)"
    assert eng.last_bar_ts is not None and eng.decisions is not None and len(eng.decisions) >= 3
    assert not eng._force_decide.is_set(), "decizia cerută de știre trebuia făcută de bara de după descărcare"
    in_timpul = [t for t in ticks if d0 < t < d1]
    assert len(in_timpul) >= 1, f"nicio verificare a stopurilor în cele {DURATA_LUMANARI_S:.0f} s ale descărcării"
    inter = [b - a for a, b in zip(ticks, ticks[1:])]
    durata_bara = bare[0][2] - bare[0][1]
    # intervalul maxim: 2 s de așteptare + bara fără descărcare (vechi: + încă 3 s de descărcare)
    assert max(inter) < 2.0 + durata_bara + DURATA_LUMANARI_S - 0.5, ([round(x, 2) for x in inter], durata_bara)
    assert len(reactii) == 1 and reactii[0] is not fb, "reacțiile la știri rulează în firul buclei"
    c = eng._cronometru
    for pas in ("lumanari", "trasaturi", "voci", "laborator", "bara", "reactii"):
        assert c._probe.get(pas), (pas, sorted(c._probe))
    assert max(c._probe["lumanari"]) >= (DURATA_LUMANARI_S - 0.1) * 1000
    assert max(c._probe["reactii"]) >= (DURATA_REACTII_S - 0.1) * 1000
    assert max(c._probe["bara"]) < DURATA_LUMANARI_S * 1000 + durata_bara * 1000 - 500, "bara include descărcarea"
    ok(f"bucla reală: descărcarea de {DURATA_LUMANARI_S:.0f} s în alt fir, {len(in_timpul)} verificări ale stopurilor "
       f"în timpul ei (vechi: 0); bara în firul buclei după descărcare, fără a doua descărcare ({durata_bara:.1f} s); "
       f"pornită la {1000 * (bare[0][1] - d1):.0f} ms după descărcare; decizia cerută de știre făcută de aceeași bară; reacțiile ({DURATA_REACTII_S:.0f} s) în alt fir; "
       f"intervalul maxim dintre tick-uri {max(inter):.2f} s (vechi: 7,4 s, 0 verificări în descărcare)")
    ok("etape măsurate în `performanta`: lumânări (în firul lor), trăsături, voci, laborator, bara fără descărcare, "
       f"reacții (în firul lor): {', '.join(f'{p} {max(c._probe[p]) / 1000:.2f} s' for p in ('lumanari', 'trasaturi', 'voci', 'laborator', 'bara', 'reactii'))}")


def test_on_bar_direct_neschimbat():
    eng, ex = _engine("direct")
    apeluri = []
    orig = eng.update_candles

    def upd():
        apeluri.append(1)
        return orig()
    eng.update_candles = upd
    eng.on_bar()
    assert len(apeluri) == 1, "apelată direct (teste, alte căi), bara descarcă lumânările ca înainte"
    ex.advance(1)
    eng._lumanari_descarcate = True
    eng.update_candles = orig
    orig()                       # descărcate de „fir”
    eng.update_candles = upd
    eng.on_bar()
    assert len(apeluri) == 1 and eng._lumanari_descarcate is False, "semnalul se consumă o singură dată"
    eng.on_bar()
    assert len(apeluri) == 2
    ok("`on_bar` apelat direct descarcă lumânările ca înainte; semnalul „descărcate” e folosit o singură dată")


def test_descarcare_esuata():
    eng, ex = _engine("esec")
    fir_bucla = {}
    _bucla_izolata(eng, fir_bucla)
    bare = []

    def upd():
        raise RuntimeError("krakenfutures GET .../charts 503 Service Unavailable")
    eng.update_candles = upd
    eng.on_bar = lambda: bare.append(1)
    eng.news.update_reactions = lambda *a, **k: 0
    th = threading.Thread(target=eng.run, daemon=True)
    th.start()
    time.sleep(3.0)
    eng._stop.set()
    th.join(timeout=15)
    assert not th.is_alive()
    msg = [m["msg"] for m in eng.messages]
    assert any(m.startswith("Eroare temporară (lumânări):") and "503" in m for m in msg), msg[:5]
    assert bare == [], "fără lumânări, bara nu pornește (reîncercarea vine peste 30 s, ca înainte)"
    assert eng._fir_lumanari.stare()["erori"] == 1 and eng._fir_lumanari.porniri == 1
    ok("descărcarea eșuată: mesaj „Eroare temporară (lumânări)”, fără bară, o singură încercare în 30 s; bucla merge")


def test_c12_etapele_barei():
    from pariuai import contabilitate_performanta as cp
    st = Store(os.path.join(TMP, "c12.db"))

    class Ceas:
        t = 1796904000.0

        def __call__(self):
            return self.t

    ceas = Ceas()
    c = cp.Cronometru(st, ceas=ceas)
    c.tick_terminat(True, 3, 5.0)
    for i in range(50):
        ceas.t += 2.0
        c.tick_terminat(True, 3, 5.0)
    c.inregistreaza("lumanari", 7_800.0, in_bucla=False)
    for pas, ms in (("trasaturi", 2_100.0), ("voci", 2_900.0), ("laborator", 6_400.0), ("bara", 13_500.0)):
        c.inregistreaza(pas, ms)
    c.scrie(fortat=True)
    _, exc, _, cifra, _ = cp.control_c12(st, int(ceas.t * 1000) + 1)
    assert exc == 0, cifra
    for pas, s in (("lumanari", 7.8), ("trasaturi", 2.1), ("voci", 2.9), ("laborator", 6.4), ("bara", 13.5)):
        assert abs(cifra[f"{pas}_p50_s"] - s) <= 0.1 * s + 0.05, (pas, cifra)   # histograma unită: ±9%
    for pas in ("lumanari", "trasaturi", "voci", "laborator"):
        assert pas in cp.DESCRIERE_PASI
    ok("C12 arată etapele barei (lumânări 7,8 s, trăsături 2,1 s, voci 2,9 s, laborator 6,4 s); descrise în cronometru")


if __name__ == "__main__":
    print("[CONT] 16 — A8, pasul 3: bara nu mai ține stopurile cât se descarcă lumânările; etapele barei măsurate")
    try:
        test_bara_nu_tine_stopurile()
        test_on_bar_direct_neschimbat()
        test_descarcare_esuata()
        test_c12_etapele_barei()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"OK — {len(PASSED)} verificări")
