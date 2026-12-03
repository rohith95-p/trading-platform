import json
from shutil import copyfile
from scripts.research.path_hunt_100 import COMMON,OUTPUT
from scripts.research.path_hunt_native import native
from scripts.research.retained_native_account import normalize,read_export

if __name__=='__main__':
    previous=json.loads((OUTPUT/'mixed_monthly.json').read_text())['MixedAdaptive']
    results={}
    for year in (2025,2026):
        start=previous[str(year)]['evaluation']['next_funded_start']
        key='MixedCappedTwo'
        copyfile(COMMON/f'PathMixedAdaptive{year}F.csv',COMMON/f'Path{key}{year}F.csv')
        result=native(key,year,'funded',start,shared=True,funded_size=.02)
        fills=normalize(read_export(next((OUTPUT/'native').glob(f'*_{year}_portfolio_funded*{key}_deals.csv'))))
        core=fills[~fills.strategy.eq('STRUCTURE_BREAK_RETEST')]
        assert core.lots.eq(.01).all()
        extra=fills[fills.strategy.eq('STRUCTURE_BREAK_RETEST')]
        assert (extra.initial_sl.sub(extra.entry_price).abs()*extra.lots*100+5<=35.01).all()
        results[year]={'result':result,'extra_sizes':extra.lots.value_counts().to_dict()}
        (OUTPUT/'funded_lot_comparison.json').write_text(json.dumps(results,indent=2))
        print(year,results[year]['extra_sizes'],result['net'],result['atlas']['modeled_cash_received'],result['atlas']['status'],flush=True)
