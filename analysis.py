"""Tabeller och figurer. Tider konverteras till Europe/Stockholm bara här."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # rita till fil, inget fönster
import matplotlib.pyplot as plt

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


def results_table(results):
    """Tabell med en rad per avtal och part (fas 6).

    In: results (DataFrame per timme och avtal). Ut: DataFrame.
    """
    raise NotImplementedError("Fas 6")
