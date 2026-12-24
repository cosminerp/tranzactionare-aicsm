# Știri: ton, legare, reacția prețului (24.12.2026)

**Răspuns:** știrile sunt legate corect de piață, dar tonul e corect doar cam la jumătate din titluri. După ce aplicația primește știrea, prețul nu mai merge în sensul tonului: **NU TRECE**. Vocea știri nu merită pondere în plus.

**1. Corectitudine.** 560 de titluri (două loturi a 280; 240 legate + 40 nelegate în fiecare). Etichetele sunt ale unui model Claude, **nu ale unui om**, puse înainte de a vedea eticheta aplicației.

| Lotul B (nefolosit la reparație), 240 de titluri | Acuratețe | Macro-F1 | Semn opus |
|---|---|---|---|
| tonul folosit de voce | 47,5% | 0,464 | 28 |
| tonul din umbră, înainte | 56,2% | 0,557 | 16 |
| tonul din umbră, reparat | 59,2% | 0,583 | 13 |

- Câștigul reparației: +2,9 puncte (interval 95%: 0,4 … 5,4). Pe lotul A, din care am scris regulile, 55% → 66%: cifra aceea e optimistă.
- Legarea de piață: precizie 97% (A) și 96% (B); 7 și 9 legături ratate. Greșelile sunt mai ales eticheta MACRO pusă pe titluri despre altceva.
- Reciclare: 73 din 240 de titluri (30%) repetă o poveste din ultimele 72 h. Regula aplicației prinde 73% dintre ele, cu precizie 78%. Comparația veche de titluri (Jaccard 0,85) prinde 16%.
- 29% dintre titlurile din B descriu un preț deja mișcat, 29% sunt comentarii, 42% sunt evenimente. La evenimente tonul din umbră e cel mai slab (42%).

**2. Reparat** (`modificari.patch`; `stiri_ton.py`, `stiri_alias.py`, `tests/test_stiri_38.py`): inflație și dobânzi, „inflows drop / outflows ease”, „after record high”, „ending ban”, „ends talks”, minime pe un an, restricții la export, amenințarea cuantică drept temă; Stacks și Stellar se leagă în context crypto (13 titluri în plus din 25.752, toate corecte la citire). Rămân greșite: ironia, două firme în același titlu, lansările de produse, cererile de vânzare spuse indirect.
Teste: 39 din 39 pentru știri, plus `test_v16.py`. Suita completă nu a fost rulată.

**3. Prețul după recepție** (crypto, 3.217 evenimente live, 18 zile, minus BTC, tonul vocii): brut −1,0 / −4,3 / +2,7 pb la 1 / 6 / 24 h; net −27 / −31 / −25 pb. Tonul reparat: +0,1 / +1,3 / +13,6 pb brut, net negativ. Niciuna din cele 87 de variante nu rezistă corecției Holm.
- Deja făcut la recepție: tonul vocii are +57 pb în cele 24 h dinainte și +3 pb în cele 24 h de după, deci circa 95%. Întârzierea mediană publicare–recepție: 8 minute.
- Mărimea mișcării după știre: de 1,05–1,12 ori martorul, nesemnificativ pe zile.
- Cel mai bun caz, ales după ce am văzut cifrele: știrile ETF la 6 h, +27 pb brut, +2,5 pb net, t = 0,5. Se poate doar preînregistra pe date noi.

**Limite:** știri live există numai din 6 decembrie, deci cerința cu trei perioade nu se poate verifica. Intervalul la 24 h e larg (−18 … +20 pb), așa că un efect mic nu e exclus. Lotul B l-am etichetat știind regulile, dar nu rezultatul lor.

**De știut:** `exchange.asset_class` pune petrolul, cuprul, PAXG/XAUT, SNDK, SKHY, SAMSUNG, NBIS, SPCXX și OPENAIX la „crypto”, deci aplicația le compară cu BTC. Nu am schimbat asta (atinge motorul).

**Recomand:** se integrează patch-ul (tonul rămâne în umbră), vocea știri nu primește pondere, `asset_class` se corectează separat, cu test.
