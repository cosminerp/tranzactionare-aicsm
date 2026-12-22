"""„Ce merită tranzacționat?” (mandatul Tipare §8, contopit cu rev. 2): o singură pagină care adună, NUMAI CITIND rezumatele deja scrise
de firele studiilor (laboratorul virtual, laboratorul-oglindă, finanțarea v2, M43-net), ce strategie câștigă sau pierde în simulare,
față de martorul ei, ce refuză și cât a economisit / ratat prin refuzuri. Nu calculează nimic din piață, nu scrie, nu trimite ordine
și nu promovează nimic: verdictul de pe pagină e o regulă fixă, scrisă aici înainte de date, și nu spune niciodată „produce bani”
până când proba prospectivă nu are destule rezultate mature.

Regula verdictului (prospectiv, de la T0-ul fiecărui studiu):
  * sub MIN_EPISOADE rezultate mature (sau MIN_ZILE zile finale la finanțare) → „în colectare (n / prag)”;
  * altfel, net ≤ 0 → „pierde”; net > 0 dar nu peste martor → „nu bate martorul”; altfel → „candidat: de confirmat”;
  * martorii (politica actuală, sensul aleator / inversat, numerarul, refacerea zilnică, primul aleator, A) nu primesc verdict: sunt reperul.
Verdictul istoric (cercetare/rev2, retrospectiv, aceleași criterii de infirmare) e afișat separat și nu se amestecă cu cel prospectiv.
"""
from __future__ import annotations

from pathlib import Path

VERSIUNE = "ce-merita-1"
MIN_EPISOADE = 30
MIN_ZILE = 7

# Verdictele cercetării retrospective (cercetare/rev2/*.json; reproduse din copie curată, programul 10). Numai text, nu decid nimic.
ISTORIC = {
    "B": "insuficient: bate selecția aleatoare pe 10 zile, dar nu și în ultimele 24 h / 48 h; fără cele mai bune 3 zile devine negativ",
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
    if net <= 0: return "pierde"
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
            "text": "sub prag: în colectare; net ≤ 0: pierde; net > 0 fără avantaj față de martor: nu bate martorul; altfel candidat de confirmat (niciodată promovat automat)"},
            "randuri": randuri, "candidati": [r["id"] for r in cand], "surse": surse,
            "concluzie": ("Încă nicio strategie nu are destule rezultate mature ca să fie judecată prospectiv." if not any(not r["verdict"].startswith("în colectare")
                          for r in randuri if r["verdict"] not in ("martor", "referință")) else
                          ("Candidați de confirmat: " + ", ".join(r["nume"] for r in cand) + ".") if cand else "Nicio strategie nu bate încă martorul ei pe rezultate mature."),
            "nota": "Simulare cu cotații reale și bani virtuali. Pagina doar citește rezumatele studiilor; nimic de aici nu schimbă contul principal sau poarta."}


def raspuns(data_dir) -> dict:
    """Pentru pagină: numai citește rezumatele deja scrise de fire (fiecare modul are propriul `raspuns`, tot numai citire)."""
    from . import finantare_v2, laborator_oglinda, laborator_virtual, selectie_m43_net
    d = Path(data_dir)
    def sigur(f):
        try: return f(d)
        except Exception as ex:  # noqa: BLE001
            return {"eroare": type(ex).__name__}
    return tabel(sigur(laborator_virtual.raspuns), sigur(laborator_oglinda.raspuns), sigur(finantare_v2.raspuns), sigur(selectie_m43_net.raspuns))
