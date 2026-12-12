"""Etichetele lotului 2 (M2 / mandatul 07 §5; culoarul Știri, rularea 39, 12.12.2026 ~09:05–09:30 ora României).

Lotul: `rapoarte\\stiri_lot2_perechi.json`, construit de aplicație la 12.12.2026 06:01:30 ora României după regula
preînregistrată în `stiri_lot2` (rularea 35): 205 perechi din 938 de titluri (11.12 04:00 UTC → 12.12 04:01 UTC),
amprenta 411f8402d2c6. Clasa perechii nr = caracterul nr (D duplicat / C aceeași poveste / K contradicție sau corecție /
A alt eveniment / I incert), ca în `stiri_lot`.

Cum (etichetare oarbă, prin construcție):
- S-a citit NUMAI fișierul public al lotului (numărul, titlurile, sursele, distanța în ore). NU s-au citit
  `stiri_lot2_intern.json` (straturile), similaritățile MiniLM (lucrarea `stiri_minilm_lot_2` nu există încă: se pune
  abia când modulul acesta e instalat) și nici decizia vreunei metode.
- Etichetatorul 1: Claude (sesiunea culoarului), titluri + surse + ore, în ordinea lotului, înaintea citirii celorlalte două.
- Etichetatorii 2 și 3: doi agenți Claude separați, fiecare cu un fișier propriu, cu perechile în altă ordine amestecată
  (semințele 3902 / 3903) și cu A / B inversate la întâmplare, NUMAI cele două titluri și același ghid scris (clasele de
  mai sus, 6 exemple de calibrare din lotul 1); fără acces la alte fișiere. Răspunsul lor a fost doar „gata”.
- Acordul (binar unire D/C / separare A/K, I exclus): Cohen κ 1-2 0,849, 1-3 0,914, 2-3 0,932; Fleiss κ 0,898
  (190 / 204 unanime). Majoritatea (`stiri_lot._vot`): A 136 / C 63 / D 6 / K 0 / I 0.
- Spus deschis: toți trei sunt modele Claude, nu oameni; 2 și 3 au același ghid. Majoritatea nu are nicio contradicție
  reală (K): criteriul c) al examenului („contradicțiile reale unite ≤ ale reperului”) e îndeplinit trivial pe lotul 2;
  contradicțiile rămân testate pe coloana sintetică a lotului 1 (cunoscut: candidatul 3/18, reperul 2/18).

Numai date pentru examen: nu schimbă gruparea, vocea știri, deciziile, ordinele sau mărimile. Influența pe ordine = 0.
"""

AMPRENTA = "411f8402d2c6"

ETICHETE = {
    "1": (
          "AAAAAAAACAACACAAAAACDCAAAAACAAAACAACCACAACCACCAAAA"
          "AAACCDDACCCAAAAAAAAAACAACAAAAAACCAACCCACCAACACCAAA"
          "CACCACADAAAAKCAAACAAAACCAACAAAACCAAAACACCACAACACCC"
          "AACCADACCAACACCACACACADAAAAAAAAACACCAACACACCCAACAC"
          "CAAAA"
    ),
    "2": (
          "AAAAAAAACAACACAAAAACDAAAAAAAAAAACAACCAAAACAAACAAAA"
          "AAAACDDACCCAAAAAAAAAACAACAAAAAACCAACCCACCAACAACAAA"
          "CAACACADAAAAACAAACAAAACCAACAAAACAAAAACACAACAACAACC"
          "AACCADACCAAAAACACAAACADAAAAAAAAACACCAACACACCCAACAC"
          "CAAAA"
    ),
    "3": (
          "AAAAAAAACAACACAAAAACDAAAAAAAAAAACAACCACAACCAACAAAA"
          "AAACCDDAICCAAAAAAAAAACAACAAAAAACCAACCCACCAACACCAAA"
          "CAACACADAAAAACAAACAAAACCAACAAAACAAAAACACAACAACAACC"
          "AACCADACCAACACCACAAACADAAAAAAAAACACCAACACACCCAACAC"
          "CAAAA"
    ),
}
