"""Un Binance fals, pe calculatorul acesta: REST, arhiva zilnică și fluxurile de lumânări, pentru testele straturilor. Prețurile sunt o funcție de (simbol, minut), deci orice cale (flux, REST, arhivă, T1)
trebuie să dea aceleași bare. Numai biblioteca standard."""
import base64
import hashlib
import io
import json
import math
import re
import socket
import struct
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


def _zar(s, m, k):
    return int.from_bytes(hashlib.blake2b(f"{s}|{m}|{k}".encode(), digest_size=8).digest(), "big") / 2 ** 64


_tine: dict = {}


def pret(s, m):
    """Închiderea minutului m: valuri încete plus zgomot, mereu pozitivă."""
    v = _tine.get((s, m))
    if v is None and s.startswith("spot:"):                  # spotul stă lângă contract
        v = _tine[s, m] = float(f"{pret(s[5:], m) * (1 + 1e-3 * (_zar(s, m, 'sp') - .5)):.8g}")
    if v is None:
        f = 1 + int(hashlib.md5(s.encode()).hexdigest()[:4], 16) % 900
        v = _tine[s, m] = float(f"{f / 10 * math.exp(.02 * math.sin(m / 97 + f) + .01 * math.sin(m / 13 + 2 * f) + .001 * (_zar(s, m, 'p') - .5)):.8g}")
    return v


def goala(s, m) -> bool:
    """Un minut din doisprezece e fără nicio tranzacție."""
    return _zar(s, m, "gol") < .08


def inchidere(s, m):
    while goala(s, m):
        m -= 1
    return pret(s, m)


def lumanare(s, m) -> list:
    """O lumânare în forma REST: [t, o, h, l, c, v, T, volum USD, tranzacții, cumpărători grăbiți (bucăți), idem USD, "0"]. Un minut fără tranzacții: prețul dinainte și volum zero."""
    if goala(s, m):
        return [m * 60000, *[repr(inchidere(s, m))] * 4, "0", m * 60000 + 59999, "0", 0, "0", "0", "0"]
    o, c, q = pret(s, m - 1), pret(s, m), float(f"{1e4 * (1 + 9 * _zar(s, m, 'q')):.6g}")
    h, l, b = max(o, c) * (1 + 1e-3 * _zar(s, m, "h")), min(o, c) * (1 - 1e-3 * _zar(s, m, "l")), float(f"{q * _zar(s, m, 'b'):.6g}")
    return [m * 60000, repr(o), repr(h), repr(l), repr(c), repr(q / c), m * 60000 + 59999, repr(q), int(1 + 99 * _zar(s, m, "n")), repr(b / c), repr(b), "0"]


def lumanare5(s, p) -> list:
    L = [lumanare(s, 5 * p + i) for i in range(5)]
    return [p * 300000, L[0][1], repr(max(float(x[2]) for x in L)), repr(min(float(x[3]) for x in L)), L[4][4], repr(sum(float(x[5]) for x in L)), p * 300000 + 299999, repr(sum(float(x[7]) for x in L)), sum(x[8] for x in L),
            repr(sum(float(x[9]) for x in L)), repr(sum(float(x[10]) for x in L)), "0"]


def prima(s, p) -> list:
    v = [1e-3 * (_zar(s, p, k) - .5) for k in "ohlc"]
    return [p * 300000, repr(v[0]), repr(max(v)), repr(min(v)), repr(v[3]), "0", p * 300000 + 299999, "0", 0, "0", "0", "0"]


def raport(s, p):
    return round(1e5 * (1 + .2 * math.sin(p / 50) + .01 * _zar(s, p, "oi")), 3), round(1.5 + math.sin(p / 70) * .4, 4)


