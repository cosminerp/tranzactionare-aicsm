"""Știri: ora publicării, a recepției și a reviziei pentru fiecare articol, pe fiecare sursă (S5 = mandatul 06 §3 P3).

Culoarul Știri, rularea 36 (11.12.2026). De ce:
- Fluxurile nu păstrau decât O oră pe titlu (`published` SAU `updated`, deci o oră de revizie putea trece drept oră de
  publicare), iar un articol revizuit (același URL, titlu nou sau oră nouă) intra în `news` ca știre nouă, cu ora de
  acum. Pe copia din 10.12 (3.439 de rânduri din `news`, 3,5 zile): **170 de rânduri (4,9%) sunt versiuni ulterioare
  ale unui articol deja recepționat** (aceeași sursă și același URL), 148 cu titlu schimbat, 22 cu același titlu în
  altă zi; 149 au intrat ca știri proaspete (ora de disponibilitate = recepția), la o mediană de 3,05 h după prima
  versiune (p90 17,5 h); Investing.com 89, Yahoo 26, CNBC 20, MarketWatch 11, Cointelegraph 9. 40 dintre cele din
  primele 24 h porneau, în gruparea actuală (`stiri_poveste`), o poveste NOUĂ: „relatarea ulterioară” arăta ca o știre
  nouă. La Investing.com ora din flux se mută la fiecare revizie: „ora publicării” e de fapt ora ultimei revizii.
- Mandatul 06 §3 P3: „cu oră de publicare, recepție și revizie… antrenează diferența dintre știrea care precedă
  mișcarea și relatarea ulterioară; deduplică înainte de inferență”.

Ce face (numai observație; influența pe ordine = 0: `news`, tonul, gruparea și vocea știri rămân neschimbate):
- `stiri_surse.parseaza` păstrează pe fiecare titlu din fluxurile RSS/Atom ora publicării (`pub_flux`, numai câmpul
  `published`), ora reviziei (`rev_flux`: `updated` / `dc:modified`, numai dacă fluxul o dă cu adevărat — feedparser
  întoarce altfel `published` sub numele `updated`) și identificatorul articolului (`ghid`).
- `Registru.observa`: fiecare articol (sursă + ghid sau URL normalizat) are versiuni numerotate în `stiri_versiuni`
  (numai adăugare): versiunea 1 = prima recepție (imuabilă; pentru titlurile văzute înainte de instalare, `first_seen`
  din `stiri_vazute`), apoi o versiune nouă la fiecare titlu schimbat („titlu”), oră de revizie nouă („ora_rev”) sau
  oră de publicare mutată cu ≥ 1 min („ora_pub”). Prima citire după o pornire la rece e marcată „arhivă” (ora
  recepției nu e sigură).
- `id_prima_versiune`: pentru un id din `news`, id-ul primei versiuni a aceluiași articol (deduplicarea pe articol,
  de folosit de U2 / `stiri_poveste` după dovadă; azi nu e consumat).
- `raport` → `rapoarte/stiri_ore.json` (cel mult o dată la RAPORT_S): pe fiecare sursă — câmpurile de oră prezente,
  latența publicare → recepție, reviziile pe tip, decalajul reviziei, reviziile care au intrat în `news` ca știri noi;
  plus retro pe `news` (7 zile, după URL): versiunile ulterioare, câte au intrat live și câte porneau o poveste nouă.
"""
from __future__ import annotations

import json
import os
import re
import statistics
import time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

VERSIUNE = "stiri-ore-1"
TABEL = "stiri_versiuni"
FEREASTRA_MS = 7 * 24 * 3_600_000  # articolele urmărite (cache) și fereastra retro
PRAG_ORA_MS = 60_000               # o oră de publicare / revizie mutată cu mai puțin de 1 min nu e revizie
REVIZIE_MAX_MS = 24 * 3_600_000    # peste 24 h, același URL cu titlu nou e de regulă o rubrică (ex. „what happened today”)
RAPORT_S = 900
RAPORT_NUME = "stiri_ore.json"

_TRACKERI = ("utm_", "fbclid", "gclid", "mc_cid", "mc_eid", ".tsrc", "guccounter", "ncid", "yptr", "cmpid", "taid")


def norm_titlu(t: str) -> str:
    """Aceeași normalizare ca `news._id`: un titlu schimbat aici = un id nou în `news` (în aceeași zi)."""
    s = re.sub(r"[^a-z0-9 ]", "", str(t or "").lower())
    return re.sub(r"\s+", " ", s).strip()


