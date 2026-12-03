"""Ten separate XAUUSD hypotheses and a bid/ask real-tick research screen."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.four_atlas_archive import load_bars, ticks_for_month
from scripts.research.four_atlas_lifecycle import COST, DAY, audit_trade_ledger, known_news
from scripts.research.retained_structure_audit import WeeklyAccessAccount
from scripts.research.retained_structure_stability import funded_news_guard
from src.research.market_study import adx, atr, efficiency_ratio, rsi


NAMES = (
    "DailyMomentum", "USSessionDrift", "RSI2Pullback", "BollingerReentry", "MACDZeroCross",
    "HeikinAshiFlip", "TickActivityImpulse", "NYGapFade", "PostReleaseDrift", "KaufmanAdaptive",
)


def direction(up, down):
    return np.select([up & ~down, down & ~up], [1, -1], default=0).astype(np.int8)


def place_on_next_bar(values):
    return np.r_[0, values[:-1]]


def kaufman_variants(residual, vol, efficiency, average, contiguous):
    """Return two closed-bar KAMA signals with distinct crossing semantics."""
    slopes = average.diff(3)
    near = residual.shift().abs().le(.20 * vol.shift())
    pullback = direction(near & slopes.gt(0) & residual.gt(.35*vol) & efficiency.ge(.50),
                         near & slopes.lt(0) & residual.lt(-.35*vol) & efficiency.ge(.50))
    follow = np.zeros(len(residual),dtype=np.int8)
    r,a,e,s = (series.to_numpy() for series in (residual,vol,efficiency,slopes))
    side, crossing = 0, -1
    for i in range(1,len(r)):
        if not contiguous[i]:
            side = 0
            continue
        if r[i-1]<=0<r[i]:
            side,crossing=1,i
        elif r[i-1]>=0>r[i]:
            side,crossing=-1,i
        if side and (i-crossing>4 or side*r[i]<=0):
            side=0
        if side and side*s[i]>0 and side*r[i]>.35*a[i] and e[i]>=.55:
            follow[i]=side
            side=0
    return {"KaufmanFollowThrough":follow,"KaufmanPullback":pullback}


def signals(bars, tuned=False, kaufman_research=False):
    source = bars.m15
    index = pd.to_datetime(source["time"], unit="s", utc=True)
    c, o, h, low = (pd.Series(source[name], index=index) for name in ("close", "open", "high", "low"))
    vol = pd.Series(atr(source, 14), index=index)
    utc_day = index.normalize()
    utc_min = index.hour * 60 + index.minute
    day_close = pd.Series(bars.d1["close"], index=pd.to_datetime(bars.d1["time"], unit="s", utc=True))

    def closed_daily(values):
        return pd.Series(pd.Series(values, index=day_close.index).shift().reindex(utc_day).to_numpy(), index=index)

    out = {}
    move = closed_daily(day_close.pct_change(20))
    out["DailyMomentum"] = direction((utc_min == 480) & move.gt(.008), (utc_min == 480) & move.lt(-.008))

    ny = index.tz_convert("America/New_York")
    ny_day = ny.normalize()
    ny_min = ny.hour * 60 + ny.minute
    early = c.where(ny_min == 525).groupby(ny_day).ffill() - o.where(ny_min == 510).groupby(ny_day).ffill()
    drift_up, drift_down = early.gt(.6 * vol.shift()), early.lt(-.6 * vol.shift())
    if tuned:
        first_leg = (c-o).where(ny_min == 510).groupby(ny_day).ffill()
        second_leg = (c-o).where(ny_min == 525).groupby(ny_day).ffill()
        drift_up &= first_leg.gt(0) & second_leg.gt(0)
        drift_down &= first_leg.lt(0) & second_leg.lt(0)
    out["USSessionDrift"] = direction((utc_min == 930) & drift_up, (utc_min == 930) & drift_down)

    fast_rsi = closed_daily(rsi(day_close.to_numpy(), 2))
    daily_bias = closed_daily(day_close - day_close.ewm(span=100, adjust=False, min_periods=100).mean())
    out["RSI2Pullback"] = direction((utc_min == 510) & fast_rsi.lt(15) & daily_bias.gt(0),
                                    (utc_min == 510) & fast_rsi.gt(85) & daily_bias.lt(0))

    z = (c - c.rolling(20).mean()) / c.rolling(20).std(ddof=0).replace(0, np.nan)
    quiet = pd.Series(adx(source, 14), index=index).lt(22)
    out["BollingerReentry"] = place_on_next_bar(direction(quiet & z.shift().le(-2) & z.gt(-2),
                                                          quiet & z.shift().ge(2) & z.lt(2)))
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    macd_up, macd_down = macd.shift().le(0) & macd.gt(0), macd.shift().ge(0) & macd.lt(0)
    if tuned:
        scaled = macd.div(vol.where(vol.gt(0)))
        macd_up = scaled.shift().le(.18) & scaled.gt(.18) & move.gt(0)
        macd_down = scaled.shift().ge(-.18) & scaled.lt(-.18) & move.lt(0)
    out["MACDZeroCross"] = place_on_next_bar(direction(macd_up, macd_down))

    ha_close = ((o+h+low+c)*.25).to_numpy()
    ha_open = np.empty(len(c))
    ha_open[0] = (o.iloc[0]+c.iloc[0])*.5
    for i in range(1,len(c)):
        ha_open[i] = (ha_open[i-1] + ha_close[i-1])*.5
    ha_body = pd.Series(ha_close-ha_open, index=index)
    bullish = ha_body.gt(.25*vol) & ha_body.shift().lt(0) & ha_body.shift(2).lt(0)
    bearish = ha_body.lt(-.25*vol) & ha_body.shift().gt(0) & ha_body.shift(2).gt(0)
    out["HeikinAshiFlip"] = place_on_next_bar(direction(bullish, bearish))

    activity = pd.Series(source["tick_volume"], index=index, dtype=float)
    typical_activity = activity.groupby(utc_min).transform(lambda group: group.shift().rolling(20,min_periods=10).median())
    event = activity.ge(1.8 * typical_activity) & typical_activity.gt(0)
    out["TickActivityImpulse"] = place_on_next_bar(direction(event & (c-o).gt(1.1*vol.shift()),
                                                             event & (o-c).gt(1.1*vol.shift())))

    ny_close = c[ny_min == 945].groupby(ny_day[ny_min == 945]).last()
    previous_close = ny_close.reindex(ny_day.unique()).ffill().shift()
    previous = pd.Series(previous_close.reindex(ny_day).to_numpy(), index=index)
    gap = o-previous
    out["NYGapFade"] = place_on_next_bar(direction((ny_min==570) & gap.lt(-1.5*vol.shift()) & c.gt(o),
                                                  (ny_min==570) & gap.gt(1.5*vol.shift()) & c.lt(o)))

    events = pd.read_csv("research/events/usd_high_impact_2022_2026.csv")
    major = events.loc[events.verified.eq("yes") & events.category.isin(["CPI", "NFP", "FOMC_STATEMENT", "PCE"])]
    news_signal = np.zeros(len(index), dtype=np.int8)
    for timestamp in pd.to_datetime(major.scheduled_utc, utc=True).unique():
        i = index.searchsorted(timestamp)
        if i < 1 or i+2 >= len(index) or index[i-1] != timestamp-pd.Timedelta(minutes=15) or index[i+2] != timestamp+pd.Timedelta(minutes=30):
            continue
        impulse = c.iloc[i+1]-c.iloc[i-1]
        if abs(impulse) >= .65*vol.iloc[i-1] > 0:
            if tuned and (c.iloc[i]-c.iloc[i-1])*(c.iloc[i+1]-c.iloc[i]) <= 0:
                continue
            news_signal[i+2] = np.sign(impulse)
    out["PostReleaseDrift"] = news_signal

    efficiency = pd.Series(efficiency_ratio(c.to_numpy(), 10), index=index)
    alpha = ((efficiency.fillna(0)*(2/3-2/31)+2/31)**2).to_numpy()
    kama = np.empty(len(c))
    prices = c.to_numpy()
    kama[0] = prices[0]
    for i in range(1,len(kama)):
        kama[i] = kama[i-1] + alpha[i]*(prices[i]-kama[i-1])
    residual = c-kama
    active_trend = efficiency.ge(.55)
    out["KaufmanAdaptive"] = place_on_next_bar(direction(active_trend & residual.shift().le(0) & residual.gt(.35*vol),
                                                         active_trend & residual.shift().ge(0) & residual.lt(-.35*vol)))

    adjacent = index.to_series().diff().eq(pd.Timedelta(minutes=15)).to_numpy()
    eligible = ((utc_min>=435) & (utc_min<=990) & (index.weekday<5) & adjacent &
                (np.arange(len(index))>=1200))
    frame = pd.DataFrame({name: np.where(eligible, out[name], 0) for name in NAMES}, index=index)
    if kaufman_research:
        variants = kaufman_variants(residual,vol,efficiency,pd.Series(kama,index=index),adjacent)
        for name,raw in variants.items():
            frame[name]=np.where(eligible,place_on_next_bar(raw),0)
    frame["atr"] = vol.shift()
    return frame


def year_dates(year):
    return f"{year}-01-01", "2026-11-01" if year == 2026 else f"{year+1}-01-01"


def within_period(frame, year):
    start, end = (pd.Timestamp(day, tz="UTC") for day in year_dates(year))
    return frame[(frame.index>=start) & (frame.index<end)]


def simulate(frame, name, year, lots=.02, start_date=None, stop_atr=2., target_atr=3., adaptive=False):
    """Use actual spread, risk-capped size and one trade per UTC day."""
    start, end = (pd.Timestamp(day, tz="UTC").value//1_000_000 for day in year_dates(year))
    if start_date is not None:
        start = pd.Timestamp(start_date, tz="UTC").value//1_000_000
    tape = {month: ticks_for_month(year, month) for month in sorted(set(frame.index.month))}
    news = known_news()
    last_day, last_close = -1, -1
    rows = []
    slip = COST.slip(.001)
    for stamp, state in frame.loc[frame[name].ne(0), [name, "atr"]].iterrows():
        time = stamp.value//1_000_000
        if not start<=time<end or time//DAY==last_day or time<=last_close:
            continue
        day, side = time//DAY, int(state[name])
        risk = stop_atr*state.atr
        if not np.isfinite(risk) or risk<=0:
            continue
        sizes = (.03,.02,.01) if adaptive else (lots,)
        size = next((n for n in sizes if n<=lots and risk*n*100+5<=35),0.)
        if size==0.:
            continue
        fee = COST.commission_per_lot_roundtrip * size
        q = tape[stamp.month]
        idx = int(q["ms"].searchsorted(time))
        if idx>=len(q) or q["ms"][idx]>=time+60_000 or q["ask"][idx]-q["bid"][idx]>.35000001:
            continue
        entered = int(q["ms"][idx])
        near = news.searchsorted(entered-300_000)
        if near<len(news) and news[near]<=entered+300_000:
            continue
        entry = q["ask" if side>0 else "bid"][idx] + side*slip
        stop, target = entry-side*risk, entry+side*target_atr*state.atr
        latest = min(entered+8*3_600_000, day*DAY+20*3_600_000, end-1)
        terminal = int(q["ms"].searchsorted(latest))
        if terminal>=len(q) or q["ms"][terminal]//DAY!=day:
            terminal = int(q["ms"].searchsorted((day+1)*DAY))-1
        if terminal<=idx:
            continue
        side_quotes = q["bid" if side>0 else "ask"]
        path = (side_quotes[idx+1:terminal+1]-entry)*side
        crossed = np.flatnonzero((path<=-risk) | (path>=target_atr*state.atr))
        if len(crossed):
            j = idx+1+int(crossed[0])
            take = path[crossed[0]] >= target_atr*state.atr
            exit_price = target if take else side_quotes[j]-side*slip
            reason = "TP" if take else "SL"
        else:
            j, reason = terminal, "TIME"
            exit_price = side_quotes[j]-side*slip
        exited = int(q["ms"][j])
        gross = (exit_price-entry)*side*size*100
        rows.append(dict(ticket=len(rows)+1,strategy=name,is_buy=side>0,lots=size,entry_time=entered//1000,
                         exit_time=exited//1000,entry_time_ms=entered,exit_time_ms=exited,entry_quote_index=idx,
                         exit_quote_index=j,entry_price=entry,exit_price=exit_price,initial_sl=stop,tp=target,
                         entry_fee=0.,commission=fee,gross_pl=gross,swap=0.,net_pl=gross-fee,exit_reason=reason))
        last_day, last_close = day, exited
    return pd.DataFrame(rows, columns=("ticket","strategy","is_buy","lots","entry_time","exit_time","entry_time_ms",
                                      "exit_time_ms","entry_quote_index","exit_quote_index","entry_price","exit_price",
                                      "initial_sl","tp","entry_fee","commission","gross_pl","swap","net_pl","exit_reason"))


def audit(rows, name, start, end, phase):
    params = dict(name=name,phase=phase,start=int(pd.Timestamp(start,tz="UTC").timestamp()),
                  end_exclusive=int(pd.Timestamp(end,tz="UTC").timestamp()), net=float(rows.net_pl.sum()))
    # Quote indices and timestamps refer to the original monthly native broker archive.
    result = audit_trade_ledger(params, rows, account_type=WeeklyAccessAccount)
    pnl = rows.net_pl
    wins, losses = float(pnl[pnl>0].sum()), float(-pnl[pnl<0].sum())
    return dict(trades=len(pnl),net=float(pnl.sum()),pf=wins/losses if losses else None,
                win_rate=float((pnl>0).mean()) if len(pnl) else None,
                without_best=float(pnl.sum()-max(0.,float(pnl.max()))) if len(pnl) else 0.,
                expectancy=float(pnl.mean()) if len(pnl) else None,**result)


def portfolio_vector(frame, name, file, funded=False):
    chosen = frame.loc[frame[name].ne(0) & frame.atr.gt(0)]
    vector = pd.DataFrame({"retained_magic":0,"retained_direction":0,"keep":0,
                           "retest":chosen[name].to_numpy(),"failed_break":0},
                          index=chosen.index.as_unit("s").asi8)
    vector.index.name = "utc_block"
    if funded:
        vector = funded_news_guard(vector, known_news())
    file.write_text(vector.to_csv(lineterminator="\n").rstrip("\n"),encoding="ascii",newline="\n")


def evaluate_lifecycle(frame, name, year, adaptive, stop_atr=2., max_lots=.02):
    start,end=year_dates(year)
    target_atr=1.5*stop_atr
    trades=simulate(frame,name,year,lots=max_lots,adaptive=adaptive,stop_atr=stop_atr,target_atr=target_atr)
    evaluation=audit(trades,name,start,end,"evaluation")
    continuation=None
    if evaluation["atlas"]["status"]=="passed":
        passed=pd.Timestamp(evaluation["atlas"]["time"]).tz_convert("UTC")
        funded=str((passed.normalize()+pd.offsets.BDay(1)).date())
        if funded<end:
            rows=simulate(frame,name,year,.01,funded,stop_atr=stop_atr,target_atr=target_atr)
            continuation=audit(rows,name,funded,end,"funded")
    return {"evaluation":evaluation,"funded":continuation}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--adaptive",action="store_true")
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    summary={}
    for year in (2024,2025,2026):
        frame=within_period(signals(load_bars(year)),year)
        summary[year]={}
        for name in NAMES:
            result=evaluate_lifecycle(frame,name,year,args.adaptive)
            summary[year][name]=result
            evaluation,continuation=result["evaluation"],result["funded"]
            print(year,name,evaluation["trades"],round(evaluation["net"],2),evaluation["pf"],evaluation["atlas"]["status"],
                  (continuation["atlas"]["modeled_cash_received"] if continuation else None),flush=True)
            if year!=2024 and frame[name].ne(0).any():
                portfolio_vector(frame,name,args.output/f"XauTen_{year}_{name}.csv")
                portfolio_vector(frame,name,args.output/f"XauTen_{year}_{name}Funded.csv",funded=True)
    suffix="_adaptive" if args.adaptive else ""
    (args.output/f"ten_screen{suffix}.json").write_text(json.dumps(summary,indent=2,allow_nan=False),encoding="utf-8")


if __name__=="__main__":
    main()
