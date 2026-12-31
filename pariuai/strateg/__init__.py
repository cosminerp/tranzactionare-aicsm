"""Strategul: o rețea care a învățat direct banii rămași după costuri, nu „sus sau jos”, pe toate zilele din 2018 încoace. Spune pentru fiecare piață cât ar ține, pe zile și săptămâni.

Cum a fost aleasă: cercetare/orchestrator/strateg/PROTOCOL.md, scris înaintea cifrelor. Pe 2025–2026, ani pe care nu i-a văzut: Sharpe 1,98 după costuri și finanțare (t 2,8), pe plus în amândoi. Lângă „Direcția”, cu un sfert din
risc și cu toate pragurile contului: 2,46 → 2,85 în 2025–2026, 1,74 → 1,83 pe 07.2022–2026, aceeași scădere maximă. E istoric, nu promisiune. Se judecă pe viu la 1.04 și la 1.07.2027, după regula scrisă acolo.

Ce face în fiecare zi, după miezul nopții UTC: citește tabelul modelului zilnic 2 (aceleași date publice, aduse deja de Contul AI; nu cere nimic de pe rețea), trece ultimele zile prin 16 rețele și scrie `date/curajos/strateg.json`.
Două feluri de rețele: „relativ” (fără direcția pieței și fără Bitcoin) și „liber” (poate ține și direcție), la risc egal. Poziția merge spre cea nouă cu 30% pe zi. Nu ține minte nimic de la o zi la alta: o repornire nu schimbă nimic."""
from pathlib import Path

RETELE = Path(__file__).with_name("retele.npz")
PARTE = 0.25                                                 # cât din risc: fixat în protocol, înainte de anii închiși
CORELATIE = 0.2                                              # cu „Direcția”, măsurată pe 07.2022–2024
_n = ((1 - PARTE) ** 2 + PARTE ** 2 + 2 * PARTE * (1 - PARTE) * CORELATIE) ** .5
DIRECTIA_ORI, STRATEG_ORI = (1 - PARTE) / _n, PARTE / _n      # 0,896 și 0,299: împreună, același risc ca înainte
PIETE, KVIU_MIN, KVARSTA_MIN = 100, 25, 30                   # primele 100 de contracte Kraken după volumul obișnuit, cu volum în 25 din ultimele 30 de zile și cel puțin 30 de zile de viață
VECHI_ZILE = 2                                               # o părere mai veche nu se mai folosește
PRIMA_VIE = 20_811                                           # 24.12.2026: prima zi de după tot ce a văzut la învățare; de aici se ține socoteala lui singur, pe hârtie
COST_HARTIE = 15e-4                                          # pe USD tranzacționat, la socoteala asta (în studiu, costul fiecărui contract: în medie 17 pb)
