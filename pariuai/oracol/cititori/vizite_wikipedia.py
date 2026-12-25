"""Câți oameni au citit ieri pagina de Wikipedia a fiecărei monede (API-ul oficial Wikimedia, fără cheie): semn de atenție. Datele vin o dată pe zi, la câteva ore după miezul nopții UTC, deci se cer o dată pe zi,
una după alta, cu pauză. Un vârf = cel puțin de 3 ori mai multe vizite decât de obicei (mediana ultimelor 28 de zile). Adresa: wikimedia.org/api/rest_v1/metrics/pageviews/per-article."""
from __future__ import annotations

import time
from urllib.parse import quote

from ..unelte import cifra, data_ro, de_ori
from . import Citit, ev

ADRESA = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{}/daily/{}/{}"
PAGINI = {"BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana_(blockchain_platform)", "XRP": "XRP_Ledger", "BNB": "Binance", "DOGE": "Dogecoin", "ADA": "Cardano_(blockchain_platform)", "TRX": "Tron_(blockchain)", "AVAX": "Avalanche_(blockchain_platform)",
          "SHIB": "Shiba_Inu_(cryptocurrency)", "LINK": "Chainlink_(blockchain_oracle)", "DOT": "Polkadot_(blockchain_platform)", "LTC": "Litecoin", "BCH": "Bitcoin_Cash", "NEAR": "Near_Protocol", "POL": "Polygon_(blockchain)", "UNI": "Uniswap",
          "ICP": "Internet_Computer", "XLM": "Stellar_(payment_network)", "ETC": "Ethereum_Classic", "XMR": "Monero", "ZEC": "Zcash", "DASH": "Dash_(cryptocurrency)", "FIL": "Filecoin", "ALGO": "Algorand", "XTZ": "Tezos", "AAVE": "Aave",
          "WLD": "World_(blockchain)", "TRUMP": "$Trump", "MELANIA": "$Melania", "WLFI": "World_Liberty_Financial", "HYPE": "Hyperliquid", "PUMP": "Pump.fun", "FARTCOIN": "Fartcoin", "HBAR": "Hashgraph", "TAO": "Bittensor", "CRO": "Crypto.com",
          "ARB": "Arbitrum", "DYDX": "DYdX", "PENGU": "Pudgy_Penguins", "FET": "Fetch.ai", "WIF": "Dogwifhat", "TON": "TON_(blockchain)", "COINX": "Coinbase", "TOATE": "Cryptocurrency"}
ZI, FELIE = 86400, 5


class Cititor(Citit):
    id, nume, fel = "vizite_wikipedia", "Vizite pe Wikipedia", "atenție"
    ritm_s = 3600                                            # din oră în oră întreabă numai dacă a venit ziua de ieri (o cerere); lista întreagă, o dată pe zi
    gazde = {"wikimedia.org": .5}
    serii = {"vizite_wikipedia": 1}                          # cifre cu dată: una pe zi

    def __init__(self):
        super().__init__()
        self.rest, self.top, self.lipsa = [], [], []         # ce pagini mai sunt de cerut azi

    @staticmethod
    def _cere(net, pagina, a, b):
        g = lambda t: time.strftime("%Y%m%d", time.gmtime(t))
        return {x["timestamp"][:8]: x["views"] for x in net.json(ADRESA.format(quote(pagina, safe=""), g(a), g(b)))["items"]}

    def citeste(self, net, acum):
        ieri = (int(acum) // ZI - 1) * ZI
        cheie = time.strftime("%Y%m%d", time.gmtime(ieri))
        if self.tine.get("zi") == cheie:
            return [], []
        if not self.rest:
            if cheie not in self._cere(net, PAGINI["BTC"], ieri - 2 * ZI, ieri):
                self.text = f"vizitele din {data_ro(ieri)} nu au venit încă"
                return [], []
            self.rest, self.top, self.lipsa = list(PAGINI.items()), [], []
        E, C, top, lipsa, felie, self.rest = [], [], self.top, self.lipsa, self.rest[:FELIE], self.rest[FELIE:]
        for m, p in felie:
            try:
                V = self._cere(net, p, ieri - 30 * ZI, ieri)
            except Exception as e:  # noqa: BLE001 — o pagină mutată nu oprește lista; dacă rețeaua nu mai merge, se vede la următoarea
                lipsa.append(m)
                if len(lipsa) > 8:
                    self.rest = []
                    raise ValueError(f"prea multe pagini fără răspuns ({type(e).__name__})") from e
                continue
            v, L = V.get(cheie), sorted(x for z, x in V.items() if z != cheie)
            if v is None or len(L) < 14:
                continue
            med = L[len(L) // 2]
            C.append(("vizite_wikipedia", m, ieri, v))
            top.append((v / max(med, 1), m))
            if med >= 50 and v >= 3 * med and v >= 200:
                E.append(ev("sentiment", f"Pagina de Wikipedia {'despre crypto' if m == 'TOATE' else 'a monedei ' + m} a fost citită ieri de {cifra(v)} ori, {de_ori(v / med)} mai mult decât de obicei", [] if m == "TOATE" else [m], None,
                            min(5, 2 + v / med / 4), ieri + ZI, f"{m}|{cheie}", pe_scurt=f"{de_ori(v / med)} mai multe vizite pe Wikipedia", vizite=v, obisnuit=med))
        if self.rest:                                        # lista întreagă, câteva pagini odată: ceilalți cititori nu așteaptă după ea
            self.continua = 5
            return E, C
        self.tine["zi"] = cheie
        top.sort(reverse=True)
        self.text = f"{data_ro(ieri)}: cele mai căutate față de obicei: " + ", ".join(f"{m} {de_ori(x)}" for x, m in top[:3]) + (f"; fără răspuns: {', '.join(lipsa)}" if lipsa else "")
        return E, C
