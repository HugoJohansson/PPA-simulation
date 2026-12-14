"""Volymer V_t, avtalspriser P_t och avräkning X_t för finansiella PPA:er (CfD). Fas 4–5."""


def expected_annual_energy(q_history):
    """Förväntad årsproduktion E [MWh] från långtidsserien (2010–2023).

    In: q_history (Series [MWh per timme]). Ut: E (float) [MWh].
    """
    raise NotImplementedError("Fas 4")


def volume_pay_as_produced(q):
    """Pay-as-produced: V_t = q_t.

    In: q (Series [MWh]). Ut: Series V [MWh].
    """
    raise NotImplementedError("Fas 4")


def volume_baseload(E, index):
    """Baseload: V_t = E / N, N = antal timmar i index.

    In: E [MWh], index (timindex för året). Ut: Series V [MWh].
    """
    raise NotImplementedError("Fas 4")


def volume_shaped(E, q_history, index):
    """Shaped: V_t följer profil per månad × timme på dygnet, skalad så att ΣV_t = E.

    In: E [MWh], q_history (Series [MWh]), index (timindex för året). Ut: Series V [MWh].
    """
    raise NotImplementedError("Fas 4")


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
