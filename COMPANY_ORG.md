# Compania Pariu AI — organigrama operațională

Mandat: `MANDAT_COMPANIE.md` (10.12.2026). Stare: FAZA A/B, **în umbră** (nu trimite ordine, nu atinge contul demo).
Fiecare funcție de mai jos e cod cu intrări, stare, algoritm, ieșiri și teste — nu un agent care conversează.

| Funcție | Unde | Ce face azi | Statut |
|---|---|---|---|
| Registru (CDO) | `pariuai/company/registry.py` | 20 de birouri; fiecare instrument REAL are un birou primar; monedele stabile excluse; birou cu < 3 instrumente sau FX = `research_only` | IMPLEMENTAT, TESTAT SINTETIC, TESTAT PE REPLAY REAL |
| Contracte de date | `company/contracts.py` | `Opportunity`, `PortfolioIntent`, `RiskVerdict`, cu versiune de schemă | IMPLEMENTAT |
| Birouri (Head Trader + specialist) | `company/desks.py` | specialist pe birou: estimează câștigul NET (pb) pentru LONG și SHORT pe fiecare instrument eligibil, învățând doar din scenariile maturizate ale propriilor piețe (regresie ridge + contracție spre companie); top 2 LONG + 2 SHORT; ideile fără avantaj = EXPERIMENT | IMPLEMENTAT, TESTAT SINTETIC, TESTAT PE REPLAY REAL |
| CIO | `company/portfolio.py` | un simbol o singură dată (conflictele se notează), doar idei cu avantaj estimat, mărime = Kelly fracționat 0,10, plafoane: 10% pe poziție, 35% pe birou, 60% pe clasă și sens, 100% brut (capitalul o singură dată) | IMPLEMENTAT, TESTAT SINTETIC |
| CRO | `company/risk_control.py` | verdict independent (își recalculează limitele), fail-closed: fără cotație / spread ≥ 1% / decizie mai veche de 2 h / stop atins = blocat; limite certificate (3% zi, 10% total), nu cele relaxate pe demo | IMPLEMENTAT, TESTAT SINTETIC |
| COO | `company/orchestration.py: ciclu` | o bară = un ciclu, o singură dată; istoricul se reia singur la prima rulare; chemat o dată pe oră din `engine._companie` | IMPLEMENTAT, TESTAT PE REPLAY REAL |
| CFO / Audit | `company/orchestration.py: _evalueaza, raport` | rezultatul fiecărei bare o singură dată, după maturizare; compania față de generația existentă (top 2+2 după ansamblu, aceeași expunere) și față de aleator (aceeași expunere, 30 de trageri) | IMPLEMENTAT, TESTAT PE REPLAY REAL |
| Execuție (OMS/EMS) | — | nu există încă pentru companie; contul demo rămâne condus de motorul existent | NEÎNCEPUT |
| Position Manager | — | reevaluarea dinamică a pozițiilor | NEÎNCEPUT |
| Academia | motorul de scenarii `experiment_scenarii.py` (M3) + rețelele `neuronal.py` | scenarii LONG/SHORT pe fiecare piață și bară; registrul încercărilor al companiei lipsește | PARȚIAL |

Registre (SQLite, append-only): `comp_instrumente`, `comp_puls` (bătaia inimii pe birou), `comp_oportunitati`, `comp_portofoliu`, `comp_cicluri`.

Birouri la 10.12 (din piețele reale): `shadow` — C01 (10 instrumente), C02 (51), C03 (26), C04 (68), E01 (11, doar 1 cu cotație lichidă), E02 (5), E03 (4), R01 (5), R03 (3), I01 (3). `research_only` — E04, E05, E06, E08, R04 (niciun contract), E07, R02, S01 (un singur instrument sau FX), I02 (2, fără cotații lichide), S02 (de construit).
