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
        I = con.execute("SELECT COUNT(*), AVG(risc_usd), AVG(notional), SUM(risc_usd), SUM(notional) FROM m15_intentii "
                        "WHERE ts >= ? AND stare = 'executat'", (de_la,)).fetchone()
        o["pozitii_m15"] = {"executate": I[0] or 0, "risc_la_stop_mediu_usd": round(I[1] or 0, 3), "expunere_nominala_medie_usd": round(I[2] or 0, 2),
                            "marja_medie_usd": round((I[2] or 0) / lev, 2), "levier": lev,
                            "nota": "riscul la stop (cât se pierde la stop), expunerea nominală, marja (nominal/levier) și P&L-ul sunt mărimi diferite"}
        t = con.execute("SELECT COUNT(*), COALESCE(SUM(pnl), 0), COALESCE(AVG(ABS(pnl)), 0) FROM trades WHERE exit_ts >= ? AND mode = 'simulare'",
                        (de_la,)).fetchone()
        o["pozitii_m15"].update({"inchise": t[0], "pnl_total_usd": round(t[1], 2), "pnl_mediu_absolut_usd": round(t[2], 3)})
        if I[1]:
            o["pozitii_m15"]["pnl_mediu_in_riscuri"] = round((t[2] or 0) / I[1], 2)
    return o
