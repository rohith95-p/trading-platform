from scripts.research.second_portfolio import eligible_sides
from scripts.research.path_hunt_100 import COMMON,OUTPUT
from scripts.research.ten_xau_setups import portfolio_vector
from scripts.research.path_hunt_native import run
import numpy as np
import pandas as pd
import json

def generate(year):
    reference,_,eligible=eligible_sides(year)
    remaining=eligible.drop(columns='H051')
    votes=remaining.sum(axis=1)
    chosen=np.sign(votes).where(votes.abs()==remaining.ne(0).sum(axis=1),0)
    frame=pd.DataFrame({'DropNarrow':chosen,'atr':reference.atr})
    for suffix in ('','F'):
        portfolio_vector(frame,'DropNarrow',COMMON/f'PathDropNarrow{year}{suffix}.csv',funded=bool(suffix))

if __name__=='__main__':
    records={}
    for year in (2025,2026,2024):
        generate(year)
        records[year]=run('DropNarrow',year)
        (OUTPUT/'narrow_range_ablation.json').write_text(json.dumps(records,indent=2))
