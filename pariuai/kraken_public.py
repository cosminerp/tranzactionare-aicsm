"""Mandatul 15 §2: catalogul public Kraken (Spot + Derivatives), numai citiri publice, biblioteca standard Python 3.10+.

    python -m pariuai.kraken_public --out verificare_kraken.json [--watch-seconds 900] [--country RO]

Surse (fiecare cu starea ei; un răspuns parțial sau o eroare păstrează ultima versiune sănătoasă):
  * AssetPairs — toate combinațiile aclass_base ∈ {currency, tokenized_asset} × execution_venue ∈ {international,
    bitnomial_exchange}; separat, filtrul de țară (country_code, inițial RO);
  * Ticker spot — în loturi; pentru tokenizate cu asset_class=tokenized_asset;
  * Instruments + Tickers (Derivatives v3) — unite după identificatorul oficial, păstrând și contractele fără preț.

Cheia stabilă: bursa | locul de execuție | produsul | codul nativ. Cheia economică (gruparea expunerii) e separată: XBT→BTC,
XDG→DOGE, sufixele xStock („x”, SPV) duse la activul suport. Scadențele diferite rămân contracte distincte. Volumul spot în USD:
v[1] × p[1] pentru perechile în USD; altfel conversie cu un curs contemporan verificat, cu traseul păstrat; fără paritate
presupusă pentru monedele stabile. Numerele nu sunt fixate în cod: fiecare actualizare se compară cu cea anterioară."""
from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request

SPOT = "https://api.kraken.com/0/public"
FUT = "https://futures.kraken.com/derivatives/api/v3"
CLASE_SPOT = ("currency", "tokenized_asset")
LOCURI = ("international", "bitnomial_exchange")
NORMALIZARE = {"XBT": "BTC", "XDG": "DOGE", "XXBT": "BTC", "XXDG": "DOGE"}
COTARI_USD = {"USD", "ZUSD"}
STABILE = {"USDT", "USDC", "DAI", "PYUSD", "USDG", "RLUSD", "TUSD", "USDQ", "EURC", "USD1"}
VERSIUNE = "kraken-public-1"


