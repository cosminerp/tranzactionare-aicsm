# Modele AI din afară: Chronos-2 și Kronos, puse la examen pe piețele noastre

Întrebarea proprietarului, 27.12.2026: să găsim pe internet modele AI pe care să le punem în Pascal? Regula, scrisă înainte de cifre: în fiecare joi, iulie 2024 – decembrie 2026, modelul vede numai lumânările zilnice de dinainte și spune cât urcă fiecare piață în 7 zile. Trece dacă ordinea lui se potrivește cu ce a urmat (t ≥ 2,5) și aduce ceva peste Modelul zilnic 2 (t ≥ 2).

| Model | De unde | Săptămâni | Potrivirea ordinii | t | Peste Modelul zilnic 2 |
|---|---|---|---|---|---|
| Chronos-2, 120 de milioane de parametri | Amazon, Apache 2.0 | 129 | −0,039 | −2,8 | t −3,0 |
| Kronos-small, antrenat pe lumânări | NeoQuasar | 60 din 129, restul în lucru | −0,008 | −0,4 | t 0,0 |
| Modelul zilnic 2, al nostru | antrenat pe Kraken și Binance | 129 | +0,047 | +3,4 | – |

**Niciunul nu trece.** Chronos-2 a ales chiar pe dos; jumătate din ce spune e revenirea pe termen scurt, pe care analistul nostru o vede deja, iar ce rămâne (t −2,1) e prea puțin ca să se joace invers. Se potrivește cu ce au găsit alții: modelele generale de serii de timp nu bat reperele simple pe randamente. Amândouă erau deja pe calculator; nu s-a descărcat nimic.

`examen_comun.py`, `examen_kronos.py`, `examen_chronos2.py` rulează pe calculator; `nota.py` și `nota_peste_unghiuri.py` pun nota.
