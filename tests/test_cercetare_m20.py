"""Mandatul 20 §5–§6: cercetarea automată (piață / reziduu / combinat, 6 h și 24 h, martori, surse pe rând, voci, înghețare)."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import cercetare_m20 as c  # noqa: E402

OK = []


def check(nume, cond, info=""):
    OK.append(bool(cond))
    print(("OK  " if cond else "EȘEC") + f" {nume} {info}")


def date_sintetice(folder: Path, n=3200, seed=3, gaura=None):
    rng = np.random.default_rng(seed)
    t0 = 1767225600
    btc = np.zeros(n)
    btc[0] = 0
    eps = rng.normal(0, .004, n)
    btc = np.cumsum(eps)
    syms = ["PF_XBTUSD", "PF_ETHUSD", "PF_SOLUSD", "PF_XRPUSD", "PF_DOGEUSD", "PF_ADAUSD"]
    for j, s in enumerate(syms):
        if s == "PF_XBTUSD":
            z = btc
        else:
            # reziduu cu revenire predictibilă: abaterea de 24 h față de BTC se corectează în orele următoare
            e = np.zeros(n)
            u = rng.normal(0, .008, n)
            for i in range(1, n):
                e[i] = 0.9 * e[i - 1] + u[i]
            z = 1.2 * btc + e
        px = 100 * (j + 1) * np.exp(z)
        ts = t0 + np.arange(n) * 3600
        keep = np.ones(n, bool)
        if gaura is not None and s == "PF_SOLUSD":
            keep[gaura[0]:gaura[1]] = False
        pd.DataFrame({"bar_open_epoch_s": ts[keep], "close": px[keep]}).to_csv(folder / f"{s}_mark_1h.csv", index=False)
        tr = px * (1 + rng.normal(0, 2e-4, n))
        pd.DataFrame({"bar_open_epoch_s": ts[keep], "open": tr[keep], "high": tr[keep], "low": tr[keep], "close": tr[keep],
                      "volume": rng.integers(10, 1000, n)[keep]}).to_csv(folder / f"{s}_trade_1h.csv", index=False)
        pd.DataFrame({"epoch_s": ts, "funding_rate": 0.0, "relative_funding_rate": rng.normal(1e-5, 5e-6, n)}).to_csv(
            folder / f"{s}_funding.csv", index=False)


with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    kr, rez = td / "kraken", td / "rez"
    kr.mkdir()
    date_sintetice(kr)
    D = c.incarca(kr)
    check("încărcare: 6 contracte, grilă orară, finanțare și trade", D and D["P"].shape[1] == 6 and "F" in D and "T" in D)

    # fără informație din viitor: trăsăturile la t nu se schimbă când tăiem datele după t
    X = c.trasaturi(D)
    cut = D["P"].index[2000]
    D2 = {k: (v.loc[:cut] if isinstance(v, pd.DataFrame) else v) for k, v in D.items()}
    X2 = c.trasaturi(D2)
    a = X[X["t"] <= cut].sort_values(["t", "sym"]).reset_index(drop=True)
    b = X2.sort_values(["t", "sym"]).reset_index(drop=True)
    cols = [x for x in a.columns if x not in ("t", "sym")]
    check("trăsături identice după tăierea viitorului", np.allclose(a[cols].to_numpy(float), b[cols].to_numpy(float), equal_nan=True))

    # traseele cu bare lipsă sunt respinse, nu completate
    kr2 = td / "kraken_gaura"
    kr2.mkdir()
    date_sintetice(kr2, gaura=(1500, 1503))
    Dg = c.incarca(kr2)
    Yg = c.etichete(Dg, c.trasaturi(Dg), 6)
    tg = Dg["P"].index[1500]
    bad = Yg[(Yg["sym"] == "PF_SOLUSD") & (Yg["t"] >= tg - pd.Timedelta(hours=6)) & (Yg["t"] <= tg + pd.Timedelta(hours=2))]
    check("niciun traseu peste golul de 3 ore", len(bad) == 0, f"({len(bad)})")

    o = c.ruleaza(kr, rez, acum="2026-05-12 00:00")
    p6, p24 = o["piata"]["6"], o["piata"]["24"]
    check("ambele orizonturi rulate separat", p6.get("orizont_h") == 6 and p24.get("orizont_h") == 24)
    check("sursele adăugate pe rând (3 pași)", [x["adaugat"] for x in p6["surse_pe_rand"]] == ["pret_vol", "finantare", "mark_trade"])
    check("versiunea fără fiecare sursă", set(p6["contributia_fiecarei_surse_pb"]) == {"pret_vol", "finantare", "mark_trade"})
    B = p6["complet"]["B_mereu"]
    check("reziduul plantat e găsit de B (net pozitiv după cost)", B["net_mediu_pb"] > 0, f"({B['net_mediu_pb']} pb)")
    check("B nu tranzacționează BTC (nu există reziduu)", "PF_XBTUSD" not in B["pe_simbol_pb"])
    check("martorii pe aceleași decizii (inclusiv selecția condiționată)", set(B["fata_de_martori"]) >= {"numerar", "long", "short", "directie_comuna",
          "cos_expunere_neta", "selectie_moment", "selectie_grup_risc", "sincronizare", "risc_comparabil"})
    check("LONG/SHORT marcați descriptivi", B["fata_de_martori"]["short"]["descriptiv"] and not B["fata_de_martori"]["selectie_grup_risc"]["descriptiv"])
    check("abținerea există în forma economică", p6["complet"]["total_logit_economic"]["abtineri"] > 0)
    check("C_economic redenumit total_logit_economic, aliasul marcat", "C_economic" not in p6["complet"] and "C_economic" in o["alias"])
    check("C_beta_reziduu există ca strategie separată", "C_beta_reziduu" in p6["complet"])
    check("eticheta reluării: exploratoriu", "exploratoriu" in p6["eticheta"])
    check("stări pe configurație, cu etichete", len(o["stari"]) == 2 * len(c.STRATEGII) and all("stare" in v and "etichete" in v for v in o["stari"].values()))
    check("nicio candidată fără registru prospectiv", not any("candidată" in v["stare"] for v in o["stari"].values()))
    sha1 = o["model_inghetat"]["sha_model"]
    o2 = c.ruleaza(kr, rez, acum="2026-05-13 00:00")
    check("modelul rămâne înghețat între rulări", o2["model_inghetat"]["sha_model"] == sha1)
    check("m20_umbra.csv nu mai e completat (reluarea nu e registru prospectiv)", not (rez / "m20_umbra.csv").exists())
    v6 = o2["reluare_dupa_inghetare"]["6"]
    check("reluarea după înghețare etichetată exploratorie", "exploratorie" in v6.get("eticheta", "") and v6["zile"] > 0)
    reg = (rez / "m20_registru.jsonl").read_text(encoding="utf-8").strip().splitlines()
    check("registrul încercărilor: o linie pe rulare", len(reg) == 2)
    j = json.loads((rez / "cercetare_m20.json").read_text(encoding="utf-8"))
    check("rezultatul pentru panou: JSON curat", j["versiune"] == c.VERSIUNE and "explicat_de_piata" in j)

    # studiul vocilor
    db = td / "lab.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, "
                "net_long_pb REAL, net_short_pb REAL)")
    con.execute("CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, rang REAL, retea REAL, trend REAL, "
                "revenire REAL, relatii REAL, stiri REAL, maestri REAL, ml REAL, istoric REAL, exec_latura INTEGER, exec_invatare INTEGER)")
    rng = np.random.default_rng(5)
    t0 = 1767225600000
    rows_s, rows_d = [], []
    for i in range(24 * 120):
        for s in ("A", "B", "C", "D"):
            tr = rng.normal()
            brut = 30 * tr + rng.normal(0, 60)
            ts = t0 + i * 3_600_000
            for h in (6, 24):
                rows_s.append((ts, s, h, 0, 0, 0, brut, brut - 20, -brut - 20))
            st = rng.normal() if rng.random() < .7 else None
            rows_d.append((ts, s, 1.0, rng.normal(), 2 * tr + 1e-3 * rng.normal(), rng.normal(), tr, rng.normal(), rng.normal(), st,
                           rng.normal(), rng.normal(), rng.normal(), 0, 0))
    con.executemany("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", rows_s)
    con.executemany("INSERT INTO lab_scenarii_decizie VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows_d)
    con.commit()
    v = c.studiu_voci(con, 6, test_de_la="2026-03-01")
    con.close()
    check("vocea duplicat primește un singur vot", "duplicat" in str(v["voci_excluse"]) or "identică" in str(v["voci_excluse"].get("rang", "")),
          str(v["voci_excluse"]))
    tr_ = next(x for x in v["fara_fiecare_voce"] if x["voce"] == "trend")
    check("vocea informativă are contribuție pozitivă și trece Holm", tr_["contributie_pb"] > 0 and tr_["trece_holm"], str(tr_))
    zg = [x for x in v["fara_fiecare_voce"] if x["voce"] != "trend" and x["trece_holm"]]
    check("zgomotul nu trece Holm", len(zg) == 0, str([x["voce"] for x in zg]))
    check("ținta netă: fără cost scăzut a doua oară", abs(v["fara_voci_pb"] - (-20)) < 15, f"({v['fara_voci_pb']})")
    check("stiri cu valori lipsă intră (lipsă ≠ zero)", any(x["voce"] == "stiri" for x in v["fara_fiecare_voce"]))

    # rutele panoului: /api/m20 și episoadele celor cinci întrebări
    import shutil
    from pariuai import config, web
    (td / "m20").mkdir()
    shutil.copy(rez / "cercetare_m20.json", td / "m20" / "cercetare_m20.json")
    config.DATA_DIR = td

    class _S:
        path = str(db)

    class Eng:
        store = _S()
        last_bar_ts = None
        s = {"mod": "simulare"}
        state = {}
    app = web.create_app(Eng())
    routes = {x.path: x for x in app.routes if hasattr(x, "path")}
    jr = json.loads(routes["/api/m20"].endpoint().body)
    check("/api/m20: cercetarea, cronologia, modelul înghețat", jr["cercetare"]["versiune"] == c.VERSIUNE and "cronologie" in jr
          and jr["cercetare"]["model_inghetat"]["sha_model"] == sha1, str(list(jr))[:200])
    check("/api/m20 fără episoade (răspuns mic)", "episoade" not in json.dumps(jr["cercetare"]["piata"]))
    for q in ("piata", "ai", "asteptare", "executie", "voce"):
        e = json.loads(routes["/api/m20/episoade"].endpoint(q=q).body)
        good = (len(e.get("episoade") or []) > 0) if q in ("piata", "ai") else ("episoade" in e if q != "voce" else "voci" in e)
        check(f"episoade „{q}”", good, str(e)[:120] if not good else "")
    html = (Path(__file__).resolve().parents[1] / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    check("panoul: laboratorul și economicul separat, cele cinci întrebări, SHA/model/ora",
          all(x in html for x in ('id="m20L"', 'id="m20E"', "Cât a explicat piața?", "Cât a adăugat AI-ul?", "Cât am pierdut așteptând?",
                                  "Cât a costat execuția?", "Ce voce a îmbunătățit ultima versiune?", "SHA efectiv", "ultima oră completă")))

print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
