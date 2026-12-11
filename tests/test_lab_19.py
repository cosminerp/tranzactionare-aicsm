import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 19 — cotațiile Kraken orare (`spread_istoric`), din care se scriu etichetele M3, ale companiei, ale rețelei de
levier și examenul 2: numai ore încheiate și o descărcare în fiecare oră.

Pe codul vechi pică: descărcarea salva și ora în curs (cu cotația din minutul cererii, pentru totdeauna) și se încerca
o dată la 6 ore, deci cotația cea mai nouă rămânea cu până la 6–10 ore în urmă."""
import ast
import inspect
import sqlite3
import tempfile
import threading
import time
from pathlib import Path

sys = _sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

H = 3600
HMS = H * 1000


def _sursa(modul, *cale):
    """Sursa unei clase / metode / funcții citită din fișierul de ACUM (ast), nu cu `inspect.getsource`, care ia
    numerele de linie de la import: un fișier înlocuit în timpul testelor (încărcarea altei sarcini) muta textul extras
    și testul pica fără motiv (rularea 28 [LAB], 19:20:49 UTC)."""
    txt = Path(modul.__file__).read_text(encoding="utf-8")
    noduri, gasit = ast.parse(txt).body, None
    for nume in cale:
        gasit = next((n for n in noduri if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name == nume), None)
        if gasit is None:
            return ""
        noduri = gasit.body
    return ast.get_source_segment(txt, gasit) or ""


def ok(m):
    print("OK", m)


class _Ex:
    """Kraken analytics „spreads”: dă și ora în curs (ultimul rând), ca serverul real."""

    def __init__(self, acum_s):
        x = int(acum_s // H) * H
        self.cereri = []
        self.rows = [((x - 2 * H) * 1000, 99.0, 101.0, 0.02), ((x - H) * 1000, 100.0, 102.0, 0.0198),
                     (x * 1000, 90.0, 92.0, 0.0220)]

    def spread_history(self, market_id, since_s, interval=3600, max_pagini=5):
        self.cereri.append((market_id, since_s))
        return [r for r in self.rows if r[0] // 1000 >= since_s]


def _motor_fals(st, ex):
    class _E:
        pass
    e = _E()
    e.store, e.ex, e.fast_test, e.state, e._spread_ist_busy = st, ex, True, {}, False
    e.markets = [{"symbol": "ETH/USD:USD", "id": "PF_ETHUSD"}]
    e._stop = threading.Event()
    e._save_state = lambda: None
    e.mesaje = []
    e.say = lambda m, *a, **k: (e.mesaje.append(m), st.log(m))
    e._evalueaza_profil_spread = lambda: None
    return e


def test_ora_in_curs_nu_se_salveaza():
    from pariuai.engine import Engine
    from pariuai.store import Store
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        st = Store(Path(d) / "m.db")
        acum = time.time()
        ex = _Ex(acum)
        e = _motor_fals(st, ex)
        Engine._spread_istoric(e, True)
        ore = [r[0] for r in st.query("SELECT ts FROM spread_istoric ORDER BY ts")]
        x = int(acum // H) * H * 1000
        assert x not in ore, ("ora în curs s-a salvat cu cotația din minutul cererii (bid 90 / ask 92) și ar rămâne "
                              "așa pentru totdeauna (INSERT OR IGNORE)")
        assert ore == [x - 2 * HMS, x - HMS], ore
        assert any("numai ore încheiate" in m for m in e.mesaje), e.mesaje
        # la ora următoare, ora care era în curs se ia completă (cererea pornește de la ea)
        ex2 = _Ex(acum + H)
        ex2.rows[1] = (x, 95.0, 96.0, 0.0105)
        e.ex = ex2
        real = time.time
        time.time = lambda: acum + H      # o oră mai târziu (motorul citește ceasul cu time.time)
        try:
            Engine._spread_istoric(e, True)
        finally:
            time.time = real
        r = st.query("SELECT bid, ask FROM spread_istoric WHERE ts = ?", (x,))
        assert r == [(95.0, 96.0)], r
        st.conn.close()
    ok("ora în curs nu se mai salvează; la ora următoare intră cu cotația de la sfârșitul ei")


def _simuleaza(regula, ore=48, reporniri_min=(17, 41)):
    """Minut cu minut, cu reporniri (supraveghetorul repornește aplicația la cod nou): ziua → (descărcări pe oră,
    întârzierea maximă a celei mai noi ore încheiate, în ore)."""
    t0 = 1_796_860_800  # 10.12 00:00 UTC
    ultima_incercare, ultima_desc = 0.0, t0 - 7 * H
    salvat_pana = t0 - 8 * H            # ultima oră încheiată salvată (început de oră)
    desc_pe_ora, intarzieri = {}, []
    for m in range(ore * 60):
        acum = t0 + m * 60
        if m % 60 in reporniri_min:
            ultima_incercare = 0.0          # `_spread_ist_incercare` pornește de la 0 la fiecare repornire
        inc, desc = regula(acum, ultima_incercare, ultima_desc)
        if inc:
            ultima_incercare = acum
            if desc:
                ultima_desc = acum
                salvat_pana = int(acum // H) * H - H
                desc_pe_ora[int(acum // H)] = desc_pe_ora.get(int(acum // H), 0) + 1
        intarzieri.append((acum - (salvat_pana + H)) / H)
    return desc_pe_ora, max(intarzieri[120:])


def _regula_veche(acum, ultima_incercare, ultima_desc):
    inc = acum - ultima_incercare > 6 * H
    return inc, inc and acum - ultima_desc > 6 * H


def test_o_descarcare_pe_ora():
    from pariuai import validare_cotatii as vc
    assert vc.planifica(10 * H + 60, 0, 0) == (False, False), "în primele 2 minute ora tocmai încheiată nu e sigură"
    assert vc.planifica(10 * H + 150, 0, 9 * H + 200) == (True, True)
    assert vc.planifica(10 * H + 900, 0, 10 * H + 150) == (True, False), "repornire în aceeași oră: fără descărcare"
    assert vc.planifica(10 * H + 900, 10 * H + 150, 10 * H + 150) == (False, False)
    nou, max_nou = _simuleaza(vc.planifica)
    vechi, max_vechi = _simuleaza(_regula_veche)
    assert set(nou.values()) == {1} and len(nou) == 48, nou
    assert max_nou <= 1.0 + 3 / 60, max_nou
    assert max_vechi >= 6.0, max_vechi
    ok(f"o descărcare în fiecare oră (48/48, cu reporniri); cea mai nouă oră încheiată e în urmă cu cel mult "
       f"{max_nou:.2f} h (regula veche: {max_vechi:.2f} h, {sum(vechi.values())} descărcări în 48 h)")


def test_raport_ore_incomplete():
    from pariuai import validare_cotatii as vc
    from pariuai.store import Store
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        st = Store(Path(d) / "m.db")
        st.execute("CREATE TABLE IF NOT EXISTS spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, "
                   "PRIMARY KEY (symbol, ts))")
        st.execute("CREATE TABLE IF NOT EXISTS lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, "
                   "fund_pb REAL, brut_pb REAL, net_long_pb REAL, net_short_pb REAL, PRIMARY KEY (ts, symbol, h))")
        t0 = 1_796_860_800
        for k in range(30):
            st.execute("INSERT INTO spread_istoric VALUES ('ETH', ?, 1, 1.01, 0.01)", ((t0 + k * H) * 1000,))
        for k in range(20):
            st.execute("INSERT INTO lab_scenarii VALUES (?, 'ETH', 6, 0, 0, 0, 0, 0, 0)", ((t0 + k * H) * 1000,))
        # descărcarea veche de la 07:19 a salvat ora 07:00 în curs; cea nouă de la 12:02 (numai ore încheiate) nu
        st.execute("INSERT INTO log VALUES (?, 'info', 'Istoricul de spread Kraken (P0.3): 1170 cotații noi, 195 piețe la zi, 0 fără istoric.')",
                   (t0 + 7 * H + 19 * 60,))
        st.execute("INSERT INTO log VALUES (?, 'info', 'Istoricul de spread Kraken (P0.3, numai ore încheiate): 195 cotații noi, 195 piețe la zi, 0 fără istoric.')",
                   (t0 + 12 * H + 120,))
        assert vc.ore_incomplete(st) == [(t0 + 7 * H) * 1000]
        r = vc.raport(st, (t0 + 31 * H) * 1000)
        # h 6: bara 07:00 (intrarea) și bara 01:00 (ieșirea la 07:00) folosesc ora incompletă
        assert r["m3"]["h6"]["cu_ora_incompleta"] == 2 and r["m3"]["h6"]["scenarii"] == 20, r
        assert r["ore_incomplete"] == 1 and r["cotatii_in_urma_ore"] == 1.0, r
        assert len(r["ultimele_descarcari"]) == 2
        st.conn.close()
    from pariuai import laborator
    src = _sursa(laborator, "Laborator", "step") + _sursa(laborator, "Laborator", "validare_raport")
    assert "validare_cotatii.raport(self.store)" in src and '"cotatii": self._cot' in src
    from pariuai import engine
    assert "validare_cotatii.planifica(" in inspect.getsource(engine)
    ok("raportul: orele salvate incomplet (din jurnalul descărcărilor vechi) și scenariile M3 care le folosesc; "
       "laboratorul îl pune în laborator.validare.cotatii")


if __name__ == "__main__":
    test_ora_in_curs_nu_se_salveaza()
    test_o_descarcare_pe_ora()
    test_raport_ore_incomplete()
    print("TOATE TRECUTE")
