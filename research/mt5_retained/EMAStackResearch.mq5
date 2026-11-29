#property strict
#property description "Window-free EMA Stack XAUUSD research. Local MT5 Strategy Tester only."

#define OnInit RetainedInit
#define OnTick RetainedTick
#define OnTester RetainedExport
#include "RetainedAtlas.mq5"
#undef OnInit
#undef OnTick
#undef OnTester
#include "ResearchGoldRisk.mqh"

input double StopATR=1.0;

const int warmup_bars=1200;
const int strategy_magic=3001;
datetime checked_bar=0;
int missing_bars=0, raw_signals=0, spread_vetoes=0, news_vetoes=0;
int risk_vetoes=0, order_rejects=0, minimum_lot_fills=0, standard_lot_fills=0;

int OnInit()
{
   if(!MQLInfoInteger(MQL_TESTER) || StringFind(_Symbol,"XAUUSDm")!=0 || _Period!=PERIOD_M15
      || (StopATR!=1.0 && StopATR!=1.5 && StopATR!=2.0)
      || MathAbs(SymbolInfoDouble(_Symbol,SYMBOL_TRADE_CONTRACT_SIZE)-100.0)>1e-8
      || MathAbs(SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN)-.01)>1e-8
      || MathAbs(SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP)-.01)>1e-8)
      return INIT_FAILED;
   if(RetainedInit()!=INIT_SUCCEEDED) return INIT_FAILED;
   orders.SetExpertMagicNumber(strategy_magic);
   return INIT_SUCCEEDED;
}

void OnTick()
{
   const datetime bar=iTime(_Symbol,PERIOD_M15,0);
   if(bar==0 || checked_bar==bar) return;
   checked_bar=bar;
   if(PositionsTotal()>0) return;

   MqlRates candles[];
   if(CopyRates(_Symbol,PERIOD_M15,bar-1,warmup_bars,candles)!=warmup_bars
      || candles[warmup_bars-1].time!=bar-900)
   {
      missing_bars++;
      return;
   }
   double closes[];
   ArrayResize(closes,warmup_bars);
   for(int i=0;i<warmup_bars;i++) closes[i]=candles[i].close;
   const double fast=RetainedEMA(closes,warmup_bars,20);
   const double mid=RetainedEMA(closes,warmup_bars,50);
   const double slow=RetainedEMA(closes,warmup_bars,200);
   const double close=closes[warmup_bars-1];
   const int side=(fast>mid && mid>slow && close>fast) ? 1 :
                  ((fast<mid && mid<slow && close<fast) ? -1 : 0);
   if(side==0) return;
   raw_signals++;

   if(Blackout(TimeCurrent()))
   {
      news_vetoes++;
      return;
   }
   MqlTick tick;
   if(!SymbolInfoTick(_Symbol,tick) || tick.bid<=0. || tick.ask<tick.bid || tick.ask-tick.bid>.35000001)
   {
      spread_vetoes++;
      return;
   }
   const double atr=RetainedClosedATR(candles,warmup_bars);
   if(!MathIsValidNumber(atr) || atr<=0.)
   {
      missing_bars++;
      return;
   }

   const double price=side>0 ? tick.ask : tick.bid;
   const double distance=StopATR*atr;
   const double stop=NormalizeDouble(price-side*distance,_Digits);
   const double target=NormalizeDouble(price+side*1.5*distance,_Digits);
   const ENUM_ORDER_TYPE order_type=side>0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   const double lots=CappedResearchGoldLots(order_type,price,stop);
   if(lots==0.)
   {
      risk_vetoes++;
      return;
   }

   const bool sent=side>0 ? orders.Buy(lots,_Symbol,0.,stop,target,"EMAStackResearch") :
                            orders.Sell(lots,_Symbol,0.,stop,target,"EMAStackResearch");
   if(!sent || orders.ResultRetcode()!=TRADE_RETCODE_DONE)
   {
      order_rejects++;
      return;
   }
   if(lots==.01) minimum_lot_fills++;
   else standard_lot_fills++;
}

double OnTester()
{
   if(RecordID!="")
   {
      int f=FileOpen(RecordID+"_screen.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
      if(f!=INVALID_HANDLE)
      {
         FileWrite(f,"stop_atr","missing_bars","raw_signals","spread_vetoes","news_vetoes",
                   "risk_vetoes","order_rejects","fills_001","fills_002");
         FileWrite(f,StopATR,missing_bars,raw_signals,spread_vetoes,news_vetoes,
                   risk_vetoes,order_rejects,minimum_lot_fills,standard_lot_fills);
         FileClose(f);
      }
   }
   return RetainedExport();
}
