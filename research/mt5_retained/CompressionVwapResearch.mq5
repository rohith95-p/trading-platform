#property strict
#property description "Native XAUUSD compression/VWAP research and Atlas evaluation monitor. Strategy Tester only."

#define OnInit RetainedInit
#define OnTick RetainedTick
#define OnTester RetainedExport
#include "RetainedAtlas.mq5"
#undef OnInit
#undef OnTick
#undef OnTester
#include "ResearchGoldRisk.mqh"

input string SignalFile="";
input bool EnforceAtlas=false;
input bool StructureExits=false;
input double StructureStopATR=2.0;

struct CompressionSignal
{
   datetime time;
   int side, exit_mask;
   double atr, high, low, close;
};

CompressionSignal signals[];
int cursor=0, bad_bar=0, spread_veto=0, news_veto=0, risk_veto=0, headroom_veto=0;
int missed_bars=0, order_reject=0, fills_001=0, fills_002=0;
int structure_closes=0, time_closes=0, rule_closes=0, pending_exit=0;
datetime evaluated_bar=0, last_close_attempt=0, last_entry=0;
int utc_day=-1;
double equity_peak=5000., daily_anchor=5000., max_drawdown_pct=0.;
string evaluation_state="control";
datetime evaluation_end=0;
double evaluation_end_equity=0.;

bool LoadSignals()
{
   int f=FileOpen(SignalFile,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,',');
   if(f==INVALID_HANDLE) return false;
   if(FileReadString(f)!="entry_time" || FileReadString(f)!="direction" || FileReadString(f)!="atr"
      || FileReadString(f)!="trigger_high" || FileReadString(f)!="trigger_low" || FileReadString(f)!="trigger_close"
      || (StructureExits && FileReadString(f)!="exit_mask"))
   {
      FileClose(f);
      return false;
   }
   datetime previous=0;
   while(!FileIsEnding(f))
   {
      CompressionSignal signal;
      signal.time=(datetime)FileReadNumber(f);
      signal.side=(int)FileReadNumber(f);
      signal.atr=FileReadNumber(f);
      signal.high=FileReadNumber(f);
      signal.low=FileReadNumber(f);
      signal.close=FileReadNumber(f);
      signal.exit_mask=StructureExits ? (int)FileReadNumber(f) : 0;
      if(signal.time<=previous || signal.time%900!=0 || MathAbs(signal.side)>1
         || (!StructureExits && signal.side==0) || signal.exit_mask<0 || signal.exit_mask>3
         || !MathIsValidNumber(signal.atr) || signal.atr<=0.
         || !(signal.low>0. && signal.high>=signal.close && signal.close>=signal.low))
      {
         FileClose(f);
         return false;
      }
      int index=ArraySize(signals);
      ArrayResize(signals,index+1,128);
      signals[index]=signal;
      previous=signal.time;
   }
   FileClose(f);
   return ArraySize(signals)>0;
}

int OnInit()
{
   if(!MQLInfoInteger(MQL_TESTER) || StringFind(_Symbol,"XAUUSDm")!=0 || _Period!=PERIOD_M15
      || AccountInfoDouble(ACCOUNT_BALANCE)!=5000. || AccountInfoInteger(ACCOUNT_LEVERAGE)!=100
      || (StructureExits && StructureStopATR!=1.5 && StructureStopATR!=2.0)
      || MathAbs(SymbolInfoDouble(_Symbol,SYMBOL_TRADE_CONTRACT_SIZE)-100.0)>1e-8
      || MathAbs(SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN)-.01)>1e-8
      || MathAbs(SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP)-.01)>1e-8
      || !LoadSignals())
      return INIT_FAILED;
   if(RetainedInit()!=INIT_SUCCEEDED) return INIT_FAILED;
   evaluation_state=EnforceAtlas ? "active" : "control";
   orders.SetExpertMagicNumber(3060);
   return INIT_SUCCEEDED;
}

