"""Vind -> navhöjd -> effektkurva -> produktion q_t [MWh per timme]. Fas 2."""


def wind_at_hub_height(wind, cfg):
    """Räknar om vinden till navhöjd med power law: v_nav = v_100 · (h_nav / 100)^α.

    In: wind (DataFrame med wind_speed_10m, wind_speed_100m [m/s]), cfg (dict).
    Ut: Series v_nav [m/s] med samma index.
    """
    raise NotImplementedError("Fas 2")


def power_curve(cfg):
    """Normerad effektkurva för vald turbin, 0–1 av märkeffekt.

    In: cfg (dict). Ut: DataFrame med vindhastighet [m/s] och normerad effekt [-].
    """
    raise NotImplementedError("Fas 2")


def park_production(v_hub, cfg):
    """Parkens produktion q_t efter förluster.

    In: v_hub (Series [m/s]), cfg (dict). Ut: Series q [MWh per timme].
    """
    raise NotImplementedError("Fas 2")
