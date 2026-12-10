import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 18 — anunțurile oficiale ale burselor (KuCoin, Bitget, Bybit) ca sursă de știri (10.12.2026, rularea 22; B16).
40 din cele 89 de piețe cu volum ≥ 100k USD n-aveau nicio știre în 24 h, iar în cele 1.960 de titluri citite în 24 h
nu era niciunul despre ele. Evenimentele lor (delistări, depuneri/retrageri oprite, migrări, incidente) apar întâi în
anunțurile burselor: KuCoin a anunțat delistarea MOVRUSDT pe 9.12 la 12:34 UTC (MOVR: 0 știri în 7 zile; bara de după:
−8,0%). Datele de mai jos sunt anunțurile reale citite pe 10.12 (~12:40 UTC) din API-urile publice KuCoin și Bitget,
plus o pagină KuCoin din 12.10.
Rulează: python tests/test_stiri_18.py"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri18_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_burse as sbu  # noqa: E402  (pe codul vechi: ImportError)
from pariuai import stiri_surse as ss  # noqa: E402
from pariuai.news import HIST_DELAY_MS, NewsBrain  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
NOW = 1796905440000  # 10.12.2026, 12:24 UTC
BAZE = """AAPLX AAVE ADA ALGO ALICE AMZNX APE APT ARB ARC ASTER ATOM AVAX AXS BAT BCH BICO BIO BNB BOME BONK BRENTOIL BRETT BTC C98 CAKE CATI CFG CFX CHF CHILLGUY CHZ COINX COMP COOKIE CRCLX CRO CRV CSPR CTSI CVX DASH DEXE DOGE DOT DYDX EGLD EIGEN ENA ENS ETC ETH ETHFI EUR FARTCOIN FET FIL FLOKI FLOW GALA GBP GLDX GOAT GOOGLX GPS GRASS GRT HBAR HOODX HYPE ICP IMX INJ IOTX JASMY JTO JUP KAIA KAITO KAS LDO LINK LPT LTC LUNA2 MANA MELANIA METAX MEW MNT MOG MON MOODENG MORPHO MOVR MSTRX MUBARAK NATGAS NEAR NEIRO NIGHT NOT NVDAX ONDO OP OPEN OPENAIX OPN ORDI PAXG PENDLE PENGU PEPE POL POPCAT PORTAL PUMP PYTH QNT QQQX QTUM RAY RENDER RIVER ROSE RSR RUNE SAGA SAND SEI SHIB SNX SOL SOON SPCXX SPK SPX SPYX STRK STX SUI SUPER SUSHI SYN SYRUP TAO TIA TLM TRB TRUMP TRX TSLAX TURBO UNI US100 USDC USDT VIRTUAL W WIF WLD WLFI WTIOIL XAG XAU XAUT XCU XLM XMR XPL XRP XTZ YFI ZEC ZEN ZIG ZK ZRO""".split()


def ok(nume):
    PASSED.append(nume)
    print("OK  ", nume)