void EndEvaluation(const string state,const datetime now,const double equity)
{
   evaluation_state=state;
   evaluation_end=now;
   evaluation_end_equity=equity;
}

void MonitorAtlas(const datetime now,const bool exposed)
{
   if(evaluation_state!="active") return;
   const double equity=AccountInfoDouble(ACCOUNT_EQUITY);
   const double balance=AccountInfoDouble(ACCOUNT_BALANCE);
   if(last_entry==0)
   {
      MqlDateTime start;
      TimeToStruct(now,start);
      start.mon=1; start.day=1; start.hour=0; start.min=0; start.sec=0;
      last_entry=StructToTime(start);
   }
   int day=(int)(now/86400);
   if(day!=utc_day)
   {
      if(exposed)
      {
         EndEvaluation("midnight_equity_unverified",now,equity);
         return;
      }
      daily_anchor=balance;
      utc_day=day;
   }
   equity_peak=MathMax(equity_peak,equity);
   max_drawdown_pct=MathMax(max_drawdown_pct,100.*(equity_peak-equity)/equity_peak);
   if(equity<daily_anchor*.95)
      EndEvaluation("daily_breach",now,equity);
   else if(equity<equity_peak*.90)
      EndEvaluation("trailing_breach",now,equity);
   else if(now-last_entry>=30*86400)
      EndEvaluation("inactivity_breach",now,equity);
   else if(!exposed && balance>=5150.)
      EndEvaluation("passed",now,equity);
}

bool FitsAtlasHeadroom(const ENUM_ORDER_TYPE type,const double size,const double price,const double stop)
{
   double loss=0.;
   if(!OrderCalcProfit(type,_Symbol,size,price,stop,loss) || loss>=0. || !MathIsValidNumber(loss))
      return false;
   const double worst=AccountInfoDouble(ACCOUNT_EQUITY)+loss-5.;
   return worst >= MathMax(daily_anchor*.95,equity_peak*.90)+20.;
}

bool CloseExposure(const datetime now)
{
   const datetime minute=now-now%60;
   if(minute==last_close_attempt || !PositionSelect(_Symbol)) return false;
   last_close_attempt=minute;
   const ulong ticket=(ulong)PositionGetInteger(POSITION_TICKET);
   if(!orders.PositionClose(ticket) || orders.ResultRetcode()!=TRADE_RETCODE_DONE)
   {
      Print("COMP_VWAP_EXIT_REJECT ",orders.ResultRetcode());
      return false;
   }
   return true;
}

bool NextSignal(const datetime bar,CompressionSignal &next)
{
   if(bar==0 || bar==evaluated_bar) return false;
   evaluated_bar=bar;
   while(cursor<ArraySize(signals) && signals[cursor].time<bar)
   {
      missed_bars++;
      cursor++;
   }
   if(cursor>=ArraySize(signals) || signals[cursor].time!=bar) return false;
   next=signals[cursor++];
   MqlRates trigger[];
   if(CopyRates(_Symbol,PERIOD_M15,bar-1,1,trigger)!=1 || trigger[0].time!=bar-900
      || MathAbs(trigger[0].close-next.close)>_Point*.51)
   {
      bad_bar++;
      return false;
   }
   return true;
}

