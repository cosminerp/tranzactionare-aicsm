r"""Sondă de 5 minute: fluxul Kraken nou lângă cel vechi, cu codul care ar intra în motor. Numai citire de date publice: fără chei, fără ordine,
fără aplicație, fără baza ei. Se pun amândouă în D:\AITrading_lucru\modele\: sonda_flux.py și wsfeed_nou.py (pariuai/wsfeed.py de pe ramură).
    {"script": "sonda_flux.py", "python": "sistem", "args": [], "timeout_min": 10, "resursa": "sonda", "descriere": "Sondă flux Kraken nou"}
Rezultatul: D:\AITrading_lucru\lucrari\sonda_flux.json (câmpul `verdict` pe scurt; `mostre` = primele mesaje de fiecare fel, exact cum au venit)."""
import argparse
import collections
import importlib.util
import json
import os
import re
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

REST = "https://futures.kraken.com/derivatives/api/v3/tickers"
num = lambda x: float(x) if x not in (None, "") else None


def procente(L, *p):
    L = sorted(L)
    return {f"p{k}": round(L[min(len(L) - 1, int(k / 100 * len(L)))], 4) for k in p} | {"max": round(L[-1], 4), "n": len(L)} if L else None


def citeste_rest(url):
    """Aceeași formă ca `KrakenExchange.tickers`, dar pe codul Kraken (PF_…)."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "sonda"}), timeout=20) as r:
        d = json.loads(r.read())
    primit, out = time.time(), {}
    for t in d.get("tickers") or []:
        s, last = t.get("symbol") or "", num(t.get("last"))
        if not s.startswith("PF_") or t.get("suspended") or not last:
            continue
        mark, fr, b, a = num(t.get("markPrice")) or last, num(t.get("fundingRate")), num(t.get("bid")), num(t.get("ask"))
        out[s] = {"bid": b, "ask": a, "bid_size": t.get("bidSize"), "ask_size": t.get("askSize"), "last": last, "mark": mark, "funding": (fr or 0.0) / mark, "funding_cunoscut": fr is not None,
                  "oi": num(t.get("openInterest")) or 0.0, "vol24": num(t.get("volumeQuote")) or 0.0, "ts_primit": primit}
    return out


class Contor:
    """Numără mesajele unui flux, fără să le schimbe drumul."""
    def __init__(self, f):
        self.f, self.n, self.octeti, self.cpu, self.fel, self.mostre, self.chei = f, 0, 0, 0.0, collections.Counter(), {}, collections.Counter()
        self.schimbari, self._ult, self.inceput, self.acoperire = collections.Counter(), {}, time.time(), {}
        f._on_message, self.bun = self._mesaj, f._on_message

    def _mesaj(self, m, primit=None):
        self.n += 1
        self.octeti += len(m)
        cap = m[:90].decode("utf-8", "replace") if isinstance(m, bytes) else m[:90]
        g = re.findall(r'"(?:channel|feed|event|method|type)"\s*:\s*"(\w+)"', cap)
        fel = "/".join(g[:2]) or "altul"
        self.fel[fel] += 1
        if fel not in self.mostre or b'"success":false' in (m if isinstance(m, bytes) else m.encode()):
            self.mostre.setdefault(fel if fel not in self.mostre else fel + " (refuz)", (m if isinstance(m, str) else m.decode("utf-8", "replace"))[:1500])
        if fel.startswith("ticker") and self.f.nou and self.n % 5 == 0:                      # ce s-a schimbat într-un mesaj, pe o cincime din ele
            try:
                for x in json.loads(m)["data"]:
                    self.chei.update(x.keys())
            except Exception:  # noqa: BLE001
                pass
        self.bun(m, primit)
        self.cpu = time.thread_time()                                                        # tot firul fluxului, cu biblioteca WebSocket cu tot

    def rezumat(self, durata):
        return {"mesaje_pe_s": round(self.n / durata, 1), "kb_pe_s": round(self.octeti / durata / 1024, 1), "procesor_pct": round(100 * self.cpu / durata, 2), "pe_feluri": dict(self.fel.most_common(12)),
                "acoperire_s": self.acoperire, "stare": self.f.status(), "chei_ticker": dict(self.chei)}


def explorare(url, id_, sec, R):
    """Două conexiuni separate, pe piața cea mai mare: tickerul cu `event_trigger: bbo` (documentat numai la spot) și fără el. Câte mesaje vin și
    ce se schimbă în ele. Plus canalul `instrument` la derivate, ca să se vadă dacă dă ceva în plus."""
    import websocket

    def una(nume, extra, canale):
        try:
            ws = websocket.create_connection(url, timeout=3)
            for k, c in enumerate(canale):
                ws.send(json.dumps({"method": "subscribe", "params": {"channel": c, "asset_class": "derivatives", "snapshot": True, **({"symbol": [id_], **extra} if c == "ticker" else {})}, "req_id": k + 1}))
            L, t, ult, ce = [], time.time(), None, collections.Counter()
            while time.time() - t < sec and len(L) < 5000:
                try:
                    L.append(ws.recv())
                except websocket.WebSocketTimeoutException:
                    continue
                if L[-1].startswith('{"channel":"ticker"'):
                    x = json.loads(L[-1])["data"][0]
                    if x.get("symbol") != id_:
                        continue
                    acum = (x.get("bid"), x.get("ask")), (x.get("bid_qty"), x.get("ask_qty")), (x.get("last"), x.get("volume"))
                    if ult:
                        ce["+".join(n for n, a, b in zip(("bid/ask", "cantitati", "tranzactie"), acum, ult) if a != b) or "nimic"] += 1
                    ult = acum
            ws.close()
            R["explorare"][nume] = {"raspunsuri": [m[:600] for m in L if '"method"' in m[:400]][:4], "mesaje_ticker": sum(ce.values()) + bool(ult), "ce_s_a_schimbat": dict(ce), "secunde": sec,
                                    "instrument": next((m[:3000] for m in L if '"channel":"instrument"' in m[:200] and '"data"' in m), None) if "instrument" in canale else None}
        except Exception as e:  # noqa: BLE001
            R["explorare"][nume] = {"eroare": f"{type(e).__name__}: {e}"[:300]}
    R["explorare"] = {"piata": id_}
    for arg in (("cu event_trigger bbo", {"event_trigger": "bbo"}, ("ticker",)), ("fara event_trigger", {}, ("ticker", "instrument"))):
        threading.Thread(target=una, args=arg, daemon=True).start()


def potrivite(a, b, tol_ms=1500):
    """Câte tranzacții din `a` au pereche în `b` (același preț, cantitate și sens, la cel mult tol_ms), și decalajul lor."""
    ramase = collections.defaultdict(list)
    for t in b:
        ramase[t[2], t[3], t[4]].append(t[0])
    gasite, dec = 0, []
    for t in a:
        L = ramase.get((t[2], t[3], t[4])) or []
        k = min(range(len(L)), key=lambda i: abs(L[i] - t[0]), default=None)
        if k is not None and abs(L[k] - t[0]) <= tol_ms:
            dec.append(L.pop(k) - t[0])
            gasite += 1
    return gasite, dec


def ruleaza(a, R):
    sys.path.insert(0, str(a.pachete)) if a.pachete.exists() else None
    s = importlib.util.spec_from_file_location("wsfeed_nou", a.cod)
    W = importlib.util.module_from_spec(s)
    s.loader.exec_module(W)
    cer = time.time()
    rest = citeste_rest(a.rest)
    piete = sorted(rest, key=lambda k: -rest[k]["vol24"])[:a.piete]
    R["piete"] = len(piete)
    nou, vechi = W.TickerFeed(a.nou or W.WS_URL_NOU), W.TickerFeed(a.vechi or W.WS_URL)
    C = {"nou": Contor(nou), "vechi": Contor(vechi)}
    for f in (nou, vechi):
        f.set_markets([{"id": s, "symbol": s} for s in piete])
        f.set_carte(piete[:5])
        f.snapshot("sonda")
        f.start()
    explorare(a.nou or W.WS_URL_NOU, piete[0], min(40, a.minute * 30), R)
    t0, durata, urm_rest = time.time(), a.minute * 60, 0.0
    trz = {"nou": collections.defaultdict(list), "vechi": collections.defaultdict(list)}
    egale = total = 0
    dif_pb, intarzieri, deschise, varste, carte, camp = [], [], {}, {"nou": [], "vechi": []}, [], collections.defaultdict(list)
    cautat, erori_rest, ca_rest = threading.Lock(), 0, {"nou": 0, "vechi": 0, "n": 0}

    def ia_rest():
        nonlocal rest, cer, erori_rest
        with cautat:
            c, inainte = time.time(), (nou.vedere(), vechi.vedere())
            try:
                z = citeste_rest(a.rest)
            except Exception:  # noqa: BLE001
                erori_rest += 1
                return
            dupa = nou.vedere(), vechi.vedere()
            rest, cer = z, c
            if c - t0 < 20:
                return
            # ce arată REST trebuie să fie cotația fluxului dinaintea cererii sau de după răspuns
            ba = lambda D, sym: (D[sym].get("bid"), D[sym].get("ask")) if sym in D else None
            for sym in piete:
                if (z.get(sym) or {}).get("bid") and z[sym].get("ask") and all(sym in D for D in dupa):
                    ca_rest["n"] += 1
                    for i, n in enumerate(("nou", "vechi")):
                        ca_rest[n] += (z[sym]["bid"], z[sym]["ask"]) in (ba(inainte[i], sym), ba(dupa[i], sym))
    while time.time() - t0 < durata:
        time.sleep(1)
        acum = time.time()
        if acum > urm_rest:
            urm_rest = acum + 12
            threading.Thread(target=ia_rest, daemon=True).start()
        nou.impaca(rest, cer)
        X, Y = nou.vedere(), vechi.vedere()
        for n, D in (("nou", X), ("vechi", Y)):
            for prag in (.8, .95, 1.0):
                if len(D) >= prag * len(piete):
                    C[n].acoperire.setdefault(f"{prag:.0%}", round(acum - t0, 1))
            for sym, L in (nou if n == "nou" else vechi).ia_tranzactii().items():
                trz[n][sym] += L
        if acum - t0 < 20:
            continue
        for sym in piete:
            x, y = X.get(sym), Y.get(sym)
            if not x or not y or not x.get("mid") or not y.get("mid"):
                continue
            total += 1
            for n, z in (("nou", x), ("vechi", y)):
                varste[n].append(acum - z["ts_primit"])
            if (x["bid"], x["ask"]) == (y["bid"], y["ask"]):
                egale += 1
                if sym in deschise:
                    intarzieri.append(acum - deschise.pop(sym))
            else:
                dif_pb.append(abs(x["mid"] / y["mid"] - 1) * 1e4)
                deschise.setdefault(sym, acum)
            if int(acum) % 30 == 0:
                for k in ("mark", "funding", "oi", "vol24", "change24", "last"):
                    if y.get(k):
                        camp[k].append(abs(x[k] / y[k] - 1) * 100 if k != "change24" else abs(x[k] - y[k]))
        p, q = nou.dezechilibru_carte(), vechi.dezechilibru_carte()
        carte += [abs(p[s]["dezechilibru"] - q[s]["dezechilibru"]) for s in p if s in q]
        R["la_zi"] = round(acum - t0)
    acum, D = time.time(), time.time() - t0
    de, pana = (t0 + 20) * 1000, (acum - 10) * 1000
    tn, tv = ({s: [t for t in L if de <= t[0] <= pana] for s, L in trz[n].items()} for n in ("nou", "vechi"))
    A = sum(map(len, tn.values()))
    B = sum(map(len, tv.values()))
    gasite, dec = 0, []
    for sym in set(tn) & set(tv):
        g, e = potrivite(tv[sym], tn[sym])
        gasite, dec = gasite + g, dec + e
    fel, tacute = nou.tacere()
    st = nou.status()
    R.update(durata_s=round(D), fluxuri={n: c.rezumat(D) for n, c in C.items()}, mostre={n: c.mostre for n, c in C.items()}, erori_rest=erori_rest,
             cotatii={"la_fel_ca_rest": ca_rest, "secunde_x_piete": total, "bid_ask_identic_pct": round(100 * egale / max(total, 1), 2), "diferenta_pb_cand_difera": procente(dif_pb, 50, 95, 99),
                      "cat_tine_diferenta_s": procente(intarzieri, 50, 95, 99), "diferente_deschise_peste_10_s": sorted((s for s, t in deschise.items() if acum - t > 10))[:30],
                      "varsta_s": {n: procente(L, 50, 95, 99) for n, L in varste.items()}},
             tacere={"la_fel": fel, "verificate": tacute, "rar": nou.rar()}, campuri_diferenta_pct={k: procente(L, 50, 95) for k, L in camp.items()},
             tranzactii={"nou": A, "vechi": B, "din_vechi_gasite_in_nou": gasite, "decalaj_ms": procente(dec, 5, 50, 95)},
             carte={"diferenta_dezechilibru": procente(carte, 50, 95), "sume_bune_gresite": st["sume_carte"], "goluri": st["goluri_carte"]})
    V = []
    ac = C["nou"].acoperire.get("95%")
    V.append(("bun" if ac and ac <= 15 else "DE VĂZUT") + f": 95% din {len(piete)} piețe acoperite în {ac} s; refuzate {st['abonari']['refuzate']}")
    V.append(("bun" if tacute >= 20 and fel >= .9 * tacute else "DE VĂZUT") + f": la perechile tăcute, {fel} din {tacute} aveau bid/ask-ul la fel ca REST (sub 90% = tickerul nu anunță schimbările de bid/ask)")
    pr = {k: 100 * ca_rest[k] / max(ca_rest["n"], 1) for k in ("nou", "vechi")}
    lungi = len(R["cotatii"]["diferente_deschise_peste_10_s"])
    V.append(("bun" if ca_rest["n"] and pr["nou"] >= pr["vechi"] - 5 and lungi <= .02 * len(piete) else "DE VĂZUT")
             + f": bid/ask la fel ca REST: fluxul nou {pr['nou']:.1f}%, cel vechi {pr['vechi']:.1f}% din {ca_rest['n']}; piețe rămase diferite între fluxuri peste 10 s: {lungi}")
    V.append(("bun" if B and gasite >= .98 * B else "DE VĂZUT") + f": {gasite} din {B} tranzacții din fluxul vechi se regăsesc în cel nou ({A})")
    V.append(("bun" if st["sume_carte"][0] and not st["sume_carte"][1] else "DE VĂZUT") + f": sume de control ale cărții: {st['sume_carte'][0]} bune, {st['sume_carte'][1]} greșite")
    V.append(f"event_trigger bbo: {'acceptat' if st['event_trigger'] else 'REFUZAT, ' + st['ultima_eroare']}")
    V.append(f"procesor: nou {C['nou'].rezumat(D)['procesor_pct']}% la {C['nou'].n / D:.0f} mesaje/s, vechi {C['vechi'].rezumat(D)['procesor_pct']}% la {C['vechi'].n / D:.0f} mesaje/s")
    R["verdict"] = V
    nou.stop()
    vechi.stop()


def main():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--minute", type=float, default=5.0)
    ap.add_argument("--piete", type=int, default=200, help="câte piețe, după volum (aplicația urmărește ~184)")
    ap.add_argument("--cod", type=Path, default=Path(__file__).with_name("wsfeed_nou.py"))
    ap.add_argument("--pachete", type=Path, default=Path(r"D:\AITrading\.venv\Lib\site-packages"), help="de aici vine websocket-client")
    ap.add_argument("--json", type=Path, default=Path(r"D:\AITrading_lucru\lucrari\sonda_flux.json"))
    ap.add_argument("--nou")
    ap.add_argument("--vechi")
    ap.add_argument("--rest", default=REST)
    a = ap.parse_args()
    R = {"sonda": "flux-1", "inceput": time.strftime("%Y-%m-%d %H:%M:%S")}
    cod = 0
    try:
        ruleaza(a, R)
    except Exception:  # noqa: BLE001
        R["eroare"], cod = traceback.format_exc()[-2500:], 1
    a.json.parent.mkdir(parents=True, exist_ok=True)
    a.json.write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("\n".join(R.get("verdict") or [R.get("eroare", "?")]), f"\nTot rezultatul: {a.json}", flush=True)
    os._exit(cod)


if __name__ == "__main__":
    main()