KUCOIN_DEC = [
    (1796742060000, 'latest-announcements', 'KuCoin Global Statement on the Proposed EU Transaction Ban'),
    (1796900400000, 'latest-announcements,activities', 'KuMining Holidays: Mine Your Way Into 2027!'),
    (1796892540000, 'latest-announcements', 'KuCoin Will Adjust the Tick Size for Certain Spot Trading Pairs'),
    (1796875200000, 'latest-announcements,activities,futures-announcements', 'KuCoin PROOF: Tis the Season — 1,500,000 USDT Annual Futures Contest Is Live!'),
    (1796869800000, 'latest-announcements,delistings,futures-announcements', 'KuCoin Futures Will Delist And Relist the CYPHUSDT Stock Index Perpetual Contract (2026-12-10)'),
    (1796860800000, 'latest-announcements,vip', 'KuCoin VIP Premier+: Futures Volatility Challenge'),
    (1796819640000, 'latest-announcements,delistings,futures-announcements', 'KuCoin Futures Will Delist the HEIUSDT and MOVRUSDT Perpetual Contracts and Related Services (2026-12-14)'),
    (1796819220000, 'latest-announcements,product-updates,futures-announcements', 'KuCoin Futures to Launch Delta Neutral Mechanism (2026-12-10)'),
    (1796814000000, 'latest-announcements', 'Earn Wednesday Week 141: Earn up to 100% APR with USDT, BTC, ETH'),
    (1796812380000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit Service for NODE and for KAVA on the KAVA EVM Co-Chain'),
    (1796810220000, 'latest-announcements,activities', 'Saturn (STRN) Listing Campaign — 483,333 STRN Giveaway'),
    (1796806080000, 'latest-announcements', 'KuCoin Will Adjust the Tick Size for Certain Spot Trading Pairs'),
    (1796801100000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit Service of EVAA Protocol (EVAA) on the TON Network'),
    (1796789100000, 'latest-announcements,new-listings', 'World Premiere: Saturn (STRN) Listed on KuCoin'),
    (1796782080000, 'latest-announcements,new-listings', 'OVERTAKE (TAKE) Listed on KuCoin'),
    (1796724660000, 'latest-announcements', 'KuCoin Has Completed the Integration of EPIC on the Base Network'),
    (1796701440000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit Service of Telcoin (TEL)'),
    (1796700720000, 'latest-announcements,maintenance-updates,api-campaigns', 'Announcement of KuCoin API Upgrade (2026-12-09)'),
    (1796640720000, 'latest-announcements', 'KuCoin Content Mining Rewards Distribution Notice (November 30 - December 6)'),
    (1796631600000, 'latest-announcements', 'KuCoin Has Discontinued Support for TLM On the BSC Network'),
    (1796436600000, 'latest-announcements', 'KuCoin Will Adjust the Discount Rate for APE as a Margin Asset Under the Unified Trading Account (UTA)'),
    (1796431080000, 'latest-announcements', 'Announcement on Alphabet Class A (GOOGLON) and Alphabet xStock (GOOGLX) Tokenized Balance Adjustment'),
    (1796364780000, 'latest-announcements', 'KuCoin Will Temporarily Disable Deposit and Withdrawal Services of Real (ASSET)'),
    (1796308500000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit and Withdrawal Services of Klever (KLV)'),
    (1796301420000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit Service of Arena Two (ATWO)'),
    (1796300760000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit Service of Manadia (UMXM)'),
    (1796295000000, 'latest-announcements,delistings', 'KuCoin Will Delist Multiple Tokens on 2026-12-07'),
    (1796293680000, 'latest-announcements,delistings,futures-announcements', 'KuCoin Futures Will Delist And Relist the SNXXUSDT Stock Index Perpetual Contract (2026-12-07)'),
    (1796292660000, 'latest-announcements', 'KuCoin Will Adjust the Tick Size for Certain Spot Trading Pairs'),
    (1796285820000, 'latest-announcements,activities', 'Permacast (PWT) Listing Campaign — 153,400 PWT Giveaway'),
    (1796270340000, 'latest-announcements', 'KuCoin Will Support the ZetaChain (ZETA) Token Migration'),
    (1796267940000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit and Withdrawal Services of ApeCoin (APE)'),
    (1796266800000, 'latest-announcements', 'KuCoin Pay Partners with PolyFlow to Expand Real-World Crypto Payments'),
    (1796266620000, 'latest-announcements,new-listings', 'Permacast (PWT) Listed on KuCoin'),
    (1796256000000, 'latest-announcements,vip', 'KuCoin VIP Premier+: 14-Day Dip Hunter Challenge'),
    (1796209200000, 'latest-announcements', 'Earn Wednesday Week 140: Earn up to 15% APR with USDT, TRX, ATOM'),
    (1796192040000, 'latest-announcements,new-listings,futures-announcements', 'KuCoin Futures Will List Multiple Stock Index Perpetual Contracts (2026-12-02)'),
    (1796163900000, 'latest-announcements', 'Announcement on NVIDIA (NVDAON) and NVIDIA xStock (NVDAX) Tokenized Balance Adjustment'),
    (1796128440000, 'latest-announcements,activities', 'Buy USDT with Pix Now Available! Enjoy Zero Fees!'),
    (1796128380000, 'latest-announcements', 'Notice Regarding SEPA EUR Withdrawals on KuCoin'),
    (1796109960000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit and Withdrawal Services of Artfi (ARTFI)'),
    (1796107620000, 'latest-announcements', 'KuCoin Will Adjust the Tick Size for Certain Spot Trading Pairs'),
    (1796095620000, 'latest-announcements,new-listings', 'KuCoin Spot to List Tokenized Stocks: GOOGLX, SPYX, QQQX, SNDKX and MUX'),
    (1796095140000, 'latest-announcements', 'Announcement on Phased Rollout of Price Limit Rules for Spot & Margin Trading'),
    (1796092680000, 'latest-announcements', 'KuCoin Content Mining Rewards Distribution Notice (November 23 - November 29)'),
    (1796040000000, 'latest-announcements', 'Stablecoin Yield Boost 2.0: Deposit and hold for 15 days to unlock up to 7% APR'),
    (1796032680000, 'latest-announcements,maintenance-updates', 'KuCoin Has Temporarily Closed the Deposit Service of EVAA on the TON Network'),
    (1796021640000, 'latest-announcements,maintenance-updates,api-campaigns', 'Announcement on UTA WebSocket V2 Order Book 500-level Depth Upgrade'),
    (1796003820000, 'latest-announcements', 'KuCoin Will Adjust the Tick Size for Certain Spot Trading Pairs'),
    (1795771680000, 'latest-announcements,futures-announcements', 'KuCoin Futures Will Adjust the Maximum Leverage and Risk Limit of Multiple Perpetual Contracts (2026-11-30)'),
]

BITGET_DEC = [
    (1796900428000, 'maintenance_system_updates', 'spot_maintenance', 'Bitget Has Completed the ZetaChain (ZETA) Contract Swap'),
    (1796889640000, 'symbol_delisting', 'trading_pair_delisting', '[Important] Bitget Spot Margin Announcement on Suspension of ACE/USDT Margin Trading Services'),
    (1796896260266, 'coin_listings', 'copy_trading', 'Bitget spot copy trading now supports 15 trading pairs'),
    (1796896087297, 'product_updates', 'futures', '[Important] Bitget to delist MOVRUSDT futures and related services'),
    (1796895660230, 'coin_listings', 'copy_trading', 'Bitget spot copy trading now supports 20 trading pairs'),
    (1796891760444, 'coin_listings', 'copy_trading', 'Bitget spot copy trading now supports 9 trading pairs'),
    (1796893224000, 'symbol_delisting', 'trading_pair_delisting', 'Bitget Announcement on the Resolution Plan and Delisting Schedule for the ACE Unauthorized Minting Incident'),
    (1796892229000, 'symbol_delisting', 'trading_pair_delisting', '[Important] Bitget to remove ACE from UTA margin and borrowing functions ahead of schedule'),
    (1796886630233, 'maintenance_system_updates', 'asset_maintenance', 'Bitget announcement on resuming UNI - Ethereum withdrawals'),
    (1796886600434, 'maintenance_system_updates', 'asset_maintenance', 'Bitget announcement on resuming DOT - Polkadot Asset Hub withdrawals'),
]

KUCOIN_OCT = [
    (1791709260000, 'latest-announcements,new-listings', 'World Premiere: Incentiv (CENT) Listed on KuCoin'),
    (1791614940000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit and Withdrawal Services of Monero (XMR)'),
    (1791542880000, 'latest-announcements', 'KuCoin Will Support the Stargate Finance (STG) Token Merge to LayerZero (ZRO)'),
    (1791526560000, 'latest-announcements', 'KuCoin Has Completed the Token Migration of Zilliqa (ZIL)'),
    (1791522000000, 'latest-announcements', 'KuCoin Will Adjust the Tick Size for Certain Spot Trading Pairs'),
    (1791456180000, 'latest-announcements,activities,futures-announcements', 'Copy Trade for Chances to Win iPhone and BTC'),
    (1791452040000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit Service of Stargate Finance (STG)'),
    (1791452040000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit Service of NodeOps (NODE)'),
    (1791451800000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit Service of Blast (BLAST)'),
    (1791439200000, 'latest-announcements', 'Notice on Temporary Suspension of Pix Services'),
    (1791432000000, 'latest-announcements,activities,futures-announcements', 'KuCoin PROOF Futures Showdown: Win Your Share of 560,000 USDT!'),
    (1791427860000, 'latest-announcements,delistings,futures-announcements', 'KuCoin Futures Will Delist the STGUSDT Perpetual Contract and Related Services (2026-10-10)'),
    (1791346380000, 'latest-announcements', 'Announcement: Spot Index Upgrade for Margin'),
    (1791250320000, 'latest-announcements', 'KuCoin Content Mining Rewards Distribution Notice (September 28 - October 4)'),
    (1791207360000, 'latest-announcements,new-listings,futures-announcements', 'KuCoin Futures Will List Multiple Stock Index Perpetual Contracts (2026-10-05)'),
    (1791199620000, 'latest-announcements', 'KuCoin Futures Grid Bot Upgrade: Higher Leverage, More Grids'),
    (1791191340000, 'latest-announcements,delistings', 'KuCoin Will Delist Multiple Tokens on 2026-10-08'),
    (1791191280000, 'latest-announcements,activities', 'Pheasant Network (PNT) Listing Campaign — 734,000 PNT Giveaway'),
    (1791169260000, 'latest-announcements,new-listings', 'EVAA Protocol (EVAA) Listed on KuCoin'),
    (1791021060000, 'latest-announcements,delistings,futures-announcements', 'KuCoin Futures Will Delist the BLASTUSDT Perpetual Contract and Related Services (2026-10-04)'),
    (1790935260000, 'latest-announcements,new-listings', 'World Premiere: Pheasant Network (PNT) Listed on KuCoin'),
    (1790928000000, 'latest-announcements', 'Earn Friday Week 135: Earn up to 9% APR with USDT, BTC, DOT'),
    (1790868660000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit Service of NEAR Protocol (NEAR)'),
    (1790852400000, 'latest-announcements,activities', 'KuMining October Trading Challenge: Compete for 9,000+ USDT in Rewards!'),
    (1790844840000, 'latest-announcements,delistings,futures-announcements', 'KuCoin Futures Will Delist the PROMPTUSDT Perpetual Contract and Related Services (2026-10-05)'),
    (1790824020000, 'latest-announcements,futures-announcements', 'KuCoin Futures Will Adjust the Maximum Leverage and Risk Limit of Multiple Perpetual Contracts (2026-10-02)'),
    (1790821500000, 'latest-announcements', 'KuCoin Convert Will Delist These Tokens'),
    (1790816940000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit Service of MORI COIN (MORI)'),
    (1790775000000, 'latest-announcements', 'KuCoin Alpha New Listed Token — WALLET & MEME'),
    (1790774760000, 'latest-announcements,new-listings,futures-announcements', 'KuCoin Futures New Listing: CTUSDT Perpetual Contract with Up to 20x Leverage'),
    (1790769600000, 'latest-announcements', 'Deposit to Share 100,000 USDT — KuCoin Earn Boost Season'),
    (1790766360000, 'latest-announcements', 'Notice of KuCoin Pay Mobile Top-Up System Upgrade Maintenance'),
    (1790765160000, 'latest-announcements', 'KuCoin Has Temporarily Closed the Deposit Service of Wanchain (WAN)'),
    (1790765160000, 'latest-announcements', 'KuCoin Will Postpone the Withdrawal Closure of Meter Governance (MTRG)'),
    (1790765160000, 'latest-announcements', 'KuCoin Has Closed the Deposit and Withdrawal Services on ZigChain'),
    (1790760420000, 'latest-announcements,activities', 'Concrete (CT) Listing Campaign — 220,000 CT Giveaway'),
    (1790750700000, 'latest-announcements', 'KuCoin Will Adjust the Tick Size for Certain Spot Trading Pairs'),
    (1790748180000, 'latest-announcements,new-listings', 'World Premiere: Concrete (CT) Listed on KuCoin'),
    (1790735760000, 'latest-announcements,new-listings,futures-announcements', 'KuCoin Futures New Listing: XDPUSDT Perpetual Contract with Up to 20x Leverage'),
    (1790675880000, 'latest-announcements,activities,futures-announcements', 'Spin to Win from a $100,000 Prize Pool on 161 TradFi Perpetual Pairs!'),
    (1790675640000, 'latest-announcements', 'KuCoin Alpha New Listed Token — TartSwap (TART)'),
    (1790664540000, 'latest-announcements', 'General Notice: KuCoin Regulatory Compliance Update - Restricted Counterparty List'),
    (1790660460000, 'latest-announcements', 'KuCoin Will Adjust the Tick Size for Certain Spot Trading Pairs'),
    (1790659560000, 'latest-announcements,new-listings,futures-announcements', 'KuCoin Futures Will Relist KIOXIAUSDT Stock Index Perpetual Contract (2026-09-29)'),
    (1790654880000, 'latest-announcements', 'KuCoin Content Mining Rewards Distribution Notice (September 21 - September 27)'),
    (1790578260000, 'latest-announcements', 'KuCoin Have Completed the Rebranding of Avantis (AVNT) to Veranta (AVNT)'),
    (1790569801000, 'latest-announcements,activities', 'Ultra (UOS) Trade and Learn Campaign — 7,638,586 UOS Prize Pool Up For Grabs'),
    (1790569800000, 'latest-announcements,activities', 'Doppler Finance (XDP) Listing Campaign — 4,400,000 XDP Giveaway'),
    (1790352000000, 'latest-announcements,vip', 'KuCoin VIP Premier+: Stock Trading Challenge'),
    (1790332860000, 'latest-announcements,delistings,futures-announcements', 'KuCoin Futures Will Delist the KIOXIAUSDT Stock Index Perpetual Contract (2026-09-28)'),
]


def js_kucoin(rows):
    return json.dumps({"code": "200000", "data": {"totalNum": len(rows), "items": [
        {"annId": i, "annTitle": t, "annType": tip.split(","), "annDesc": "", "cTime": c, "language": "en_US",
         "annUrl": f"https://www.kucoin.com/announcement/a{i}"} for i, (c, tip, t) in enumerate(rows)]}}).encode()


def js_bitget(rows):
    return json.dumps({"code": "00000", "msg": "success", "requestTime": NOW, "data": [
        {"annId": str(i), "annTitle": t, "annType": tip, "annSubType": sub, "annDesc": "", "cTime": str(c),
         "language": "en_US", "annUrl": f"https://www.bitget.com/support/articles/{i}"}
        for i, (c, tip, sub, t) in enumerate(rows)]}).encode()


def brain(nume):
    st = Store(Path(TMP) / f"{nume}.db")
    nb = NewsBrain(st, lambda: {})
    nb.set_markets([{"base": b, "symbol": f"{b}/USD:USD"} for b in BAZE])
    return st, nb


def legaturi(nb, items):
    from pariuai.news import tag_symbols
    out = {}
    for it in items:
        s = tag_symbols(it["title"], nb.base_to_symbol, nb._tick_rx, nb._tick_keys, context=it["title"])
        out[it["title"]] = [x.split("/")[0] for x in nb._piete_anunt(s, it["tickere"])]
    return out


def test_tickere_si_categorii():
    T = sbu.tickere_anunt
    assert "XMR" in T("KuCoin Has Temporarily Closed the Deposit and Withdrawal Services of Monero (XMR)")
    assert T("KuCoin Futures Will Delist the HEIUSDT and MOVRUSDT Perpetual Contracts")[:2] == ["HEI", "MOVR"]
    assert "ACE" in T("[Important] Bitget Spot Margin Announcement on Suspension of ACE/USDT Margin Trading Services")
    assert "UNI" in T("Bitget announcement on resuming UNI - Ethereum withdrawals")
    assert {"NODE", "KAVA"} <= set(T("KuCoin Has Temporarily Closed the Deposit Service for NODE and for KAVA on the KAVA EVM"))
    assert "ZETA" in T("Bitget 已完成 ZetaChain（ZETA）合约置换")
    t = T("Earn Wednesday Week 141: Earn up to 100% APR with USDT, BTC, ETH (UTA) on the BSC Network")
    assert not ({"USDT", "BTC", "ETH", "UTA", "BSC", "APR"} & set(t)), t
    assert T("BITCOIN AND ETHEREUM DELIST NOTICE") == []  # titlu numai cu majuscule: nimic din cuvinte
    C = sbu.categorie_anunt
    assert C("[Important] Bitget to delist MOVRUSDT futures and related services") == "listare"
    assert C("Bitget Announcement on the Resolution Plan and Delisting Schedule for the ACE Unauthorized Minting Incident") == "hack"
    assert C("Bitget Has Completed the ZetaChain (ZETA) Contract Swap") == "lansare"
    assert C("Bitget announcement on resuming DOT - Polkadot Asset Hub withdrawals") == "mentenanta"
    assert C("KuCoin Will Adjust the Discount Rate for APE as a Margin Asset Under the Unified Trading Account (UTA)") == "marja"
    ok("tickerele scrise ca la burse (paranteze, perechi, rețele, majuscule) și categoriile")


def test_parsare_si_filtru():
    k = sbu.parseaza_anunturi(js_kucoin(KUCOIN_DEC), sbu.NUME_KUCOIN, NOW)
    b = sbu.parseaza_anunturi(js_bitget(BITGET_DEC), sbu.NUME_BITGET, NOW)
    assert (len(KUCOIN_DEC), len(k)) == (50, 29), len(k)  # 21 de promoții sărite (Earn, concursuri, tick size, VIP…)
    assert (len(BITGET_DEC), len(b)) == (10, 7), len(b)  # 3 × copy trading
    titluri = {i["title"] for i in k + b}
    for promo in ("Earn Wednesday Week 141: Earn up to 100% APR with USDT, BTC, ETH",
                  "KuCoin Will Adjust the Tick Size for Certain Spot Trading Pairs",
                  "Saturn (STRN) Listing Campaign — 483,333 STRN Giveaway",
                  "Bitget spot copy trading now supports 15 trading pairs"):
        assert promo not in titluri, promo
    m = [i for i in b if "MOVRUSDT" in i["title"]][0]
    assert m["ts"] == 1796896087297 and m["source"] == "Anunț Bitget" and m["category"] == "listare", m
    assert m["url"].startswith("https://www.bitget.com/")
    # ora din viitor (anunț programat) -> acum; răspunsuri stricate -> ValueError (apare în surse_stiri)
    f = sbu.parseaza_anunturi(js_kucoin([(NOW + 3_600_000, "latest-announcements",
                                          "KuCoin Will Delist Monero (XMR)")]), sbu.NUME_KUCOIN, NOW)
    assert f[0]["ts"] == NOW
    for rau, sursa in ((b"<html>Access denied</html>", sbu.NUME_KUCOIN),
                       (json.dumps({"code": "400100", "msg": "x"}).encode(), sbu.NUME_KUCOIN),
                       (json.dumps({"code": "40001", "msg": "x"}).encode(), sbu.NUME_BITGET),
                       (json.dumps({"retCode": 10001, "retMsg": "x"}).encode(), sbu.NUME_BYBIT)):
        try:
            sbu.parseaza_anunturi(rau, sursa, NOW)
            raise AssertionError(f"trebuia ValueError: {sursa} {rau[:30]}")
        except ValueError:
            pass
    # Bybit, după documentație (publishTime în ms; tipul promoțiilor se sare)
    by = json.dumps({"retCode": 0, "retMsg": "OK", "result": {"total": 2, "list": [
        {"title": "Delisting of MOVRUSDT Perpetual Contract", "description": "", "type": {"title": "Delistings",
         "key": "delistings"}, "tags": ["Derivatives"], "url": "https://announcements.bybit.com/x",
         "dateTimestamp": 1796896000000, "publishTime": 1796896100000},
        {"title": "Trade MOVR to share 10,000 USDT", "description": "", "type": {"title": "Latest Activities",
         "key": "latest_activities"}, "tags": [], "url": "", "dateTimestamp": 1796896000000}]}}).encode()
    y = sbu.parseaza_anunturi(by, sbu.NUME_BYBIT, NOW)
    assert len(y) == 1 and y[0]["ts"] == 1796896100000 and y[0]["tickere"][0] == "MOVR", y
    # stiri_surse.parseaza trimite sursele „Anunț …” aici
    assert len(ss.parseaza(js_bitget(BITGET_DEC), "application/json", sbu.NUME_BITGET, None, NOW)) == 7
    ok("parsarea KuCoin / Bitget / Bybit: promoțiile sărite, ora bursei (niciodată în viitor), erorile vizibile")


def test_legarea_pe_anunturi_reale():
    st, nb = brain("leg")
    items = (sbu.parseaza_anunturi(js_kucoin(KUCOIN_DEC), sbu.NUME_KUCOIN, NOW)
             + sbu.parseaza_anunturi(js_bitget(BITGET_DEC), sbu.NUME_BITGET, NOW))
    L = {t: s for t, s in legaturi(nb, items).items() if s}
    asteptat = {
        "KuCoin Futures Will Delist the HEIUSDT and MOVRUSDT Perpetual Contracts and Related Services (2026-12-14)": ["MOVR"],
        "[Important] Bitget to delist MOVRUSDT futures and related services": ["MOVR"],
        "KuCoin Has Discontinued Support for TLM On the BSC Network": ["TLM"],
        "KuCoin Will Adjust the Discount Rate for APE as a Margin Asset Under the Unified Trading Account (UTA)": ["APE"],
        "KuCoin Has Temporarily Closed the Deposit and Withdrawal Services of ApeCoin (APE)": ["APE"],
        "Announcement on Alphabet Class A (GOOGLON) and Alphabet xStock (GOOGLX) Tokenized Balance Adjustment": ["GOOGLX"],
        "Announcement on NVIDIA (NVDAON) and NVIDIA xStock (NVDAX) Tokenized Balance Adjustment": ["NVDAX"],
        "KuCoin Spot to List Tokenized Stocks: GOOGLX, SPYX, QQQX, SNDKX and MUX": ["GOOGLX", "QQQX", "SPYX"],
        "Bitget announcement on resuming UNI - Ethereum withdrawals": ["UNI"],
        "Bitget announcement on resuming DOT - Polkadot Asset Hub withdrawals": ["DOT"],
    }
    assert L == asteptat, {t: s for t, s in L.items() if asteptat.get(t) != s}  # 10/10; doar alias-urile: 7, 2 greșite
    o = legaturi(nb, sbu.parseaza_anunturi(js_kucoin(KUCOIN_OCT), sbu.NUME_KUCOIN, 1791800000000))
    o = {t: s for t, s in o.items() if s}
    assert o == {
        "KuCoin Has Temporarily Closed the Deposit and Withdrawal Services of Monero (XMR)": ["XMR"],
        "KuCoin Will Support the Stargate Finance (STG) Token Merge to LayerZero (ZRO)": ["ZRO"],
        "KuCoin Has Temporarily Closed the Deposit Service of NEAR Protocol (NEAR)": ["NEAR"],
        "KuCoin Has Closed the Deposit and Withdrawal Services on ZigChain": ["ZIG"],
    }, o  # „MORI COIN (MORI)” nu mai e COINX; „ACE/USDT” nu e USDT; „UNI - Ethereum” nu e ETH
    ok("legarea pe 60 + 50 de anunțuri reale: 14/14 corecte (MOVR, TLM, APE, UNI, DOT, xStocks, XMR, ZRO, NEAR, ZIG)")


def test_intrarea_in_memorie():
    st, nb = brain("ingest")
    b = sbu.parseaza_anunturi(js_bitget(BITGET_DEC), sbu.NUME_BITGET, NOW)
    for it in b:
        it["prima_citire"] = True  # prima citire după pornire = arhivă
    orig = time.time
    try:
        time.time = lambda: NOW / 1000
        n = nb.ingest(b, live=True, jurnal=True)
    finally:
        time.time = orig
    rows = st.query("SELECT title, source, symbols, category, ts, avail_ts, received_ts FROM news ORDER BY ts")
    assert n == 3 and len(rows) == 3, rows  # MOVR, UNI, DOT
    for t, src, sy, cat, ts, av, rc in rows:
        assert src == "Anunț Bitget" and av == ts + HIST_DELAY_MS and rc == NOW and av <= NOW, (t, ts, av)
        assert "USD" not in sy.split("/")[0] and "MACRO" not in sy and "ETH/" not in sy, sy
    m = [r for r in rows if "MOVR" in r[0]][0]
    assert m[2] == "MOVR/USD:USD" and m[3] == "listare", m
    v = st.query("SELECT COUNT(*), SUM(legata) FROM stiri_vazute WHERE sursa='Anunț Bitget'")[0]
    assert tuple(v) == (7, 3), v  # toate titlurile (fără promoții) intră în jurnal, 3 legate
    # citire live (nu prima): disponibilă la ora citirii
    k = sbu.parseaza_anunturi(js_kucoin([(NOW - 60_000, "latest-announcements",
                                          "KuCoin Will Delist Zcash (ZEC) on 2026-12-17")]), sbu.NUME_KUCOIN, NOW)
    try:
        time.time = lambda: NOW / 1000
        nb.ingest(k, live=True, jurnal=True)
    finally:
        time.time = orig
    z = st.query("SELECT symbols, avail_ts, category FROM news WHERE source='Anunț KuCoin'")
    assert z == [("ZEC/USD:USD", NOW, "listare")], z
    # fetch_rss cere și anunțurile burselor (fără rețea: cititorul e înlocuit)
    trimise = []
    nb.cititor.citeste = lambda surse: (trimise.extend(surse) or [], [])
    nb._lipsa_cache = (NOW, [])
    nb.fetch_rss()
    nume = [s[0] for s in trimise]
    assert {"Anunț KuCoin", "Anunț Bitget", "Anunț Bybit"} <= set(nume), nume
    assert all(ss.Cititor.cheie(s[0], s[1]) == s[0] for s in trimise if s[0].startswith("Anunț"))
    ok("intrarea în memorie: arhivă la prima citire (+15 min), live la ora citirii, fără USDT/ETH/MACRO; fetch_rss")


if __name__ == "__main__":
    t0 = time.time()
    fs = (test_tickere_si_categorii, test_parsare_si_filtru, test_legarea_pe_anunturi_reale, test_intrarea_in_memorie)
    for f in fs:
        f()
    print(f"\n{len(PASSED)}/{len(fs)} verificări trecute ({time.time() - t0:.1f} s)")
    if len(PASSED) != len(fs):
        sys.exit(1)
