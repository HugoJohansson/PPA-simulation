# Plan – PPA-simulering Ersbo Syd

Varje fas har ett mål, uppgifter, krav för att räknas som klar och en rekommenderad modell.
Claude Code stannar efter varje fas och väntar på godkännande.

Fas 0–2 behöver ingen ENTSO-E-token. Fas 3 kräver token.

---

## Fas 0 – Uppsättning  *(Sonnet)*
- Skapa `requirements.txt`, filerna enligt strukturen i CLAUDE.md (tomma funktioner med
  docstrings) och mapparna `data/` och `outputs/`.
- I `main.py`: läs in `config.yaml` och skriv ut de viktigaste parametrarna.
- `git init` och en första commit.

**Klar när:** `python main.py` skriver ut konfigurationen, `pytest` körs utan fel och `.env` och
`data/` är gitignorerade.

## Fas 1 – Väderdata  *(Sonnet)*
- I `data.py`: hämta `wind_speed_10m` och `wind_speed_100m` för koordinaterna i config,
  2010-01-01 till 2024-12-31, med `requests` från Open-Meteos Historical Weather API
  (`models=era5`, `wind_speed_unit=ms`).
- Spara som parquet i `data/`. Finns filen redan läses den in i stället.

**Klar när:** timindexet är komplett och utan NaN, och en figur med månadsmedelvind per år visar
rimliga nivåer, ungefär 6–9 m/s på 100 m.

## Fas 2 – Produktion  *(Sonnet bygger, Opus 5.5 high granskar)*
- Räkna om vinden till navhöjd med power law, v_nav = v_100 · (h_nav / 100)^α. Beräkna α per
  timme från förhållandet mellan vinden på 10 och 100 m, eller använd fast α ur config. Välj ett
  av alternativen och motivera valet.
- Effektkurva: lista windpowerlib-turbiner på land med minst 6 MW och föreslå den närmaste
  moderna. Vänta på Hugos val. Normera kurvan till 0–1 och skala till parkens kapacitet.
- Dra av totala förluster enligt config.

**Klar när:** årsproduktionen för 2010–2023 ligger inom ±10 % av OX2:s ~750 GWh för vinddelen
(teknisk beskrivning 2026), dvs. CF ungefär 0,36–0,44 med 216 MW. Ändrat 2026-12-15: det tidigare
målet 0,28–0,36 byggde på 300 MW och 850 GWh, som gäller hela parken med sol och batteri.
Justeras modellen för att nå dit ska det ske via dokumenterade parametrar.
Figurer: varaktighetskurva och månadsproduktion.

## Fas 3 – Prisdata och validering  *(Sonnet, kräver token)*
- I `data.py`: hämta SE3:s day-ahead-priser för 2024 och faktisk vindproduktion i SE3
  (`psr_type="B19"`) med entsoe-py. Aggregera till timmedel och spara som parquet.

**Klar när:** invariant 6 går igenom. Redovisa korrelationen mellan den simulerade timprofilen
och ENTSO-E:s faktiska vindproduktion i SE3 (förväntat r > 0,6), med en figur över en vecka.

## Fas 4 – Volymer  *(Opus 5.5 high)*
- I `contracts.py`: beräkna E och shaped-profilen (månad × timme på dygnet) från 2010–2023 och
  skriv funktioner som ger V_t för PaP, baseload och shaped.
- Testa invariant 3 med handräknade fall och med riktig data.

**Klar när:** testerna går igenom. Redovisa E i GWh och jämför med OX2:s ~750 GWh för vinddelen.

## Fas 5 – Avräkning  *(Opus 5.5 high, testerna skrivs först)*
- Skriv först testerna för invariant 1, 2, 4 och 5 i `test_contracts.py`. Använd små
  handräknade fall, till exempel 3 timmar med priserna 10, 50 och 90 EUR/MWh.
- Skriv sedan funktionerna för P_t och X_t i `contracts.py`.
- Kör alla 9 avtal på 2024. Resultatet är en tabell (DataFrame) med en rad per timme och avtal.

**Klar när:** alla invarianter går igenom och de 9 avtalen är körda på hela 2024.

## Fas 6 – Analys och figurer  *(Sonnet)*
**Tabell**, som csv och markdown i `outputs/` med 9 rader per part: realiserat eller effektivt
pris, skillnad mot spot, standardavvikelse för månadsresultaten och sämsta månad.

**Figurer:**
1. Värmekarta 3×3 med realiserat pris för producenten (volym × pris).
2. Stapeldiagram per avtal, producent mot köpare.
3. Kumulativt kassaflöde över året, 9 linjer.
4. Månadsresultat per avtal.
5. Exempelvecka med q_t, V_t för baseload och shaped, S_t och X_t.

**Klar när:** alla figurer sparas i `outputs/` och har axlar med enheter.

## Fas 7 – Känslighet och README  *(Sonnet bygger, Opus 5.5 high granskar slutsatserna)*
- Variera K med ±10 %, bredden på collarn (±5, ±10 och ±20 EUR/MWh) och δ.
- Undersök om rangordningen mellan avtalen ändras.
- Skriv en README med syfte, metod, antaganden, resultat och begränsningar.

## Fas 8 – Rättvist K per volymstruktur  *(steg 2, tillagd 2026-12-18)*
- K_v = c_v · B. c_v är capture rate (volymviktat spotpris / medelspotpris) för volymstrukturen,
  medel av SE3-åren 2016–2023 med samma E och profil som avtalet. B är förväntat baseloadpris.
- Samma 9 avtal på 2024 med K_v för Fast och collar centrerad kring K_v. Spotrabatten oförändrad.

**Klar när:** tester för capture rate och K_v går igenom, och `outputs/fair_K.md`,
`outputs/results_fair_K.md` och en figur jämför avtalen med rättvist K.

## Fas 9 – K satt i förväg  *(tillagd 2026-12-19)*
- B = terminspris för SE3 helår 2024 (systempris + EPAD) vid stängning i december 2023, med källa
  i config.yaml, i stället för facit (medelspot 2024).
- c_v viktas mot senare år: w_y = 0.5^((2023 − y)/h), h = 2 år.

**Klar när:** tester för omräkning och vikter går igenom, och `outputs/forward_K.md`,
`outputs/results_forward_K.md` och figur 7 jämför fas 8 och fas 9.

---

## Utanför v1 (möjliga steg 2)
- Flera år och blockbootstrap för fler syntetiska år
- Rättvist PPA-pris per avtal
- SE2 mot SE3 (byt `price_area` i config)
- Fysisk PPA med obalanskostnader
- Produktionsstopp vid negativa priser
- Sol och batteri, alltså hela Ersbo Syd
- Köparens egen lastprofil
