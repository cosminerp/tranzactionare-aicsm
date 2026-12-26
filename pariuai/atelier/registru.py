"""Registrul Atelierului: `date/atelier/atelier.db`. Scrie un singur proces (`python -m pariuai.atelier`); ceilalți numai citesc. Aici stau toate simulările cerute vreodată, cu numărul lor de ordine:
din el iese pragul lui t. Cifrele de pe ultimele 90 de zile se țin aici, dar nu se arată nimănui: afară iese numai „trece”, „nu trece” sau „prea puține”."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

from .acoperire import cate
from .clase import DE_BAZA
from .limbaj import in_cuvinte, nr

SCHEMA = """
CREATE TABLE IF NOT EXISTS simulari(id TEXT PRIMARY KEY, nume TEXT, regula TEXT, cine TEXT, de_ce TEXT, ceruta_la INTEGER, stare TEXT, gata_la INTEGER, durata_s REAL, nr INTEGER, trece INTEGER, rezultat TEXT, ascuns TEXT,
  rezerva INTEGER DEFAULT 0, urmatoarea INTEGER, istoric TEXT DEFAULT '[]', trece_din INTEGER);
CREATE TABLE IF NOT EXISTS brate(id TEXT PRIMARY KEY, nume TEXT, regula TEXT, pornit_la INTEGER, oprit_la INTEGER, motiv TEXT, asteptat_pb REAL, abatere_pb REAL, porniri INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS brat_tranzactii(nr INTEGER PRIMARY KEY, brat TEXT, piata TEXT, sens INTEGER, usd REAL, deschisa_la INTEGER, pret_in REAL, pana_la INTEGER, stop REAL, tinta REAL, acoperire TEXT, verificat_la INTEGER,
  finantare REAL DEFAULT 0, inchisa_la INTEGER, pret_out REAL, net_pb REAL, net_usd REAL, motiv TEXT);
CREATE INDEX IF NOT EXISTS i_brat ON brat_tranzactii(brat, inchisa_la);
"""
CAPITAL_BRAT, BRATE_VII = 1000.0, 12
ZI_MS = 86_400_000


def acum_ms() -> int:
    return int(time.time() * 1000)


def scrie_json(cale, d):
    """Scriere atomică; pe Windows fișierul poate fi ținut deschis o clipă de un cititor."""
    cale = Path(cale)
    tmp = cale.with_name(cale.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for k in range(40):
        try:
            return os.replace(tmp, cale)
        except PermissionError:
            if k == 39:
                raise
            time.sleep(0.05)


def citeste_json(cale, altfel=None):
    for _ in range(4):
        try:
            return json.loads(Path(cale).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return altfel
        except (OSError, ValueError):
            time.sleep(0.05)
    return altfel


class Registru:
    def __init__(self, dosar, scrie=False):
        self.cale = Path(dosar) / "atelier.db"
        if scrie:
            self.cale.parent.mkdir(parents=True, exist_ok=True)
            self.db = sqlite3.connect(self.cale, timeout=20, isolation_level=None)
            self.db.executescript(SCHEMA)
        else:
            if not self.cale.is_file():
                raise FileNotFoundError(self.cale)
            self.db = sqlite3.connect(self.cale.resolve().as_uri() + "?mode=ro", uri=True, timeout=5, isolation_level=None)
        self.db.row_factory = sqlite3.Row

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.inchide()

    def inchide(self):
        self.db.close()

    def una(self, sql, *a):
        r = self.db.execute(sql, a).fetchone()
        return dict(r) if r else None

    def toate(self, sql, *a):
        return [dict(r) for r in self.db.execute(sql, a)]

    def cate(self, sql="SELECT COUNT(*) n FROM simulari", *a) -> int:
        return int(self.una(sql, *a)["n"] or 0)

    # ---------- simulări ----------
    def adauga(self, x: dict):
        """O cerere nouă din coadă; una care există deja nu se numără încă o dată."""
        self.db.execute("INSERT OR IGNORE INTO simulari(id, nume, regula, cine, de_ce, ceruta_la, stare) VALUES (?,?,?,?,?,?,'asteapta')",
                        (x["id"], x["regula"]["nume"], json.dumps(x["regula"], ensure_ascii=False), x["cine"], x["de_ce"], x["ceruta_la"]))

    def gata(self, ident, rez: dict, ascuns: dict, durata: float, t: int):
        """Scrie rezultatul. Ce trece și ce are t peste 1 (rezerva) se reface peste o lună; restul, peste trei luni: nimic nu adoarme de tot."""
        v = self.una("SELECT * FROM simulari WHERE id=?", ident)
        ist = (json.loads(v["istoric"] or "[]") + [{"la": t, "nr": rez["nr"], "n": rez["n"], "net_pb": rez["net_pb"], "t": rez["t"], "ascuns": rez["ascuns"], "trece": rez["trece"], "date_pana": rez["date_pana"]}])[-60:]
        rezerva = int(not rez["trece"] and rez["t"] > 1)
        self.db.execute("UPDATE simulari SET stare='gata', gata_la=?, durata_s=?, nr=?, trece=?, rezultat=?, ascuns=?, rezerva=?, urmatoarea=?, istoric=?, trece_din=? WHERE id=?",
                        (t, round(durata, 1), rez["nr"], int(rez["trece"]), json.dumps(rez, ensure_ascii=False), json.dumps(ascuns), rezerva, t + (30 if rezerva or rez["trece"] else 90) * ZI_MS, json.dumps(ist, ensure_ascii=False),
                         (v["trece_din"] or t) if rez["trece"] else None, ident))
        return bool(rezerva)

    def esec(self, ident, motiv: str, t: int):
        self.db.execute("UPDATE simulari SET stare='esec', gata_la=?, rezultat=?, urmatoarea=NULL WHERE id=?", (t, json.dumps({"motiv": motiv}, ensure_ascii=False), ident))

    def prea_putin(self, ident, motiv: str, de_la, t: int):
        """Nu are din ce fi judecată: nu s-a calculat și nu are număr de ordine. Se încearcă din nou de la clipa `de_la` (s), când va avea destul istoric; dacă nu se știe când, peste trei luni."""
        self.db.execute("UPDATE simulari SET stare='esec', gata_la=?, rezultat=?, urmatoarea=? WHERE id=?", (t, json.dumps({"motiv": motiv, "de_la": de_la, "istoric": True}, ensure_ascii=False), int(de_la * 1000) if de_la else t + 90 * ZI_MS, ident))

    # ---------- brațe ----------
    def porneste_brat(self, ident, regula: dict, rez: dict, t: int):
        """Un braț nou, sau același repornit: banii și pierderile se numără de la pornirea asta."""
        self.db.execute("INSERT INTO brate(id, nume, regula, pornit_la, asteptat_pb, abatere_pb) VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET pornit_la=excluded.pornit_la, oprit_la=NULL, motiv=NULL, "
                        "asteptat_pb=excluded.asteptat_pb, abatere_pb=excluded.abatere_pb, porniri=porniri+1",
                        (ident, regula["nume"], json.dumps(regula, ensure_ascii=False), t, rez["net_pb"], rez["vazut"].get("abatere_pb")))

    def asteapta_brat(self) -> list:
        """Regulile care trec, dar nu au braț, în ordinea în care au trecut. Una al cărei braț a pierdut prea mult stă în rezervă până la refacere, nu aici."""
        return self.toate("SELECT id, nume, regula, rezultat, trece_din FROM simulari WHERE trece=1 AND rezerva=0 AND stare='gata' AND id NOT IN (SELECT id FROM brate WHERE oprit_la IS NULL) ORDER BY trece_din, rowid")

    def da_brate(self, t: int) -> int:
        """Cât e loc, regulile care așteaptă primesc braț. Când nu e, un braț a cărui regulă nu mai trece (dar are încă t peste 1) cedează locul."""
        n = 0
        for x in self.asteapta_brat():
            if self.cate("SELECT COUNT(*) n FROM brate WHERE oprit_la IS NULL") >= BRATE_VII:
                slabe = self.toate("SELECT b.id, s.rezultat FROM brate b JOIN simulari s ON s.id=b.id WHERE b.oprit_la IS NULL AND s.trece=0")
                if not slabe:
                    break
                self.opreste_brat(min(slabe, key=lambda y: json.loads(y["rezultat"]).get("t") or 0)["id"], "regula nu mai trece și altul aștepta locul", t)
            self.porneste_brat(x["id"], json.loads(x["regula"]), json.loads(x["rezultat"]), t)
            n += 1
        return n

    def opreste_brat(self, ident, motiv, t: int):
        self.db.execute("UPDATE brate SET oprit_la=?, motiv=? WHERE id=? AND oprit_la IS NULL", (t, motiv, ident))

    def brate(self, numai_vii=True) -> list:
        o = []
        for b in self.toate("SELECT * FROM brate" + (" WHERE oprit_la IS NULL" if numai_vii else "") + " ORDER BY pornit_la"):
            x = self.una("SELECT COUNT(*) n, COALESCE(SUM(net_usd),0) usd, AVG(net_pb) pb, AVG(net_usd>0) plus FROM brat_tranzactii WHERE brat=? AND inchisa_la IS NOT NULL AND net_usd IS NOT NULL AND deschisa_la>=?", b["id"], b["pornit_la"])
            b["regula"] = json.loads(b["regula"])
            o.append({**b, "in_cuvinte": in_cuvinte(b["regula"]), "capital": CAPITAL_BRAT, "tranzactii": x["n"], "net_usd": round(x["usd"], 2), "net_pb": None if x["pb"] is None else round(x["pb"], 1),
                      "castigatoare_pct": None if x["plus"] is None else round(100 * x["plus"], 1),
                      "deschise": self.toate("SELECT piata, sens, usd, deschisa_la, pret_in, pana_la, stop, tinta FROM brat_tranzactii WHERE brat=? AND inchisa_la IS NULL ORDER BY deschisa_la", b["id"])})
        return o


def text(x: dict, brat=None) -> str:
    """Rezultatul, în câteva propoziții simple, pentru Claude și pentru om. `brat` = rândul brațului lui, sau „asteapta”."""
    r = x.get("rezultat") or {}
    if x["stare"] != "gata":
        return {"asteapta": "Așteaptă la rând.", "lucreaza": "Se calculează acum."}.get(x["stare"], "Nu s-a putut calcula: " + str(r.get("motiv", "eroare")))
    v = r["vazut"]
    if not v["n"]:
        return "Regula nu a dat nicio tranzacție, deși clasa are destul istoric: condițiile nu se potrivesc niciodată împreună. Se reface singură peste trei luni."
    t = f"Pe istoricul văzut (până la {r['vazut_pana'][8:]}.{r['vazut_pana'][5:7]}.{r['vazut_pana'][:4]}): {cate(v['n'], 'o tranzacție', 'tranzacții')} pe {cate(v['piete'], 'o piață', 'piețe')}, în {cate(v['zile'], 'o zi', 'zile')}; net {nr(v['net_pb'], 1)} pb pe tranzacție după costuri, t {nr(v['t'], 2)} (pragul acum: {nr(r['prag_t'], 2)})."
    if r.get("pe_activ"):
        a, k = r["pe_activ"], r.get("pe_contract") or {"n": 0}
        t += f" Din ele, {nr(a['n'])} sunt pe activul de bază, nu pe contractul Kraken ({', '.join(DE_BAZA.get(x, x) for x in a['ce'])}): net {nr(a['net_pb'], 1)} pb, t {nr(a['t'], 2)}; pe contract, {nr(k['n'])}" + (f", net {nr(k['net_pb'], 1)} pb." if k["n"] else ".")
    if v.get("la_intamplare_pb") is not None:
        t += f" Aceleași piețe, în același sens, la ore luate la întâmplare: {nr(v['la_intamplare_pb'], 1)} pb; restul e semnalul."
    t += {"trece": " Pe ultimele 90 de zile, ascunse: trece.", "nu trece": " Pe ultimele 90 de zile, ascunse: nu trece.", "prea puține": " Pe ultimele 90 de zile, ascunse: prea puține tranzacții."}[r["ascuns"]]
    if not r["trece"]:
        return t + " Nu trece: " + "; ".join(r["de_ce_nu"]) + "." + (" Stă în rezervă și se reface peste o lună." if x.get("rezerva") else " Se reface singură peste trei luni.")
    if isinstance(brat, dict) and brat["oprit_la"]:
        return t + f" Trece, dar brațul lui mic s-a oprit: {brat['motiv']}. Se reface peste o lună."
    return t + (f" Trece: așteaptă să se elibereze unul din cele {BRATE_VII} brațe mici." if brat == "asteapta" else " Trece: are un braț mic, pe viu, cu 1.000 USD virtuali.")


def curat(x: dict, R: Registru) -> dict:
    """Un rând din registru, așa cum îl vede cine a cerut simularea: fără cifrele ascunse. `brat`: „viu”, „asteapta”, „oprit” sau None."""
    x = {k: v for k, v in x.items() if k != "ascuns"}
    x["regula"] = json.loads(x["regula"])
    x["rezultat"] = json.loads(x["rezultat"]) if x["rezultat"] else None
    x["istoric"] = json.loads(x["istoric"] or "[]")
    r = x["rezultat"] or {}
    b = R.una("SELECT * FROM brate WHERE id=?", x["id"])
    if x["stare"] == "gata" and x["trece"] and not x["rezerva"] and (b is None or b["oprit_la"]):
        b = "asteapta"
    o = {**x, "rezerva": bool(x["rezerva"]), "in_cuvinte": in_cuvinte(x["regula"]), "text": text(x, b), "brat": b if not isinstance(b, dict) else "oprit" if b["oprit_la"] else "viu"}
    o["trece"] = bool(x["trece"]) if x["stare"] == "gata" else None
    o["simulare"] = {"n": r["n"], "net_pb": r["net_pb"], "t": r["t"], "ascuns": r["ascuns"], "trece": r["trece"], "pe_activ": (r.get("pe_activ") or {}).get("n", 0)} if x["stare"] == "gata" else None
    return o
