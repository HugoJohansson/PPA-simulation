"""Volymer V_t, avtalspriser P_t och avräkning X_t för finansiella PPA:er (CfD). Fas 4–5."""

import pandas as pd


def expected_annual_energy(q_history, hours_in_year):
    """Förväntad årsproduktion E [MWh] för avtalsåret, från långtidsserien (2010–2023).

    # E = medel(q_t över historiken) · N, N = antal timmar i avtalsåret
    Medel per timme gånger N i stället för Σq / antal år, så att skottår (8784 h) inte
    blandas med vanliga år (8760 h).
    In: q_history (Series [MWh per timme]), hours_in_year (int). Ut: E (float) [MWh].
    """
    return q_history.mean() * hours_in_year


def volume_pay_as_produced(q):
    """Pay-as-produced: V_t = q_t.

    In: q (Series [MWh]). Ut: Series V [MWh].
    """
    return q.copy().rename("V")


def volume_baseload(E, index):
    """Baseload: V_t = E / N, N = antal timmar i index.

    In: E [MWh], index (timindex för året). Ut: Series V [MWh].
    """
    N = len(index)
    return pd.Series(E / N, index=index, name="V")


def shaped_profile(q_history):
    """Medelproduktion per månad × timme på dygnet (UTC), från långtidsserien.

    # m(månad, timme) = medel av q_t över alla t med den månaden och timmen
    In: q_history (Series [MWh per timme], index i UTC).
    Ut: Series [MWh per timme] med index (månad, timme), 12 · 24 = 288 värden.
    """
    profile = q_history.groupby([q_history.index.month, q_history.index.hour]).mean()
    profile.index.names = ["month", "hour"]
    return profile


def volume_shaped(E, q_history, index):
    """Shaped: V_t följer profil per månad × timme på dygnet, skalad så att ΣV_t = E.

    # V_t = E · m(månad_t, timme_t) / Σ_τ m(månad_τ, timme_τ), summan över avtalsårets timmar
    In: E [MWh], q_history (Series [MWh]), index (timindex för året, UTC). Ut: Series V [MWh].
    """
    profile = shaped_profile(q_history)
    keys = pd.MultiIndex.from_arrays([index.month, index.hour], names=["month", "hour"])
    m = profile.reindex(keys).to_numpy()
    assert not pd.isna(m).any(), "profilen saknar värden för någon månad/timme"
    V = E * m / m.sum()
    return pd.Series(V, index=index, name="V")


def volumes_for_year(q_year, E, q_history):
    """De tre volymstrukturerna för ett år: PaP, baseload och shaped.

    In: q_year (Series [MWh], årets timmar i UTC), E [MWh], q_history (Series [MWh], 2010–2023).
    Ut: dict namn -> Series V [MWh].
    """
    index = q_year.index
    return {"pay_as_produced": volume_pay_as_produced(q_year),
            "baseload": volume_baseload(E, index),
            "shaped": volume_shaped(E, q_history, index)}


def capture_ratio(S, V):
    """Volymviktat spotpris delat med tidsviktat medelspotpris (capture rate).

    # c = (Σ S_t·V_t / Σ V_t) / ((1/N) · Σ S_t)
    c < 1 betyder att volymen ligger i timmar med lägre pris än medel (kannibalisering).
    In: S (Series [EUR/MWh]), V (Series [MWh]), samma timindex. Ut: c (float, dimensionslös).
    """
    volume_weighted = (S * V).sum() / V.sum()
    return volume_weighted / S.mean()


def fair_fixed_price(B, c):
    """Rättvist fast pris för en volymstruktur, satt i förväg.

    # K_v = c_v · B
    B är förväntat baseloadpris för avtalsåret och c_v den historiska capture rate för
    volymstrukturen v. Med K_v blir den förväntade avräkningen Σ(K_v − S_t)·V_t ≈ 0.
    In: B [EUR/MWh], c (float). Ut: K_v [EUR/MWh].
    """
    return c * B


def forward_price_eur(price_ore_per_kwh, eur_sek):
    """Terminspris omräknat från öre/kWh till EUR/MWh.

    # B = p_öre · 10 / (SEK per EUR)      (1 öre/kWh = 10 SEK/MWh)
    In: price_ore_per_kwh [öre/kWh], eur_sek [SEK/EUR]. Ut: B [EUR/MWh].
    """
    return price_ore_per_kwh * 10 / eur_sek


def year_weights(years, half_life):
    """Exponentiella vikter som halveras för varje half_life år bakåt från det senaste året.

    # w_y = 0.5^((y_sist − y) / h)
    In: years (lista med år), half_life h [år]. Ut: Series år -> vikt (senaste året har vikt 1).
    """
    years = pd.Index(years)
    age = years.max() - years
    return pd.Series(0.5 ** (age / half_life), index=years)


