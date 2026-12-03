from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from scripts.research import ten_xau_setups as research


def make_bars(index, closing):
    bars = np.zeros(len(index), dtype=[("time", "i8"), ("open", "f8"), ("high", "f8"),
                                         ("low", "f8"), ("close", "f8"), ("tick_volume", "i8")])
    bars["time"] = index.as_unit("s").asi8
    bars["close"] = closing
    bars["open"] = np.r_[closing[0], closing[:-1]]
    bars["high"] = np.maximum(bars["open"], closing) + .3
    bars["low"] = np.minimum(bars["open"], closing) - .3
    bars["tick_volume"] = 100
    return bars


@pytest.mark.parametrize("tuned",[False,True])
def test_setups_do_not_use_future_intraday_or_same_day_closes(tuned):
    times = pd.date_range("2024-08-01", periods=160*96, freq="15min", tz="UTC")
    start = np.arange(len(times))
    closing = 2400 + .01*start + 2*np.sin(start/19)
    cutoff = 150*96 + 47

    def bundle(values):
        day_closes = values.reshape(-1,96)[:,-1]
        return SimpleNamespace(m15=make_bars(times,values), d1=make_bars(times[::96],day_closes))

    baseline = research.signals(bundle(closing),tuned=tuned,kaufman_research=True)
    altered = closing.copy()
    altered[cutoff:] += 200
    later = research.signals(bundle(altered),tuned=tuned,kaufman_research=True)
    pd.testing.assert_frame_equal(baseline.iloc[:cutoff],later.iloc[:cutoff])


def test_adaptive_order_respects_fixed_risk_cap_and_uses_real_quote(monkeypatch):
    stamp = pd.Timestamp("2025-01-02 08:00:00",tz="UTC")
    first = stamp.value//1_000_000
    sample = np.array([(first, 2700., 2700.1), (first+2000, 2731.,2731.1),
                       (first+28_800_000, 2730.,2730.1)],
                      dtype=[("ms","i8"),("bid","f8"),("ask","f8")])
    monkeypatch.setattr(research,"ticks_for_month",lambda year, month: sample)
    monkeypatch.setattr(research,"known_news",lambda: np.array([],dtype=np.int64))
    frame = pd.DataFrame({"DailyMomentum":[1],"atr":[10.]},index=[stamp])
    assert research.simulate(frame,"DailyMomentum",2025).empty
    fit = research.simulate(frame,"DailyMomentum",2025,adaptive=True).iloc[0]
    assert fit.lots == .01
    assert fit.exit_quote_index == 1
    assert fit.exit_reason == "TP"


def test_kaufman_delayed_confirmation_fires_once_and_cancels_on_gap():
    residual = pd.Series([-.2,-.1,-.2,-.1,.1,.2,.4,.6])
    vol = pd.Series([1.] * 8)
    efficiency = pd.Series([.6] * 8)
    average = pd.Series(np.arange(8,dtype=float))
    contiguous = np.ones(8,dtype=bool)
    confirmed = research.kaufman_variants(residual,vol,efficiency,average,contiguous)["KaufmanFollowThrough"]
    assert confirmed.tolist() == [0,0,0,0,0,0,1,0]
    contiguous[5] = False
    canceled = research.kaufman_variants(residual,vol,efficiency,average,contiguous)["KaufmanFollowThrough"]
    assert not canceled.any()