def norm_url(u: str) -> str:
    """URL comparabil: fără fragment, fără parametri de urmărire, gazda fără „www.”, https, fără „/” final."""
    u = str(u or "").strip()
    if not u:
        return ""
    try:
        p = urlsplit(u)
    except ValueError:
        return u.lower()
    if not p.netloc:
        return u.lower()
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not k.lower().startswith(_TRACKERI)]
    gazda = p.netloc.lower()
    if gazda.startswith("www."):
        gazda = gazda[4:]
    return urlunsplit(("https", gazda, p.path.rstrip("/") or "/", urlencode(q), ""))


def grup_sursa(s: str) -> str:
    """Bing / GDELT au sursa pe domeniu, Yahoo pe grup: în raport, o singură linie pe fiecare."""
    s = str(s or "")
    for p in ("Bing ", "GDELT "):
        if s.startswith(p):
            return p.strip()
    if s.startswith("Yahoo Finance"):
        return "Yahoo Finance"
    if "." in s and " " not in s and s not in _nume_rss():
        return "Domenii (arhiva GDELT)"  # arhiva veche: sursa = domeniul (ex. „cnbc.com”)
    return s


@lru_cache(maxsize=1)
def _nume_rss() -> frozenset:
    try:
        from .stiri_surse import SURSE
        return frozenset(n for n, *_ in SURSE)
    except Exception:  # noqa: BLE001
        return frozenset()


def _articol_id(sursa: str, cheie: str) -> str:
    import hashlib
    return hashlib.sha1(f"{sursa}|{cheie}".encode("utf-8", "replace")).hexdigest()[:16]


def _int(x):
    try:
        return int(x) if x is not None else None
    except (TypeError, ValueError):
        return None


def creeaza(store):
    store.execute(f"CREATE TABLE IF NOT EXISTS {TABEL} (sursa TEXT, articol TEXT, versiune INTEGER, id_stire TEXT, "
                  "titlu TEXT, ghid TEXT, url TEXT, pub_ts INTEGER, rev_ts INTEGER, receptie_ts INTEGER, tip TEXT, "
                  "arhiva INTEGER, cheie TEXT, versiune_cod TEXT, PRIMARY KEY (sursa, articol, versiune))")
    store.execute(f"CREATE INDEX IF NOT EXISTS {TABEL}_receptie ON {TABEL} (receptie_ts)")
    store.execute(f"CREATE INDEX IF NOT EXISTS {TABEL}_id ON {TABEL} (id_stire)")


