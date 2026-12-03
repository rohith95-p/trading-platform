"""Compare two fixed 0.02-lot stop budgets through separate Atlas attempts."""
from shutil import copyfile
import json
from scripts.research.path_hunt_native import native
from scripts.research.path_hunt_100 import COMMON,OUTPUT
from scripts.research.retained_native_account import read_export,normalize
from scripts.research.ten_xau_setups import year_dates

if __name__=='__main__':
    results={}
    for budget in (35,65):
        for year in (2025,2026):
            key=f'FixedTwoB{budget}'
            for suffix in ('','F'):
                copyfile(COMMON/f'PathMixedAdaptive{year}{suffix}.csv',COMMON/f'Path{key}{year}{suffix}.csv')
            start,end=year_dates(year)
            record={}
            for phase in ('evaluation','funded'):
                r=native(key,year,phase,start,shared=True,fixed_two_budget=budget)
                file=next((OUTPUT/'native').glob(f'*_{year}_portfolio{"_funded" if phase=="funded" else ""}_combined*{key}_deals.csv'))
                t=normalize(read_export(file))
                assert len(t)>0 and t.lots.eq(.02).all()
                risk=(t.entry_price-t.initial_sl).abs()*t.lots*100+5
                assert risk.max()<=budget+.01
                record[phase]=r
                print(budget,year,phase,r['atlas']['status'],round(r['net'],2),r['atlas']['modeled_cash_received'],round(r['atlas']['max_equity_drawdown_pct'],2),flush=True)
                start=r['next_funded_start']
                if not start or start>=end:break
            results.setdefault(budget,{})[year]=record
            (OUTPUT/'fixed_two_portfolio_results.json').write_text(json.dumps(results,indent=2))
