"""[M30] Fiecare tranzacție închisă = o lecție, privită din toate unghiurile (cererea proprietarului, 15.12).

Reanaliza (mandatul 15, `company/reanaliza.py`) calculează deja, pentru fiecare tranzacție închisă, traseul netului pe minut
și alternativele fezabile (abținere, sens invers, intrare mai târziu, protecția câștigului, altă piață). Modulul de față NU
schimbă nimic acolo: citește acele cazuri (numai citire) și le traduce în verdicte pe înțeles, pentru pierderi ȘI pentru
câștiguri: direcția, momentul intrării, ieșirea (prea devreme / prea târziu / norocoasă), stopul, costurile, alegerea pieței,
norocul. Apoi adună verdictele în lecții: de câte ori s-a întâmplat și câți bani a costat.

Praguri fixe (în R = riscul inițial al tranzacției), aceleași pentru toate; nu se ajustează după rezultat.
Lecțiile NU schimbă singure stopurile sau limitele proprietarului. Ele alimentează circuitul existent de remedii (o regulă
alternativă e încercată întâi în umbră, pe toate tranzacțiile, și abia apoi în simulare) și autopsia prognozelor.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import closing

PRAG_R = 0.25            # un efect sub un sfert din risc nu e lecție, e zgomot
DUPA_MIN = 60            # ce a făcut prețul în ora de după ieșire
VERSIUNE = "lectii-1"
_cache: dict = {}

UNGHIURI = {  # id: (titlul lecției, ce înseamnă pe înțeles)
    "directie_gresita": ("Direcția a fost greșită", "Dacă mergeam invers, ieșea mai bine. Prognoza de direcție a greșit."),
    "trebuia_abtinere": ("Trebuia să stăm deoparte", "Nicio variantă (invers, mai târziu, cu protecție) nu ieșea pe plus."),
    "niciodata_pe_plus": ("Nu a fost nicio clipă pe plus", "A mers contra noastră din primul minut: intrare sau direcție greșită."),
    "intrare_prea_devreme": ("A intrat prea devreme", "Cu o oră de răbdare, aceeași tranzacție ieșea mai bine."),
    "profit_pierdut": ("A fost pe plus și a ajuns pe minus", "A avut câștig, dar nu l-a încasat la timp."),
    "putea_mai_sus": ("Putea închide mai sus", "A câștigat, dar a dat înapoi o parte mare din câștigul maxim."),
    "iesit_prea_devreme": ("A ieșit prea devreme", "După ieșire prețul a mai mers în direcția bună."),
    "iesire_buna": ("Ieșire bună", "După ieșire prețul s-a întors: a închis la timp."),
    "stop_prea_strans": ("Stopul a scos-o chiar înainte să-și revină", "După stop prețul s-a întors în direcția prognozată."),
    "stop_a_salvat": ("Stopul a salvat bani", "După stop prețul a continuat contra noastră."),
    "castig_cu_noroc": ("A câștigat, dar cu noroc", "A fost aproape de stop înainte să iasă pe plus."),
    "costuri": ("Costurile au mâncat rezultatul", "Comisioanele și finanțarea au fost peste jumătate din mișcarea prinsă."),
    "alta_piata": ("Alte piețe au mers mai bine în aceeași oră", "Alegerea pieței a costat: mediana celorlalte era mai bună."),
    "protectie_ar_fi_ajutat": ("O regulă de protecție a câștigului ar fi ajutat", "Mutarea ieșirii după câștig ar fi adus mai mult."),
    "curata": ("Tranzacție curată", "Direcție bună, intrare bună, ieșire bună: de repetat."),
}


def _ro(path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)


def _t(con, n) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None


def _dupa_iesire(con, sym, sens, t1, pret, q):
    """USD câștigați (+) sau pierduți (−) de aceeași poziție dacă mai rămânea DUPA_MIN minute. None fără lumânări de 1 minut."""
    if not pret or not q or not _t(con, "candles_1m"):
        return None
    params = (sym, t1, t1 + DUPA_MIN * 60_000)
    r = con.execute("""SELECT count(*), max(ts), c FROM candles_1m
                       WHERE symbol = ? AND ts > ? AND ts <= ?""", params).fetchone()
    if r[0] < DUPA_MIN // 2 or r[2] is None:
        return None
    return float(sens * q * (float(r[2]) - pret))


def unghiuri(c: dict) -> list:
    """Verdictele unei tranzacții: [(id, efect_usd)] — efectul = câți bani a însemnat unghiul acela (pozitiv = bani lăsați)."""
    net, R = c["net"], c["R"] or 0.0
    tr, alt = c["traseu"], c["alternative"]
    prag = PRAG_R * R if R > 0 else max(1.0, 0.25 * abs(net))
    out = []
    inv = alt.get("sens_invers")
    if inv is not None and inv - net > prag and inv > 0:
        out.append(("directie_gresita", inv - net))
    cifre = [v for k, v in alt.items() if k not in ("abtinere", "marime_jumatate", "alta_piata_mediana_pb", "alta_piata_mediana") and v is not None]
    if net < -prag and cifre and max(cifre) <= 0:
        out.append(("trebuia_abtinere", -net))
    if net < 0 and tr.get("acoperire", 0) >= 0.5 and tr.get("ts_trecut_pe_plus") is None:
        out.append(("niciodata_pe_plus", -net))
    tarziu = alt.get("intrare_intarziata_1h")
    if tarziu is not None and tarziu - net > prag:
        out.append(("intrare_prea_devreme", tarziu - net))
    mx, cedat = tr.get("max_net"), tr.get("cedat_de_la_max")
    if mx is not None and cedat is not None and mx > prag and cedat > 2 * prag:
        out.append(("profit_pierdut" if net <= 0 else "putea_mai_sus", cedat))
    d = c.get("dupa")
    stop = "stop" in (c.get("motiv") or "").lower()
    if d is not None:
        if stop and net < 0:
            out.append(("stop_prea_strans", d) if d > max(prag, -net) else ("stop_a_salvat", d) if d < -prag else None)
        elif d > 2 * prag:
            out.append(("iesit_prea_devreme", d))
        elif d < -2 * prag and net > 0:
            out.append(("iesire_buna", d))
    ad = tr.get("abatere_adversa")
    if net > 0 and R > 0 and ad is not None and ad < -0.8 * R:
        out.append(("castig_cu_noroc", ad))
    cost = -(c["comisioane"] + min(0.0, c["finantare"]))
    if cost > 0 and abs(c["brut"]) > 0 and cost > 0.5 * abs(c["brut"]) and (net < 0 or c["brut"] > 0):
        out.append(("costuri", cost))
    ap = alt.get("alta_piata_mediana")
    if ap is not None and ap - net > 2 * prag:
        out.append(("alta_piata", ap - net))
    pr = max([v for k, v in alt.items() if k.startswith("protectie_") and v is not None] or [net])
    if pr - net > prag:
        out.append(("protectie_ar_fi_ajutat", pr - net))
    out = [x for x in out if x]
    if net > 0 and not [x for x in out if x[0] not in ("iesire_buna",)]:
        out.append(("curata", net))
    return out


def calculeaza(store_path, limita: int = 2000, forteaza: bool = False) -> dict:
    cheie = (str(store_path), limita)
    t, d = _cache.get(cheie, (0, None))
    if d is not None and not forteaza and time.time() - t < 300:
        return d
    d = dict(versiune=VERSIUNE, calculat_la=time.time(), tranzactii=[], lectii=[], n=0)
    with closing(_ro(store_path)) as con:
        if not _t(con, "rean_cazuri"):
            d["stare"] = "încă nicio tranzacție reanalizată"
            _cache[cheie] = (time.time(), d)
            return d
        rows = con.execute(
            "SELECT r.trade_id, r.simbol, r.sens, r.ts_intrare, r.ts_iesire, r.net_usd, r.brut, r.comision_intrare, r.comision_iesire, r.finantare, "
            "r.risc_usd, r.traseu, r.alternative, r.verdict, t.reason, t.exit, t.size FROM rean_cazuri r LEFT JOIN trades t ON t.id = r.trade_id "
            "WHERE r.activ = 1 AND r.stare = 'analizat' ORDER BY r.ts_iesire DESC LIMIT ?", (limita,)).fetchall()
        agg = {}
        for tid, sym, sens, t0, t1, net, brut, ci, ce, fin, R, tr, alt, verdict, motiv, ex, size in rows:
            c = dict(net=float(net or 0), brut=float(brut or 0), comisioane=float(ci or 0) + float(ce or 0), finantare=float(fin or 0),
                     R=float(R or 0), traseu=json.loads(tr or "{}"), alternative=json.loads(alt or "{}"), motiv=motiv,
                     dupa=_dupa_iesire(con, sym, sens, t1, ex, abs(size or 0)))
            u = unghiuri(c)
            castig = c["net"] > 0
            for uid, ef in u:
                a = agg.setdefault(uid, dict(id=uid, cazuri=0, la_castiguri=0, la_pierderi=0, efect_usd=0.0))
                a["cazuri"] += 1
                a["la_castiguri" if castig else "la_pierderi"] += 1
                a["efect_usd"] += abs(ef)
            if len(d["tranzactii"]) < 30:
                d["tranzactii"].append(dict(id=tid, simbol=sym, sens=sens, ts_iesire=t1, net=round(c["net"], 2), motiv=motiv,
                                            unghiuri=[dict(id=uid, titlu=UNGHIURI[uid][0], efect=round(ef, 2)) for uid, ef in u],
                                            cauza=verdict))
        d["n"] = len(rows)
        d["castiguri"] = sum(1 for r in rows if (r[5] or 0) > 0)
        for a in agg.values():
            a["titlu"], a["explicatie"] = UNGHIURI[a["id"]]
            a["efect_usd"] = round(a["efect_usd"], 2)
            a["pondere_pct"] = round(100 * a["cazuri"] / max(1, len(rows)), 1)
        d["lectii"] = sorted(agg.values(), key=lambda a: (a["id"] in ("curata", "iesire_buna", "stop_a_salvat"), -a["efect_usd"]))
        try:
            from .company import reanaliza
            rp = reanaliza.raport(con) if _t(con, "rean_remedii") else {}
            d["remedii"] = dict(lectii_folosite=rp.get("lectii_folosite"), corectii_validate=rp.get("corectii_validate"),
                                in_lucru=[dict(id=r["id"], stare=r["stare"]) for r in rp.get("remedii", [])][:6])
        except Exception:  # noqa: BLE001
            d["remedii"] = None
    d["unghiuri_urmarite"] = len(UNGHIURI)
    _cache[cheie] = (time.time(), d)
    return d


_lock = threading.Lock()
_lucru = {}
_esec = {}


def raspuns(store_path):
    """Cel mult un calcul per istoric. Vizitatorii primesc ultimul lot complet, cu vârsta lui."""
    key = (str(store_path), 2000)
    def actualizeaza():
        try:
            calculeaza(store_path, forteaza=True)
            with _lock:
                _esec.pop(key, None)
        except Exception as exc:
            with _lock:
                _esec[key] = (time.time(), type(exc).__name__)
    with _lock:
        t, d = _cache.get(key, (0, None))
        esec, cod = _esec.get(key, (0, None))
        fir = _lucru.get(key)
        acum = time.time()
        if acum - t >= 300 and acum - esec >= 20 and (not fir or not fir.is_alive()):
            fir = threading.Thread(target=actualizeaza, name="lectii-monitor", daemon=True)
            _lucru[key] = fir
            fir.start()
        return dict(d or {}, se_calculeaza=bool(fir and fir.is_alive()), actualizat_la=t or None,
                    eroare_actualizare=cod)
