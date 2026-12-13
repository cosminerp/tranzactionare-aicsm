"""Mandatul 22 §5.1 — de unde vin sumele mici ale laboratorului (profilul M15): câte semnale au fost limitate de lot, orizont, buget,
corelație, prag, cost sau lipsa avantajului, și separarea riscului la stop, a expunerii nominale, a marjei și a P&L-ului pe pozițiile
M15. Numai citire din baza motorului (refuzurile pe regulă sunt deja scrise de M15 în `m15_stare`, la fiecare rulare). Nu schimbă
mizele: în profilul M15, 1,2% din capital împărțit la 100 de exerciții dă ~1,20 USD risc de bază; exercițiile impuse folosesc lotul
minim viabil; M16 are prag absolut de 0,50 USD la suplimentare."""
from __future__ import annotations

import json
import time

CATEGORII = {
    "lot": ("lotul minim", "sub lotul minim", "risc per ordin sub lotul minim"),
    "buget": ("bugetul de explorare", "bugetul de risc"),
    "corelație": ("grup corelat", "același activ economic"),
    "prag": ("M17: exclusiv studiu", "spread", "volum sub", "cotație veche", "fără cotație bilaterală", "suspendată"),
    "orizont": ("în afara sesiunii", "a atins deja stopul"),
    "cost": ("cost", "după plafoane"),
    "lipsa avantajului": ("estimări lipsă", "neutru", "fără avantaj"),
    "poziție existentă": ("poziție existentă",),
    "execuție": ("ordin căzut",),
}


def categorie(motiv: str) -> str:
    m = (motiv or "").lower()
    for c, cuv in CATEGORII.items():
        if any(x.lower() in m for x in cuv):
            return c
    return "altele"


def raport(con, s: dict | None = None, ore: int = 72) -> dict:
    """con: conexiunea (doar citire) la baza motorului; s: setările (filtrate, fără chei)."""
    de_la = int(time.time() * 1000) - ore * 3_600_000
    o = {"fereastra_ore": ore}
    o["profil_m15_activ_in_setari"] = bool((s or {}).get("profil_m15"))
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'm15_stare'").fetchone():
        o["stare"] = "profilul M15 nu a rulat niciodată (fără m15_stare)"
        return o
    rows = con.execute("SELECT ts, refuzuri, deschise_acum, fezabile FROM m15_stare WHERE ts >= ? ORDER BY ts", (de_la,)).fetchall()
    o["rulari_m15"] = len(rows)
    o["profil_m15_efectiv_activ"] = bool(rows) and o["profil_m15_activ_in_setari"]
    cat, brut = {}, {}
    for _, rf, _, _ in rows:
        for k, n in (json.loads(rf or "{}") or {}).items():
            brut[k] = brut.get(k, 0) + int(n)
            c = categorie(k)
            cat[c] = cat.get(c, 0) + int(n)
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'm19_decizii'").fetchone():
        neutre = con.execute("SELECT COUNT(*) FROM m19_decizii WHERE ts >= ? AND eticheta LIKE 'neutru%'", (de_la,)).fetchone()[0]
        if neutre:
            cat["lipsa avantajului"] = cat.get("lipsa avantajului", 0) + int(neutre)
            brut["candidați NEUTRU (fără avantaj de sens)"] = int(neutre)
    o["limitari_pe_categorie"] = dict(sorted(cat.items(), key=lambda x: -x[1]))
    o["limitari_pe_regula"] = dict(sorted(brut.items(), key=lambda x: -x[1])[:20])
    lev = float((s or {}).get("levier_global") or 1)
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'm15_intentii'").fetchone():
        o["pozitii_m15"] = episoade_m15(con, de_la, lev)
    else:
        o["pozitii_m15"] = {"stare": "fara_executie", "nota": "tabela intențiilor M15 lipsește"}
    return o


TIPURI_JURNAL = ("pnl_realizat", "comision_intrare", "comision_iesire", "finantare")


