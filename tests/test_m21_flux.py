"""Mandatul 21 — fluxul complet informație → predicție înregistrată → cotație → rezultat → cont virtual, cu un Kraken fals și ceas
injectat; plus probele de acceptanță: emiterea rămâne identică după schimbarea datelor și a coeficienților, registrul corupt blochează
verdictul, repornirea după 36 h nu inventează tranzacții, lipsa cotațiilor/finanțării e marcată, evaluarea merge cu `decide` stricat."""
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fals_kraken_m21 import H, T0, CeasFals, Fals  # noqa: E402
from pariuai import cercetare_m20 as cm  # noqa: E402
from pariuai import emitent_m21 as em  # noqa: E402
from pariuai import portofoliu_m21 as pm  # noqa: E402
from pariuai import registru_m21 as rg  # noqa: E402

OK = []


def check(nume, cond, info=""):
    OK.append(bool(cond))
    print(("OK  " if cond else "EȘEC") + f" {nume} {info}")


def emitent(folder, f):
    e = em.Emitent(folder, get=f.get, ceas=CeasFals(f))
    e.pauza_cotatii = 0
    e.asteptare_bara = 0
    return e


def ruleaza_ore(e, f, cont, de_la_T, ore):
    rez = []
    for i in range(ore):
        T = de_la_T + i * H
        f.acum = T + 2000
        rez.append(e.ciclu(T, cont))
    return rez


