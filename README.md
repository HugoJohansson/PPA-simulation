# PPA-simulering för Ersbo Syd (SE3)

## Syfte
Modellen jämför nio finansiella elköpsavtal (PPA, power purchase agreements) för en hypotetisk
vindpark söder om Gävle. Parken motsvarar vinddelen av OX2:s planerade Ersbo Syd. Avtalen är
kombinationer av tre volymstrukturer (pay-as-produced, baseload och shaped) och tre
prisstrukturer (fast pris, collar och spotrabatt). Jämförelsen gäller år 2024 med timupplösning
och görs ur både producentens och köparens perspektiv.

Jämförelsen är platt: alla avtal använder samma indata och parametrar, så att skillnaderna
enbart beror på avtalsstrukturen. Modellen gör ingen prisprognos.

## Metod
1. **Vind** (`data.py`). Timvis vind på 10 och 100 m för 2010–2024 hämtas från ERA5 via
   Open-Meteo (60,60° N, 17,10° E).
2. **Produktion** (`production.py`). Vinden räknas om till navhöjd (190 m) med potenslagen.
   Exponenten α bestäms per timme ur kvoten mellan vinden på 100 och 10 m. Effektkurvan för
   S152/6330 normeras och skalas till 216 MW, och därefter dras 12 % förluster av. Det ger
   kapacitetsfaktorn 0,384 under 2010–2023.
3. **Pris och validering** (`data.py`). Day-ahead-priser och faktisk vindproduktion på land
   (B19) i SE3 för 2024 hämtas från ENTSO-E. Den simulerade timprofilen korrelerar med SE3:s
   faktiska vindproduktion med r = 0,754.
4. **Volymer** (`contracts.py`). Den förväntade årsproduktionen beräknas som
   E = medel(q_t, 2010–2023) · 8784 h = 729,2 GWh. Baseload ger V_t = E/N. Shaped följer
   medelprofilen per månad och timme på dygnet (UTC), skalad så att ΣV_t = E.
5. **Avräkning** (`contracts.py`). Alla avtal är CfD: X_t = (P_t − S_t) · V_t till producenten
   och −X_t från köparen. Det fasta priset K är det tidsviktade medelspotpriset i SE3 2024,
   35,77 EUR/MWh. Collarn har F = K − 10 och C = K + 10, och spotrabatten är δ = 2 EUR/MWh.
6. **Analys** (`analysis.py`). Resultaten sammanfattas i en tabell, fem figurer och en
   känslighetsanalys.

Producentens realiserade pris definieras som Σ(q_t·S_t + X_t) / Σq_t och köparens effektiva
pris som ΣP_t·V_t / ΣV_t. Som månadsresultat används producentens intäkt
R_m = Σ(q_t·S_t + X_t) och köparens kostnad −ΣP_t·V_t, båda summerade per UTC-månad.

Alla antaganden står i `config.yaml` och är märkta `# ANTAGANDE:`. Formlerna och invarianterna
finns i `CLAUDE.md`, och `test_contracts.py` och `test_production.py` testar dem.

## Körning
```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
echo "ENTSOE_API_TOKEN=<din token>" > .env   # committas aldrig
pytest
python main.py
```

## Resultat (2024)
Utan avtal hade producenten fått 31,98 EUR/MWh för sin produktion, vindens så kallade
fångade pris. Det ligger 3,79 EUR/MWh under medelspotpriset. Skillnaden beror på att
vindkraften producerar mest när priset är lågt (kannibalisering).

| Avtal | Producent [EUR/MWh] | Köpare [EUR/MWh] | Std månadsresultat, producent [MEUR] |
|---|---|---|---|
| PaP + Fast | 35,77 | 35,77 | 0,69 |
| PaP + Collar | 32,37 | 32,37 | 0,82 |
| PaP + Spotrabatt | 29,98 | 29,98 | 1,76 |
| Baseload + Fast | 31,98 | 35,77 | 0,75 |
| Baseload + Collar | 29,75 | 33,53 | 0,91 |
| Baseload + Spotrabatt | 29,99 | 33,77 | 1,79 |
| Shaped + Fast | 28,50 | 35,77 | 0,66 |
| Shaped + Collar | 27,14 | 34,41 | 0,80 |
| Shaped + Spotrabatt | 29,99 | 37,25 | 1,77 |

