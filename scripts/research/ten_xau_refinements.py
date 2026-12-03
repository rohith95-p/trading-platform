"""Freeze focused entry changes and select risk geometry using 2024 only."""

import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.research.four_atlas_archive import load_bars
from scripts.research.four_atlas_lifecycle import known_news
from scripts.research.retained_structure_stability import funded_news_guard
from scripts.research.ten_xau_setups import evaluate_lifecycle, portfolio_vector, signals, within_period


SETUPS = ("MACDZeroCross", "USSessionDrift", "PostReleaseDrift")
GEOMETRIES = (1.5, 2.0)


def select_profile(results, minimum):
    eligible = [(stop, result) for stop,result in results.items() if result["trades"] >= minimum]
    if not eligible:
        return 2.0
    return max(eligible,key=lambda case: (
        case[1]["atlas"]["status"] == "passed", case[1]["expectancy"], case[0],
    ))[0]


def export_satellite(directory, baseline_dir, year, prefix, setup, alias):
    retained = pd.read_csv(baseline_dir/f"RetainedStructure_{year}_V2.csv",index_col="utc_block")
    retained = retained.loc[retained.retained_magic.ne(0),["retained_magic","retained_direction"]].copy()
    retained["keep"] = 1
    signals = pd.read_csv(directory/f"{prefix}_{year}_{setup}.csv",index_col="utc_block")
    combined = retained.join(signals[["retest","failed_break"]],how="outer").sort_index().fillna(0).astype(int)
    for suffix,vector in (("",combined),("Funded",funded_news_guard(combined,known_news()))):
        path = directory/f"{prefix}_{year}_{alias}{suffix}.csv"
        path.write_text(vector.to_csv(lineterminator="\n").rstrip("\n"),encoding="ascii",newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--baseline-vectors",type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    development = within_period(signals(load_bars(2024),tuned=True),2024)
    comparisons = {}
    selected = {}
    for name in SETUPS:
        results = {stop:evaluate_lifecycle(development,name,2024,True,stop)["evaluation"] for stop in GEOMETRIES}
        comparisons[name] = results
        selected[name] = select_profile(results,10 if name == "PostReleaseDrift" else 20)
        print("Development",name,selected[name],
              [(stop,row["trades"],round(row["net"],2),row["atlas"]["status"]) for stop,row in results.items()],
              flush=True)
    (args.output/"selected_profiles.json").write_text(json.dumps(selected,indent=2),encoding="utf-8")
    results={"development":comparisons,"frozen_stops":selected,"comparison":{}}

    for year in (2025,2026):
        frame=within_period(signals(load_bars(year),tuned=True),year)
        results["comparison"][year]={}
        for name,stop in selected.items():
            result=evaluate_lifecycle(frame,name,year,True,stop)
            results["comparison"][year][name]=result
            evaluation=result["evaluation"]
            print(year,name,evaluation["trades"],round(evaluation["net"],2),evaluation["pf"],
                  evaluation["atlas"]["status"],flush=True)
            if frame[name].ne(0).any():
                portfolio_vector(frame,name,args.output/f"XauTune_{year}_{name}.csv")
                portfolio_vector(frame,name,args.output/f"XauTune_{year}_{name}Funded.csv",funded=True)
        if args.baseline_vectors is not None:
            export_satellite(args.output,args.baseline_vectors,year,"XauTune","PostReleaseDrift","PostSatellite")
    (args.output/"ten_refinement_screen.json").write_text(json.dumps(results,indent=2,allow_nan=False),encoding="utf-8")


if __name__ == "__main__":
    main()
