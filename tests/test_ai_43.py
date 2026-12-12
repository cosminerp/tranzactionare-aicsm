import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 43 — S4 partea 4 (mandatul 06 §2–3, rularea 46): fereastra rețelei păstrată pe disc peste reporniri.
Pe stație aplicația a repornit de 7 ori în 3,5 ore (11.12, 14:38–18:09 UTC), iar pasul orar rulează imediat după pornire,
cu memoria goală: citirea incrementală din partea 2 nu apuca niciodată pasul orar (citire 13,8 s + filtru 5,0 s la mediană).
Verificări:
- după o „repornire” (memoria golită), fereastra se ia de pe disc, trece prin suma de control și se citesc din bază numai
  ultimele ore; `_pret` și `tranzactionabile` dau EXACT aceleași matrice ca citirea completă;
- o completare de istoric făcută cât aplicația era oprită (în afara marjei) e prinsă → citire completă, rezultat identic;
- copia cu alt format, stricată sau mai veche de 6 h de la ultima citire completă → citire completă, fără eroare;
- fără DOSAR_TEST, o bază temporară nu scrie nimic pe disc (testele nu ating stația);
- pasul rețelei: aceeași cifră cu repornire + disc și cu citirea completă; profilul notează sursa ferestrei, iar raportul
  arată pașii unul câte unul."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import neuronal, neuronal_backend as nb  # noqa: E402

H = 3_600_000


def _baza(d: Path, S=15, T=24 * 26, seed=3):
    rng = np.random.default_rng(seed)
    T0 = 1_796_000_000_000 // H * H
    mid = 100 * np.exp(np.cumsum(rng.normal(0, 0.006, (T, S)), axis=0))
    db = d / "m.db"
    con = sqlite3.connect(db)
    try:
        con.execute("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
        con.execute("CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts))")
        con.commit()
    finally:
        con.close()
    return db, T0, mid


def _adauga(db, T0, mid, i0, i1):
    con = sqlite3.connect(db)
    try:
        S = mid.shape[1]
        con.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)",
                        [(f"S{j}/USD:USD", T0 + i * H, mid[i, j], mid[i, j], mid[i, j], mid[i, j], 4000.0 + j)
                         for i in range(i0, i1) for j in range(S)])
        con.executemany("INSERT OR IGNORE INTO spread_istoric VALUES (?,?,?,?,?)",
                        [(f"S{j}/USD:USD", T0 + i * H, mid[i, j] * 0.999, mid[i, j] * 1.001, 0.002)
                         for i in range(i0, i1) for j in range(S)])
        con.commit()
    finally:
        con.close()


def _reporneste():
    """Ce face o repornire a aplicației: memoria procesului (fereastra și statisticile) se golește."""
    with nb._cache_lacat:
        nb._cache.clear()
    nb._cache_stat.clear()


def _complet(fn):
    """Același apel fără memorie și fără disc (citirea completă de referință)."""
    with nb._cache_lacat:
        salvat = dict(nb._cache)
        nb._cache.clear()
    dosar, nb.DOSAR_TEST = nb.DOSAR_TEST, None
    st = {k: dict(v) for k, v in nb._cache_stat.items()}
    try:
        return fn()
    finally:
        nb.DOSAR_TEST = dosar
        with nb._cache_lacat:
            nb._cache.clear()
            nb._cache.update(salvat)
        nb._cache_stat.clear()
        nb._cache_stat.update(st)


def _la_fel(a, b):
    pd.testing.assert_frame_equal(a[0], b[0], check_exact=True)
    pd.testing.assert_frame_equal(a[1], b[1], check_exact=True)


def test_dupa_repornire_din_disc_identic():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        d = Path(t)
        db, T0, mid = _baza(d)
        k0 = 24 * 22
        _adauga(db, T0, mid, 0, k0)
        nb.DOSAR_TEST = d / "cache"
        try:
            _reporneste()
            a = neuronal._pret(db, T0 + (k0 - 1) * H)                 # prima pornire: citire completă, scrisă pe disc
            st = nb.stare_cache()["candles"]
            assert st["complete"] == 1 and st["disc_scrieri"] == 1, st
            fisiere = sorted(p.name for p in (d / "cache").glob("*.npz"))
            assert len(fisiere) == 1 and fisiere[0].startswith("fereastra_candles_"), fisiere
            citite, surse = [], []
            for k in range(k0, k0 + 4):                               # o repornire înaintea FIECĂRUI pas
                _adauga(db, T0, mid, k, k + 1)
                acum = T0 + k * H
                _reporneste()
                a = neuronal._pret(db, acum)
                st = nb.stare_cache()["candles"]
                citite.append(st["ultima"]["randuri_citite"])
                surse.append((st["ultima"]["mod"], st["ultima"]["din_disc"]))
                b = _complet(lambda: neuronal._pret(db, acum))
                _la_fel(a, b)
                X, y, ts, sym = neuronal.trasaturi(*a)
                f1 = neuronal.tranzactionabile(db, a[0], a[1], ts, sym)
                f2 = _complet(lambda: neuronal.tranzactionabile(db, a[0], a[1], ts, sym))
                assert np.array_equal(f1, f2)
            fer = 15 * k0
            assert all(s == ("incremental", True) for s in surse), surse
            assert max(citite) < fer / 5, (citite, fer)
            sp = nb.stare_cache()["spread_istoric"]
            assert sp["ultima"]["din_disc"] and sp["ultima"]["mod"] == "incremental", sp
            # o bază temporară, fără DOSAR_TEST: nimic pe disc (testele nu scriu în D:\AITrading_lucru)
            nb.DOSAR_TEST = None
            assert nb.dosar_fereastra(db) is None
        finally:
            nb.DOSAR_TEST = None
            _reporneste()
    print(f"  ✔ după 4 reporniri: fereastra luată de pe disc ({surse[0]}), identică cu citirea completă (ora + filtrul); "
          f"rânduri citite pe pas {citite} față de {fer} la citirea completă")