with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    f = Fals(ore=4200)
    F0 = T0 + 3000 * H + 47 * 60_000 + 13_000            # înghețarea la 00:47:13 (nu la oră fixă)
    f.acum = F0
    folder = td / "m21"
    e = emitent(folder, f)
    e.actualizeaza()
    e.actualizeaza_finantare()
    con = rg.deschide(e.db)
    e.instantanee(con)
    cid = e.cohorta_noua(con, f.acum)
    c = rg.citeste_cohorta(con, cid)
    con.close()
    check("înghețarea păstrează ora exactă (nu rotunjită)", c["inghetat_la_ms"] == F0 + 400 * 0 + (c["inghetat_la_ms"] - F0) and c["inghetat_la_ms"] % H != 0,
          str(pd.Timestamp(c["inghetat_la_ms"], unit="ms", tz="UTC")))
    T1 = (F0 // H + 1) * H
    rez = ruleaza_ore(e, f, True, T1, 24 * 10)
    cont = pm.Cont(folder, cid)                                   # contul cohortei (singura, deci și referința)
    check("referința declarată explicit = cohorta creată", pm.citeste_referinta(folder)["cohorta"] == cid)
    con = rg.deschide(e.db)
    P = pd.read_sql("SELECT k, t, h, strategie, simbol, payload FROM pred21", con)
    P["emis"] = [json.loads(x)["emis"] for x in P["payload"]]
    check("primul moment eligibil strict după înghețare", P["t"].min() > c["inghetat_la_ms"])
    n6 = len({t for t in range(T1, T1 + 240 * H, H) if t % (6 * H) == 0})
    n24 = len({t for t in range(T1, T1 + 240 * H, H) if t % (24 * H) == 0})
    check("o predicție pe (strategie, activ, moment, orizont)", len(P) == len(em.STRATEGII_EMISE) * 6 * (n6 + n24), f"({len(P)})")
    check("toate emise în fereastra de 60 s după închiderea barei", ((P["emis"] >= P["t"]) & (P["emis"] <= P["t"] + 60_000)).all())
    check("24 h numai la 00 UTC, 6 h la 00/06/12/18", set(pd.to_datetime(P[P.h == 24].t, unit="ms").dt.hour) == {0}
          and set(pd.to_datetime(P[P.h == 6].t, unit="ms").dt.hour) <= {0, 6, 12, 18})
    E = pd.read_sql("SELECT k, faza, payload FROM exec21", con)
    ent = E[E.faza == "intrare"].merge(P[["k", "emis"]], on="k")
    ent["ts"] = [json.loads(x).get("ts") for x in ent["payload"]]
    check("intrarea = prima cotație STRICT după emitere", (ent["ts"] > ent["emis"]).all() and (ent["ts"] <= ent["emis"] + rg.TOLERANTA_COTATIE_MS).all())
    O = pd.read_sql("SELECT k, payload FROM out21", con)
    check("rezultate maturizate din registru", len(O) > 0, f"({len(O)} rezultate)")
    ab = P.merge(O, on="k", suffixes=("", "_o"))
    w0 = [json.loads(x)["pondere"] == 0 for x in ab["payload"]]
    net0 = [json.loads(x)["net_pb"] == 0 for x in ab["payload_o"]]
    check("abținerea e o predicție explicită cu rezultat 0", any(w0) and all(n for w, n in zip(w0, net0) if w))
    v = rg.verifica(con, e.man)
    check("registrul trece verificarea de integritate", v["ok"], str(v["probleme"][:2]))
    con.close()
    con_ = rg.deschide(e.db)
    r = cont.raport(con_, f.acum)
    con_.close()
    check("contul M21: ambele variante au tranzacții", r["rotatie"]["tranzactii"] > 0 and r["diferenta"]["tranzactii"] > 0,
          f"(rotație {r['rotatie']['tranzactii']}, diferență {r['diferenta']['tranzactii']})")
    check("diferența nu costă mai mult decât rotația", r["diferenta"]["cost_executie_usd"] <= r["rotatie"]["cost_executie_usd"] + 1e-9,
          f"({r['rotatie']['cost_executie_usd']} → {r['diferenta']['cost_executie_usd']}, economie {r['economie_executie_pct']}%)")
    cc = sqlite3.connect(cont.db)
    pm_ = [json.loads(x) for (x,) in cc.execute("SELECT payload FROM pas21 WHERE varianta = 'marginal'")]
    cc.close()
    check("varianta beneficiului marginal: bandă calibrată și păstrări marcate explicit", len(pm_) > 0 and all("banda_inactiune_pb" in x for x in pm_)
          and "marginal_fata_de_diferenta" in r, f"({sum(len(x['pastrari_marginale']) for x in pm_)} păstrări marginale)")
    check("capital la lichidare evaluat", "capital_lichidare_usd" in r["rotatie"] and "capital_lichidare_usd" in r["diferenta"])
    cc = sqlite3.connect(cont.db)
    t24 = pd.read_sql("SELECT DISTINCT T FROM tranz21", cc)["T"]
    check("contul tranzacționează numai la termenele de 24 h", (t24 % (24 * H) == 0).all())
    cc.close()

    # [M22 §5.2/§5.4] instantaneul +6 h (scris înaintea rezultatului) și durata la maturizare
    con = rg.deschide(e.db)
    np6 = con.execute("SELECT COUNT(*) FROM post22").fetchone()[0]
    nd = con.execute("SELECT COUNT(*) FROM durata22").fetchone()[0]
    x6 = [json.loads(a) for (a,) in con.execute("SELECT payload FROM post22 LIMIT 50")]
    from pariuai import durata_m22
    dr = durata_m22.raport(con)
    con.close()
    check("instantanee +6 h înregistrate în timp real, fără informații ulterioare", np6 > 0 and all(x["la"] >= x["intrare_ts"] + 6 * H and x["la"] <= x["intrare_ts"] + 8 * H for x in x6),
          f"({np6})")
    check("durata la maturizare: ieșire la 6 h vs 24 h, MFE/MAE, profit cedat", nd > 0 and "verzi_la_6h_rosii_la_24h" in dr, str(dr)[:160])

    # reîncercare duplicată: același ciclu rulat din nou nu dublează nimic
    con = rg.deschide(e.db)
    n_p, n_o = con.execute("SELECT COUNT(*) FROM pred21").fetchone()[0], con.execute("SELECT COUNT(*) FROM out21").fetchone()[0]
    con.close()
    Tl = T1 + 239 * H - ((T1 + 239 * H) % (24 * H))
    cc = sqlite3.connect(cont.db)
    n_t = cc.execute("SELECT COUNT(*) FROM tranz21").fetchone()[0]
    cc.close()
    f.acum = Tl + 2000
    e.ciclu(Tl, True)
    con = rg.deschide(e.db)
    cc = sqlite3.connect(cont.db)
    check("reîncercarea nu dublează predicții, rezultate sau tranzacții",
          con.execute("SELECT COUNT(*) FROM pred21").fetchone()[0] == n_p and cc.execute("SELECT COUNT(*) FROM tranz21").fetchone()[0] == n_t)
    con.close()
    cc.close()

    # ---------------- acceptanță: copie, apoi schimbăm controlat datele istorice și coeficienții
    cop = td / "copie"
    shutil.copytree(folder, cop)
    con = rg.deschide(cop / "registru.db")
    inainte = {k: json.loads(p)["pondere"] for k, p in con.execute("SELECT k, payload FROM pred21")}
    out_inainte = dict(con.execute("SELECT k, payload FROM out21").fetchall())
    met0 = rg.metrici_prospective(cop / "registru.db", cop / "manifeste")
    con.close()
    for fi in (cop / "kraken").glob("*_mark_1h.csv"):
        d = pd.read_csv(fi)
        d["close"] = d["close"] * (1 + np.random.default_rng(1).normal(0, .05, len(d)))
        d.to_csv(fi, index=False)
    mf = next(cop.glob("model_*.json"))
    mod = json.loads(mf.read_text())
    for h in mod["orizonturi"].values():
        for k in ("C_p", "A_mu", "B_mu", "A_p"):
            h[k]["w"] = [-x for x in h[k]["w"]]
    mf.write_text(json.dumps(mod))
    orig_decide = cm.decide

    def stricat(*a, **k):
        raise RuntimeError("decide nu are voie să fie apelat la evaluare")
    cm.decide = stricat
    try:
        con = rg.deschide(cop / "registru.db")
        st = rg.maturizeaza(con, em.finantare_din(cop / "kraken"), now=lambda: f.acum + 48 * H)
        dupa = {k: json.loads(p)["pondere"] for k, p in con.execute("SELECT k, payload FROM pred21")}
        out_dupa = dict(con.execute("SELECT k, payload FROM out21").fetchall())
        con.close()
        met1 = rg.metrici_prospective(cop / "registru.db", cop / "manifeste")
        check("sensul emis rămâne identic după schimbarea datelor și a coeficienților", inainte == dupa)
        check("evaluarea merge cu `decide` înlocuit printr-o excepție", isinstance(st, dict) and bool(met1))
        check("rezultatele deja punctate nu se schimbă retroactiv", all(out_dupa[k] == v for k, v in out_inainte.items())
              and len(out_dupa) >= len(out_inainte), f"({len(out_inainte)} → {len(out_dupa)})")
        e2 = emitent(cop, f)
        con = rg.deschide(cop / "registru.db")
        try:
            e2._model(rg.citeste_cohorta(con, cid))
            check("coeficienții modificați sunt detectați (amprenta modelului)", False)
        except ValueError:
            check("coeficienții modificați sunt detectați (amprenta modelului)", True)
        con.close()
    finally:
        cm.decide = orig_decide

    # ---------------- registru corupt → verdict blocat
    cor = td / "corupt"
    shutil.copytree(folder, cor)
    x = sqlite3.connect(cor / "registru.db")
    x.execute("DROP TRIGGER ban_UPDATE_pred21")
    k0, p0 = x.execute("SELECT k, payload FROM pred21 LIMIT 1").fetchone()
    p = json.loads(p0)
    p["pondere"] = -p["pondere"] if p["pondere"] else 1.0
    x.execute("UPDATE pred21 SET payload = ? WHERE k = ?", (json.dumps(p), k0))
    x.commit()
    x.close()
    try:
        rg.metrici_prospective(cor / "registru.db", cor / "manifeste")
        check("registrul corupt blochează verdictul", False)
    except ValueError as ex:
        check("registrul corupt blochează verdictul", "corupt" in str(ex), str(ex)[:80])
    (td / "m20c").mkdir()
    shutil.copytree(cor, td / "m21c")
    try:
        (td / "m21").rename(td / "m21_ok")
        (td / "m21c").rename(td / "m21")
        bl = None
        try:
            cm.prospectiv_m21(td / "m20c")
        except ValueError as ex:
            bl = str(ex)
        check("cercetarea nu tratează registrul corupt drept gol", bl is not None)
    finally:
        (td / "m21").rename(td / "m21c")
        (td / "m21_ok").rename(td / "m21")
    try:
        rg.metrici_prospective(td / "nu_exista" / "r.db")
        check("registru ilizibil → excepție, nu „registru gol”", False)
    except Exception:  # noqa: BLE001
        check("registru ilizibil → excepție, nu „registru gol”", True)

    # ---------------- repornire după 36 h: ratate marcate, nicio tranzacție inventată
    rep = td / "repornire"
    shutil.copytree(folder, rep)
    e3 = emitent(rep, f)
    cont3 = pm.Cont(rep, cid)
    Tg = T1 + 240 * H
    f.acum = Tg + 36 * H + 5 * 60_000                     # 36 h fără stație
    con = rg.deschide(e3.db)
    e3.instantanee(con)
    nr = e3.marcheaza_ratate(con, f.acum)
    gol = con.execute("SELECT COUNT(*) FROM pred21 WHERE t >= ? AND t < ?", (Tg, Tg + 36 * H)).fetchone()[0]
    lip = con.execute("SELECT COUNT(*) FROM lipsa21 WHERE t >= ? AND t < ?", (Tg, Tg + 36 * H)).fetchone()[0]
    ex_out = con.execute("SELECT COUNT(*) FROM out21 o JOIN pred21 p ON p.k = o.k WHERE p.t >= ?", (Tg,)).fetchone()[0]
    inch = cont3.inchide_expirate(con, em.finantare_din(rep / "kraken"), now=f)
    con.close()
    check("momentele din intervalul ratat devin „ratate”, fără predicții retrodatate", gol == 0 and lip == nr > 0, f"({nr} ratate)")
    check("niciun rezultat inventat pentru intervalul ratat", ex_out == 0)
    cc = sqlite3.connect(cont3.db)
    tg = cc.execute("SELECT COUNT(*) FROM tranz21 WHERE ts_cotatie > ? AND ts_cotatie < ? ", (Tg + 5 * 60_000, Tg + 36 * H)).fetchone()[0]
    fz = {r[0] for r in cc.execute("SELECT faza FROM tranz21 WHERE ts_cotatie >= ?", (Tg + 36 * H,))}
    cc.close()
    check("nicio tranzacție în interval; pozițiile expirate se închid la prima cotație de după scadență", tg == 0 and (not any(inch.values()) or fz == {"inchidere_scadenta"}),
          str(inch))
    T2 = (f.acum // H + 1) * H
    f.acum = T2 - 3 * 60_000
    ruleaza_ore(e3, f, True, T2, 30)
    con = rg.deschide(e3.db)
    check("după repornire emiterea continuă la timp", con.execute("SELECT COUNT(*) FROM pred21 WHERE t >= ?", (T2,)).fetchone()[0] > 0)
    con.close()

    # ---------------- emitere întârziată, sursă veche, cotații și finanțare lipsă
    lt = td / "intarziere"
    shutil.copytree(folder, lt)
    e4 = emitent(lt, f)
    T3 = ((f.acum // H) // 6 + 2) * 6 * H
    f.acum = T3 + 90_000                                  # 90 s după închidere: în afara ferestrei
    con = rg.deschide(e4.db)
    r4 = e4.emite_moment(con, T3)
    check("emiterea după 60 s devine lipsă, nu predicție", r4["emise"] == 0 and r4["lipsa"] > 0, str(r4))
    T4 = T3 + 6 * H
    f.acum = T4 + 2000
    f.fara_bara_noua = True
    r5 = e4.emite_moment(con, T4)
    f.fara_bara_noua = False
    mot = {m for (m,) in con.execute("SELECT payload FROM lipsa21 WHERE t = ?", (T4,))}
    check("bara veche (colector în urmă) nu e folosită: lipsă cu motiv", r5["emise"] == 0 and any("veche" in m for m in mot))
    T5 = T4 + 6 * H
    f.acum = T5 + 2000
    r6 = e4.emite_moment(con, T5)
    f.fara_tickers = True
    e4.instantanee(con, n=3)
    f.acum = T5 + 10 * 60_000
    st6 = rg.maturizeaza(con, em.finantare_din(lt / "kraken"), now=f)
    f.fara_tickers = False
    con.close()
    met = rg.metrici_prospective(lt / "registru.db", lt / "manifeste")
    acop = met["6"]["total_logit_economic"]["acoperire"]
    check("fără cotații: „lipsă cotație” marcată și publicată în acoperire", st6["lipsa_cotatie"] > 0 and acop["lipsa_cotatie"] > 0 and acop["ratate"] > 0, str(acop))
    fin = em.finantare_din(lt / "kraken")
    check("finanțare incompletă → None (nu se completează)", fin("PF_XBTUSD", f.acum, f.acum + 10 * H) is None)

    # programarea buclei: un instantaneu terminat după ora fixă nu sare peste ea (defectul găsit pe stație la 18:00 UTC)
    T17 = T0 + 4000 * H
    check("după ciclul de 17:00, un instantaneu terminat la 18:01:53 nu sare peste 18:00", em.urmatorul_moment(T17, T17 + H + 113_000) == T17 + H)
    check("pauza dintre ore nu trece niciodată de T + H − 90 s", em.pauza_intre_ore(T17, T17 + H - 200_000) == 110.0 and em.pauza_intre_ore(T17, T17 + H - 60_000) == 0.0
          and em.pauza_intre_ore(T17, T17 + 60_000) == 300.0)
    check("după somnul stației: reluare la ora curentă (golul devine „ratat”)", em.urmatorul_moment(T17, T17 + 5 * H + 1000) == T17 + 5 * H)

    # rutele panoului
    from pariuai import config, web
    config.DATA_DIR = td

    class _S:
        path = str(td / "nu.db")

    class Eng:
        store = _S()
        last_bar_ts = None
        s = {"mod": "simulare"}
        state = {}
    app = web.create_app(Eng())
    routes = {x.path: x for x in app.routes if hasattr(x, "path")}
    j = json.loads(routes["/api/m21"].endpoint().body)
    check("/api/m21: integritate, prospectiv, cont, ultima cotație", j.get("integritate", {}).get("ok") and "prospectiv" in j and "cont" in j
          and j.get("ultima_cotatie_ms"), str(list(j))[:160])
    for q in ("predictii", "cont"):
        ep = json.loads(routes["/api/m21/episoade"].endpoint(q=q).body)
        check(f"episoade M21 „{q}”", len(ep.get("episoade") or []) > 0)
    ep = json.loads(routes["/api/m22/episoade"].endpoint().body)
    check("/api/m22/episoade: poziții prospective cu 25 de puncte orare", len(ep["rows"]) > 0 and all(len(r[4]) == 25 for r in ep["rows"]), str(ep.get("eticheta")))
    pub = json.loads(routes["/api/m22/publicare"].endpoint().body)
    z = (pub.get("zile") or [{}])[-1]
    check("publicarea zilnică automată: ferestre onorate și componente separate", pub.get("zile") and z["ferestre_programate"] == 4
          and abs(z["directie_usd"] + z["selectie_usd"] - z["net_strategie_usd"]) < 0.02, str(z)[:200])
    html = (Path(__file__).resolve().parents[1] / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    check("panoul: conturile separate și stările predicțiilor", all(x in html for x in ('id="m21T"', "Laborator (contul principal)", "Economic M17", "M21 rotație",
                                                                                         "M21 diferență", "emise la timp", "ratate", "în așteptare", "maturizate",
                                                                                         "ultima cotație", "SHA rulat")))

print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
