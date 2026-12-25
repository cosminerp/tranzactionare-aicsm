r"""Sondă de 30 de minute (varianta 2): fluxul Kraken nou lângă cel vechi, cu codul care ar intra în motor. Numai citire de date publice: fără chei,
fără ordine, fără aplicație, fără baza ei. Se pun amândouă în D:\AITrading_lucru\modele\: sonda_flux.py și wsfeed_nou.py (pariuai/wsfeed.py de pe ramură).
    {"script": "sonda_flux.py", "python": "sistem", "args": [], "timeout_min": 45, "resursa": "sonda", "descriere": "Sondă flux Kraken nou, 30 de minute"}
Întrebările ei: cât de des cade fluxul nou, dacă mesajele lui vin la timp, câte tranzacții se pierd și unde. În ultimele 5 minute pornesc 3 fire care
calculează, ca în aplicație la închiderea barei: se vede cât rămân în urmă cotațiile fiecărui flux.
Rezultatul: D:\AITrading_lucru\lucrari\sonda_flux2.json: `verdict` pe scurt (primul rând: PRINCIPAL DA sau NU), `caderi`, `goluri`, `pe_secunda`."""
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
from datetime import datetime
from pathlib import Path

REST = "https://futures.kraken.com/derivatives/api/v3/tickers"
TARZIU_S = 2.0
num = lambda x: float(x) if x not in (None, "") else None
ora = lambda t: time.strftime("%H:%M:%S", time.localtime(t))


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
    """Numără mesajele unei conexiuni și cât de târziu vin, fără să le schimbe drumul."""
    def __init__(self, f, masoara=True):
        self.f, self.masoara, self.n, self.octeti, self.cpu, self.fel, self.mostre = f, masoara, 0, 0, 0.0, collections.Counter(), {}
        self.acoperire, self.pe_sec, self.tarziu, self.dif, self.caderi, self._rec = {}, {}, [], float("inf"), [], 0
        f._on_message, self.bun = self._mesaj, f._on_message

    def _mesaj(self, m, primit=None):
        primit = time.time()
        self.n += 1
        self.octeti += len(m)
        g = re.findall(rb'"(?:channel|feed|event|method|type)"\s*:\s*"(\w+)"', m[:90])
        fel = b"/".join(g[:2]).decode() or "ticker vechi"
        self.fel[fel] += 1
        if fel not in self.mostre:
            self.mostre[fel] = m.decode("utf-8", "replace")[:1500]
        x = self.pe_sec.get(int(primit))
        if x is None:
            x = self.pe_sec[int(primit)] = [0, None]                                          # mesaje, întârzierea celui mai puțin întârziat
        x[0] += 1
        if self.masoara:
            t = None
            if not self.f.nou and fel in ("ticker vechi", "ticker", "trade"):
                k = re.search(rb'"time":\s*(\d{13})', m)
                t = int(k[1]) / 1000 if k else None
            elif fel in ("ticker/update", "trade/update"):
                i = m.index(b'"timestamp":"') + 13
                t = datetime.fromisoformat(m[i:m.index(b'"', i)].decode()).timestamp()
            if t:
                d = primit - t
                self.dif = min(self.dif, d)
                x[1] = d if x[1] is None else min(x[1], d)
                self.tarziu.append(d)
        self.bun(m, primit)
        self.cpu = time.thread_time()                                                         # tot firul conexiunii, cu biblioteca WebSocket cu tot

    def vezi_caderi(self):
        if self.f.reconnects > self._rec:
            self._rec = self.f.reconnects
            self.caderi.append([ora(time.time()), self.f.last_error, round(self.f.intarziere(), 1)])

    def rezumat(self, durata):
        L = [d - self.dif for d in self.tarziu]
        return {"mesaje_pe_s": round(self.n / durata, 1), "kb_pe_s": round(self.octeti / durata / 1024, 1), "procesor_pct": round(100 * self.cpu / durata, 2), "pe_feluri": dict(self.fel.most_common(16)),
                "acoperire_s": self.acoperire, "stare": self.f.status(), "intarzierea_mesajelor_s": procente(L, 50, 95, 99)}


