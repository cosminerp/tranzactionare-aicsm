# Electric Wall TAI · M32-E2.8

**Simulare · 17 decembrie 2026** · [Versiune și rezultate](docs/M32-E2.8/README.md) · [Rezultate agregate JSON](docs/M32-E2.8/rezultate.json)

Panoul local de la [127.0.0.1:8765](http://127.0.0.1:8765/) afișează ediția lângă logo. Această versiune adaugă levier adaptiv pentru intrările simulate, verificarea costurilor pe sens, recuperarea decontărilor și evaluarea separată a prognozelor. Profitabilitatea pe date viitoare rămâne nedemonstrată.

## Documentație istorică · PariuAI

Aplicație locală (Windows, Python 3.12) care tranzacționează în **simulare** pe Kraken Futures (~178 de piețe: crypto, acțiuni tokenizate, câteva tradiționale), cu 10.000 USD virtuali și prețuri reale. Bani reali: niciodată până nu trece poarta statistică din `PLAN_CERCETARE.md` (U7).

## Starea la 9 decembrie 2026, 18:40 (sinceră)

- Contul demo: 9.774 USD (−2,3%). 19 tranzacții „de învățare” din 8.12 (9 LONG, 10 SHORT); 14 închise, 6 câștigătoare; SHORT −75 USD, LONG −13 USD.
- Niciun avantaj dovedit încă. Rețeaua orară: 6 neuroni, 2.670 de preziceri verificate, direcție corectă 48% la cele mai sigure 20% (nivel de monedă).
- Pe 7–8.12 piața a urcat în 80% din pozițiile de studiu, iar vocile trend / relații / maeștri / ml / revenire au avut direcția corectă în doar 10–20% din cazuri (modelul rămăsese pe „scade”).

## Ce conține

| Unde | Ce |
|---|---|
| `pariuai/engine.py` | bucla orară: date, decizie, tranzacții, tranzacții de învățare (24/zi, LONG și SHORT) |
| `pariuai/brain.py` | vocile AI (LightGBM pe familii de trăsături), validare purjată, ponderi, scor economic E_net |
| `pariuai/neuronal.py` | rețeaua care crește singură (numpy): un neuron încercat la fiecare pas, păstrat doar dacă ajută pe date nevăzute; variantă orară (prezice 6 h) și la minut (bare de 5 min, prezice 60 min); în umbră |
| `pariuai/laborator.py`, `validare.py` | conturi virtuale pe strategii (experimentele D1–D10), poziții de studiu, promovare |
| `pariuai/news.py`, `stiri_*.py` | colectarea știrilor, legarea de piețe, ton |
| `pariuai/broker.py`, `risk.py`, `cost.py` | simulatorul de execuție (comision, alunecare, spread, funding), risc, cost pe instrument |
| `pariuai/contabilitate*.py` | registru contabil, reconciliere, situația P&L, testarea controalelor |
| `pariuai/web.py`, `panou.py`, `radar_*.py`, `static/` | panoul local (http://127.0.0.1:8765) |
| `run.py` | supraveghetorul: la cod nou rulează toate testele, repornește, urmărește 10 minute, revine singur |
| `tests/` | 55 de suite (rulate automat înaintea fiecărei actualizări) |

## Documente

- `PROTOCOL_CERCETARE.md` — protocolul de cercetare (ChatGPT, 7.12.2026): fișele B01–B20, arhitectura C, experimentele D1–D10.
- `PLAN_CERCETARE.md` — lista de lucru în ordine (ce e bifat, ce urmează).
- `AUDIT.md` — istoria tuturor schimbărilor, cu cifre înainte/după.
- `CERCETARE.md`, `JURNAL_*.md` — jurnalele celor cinci culoare de lucru (AI, Știri, Radar, Contabilitate, Laborator).
- `STARE_LA_PAUZA.md`, `MAESTRI.md`, `MANDAT_CHATGPT.md`, `CITESTE-MA.txt`.

## Ce NU e aici

Folderul `date/` (baza de date cu prețuri, știri și tranzacții, setările, modelele antrenate) și mediul Python. Nu există chei API în cod.

## Întrebări deschise, pentru o părere din afară

1. De unde poate veni un avantaj net după costuri pe orizont de 1–6 ore, pe aceste piețe? Ce din `PROTOCOL_CERCETARE.md` merită făcut întâi, văzând rezultatele de până acum?
2. Rețeaua din `neuronal.py`: creșterea „neuron cu neuron” cu acceptare pe o fereastră de validare care se mută — cum evităm să se potrivească pe zgomotul validării? Ce intrări lipsesc?
3. Ponderea vocilor: recent (48–72 h) față de context (regim, volatilitate, știri) — vezi R8 în plan.
4. Tranzacțiile de învățare au E_net negativ la intrare (−13…−15 pb). Cum explorăm fără să învățăm din zgomot?
5. Simulatorul (`broker.py`, `cost.py`): e realist la execuție? Ce ar supraestima profitul?
