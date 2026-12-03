"""Gold jump continuation when continuous variation confirms the isolated move."""
import numpy as np
import pandas as pd
from scripts.research.path_hunt_100 import COMMON
from scripts.research.path_hunt_native import run
from scripts.research.four_atlas_archive import load_bars
from scripts.research.ten_xau_setups import portfolio_vector, year_dates

def generate(year):
    minute=pd.DataFrame(load_bars(year).m1)
    time=pd.DatetimeIndex(pd.to_datetime(minute.time,unit="s",utc=True))
    block=minute.pivot_table(index=time.floor("15min"),columns=time.minute%15,values="close").dropna()
    changes=np.log(block).diff(axis=1).iloc[:,1:]
    variance=changes.pow(2).sum(axis=1)
    bipower=np.pi/2*14/13*(changes.abs()*changes.abs().shift(1,axis=1)).sum(axis=1)
    largest=changes.where(changes.abs().eq(changes.abs().max(axis=1),axis=0)).sum(axis=1)
    residual=changes.sum(axis=1)-largest
    active=(variance.gt(0)&(1-bipower/variance).gt(.45)&(residual*largest).gt(0)&residual.abs().ge(.25*largest.abs()))
    signal=np.sign(largest).where(active,0)
    signal.index+=pd.Timedelta(minutes=15)
    start,end=year_dates(year)
    mins=signal.index.hour*60+signal.index.minute
    signal=signal[(signal.index>=pd.Timestamp(start,tz='UTC'))&(signal.index<pd.Timestamp(end,tz='UTC'))&(signal.index.weekday<5)&(mins>=435)&(mins<=990)]
    frame=pd.DataFrame({'JumpConfirm':signal,'atr':1.})
    for suffix in ('','F'):
        portfolio_vector(frame,'JumpConfirm',COMMON/f'PathJumpConfirm{year}{suffix}.csv',funded=bool(suffix))

if __name__=='__main__':
    for year in (2026,2025,2024):
        generate(year)
        outcome=run('JumpConfirm',year)
        ev=outcome['evaluation']
        funded=outcome['funded']
        print(year,ev['trades'],round(ev['net'],2),ev['pf'],ev['atlas']['status'],funded['atlas']['modeled_cash_received'] if funded else None,flush=True)
