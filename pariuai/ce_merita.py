"""„Ce merită tranzacționat?” (mandatul Tipare §8, contopit cu rev. 2): o singură pagină care adună, NUMAI CITIND rezumatele deja scrise
de firele studiilor (laboratorul virtual, laboratorul-oglindă, finanțarea v2, M43-net), ce strategie câștigă sau pierde în simulare,
față de martorul ei, ce refuză și cât a economisit / ratat prin refuzuri. Nu calculează nimic din piață, nu scrie, nu trimite ordine
și nu promovează nimic: verdictul de pe pagină e o regulă fixă, scrisă aici înainte de date, și nu spune niciodată „produce bani”
până când proba prospectivă nu are destule rezultate mature.

Regula verdictului (prospectiv, de la T0-ul fiecărui studiu):
  * sub MIN_EPISOADE rezultate mature (sau MIN_ZILE zile finale la finanțare) → „în colectare (n / prag)”;
  * altfel, net < 0 → „pierde”; net = 0 → „egal cu numerarul”; net > 0 dar nu peste martor → „nu bate martorul”; altfel → „candidat: de confirmat”
    (etapa următoare cere în plus limitele inferioare simultane 95% pe blocuri de zile pozitive față de martor ȘI față de numerar, în fiecare
    scenariu de stres — evaluare unică, nu pe pagină; cercetare/rev2/infirmare_b_v2.py);
  * martorii (politica actuală, sensul aleator / inversat, numerarul, refacerea zilnică, primul aleator, A) nu primesc verdict: sunt reperul.
Verdictul istoric (cercetare/rev2, retrospectiv, aceleași criterii de infirmare) e afișat separat și nu se amestecă cu cel prospectiv.

Secțiunea „decizii” (Tipare §8): ultimele decizii înghețate, fiecare cu semnalul, estimarea, costul și marja prudentă (unde studiul le
are), alegerea virtuală și motivul refuzului, dovezile și rezultatul final sau „în maturizare”, grupate SIMULARE ÎN TIMP REAL / DATE
INSUFICIENTE / ISTORIC. Citirea e ieftină: câteva interogări LIMIT pe bazele studiilor deschise numai pentru citire (mode=ro), fără calcul.
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

VERSIUNE = "ce-merita-3"
MIN_EPISOADE = 100      # pragul exploratoriu R07/Net §4: ≥ 100 episoade mature (pe ≥ 30 zile active)
MIN_ZILE = 30           # finanțarea: zile finale

# Verdictele cercetării retrospective (cercetare/rev2/*.json; reproduse din copie curată, programul 10). Numai text, nu decid nimic.
ISTORIC = {
    "B": "insuficient: bate selecția aleatoare și proporționalul pe 10 zile (+16,5 R), dar pierde față de numerar (−20,8 R); nu și în ultimele 24 h / 48 h",
    "stop_1_25": "câștigul vine din mărimea mai mică (+209 USD, t 2,33), nu din mutarea stopului (+25 USD, t 0,66)",
    "A_mic": "aceeași mărime ca stopul 1,25×: separă efectul mărimii",
    "R07": "fără avantaj după 21 pb cost pe istoric; urmărit prospectiv",
    "R07_volum": "H-V1: +104,6 pb cu volum față de fără (t 2,21), nesemnificativ după Holm → numai confirmare prospectivă",
    "R07_invatare": "pornește fără exemple; învață numai din rezultate mature",
    "A2": "avantaj nedovedit (finanțarea încasată nu acoperă costul pe istoric)",
    "P": "ipoteză pre-înregistrată (persistență, cost, echilibrare); fără istoric decisiv",
    "C_net": "calibrarea pe net: 0 / 5 grupe acceptate (echivalent numerar)",
}


def _n(x):
    try: return float(x)
    except (TypeError, ValueError): return None


def verdict(mature, net, fata_de_martor, prag):
    if not mature or mature < prag: return f"în colectare ({int(mature or 0)} / {prag})"
    if net is None: return "fără date"
    if net < 0: return "pierde"
    if net == 0: return "egal cu numerarul"                              # TAI-10H H09: totul refuzat = numerar, nu câștig
    if fata_de_martor is None or fata_de_martor <= 0: return "nu bate martorul"
    return "candidat: de confirmat"


def _rand(studiu, id_, nume, martor, mature, net, fata, prag, refuzate=None, evitat=None, ratat=None, nota=None, este_martor=False):
    net, fata, evitat, ratat = _n(net), _n(fata), _n(evitat), _n(ratat)
    return {"studiu": studiu, "id": id_, "nume": nume, "martor": martor, "mature": int(mature or 0), "net_usd": None if net is None else round(net, 2),
            "fata_de_martor_usd": None if fata is None else round(fata, 2), "refuzate": refuzate,
            "evitat_usd": None if evitat is None else round(evitat, 2), "ratat_usd": None if ratat is None else round(ratat, 2),
            "economie_neta_usd": None if evitat is None or ratat is None else round(evitat - ratat, 2),
            "verdict": ("martor" if este_martor else verdict(mature, net, fata, prag)), "istoric": ISTORIC.get(id_), "nota": nota}


def tabel(lab: dict, ogl: dict, fin: dict, net: dict) -> dict:
    """Rândurile paginii din cele patru rezumate (dicționare deja citite). Funcție pură: fără fișiere, fără rețea."""
    randuri, surse = [], {}
    # laboratorul-oglindă: intrările reale ale contului principal, decontate virtual (buget egal pe intrare)
    F = ((ogl or {}).get("ferestre") or {}).get("de la T0") or {}
    surse["oglinda"] = {"versiune": (ogl or {}).get("versiune"), "T0_ms": (ogl or {}).get("T0_ms"), "stare": (ogl or {}).get("stare")}
    if F:
        m = F.get("politica_actuala") or {}; m_net = _n(m.get("net_virtual_usd")) or 0.0
        randuri.append(_rand("oglinda", "politica_actuala", "Politica actuală (martorul înghețat)", "—", m.get("mature"), m.get("net_virtual_usd"), None, MIN_EPISOADE,
                             nota="intrările contului principal, buget egal pe intrare", este_martor=True))
        b = F.get("B") or {}
        randuri.append(_rand("oglinda", "B", "B: refuză intrările cu E_net < −15 pb", "politica actuală", b.get("mature", 0) + b.get("refuzuri_comparabile", 0),
                             b.get("net_virtual_usd"), (_n(b.get("net_virtual_usd")) or 0.0) - m_net if b.get("mature") or b.get("refuzuri_comparabile") else None, MIN_EPISOADE,
                             refuzate=b.get("refuzate"), evitat=b.get("pierderi_evitate_usd"), ratat=b.get("castiguri_ratate_usd"),
                             nota="netul lui B = numai intrările păstrate; refuzurile decontate ipotetic"))
        a = F.get("A_traseu") or {}; a_net = _n(a.get("net_virtual_usd"))
        for k, nume in (("A_mic", "A cu mărimea copiei 1,25×"), ("stop_1_25", "Stop 1,25× (același risc inițial)")):
            x = F.get(k) or {}; xn = _n(x.get("net_virtual_usd"))
            randuri.append(_rand("oglinda", k, nume, "A refăcut pe 1 minut", x.get("mature"), xn, None if xn is None or a_net is None else xn - a_net, MIN_EPISOADE))
    # laboratorul virtual: R07 orar, cotații reale, intrări simulate
    P = ((lab or {}).get("portofolii") or {}).get("de la T0") or {}
    surse["laborator"] = {"versiune": (lab or {}).get("versiune"), "T0_ms": (lab or {}).get("T0_ms"), "observatii": (lab or {}).get("observatii")}
    if P:
        al = _n((P.get("R07_aleator") or {}).get("net_usd"))
        for k, nume in (("R07", "R07: străpungere după compresie (1 h)"), ("R07_invers", "R07 inversat (martor)"), ("R07_aleator", "Sens aleator (martor potrivit)"),
                        ("R07_invatare", "R07 cu învățare din rezultate mature"), ("R07_volum", "R07 numai cu volum ≥ 1,5× (H-V1)")):
            x = P.get(k)
            if not x: continue
            xn = _n(x.get("net_usd"))
            randuri.append(_rand("laborator", k, nume, "—" if k == "R07_aleator" else "sens aleator", x.get("mature_eligibile"), xn,
                                 None if k == "R07_aleator" or xn is None or al is None else xn - al, MIN_EPISOADE, refuzate=x.get("refuzuri_ipotetice"),
                                 nota=("date insuficiente: %d" % x["date_insuficiente"]) if x.get("date_insuficiente") else None,
                                 este_martor=k in ("R07_aleator", "R07_invers")))
    # finanțarea v2: portofolii zilnice cu capital virtual
    S = {s.get("id"): s for s in ((fin or {}).get("strategii") or [])}
    surse["finantare"] = {"versiune": (fin or {}).get("versiune"), "prima_granita": (fin or {}).get("prima_granita"), "cost": (fin or {}).get("cost")}
    cap = _n((fin or {}).get("capital_initial")) or 10_000.0
    al1 = S.get("aleator_01")
    for k in ("A2", "zilnic", "P", "P_fara_semn", "P_fara_cost", "P_fara_echil", "aleator_01", "numerar"):
        x = S.get(k)
        if not x: continue
        xn = (_n(x.get("capital")) or cap) - cap
        mart = "aleator_01" if k.startswith("P") else ("numerar" if k != "numerar" else "—")
        ref = (_n(al1.get("capital")) or cap) - cap if (k.startswith("P") and al1) else 0.0
        randuri.append(_rand("finantare", k, x.get("nume") or k, mart, x.get("zile_finale"), xn, None if k == "numerar" else xn - ref, MIN_ZILE,
                             nota="zile finale; capital virtual %.0f USD" % cap, este_martor=k in ("zilnic", "aleator_01", "numerar")))
    # M43-net: selecția pe netul contabil al episoadelor închise (prospectiv, de la calibrare)
    V = (((net or {}).get("ferestre_inchidere") or {}).get("PROSPECTIV") or {}).get("variante") or {}
    surse["m43_net"] = {"versiune": (net or {}).get("versiune"), "T0_net": (net or {}).get("T0_net")}
    A = V.get("A") or {}
    if A:
        randuri.append(_rand("m43_net", "A_net", "Toate episoadele cu date complete (A)", "—", A.get("tranzactii"), A.get("net_usd"), None, MIN_EPISOADE, este_martor=True))
        for k, nume in (("B_vechi_martor", "B vechi pe net (martor)"), ("C_net", "C-net (calibrare nouă)")):
            x = V.get(k) or {}
            if "tranzactii" not in x: continue
            randuri.append(_rand("m43_net", "C_net" if k == "C_net" else "B_net", nume, "A", (x.get("tranzactii") or 0) + (x.get("refuzate") or 0), x.get("net_usd"),
                                 x.get("fata_de_A_usd"), MIN_EPISOADE, refuzate=x.get("refuzate"), evitat=x.get("pierderi_evitate_usd"), ratat=x.get("castiguri_ratate_usd")))
    randuri.append({"studiu": "martor", "id": "numerar", "nume": "Numerar (nicio poziție)", "martor": "—", "mature": None, "net_usd": 0.0, "fata_de_martor_usd": None,
                    "refuzate": None, "evitat_usd": None, "ratat_usd": None, "economie_neta_usd": None, "verdict": "referință", "istoric": None, "nota": "0 prin construcție"})
    cand = [r for r in randuri if r["verdict"] == "candidat: de confirmat"]
    return {"versiune": VERSIUNE, "regula": {"min_episoade": MIN_EPISOADE, "min_zile": MIN_ZILE,
            "text": "sub prag: în colectare; net < 0: pierde; net = 0: egal cu numerarul; net > 0 fără avantaj față de martor: nu bate martorul; altfel candidat de confirmat (niciodată promovat automat)"},
            "randuri": randuri, "candidati": [r["id"] for r in cand], "surse": surse,
            "concluzie": ("Încă nicio strategie nu are destule rezultate mature ca să fie judecată prospectiv." if not any(not r["verdict"].startswith("în colectare")
                          for r in randuri if r["verdict"] not in ("martor", "referință")) else
                          ("Candidați de confirmat: " + ", ".join(r["nume"] for r in cand) + ".") if cand else "Nicio strategie nu bate încă martorul ei pe rezultate mature."),
            "nota": "Simulare cu cotații reale și bani virtuali. Pagina doar citește rezumatele studiilor; nimic de aici nu schimbă contul principal sau poarta."}


GRUP_SIM, GRUP_LIPSA, GRUP_IST = "SIMULARE ÎN TIMP REAL", "DATE INSUFICIENTE", "ISTORIC"


def _ro(f):
    return closing(sqlite3.connect(f"file:{Path(f).as_posix()}?mode=ro", uri=True, timeout=5))


def _rezultat(stare, net, ipotetic=False, lipsa_fin=0):
    if stare == "inchisa":
        if lipsa_fin: return "închisă, finanțare incompletă (fără lecție)", None
        return ("ipotetic " if ipotetic else "") + "închisă", None if net is None else round(float(net), 2)
    return {"asteapta_cotatie": "așteaptă cotația", "deschisa": "în maturizare", "neexecutata": "neexecutată"}.get(stare, stare or "—"), None


def decizii(data_dir, acum_ms=None, n=40) -> dict:
    """Ultimele decizii înghețate din laborator și oglindă (numai citire, LIMIT n) + starea datelor. Lipsa unei baze = listă goală."""
    acum = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    d = Path(data_dir); rand, stare, erori = [], {}, []
    f = d / "laborator_virtual.db"
    if f.exists():
        try:
            with _ro(f) as c:
                for ts, sym, port, sens, cmin, cmax, dec, mot, dov, st, net, ip, lf, mi in c.execute(
                        "SELECT d.ts_decizie, d.simbol, d.portofoliu, d.sens, o.cost_pb_min, o.cost_pb_max, d.decizie, d.motiv, o.dovezi, p.stare, p.net, p.ipotetic, "
                        "p.finantare_ore_lipsa, p.motiv_iesire FROM lv_decizii d JOIN lv_observatii o ON o.cheie = d.cheie LEFT JOIN lv_pozitii p ON p.decizie_id = d.id "
                        "ORDER BY d.ts_decizie DESC, d.id DESC LIMIT ?", (int(n),)):
                    try: dv = json.loads(dov or "{}")
                    except ValueError: dv = {}
                    txt, val = _rezultat(st, net, bool(ip), lf or 0) if st else ("fără poziție", None)
                    rand.append({"grup": GRUP_LIPSA if dec == "date insuficiente" else GRUP_SIM, "studiu": "laborator", "ts": ts, "piata": sym, "strategie": port,
                                 "semnal": "LONG" if sens > 0 else "SHORT", "estimare_pb": None, "cost_pb": cmin, "marja_prudenta_pb": cmax,
                                 "alegere": dec, "motiv": mot, "rezultat": txt + (f" ({mi})" if mi and st == "inchisa" else ""), "net_usd": val,
                                 "dovezi": {k: dv.get(k) for k in ("vr", "vr_motiv", "atr", "max20", "min20", "ma20") if dv.get(k) is not None},
                                 "nota": "R07 nu estimează în pb: ținta 1:1 față de stop; costul = comision + spread la scriere, marja prudentă = 1,5× + 5 pb"})
                stare["laborator"] = {"ultima_decizie_ms": c.execute("SELECT MAX(ts_decizie) FROM lv_decizii").fetchone()[0],
                                      "ultima_observatie_ms": c.execute("SELECT MAX(ts_scriere) FROM lv_observatii").fetchone()[0],
                                      "ultima_cotatie_ms": c.execute("SELECT MAX(ts) FROM lv_cotatii").fetchone()[0],
                                      "in_maturizare": c.execute("SELECT COUNT(*) FROM lv_pozitii WHERE stare IN ('asteapta_cotatie', 'deschisa')").fetchone()[0],
                                      "observatii": dict(c.execute("SELECT decizie, COUNT(*) FROM lv_observatii GROUP BY decizie").fetchall())}
        except sqlite3.Error as ex: erori.append(f"laborator: {type(ex).__name__}")
    f = d / "laborator_oglinda.db"
    if f.exists():
        try:
            with _ro(f) as c:
                for ts, sym, sens, est, src, lip, dec, mot, st, nv, stm, nvm, cls in c.execute(
                        "SELECT i.ts_intrare, i.simbol, i.sens, i.est_inainte_plafon, i.sursa_est, i.motiv_lipsa, d.decizie, d.motiv, r.stare, r.net_virtual, "
                        "rm.stare, rm.net_virtual, i.clasa FROM lo_intrari i JOIN lo_decizii d ON d.trade_id = i.trade_id AND d.portofoliu = 'B' "
                        "LEFT JOIN lo_rezultate r ON r.trade_id = i.trade_id AND r.portofoliu = 'B' AND r.ts <= ? "
                        "LEFT JOIN lo_rezultate rm ON rm.trade_id = i.trade_id AND rm.portofoliu = 'politica_actuala' AND rm.ts <= ? "
                        "ORDER BY i.ts_intrare DESC LIMIT ?", (acum, acum, int(n))):
                    if st and st.startswith("matur") and nv is not None: txt, val = ("ipotetic " if dec == "refuz" else "") + "matur", round(float(nv), 2)
                    else: txt, val = ("în maturizare" if not lip else "date insuficiente"), None
                    rand.append({"grup": GRUP_LIPSA if lip else GRUP_SIM, "studiu": "oglinda", "ts": ts, "piata": sym, "strategie": "B (refuză E_net < −15 pb)",
                                 "semnal": "LONG" if sens > 0 else "SHORT", "estimare_pb": None if est is None else round(float(est), 2), "cost_pb": None,
                                 "marja_prudenta_pb": -15.0, "alegere": dec, "motiv": mot or lip, "rezultat": txt, "net_usd": val,
                                 "martor_usd": None if nvm is None else round(float(nvm), 2),
                                 "dovezi": {"sursa_estimarii": src, "clasa": cls},
                                 "nota": "estimarea M43 e netă (costul e deja scăzut); pragul B = −15 pb; buget egal de 100 USD risc pe intrare"})
                stare["oglinda"] = {"ultima_decizie_ms": c.execute("SELECT MAX(ts_scriere) FROM lo_intrari").fetchone()[0],
                                    "in_maturizare": c.execute("SELECT COUNT(*) FROM lo_decizii d LEFT JOIN lo_rezultate r ON r.trade_id = d.trade_id AND "
                                                               "r.portofoliu = d.portofoliu AND r.ts <= ? WHERE d.portofoliu = 'politica_actuala' AND d.decizie = 'intrare' AND r.trade_id IS NULL",
                                                               (acum,)).fetchone()[0]}
        except sqlite3.Error as ex: erori.append(f"oglinda: {type(ex).__name__}")
    rand.sort(key=lambda r: r["ts"] or 0, reverse=True)
    for k, v in ISTORIC.items():
        rand.append({"grup": GRUP_IST, "studiu": "cercetare", "ts": None, "piata": "—", "strategie": k, "semnal": "—", "estimare_pb": None, "cost_pb": None,
                     "marja_prudenta_pb": None, "alegere": "—", "motiv": None, "rezultat": v, "net_usd": None, "dovezi": {}, "nota": "retrospectiv (cercetare/rev2)"})
    ult = [x for x in (stare.get("laborator", {}).get("ultima_observatie_ms"), stare.get("laborator", {}).get("ultima_decizie_ms"),
                       stare.get("oglinda", {}).get("ultima_decizie_ms")) if x]
    return {"randuri": rand, "stare_date": {**stare, "varsta_datelor_s": round((acum - max(ult)) / 1000) if ult else None, "calculat_la": acum}, "erori": erori}


def raspuns(data_dir) -> dict:
    """Pentru pagină: numai citește rezumatele deja scrise de fire (fiecare modul are propriul `raspuns`, tot numai citire)."""
    from . import finantare_v2, laborator_oglinda, laborator_virtual, selectie_m43_net
    d = Path(data_dir)
    def sigur(f):
        try: return f(d)
        except Exception as ex:  # noqa: BLE001
            return {"eroare": type(ex).__name__}
    sumare = {"laborator": sigur(laborator_virtual.raspuns), "oglinda": sigur(laborator_oglinda.raspuns), "finantare": sigur(finantare_v2.raspuns),
              "m43_net": sigur(selectie_m43_net.raspuns)}
    out = tabel(sumare["laborator"], sumare["oglinda"], sumare["finantare"], sumare["m43_net"])
    try: out["decizii"] = decizii(d)
    except Exception as ex:  # noqa: BLE001
        out["decizii"] = {"randuri": [], "stare_date": {}, "erori": [type(ex).__name__]}
    out["erori"] = [f"{k}: {v['eroare']}" for k, v in sumare.items() if isinstance(v, dict) and v.get("eroare")] + list(out["decizii"].get("erori") or [])
    return out