Den fullständiga tabellen finns i `outputs/results.md`, och figurerna heter `outputs/fig1–fig5`.

**Tolkning**
- **Volymstrukturen avgör vem som bär profil- och volymrisken.** Med PaP tar köparen den. Fast
  pris ger då producenten exakt K, vilket är 3,79 EUR/MWh mer än utan avtal. Med baseload och
  shaped måste producenten leverera en avtalad volym oberoende av vinden. Producenten säljer
  alltså i praktiken ofta när priset är lågt och köper när det är högt, och får därför ett lägre
  realiserat pris. Ordningen PaP > baseload > shaped för producenten gäller för fast pris och
  collar i alla känslighetsfall.
- **Shaped ger sämst resultat för producenten 2024.** Profilen lägger mest volym på vintern,
  när priserna 2024 var som högst. Producenten betalar då S − K på en stor volym just under de
  dyraste timmarna. Samtidigt producerade parken ofta mindre än profilen under pristopparna,
  till exempel 11–12 januari (figur 5). Detta är en observation för ett enskilt år och ingen
  generell egenskap hos shaped-avtal.
- **Prisstrukturen avgör risken.** Spotrabatt säkrar inget pris. Producentens månadsresultat
  får då ungefär dubbelt så stor standardavvikelse (cirka 1,8 MEUR) som med fast pris eller
  collar (0,7–0,9 MEUR). Den sämsta månaden, augusti, gav nära noll i intäkt. För köparen ger
  baseload med fast pris en nästan konstant månadskostnad (std 0,05 MEUR).
- **Collarn ligger mellan fast pris och spot**, men med en snäv bredd (±10) och ett år med
  stora prissvängningar hamnar den ofta i taket eller golvet.

## Känslighet
Analysen ändrar en parameter i taget: K ± 10 % (collarn följer med), collarens halvbredd
(5, 10 och 20 EUR/MWh) och δ (0, 2 och 5 EUR/MWh). Avtalen rangordnas efter producentens
realiserade pris avrundat till 0,1 EUR/MWh. Resultaten finns i `outputs/sensitivity.md`.

- **PaP + Fast är bäst för producenten i alla nio fall.** Shaped + Collar är sämst i alla fall
  utom K + 10 % och δ = 5, där de tre spotrabattavtalen hamnar sist.
- **Rangordningen i mitten ändras med K och δ.** Höjs K med 10 % flyttas alla avtal med fast
  pris och collar upp förbi spotrabatten. Sänks K med 10 % flyttas spotrabatten upp till plats
  två, direkt efter PaP + Fast. Valet mellan ett
  prissäkrat avtal och ett spotindexerat avtal hänger alltså direkt på förhandlat K och δ.
- **Collarens bredd påverkar bara collaravtalen.** En bredare collar närmar dem spot.

## Begränsningar
- **Ett enda år (2024).** Resultaten speglar årets prismönster, bland annat priskrisen i
  januari, och kan inte generaliseras utan fler år.
- **K är ingen förhandlad marknadsnivå.** K sätts lika med medelspotpriset för alla avtal. Ett
  verkligt PPA-pris skulle skilja sig mellan avtalen (profilrabatt för PaP) och bestämmas i
  förväg, utan kännedom om 2024.
- **Endast finansiella PPA:er.** Obalanskostnader, fysisk leverans, elcertifikat och
  ursprungsgarantier ingår inte.
- **Ingen produktionsbegränsning vid negativa priser.** Parken antas producera även då.
- **Förenklad produktionsmodell.** Modellen bygger på en enda ERA5-punkt, en effektkurva från
  windpowerlib (ingen modern landturbin ≥ 6 MW fanns) och schablonförluster. Korrelationen med
  SE3:s verkliga vindkraft (r = 0,75) bekräftar timprofilen men inte nivån för just Ersbo.
- **Shaped-profilen och månadsresultaten använder UTC**, medan ett verkligt avtal oftast anges i
  svensk tid. Skillnaden är en timme och påverkar bara profilens form marginellt.
- **Ingen diskontering och ingen kreditrisk.**
