"""Tabeller och figurer. Tider konverteras till Europe/Stockholm bara här."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # rita till fil, inget fönster
import matplotlib.pyplot as plt
import pandas as pd

import contracts

OUTPUT_DIR = Path(__file__).parent / "outputs"


def plot_monthly_mean_wind(wind, column="wind_speed_100m"):
    """Månadsmedelvind per år, en linje per år, som rimlighetskontroll av vinddatan.

    In: wind (DataFrame med vind [m/s], index i UTC), column = vilken höjd.
    Ut: Path till sparad PNG i outputs/.
    """
    local = wind[column].tz_convert("Europe/Stockholm")
    monthly = local.groupby([local.index.year, local.index.month]).mean()
    table = monthly.unstack(level=0)  # rader = månad, kolumner = år
    # Svensk tid flyttar de sista UTC-timmarna 31 dec till nästa år; släpp sådana
    # ofullständiga år (saknar månader) så att de inte drar medelkurvan.
    table = table.dropna(axis=1)

    fig, ax = plt.subplots(figsize=(9, 5))
    colors = plt.cm.viridis([i / (len(table.columns) - 1) for i in range(len(table.columns))])
    for year, color in zip(table.columns, colors):
        ax.plot(table.index, table[year], color=color, linewidth=1, label=str(year))
    ax.plot(table.index, table.mean(axis=1), color="black", linewidth=2.5, label="Medel")

    ax.set_xticks(range(1, 13))
    ax.set_xticklabels(["jan", "feb", "mar", "apr", "maj", "jun",
                        "jul", "aug", "sep", "okt", "nov", "dec"])
    ax.set_xlabel("Månad")
    ax.set_ylabel(f"Månadsmedelvind på {column.split('_')[-1]} [m/s]")
    ax.set_title("ERA5-vind vid Ersbo Syd, månadsmedel per år")
    ax.grid(alpha=0.3)
    ax.legend(ncol=2, fontsize=8, loc="upper center", bbox_to_anchor=(1.12, 1.0))
    fig.tight_layout()

    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / f"monthly_mean_{column}.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_duration_curve(q, capacity_mw):
    """Varaktighetskurva: produktionens timvärden sorterade från högst till lägst.

    In: q (Series [MWh per timme]), capacity_mw [MW]. Ut: Path till sparad PNG.
    """
    sorted_q = q.sort_values(ascending=False).to_numpy()
    share_of_time = [100 * (i + 1) / len(sorted_q) for i in range(len(sorted_q))]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(share_of_time, sorted_q, color="tab:blue")
    ax.axhline(capacity_mw, color="grey", linestyle="--", linewidth=1, label="Installerad effekt")
    ax.set_xlabel("Andel av timmarna [%]")
    ax.set_ylabel("Produktion [MWh/h]")
    ax.set_title(f"Varaktighetskurva, {q.index.year.min()}–{q.index.year.max()}")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, capacity_mw * 1.05)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()

    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / "duration_curve.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_monthly_production(q):
    """Månadsproduktion: medel över alla år som staplar, spridningen min–max som felstaplar.

    In: q (Series [MWh per timme], index i UTC). Ut: Path till sparad PNG.
    """
    local = q.tz_convert("Europe/Stockholm")
    # GWh per månad och år
    monthly = local.groupby([local.index.year, local.index.month]).sum() / 1000
    table = monthly.unstack(level=0)  # rader = månad, kolumner = år
    # Ofullständiga kantmånader (pga tidszonsbytet) tas bort.
    table = table.drop(columns=[c for c in table.columns if c not in set(q.index.year)])
    mean = table.mean(axis=1)
    low = mean - table.min(axis=1)
    high = table.max(axis=1) - mean

    fig, ax = plt.subplots(figsize=(9, 5))
    ax.bar(table.index, mean, color="tab:blue", yerr=[low, high], capsize=3,
           label="Medel (felstapel = min–max mellan åren)")
    ax.set_xticks(range(1, 13))
    ax.set_xticklabels(["jan", "feb", "mar", "apr", "maj", "jun",
                        "jul", "aug", "sep", "okt", "nov", "dec"])
    ax.set_xlabel("Månad")
    ax.set_ylabel("Produktion [GWh/månad]")
    ax.set_title(f"Månadsproduktion, {q.index.year.min()}–{q.index.year.max()}")
    ax.grid(axis="y", alpha=0.3)
    ax.legend()
    fig.tight_layout()

    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / "monthly_production.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def correlation_with_actual(q, actual):
    """Pearsons korrelationskoefficient r mellan simulerad och faktisk produktion per timme.

    # r = cov(q, a) / (σ_q · σ_a), bara timmar där båda finns
    In: q (Series [MWh/h]), actual (Series [MWh/h]), samma timindex i UTC. Ut: r (float).
    """
    both = pd.concat([q.rename("q"), actual.rename("actual")], axis=1).dropna()
    return both["q"].corr(both["actual"])


def plot_week_vs_actual(q, actual, start, capacity_mw, area):
    """En vecka med simulerad parkproduktion och faktisk vindproduktion i elområdet.

    Båda normeras till andel av sitt eget maximum under året, så att formen kan jämföras
    trots att elområdet har mångdubbelt större kapacitet än parken.
    In: q och actual (Series [MWh/h], index i UTC), start ('YYYY-MM-DD'), capacity_mw [MW],
        area (t.ex. 'SE3'). Ut: Path till sparad PNG.
    """
    end = pd.Timestamp(start, tz="Europe/Stockholm") + pd.Timedelta(days=7)
    q_local = q.tz_convert("Europe/Stockholm")
    actual_local = actual.tz_convert("Europe/Stockholm")
    week = (q_local.index >= pd.Timestamp(start, tz="Europe/Stockholm")) & (q_local.index < end)

    fig, ax = plt.subplots(figsize=(10, 5))
    # q / installerad effekt = momentan kapacitetsfaktor
    ax.plot(q_local[week].index, q_local[week] / capacity_mw, color="tab:blue",
            label=f"Simulerad park ({capacity_mw} MW)")
    # faktisk / årets högsta timvärde, eftersom installerad effekt i elområdet inte hämtas
    ax.plot(actual_local[week].index, actual_local[week] / actual.max(), color="tab:orange",
            label=f"Faktisk vindkraft {area} (andel av årets max)")
    ax.set_xlabel("Tid (svensk tid)")
    ax.set_ylabel("Normerad produktion [–]")
    ax.set_title(f"Simulerad mot faktisk vindproduktion, vecka från {start}")
    ax.set_ylim(0, 1.05)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.autofmt_xdate()
    fig.tight_layout()

    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / "week_vs_actual.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_shaped_profile(profile):
    """Shaped-profilen som värmekarta: medelproduktion per månad (rader) och timme (kolumner).

    In: profile (Series [MWh per timme] med index (månad, timme i UTC)). Ut: Path till PNG.
    """
    table = profile.unstack(level="hour")  # 12 rader × 24 kolumner

    fig, ax = plt.subplots(figsize=(10, 5))
    image = ax.imshow(table.to_numpy(), aspect="auto", cmap="viridis")
    ax.set_yticks(range(12))
    ax.set_yticklabels(["jan", "feb", "mar", "apr", "maj", "jun",
                        "jul", "aug", "sep", "okt", "nov", "dec"])
    ax.set_xticks(range(0, 24, 2))
    ax.set_xlabel("Timme på dygnet [UTC]")
    ax.set_ylabel("Månad")
    ax.set_title("Shaped-profil: medelproduktion per månad och timme, förväntansåren")
    fig.colorbar(image, ax=ax, label="Medelproduktion [MWh/h]")
    fig.tight_layout()

    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / "shaped_profile.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


# Färger: prisstruktur = färg, volymstruktur = linjetyp, så att 9 avtal hålls isär
# med bara tre färger (validerad kategorisk palett, plats 1–3).
PRICE_COLORS = {"fixed": "#257de0", "collar": "#f47230", "spot_discount": "#00b894"}
VOLUME_STYLES = {"pay_as_produced": "-", "baseload": "--", "shaped": ":"}
PARTY_COLORS = {"Producent": "#257de0", "Köpare": "#f47230"}
LABELS = {"pay_as_produced": "PaP", "baseload": "Baseload", "shaped": "Shaped",
          "fixed": "Fast", "collar": "Collar", "spot_discount": "Spotrabatt"}
MONTHS = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]


def contract_label(volume, price):
    """Kort namn på ett avtal, t.ex. 'PaP + Fast'."""
    return f"{LABELS[volume]} + {LABELS[price]}"


def save_figure(fig, name):
    """Sparar en figur i outputs/ och stänger den. Ut: Path."""
    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / name
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def monthly_results(results):
    """Månadsresultat per avtal och part (månader i UTC).

    # Producent: R_m = Σ_{t i m} (q_t·S_t + X_t)       (intäkt inklusive avtalet)
    # Köpare:    K_m = −Σ_{t i m} P_t·V_t               (kostnad för avtalad volym, negativ)
    In: results (DataFrame från contracts.run_all_contracts). Ut: DataFrame med kolumnerna
        volume, price, month, producer, buyer [EUR].
    """
    table = results.copy()
    table["month"] = table.index.month
    table["producer"] = table["q"] * table["S"] + table["X"]
    table["buyer"] = -table["P"] * table["V"]
    monthly = table.groupby(["volume", "price", "month"], sort=False)[["producer", "buyer"]].sum()
    return monthly.reset_index()


def results_table(results):
    """Tabell med en rad per avtal och part.

    Producent: realiserat pris R / Σq, skillnad mot spot ΣX.
    Köpare: effektivt pris ΣP·V / ΣV, skillnad mot spot −ΣX.
    Risk: standardavvikelse och sämsta värde för månadsresultaten ovan.
    In: results (DataFrame per timme och avtal). Ut: DataFrame (18 rader).
    """
    monthly = monthly_results(results)
    rows = []
    for (volume, price), part in results.groupby(["volume", "price"], sort=False):
        months = monthly[(monthly["volume"] == volume) & (monthly["price"] == price)]
        X_sum = part["X"].sum()
        # realiserat pris = R / Σq, R = Σ(q·S + X)
        producer_price = contracts.producer_realized_price(part["q"], part["S"], part["X"])
        # effektivt pris = ΣP·V / ΣV
        buyer_price = (part["P"] * part["V"]).sum() / part["V"].sum()
        for party, price_value, diff, column in [
            ("Producent", producer_price, X_sum, "producer"),
            ("Köpare", buyer_price, -X_sum, "buyer"),
        ]:
            rows.append({
                "part": party,
                "avtal": contract_label(volume, price),
                "volume": volume,
                "price": price,
                "pris [EUR/MWh]": price_value,
                "skillnad mot spot [MEUR]": diff / 1e6,
                "std månadsresultat [MEUR]": months[column].std() / 1e6,
                "sämsta månad [MEUR]": months[column].min() / 1e6,
            })
    return pd.DataFrame(rows)


def save_results_table(table, name="results"):
    """Sparar tabellen som csv och markdown i outputs/, t.ex. results.csv och results.md.

    In: table från results_table, name (filnamn utan ändelse). Ut: (csv-Path, md-Path).
    """
    OUTPUT_DIR.mkdir(exist_ok=True)
    shown = table.drop(columns=["volume", "price"]).round(2)
    csv_path = OUTPUT_DIR / f"{name}.csv"
    md_path = OUTPUT_DIR / f"{name}.md"
    shown.to_csv(csv_path, index=False)
    lines = []
    for party in ["Producent", "Köpare"]:
        part = shown[shown["part"] == party].drop(columns="part")
        name = "realiserat pris" if party == "Producent" else "effektivt pris"
        lines.append(f"## {party} ({name})\n")
        lines.append("| " + " | ".join(part.columns) + " |")
        lines.append("|" + "---|" * len(part.columns))
        for _, row in part.iterrows():
            lines.append("| " + " | ".join(f"{v:.2f}" if isinstance(v, float) else str(v)
                                           for v in row) + " |")
        lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return csv_path, md_path


def plot_price_heatmap(table):
    """Figur 1: värmekarta 3×3 med producentens realiserade pris (volym × pris).

    In: table från results_table. Ut: Path till PNG.
    """
    producer = table[table["part"] == "Producent"]
    grid = producer.pivot(index="volume", columns="price", values="pris [EUR/MWh]")
    grid = grid.loc[list(VOLUME_STYLES), list(PRICE_COLORS)]

    fig, ax = plt.subplots(figsize=(7, 5))
    image = ax.imshow(grid.to_numpy(), cmap="Blues")
    ax.set_xticks(range(3))
    ax.set_xticklabels([LABELS[p] for p in grid.columns])
    ax.set_yticks(range(3))
    ax.set_yticklabels([LABELS[v] for v in grid.index])
    ax.set_xlabel("Prisstruktur")
    ax.set_ylabel("Volymstruktur")
    middle = (grid.to_numpy().min() + grid.to_numpy().max()) / 2
    for row in range(3):
        for col in range(3):
            value = grid.iloc[row, col]
            ax.text(col, row, f"{value:.2f}", ha="center", va="center",
                    color="white" if value > middle else "#191919")
    ax.set_title("Producentens realiserade pris 2024")
    fig.colorbar(image, ax=ax, label="Realiserat pris [EUR/MWh]")
    fig.tight_layout()
    return save_figure(fig, "fig1_heatmap_producer_price.png")


def plot_party_bars(table, spot_capture, spot_mean, title="Pris per avtal 2024, producent och köpare",
                    name="fig2_prices_producer_buyer.png"):
    """Figur 2: realiserat pris (producent) och effektivt pris (köpare) per avtal.

    In: table från results_table, spot_capture = Σq·S/Σq och spot_mean = medel S [EUR/MWh],
        title och name (filnamn) så att figuren kan ritas även för rättvist K.
    Ut: Path till PNG.
    """
    producer = table[table["part"] == "Producent"].reset_index(drop=True)
    buyer = table[table["part"] == "Köpare"].reset_index(drop=True)
    positions = range(len(producer))
    width = 0.38

    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar([x - width / 2 for x in positions], producer["pris [EUR/MWh]"], width,
           color=PARTY_COLORS["Producent"], label="Producent: realiserat pris")
    ax.bar([x + width / 2 for x in positions], buyer["pris [EUR/MWh]"], width,
           color=PARTY_COLORS["Köpare"], label="Köpare: effektivt pris")
    ax.axhline(spot_capture, color="#191919", linewidth=1, linestyle="--",
               label=f"Vindens spotpris utan avtal ({spot_capture:.2f})")
    ax.axhline(spot_mean, color="#666666", linewidth=1, linestyle=":",
               label=f"Medelspotpris ({spot_mean:.2f})")
    ax.set_xticks(list(positions))
    ax.set_xticklabels(producer["avtal"], rotation=30, ha="right")
    ax.set_ylabel("Pris [EUR/MWh]")
    ax.set_title(title)
    ax.grid(axis="y", alpha=0.3)
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    return save_figure(fig, name)


def plot_cumulative_settlement(results):
    """Figur 3: kumulativ avräkning ΣX till producenten under året, en linje per avtal.

    # kumulativt kassaflöde_t = Σ_{τ ≤ t} X_τ  (köparens är samma kurva med omvänt tecken)
    In: results. Ut: Path till PNG.
    """
    fig, ax = plt.subplots(figsize=(11, 5.5))
    for (volume, price), part in results.groupby(["volume", "price"], sort=False):
        cumulative = part["X"].cumsum().tz_convert("Europe/Stockholm") / 1e6
        ax.plot(cumulative.index, cumulative, color=PRICE_COLORS[price],
                linestyle=VOLUME_STYLES[volume], linewidth=2, label=contract_label(volume, price))
    ax.axhline(0, color="#666666", linewidth=0.8)
    ax.set_xlabel("Tid (svensk tid)")
    ax.set_ylabel("Kumulativ avräkning till producenten [MEUR]")
    ax.set_title("Kumulativt kassaflöde i avtalet 2024 (köparen: samma med omvänt tecken)")
    ax.grid(alpha=0.3)
    ax.legend(ncol=3, fontsize=8)
    fig.tight_layout()
    return save_figure(fig, "fig3_cumulative_settlement.png")


def plot_monthly_results(results):
    """Figur 4: producentens månadsresultat R_m per avtal.

    In: results. Ut: Path till PNG.
    """
    monthly = monthly_results(results)
    fig, ax = plt.subplots(figsize=(11, 5.5))
    for (volume, price), part in monthly.groupby(["volume", "price"], sort=False):
        ax.plot(part["month"], part["producer"] / 1e6, color=PRICE_COLORS[price],
                linestyle=VOLUME_STYLES[volume], linewidth=2, marker="o", markersize=4,
                label=contract_label(volume, price))
    ax.set_xticks(range(1, 13))
    ax.set_xticklabels(MONTHS)
    ax.set_xlabel("Månad (UTC)")
    ax.set_ylabel("Producentens intäkt R_m [MEUR/månad]")
    ax.set_title("Producentens månadsresultat 2024 (spotförsäljning + avräkning)")
    ax.grid(alpha=0.3)
    ax.legend(ncol=3, fontsize=8)
    fig.tight_layout()
    return save_figure(fig, "fig4_monthly_results.png")


def plot_example_week(results, start):
    """Figur 5: exempelvecka med q_t, V_t (baseload, shaped), S_t och X_t (fast pris).

    Tre paneler med var sin enhet i stället för två y-axlar i samma panel.
    In: results, start ('YYYY-MM-DD', svensk tid). Ut: Path till PNG.
    """
    begin = pd.Timestamp(start, tz="Europe/Stockholm")
    end = begin + pd.Timedelta(days=7)

    def week(volume, price):
        part = results[(results["volume"] == volume) & (results["price"] == price)]
        part = part.tz_convert("Europe/Stockholm")
        return part[(part.index >= begin) & (part.index < end)]

    pap = week("pay_as_produced", "fixed")
    base = week("baseload", "fixed")
    shaped = week("shaped", "fixed")

    fig, axes = plt.subplots(3, 1, figsize=(11, 8), sharex=True)
    axes[0].plot(pap.index, pap["q"], color="#257de0", linewidth=2, label="q_t (produktion = V_t PaP)")
    axes[0].plot(base.index, base["V"], color="#f47230", linewidth=2, label="V_t baseload")
    axes[0].plot(shaped.index, shaped["V"], color="#00b894", linewidth=2, label="V_t shaped")
    axes[0].set_ylabel("Energi [MWh/h]")
    axes[0].legend(fontsize=8, loc="upper right")

    axes[1].plot(pap.index, pap["S"], color="#191919", linewidth=2, label="S_t spotpris SE3")
    axes[1].axhline(pap["P"].iloc[0], color="#666666", linestyle="--", linewidth=1,
                    label=f"K = {pap['P'].iloc[0]:.2f}")
    axes[1].set_ylabel("Pris [EUR/MWh]")
    axes[1].legend(fontsize=8, loc="upper right")

    for part, color, name in [(pap, "#257de0", "PaP"), (base, "#f47230", "Baseload"),
                              (shaped, "#00b894", "Shaped")]:
        axes[2].plot(part.index, part["X"] / 1000, color=color, linewidth=2,
                     label=f"X_t {name} + Fast")
    axes[2].axhline(0, color="#666666", linewidth=0.8)
    axes[2].set_ylabel("Avräkning X_t [kEUR/h]")
    axes[2].set_xlabel("Tid (svensk tid)")
    axes[2].legend(fontsize=8, loc="upper right")

    for ax in axes:
        ax.grid(alpha=0.3)
    axes[0].set_title(f"Exempelvecka från {start}: produktion, volym, pris och avräkning")
    fig.autofmt_xdate()
    fig.tight_layout()
    return save_figure(fig, "fig5_example_week.png")


def sensitivity_cases(k_base, cfg):
    """Känslighetsfall: en parameter i taget ändras från basfallet.

    K ± 10 % (collarn följer med, eftersom F och C definieras relativt K),
    collarens halvbredd h (F = K − h, C = K + h) och spotrabatten δ.
    In: k_base (dict med K, F, C, delta), cfg (dict). Ut: lista av (namn, k-dict).
    """
    sens = cfg["sensitivity"]
    floor_gap = k_base["K"] - k_base["F"]
    cap_gap = k_base["C"] - k_base["K"]
    cases = []
    for rel in sens["K_rel"]:
        K = k_base["K"] * (1 + rel)
        cases.append((f"K {rel:+.0%}", {"K": K, "F": K - floor_gap, "C": K + cap_gap,
                                        "delta": k_base["delta"]}))
    for h in sens["collar_halfwidth"]:
        cases.append((f"collar ±{h:g}", {**k_base, "F": k_base["K"] - h, "C": k_base["K"] + h}))
    for delta in sens["spot_discount_delta"]:
        cases.append((f"δ = {delta:g}", {**k_base, "delta": delta}))
    return cases


def run_sensitivity(q, S, volumes, cases, rank_decimals):
    """Kör alla 9 avtal för varje känslighetsfall och rangordnar dem.

    Rang 1 = högst realiserat pris för producenten. Lika pris efter avrundning till
    rank_decimals decimaler ger samma rang.
    In: q [MWh], S [EUR/MWh], volumes (dict -> V), cases från sensitivity_cases,
        rank_decimals (int).
    Ut: DataFrame med fall, avtal, producentpris, köparpris och rang.
    """
    rows = []
    for name, k in cases:
        results = contracts.run_all_contracts(q, S, volumes, contracts.build_prices(S, k))
        table = results_table(results)
        producer = table[table["part"] == "Producent"].reset_index(drop=True)
        buyer = table[table["part"] == "Köpare"].reset_index(drop=True)
        case = pd.DataFrame({
            "fall": name,
            "avtal": producer["avtal"],
            "producent [EUR/MWh]": producer["pris [EUR/MWh]"],
            "köpare [EUR/MWh]": buyer["pris [EUR/MWh]"],
        })
        rounded = case["producent [EUR/MWh]"].round(rank_decimals)
        case["rang producent"] = rounded.rank(ascending=False, method="min").astype(int)
        rows.append(case)
    return pd.concat(rows, ignore_index=True)


def ranking_changes(sensitivity, base_case):
    """Jämför rangordningen i varje fall med basfallet.

    In: sensitivity (DataFrame från run_sensitivity), base_case (fallets namn).
    Ut: DataFrame per fall: rangordningen som text och antal avtal som bytt plats.
    """
    base = sensitivity[sensitivity["fall"] == base_case].set_index("avtal")["rang producent"]
    rows = []
    for name, case in sensitivity.groupby("fall", sort=False):
        ranks = case.set_index("avtal")["rang producent"]
        # avtal med samma rang skrivs med "=", olika rang med ">"
        groups = case.sort_values("rang producent").groupby("rang producent", sort=True)["avtal"]
        order = [" = ".join(names) for _, names in groups]
        rows.append({"fall": name,
                     "avtal som bytt plats": int((ranks != base.loc[ranks.index]).sum()),
                     "ordning (bäst först för producenten)": " > ".join(order)})
    return pd.DataFrame(rows)


def save_sensitivity(sensitivity, changes):
    """Sparar känslighetsanalysen som csv och markdown i outputs/. Ut: md-Path."""
    OUTPUT_DIR.mkdir(exist_ok=True)
    sensitivity.round(2).to_csv(OUTPUT_DIR / "sensitivity.csv", index=False)
    wide = sensitivity.pivot(index="avtal", columns="fall", values="producent [EUR/MWh]")
    wide = wide[list(dict.fromkeys(sensitivity["fall"]))]
    wide = wide.loc[list(dict.fromkeys(sensitivity["avtal"]))]
    lines = ["## Producentens realiserade pris [EUR/MWh] per känslighetsfall\n",
             "| avtal | " + " | ".join(wide.columns) + " |",
             "|---|" + "---|" * len(wide.columns)]
    for avtal, row in wide.iterrows():
        lines.append(f"| {avtal} | " + " | ".join(f"{v:.2f}" for v in row) + " |")
    lines += ["", "## Rangordning per fall\n", "| fall | avtal som bytt plats | ordning |",
              "|---|---|---|"]
    for _, row in changes.iterrows():
        lines.append(f"| {row['fall']} | {row['avtal som bytt plats']} | "
                     f"{row['ordning (bäst först för producenten)']} |")
    path = OUTPUT_DIR / "sensitivity.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def save_fair_prices(ratios, fair_K):
    """Sparar capture rate per år och volymstruktur samt rättvist K i outputs/fair_K.md.

    In: ratios (DataFrame, rader = år, kolumner = volymstruktur), fair_K (dict namn -> K_v
        [EUR/MWh]). Ut: Path.
    """
    OUTPUT_DIR.mkdir(exist_ok=True)
    names = list(ratios.columns)
    lines = ["## Capture rate c_v per år (volymviktat spotpris / medelspotpris)\n",
             "| år | " + " | ".join(LABELS[n] for n in names) + " |",
             "|---|" + "---|" * len(names)]
    for year, row in ratios.iterrows():
        lines.append(f"| {year} | " + " | ".join(f"{v:.3f}" for v in row) + " |")
    lines.append("| **medel** | " + " | ".join(f"**{v:.3f}**" for v in ratios.mean()) + " |")
    lines += ["", "## Rättvist fast pris K_v = c_v · B [EUR/MWh]\n",
              "| volymstruktur | K_v |", "|---|---|"]
    for name in names:
        lines.append(f"| {LABELS[name]} | {fair_K[name]:.2f} |")
    path = OUTPUT_DIR / "fair_K.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def save_forward_prices(c_per_year, weights, c_equal, c_weighted, B_spot, B_forward,
                        K_old, K_new):
    """Sparar fas 9 i outputs/forward_K.md: vikter per år, c_v och K_v före och efter.

    In: c_per_year (DataFrame, rader = år, kolumner = volymstruktur), weights (Series år -> w_y),
        c_equal och c_weighted (dict namn -> c_v), B_spot och B_forward [EUR/MWh],
        K_old och K_new (dict namn -> K_v [EUR/MWh]). Ut: Path.
    """
    OUTPUT_DIR.mkdir(exist_ok=True)
    names = list(c_per_year.columns)
    header = "| " + " | ".join(LABELS[n] for n in names) + " |"
    lines = ["## Capture rate c_y per år och vikt w_y = 0.5^((2023 − y)/h)\n",
             "| år | w_y | " + header[2:], "|---|---|" + "---|" * len(names)]
    for year, row in c_per_year.iterrows():
        lines.append(f"| {year} | {weights[year]:.3f} | "
                     + " | ".join(f"{v:.3f}" for v in row) + " |")
    lines.append("| lika vikt (fas 8) | | " + " | ".join(f"{c_equal[n]:.3f}" for n in names) + " |")
    lines.append("| **viktat (fas 9)** | | "
                 + " | ".join(f"**{c_weighted[n]:.3f}**" for n in names) + " |")
    lines += ["", f"B fas 8 = medelspot SE3 2024 = {B_spot:.2f} EUR/MWh (facit, ex post)  ",
              f"B fas 9 = termin SE3 helår 2024, dec 2023 = {B_forward:.2f} EUR/MWh (ex ante)", "",
              "## Rättvist fast pris K_v = c_v · B [EUR/MWh]\n",
              "| volymstruktur | fas 8 | fas 9 | ändring |", "|---|---|---|---|"]
    for name in names:
        lines.append(f"| {LABELS[name]} | {K_old[name]:.2f} | {K_new[name]:.2f} | "
                     f"{K_new[name] - K_old[name]:+.2f} |")
    path = OUTPUT_DIR / "forward_K.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