void OpenSignal(const datetime now,const CompressionSignal &next)
{
   if(Blackout(now))
   {
      news_veto++;
      return;
   }
   MqlTick quote;
   if(!SymbolInfoTick(_Symbol,quote) || quote.bid<=0. || quote.ask<quote.bid || quote.ask-quote.bid>.35000001)
   {
      spread_veto++;
      return;
   }
   const bool buy=next.side>0;
   const double price=buy ? quote.ask : quote.bid;
   double stop=StructureExits ? price-next.side*StructureStopATR*next.atr :
               (buy ? MathMin(price-next.atr,next.low-_Point) : MathMax(price+next.atr,next.high+_Point));
   stop=NormalizeDouble(stop,_Digits);
   const double target=StructureExits ? 0. : NormalizeDouble(price+next.side*1.5*MathAbs(price-stop),_Digits);
   const ENUM_ORDER_TYPE order_type=buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   double size=CappedResearchGoldLots(order_type,price,stop);
   if(size==0.)
   {
      risk_veto++;
      return;
   }
   if(EnforceAtlas && !FitsAtlasHeadroom(order_type,size,price,stop))
   {
      if(size>.01 && FitsAtlasHeadroom(order_type,.01,price,stop)) size=.01;
      else
      {
         headroom_veto++;
         return;
      }
   }
   const string label=StructureExits ? "SarStructure" : "CompressionVwap";
   const bool sent=buy ? orders.Buy(size,_Symbol,0.,stop,target,label) :
                         orders.Sell(size,_Symbol,0.,stop,target,label);
   if(!sent || orders.ResultRetcode()!=TRADE_RETCODE_DONE)
   {
      order_reject++;
      return;
   }
   last_entry=now;
   if(size==.01) fills_001++;
   else fills_002++;
}

void OnTick()
{
   const datetime now=TimeCurrent(), bar=RetainedBlock(now);
   const int minute=(int)((now%86400)/60);
   const bool exposed=PositionSelect(_Symbol);
   if(EnforceAtlas) MonitorAtlas(now,exposed);
   const bool rule_halt=EnforceAtlas && evaluation_state!="active";
   if(!StructureExits && exposed)
   {
      evaluated_bar=bar;
      if(minute>=18*60 || minute<7*60 || rule_halt) CloseExposure(now);
      return;
   }
   if(rule_halt && !exposed) return;
   CompressionSignal next;
   const bool has_signal=NextSignal(bar,next);
   if(exposed)
   {
      const int exit_bit=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY ? 1 : 2;
      if(pending_exit==0)
      {
         if(rule_halt) pending_exit=3;
         else if(minute>=20*60+45 || now-PositionGetInteger(POSITION_TIME)>=8*3600) pending_exit=2;
         else if(has_signal && (next.exit_mask&exit_bit)!=0) pending_exit=1;
      }
      if(pending_exit && CloseExposure(now))
      {
         if(pending_exit==1) structure_closes++;
         else if(pending_exit==2) time_closes++;
         else rule_closes++;
         pending_exit=0;
      }
      return;
   }
   pending_exit=0;
   if(!has_signal || next.side==0) return;
   const int bar_minute=(int)((bar%86400)/60);
   if(StructureExits ? bar_minute>20*60+30 : (minute<7*60 || minute>=17*60))
   {
      bad_bar++;
      return;
   }
   OpenSignal(now,next);
}

double OnTester()
{
   if(EnforceAtlas) MonitorAtlas(TimeCurrent(),PositionsTotal()>0);
   if(RecordID!="")
   {
      int f=FileOpen(RecordID+"_screen.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
      if(f!=INVALID_HANDLE)
      {
         FileWrite(f,"atlas_at_entry","state","state_time","state_equity","atlas_max_dd_pct",
                   "scheduled_signals","trigger_mismatch","skipped_bars","spread_vetoes","news_vetoes",
                   "risk_vetoes","headroom_vetoes","order_rejects","fills_001","fills_002",
                   "structure_mode","structure_closes","time_closes","rule_closes","structure_stop_atr");
         FileWrite(f,(int)EnforceAtlas,evaluation_state,(long)evaluation_end,evaluation_end_equity,max_drawdown_pct,
                   ArraySize(signals),bad_bar,missed_bars,spread_veto,news_veto,risk_veto,headroom_veto,
                   order_reject,fills_001,fills_002,(int)StructureExits,structure_closes,time_closes,rule_closes,StructureStopATR);
         FileClose(f);
      }
   }
   return RetainedExport();
}
