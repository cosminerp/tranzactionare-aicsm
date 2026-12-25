# Colectorul (`pariuai/oracol/`): cum îl folosești și cum îi adaugi o sursă

Un proces separat, pornit de motor dacă există steagul `ORACOL` în rădăcina aplicației (`0` la început = oprit). Citește surse publice și gratuite, fără cont și fără chei, și le pune pe toate în aceeași formă, cu **două ore**: `t_produs` (când s-a întâmplat) și `t_aflat` (când am aflat noi). Scrie numai în `date/oracol/`. Nu dă ordine și nu trimite nimic despre noi.

Are două fire: unul singur de rețea, care cheamă cititorii pe rând, și unul care scrie în bază (cifrele în loturi la 10 s, evenimentele în cel mult o secundă). Timpul e peste tot în **secunde epoch, UTC**.

## 1. Cum citești ce a aflat
```python
from pariuai.oracol import citire
citire.dupa(id_vazut, 200)                    # evenimente noi: [{id, t_produs, t_aflat, sursa, fel, piete, sens, tarie, titlu, date}]
citire.serie("kraken_pozitii", "FET", de_la, pana_la)   # [(t_aflat, t_produs, valoare)]
citire.la("kraken_finantare", "BTC", t)       # ultima valoare AFLATĂ până la t; cel_mult_s=7200: None dacă e mai veche
citire.rezumat(6, ["FET", "BTC"], 3000)       # text scurt pentru Claude; "" dacă nu se știe nimic
citire.fara_long()                            # {"ALPHA": {"pana_la": secunda, "de_ce": "Binance scoate ALPHA…", "de_la": secunda}}; {} dacă nu e nimic
```
`fara_long` spune pe ce monede nu se deschide LONG acum. O singură regulă: Binance anunță că scoate moneda de la tranzacționare → 4 ore fără LONG (ANUNȚURI, `paza_scoateri_binance.json`; sprijinită, nedovedită). Nu e un semn de SHORT și nu închide nimic. Cheia e moneda: `unelte.moneda("PF_ALPHAUSD")` = `ALPHA`.
Numai citire; nu îl oprește pe scriitor; fără bază întoarce gol, nu eroare. Pentru studii pe trecut: folosește `t_aflat`, nu `t_produs`, altfel „știi” lucruri înainte să le fi aflat. O valoare e bună până la următoarea; cât sursa merge, se scrie din nou cel puțin o dată pe oră.

## 2. Seriile
| serie | ce e | la cât |
|---|---|---|
| `kraken_pret` | prețul de marcaj Kraken Futures, USD | 1 min |
| `kraken_volum24`, `kraken_pozitii` | volumul pe 24 h și pozițiile deschise, USD | 5 min |
| `kraken_finantare` | fracțiune pe oră; plus = plătește LONG | la schimbare |
| `spot_pret`, `spot_volum24` | Kraken spot, perechile în dolari care au contract sau peste 100.000 USD pe zi | 5 min |
| `hl_pozitii`, `hl_volum24`, `hl_finantare`, `hl_prima` | Hyperliquid: USD, USD, fracțiune pe oră, fracțiune | 5 min |
| `binance_finantare` | Binance: cât se plătește la decontarea următoare, fracțiune **pe decontare** (nu pe oră); plus = plătește LONG | 5 min |
| `binance_pozitii`, `binance_long_short` | Binance: USD; conturi LONG împărțite la conturi SHORT | 5 min |
| `coinbase_prima`, `upbit_prima` | fracțiune față de prețul Binance (Coinbase: toate monedele cu contract; Upbit: 30) | 1 min |
| `coinbase_pret` | ultima tranzacție de pe Coinbase, USD, monedele cu contract | 1 min |
| `usdt_usd`, `usdt_krw`, `usd_krw` | prețul USDT pe Coinbase și Upbit; cursul oficial (piața: `USDT`, `USDT`, `KRW`) | 5 min / la schimbare |
| `dvol`, `inclinare_7z`, `inclinare_30z` | Deribit, BTC și ETH: volatilitatea așteptată; volatilitatea opțiunii pe creștere minus cea pe scădere, la delta 25% (minus = apărarea costă mai mult). Puncte pe an | 5 min |
| `predictie` | probabilitatea 0–1; piața = numele scurt al întrebării Polymarket (primele 40 după volum) | 5 min |
| `frica_lacomie` (`TOATE`), `etf_flux` (`BTC`, `ETH`; USD pe zi) | cifre „ale zilei”, cu `t_produs` | zilnic |
| `stabile_usd` (`TOATE`, `USDT`, `USDC`…) | câți dolari digitali există | 1 oră |
| `rezerve_burse` | câte bucăți stau în portofelele știute ale burselor pe Ethereum | 30 min |
| `presa_articole` | în câte publicații diferite a apărut moneda în ultima oră (GDELT) | 15 min |
| `loc_aplicatii`, `loc_finante` | locul în App Store SUA, pe aplicație (`Coinbase`…); 101 = nu e în primele 100 | 30 min |
| `vizite_wikipedia` | câte vizite a avut ieri pagina monedei, cu `t_produs` | zilnic |

La minut se păstrează 14 zile, la 5 minute 180 de zile, apoi o cifră pe zi, mereu. Monedele se scriu ca pe Kraken, fără `PF_`: `BTC`, `FET`, `AAPLX`.