def weighted_capture_ratio(c_per_year, half_life):
    """Viktat medel av årens capture rate, där senare år väger tyngre.

    # c_v = Σ w_y · c_y / Σ w_y
    In: c_per_year (Series år -> c_y), half_life [år]. Ut: c_v (float, dimensionslös).
    """
    w = year_weights(c_per_year.index, half_life)
    return (w * c_per_year).sum() / w.sum()


def price_fixed(S, K):
    """Fast pris: P_t = K.

    In: S (Series [EUR/MWh]), K [EUR/MWh]. Ut: Series P [EUR/MWh].
    """
    return pd.Series(K, index=S.index, name="P", dtype=float)


def price_collar(S, F, C):
    """Collar: P_t = min(max(S_t, F), C).

    In: S (Series [EUR/MWh]), F golv, C tak [EUR/MWh]. Ut: Series P [EUR/MWh].
    """
    # clip(lower=F, upper=C) är exakt min(max(S, F), C)
    return S.clip(lower=F, upper=C).rename("P")


def price_spot_discount(S, delta):
    """Spotrabatt: P_t = S_t − δ.

    In: S (Series [EUR/MWh]), delta [EUR/MWh]. Ut: Series P [EUR/MWh].
    """
    return (S - delta).rename("P")


def settlement(P, S, V):
    """Betalning till producenten: X_t = (P_t − S_t) · V_t. Köparen betalar −X_t.

    In: P, S [EUR/MWh], V [MWh] (Series). Ut: Series X [EUR].
    """
    # X_t = (P_t − S_t) · V_t
    return ((P - S) * V).rename("X")


def buyer_settlement(X):
    """Köparens betalning i avtalet: −X_t (positivt = köparen får pengar).

    In: X (Series [EUR]). Ut: Series [EUR].
    """
    return -X


def producer_revenue(q, S, X):
    """Producentens intäkt: spotförsäljning plus avräkning.

    # R = Σ(q_t · S_t + X_t)
    In: q [MWh], S [EUR/MWh], X [EUR] (Series). Ut: R (float) [EUR].
    """
    return (q * S + X).sum()


def producer_realized_price(q, S, X):
    """Producentens realiserade pris R / Σq_t.

    In: q [MWh], S [EUR/MWh], X [EUR] (Series). Ut: float [EUR/MWh].
    """
    return producer_revenue(q, S, X) / q.sum()


def contract_prices(S, cfg, K=None):
    """K, F och C ur config. K = "mean_spot" ger tidsviktat medelspotpris.

    # K = (1/N) · Σ S_t  (alla timmar lika långa, så tidsviktat medel = vanligt medel)
    # F = K + golvavstånd, C = K + takavstånd
    In: S (Series [EUR/MWh]), cfg (dict), K (valfritt tal [EUR/MWh] som ersätter config,
        används för rättvist K per volymstruktur). Ut: dict med K, F, C, delta [EUR/MWh].
    """
    c = cfg["contracts"]
    if K is None:
        K = S.mean() if c["fixed_price_K"] == "mean_spot" else float(c["fixed_price_K"])
    return {"K": K, "F": K + c["collar_floor_offset"], "C": K + c["collar_cap_offset"],
            "delta": c["spot_discount_delta"]}


def build_prices(S, k):
    """Avtalspriserna P_t för de tre prisstrukturerna.

    In: S (Series [EUR/MWh]), k (dict med K, F, C, delta [EUR/MWh]).
    Ut: dict namn -> Series P [EUR/MWh].
    """
    return {"fixed": price_fixed(S, k["K"]),
            "collar": price_collar(S, k["F"], k["C"]),
            "spot_discount": price_spot_discount(S, k["delta"])}


def run_all_contracts(q, S, volumes, prices):
    """Kör alla kombinationer av volym- och prisstruktur (3 × 3 = 9 avtal).

    In: q [MWh], S [EUR/MWh] (Series, samma timindex), volumes (dict namn -> Series V [MWh]),
        prices (dict namn -> Series P [EUR/MWh]).
    Ut: DataFrame med en rad per timme och avtal: volume, price, q, S, V, P, X [EUR].
    """
    tables = []
    for volume_name, V in volumes.items():
        for price_name, P in prices.items():
            X = settlement(P, S, V)
            table = pd.DataFrame({"q": q, "S": S, "V": V, "P": P, "X": X})
            table["volume"] = volume_name
            table["price"] = price_name
            tables.append(table)
    return pd.concat(tables)
