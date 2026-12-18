# PPA-simulering – Ersbo Syd (SE3)

## Syfte
Jämför 9 PPA-strukturer (3 volymstrukturer × 3 prisstrukturer) för en hypotetisk vindpark
söder om Gävle (OX2:s planerade Ersbo Syd, endast vinddelen). Ett år (2024), timupplösning,
ur både producentens och köparens perspektiv.

Det är en **platt jämförelse**: samma indata och samma parametrar för alla 9 avtal, så att
skillnaderna enbart beror på avtalsstrukturen. Modellen är ingen prisprognos.

## Vem koden är till för
Hugo läser energisystemteknik (årskurs 3) och har gjort projekt i Python med numpy, pandas och
matplotlib, bland annat ODE- och stokastiska simuleringar (SEIR/SSA) och en dataanalys av
IMDb-data. Han har använt Claude Code lite.

Skriv koden så att han kan läsa och förstå varje rad:
- **Funktioner, inga klasser.** Korta funktioner som gör en sak.
- **Skript framför ramverk.** Inga CLI-ramverk, ingen pydantic, ingen src-layout.
- **Kommentera fysiken och ekonomin, inte Python-syntaxen.** Skriv formeln i en kommentar
  ovanför koden som räknar ut den, till exempel `# X_t = (P_t − S_t) · V_t`.
- **Varje funktion får en kort docstring** som säger vad den gör, vad den tar in och returnerar,
  och i vilka enheter.
- **Förklara nya begrepp första gången de används** (till exempel tidszonsmedvetet index eller
  parquet) i två–tre meningar i svaret, inte i koden.
- **Tydligt före smart.** Vektoriserad pandas är bra, men undvik långa kedjor av metoder och
  `apply` med lambda när en vanlig rad blir tydligare.
- Variabelnamn ska följa notationen nedan (`q`, `S`, `V`, `P`, `X`) där det går, så att koden
  och formlerna känns igen.

## Arbetssätt
- Arbeta fas för fas enligt `PLAN.md`. **Stanna efter varje fas**: redovisa vad som gjorts,
  testresultaten och en figur om fasen ger en, och vänta sedan på godkännande.
- Motivera varje designval kort. Ingen black box.
- Hitta aldrig på data, parametrar eller formler. Om något saknas: fråga, eller lägg in värdet i
  `config.yaml` med kommentaren `# ANTAGANDE:` och en motivering.
- Formlerna under "Definitioner" och testerna under "Invarianter" är låsta. Ändra dem aldrig
  utan att fråga.
- Säg ifrån om något i planen verkar fel innan du bygger vidare på det.

## Teknik
- Python 3.12 i en vanlig virtuell miljö (`python -m venv .venv`) med `requirements.txt`.
- Paket: pandas, numpy, matplotlib, requests, pyarrow, pyyaml, python-dotenv, entsoe-py,
  windpowerlib, pytest. Lägg inte till andra paket utan att motivera dem.
- Konfiguration: `config.yaml` läses med `yaml.safe_load` till en dict i `main.py` och skickas
  vidare till funktionerna. Inga magiska tal i koden.
- Data hämtas bara från de riktiga källorna: Open-Meteo (vind) och ENTSO-E (pris och faktisk
  vindproduktion).
- Cache: om filen redan finns i `data/` läses den in, annars hämtas den och sparas som parquet.
  Inget cache-bibliotek behövs.
- Tid: lagras internt som tidszonsmedvetet index i **UTC**. Konvertera till Europe/Stockholm bara
  i figurer. 2024 är skottår och har alltså 8784 timmar. Kontrollera med `assert` att indexet är
  komplett och saknar dubbletter.
- Enheter: pris i EUR/MWh, energi i MWh per timme, effekt i MW. Kvartspriser (från 2025-10-01)
  aggregeras till timmedel.
- Open-Meteo: ange alltid `wind_speed_unit=ms` (standard är km/h) och `models=era5`.
- Hemligheter: `ENTSOE_API_TOKEN` ligger i `.env` och läses med python-dotenv. Committa aldrig
  `.env`.

## Struktur
```
config.yaml        # alla antaganden och parametrar
main.py            # kör hela kedjan steg för steg, uppifrån och ned
data.py            # hämta vind (Open-Meteo) och pris + vindproduktion (ENTSO-E)
production.py      # vind -> navhöjd -> effektkurva -> MWh per timme
contracts.py       # volymer V_t, avtalspriser P_t och avräkning X_t
analysis.py        # tabell och figurer
test_contracts.py  # invarianterna nedan
data/              # cachad data (gitignorerad)
outputs/           # tabeller och figurer
```

## Definitioner (låsta)
Per timme t: q_t är faktisk produktion [MWh], S_t spotpris SE3 [EUR/MWh], V_t avtalad volym
[MWh] och P_t avtalspris [EUR/MWh].

Alla avtal är **finansiella PPA:er (CfD)**. Producenten säljer q_t på spot, och avtalet
avräknas separat:
- betalning till producenten: X_t = (P_t − S_t) · V_t
- betalning från köparen: −X_t

**Volymstrukturer**
- Pay-as-produced (PaP): V_t = q_t
- Baseload: V_t = E / N, där E är förväntad årsproduktion och N antalet timmar i året
- Shaped: V_t följer en profil per månad × timme på dygnet, skalad så att ΣV_t = E

E och shaped-profilen bygger på **långtidsmedel 2010–2023** (ERA5), inte på 2024. Avtalet
skrivs utan kännedom om året som kommer.

**Prisstrukturer**
- Fast: P_t = K
- Collar: P_t = min(max(S_t, F), C)
- Spotrabatt: P_t = S_t − δ

K, F, C och δ hämtas från `config.yaml`. K är som standard det tidsviktade medelspotpriset
i SE3 2024 och beräknas i koden, det hårdkodas inte.

**Resultat per avtal**
- Producent: intäkt R = Σ(q_t·S_t + X_t), realiserat pris R / Σq_t, skillnad mot spot ΣX_t
- Köpare: kostnad för avtalad volym Σ(S_t·V_t − X_t) = ΣP_t·V_t, effektivt pris ΣP_t·V_t / ΣV_t,
  skillnad mot spot −ΣX_t
- Risk: standardavvikelse för månadsresultaten samt sämsta månad, för båda parterna

## Invarianter (tester som alltid ska gå igenom)
1. Konstant S_t = K: X_t = 0 för Fast, och för Collar när F < K < C. För Spotrabatt gäller
   X_t = −δ·V_t.
2. PaP + Fast: producentens realiserade pris är exakt K.
3. ΣV_baseload = ΣV_shaped = E (relativ tolerans 1e-9).
4. Producentens X_t plus köparens −X_t är 0 i varje timme.
5. Collar: F ≤ P_t ≤ C för alla t.
6. Indata: 8784 unika timmar för 2024 i UTC, utan NaN i q eller S.

Testerna är vanliga funktioner med `assert`, på små handräknade fall med 3–5 timmar.

## Kommandon
```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest
python main.py
```

## Commits
Små commits, en per steg. Meddelandena skrivs på svenska och säger vad som ändrats och varför.