def inregistrari(url, piete, sec, R):
    """Cum împachetează serverul nou mesajele: câte cadre WebSocket vin într-o singură citire a socketului (arată cât ar ajuta o citire în bucăți mari)."""
    import websocket
    try:
        ws = websocket.create_connection(url, timeout=3)
        ws.send(json.dumps({"method": "subscribe", "params": {"channel": "ticker", "asset_class": "derivatives", "symbol": piete[:100], "snapshot": True}, "req_id": 1}))
        L, t = [], time.time()
        while time.time() - t < sec:
            try:
                b = ws.sock.recv(65536)
            except TimeoutError:
                continue
            if not b:
                break
            L.append((len(b), b.count(b'{"channel":')))
        ws.close()
        R["inregistrari_tls"] = {"citiri": len(L), "cadre_pe_citire": procente([k for _, k in L], 50, 90), "octeti_pe_citire": procente([k for k, _ in L], 50, 90)}
    except Exception as e:  # noqa: BLE001
        R["inregistrari_tls"] = {"eroare": f"{type(e).__name__}: {e}"[:300]}


def potrivite(a, b, tol_ms=1500):
    """(decalajele tranzacțiilor din `a` care au pereche în `b`: același preț, cantitate și sens, la cel mult tol_ms; orele celor fără pereche)"""
    ramase = collections.defaultdict(list)
    for t in b:
        ramase[t[2], t[3], t[4]].append(t[0])
    dec, lipsa = [], []
    for t in a:
        L = ramase.get((t[2], t[3], t[4])) or []
        k = min(range(len(L)), key=lambda i: abs(L[i] - t[0]), default=None)
        if k is not None and abs(L[k] - t[0]) <= tol_ms:
            dec.append(L.pop(k) - t[0])
        else:
            lipsa.append(t[0])
    return dec, lipsa


def goluri(ms):
    """Tranzacțiile lipsă, adunate în goluri (la cel mult 5 s una de alta): [de la, până la, câte]"""
    out = []
    for t in sorted(ms):
        if out and t - out[-1][1] <= 5000:
            out[-1][1:] = [t, out[-1][2] + 1]
        else:
            out.append([t, t, 1])
    return [[ora(a / 1000), ora(b / 1000), k] for a, b, k in out]


