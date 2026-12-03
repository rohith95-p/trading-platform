"""Combine the unchanged retained entries and adaptive research signals in one native account."""
import json
import pandas as pd
from scripts.research.path_hunt_100 import COMMON,OUTPUT
from scripts.research.path_hunt_native import native
from scripts.research.ten_xau_setups import year_dates

def build(year,key,late):
    core=pd.read_csv(COMMON/f'RetainedStructure_{year}_V2.csv').set_index('utc_block')
    core=core.loc[core.retained_magic.ne(0),['retained_magic','retained_direction','keep']].assign(keep=1)
    for suffix in ('','F'):
        extra=pd.read_csv(COMMON/f'PathSecondAdaptive{year}{suffix}.csv').set_index('utc_block')[['retest','failed_break']]
        if late:
            extra=extra[(extra.index%86400)>=12*3600+30*60]
        frame=core.join(extra,how='outer').fillna(0).astype(int).sort_index()
        frame.to_csv(COMMON/f'Path{key}{year}{suffix}.csv',lineterminator='\n')

if __name__=='__main__':
    results={}
    for key,late in [('MixedAdaptive',False),('MixedLate',True)]:
        for year in (2026,2025):
            build(year,key,late)
            start,end=year_dates(year)
            ev=native(key,year,'evaluation',start,shared=True)
            activation=ev['next_funded_start']
            funded=native(key,year,'funded',activation,shared=True) if activation and activation<end else None
            results.setdefault(key,{})[year]=dict(evaluation=ev,funded=funded)
            (OUTPUT/'mixed_monthly.json').write_text(json.dumps(results,indent=2))
            print(key,year,ev['atlas']['status'],(funded['net'],funded['atlas']['status'],funded['atlas']['modeled_cash_received']) if funded else None,flush=True)
