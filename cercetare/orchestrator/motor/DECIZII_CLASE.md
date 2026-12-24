# Clasa piețelor: ce decizii viitoare se schimbă
**Ce s-a reparat.** 19 perpetue Kraken cădeau la „crypto” numai pentru că numele lor lipsea din liste. Acum sunt scrise explicit în `exchange.NE_CRYPTO`, după categoria publicată de bursă:
- **tradițional:** WTIOIL, BRENTOIL, XCU, PAXG, XAUT
- **acțiuni:** SNDK, SKHY, SAMSUNG, NBIS, MRVL, SOXL, SOXS, EWY, EWZ, SPCXX, ANTX, OPENAIX, OURAX, MOONSHOTX

În baza de probă, 13 dintre ele sunt între cele 184 de piețe urmărite. Celelalte 6 (MRVL, EWY, EWZ, ANTX, OURAX, MOONSHOTX) contează numai dacă bursa le listează și intră în urmărire.

## Se schimbă, pentru aceste piețe
| Decizie | Înainte | După |
|---|---|---|
| Acoperirea cu BTC (`hedge_target`) | pozițiile lor cereau acoperire în BTC | nu mai cer; acoperirea existentă scade la prima ajustare |
| Direcția, încrederea și mărimea | piața-lider BTC, codul clasei 0 | piața-lider SPYX, codul 1 (acțiuni) sau 2 (tradițional) în trăsături, în al doilea creier și în contextul vocilor |
| Efectul știrilor | reacția medie a monedelor | reacția medie a clasei lor |
| Brațele relative din laborator | intrau între cele 40 de monede | nu mai intră; acoperirea virtuală nu le mai numără |
| ANTX, OURAX, MOONSHOTX | birou crypto C04 | birou de acțiuni E08, deci M15 intră pe ele numai în sesiunea bursei din SUA |
| Semnalul din 15 ani (fără vot) | jumătate din semnalul BTC | jumătate din semnalul SPY |

**La următoarea antrenare** modelele învață cu clasele corecte, deci și celelalte piețe pot primi semnale puțin diferite.

## Nu se schimbă
- Levierul maxim: vine din tabelul de marjă al bursei, pe fiecare contract.
- Pozițiile deja deschise: mărimea, stopul și levierul lor rămân.
- Lista piețelor urmărite, cât timp setarea `piete` este „toate” (valoarea implicită). Dacă e pusă pe „crypto”, cele 19 ies din listă; pe „actiuni”, intră.
- P+V, H-V1, M26, trendul săptămânal și modelul zilnic: nu folosesc clasa.

**Controlul C9** (acoperirea BTC) judecă fiecare moment cu clasa folosită atunci; ora schimbării se scrie o singură dată în tabela `migrari`. Fără asta, prima verificare după instalare ar fi dat o alarmă falsă.
