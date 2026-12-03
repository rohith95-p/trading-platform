"""Freeze adaptive-average entry profiles on 2024 and compare both payout paths."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scripts.research.four_atlas_archive import load_bars
from scripts.research.ten_xau_refinements import export_satellite
from scripts.research.ten_xau_setups import evaluate_lifecycle, portfolio_vector, signals, within_period


VARIANTS = ("KaufmanFollowThrough", "KaufmanPullback")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--baseline-vectors",type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    development=within_period(signals(load_bars(2024),kaufman_research=True),2024)
    fits=[]
    for name in VARIANTS:
        for stop in (1.5,2.0):
            result=evaluate_lifecycle(development,name,2024,True,stop)["evaluation"]
            fits.append(dict(signal=name,stop=stop,metrics=result))
            print("2024",name,stop,result["trades"],round(result["net"],2),result["pf"],
                  result["atlas"]["status"],flush=True)
    eligible=[case for case in fits if case["metrics"]["trades"]>=25]
    if not eligible:
        raise ValueError("Neither Kaufman variant has enough entries to select a development profile")
    best=max(eligible,key=lambda case:(case["metrics"]["atlas"]["status"]=="passed",
                                      case["metrics"]["without_best"]>0,case["metrics"]["expectancy"]))
    name,stop=best["signal"],best["stop"]
    print("Frozen",name,stop,flush=True)
    profiles=dict(signal=name,stop_atr=stop,evaluation_max_lots=.02,funded_lots=.01,
                  size_stress_lots=.03,satellite_stop_atr=2.)
    (args.output/"frozen_kaufman.json").write_text(json.dumps(profiles,indent=2),encoding="utf-8")
    comparisons={}
    for year in (2025,2026):
        frame=within_period(signals(load_bars(year),kaufman_research=True),year)
        comparisons[year]={}
        for lots in (.02,.03):
            case=evaluate_lifecycle(frame,name,year,True,stop,max_lots=lots)
            comparisons[year][str(lots)]=case
            row=case["evaluation"]
            print(year,lots,row["trades"],round(row["net"],2),row["pf"],row["atlas"]["status"],flush=True)
        for suffix,funded in (("",False),("Funded",True)):
            portfolio_vector(frame,name,args.output/f"Kaufman_{year}_{name}{suffix}.csv",funded=funded)
            portfolio_vector(frame,"KaufmanAdaptive",args.output/f"Kaufman_{year}_KaufmanAdaptive{suffix}.csv",funded=funded)
        export_satellite(args.output,args.baseline_vectors,year,"Kaufman",name,"Satellite")
        export_satellite(args.output,args.baseline_vectors,year,"Kaufman","KaufmanAdaptive","RawSatellite")
    proof=dict(development=fits,profile=profiles,comparison=comparisons)
    (args.output/"kaufman_screen.json").write_text(json.dumps(proof,indent=2,allow_nan=False),encoding="utf-8")


if __name__=="__main__":
    main()