def ruleaza(a, R):
    sys.path.insert(0, str(a.pachete)) if a.pachete.exists() else None
    s = importlib.util.spec_from_file_location("wsfeed_nou", a.cod)
    W = importlib.util.module_from_spec(s)
    s.loader.exec_module(W)
    sys.setswitchinterval(.001)                                                               # ca în aplicație (harta_fire.comutare_rapida)
    if os.name == "nt":
        import ctypes
        ctypes.WinDLL("winmm").timeBeginPeriod(1)
    cer = time.time()
    rest = citeste_rest(a.rest)
    piete = sorted(rest, key=lambda k: -rest[k]["vol24"])[:a.piete]
    R["piete"] = len(piete)
    nou, vechi = W.TickerFeed(a.nou or W.WS_URL_NOU), W.TickerFeed(a.vechi or W.WS_URL)
    for f in (nou, vechi):
        f.set_markets([{"id": s, "symbol": s} for s in piete])
        f.set_carte(piete[:10])                                                               # ca în aplicație: primele 10 după volum
        f.snapshot("sonda")
    C = {"nou": Contor(nou), "nou, cartea": Contor(nou._cartea, False), "vechi": Contor(vechi)}
    nou.start()
    vechi.start()
    threading.Thread(target=inregistrari, args=(a.nou or W.WS_URL_NOU, piete, min(60, a.minute * 20), R), daemon=True).start()
    t0, durata, urm_rest = time.time(), a.minute * 60, 0.0
    t_ocupat = t0 + durata - a.ocupat * 60
    trz = {"nou": collections.defaultdict(list), "vechi": collections.defaultdict(list)}
    dif_pb, intarzieri, deschise, camp, carte = [], [], {}, collections.defaultdict(list), []
    egale = total = 0
    cautat, erori_rest, ca_rest, gata = threading.Lock(), 0, {"nou": 0, "vechi": 0, "n": 0}, threading.Event()
    sec, bucla, varsta = [], [], {"nou": [], "vechi": []}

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
            if c - t0 < 20 or c > t_ocupat:
                return
            # ce arată REST trebuie să fie cotația fluxului dinaintea cererii sau de după răspuns
            ba = lambda D, sym: (D[sym].get("bid"), D[sym].get("ask")) if sym in D else None
            for sym in piete:
                if (z.get(sym) or {}).get("bid") and z[sym].get("ask") and all(sym in D for D in dupa):
                    ca_rest["n"] += 1
                    for i, n in enumerate(("nou", "vechi")):
                        ca_rest[n] += (z[sym]["bid"], z[sym]["ask"]) in (ba(inainte[i], sym), ba(dupa[i], sym))

    def calcul():
        x = 0
        while not gata.is_set():
            for i in range(10000):
                x += i * i
    ocupate = [threading.Thread(target=calcul, daemon=True) for _ in range(3)] if a.ocupat else []
    pornit_ocupat = False
    urm = time.time() + 1
    while time.time() - t0 < durata:
        time.sleep(max(0.0, urm - time.time()))
        acum = time.time()
        bucla.append(round((acum - urm) * 1000))                                              # cu cât s-a trezit târziu bucla: stația era ocupată
        urm = max(urm + 1, acum + .2)
        if ocupate and not pornit_ocupat and acum >= t_ocupat:
            pornit_ocupat = True
            [x.start() for x in ocupate]
        if acum > urm_rest:
            urm_rest = acum + 12
            threading.Thread(target=ia_rest, daemon=True).start()
        nou.impaca(rest, cer)
        X, Y = nou.vedere(), vechi.vedere()
        acum = time.time()
        sec.append(int(acum))
        for n, f, D in (("nou", nou, X), ("vechi", vechi, Y)):
            C[n].vezi_caderi()
            L = sorted(acum - z["ts_server"] - C[n].dif for z in D.values() if z.get("ts_server") and C[n].tarziu)
            varsta[n].append(round(L[len(L) // 2], 2) if L else None)                         # vârsta adevărată a cotației din mijloc, după ora serverului
            for prag in (.8, .95, 1.0):
                if len(D) >= prag * len(piete):
                    C[n].acoperire.setdefault(f"{prag:.0%}", round(acum - t0, 1))
            for sym, T in f.ia_tranzactii().items():
                trz[n][sym] += T
        C["nou, cartea"].vezi_caderi()
        if acum - t0 < 20 or acum > t_ocupat:
            continue
        for sym in piete:
            x, y = X.get(sym), Y.get(sym)
            if not x or not y or not x.get("mid") or not y.get("mid"):
                continue
            total += 1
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
    gata.set()
    acum, D = time.time(), time.time() - t0
    st = nou.status()
    de, pana = (t0 + 20) * 1000, (min(acum, t_ocupat) - 10) * 1000
    tn, tv = ({s: [t for t in L if de <= t[0] <= pana] for s, L in trz[n].items()} for n in ("nou", "vechi"))
    A, B = sum(map(len, tn.values())), sum(map(len, tv.values()))
    dec, lipsa = [], {"nou": [], "vechi": []}
    for sym in set(tn) | set(tv):
        d, L = potrivite(tv.get(sym, []), tn.get(sym, []))
        dec, lipsa["nou"] = dec + d, lipsa["nou"] + L
        lipsa["vechi"] += potrivite(tn.get(sym, []), tv.get(sym, []))[1]
    fel, tacute = nou.tacere()
    linistit = [i for i, s in enumerate(sec) if t0 + 20 <= s < t_ocupat - 5]
    plin = [i for i, s in enumerate(sec) if s > t_ocupat + 10] if ocupate else []
    tz = {n: [None if (x := C[n].pe_sec.get(s, [0, None]))[1] is None else round(x[1] - C[n].dif, 2) for s in sec] for n in ("nou", "vechi")}
    rau = {n: sum(1 for i in linistit if tz[n][i] is None or tz[n][i] > TARZIU_S) for n in tz}
    R.update(durata_s=round(D), inceput_ocupat=ora(t_ocupat) if ocupate else None, fluxuri={n: c.rezumat(D) for n, c in C.items()}, mostre={n: c.mostre for n, c in C.items()}, erori_rest=erori_rest,
             caderi={n: c.caderi for n, c in C.items()}, goluri={n: goluri(L) for n, L in lipsa.items()}, tranzactii_pierdute_dupa_trade_id=st["tranzactii_pierdute"],
             cotatii={"la_fel_ca_rest": ca_rest, "secunde_x_piete": total, "bid_ask_identic_pct": round(100 * egale / max(total, 1), 2), "diferenta_pb_cand_difera": procente(dif_pb, 50, 95, 99),
                      "cat_tine_diferenta_s": procente(intarzieri, 50, 95, 99), "diferente_deschise_peste_10_s": sorted((s for s, t in deschise.items() if t_ocupat - t > 10))[:30]},
             secunde_tarzii={"nou": rau["nou"], "vechi": rau["vechi"], "din": len(linistit)}, tacere={"la_fel": fel, "verificate": tacute, "nesigur": nou.nesigur()},
             varsta_cotatiei_s={f: {n: procente([varsta[n][i] for i in I if varsta[n][i] is not None], 50, 95, 99) for n in varsta} for f, I in (("liniște", linistit), ("3 fire care calculează", plin))},
             campuri_diferenta_pct={k: procente(L, 50, 95) for k, L in camp.items()}, tranzactii={"nou": A, "vechi": B, "lipsa_in_nou": len(lipsa["nou"]), "lipsa_in_vechi": len(lipsa["vechi"]), "decalaj_ms": procente(dec, 5, 50, 95)},
             carte={"diferenta_dezechilibru": procente(carte, 50, 95), "sume_bune_gresite": st["sume_carte"], "goluri": st["goluri_carte"]},
             pe_secunda={"secunda": sec, "bucla_tarziu_ms": bucla, **{f"mesaje {n}": [c.pe_sec.get(s, [0])[0] for s in sec] for n, c in C.items()}, **{f"tarziu_s {n}": L for n, L in tz.items()},
                         **{f"varsta_s {n}": L for n, L in varsta.items()}})
    V, conditii = [], []

    def judec(bun, text, conteaza=True):
        V.append(("bun" if bun else "DE VĂZUT") + ": " + text)
        if conteaza:
            conditii.append(bool(bun))
    ac = C["nou"].acoperire.get("95%")
    judec(ac and ac <= 15 and not st["abonari"]["refuzate"], f"95% din {len(piete)} piețe acoperite în {ac} s; refuzate {st['abonari']['refuzate']}")
    judec(len(C["nou"].caderi) <= max(1, D / 900), f"căderi în {D / 60:.0f} de minute: fluxul nou {len(C['nou'].caderi)}, conexiunea cărții {len(C['nou, cartea'].caderi)}, fluxul vechi {len(C['vechi'].caderi)}")
    judec(rau["nou"] <= .01 * len(linistit), f"secunde fără niciun mesaj venit la timp (peste {TARZIU_S:.0f} s): fluxul nou {rau['nou']}, cel vechi {rau['vechi']}, din {len(linistit)}; "
          f"secunde în care stația a trezit sonda cu peste 1 s mai târziu: {sum(b > 1000 for b in bucla)}")
    judec(B and len(lipsa["nou"]) <= .01 * B, f"{len(lipsa['nou'])} din {B} tranzacții ale fluxului vechi lipsesc din cel nou, în {len(R['goluri']['nou'])} goluri; invers {len(lipsa['vechi'])}; după trade_id lipsesc {st['tranzactii_pierdute']}")
    pr = {k: 100 * ca_rest[k] / max(ca_rest["n"], 1) for k in ("nou", "vechi")}
    lungi = len(R["cotatii"]["diferente_deschise_peste_10_s"])
    judec(ca_rest["n"] and pr["nou"] >= pr["vechi"] - 3 and lungi <= .02 * len(piete), f"bid/ask la fel ca REST: fluxul nou {pr['nou']:.1f}%, cel vechi {pr['vechi']:.1f}% din {ca_rest['n']}; piețe rămase diferite peste 10 s: {lungi}")
    judec(st["sume_carte"][0] and st["sume_carte"][1] <= .001 * st["sume_carte"][0], f"sume de control ale cărții: {st['sume_carte'][0]} bune, {st['sume_carte'][1]} greșite")
    judec(tacute < 20 or fel >= .9 * tacute, f"perechi tăcute: {fel} din {tacute} aveau bid/ask-ul la fel ca REST (sub 20 verificate nu spun nimic)")
    if plin:
        v = R["varsta_cotatiei_s"]["3 fire care calculează"]
        scurt = lambda z: f"{z['p50']} s (p95 {z['p95']})" if z else "fără date"
        judec(v["nou"] and v["nou"]["p95"] <= 5, f"cu 3 fire care calculează, vârsta adevărată a cotațiilor: fluxul nou {scurt(v['nou'])}, cel vechi {scurt(v['vechi'])}", False)
    V.append("procesor: " + ", ".join(f"{n} {100 * c.cpu / D:.2f}% la {c.n / D:.0f} mesaje/s" for n, c in C.items()))
    R["verdict"] = [f"PRINCIPAL: {'DA' if all(conditii) else 'NU (rămâne steagul FLUX_KRAKEN = vechi)'}", *V]
    nou.stop()
    vechi.stop()


def main():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--minute", type=float, default=30.0)
    ap.add_argument("--ocupat", type=float, default=5.0, help="din ele, ultimele câte minute cu 3 fire care calculează")
    ap.add_argument("--piete", type=int, default=200, help="câte piețe, după volum (aplicația urmărește ~184)")
    ap.add_argument("--cod", type=Path, default=Path(__file__).with_name("wsfeed_nou.py"))
    ap.add_argument("--pachete", type=Path, default=Path(r"D:\AITrading\.venv\Lib\site-packages"), help="de aici vine websocket-client")
    ap.add_argument("--json", type=Path, default=Path(r"D:\AITrading_lucru\lucrari\sonda_flux2.json"))
    ap.add_argument("--nou")
    ap.add_argument("--vechi")
    ap.add_argument("--rest", default=REST)
    a = ap.parse_args()
    R = {"sonda": "flux-2", "inceput": time.strftime("%Y-%m-%d %H:%M:%S")}
    cod = 0
    try:
        ruleaza(a, R)
    except Exception:  # noqa: BLE001
        R["eroare"], cod = traceback.format_exc()[-2500:], 1
    a.json.parent.mkdir(parents=True, exist_ok=True)
    a.json.write_text(json.dumps(R, ensure_ascii=False, default=str), encoding="utf-8")
    print("\n".join(R.get("verdict") or [R.get("eroare", "?")]), f"\nTot rezultatul: {a.json}", flush=True)
    os._exit(cod)


if __name__ == "__main__":
    main()
