"""Measure payout constraints from native fills and test a funded-only exit change."""
import json
from collections import defaultdict
import pandas as pd
from scripts.research.path_hunt_100 import COMMON,OUTPUT
from scripts.research.path_hunt_native import native
from scripts.research.retained_structure_audit import WeeklyAccessAccount
from scripts.research.four_atlas_lifecycle import audit_trade_ledger
from scripts.research.retained_native_account import comparable,normalize,read_export

class Trace(WeeklyAccessAccount):
    observations=[]
    def maybe_pay(self,ms):
        when=pd.Timestamp(ms,unit='ms',tz='UTC')
        if self.phase=='funded' and self.status=='active' and not self.open and self.wait_until is not None and ms>=self.wait_until and when.weekday()<5:
            profit=sum(self.cycle.values())
            gross=200 if self.strikes else self.gross_for_standard_payout
            self.observations.append((when.strftime('%Y-%m'), min(profit,self.cash-self.profit_anchor)>=gross,self.qualifying_days()>=3,max(self.lifetime.values(),default=0)<=.2*profit))
        return super().maybe_pay(ms)

def baseline(year,key='SecondAdaptive'):
    stem=OUTPUT/'native'/f'RetainedStructureResearch_{year}_portfolio_funded_combined_mask5_phase_split_{key}'
    report=json.loads(stem.with_suffix('.json').read_text())
    fills=comparable(normalize(read_export(stem.with_name(stem.name+'_deals.csv'))))
    ts=lambda k:int(pd.Timestamp(report[k]).timestamp())
    Trace.observations=[]
    replay=audit_trade_ledger(dict(name='trace',phase='funded',start=ts('start'),end_exclusive=ts('end_exclusive'),net=float(fills.net_pl.sum())),fills,account_type=Trace)
    assert replay['atlas']['modeled_cash_received']==report['atlas']['modeled_cash_received']
    groups=defaultdict(list)
    for month,*flags in Trace.observations:
        groups[month].append(flags)
    return {m:dict(gross_ever=any(v[0] for v in rows),days_ever=any(v[1] for v in rows),consistency_ever=any(v[2] for v in rows),all_together=any(all(v) for v in rows)) for m,rows in groups.items()},str(pd.Timestamp(report['start']).date())

if __name__=='__main__':
    results={}
    for year in (2025,2026):
        trace,start=baseline(year)
        print(year,trace,flush=True)
        v=pd.read_csv(COMMON/f'PathSecondAdaptive{year}F.csv')
        v['failed_break']=v.retest
        v['retest']=0
        v.to_csv(COMMON/f'PathMonthlyEqualRisk{year}F.csv',index=False,lineterminator='\n')
        result=native('MonthlyEqualRisk',year,'funded',start)
        results[year]=dict(baseline_gates=trace,revised=result)
        (OUTPUT/'monthly_gate_test.json').write_text(json.dumps(results,indent=2))
        print(year,result['net'],result['atlas']['status'],result['atlas']['modeled_cash_received'],flush=True)