class Registru:
    """Versiunile articolelor din ultimele FEREASTRA_MS, în memorie; scrierea în `stiri_versiuni` (numai adăugare)."""

    def __init__(self):
        self.incarcat = False
        self.art = {}       # (sursa, articol) -> dict(k, titlu_n, pub, rev, id1, rec1, rec_ult)
        self.index = {}     # (sursa, "g:"+ghid | "u:"+url | "t:"+titlu) -> articol
        self.ultim_raport = 0.0
        self.stat = {"observate": 0, "articole_noi": 0, "versiuni_noi": 0, "de_la": int(time.time() * 1000)}

    # ---------- încărcarea după repornire ----------
    def incarca(self, store, now_ms: int):
        creeaza(store)
        rows = store.query(f"SELECT sursa, articol, versiune, id_stire, titlu, ghid, url, pub_ts, rev_ts, receptie_ts "
                           f"FROM {TABEL} WHERE articol IN (SELECT articol FROM {TABEL} WHERE versiune=1 AND "
                           f"receptie_ts >= ?) ORDER BY sursa, articol, versiune", (int(now_ms) - FEREASTRA_MS,))
        for sursa, art, k, nid, titlu, ghid, url, pub, rev, rec in rows:
            a = self.art.get((sursa, art))
            if a is None or int(k) == 1:
                a = {"k": int(k), "titlu_n": norm_titlu(titlu), "pub": _int(pub), "rev": _int(rev), "id1": nid,
                     "rec1": _int(rec), "rec_ult": _int(rec)}
                self.art[(sursa, art)] = a
            if int(k) >= a["k"]:
                a.update({"k": int(k), "titlu_n": norm_titlu(titlu), "pub": _int(pub), "rev": _int(rev),
                          "rec_ult": _int(rec)})
            for ch in self._chei(ghid, url, titlu):
                self.index[(sursa, ch)] = art
        self.incarcat = True

    @staticmethod
    def _chei(ghid, url, titlu) -> list:
        out = []
        if ghid:
            out.append("g:" + str(ghid).strip()[:300])
        u = norm_url(url)
        if u:
            out.append("u:" + u[:400])
        if not out:
            out.append("t:" + norm_titlu(titlu)[:300])
        return out

    # ---------- observarea unui lot citit ----------
    def observa(self, store, items, now_ms: int = None, live: bool = True) -> dict:
        """Pentru fiecare titlu citit acum: articol nou (versiunea 1) sau versiune nouă a unui articol cunoscut.
        Nu schimbă itemii pentru `news` (doar adaugă câmpuri `s5_*`, neconsumate)."""
        from .news import _id
        now = int(now_ms or time.time() * 1000)
        if not self.incarcat:
            self.incarca(store, now)
        noi_art, randuri = [], []
        for it in items or ():
            titlu = str(it.get("title") or "").strip()
            if not titlu:
                continue
            self.stat["observate"] += 1
            sursa = str(it.get("source", ""))[:80]
            are_pub = "pub_flux" in it  # numai fluxurile RSS/Atom (stiri_surse.parseaza) dau ora publicării separat
            pub = _int(it.get("pub_flux")) if are_pub else _int(it.get("ts"))
            rev = _int(it.get("rev_flux"))
            nid = _id(titlu, min(int(it.get("ts") or now), now))
            ghid, url = str(it.get("ghid") or ""), str(it.get("url") or "")
            chei = self._chei(ghid, url, titlu)
            art = next((self.index[(sursa, c)] for c in chei if (sursa, c) in self.index), None)
            arhiva = int(bool(it.get("prima_citire")) and not it.get("continuare"))
            tn = norm_titlu(titlu)
            if art is None:
                art = _articol_id(sursa, chei[0])
                for c in chei:
                    self.index[(sursa, c)] = art
                if (sursa, art) in self.art:  # același articol, alte chei (ex. ghid nou, același URL)
                    continue
                a = {"k": 1, "titlu_n": tn, "pub": pub, "rev": rev, "id1": nid, "rec1": now, "rec_ult": now}
                self.art[(sursa, art)] = a
                noi_art.append((sursa, art, nid))
                randuri.append([sursa, art, 1, nid, titlu[:300], ghid[:300], norm_url(url)[:400], pub, rev, now,
                                "prima", arhiva, str(it.get("cheie") or "")[:200], VERSIUNE])
                it["s5_versiune"], it["s5_prima_receptie"] = 1, now
                continue
            for c in chei:  # o cheie nouă a aceluiași articol (ex. URL schimbat, același ghid)
                self.index.setdefault((sursa, c), art)
            a = self.art.get((sursa, art))
            if a is None:
                continue
            tip = ""
            if tn != a["titlu_n"]:
                tip = "titlu"
            elif rev is not None and ((a["rev"] is not None and rev - a["rev"] >= PRAG_ORA_MS) or
                                      (a["rev"] is None and pub is not None and rev - pub >= PRAG_ORA_MS)):
                tip = "ora_rev"  # fluxul dă o oră de revizie nouă (după cea știută sau, prima dată, după publicare)
            elif are_pub and pub is not None and a["pub"] is not None and abs(pub - a["pub"]) >= PRAG_ORA_MS:
                tip = "ora_pub"  # aceeași știre, ora „publicării” mutată: fluxul dă de fapt ora reviziei
            if not tip:
                if rev is not None and a["rev"] is None:
                    a["rev"] = rev  # revizia egală cu publicarea: nu e o versiune nouă
                it["s5_versiune"], it["s5_prima_receptie"] = a["k"], a["rec1"]
                continue
            a.update({"k": a["k"] + 1, "titlu_n": tn, "pub": pub if pub is not None else a["pub"],
                      "rev": rev if rev is not None else a["rev"], "rec_ult": now})
            randuri.append([sursa, art, a["k"], nid, titlu[:300], ghid[:300], norm_url(url)[:400], pub, rev, now, tip,
                            arhiva, str(it.get("cheie") or "")[:200], VERSIUNE])
            it["s5_versiune"], it["s5_prima_receptie"] = a["k"], a["rec1"]
            if nid != a["id1"]:
                it["s5_revizie_a"] = a["id1"]
        # prima recepție a titlurilor văzute înainte de registru (instalarea): `first_seen` din `stiri_vazute`
        if noi_art:
            fs = _first_seen(store, [(n, s) for s, _, n in noi_art])
            for r in randuri:
                if r[2] == 1:
                    f = fs.get((r[3], r[0]))
                    if f is not None and f < r[9]:
                        r[9] = f
                        self.art[(r[0], r[1])]["rec1"] = f
                        self.art[(r[0], r[1])]["rec_ult"] = f
                        r[11] = 0  # ora reală a primei recepții, nu arhivă
        if randuri:
            store.executemany(f"INSERT OR IGNORE INTO {TABEL} VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              [tuple(r) for r in randuri])
        nv = sum(1 for r in randuri if r[2] > 1)
        self.stat["articole_noi"] += len(randuri) - nv
        self.stat["versiuni_noi"] += nv
        return {"articole_noi": len(randuri) - nv, "versiuni_noi": nv}


def _first_seen(store, perechi) -> dict:
    out = {}
    try:
        ids = sorted({p[0] for p in perechi})
        for i in range(0, len(ids), 400):
            part = ids[i:i + 400]
            for nid, sursa, fs in store.query(f"SELECT id, sursa, first_seen FROM stiri_vazute WHERE id IN "
                                              f"({','.join('?' * len(part))})", part):
                if fs is not None:
                    k = (nid, sursa)
                    out[k] = min(int(fs), out.get(k, int(fs)))
    except Exception:  # noqa: BLE001 — baza fără `stiri_vazute`: prima recepție = acum
        pass
    return out


def id_prima_versiune(store, ids) -> dict:
    """id din `news` -> id-ul primei versiuni a aceluiași articol, numai pentru id-urile care sunt revizii (versiune > 1
    cu alt id). Deduplicarea pe articol, înaintea modelelor; azi nu e folosită la decizii."""
    out = {}
    ids = [str(x) for x in ids or ()]
    try:
        for i in range(0, len(ids), 400):
            part = ids[i:i + 400]
            rows = store.query(f"SELECT v.id_stire, p.id_stire FROM {TABEL} v JOIN {TABEL} p ON p.sursa=v.sursa AND "
                               f"p.articol=v.articol AND p.versiune=1 WHERE v.versiune > 1 AND v.id_stire IN "
                               f"({','.join('?' * len(part))})", part)
            for nid, id1 in rows:
                if nid != id1:
                    out[nid] = id1
    except Exception:  # noqa: BLE001
        pass
    return out


def _med(x, scala=1.0, z=2):
    x = [v for v in x if v is not None]
    return round(statistics.median(x) / scala, z) if x else None


def _p90(x, scala=1.0, z=2):
    x = sorted(v for v in x if v is not None)
    return round(x[min(len(x) - 1, int(0.9 * len(x)))] / scala, z) if x else None


def raport_registru(store, now_ms: int) -> dict:
    """Pe sursă (Bing / GDELT / Yahoo într-o linie): câmpurile de oră, latența, reviziile, reviziile intrate ca știri."""
    t0 = int(now_ms) - FEREASTRA_MS
    rows = store.query(f"SELECT sursa, articol, versiune, id_stire, pub_ts, rev_ts, receptie_ts, tip, arhiva FROM {TABEL} "
                       f"WHERE articol IN (SELECT articol FROM {TABEL} WHERE versiune=1 AND receptie_ts >= ?)", (t0,))
    v1 = {}
    for s, a, k, nid, pub, rev, rec, tip, arh in rows:
        if int(k) == 1:
            v1[(s, a)] = (nid, _int(rec))
    ids_rev = sorted({r[3] for r in rows if int(r[2]) > 1 and r[3] != v1.get((r[0], r[1]), (None,))[0]})
    in_news = {}
    for i in range(0, len(ids_rev), 400):
        part = ids_rev[i:i + 400]
        for nid, av, rc in store.query(f"SELECT id, avail_ts, received_ts FROM news WHERE id IN "
                                       f"({','.join('?' * len(part))})", part):
            in_news[nid] = (_int(av), _int(rc))
    pe = defaultdict(lambda: {"articole": 0, "arhiva": 0, "cu_pub": 0, "cu_rev": 0, "versiuni": 0,
                              "revizii": Counter(), "articole_revizuite": set(), "lat": [], "dec": [],
                              "rev_minus_pub": [], "ca_stire_noua": 0, "ca_stire_noua_live": 0})
    for s, a, k, nid, pub, rev, rec, tip, arh in rows:
        g = pe[grup_sursa(s)]
        g["versiuni"] += 1
        pub, rev, rec = _int(pub), _int(rev), _int(rec)
        if rev is not None:
            g["cu_rev"] += 1
            if pub is not None and abs(rev - pub) >= PRAG_ORA_MS:
                g["rev_minus_pub"].append(rev - pub)
        if int(k) == 1:
            g["articole"] += 1
            g["arhiva"] += int(arh or 0)
            if pub is not None:
                g["cu_pub"] += 1
                if not arh and rec is not None:
                    g["lat"].append(rec - pub)
            continue
        g["revizii"][tip] += 1
        g["articole_revizuite"].add(a)
        id1, rec1 = v1.get((s, a), (None, None))
        if rec is not None and rec1 is not None:
            g["dec"].append(rec - rec1)
        if nid != id1 and nid in in_news:
            av, rc = in_news[nid]
            if rc is not None and rec1 is not None and rc >= rec1:
                g["ca_stire_noua"] += 1
                g["ca_stire_noua_live"] += int(av is not None and av == rc)
    surse = []
    for nume, g in pe.items():
        n = max(1, g["articole"])
        surse.append({
            "sursa": nume, "articole": g["articole"], "arhiva": g["arhiva"], "versiuni": g["versiuni"],
            "cu_ora_publicarii_pct": round(100.0 * g["cu_pub"] / n, 1),
            "cu_ora_reviziei_versiuni": g["cu_rev"],
            "latenta_publicare_receptie_min": {"mediana": _med(g["lat"], 60_000.0, 1), "p90": _p90(g["lat"], 60_000.0, 1),
                                               "n": len(g["lat"])},
            "revizii": dict(g["revizii"]), "articole_revizuite": len(g["articole_revizuite"]),
            "articole_revizuite_pct": round(100.0 * len(g["articole_revizuite"]) / n, 2),
            "decalaj_revizie_h": {"mediana": _med(g["dec"], 3_600_000.0), "p90": _p90(g["dec"], 3_600_000.0)},
            "revizie_dupa_publicare_h": _med(g["rev_minus_pub"], 3_600_000.0),
            "revizii_intrate_ca_stiri_noi": g["ca_stire_noua"], "dintre_care_live": g["ca_stire_noua_live"],
        })
    surse.sort(key=lambda r: (-r["articole_revizuite"], -r["articole"], r["sursa"]))
    tot = {k: sum(r[k] for r in surse) for k in ("articole", "arhiva", "versiuni", "articole_revizuite",
                                                 "revizii_intrate_ca_stiri_noi", "dintre_care_live")}
    tot["revizii"] = dict(sum((Counter(r["revizii"]) for r in surse), Counter()))
    tot["surse"] = len(surse)
    tot["surse_cu_ora_reviziei"] = sum(1 for r in surse if r["cu_ora_reviziei_versiuni"] > 0)
    tot["surse_cu_ora_publicarii"] = sum(1 for r in surse if r["cu_ora_publicarii_pct"] > 0)
    return {"total": tot, "surse": surse}


def retro_news(store, now_ms: int, zile: int = 7) -> dict:
    """Din `news` (după URL, fără registru): articolele cu mai multe id-uri = versiuni ulterioare intrate ca știri.
    Câte au intrat live, după cât timp, câte au ora din flux mutată și câte porneau o poveste nouă (`stiri_poveste`)."""
    t0 = int(now_ms) - zile * 24 * 3_600_000
    rows = store.query("SELECT id, ts, title, source, url, symbols, avail_ts, received_ts FROM news WHERE received_ts >= ? "
                       "AND received_ts <= ? ORDER BY avail_ts, id", (t0, int(now_ms)))
    g = defaultdict(list)
    for r in rows:
        u = norm_url(r[4])
        if u:
            g[(grup_sursa(r[3]), u)].append(r)
    ulterioare, per = [], Counter()
    for (sg, _), v in g.items():
        if len({x[0] for x in v}) < 2:
            continue
        v = sorted(v, key=lambda x: (x[7] or 0, x[0]))
        for x in v[1:]:
            if x[0] == v[0][0]:
                continue
            ulterioare.append((sg, v[0], x))
            per[sg] += 1
    pov = {}
    try:
        from .stiri_poveste import grupare
        gr = grupare([r[0] for r in rows], [r[6] for r in rows], [r[2] for r in rows], [r[5] for r in rows])
        pov = dict(zip([r[0] for r in rows], gr["pov"]))
    except Exception:  # noqa: BLE001
        pov = {}
    titlu = sum(1 for _, a, b in ulterioare if norm_titlu(a[2]) != norm_titlu(b[2]))
    live = sum(1 for _, a, b in ulterioare if b[6] is not None and b[6] == b[7])
    dec = [(b[7] - a[7]) for _, a, b in ulterioare if a[7] is not None and b[7] is not None]
    ora_mutata = sum(1 for _, a, b in ulterioare if a[1] is not None and b[1] is not None and abs(b[1] - a[1]) >= PRAG_ORA_MS)
    sub24 = [(a, b) for _, a, b in ulterioare if a[7] is not None and b[7] is not None and b[7] - a[7] <= REVIZIE_MAX_MS]
    poveste_noua = sum(1 for a, b in sub24 if pov and pov.get(b[0]) == b[0])
    unita_v1 = sum(1 for a, b in sub24 if pov and pov.get(b[0]) == pov.get(a[0]))
    exemple = [{"sursa": sg, "v1": a[2][:120], "vk": b[2][:120], "dupa_h": round((b[7] - a[7]) / 3_600_000.0, 2)}
               for sg, a, b in ulterioare[-5:] if a[7] is not None and b[7] is not None]
    return {
        "zile": zile, "randuri_news": len(rows), "articole_cu_url": len(g),
        "articole_cu_mai_multe_versiuni": sum(1 for v in g.values() if len({x[0] for x in v}) > 1),
        "versiuni_ulterioare": len(ulterioare),
        "versiuni_ulterioare_pct": round(100.0 * len(ulterioare) / max(1, len(rows)), 2),
        "cu_titlu_schimbat": titlu, "acelasi_titlu_alta_zi": len(ulterioare) - titlu,
        "intrate_live": live, "ora_din_flux_mutata": ora_mutata,
        "decalaj_h": {"mediana": _med(dec, 3_600_000.0), "p90": _p90(dec, 3_600_000.0)},
        "in_24h": len(sub24), "in_24h_poveste_noua": poveste_noua, "in_24h_unite_cu_v1": unita_v1,
        "pe_sursa": dict(per.most_common(12)), "exemple": exemple,
    }


def raport(store, now_ms: int = None) -> dict:
    now = int(now_ms or time.time() * 1000)
    t = time.time()
    rap = {"versiune": VERSIUNE, "as_of": now, "registru": raport_registru(store, now)}
    try:
        rap["retro_news"] = retro_news(store, now)
    except Exception as e:  # noqa: BLE001
        rap["retro_news"] = {"eroare": repr(e)[:200]}
    rap["durata_ms"] = int((time.time() - t) * 1000)
    rap["nota"] = ("versiunea 1 = prima recepție (imuabilă); titlu / ora_rev / ora_pub = revizii ale aceluiași articol "
                   "(sursă + ghid sau URL). Numai observație: `news`, gruparea și vocea știri nu folosesc registrul.")
    return rap


def dosar_rapoarte(store):
    """rapoarte/ numai pentru baza reală a aplicației (…\\date\\memorie.db din proiect); altfel None (teste)."""
    p = Path(getattr(store, "path", "") or "").resolve()
    proiect = Path(__file__).resolve().parents[1]
    if p.name != "memorie.db" or p.parent.name != "date" or p.parent.parent != proiect:
        return None
    return proiect / "rapoarte"


def scrie_raport(store, dosar, now_ms: int = None) -> Path | None:
    d = Path(dosar)
    d.mkdir(parents=True, exist_ok=True)
    f, tmp = d / RAPORT_NUME, d / (RAPORT_NUME + ".tmp")
    tmp.write_text(json.dumps(raport(store, now_ms), ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, f)
    return f


def pas(store, registru: Registru, items, live: bool = True, now_ms: int = None, rapoarte=None,
        fortat: bool = False) -> dict:
    """Din `news.collect`, după `ingest`: observă lotul; raportul cel mult o dată la RAPORT_S (numai pe baza reală
    sau cu `rapoarte` dat)."""
    now = int(now_ms or time.time() * 1000)
    st = registru.observa(store, items, now, live=live)
    d = rapoarte if rapoarte is not None else dosar_rapoarte(store)
    if d is not None and (fortat or now / 1000.0 - registru.ultim_raport >= RAPORT_S):
        registru.ultim_raport = now / 1000.0
        try:
            st["raport"] = str(scrie_raport(store, d, now))
        except Exception as e:  # noqa: BLE001
            st["raport_eroare"] = repr(e)[:200]
    return st
