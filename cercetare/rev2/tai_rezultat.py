"""Bilanțul rev. 2 (programul 10): TAI_rezultat_rev2.json — verdicte (respins / insuficient / merită confirmare prospectivă), cu sursa
fiecăruia (fișierele agregate din cercetare/rev2 și starea prospectivă citită pe stație). Fără date private, fără căi locale."""
import json, sys, time
R = "/home/claude/tranzactionare-aicsm/cercetare/rev2/"
st = json.load(open(sys.argv[1], encoding="utf-8")) if len(sys.argv) > 1 else {}
j = lambda f: json.load(open(R + f, encoding="utf-8"))
agr, ip, par, g5, h1, rep, e11, v1v2 = (j("rezultate_agregate.json"), j("ipoteze_rezultat.json"), j("paritate_b_oglinda_rezultat.json"), j("grup500_rezultat.json"),
                                       j("h1v_nasdaq_rezultat.json"), j("reproducere_rezultat.json"), j("e11_voci_rezultat.json"), j("ipoteza_v1_v2_rezultat.json"))
sel = agr["programul_2_3"]["selectie_B_risc_egal"]
out = {
    "mandat": "issue #1, revizia 2 (simulare, cotații reale, bani virtuali)", "generat_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "reproducere": rep["rezumat"],
    "verdicte": [
        {"program": 1, "subiect": "integritatea lecțiilor M43-net (orele de finanțare pe segmente, recepția ratelor)", "verdict": "corectat",
         "dovada": "grila de 496 de cazuri (v1: 100 acceptări + 28 respingeri eronate); pe datele efective 0 lecții intrate / ieșite; rata sosită după observație = lipsă (t08)"},
        {"program": 2, "subiect": "unde se pierd banii", "verdict": "descriptiv",
         "dovada": agr["programul_2_3"]["unde_se_pierde"]["toate_eligibile"]},
        {"program": 3, "subiect": "B (refuză E_net < −15 pb) la risc egal", "verdict": "insuficient — merită confirmare prospectivă (oglinda)",
         "dovada": {"toate_percentila_vs_200_aleatoare": sel["toate"]["aleator_potrivit_200"]["B_percentila"], "ultimele_24h": sel["ultimele_24h"]["aleator_potrivit_200"]["B_percentila"],
                    "48h_anterioare": sel["48h_anterioare"]["aleator_potrivit_200"]["B_percentila"], "infirmare": agr["programul_9_infirmare_B"]["verdict"],
                    "paritate_regula_oglinzii_H03": par["verdict"], "grup_500_USD": g5["verdict"]["B_selectie"]}},
        {"program": 3, "subiect": "grupul intrărilor ≥ 500 USD noțional", "verdict": "nedecis (diagnostic, fără prag)", "dovada": g5["verdict"]["grup_500"]},
        {"program": 4, "subiect": "R07 orar în laboratorul virtual", "verdict": "insuficient (fără semnale prospective încă)",
         "dovada": "paritate flux ↔ lot 14/14 pe 168 h; regula temporală unică a intrării (H04); întârzieri descriptive pe 13 semnale"},
        {"program": 5, "subiect": "H-V1: volumul relativ la străpungere", "verdict": "merită confirmare prospectivă (seria R07_volum)",
         "dovada": {"diferenta_net": ip["H-V1"]["diferenta_net"], "rezidual_BTC": ip["H-V1"]["diferenta_reziduala"], "Holm": ip["corectie_Holm_2_ipoteze"],
                    "validare_volum_H05": v1v2["validare_H05"]["schimbari_clasificare"]}},
        {"program": 5, "subiect": "H-D1: dispersia după costuri", "verdict": "respinsă", "dovada": ip["H-D1"]["verdict_regula"]},
        {"program": 6, "subiect": "finanțarea A2 + ipoteza P (persistență, cost, echilibrare)", "verdict": "insuficient (prospectiv de la 22.12 00:00 UTC)",
         "dovada": "27 de strategii decise la timp la prima graniță; execuțiile de la 01:00 UTC; lacunele din ID-uri (H06)"},
        {"program": 7, "subiect": "stopul 1,25× la risc inițial egal", "verdict": "respins ca regulă de stop: câștigul vine din mărime, nu din mutarea stopului",
         "dovada": agr["programul_7_stop"]["toate"]},
        {"program": 7, "subiect": "capacitatea la 0,25 / 0,5 / 1× (revizuită H07)", "verdict": j("capacitate_v2_rezultat.json")["verdict_capacitate"],
         "dovada": j("capacitate_v2_rezultat.json")["capacitate"]},
        {"program": 8, "subiect": "vocile Wall TAI (eliminare, informație incrementală)", "verdict": "respins: nicio voce nu aduce informație distinctă de zero",
         "dovada": e11["verdict"]},
        {"program": "§5 Tipare", "subiect": "H1V pe Nasdaq (QQQX / US100 din fluxul existent)", "verdict": "insuficient (nu bate SHORT-ul aleator din aceleași zile); R04 SHORT respins",
         "dovada": h1["verdict"]},
    ],
    "sursa_prospectiva": st.get("sursa"),
    "cont_principal_simulare": st.get("cont_principal_simulare"),
    "laborator_virtual": st.get("laborator_virtual"),
    "oglinda": st.get("oglinda"),
    "finantare": st.get("finantare"),
    "ce_merita": st.get("ce_merita"),
    "versiune_instalata": (st.get("supraveghetor") or {}).get("versiune_buna"),
    "constatarea_principala": {
        "text": "Contul principal (bani virtuali) pierde după toate costurile în fiecare fereastră (24 h / 72 h / 14 zile: −28 / −26 / −24 pb pe noționalul inițial); "
                "B (refuză E_net < −15 pb) reduce pierderile, dar nu câștigă: pe istoric +16,5 R față de politica proporțională și −20,8 R față de numerar (10 zile); "
                "pe primele 12 intrări mature de la T0 le-a refuzat pe toate (egal cu numerarul): pierdere evitată 252,69 USD virtuali, câștig ratat 44,20 (+208,49 față de martor, la 100 USD risc pe intrare).",
        "ce_o_invalideaza": "pe istoric, avantajul lui B a dispărut în ultimele 24 h / 48 h (percentilele 31 și 12) și devine negativ fără cele mai bune 3 zile; "
                            "12 intrări din aceeași noapte nu sunt o probă: ar invalida-o o limită inferioară ≤ 0 pe blocuri de zile la ≥ 100 de episoade mature pe ≥ 30 de zile active",
        "ce_ramane_de_colectat": "oglinda până la 100 de episoade mature / 30 de zile (B, A, A_mic, stopul 1,25×); primele semnale R07 / R07_volum; zilele finale ale finanțării (A2, P, martorii)"},
    "teste_reproductibile": ["python tests/test_selectie_m43_net.py", "python tests/test_laborator_virtual.py", "python tests/test_laborator_oglinda.py",
                             "python tests/test_finantare_v2.py", "python tests/test_astra_voci.py", "python tests/test_reguli_flux.py", "python tests/test_ce_merita.py",
                             "python tests/test_capacitate_l1.py", "python cercetare/rev2/reproducere.py (clonă curată; analizele pe copia izolată)"],
    "revenire": "versiunile păstrate de supraveghetor (.versiuni) și backup-ul verificat din 21.12.2026 21:08 RO (restaurare validată); nimic din acest mandat nu atinge contul principal",
    "25_26_12": "se verifică numai pregătirea (testul cu termen 28.12 rămâne distinct); nu se activează nimic",
    "regula_paginii": "„Ce merită tranzacționat?”: sub 100 de rezultate mature = în colectare; nimic promovat automat; poarta LIVE închisă",
    "protectii": "niciun ordin extern, nicio cheie, nicio schimbare de profil / limite / levier / validări; M26 și poarta neatinse",
}
import os
nume = os.environ.get("NUME", "TAI_rezultat_rev2.json")
json.dump(out, open(R + nume, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(out["verdicte"]), "verdicte")
