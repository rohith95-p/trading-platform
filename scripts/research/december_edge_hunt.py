"""Frozen XAUUSD candidate screen. Read-only research with the broker quote archive."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.four_atlas_archive import load_bars
from scripts.research.four_atlas_lifecycle import Account, audit_trade_ledger
from scripts.research.ten_xau_setups import audit, direction, place_on_next_bar, simulate, within_period, year_dates
from src.research.market_study import atr
from src.research.metrics import bonferroni_correction, deflated_sharpe_ratio


YEARS = (2024, 2025, 2026)
SOURCE_BARS = {
    "platinum": "XPTUSDm", "palladium": "XPDUSDm", "wti": "USOILm", "brent": "UKOILm",
    "sp500": "US500m", "nasdaq": "USTECm", "btc": "BTCUSDm", "eth": "ETHUSDm",
}
CROSS_INPUTS = {
    "PlatinumResidual": ("platinum",), "PlatinumPalladium": ("platinum", "palladium"),
    "OilRiskOff": ("wti", "sp500"), "CrudeBasisShock": ("brent", "wti"),
    "CryptoLiquidation": ("btc", "eth"), "EquitySectorDivergence": ("nasdaq", "sp500"),
    "EquityCorrelationFlip": ("sp500",),
}
LOCAL_NAMES = ("SpreadRecovery", "SemivarianceRotation", "MinuteBreadthDivergence",
               "FridayUnwind", "MonthEndRebalance", "MondayGapAcceptance",
               "LagOneReversal", "PriorDayExcursion", "CurvedRetracement")
NAMES = LOCAL_NAMES + tuple(CROSS_INPUTS)
QUARTER = pd.Timedelta(minutes=15)


def series_on(bars):
    return pd.Series(bars["close"], index=pd.to_datetime(bars["time"], unit="s", utc=True))


def new_event(condition):
    return condition & ~condition.shift(fill_value=False)


def weekday_inventory(bars, index, opens, closes, bar_minutes):
    source = bars.d1[pd.to_datetime(bars.d1["time"], unit="s", utc=True).weekday < 5]
    daily_close = series_on(source)
    d1_index = daily_close.index
    days = index.normalize()
    day_atr = pd.Series(atr(source, 14), index=d1_index).shift().reindex(days).to_numpy()
    friday_move = daily_close.diff(4).shift().reindex(days).to_numpy()
    friday = direction((index.weekday == 4) & (bar_minutes == 900) & (friday_move < -1.25*day_atr),
                       (index.weekday == 4) & (bar_minutes == 900) & (friday_move > 1.25*day_atr))

    months = d1_index.year*12+d1_index.month
    prior_month = daily_close.groupby(months).last().shift()
    known_close = daily_close.shift().reindex(days).to_numpy()
    month_move = known_close/prior_month.reindex(index.year*12+index.month).to_numpy()-1
    final_calendar_weekday = (days+pd.offsets.BDay()).month != days.month
    month_end = direction(final_calendar_weekday & (bar_minutes == 900) & (month_move <= -.02),
                          final_calendar_weekday & (bar_minutes == 900) & (month_move >= .02))

    previous_day_close = daily_close.shift().reindex(days).to_numpy()
    previous_weekday = pd.Series(d1_index.weekday,index=d1_index).shift().reindex(days).to_numpy()
    first_open = opens.groupby(days).transform("first").to_numpy()
    gap = first_open-previous_day_close
    holds_gap = ((closes.shift().to_numpy()-previous_day_close)*np.sign(gap) >= .5*np.abs(gap)) & (
                 (closes.shift(2).to_numpy()-previous_day_close)*np.sign(gap) >= .5*np.abs(gap))
    monday = (index.weekday == 0) & (previous_weekday == 4) & (bar_minutes == 480) & holds_gap
    monday &= index.to_series().diff(2).eq(2*QUARTER).to_numpy()
    return friday, month_end, direction(monday & (gap >= .15*day_atr), monday & (gap <= -.15*day_atr))


def local_signals(bars, index, vol):
    data = bars.m15
    close, opened, spread = (pd.Series(data[field], index=index) for field in ("close", "open", "spread"))
    aligned = index.to_series().diff().eq(QUARTER)
    typical = spread.shift(2).rolling(32).median()
    shock = (close-opened).shift()
    recovered = (spread.shift() > 1.35*typical) & (spread <= 1.10*typical) & aligned & (typical > 0)
    spread_recovery = direction(recovered & (shock <= -.8*vol.shift(2)) & (close-close.shift() >= -.15*shock),
                                recovered & (shock >= .8*vol.shift(2)) & (close.shift()-close >= .15*shock))

    returns = np.log(close).diff().where(aligned)
    energy = returns.pow(2).rolling(4).sum()
    gain_share = returns.clip(lower=0).pow(2).rolling(4).sum().div(energy.where(energy.gt(0)))
    rotation = energy > 1.5*energy.shift(4)
    semivariance = direction(rotation & gain_share.ge(.8) & gain_share.shift().lt(.5),
                             rotation & gain_share.le(.2) & gain_share.shift().gt(.5))

    m1 = series_on(bars.m1)
    block = m1.index.floor("15min")
    changes = m1.groupby(block).diff()
    coverage = m1.groupby(block).size().reindex(index)
    breadth_up = changes.ge(.05).groupby(block).sum().reindex(index)
    breadth_down = changes.le(-.05).groupby(block).sum().reindex(index)
    move = close.diff()
    breadth = direction(aligned & coverage.eq(15) & (move <= -.5*vol.shift()) & breadth_up.ge(9),
                        aligned & coverage.eq(15) & (move >= .5*vol.shift()) & breadth_down.ge(9))

    minute = index.hour*60+index.minute
    friday, month_end, monday = weekday_inventory(bars, index, opened, close, minute)
    reversal, excursion, curved = additional_local_signals(bars, index, minute, close, returns, vol)
    return dict(zip(LOCAL_NAMES, (place_on_next_bar(spread_recovery), place_on_next_bar(semivariance),
                                 place_on_next_bar(breadth), friday, month_end, monday,
                                 reversal, excursion, curved), strict=True))


def additional_local_signals(bars, index, minute, close, returns, vol):
    autocorrelation = returns.shift(2).rolling(63).corr(returns.shift(3))
    moves = close.diff().where(returns.notna())
    bullish_pair = moves.ge(.2*vol) & moves.shift().ge(.2*vol)
    bearish_pair = moves.le(-.2*vol) & moves.shift().le(-.2*vol)
    reversal_regime = autocorrelation.le(-.35)
    reversal = direction(new_event(reversal_regime & bearish_pair),new_event(reversal_regime & bullish_pair))

    daily_index = pd.to_datetime(bars.d1["time"],unit="s",utc=True)
    daily = bars.d1[daily_index.weekday < 5]
    daily_index = daily_index[daily_index.weekday < 5]
    days = index.normalize()
    upper = daily["high"]-daily["open"]
    lower = daily["open"]-daily["low"]
    last_up,left_up,last_down,left_down = (
        pd.Series(values,index=daily_index).shift().reindex(days).to_numpy()
        for values in (upper,daily["high"]-daily["close"],lower,daily["close"]-daily["low"])
    )
    previous_atr = pd.Series(atr(daily,14),index=daily_index).shift(2).reindex(days).to_numpy()
    qualifies = (minute == 510) & (last_up+last_down >= previous_atr)
    excursion = direction(qualifies & (last_down >= 3*last_up) & (left_down >= .7*last_down),
                          qualifies & (last_up >= 3*last_down) & (left_up >= .7*last_up))

    start = close.shift(7)
    rise = close-start
    middle_first = close.shift(4)-(start+3*rise/7)
    middle_second = close.shift(3)-(start+4*rise/7)
    level_endpoints = rise.abs().lt(.25*vol) & index.to_series().diff(7).eq(7*QUARTER)
    u_shape = middle_first.le(-.65*vol) & middle_second.le(-.65*vol) & moves.gt(0)
    arch = middle_first.ge(.65*vol) & middle_second.ge(.65*vol) & moves.lt(0)
    curved = direction(new_event(level_endpoints & u_shape),new_event(level_endpoints & arch))
    return place_on_next_bar(reversal),excursion,place_on_next_bar(curved)


def cross_signals(bars, index, inputs):
    market = {"gold": series_on(bars.m15)}
    for name, symbol in SOURCE_BARS.items():
        path = inputs/f"{symbol}.npy"
        market[name] = series_on(np.load(path,allow_pickle=False)).reindex(index) if path.is_file() else pd.Series(np.nan,index=index)
    prices = pd.DataFrame(market, index=index).where(lambda values: values.gt(0))

    def changes(length):
        clock = index.to_series().diff(length).eq(length*QUARTER)
        returns = np.log(prices).diff(length).where(clock, axis=0)
        return returns.where(prices.notna().rolling(length+1).sum().eq(length+1))

    def z(values):
        scale = values.shift().rolling(480,min_periods=300).std()
        return values.div(scale.where(scale.gt(0)))

    one, two = changes(4), changes(8)
    one_z, two_z = z(one), z(two)
    prior_gold = one.gold.shift().rolling(480,min_periods=300)
    platinum_variance = one.platinum.shift().rolling(480,min_periods=300).var()
    beta = prior_gold.cov(one.platinum.shift()).div(platinum_variance.where(platinum_variance.gt(0)))
    residual = z(one.gold-beta*one.platinum)
    platinum_up = two_z.platinum.ge(1.25) & two_z.palladium.le(-1.25) & two_z.gold.abs().lt(.5)
    platinum_down = two_z.platinum.le(-1.25) & two_z.palladium.ge(1.25) & two_z.gold.abs().lt(.5)
    oil = one_z.wti.ge(2.) & one_z.sp500.le(-1.5) & one_z.gold.abs().lt(.5)
    crude = z(two.brent-two.wti).ge(2.) & two.brent.gt(0) & two_z.gold.abs().lt(.75)
    crypto = new_event(one_z.btc.le(-2.)) & new_event(one_z.eth.le(-2.)) & one_z.gold.lt(.5)
    equity = z(two.nasdaq-two.sp500).le(-2.) & two_z.sp500.abs().lt(1.) & two_z.gold.abs().lt(.5)
    hourly = one.loc[(index.minute == 45) & (index.hour >= 7) & (index.hour <= 16),["gold","sp500"]]
    old_hourly = hourly.shift(25)
    recent_hourly = hourly.shift()
    long_corr = old_hourly.gold.rolling(96).corr(old_hourly.sp500)
    short_corr = recent_hourly.gold.rolling(24).corr(recent_hourly.sp500)
    correlation_flip = long_corr.le(-.25) & short_corr.ge(.40)
    flip_z = z(hourly)
    flip_state = correlation_flip & flip_z.gold.abs().le(.35)
    flip = direction(new_event(flip_state & flip_z.sp500.ge(1.5)),new_event(flip_state & flip_z.sp500.le(-1.5)))
    signals = {
        "PlatinumResidual": direction(new_event(residual.le(-2)),new_event(residual.ge(2))),
        "PlatinumPalladium": direction(new_event(platinum_up),new_event(platinum_down)),
        "OilRiskOff": np.asarray(new_event(oil),dtype=np.int8),
        "CrudeBasisShock": np.asarray(new_event(crude),dtype=np.int8),
        "CryptoLiquidation": np.asarray(crypto,dtype=np.int8),
        "EquitySectorDivergence": np.asarray(new_event(equity),dtype=np.int8),
        "EquityCorrelationFlip": pd.Series(flip,index=hourly.index).reindex(index,fill_value=0).to_numpy(),
    }
    windows = {"PlatinumResidual": 4, "PlatinumPalladium": 8, "OilRiskOff": 4,
               "CrudeBasisShock": 8, "CryptoLiquidation": 4, "EquitySectorDivergence": 8, "EquityCorrelationFlip": 4}
    coverage = {
        name: (one if windows[name] == 4 else two)[list(names)].notna().all(axis=1).shift(fill_value=False)
        for name,names in CROSS_INPUTS.items()
    }
    return {name: place_on_next_bar(values) for name,values in signals.items()}, coverage


def signal_frame(bars, year, inputs):
    index = pd.to_datetime(bars.m15["time"],unit="s",utc=True)
    vol = pd.Series(atr(bars.m15,14),index=index)
    local = local_signals(bars,index,vol)
    cross,complete = cross_signals(bars,index,inputs)
    utc_minutes = index.hour*60+index.minute
    eligible = (index.weekday < 5) & (utc_minutes >= 435) & (utc_minutes <= 990)
    eligible &= index.to_series().diff().eq(QUARTER).to_numpy() & (np.arange(len(index))>=1200)
    frame = pd.DataFrame({name: np.where(eligible, values, 0) for name,values in (local | cross).items()},index=index)
    frame["atr"] = vol.shift()
    frame = within_period(frame,year)
    coverage = {name: float(values[eligible].reindex(frame.index).dropna().mean()) for name,values in complete.items()}
    return frame,coverage


def net_diagnostics(rows, start, end, trials):
    pnl = rows.net_pl.to_numpy(dtype=float)
    dates = pd.to_datetime(rows.exit_time_ms,unit="ms",utc=True).dt.normalize()
    days = pd.date_range(start,end,inclusive="left",tz="UTC")
    daily = rows.net_pl.groupby(dates).sum().reindex(days,fill_value=0.)
    if not len(pnl):
        return dict(stress_net=0., after_remove_best=0., month_ci=None, corrected_p=None),daily.to_numpy(dtype=float)
    monthly = daily.groupby(days.year*12+days.month).sum().to_numpy()
    rng = np.random.default_rng(20261203)
    samples = rng.choice(monthly,size=(3999,len(monthly)),replace=True).sum(axis=1)
    null = (rng.choice((-1,1),size=(3999,len(monthly)))*monthly).sum(axis=1)
    p = (1+np.count_nonzero(null >= monthly.sum()))/(1+len(null))
    metrics = dict(stress_net=float(pnl.sum()-len(pnl)),after_remove_best=float(pnl.sum()-max(0.,float(pnl.max()))),
                   month_ci=np.quantile(samples,[.025,.975]).tolist(),corrected_p=bonferroni_correction(p,trials))
    return metrics,daily.to_numpy(dtype=float)


def lifecycle(frame, name, year, trials):
    start,end = year_dates(year)
    trades = simulate(frame,name,year,adaptive=True)
    evaluation = audit(trades,name,start,end,"evaluation")
    funded = None
    if evaluation["atlas"]["status"] == "passed":
        passed = pd.Timestamp(evaluation["atlas"]["time"]).tz_convert("UTC")
        funded_start = str((passed.normalize()+pd.offsets.BDay(1)).date())
        if funded_start < end:
            cohort = simulate(frame,name,year,lots=.01,start_date=funded_start)
            funded = audit(cohort,name,funded_start,end,"funded")
            reference = dict(name=name,phase="funded",start=int(pd.Timestamp(funded_start,tz="UTC").timestamp()),
                             end_exclusive=int(pd.Timestamp(end,tz="UTC").timestamp()),net=float(cohort.net_pl.sum()))
            funded["atlas_standard"] = audit_trade_ledger(reference,cohort,account_type=Account)["atlas"]
    metrics,daily = net_diagnostics(trades,start,end,trials)
    return {"signals":int(frame[name].ne(0).sum()),"evaluation":evaluation,"funded":funded,**metrics},daily


def edge_gate(row):
    e = row["evaluation"]
    return e["trades"]>=20 and (e["pf"] or 0.)>=1.3 and row["stress_net"]>0. and row["after_remove_best"]>0.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    data = {}
    coverage = {}
    for year in YEARS:
        data[year],coverage[year] = signal_frame(load_bars(year),year,args.inputs)
    eligible = [name for name in NAMES if name not in CROSS_INPUTS or all(coverage[y][name]>=.9 for y in YEARS)]
    result = {"eligible":eligible,"input_coverage":coverage,"candidates":{},
              "periods":{y:year_dates(y) for y in YEARS}}
    daily_returns = {}
    for name in eligible:
        result["candidates"][name] = {}
        for year in YEARS:
            row,daily = lifecycle(data[year],name,year,len(eligible))
            daily_returns[name,year] = daily
            result["candidates"][name][year] = row
            e = row["evaluation"]
            print(name,year,e["trades"],round(e["net"],2),e["pf"],e["atlas"]["status"],flush=True)
            data[year][[name,"atr"]].to_csv(args.output/f"{name}_{year}_events.csv")
        (args.output/"screen.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    dev = [values.mean()/values.std() for (name,year),values in daily_returns.items() if year==2024 and values.std()>0]
    trial_variance = float(np.var(dev,ddof=1)) if len(dev)>=2 else None
    result["development_sharpe_variance_daily"] = trial_variance
    for (name,year),daily in daily_returns.items():
        result["candidates"][name][year]["deflated_sharpe_batch_only"] = (
            deflated_sharpe_ratio(daily,len(eligible),sr_variance=trial_variance)
            if trial_variance is not None and daily.std()>0 else None)
    result["edge_gate"] = [name for name,rows in result["candidates"].items() if all(edge_gate(rows[y]) for y in (2025,2026))]
    (args.output/"screen.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")


if __name__ == "__main__":
    main()