class Http:
    """Serverul REST și arhiva. `cereri` = tot ce s-a cerut; `strica(cale)` poate întoarce un cod în locul răspunsului."""

    def __init__(self, ceas, fara=()):
        self.cereri, self.ceas, self.fara, self.strica = [], ceas, set(fara), lambda cale: None
        alt = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):  # noqa: N802
                alt.cereri.append(self.path)
                cod = alt.strica(self.path)
                b = b"" if cod else alt.raspuns(self.path)
                self.send_response(cod or (200 if b is not None else 404))
                self.send_header("Content-Length", str(len(b or b"")))
                self.end_headers()
                self.wfile.write(b or b"")

            def log_message(self, *a):
                pass
        self.s = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.s.server_address[1]}"
        threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def raspuns(self, cale):
        u = urlsplit(cale)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        s, n, acum = q.get("symbol", ""), int(q.get("limit", 500)), self.ceas()
        if s in self.fara:
            return None
        if u.path.endswith("/klines"):
            a, b = int(q["startTime"]) // 60000, min(int(q["endTime"]) // 60000, int(acum) // 60)
            return json.dumps([lumanare(("spot:" if "/api/v3/" in u.path else "") + s, m) for m in range(a, min(b, a + n - 1) + 1)]).encode()
        p = int(acum) // 300
        if u.path.endswith("/premiumIndexKlines"):
            return json.dumps([prima(s, x) for x in range(p - n + 1, p + 1)]).encode()
        if "/futures/data/" in u.path:
            assert n <= 500
            b = min(p, int(q.get("endTime", p * 300000)) // 300000)
            P = range(max(b - n + 1, -(-int(q.get("startTime", 0)) // 300000)), b + 1)
            return json.dumps([{"symbol": s, "sumOpenInterest": str(raport(s, x)[0]), "sumOpenInterestValue": "1", "timestamp": x * 300000} if "openInterestHist" in u.path else
                               {"symbol": s, "longShortRatio": str(raport(s, x)[1]), "timestamp": x * 300000} for x in P]).encode()
        if u.path.endswith("/fundingRate"):
            d = int(acum) // 28800
            return json.dumps([{"symbol": s, "fundingTime": x * 28800000 + 3, "fundingRate": str(round(1e-4 * math.sin(x), 8))} for x in range(d - n + 1, d + 1)]).encode()
        m = re.search(r"/data/(futures/um|spot)/daily/(\w+)/(\w+)/(?:(1m|5m)/)?\w+-(?:metrics|1m|5m)-(\d{4}-\d\d-\d\d)\.zip$", u.path)
        return self.arhiva(*m.groups()) if m else None

    def arhiva(self, piata, fel, s, _pas, zi):
        import calendar
        import time
        z = calendar.timegm(time.strptime(zi, "%Y-%m-%d")) // 86400
        if s in self.fara or (z + 1) * 86400 + 6 * 3600 > self.ceas():      # ziua se publică a doua zi, după câteva ore
            return None
        if fel == "metrics":
            R = ["create_time,symbol,sum_open_interest,sum_open_interest_value,count_toptrader_long_short_ratio,sum_toptrader_long_short_ratio,count_long_short_ratio,sum_taker_long_short_vol_ratio"]
            R += [f"{time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(p * 300))},{s},{raport(s, p)[0]},1,1,1,{raport(s, p)[1]},1" for p in range(z * 288 + 1, z * 288 + 289)]
        elif fel == "premiumIndexKlines":
            R = ["open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore"] + [",".join(map(str, prima(s, p))) for p in range(z * 288, z * 288 + 288)]
        elif piata == "spot":                                # fără antet și cu microsecunde, ca arhiva adevărată
            R = [",".join(map(str, [x[0] * 1000, *x[1:6], x[6] * 1000 + 999, *x[7:]])) for x in (lumanare5("spot:" + s, p) for p in range(z * 288, z * 288 + 288))]
        else:
            R = ["open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore"] + [",".join(map(str, lumanare(s, m))) for m in range(z * 1440, z * 1440 + 1440)]
        o = io.BytesIO()
        with zipfile.ZipFile(o, "w", zipfile.ZIP_DEFLATED) as f:
            f.writestr("x.csv", "\n".join(R) + "\n")
        return o.getvalue()

    def inchide(self):
        self.s.shutdown()
        self.s.server_close()


def mesaj(s, m, spot=False, inchisa=True) -> dict:
    x = lumanare(("spot:" if spot else "") + s, m)
    return {"stream": f"{s.lower()}@kline_1m", "data": {"e": "kline", "E": m * 60000 + 60010, "s": s, "k": {"t": x[0], "T": x[6], "s": s, "i": "1m", "f": 1, "L": 2, "o": x[1], "c": x[4], "h": x[2], "l": x[3], "v": x[5], "n": x[8], "x": inchisa, "q": x[7],
                                                                                                            "V": x[9], "Q": x[10], "B": "0"}}}


def text(d) -> str:
    return json.dumps(d, separators=(",", ":"))


class Ws:
    """Server WebSocket minuscul: ține legăturile și trimite ce i se cere."""

    def __init__(self):
        self.leg, self.s = [], socket.socket()               # (cale, legătura)
        self.s.bind(("127.0.0.1", 0))
        self.s.listen(8)
        self.url = f"ws://127.0.0.1:{self.s.getsockname()[1]}"
        threading.Thread(target=self._primeste, daemon=True).start()

    def _primeste(self):
        while True:
            try:
                c, _ = self.s.accept()
                d = b""
                while b"\r\n\r\n" not in d:
                    d += c.recv(4096)
            except OSError:
                return
            t = d.decode("latin1")
            k = next(r.split(":", 1)[1].strip() for r in t.split("\r\n") if r.lower().startswith("sec-websocket-key"))
            a = base64.b64encode(hashlib.sha1((k + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
            c.sendall(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {a}\r\n\r\n".encode())
            self.leg.append((t.split(" ", 2)[1], c))

    def trimite(self, cale, d):
        """La toate legăturile al căror drum începe cu `cale`."""
        b, n0 = text(d).encode(), 0
        n = len(b)
        cap = b"\x81" + (bytes([n]) if n < 126 else b"\x7e" + struct.pack(">H", n))
        for x in list(self.leg):
            if x[0].startswith(cale):
                try:
                    x[1].sendall(cap + b)
                    n0 += 1
                except OSError:
                    self.leg.remove(x)
        return n0

    def taie(self):
        for _p, c in self.leg:
            try:
                c.shutdown(socket.SHUT_RDWR)
                c.close()
            except OSError:
                pass
        self.leg = []

    def inchide(self):
        self.s.close()
        self.taie()