## 3. Evenimentele
`fel`: anunț, știre, preț, volum, poziții, finanțare, primă, contract, lichidare, blockchain, maestru, predicție, calendar, sentiment, fonduri, stabile, vogă, opțiuni (lista: `FELURI` din `cititori/__init__.py`).
`tarie`: 1 = de știut, 2 = ieșit din comun, 3 = clar, 4 = mare, 5 = cum se vede de câteva ori pe an la acea piață. `sens`: +1 spre LONG, −1 spre SHORT, gol = nu presupunem. Tăria și sensul sunt **reguli de triere, nu dovezi**: niciuna nu a trecut un test pe trecut. Sensul anunțurilor vine din protocolul echipei ANUNȚURI și se schimbă după verdictul lor.
Același lucru nu intră de două ori din aceeași sursă (`cheie`); o corectură e un rând nou. `date` are cifrele și, unde există, `titlu_original` și `adresa`.

## 4. O sursă nouă: un fișier în `cititori/` și un test
```python
from . import Citit, ev                       # în afara pachetului: from pariuai.oracol.cititori import Citit, ev

class Cititor(Citit):
    id, nume, fel = "exemplu", "Exemplu", "sentiment"     # id: scurt, nu se mai schimbă; nume: pentru om
    ritm_s = 300                                          # la câte secunde
    gazde = {"api.exemplu.com": 1.0}                      # gazda -> pauza minimă între două cereri (s); numai aici are voie, numai https
    serii = {"exemplu_scor": 300}                         # 60 / 300 / 3600 = cel mult una la atâtea secunde; 0 = la schimbare; 1 = cifre cu dată
    usor = False                                          # True: o singură cerere mică; merge și în ferestrele P+V, la jumătate de ritm

    def citeste(self, net, acum):
        d = net.json("https://api.exemplu.com/scor")
        self.text = f"scorul e {d['scor']}"               # ultimul lucru aflat, o propoziție pentru ecran
        E = [ev("sentiment", "Scorul a sărit la 12", ["BTC"], sens=1, tarie=2, t_produs=d["t"], cheie=d["t"], scor=12)]
        return E, [("exemplu_scor", "BTC", d["t"], d["scor"])]      # (serie, piață, t_produs sau None, valoare)
```
- O citire ține câteva secunde cel mult, fiindcă toți stau la rând la același fir. O tură lungă se face în felii: `self.continua = 5` (cheamă-mă din nou peste 5 s). `faza = 45`: mereu la 45 s după multiplul ritmului.
- `self.tine` (dicționar mic, JSON) se păstrează peste reporniri; `self.comun["contracte"]`, `["preturi"]`: ce are contract pe Kraken și la ce preț; `raise Asteapta(10)` dacă încă lipsesc; `self.istoric(serie, piata, de_la)`: ce am scris noi înainte.
- `oprit = "motivul"`: rămâne în depozit, dar nu e chemat și nu apare între surse (motivul se vede în `stare.json`, la `oprite`). Se pornește ștergând rândul.
- Orice eroare se aruncă, nu se ascunde: se vede pe ecran, iar ceilalți merg mai departe. Mai multe surse într-un fișier: `CITITORI = [Una, Alta]`. Titlurile: o propoziție în română simplă.
- Se încearcă singur, pe rețeaua adevărată, fără să scrie nimic: `python -m pariuai.oracol.incearca fisierul_meu.py` (spune și ce nu e în regulă la formă). Testul: în `tests/test_oracol_cititori.py`, cu un răspuns fals în forma adevărată a sursei.

## 5. Rețeaua
Listă închisă de gazde (strânsă din cititori); o cerere odată; 429 sau 418 = pauză cât cere gazda, altfel 1, 2, 4… minute; 401, 403 sau 451 = sursa se oprește, se vede pe ecran și e întrebată o dată pe zi: nu se încearcă alte antete și alte drumuri. După 5 căderi la rând, pauze tot mai lungi, cel mult o oră; dacă nu răspunde nimeni, e internetul nostru și se încearcă din minut în minut.
**Condițiile surselor.** O sursă care spune că nu vrea citiri automate nu se citește. Oprite azi: CoinGecko și GeckoTerminal (accesul fără cheie nu e pentru citiri programate; cu o cheie gratuită se poate), canalele Telegram Whale Alert și BWEnews (condițiile Telegram interzic strângerea automată a mesajelor). Fără o interfață oficială pentru programe, dar fără o interdicție găsită: anunțurile Binance și Upbit (adresele folosite de site-urile lor) și tabelul Farside (fonduri ETF). GDELT, DefiLlama și alternative.me trebuie numite ca sursă unde se arată datele lor.
Ferestrele P+V (din 5 în 5 ore de la 1798074000, cu 3 minute înainte și 15 după): numai cititorii ușori, la jumătate de ritm.

## 6. Starea pentru ecran: `date/oracol/stare.json`, la 10 s
Forma din contractul Colectorului (`surse`, `ultimele`, `azi`, `piete_fierbinti`), plus: la fiecare sursă `evenimente_azi`, `cifre_azi`, `erori_azi`, `ritm_s`, `eroare`; sus `text`, `oprite` (`nume`, `motiv`) și `proces` (`procesor_pct`, `memorie_mb`, `baza_mb`, `retea_ocupata_pct`, `chemare_tarzie_s` = cu cât întârzie chemarea unui cititor). `stare`: `pornire`, `merge`, `fara_surse`. O sursă: `vie`, `tace` (a cerut pauză), `cazuta`, `refuzata`, `oprita` (nu se poate încărca). Jurnalul procesului: `date/oracol/proces.log`.
