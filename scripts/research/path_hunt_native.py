"""Run selected candidates and their shared-account portfolio in local MT5."""
from pathlib import Path
import json
import os
import subprocess
import pandas as pd
from scripts.research.path_hunt_100 import OUTPUT,COMMON
from scripts.research.retained_structure_audit import audit
from scripts.research.ten_xau_setups import year_dates

def full_ticks(year):
    from scripts.research.four_atlas_archive import ticks_for_month
    return sum(len(ticks_for_month(year,m)) for m in range(1,11 if year==2026 else 13))

def native(key,year,phase,start,*,shared=False,funded_size=None,fixed_two_budget=None):
    suffix='F' if phase=='funded' else ''
    vector=COMMON/f'Path{key}{year}{suffix}.csv'
    start_default,end=year_dates(year)
    terminal=Path(os.environ['TEMP'])/'UltraEAReview20261120/RetainedPhase'
    folder=OUTPUT/'native'
    folder.mkdir(exist_ok=True)
    stem=folder/f'RetainedStructureResearch_{year}_portfolio{"_funded" if suffix else ""}_combined_mask5_phase_split_{key}'
    output=stem.with_suffix('.json')
    if output.exists():
        return json.loads(output.read_text())
    command=['powershell','-NoProfile','-File','research/mt5_retained/run_tester.ps1','-Terminal',str(terminal),'-Year',str(year),'-Roster','portfolio','-Mask','5','-Phase',phase,'-Policy','phase_split','-Expert','RetainedStructureResearch','-StructureFile',vector.name,'-StructureStandalone','-IncludeNewSetups','-Attempt',key,'-OutputDirectory',str(folder.resolve()),'-FromDate',start.replace('-','.')]
    if funded_size is not None:
        if phase!='funded' or funded_size not in (.02,.03):
            raise ValueError('Research sizing requires a funded replay at a supported maximum size')
        command.extend(['-ResearchFundedSizing','-StandaloneMaxLots',format(funded_size,'.2f'),'-Compile'])
    if shared:
        command.remove('-StructureStandalone')
    if fixed_two_budget is not None:
        if fixed_two_budget not in (35,65) or funded_size is not None:
            raise ValueError('Invalid fixed-size research budget')
        command.extend(['-FixedTwoBudget',str(fixed_two_budget),'-Compile'])
    if suffix:
        command.append('-PayoutGuard')
    elif year in (2024,2025,2026):
        command.extend(['-ExpectedTicks',str(full_ticks(year))])
    subprocess.run(command,check=True)
    result=audit(stem,start,end,phase,vector)
    output.write_text(json.dumps(result,indent=2))
    return result

def run(key,year):
    ev=native(key,year,'evaluation',f'{year}-01-01')
    funded=None
    if ev['next_funded_start'] and ev['next_funded_start']<year_dates(year)[1]:
        funded=native(key,year,'funded',ev['next_funded_start'])
    return {'evaluation':ev,'funded':funded}

def main():
    scores=json.loads((OUTPUT/'screen.json').read_text())
    candidates=[k for k,v in scores.items() if v['2026']['passed']]
    if not candidates:
        candidates=[max(scores,key=lambda k:min(scores[k][y]['pf'] or 0 for y in ['2025','2026']))]
    results={}
    survivors=[]
    for k in candidates:
        results[k]={y:run(k,y) for y in (2026,2025,2024)}
        def passes(y):
            ev=results[k][y]['evaluation']
            return ev['atlas']['status']=='passed' and (ev['pf'] or 0)>=1.3 and ev['trades']>=20 and ev['net_without_best']>0 and ev['net']>ev['trades']
        if passes(2026) and (passes(2025) or passes(2024)):
            survivors.append(k)
    if survivors:
        for y in (2026,2025,2024):
            for suffix in ('','F'):
                frames=[pd.read_csv(COMMON/f'Path{k}{y}{suffix}.csv') for k in survivors]
                combined=pd.concat(frames).drop_duplicates('utc_block',keep='first').sort_values('utc_block')
                combined.to_csv(COMMON/f'PathBook{y}{suffix}.csv',index=False,lineterminator='\n')
        results['Book']={y:run('Book',y) for y in (2026,2025,2024)}
    (OUTPUT/'native_outcomes.json').write_text(json.dumps({'candidates':candidates,'survivors':survivors,'results':results},indent=2))

if __name__=='__main__':
    main()



