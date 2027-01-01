"""Ce ține contul „Bursa”: 129 de fonduri de la bursa americană, pe tot ce există. Fonduri, nu contracte futures la rând: în prețul unui fond intră și rostogolirea contractelor, și dobânda, deci ce câștigă pe hârtie se putea chiar câștiga."""
CLASE = ("indici", "sectoare", "marfuri", "obligatiuni", "valute")
NUME_CLASE = {"indici": "Indici și țări", "sectoare": "Sectoare", "marfuri": "Mărfuri", "obligatiuni": "Obligațiuni", "valute": "Valute"}
_L = {
    "indici": "SPY:Statele Unite, S&P 500|QQQ:Nasdaq 100|IWM:Companii mici, SUA|DIA:Dow Jones|MDY:Companii mijlocii, SUA|IJR:Companii mici profitabile, SUA|VTV:Companii ieftine, SUA|VUG:Companii de creștere, SUA|EEM:Țările emergente|EFA:Țările dezvoltate|VGK:Europa|"
              "EZU:Zona euro|EWJ:Japonia|EWG:Germania|EWU:Marea Britanie|EWQ:Franța|EWI:Italia|EWP:Spania|EWL:Elveția|EWD:Suedia|EWN:Olanda|EWK:Belgia|EWO:Austria|EWA:Australia|EWC:Canada|EWH:Hong Kong|EWS:Singapore|EWT:Taiwan|EWY:Coreea de Sud|EWZ:Brazilia|EWW:Mexic|"
              "EZA:Africa de Sud|TUR:Turcia|INDA:India|EPI:India, companii profitabile|FXI:China, companii mari|MCHI:China|ASHR:China, Shanghai și Shenzhen|THD:Thailanda|EIDO:Indonezia|EPHE:Filipine|EPOL:Polonia|ECH:Chile|ARGT:Argentina|VNM:Vietnam|EIS:Israel|GREK:Grecia|ILF:America Latină",
    "sectoare": "XLK:Tehnologie|XLF:Finanțe|XLE:Energie|XLV:Sănătate|XLI:Industrie|XLY:Cumpărături|XLP:Alimente și casă|XLU:Curent și apă|XLB:Materiale|XLRE:Imobiliare mari|XLC:Comunicații|SMH:Cipuri|SOXX:Cipuri, lista largă|IBB:Biotehnologie|XBI:Biotehnologie, companii mici|KRE:Bănci regionale|KBE:Bănci|"
                "ITB:Constructori de case|XHB:Case și mobilă|XRT:Magazine|IYT:Transporturi|JETS:Companii aeriene|TAN:Energie solară|ICLN:Energie curată|ARKK:Inovație|IGV:Programe de calculator|FDN:Internet|MOO:Companii agricole|URA:Uraniu|LIT:Litiu și baterii|COPX:Mine de cupru|XME:Metale și mine|"
                "XOP:Exploatare de petrol|OIH:Servicii petroliere|GDX:Mine de aur|GDXJ:Mine mici de aur|SIL:Mine de argint|SLX:Oțel|IYR:Imobiliare",
    "marfuri": "GLD:Aur|IAU:Aur, al doilea fond|SLV:Argint|PPLT:Platină|PALL:Paladiu|CPER:Cupru|USO:Petrol american|BNO:Petrol Brent|UNG:Gaz natural|UGA:Benzină|DBA:Produse agricole|DBB:Metale industriale|DBC:Coș de mărfuri|GSG:Coș de mărfuri, cu mult petrol|CORN:Porumb|WEAT:Grâu|SOYB:Soia|CANE:Zahăr|WOOD:Lemn",
    "obligatiuni": "TLT:Statul american, peste 20 de ani|IEF:Statul american, 7–10 ani|IEI:Statul american, 3–7 ani|SHY:Statul american, 1–3 ani|TIP:Legate de inflație, SUA|LQD:Companii solide|HYG:Companii riscante|JNK:Companii riscante, al doilea fond|EMB:State emergente|AGG:Toate obligațiunile SUA|MBB:Ipotecare, SUA|"
                   "MUB:Orașe și state, SUA|BWX:State din afara SUA|VCIT:Companii, 5–10 ani",
    "valute": "UUP:Dolarul în sus|UDN:Dolarul în jos|FXE:Euro|FXY:Yenul|FXB:Lira sterlină|FXA:Dolarul australian|FXC:Dolarul canadian|FXF:Francul elvețian|CEW:Valute emergente",
}
FONDURI = {t: (c, n) for c, s in _L.items() for t, n in (x.split(":") for x in s.split("|"))}
CONTEXT = ("^VIX", "^VIX3M", "^TNX", "^IRX", "DX-Y.NYB")
TOATE = (*FONDURI, *CONTEXT)