def test_schimbari_cat_era_oprita_si_copii_rele():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        d = Path(t)
        db, T0, mid = _baza(d)
        k0 = 24 * 22
        _adauga(db, T0, mid, 0, k0)
        nb.DOSAR_TEST = d / "cache"
        try:
            _reporneste()
            neuronal._pret(db, T0 + (k0 - 1) * H)
            # (1) completare de istoric cât aplicația era oprită (piață nouă, 10 zile în urmă, în afara marjei de 48 h)
            acum = T0 + k0 * H
            _adauga(db, T0, mid, k0, k0 + 1)
            con = sqlite3.connect(db)
            con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                            [("NOU/USD:USD", acum - (240 - i) * H, 50.0 + i, 50.0, 50.0, 50.0 + i, 9000.0) for i in range(100)])
            con.commit(); con.close()
            _reporneste()
            a = neuronal._pret(db, acum)
            st = nb.stare_cache()["candles"]
            assert st["din_disc"] == 1 and st["neconcordante"] == 1 and st["ultima"]["mod"] == "complet", st
            _la_fel(a, _complet(lambda: neuronal._pret(db, acum)))
            # (2) copia stricată → citire completă, fără excepție
            f = next((d / "cache").glob("fereastra_candles_*.npz"))
            f.write_bytes(b"nu e un npz")
            _reporneste()
            a = neuronal._pret(db, acum)
            st = nb.stare_cache()["candles"]
            assert st["ultima"]["mod"] == "complet" and st["disc_erori"] >= 1 and not st["ultima"]["din_disc"], st
            _la_fel(a, _complet(lambda: neuronal._pret(db, acum)))
            # (3) alt format → respinsă
            z = dict(np.load(f, allow_pickle=False))
            meta = json.loads(str(z["meta"])); meta["format"] = "alt"; z["meta"] = np.array(json.dumps(meta))
            with open(f, "wb") as fh:
                np.savez(fh, **z)
            _reporneste()
            neuronal._pret(db, acum)
            st = nb.stare_cache()["candles"]
            assert st["ultima"]["mod"] == "complet" and st.get("disc_respins"), st
            # (4) ultima citire completă de acum 7 h (pe disc) → citire completă forțată, ca în memorie
            z = dict(np.load(f, allow_pickle=False))
            meta = json.loads(str(z["meta"])); meta["la_complet"] -= 7 * 3600; z["meta"] = np.array(json.dumps(meta))
            with open(f, "wb") as fh:
                np.savez(fh, **z)
            _reporneste()
            neuronal._pret(db, acum, )
            st = nb.stare_cache()["candles"]
            assert st["din_disc"] == 1 and st["ultima"]["mod"] == "complet", st
        finally:
            nb.DOSAR_TEST = None
            _reporneste()
    print("  ✔ completarea făcută cât aplicația era oprită e prinsă (citire completă, identică); copia stricată / alt format / "
          "mai veche de 6 h → citire completă, fără eroare")


def test_pasul_retelei_dupa_reporniri():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        d = Path(t)
        db, T0, mid = _baza(d, S=25)
        _adauga(db, T0, mid, 0, 24 * 26)
        last = T0 + (24 * 26 - 1) * H
        rez = {}
        try:
            for mod in ("disc", "complet"):
                (d / "neuronal.pkl").unlink(missing_ok=True)
                nb.DOSAR_TEST = (d / "cache") if mod == "disc" else None
                for f in (d / "cache").glob("*.npz") if (d / "cache").exists() else []:
                    f.unlink()
                out = []
                for k in (2, 1, 0):
                    _reporneste()                                     # pasul orar vine mereu după o repornire
                    nb._ales["ora"] = {"backend": "numpy", "la": 4e18, "probe": [], "scris": 1}
                    out.append(neuronal.pas(db, d, acum_ms=last - k * H, zile_validare=5))
                rez[mod] = out
            for a, b in zip(rez["disc"], rez["complet"]):
                assert a["ic_validare"] == b["ic_validare"] and a["neuroni"] == b["neuroni"] and a["randuri"] == b["randuri"], (a, b)
            r = nb.raport(db)
            pasi = r["retele"]["ora"]["pasi_detaliu"]
            assert len(pasi) == 3 and all("citire_ms" in p and "fereastra" in p for p in pasi), pasi
            con = sqlite3.connect(db)
            try:
                rows = con.execute("SELECT ts, etape FROM neuronal_profil WHERE retea = 'ora' ORDER BY ts").fetchall()
            finally:
                con.close()
            assert len(rows) == 3
            fer = [json.loads(e)["fereastra_pas"] for _, e in rows]
            assert all(set(f) == {"candles", "spread_istoric"} for f in fer), fer
            assert "antrenare_pe_backend" in r["retele"]["ora"] and "fereastra" in r
        finally:
            nb.DOSAR_TEST = None
            nb._ales.clear()
            _reporneste()
    print(f"  ✔ pasul rețelei: aceeași cifră cu repornire + disc și cu citirea completă (IC {rez['disc'][-1]['ic_validare']:+.6f}, "
          f"3 pași); profilul notează sursa ferestrei, raportul arată pașii unul câte unul")


if __name__ == "__main__":
    teste = [test_dupa_repornire_din_disc_identic, test_schimbari_cat_era_oprita_si_copii_rele, test_pasul_retelei_dupa_reporniri]
    for t in teste:
        t()
    print(f"test_ai_43: OK ({len(teste)} verificări)")