def episoade_m15(con, de_la: int, lev_global: float = 1.0) -> dict:
    """[M23 P0.3] Numai episoadele M15: legate prin trade_id (simbol și sens verificate), sume din evenimentele registrului
    contabil (inclusiv reducerile parțiale), nu SUM(trades.pnl) pe toate tranzacțiile de simulare. Pozițiile închise în
    fereastră fără intenție M15 sunt raportate separat. Fără registru complet nu se dă rezultat final."""
    I = con.execute("SELECT i.trade_id, i.tip, i.simbol, i.sens, i.risc_usd, i.notional, t.symbol, t.side, t.exit_ts, t.leverage "
                    "FROM m15_intentii i LEFT JOIN trades t ON t.id = i.trade_id WHERE i.stare = 'executat' AND i.ts >= ?",
                    (de_la,)).fetchall()
    o = {"executate": len(I), "levier_global": lev_global,
         "nota": "riscul la stop, expunerea nominală, marja (nominal/levierul efectiv al poziției) și rezultatul net sunt mărimi diferite"}
    if not I:
        rul = con.execute("SELECT COUNT(*) FROM m15_stare WHERE ts >= ?", (de_la,)).fetchone()[0] \
            if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'm15_stare'").fetchone() else 0
        o["stare"] = "abtinere" if rul else "fara_executie"
        return o
    valide, neclare = [], []
    for tid, tip, simb, sens, risc, nom, sym, side, ex, levp in I:
        ok = tid is not None and sym == simb and (int(sens), side) in ((1, "long"), (-1, "short"))
        (valide if ok else neclare).append((tid, tip, risc, nom, ex, levp))
    o["intentii_neclare"] = [x[0] for x in neclare]
    o["risc_la_stop_mediu_usd"] = round(sum(x[2] or 0 for x in valide) / max(1, len(valide)), 6)
    o["expunere_nominala_medie_usd"] = round(sum(x[3] or 0 for x in valide) / max(1, len(valide)), 6)
    marje = [(x[3] or 0) / max(1.0, float(x[5] or lev_global or 1)) for x in valide]
    o["marja_medie_usd"] = round(sum(marje) / max(1, len(marje)), 6)
    are_jurnal = bool(con.execute("SELECT 1 FROM sqlite_master WHERE name = 'jurnal_contabil'").fetchone())
    inchise = [x for x in valide if x[4] is not None]
    o["inchise"], o["deschise"] = len(inchise), len(valide) - len(inchise)
    ids = [int(x[0]) for x in inchise]
    ev = {}
    if are_jurnal and ids:
        for k in range(0, len(ids), 500):
            b = ids[k:k + 500]
            for tid, tp, suma in con.execute("SELECT trade_id, tip, suma_usd FROM jurnal_contabil WHERE mod = 'simulare' AND trade_id IN (%s) "
                                             "AND tip IN (%s)" % (",".join("?" * len(b)), ",".join("?" * len(TIPURI_JURNAL))),
                                             (*b, *TIPURI_JURNAL)):
                d = ev.setdefault(int(tid), {})
                d[tp] = d.get(tp, 0.0) + float(suma or 0)
    incomplete = [i for i in ids if not all(k in ev.get(i, {}) for k in ("pnl_realizat", "comision_intrare", "comision_iesire"))]
    o["registru_incomplet"] = incomplete
    pe_tip = {}
    for tid, tip, risc, *_ in inchise:
        if int(tid) in incomplete:
            continue
        net = sum(ev[int(tid)].values())
        d = pe_tip.setdefault(tip or "necunoscut", {"n": 0, "net_usd": 0.0, "r": []})
        d["n"] += 1
        d["net_usd"] += net
        if risc:
            d["r"].append(net / float(risc))
    for d in pe_tip.values():
        d["net_usd"] = round(d["net_usd"], 6)
        d["medie_net_pe_risc_initial"] = round(sum(d["r"]) / len(d["r"]), 4) if d["r"] else None
        del d["r"]
    o["pe_tip"] = pe_tip
    if not are_jurnal:
        o["stare"] = "date_insuficiente"
    elif incomplete:
        o["stare"] = "date_insuficiente"
        o["nota_rezultat"] = f"{len(incomplete)} episoade fără registru complet: fără rezultat final"
    elif not inchise:
        o["stare"] = "zero_inchise"
    else:
        o["stare"] = "complet"
        o["pnl_net_usd"] = round(sum(d["net_usd"] for d in pe_tip.values()), 6)
        rs = [(sum(ev[int(t[0])].values()) / float(t[2])) for t in inchise if t[2]]
        o["medie_net_pe_risc_initial"] = round(sum(rs) / len(rs), 4) if rs else None
    # tranzacții de simulare închise în fereastră fără intenție M15: separat, niciodată adunate la M15
    m15 = {int(x[0]) for x in valide if x[0] is not None}
    straine = con.execute("SELECT id, COALESCE(pnl, 0) FROM trades WHERE mode = 'simulare' AND exit_ts >= ?", (de_la,)).fetchall()
    st = [(i, p) for i, p in straine if int(i) not in m15]
    o["neatribuite_m15"] = {"n": len(st), "pnl_tabel_usd": round(sum(p for _, p in st), 6)}
    return o