def _get(url: str, params: dict | None = None, timeout: float = 20.0, incercari: int = 3, fetch=None):
    if fetch is not None:
        return fetch(url, params or {})
    q = ("?" + urllib.parse.urlencode(params)) if params else ""
    err = None
    for i in range(incercari):
        try:
            req = urllib.request.Request(url + q, headers={"User-Agent": "ElectricWallTAI/1.0 (citire publica)"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{url}: {err}")


def norm(cod: str) -> str:
    c = str(cod or "").upper()
    if c in NORMALIZARE:
        return NORMALIZARE[c]
    if len(c) == 4 and c[0] in "XZ" and c[1:] in ("XBT", "XDG", "ETH", "USD", "EUR", "GBP", "CAD", "JPY", "LTC", "XRP", "XLM", "ZEC", "XMR", "ETC", "REP", "MLN"):
        c = c[1:]
    return NORMALIZARE.get(c, c)


def activ_suport(baza: str, clasa: str) -> str:
    """xStock: AAPLx → AAPL; varianta SPV păstrează același activ suport."""
    b = norm(baza)
    if clasa == "tokenized_asset":
        for suf in ("XSPV", "SPV", "X"):
            if b.endswith(suf) and len(b) > len(suf):
                return b[: -len(suf)]
    return b


# ---------------------------------------------------------------- spot
def spot(fetch=None, country: str | None = None) -> dict:
    surse, perechi = {}, {}
    for clasa in CLASE_SPOT:
        for loc in LOCURI:
            k = f"AssetPairs:{clasa}:{loc}"
            try:
                r = _get(f"{SPOT}/AssetPairs", {"aclass_base": clasa, "execution_venue": loc}, fetch=fetch)
                if r.get("error"):
                    raise RuntimeError("; ".join(r["error"]))
                res = r.get("result") or {}
                surse[k] = {"ok": True, "n": len(res)}
                for cod, p in res.items():
                    cheie = f"kraken|{loc}|spot:{clasa}|{cod}"
                    perechi[cheie] = {"cheie": cheie, "bursa": "kraken", "loc": loc, "produs": f"spot:{clasa}", "cod": cod,
                                      "wsname": p.get("wsname"), "baza": p.get("base"), "cotare": p.get("quote"), "clasa": clasa,
                                      "statut": p.get("status", "necunoscut"), "tick": p.get("tick_size"), "lot_zecimale": p.get("lot_decimals"),
                                      "minim": p.get("ordermin"), "cost_minim": p.get("costmin"), "multiplicator": p.get("lot_multiplier"),
                                      "cheie_economica": activ_suport(p.get("base"), clasa), "cotare_norm": norm(p.get("quote"))}
            except Exception as e:  # noqa: BLE001
                surse[k] = {"ok": False, "eroare": str(e)[:300]}
    permise = None
    if country:
        k = f"AssetPairs:country={country}"
        try:
            permise = set()
            for clasa in CLASE_SPOT:
                r = _get(f"{SPOT}/AssetPairs", {"aclass_base": clasa, "country_code": country}, fetch=fetch)
                if r.get("error"):
                    raise RuntimeError("; ".join(r["error"]))
                permise |= {f"spot:{clasa}|{c}" for c in (r.get("result") or {})}
            surse[k] = {"ok": True, "n": len(permise)}
        except Exception as e:  # noqa: BLE001
            surse[k] = {"ok": False, "eroare": str(e)[:300]}
            permise = None
    for p in perechi.values():
        p["permis_tara"] = None if permise is None or p["loc"] != "international" else (f"{p['produs']}|{p['cod']}" in permise)
    # cotații în loturi
    coduri = {}
    for p in perechi.values():
        if p["loc"] == "international":
            coduri.setdefault(p["clasa"], []).append(p["cod"])
    tick = {}
    for clasa, lst in coduri.items():
        for i in range(0, len(lst), 100):
            lot = lst[i:i + 100]
            k = f"Ticker:{clasa}"
            try:
                par = {"pair": ",".join(lot)}
                if clasa == "tokenized_asset":
                    par["asset_class"] = "tokenized_asset"
                r = _get(f"{SPOT}/Ticker", par, fetch=fetch)
                if r.get("error"):
                    raise RuntimeError("; ".join(r["error"]))
                tick.update(r.get("result") or {})
                surse.setdefault(k, {"ok": True, "n": 0})["n"] += len(r.get("result") or {})
            except Exception as e:  # noqa: BLE001
                surse[k] = {"ok": False, "eroare": str(e)[:300]}
    acum = time.time()
    for p in perechi.values():
        t = tick.get(p["cod"])
        if p["loc"] != "international" or not t:
            p["cotatie"] = None
            continue
        bid = float(t["b"][0]) if t.get("b") else None
        ask = float(t["a"][0]) if t.get("a") else None
        vwap = float(t["p"][1]) if t.get("p") else None
        p["cotatie"] = {"bid": bid, "ask": ask, "bid_cant": float(t["b"][2]) if t.get("b") and len(t["b"]) > 2 else None,
                        "ask_cant": float(t["a"][2]) if t.get("a") and len(t["a"]) > 2 else None,
                        "ultim": float(t["c"][0]) if t.get("c") else None, "vol_baza_24h": float(t["v"][1]) if t.get("v") else None,
                        "vwap_24h": vwap, "receptie_utc": acum, "bilaterala": bool(bid and ask and ask >= bid > 0)}
    volum_usd(perechi)
    return {"perechi": perechi, "surse": surse}


def volum_usd(perechi: dict) -> None:
    """Volumul pe 24 h în USD: v[1] × p[1] pentru cotarea în USD; altfel × cursul contemporan cotare→USD (VWAP 24 h al perechii
    cotare/USD), cu traseul conversiei. Fără curs verificat: necunoscut (stabilele NU se presupun la paritate)."""
    curs = {}
    for p in perechi.values():
        c = p.get("cotatie") or {}
        if p["loc"] == "international" and norm(p["cotare"]) == "USD" and c.get("vwap_24h"):
            curs.setdefault(norm(p["baza"]), (c["vwap_24h"], p["cod"]))
    for p in perechi.values():
        c = p.get("cotatie") or {}
        if not c.get("vol_baza_24h") or not c.get("vwap_24h"):
            p["vol_usd_24h"], p["conversie"] = None, "fără volum sau preț"
            continue
        v = c["vol_baza_24h"] * c["vwap_24h"]
        q = norm(p["cotare"])
        if q == "USD":
            p["vol_usd_24h"], p["conversie"] = v, "direct (cotare în USD)"
        elif q in curs:
            p["vol_usd_24h"], p["conversie"] = v * curs[q][0], f"× {q}/USD (VWAP 24 h, {curs[q][1]})"
        else:
            p["vol_usd_24h"], p["conversie"] = None, f"fără curs verificat {q}/USD (nu se presupune paritate)"


# ---------------------------------------------------------------- derivate
def derivate(fetch=None) -> dict:
    surse, out = {}, {}
    try:
        r = _get(f"{FUT}/instruments", fetch=fetch)
        ins = r.get("instruments") or []
        surse["Instruments"] = {"ok": r.get("result") == "success", "n": len(ins)}
    except Exception as e:  # noqa: BLE001
        ins = []
        surse["Instruments"] = {"ok": False, "eroare": str(e)[:300]}
    try:
        r = _get(f"{FUT}/tickers", fetch=fetch)
        tk = {t.get("symbol"): t for t in (r.get("tickers") or [])}
        surse["Tickers"] = {"ok": r.get("result") == "success", "n": len(tk)}
    except Exception as e:  # noqa: BLE001
        tk = {}
        surse["Tickers"] = {"ok": False, "eroare": str(e)[:300]}
    acum_ms = int(time.time() * 1000)
    for i in ins:
        sym = i.get("symbol")
        t = tk.get(sym) or {}
        tip = str(i.get("type") or "").lower()
        ltt = i.get("lastTradingTime")
        exp_ms = None
        if ltt:
            try:
                from datetime import datetime
                exp_ms = int(datetime.fromisoformat(str(ltt).replace("Z", "+00:00")).timestamp() * 1000)
            except Exception:  # noqa: BLE001
                exp_ms = None
        if sym and str(sym).lower().startswith(("in_", "rr_")) or "index" in tip:
            clasa = "indice_informativ"
        elif exp_ms is not None and exp_ms < acum_ms:
            clasa = "expirat"
        elif t.get("suspended") or i.get("tradeable") is False:
            clasa = "suspendat"
        elif exp_ms is not None:
            clasa = "scadenta"
        elif "flexible" in tip or str(t.get("tag", "")).lower() == "perpetual" or str(sym).upper().startswith("PF_"):
            clasa = "perpetuu"
        else:
            clasa = "necunoscut"
        baza = i.get("base") or str(i.get("underlying") or sym).split("_")[-1][:-3]
        cheie = f"kraken|derivatives|{clasa}|{sym}"
        bid, ask = t.get("bid"), t.get("ask")
        out[cheie] = {"cheie": cheie, "bursa": "kraken", "loc": "derivatives", "produs": clasa, "cod": sym, "tip": i.get("type"),
                      "clasa": clasa, "statut": "suspendat" if clasa == "suspendat" else ("tranzactionabil" if i.get("tradeable") else "netranzactionabil"),
                      "cheie_economica": norm(baza), "cotare_norm": norm(i.get("quote") or "USD"), "tick": i.get("tickSize"),
                      "multiplicator": i.get("contractSize"), "precizie_cantitate": i.get("contractValueTradePrecision"),
                      "expirare_ms": exp_ms, "marja": i.get("marginLevels"), "permis_tara": None,
                      "cotatie": None if not t else {"bid": bid, "ask": ask, "bid_cant": t.get("bidSize"), "ask_cant": t.get("askSize"),
                                                     "ultim": t.get("last"), "vol_usd_24h": t.get("volumeQuote"),
                                                     "moneda_volum": "USD" if norm(i.get("quote") or "USD") == "USD" else None,
                                                     "finantare": t.get("fundingRate"), "marcaj": t.get("markPrice"),
                                                     "bilaterala": bool(bid and ask and float(ask) >= float(bid) > 0),
                                                     "receptie_utc": time.time()},
                      "vol_usd_24h": t.get("volumeQuote") if norm(i.get("quote") or "USD") == "USD" else None}
    # contractele cu cotație dar fără instrument (păstrate, nu ignorate)
    for sym, t in tk.items():
        if not any(v["cod"] == sym for v in out.values()):
            cheie = f"kraken|derivatives|necunoscut|{sym}"
            out[cheie] = {"cheie": cheie, "bursa": "kraken", "loc": "derivatives", "produs": "necunoscut", "cod": sym, "clasa": "necunoscut",
                          "statut": "fara_instrument", "cheie_economica": norm(str(t.get("pair", sym)).split(":")[0]), "cotatie": None}
    return {"contracte": out, "surse": surse}


def descopera(fetch=None, country: str | None = "RO") -> dict:
    s = spot(fetch, country)
    d = derivate(fetch)
    toate = {**s["perechi"], **d["contracte"]}
    surse = {**s["surse"], **d["surse"]}
    complet = all(v.get("ok") for v in surse.values())
    num = {}
    for v in toate.values():
        k = f"{v['loc']}:{v['produs']}"
        num[k] = num.get(k, 0) + 1
    bil = sum(1 for v in toate.values() if (v.get("cotatie") or {}).get("bilaterala"))
    econ = {v["cheie_economica"] for v in toate.values() if v["loc"] != "bitnomial_exchange"}
    return {"versiune": VERSIUNE, "ts": int(time.time() * 1000), "complet": complet, "surse": surse, "numarari": num,
            "total_chei": len(toate), "cu_cotatie_bilaterala": bil, "chei_economice": len(econ), "instrumente": toate}


def diferente(vechi: dict | None, nou: dict) -> dict:
    if not vechi:
        return {"noi": len(nou["instrumente"]), "disparute": 0, "statut_schimbat": 0}
    a, b = vechi["instrumente"], nou["instrumente"]
    return {"noi": sorted(set(b) - set(a))[:200], "disparute": sorted(set(a) - set(b))[:200],
            "statut_schimbat": [{"cheie": k, "de": a[k].get("statut"), "la": b[k].get("statut")} for k in set(a) & set(b)
                                if a[k].get("statut") != b[k].get("statut")][:200]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Catalogul public Kraken (numai citiri publice)")
    ap.add_argument("--out", default="verificare_kraken.json")
    ap.add_argument("--country", default="RO")
    ap.add_argument("--watch-seconds", type=int, default=0)
    a = ap.parse_args(argv)
    vechi = None
    while True:
        nou = descopera(country=a.country)
        nou["diferente"] = diferente(vechi, nou)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in nou.items() if k != "instrumente"} | {"instrumente_esantion": dict(list(nou["instrumente"].items())[:50])},
                      f, ensure_ascii=False, indent=1)
        print(json.dumps({"total": nou["total_chei"], "numarari": nou["numarari"], "complet": nou["complet"]}, ensure_ascii=False))
        if not a.watch_seconds:
            return nou
        vechi = nou if nou["complet"] else vechi
        time.sleep(a.watch_seconds)


if __name__ == "__main__":
    main()
