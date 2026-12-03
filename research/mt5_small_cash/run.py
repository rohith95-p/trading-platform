"""Run independent small-account tests in the two existing, isolated MT5 installations."""
import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from scripts.research.luna_six_month_audit import read_report

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULTS = ROOT / "research/results/small_cash"
BASE = Path(os.environ["TEMP"]) / "UltraEAReview20261120"


def contents(path):
    raw = path.read_bytes()
    return raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")


def build(terminal):
    dest = terminal / "MQL5/Experts/SmallCash"
    dest.mkdir(exist_ok=True)
    retained = ROOT / "research/mt5_retained"
    for file in [*retained.glob("*.mqh"), HERE / "SmallCash.mq5", ROOT / "research/mt5_joint/LunaNotifications.mqh"]:
        shutil.copyfile(file, dest / file.name)
    core = contents(retained / "RetainedAtlas.mq5")
    first = core.index("   double lots=PayoutGuard")
    last = core.index("   if(!RETAINED_PRE_ENTRY", first)
    core = core[:first] + """   double lots=.01;\n   if(SmallBracket){\n      double gap=SmallGap();\n      if(gap<=q.ask-q.bid) return;\n      sl=NormalizeDouble(px-direction*gap,_Digits);\n      tp=NormalizeDouble(px+direction*2.0*gap,_Digits);\n   }\n""" + core[last:]
    core = core.replace("PositionsTotal()>=3 || !EligibleRisk(minute)", "!EligibleRisk(minute)")
    (dest / "SmallCashCore.mqh").write_text(core, encoding="utf-8")
    log = dest / "build.log"
    subprocess.run([str(terminal / "metaeditor64.exe"), "/portable", "/compile:" + str(dest / "SmallCash.mq5"), "/log:" + str(log)], timeout=90)
    assert "0 errors, 0 warnings" in contents(log)


def run(terminal, year, book, cap, trail, guard=False):
    prefix = "CashTickFloor" if book.endswith("Bracket") or book=="LunaTape" else "CashTrain"
    if guard:
        prefix = "CashGuardFive"
    name = f"{prefix}{year}_{book}_{cap}_{int(trail)}"
    report = RESULTS / (name + ".htm")
    end = "2026.11.01" if year == 2026 else "2026.01.01"
    if not report.exists():
        original = book == "LunaEX5"
        expert = "Luna.ex5" if original else r"SmallCash\SmallCash.ex5"
        if original:
            preset = contents(ROOT / "research/results/luna_payout_candidate/LunaPayoutL2.set")
            preset = re.sub(r"(?m)^MaximumTrades=.*$", f"MaximumTrades={cap}", preset)
            preset = re.sub(r"(?m)^ThirdLevelTrade=.*$", "ThirdLevelTrade=1.0", preset)
        else:
            path = "SecondAdaptive" if book.startswith("P2") else "MixedAdaptive"
            preset = "\n".join([f"Book={2 if book=='LunaTape' else 1}",f"OpenCap={cap}",f"FiveDollarGuard={str(guard).lower()}",f"SmallBracket={str(book.endswith('Bracket')).lower()}",f"TrailProfit={str(trail).lower()}","Mask=5",f"StructureFile=Path{path}{year}.csv","IncludeNewSetups=true",f"StructureStandalone={str(book.startswith('P2')).lower()}",f"RecordID={name}"])
        (terminal / f"MQL5/Profiles/Tester/{name}.set").write_text(preset,encoding="utf-16")
        profile = contents(terminal / "arch48_default.ini")
        for key,value in dict(Expert=expert,ExpertParameters=name+".set",Deposit="100",Report=name,FromDate=f"{year}.01.01",ToDate=end).items():
            profile, count = re.subn(rf"(?m)^{key}=[^\r\n]*",lambda m:f"{key}={value}",profile)
            assert count==1
        assert "Model=4" in profile and "AllowLiveTrading=0" in profile and "ShutdownTerminal=1" in profile
        cfg = terminal / (name+".ini")
        cfg.write_text(profile,encoding="utf-16")
        subprocess.run([str(terminal/"terminal64.exe"),"/portable","/config:"+str(cfg)], timeout=5400)
        shutil.copyfile(terminal/(name+".htm"),report)
    metrics,deals = read_report(report)
    if f"{year}.01.01 - {end}" not in metrics["Period"] or "real ticks" not in metrics["History Quality"]:
        raise ValueError(f"Unexpected history or dates in {report}")
    if year == 2026 and int(metrics["Ticks"].replace(" ", "")) != 80_478_503:
        raise ValueError(f"Unexpected quote count in {report}")
    opened = high = 0
    for d in deals:
        opened += 1 if d["action"]=="in" else -1
        high=max(opened,high)
    entries=[d for d in deals if d["action"]=="in"]
    summary=dict(metrics=metrics,peak_open=high,max_lots=max((d["volume"] for d in entries),default=0),end_open=opened)
    if opened or high > cap or any(abs(d["volume"]-.01)>1e-7 for d in entries):
        raise ValueError(f"Open positions, size or cap mismatch in {report}")
    (RESULTS/(name+".json")).write_text(json.dumps(summary,indent=2))
    print(name,metrics["Total Net Profit"],metrics["Profit Factor"],metrics["Equity Drawdown Relative"],high,flush=True)
    return summary


if __name__=="__main__":
    lane=argparse.ArgumentParser()
    lane.add_argument("lane",choices=["luna","portfolio","bracket","tape"])
    mode=lane.parse_args().lane
    t=BASE/("JointPhase" if mode=="luna" else "RetainedPhase")
    RESULTS.mkdir(parents=True,exist_ok=True)
    build(t)
    for year in (2026,2025):
        if mode=="luna":
            for cap in (1,2,3):
                run(t,year,"LunaEX5",cap,False)
            for trail in (False,True):
                run(t,year,"LunaTape",1,trail)
        elif mode=="tape":
            for trail in (False,True):
                run(t,year,"LunaTape",1,trail)
        else:
            for book in (("MixedBracket","P2Bracket") if mode=="bracket" else ("Mixed","P2")):
                for trail in (False,True):
                    # If the upper cap never bound and peak was one, a lower cap cannot change those trades
                    # unless the strategy attempted a second trade that was rejected under the other guards.
                    result=run(t,year,book,3,trail)
                    if result["peak_open"]>1:
                        for cap in (1,2):
                            run(t,year,book,cap,trail)



