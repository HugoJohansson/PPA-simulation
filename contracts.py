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


def price_fixed(S, K):
    """Fast pris: P_t = K.

    In: S (Series [EUR/MWh]), K [EUR/MWh]. Ut: Series P [EUR/MWh].
    """
    raise NotImplementedError("Fas 5")


def price_collar(S, F, C):
    """Collar: P_t = min(max(S_t, F), C).

    In: S (Series [EUR/MWh]), F golv, C tak [EUR/MWh]. Ut: Series P [EUR/MWh].
    """
    raise NotImplementedError("Fas 5")


def price_spot_discount(S, delta):
    """Spotrabatt: P_t = S_t − δ.

    In: S (Series [EUR/MWh]), delta [EUR/MWh]. Ut: Series P [EUR/MWh].
    """
    raise NotImplementedError("Fas 5")


def settlement(P, S, V):
    """Betalning till producenten: X_t = (P_t − S_t) · V_t. Köparen betalar −X_t.

    In: P, S [EUR/MWh], V [MWh] (Series). Ut: Series X [EUR].
    """
    raise NotImplementedError("Fas 5")
