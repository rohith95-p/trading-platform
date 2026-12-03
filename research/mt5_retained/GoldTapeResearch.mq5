#property strict
#property description "Two frozen XAUUSD price-response hypotheses. Local MT5 Strategy Tester only."

#define OnInit RetainedInit
#define OnTick RetainedTick
#define OnTester RetainedExport
#include "RetainedAtlas.mq5"
#undef OnInit
#undef OnTick
#undef OnTester
#include "ResearchGoldRisk.mqh"

input int Setup=1; // 1: New York reversal. 2: impulse retest. 3: swing sweep. 4: filtered sweep.
const int warmup=1200;
datetime checked_bar=0, close_minute=0;
int missing_bars=0, raw_signals=0, spread_vetoes=0, news_vetoes=0;
int risk_vetoes=0, order_rejects=0, fills_001=0, fills_002=0;

datetime NthSunday(const int year,const int month,const int nth,const int utc_hour)
{
   MqlDateTime first={};
   first.year=year; first.mon=month; first.day=1; first.hour=utc_hour;
   const datetime day=StructToTime(first);
   TimeToStruct(day,first);
   return day+(((7-first.day_of_week)%7)+(nth-1)*7)*86400;
}

int MinutesNewYork(const datetime utc)
{
   MqlDateTime date;
   TimeToStruct(utc,date);
   const bool daylight=utc>=NthSunday(date.year,3,2,7) && utc<NthSunday(date.year,11,1,6);
   TimeToStruct(utc-(daylight ? 4*3600 : 5*3600),date);
   return date.hour*60+date.min;
}

int OnInit()
{
   if(!MQLInfoInteger(MQL_TESTER) || StringFind(_Symbol,"XAUUSDm")!=0 || _Period!=PERIOD_M15
      || Setup<1 || Setup>4
      || MathAbs(SymbolInfoDouble(_Symbol,SYMBOL_TRADE_CONTRACT_SIZE)-100.0)>1e-8
      || MathAbs(SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN)-.01)>1e-8
      || MathAbs(SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP)-.01)>1e-8)
      return INIT_FAILED;
   if(RetainedInit()!=INIT_SUCCEEDED) return INIT_FAILED;
   orders.SetExpertMagicNumber(3050+Setup);
   return INIT_SUCCEEDED;
}

int OpeningReversal(const MqlRates &bars[],const datetime bar,double &atr)
{
   const int last=warmup-1;
   const datetime midnight=RetainedDay(bar);
   const int anchor=last-(int)((bars[last].time-midnight)/900);
   for(int i=anchor;i<=last;i++)
   {
      if(bars[i].time!=midnight+(i-anchor)*900)
      {
         missing_bars++;
         return 0;
      }
   }
   atr=RetainedClosedATR(bars,warmup-1);
   if(atr<=0.) return 0;
   const double displacement=bars[last].open-bars[anchor].open;
   const double confirmation=bars[last].close-bars[last].open;
   if(displacement>=2.*atr && confirmation<=-.5*atr) return -1;
   if(displacement<=-2.*atr && confirmation>=.5*atr) return 1;
   return 0;
}

int ImpulseContinuation(const MqlRates &bars[],double &atr)
{
   const MqlRates impulse=bars[warmup-2], retest=bars[warmup-1];
   if(impulse.time!=retest.time-900)
   {
      missing_bars++;
      return 0;
   }
   atr=RetainedClosedATR(bars,warmup-2);
   if(atr<=0.) return 0;
   const double body=impulse.close-impulse.open;
   const double midpoint=(impulse.close+impulse.open)/2.;
   if(body>=2.*atr && retest.low<=midpoint && retest.close>midpoint && retest.close<impulse.close)
      return 1;
   if(body<=-2.*atr && retest.high>=midpoint && retest.close<midpoint && retest.close>impulse.close)
      return -1;
   return 0;
}

int ConfirmedSwingSweep(const MqlRates &bars[])
{
   double low=0., high=0.;
   for(int i=warmup-7;i>=5 && (low==0. || high==0.);i--)
   {
      bool bottom=low==0., top=high==0.;
      for(int offset=-5;offset<=5 && (bottom || top);offset++)
      {
         if(offset==0) continue;
         bottom=bottom && bars[i].low<bars[i+offset].low;
         top=top && bars[i].high>bars[i+offset].high;
      }
      if(bottom) low=bars[i].low;
      if(top) high=bars[i].high;
   }
   const MqlRates trigger=bars[warmup-1];
   const bool buy=low>0. && trigger.low<low && trigger.close>low && trigger.close>trigger.open;
   const bool sell=high>0. && trigger.high>high && trigger.close<high && trigger.close<trigger.open;
   return buy==sell ? 0 : (buy ? 1 : -1);
}

bool SweepFiltersAgree(const MqlRates &bars[],const int side,const double atr)
{
   const MqlRates trigger=bars[warmup-1];
   if(MathAbs(trigger.close-trigger.open)<.25*atr) return false;
   double closes[];
   ArrayResize(closes,warmup);
   for(int i=0;i<warmup;i++) closes[i]=bars[i].close;
   return (RetainedEMA(closes,warmup,50)-RetainedEMA(closes,warmup,200))*side>0.;
}

void OnTick()
{
   const datetime now=TimeCurrent(), bar=RetainedBlock(now);
   if(PositionsTotal()>0)
   {
      checked_bar=bar;
      const datetime minute=now-now%60;
      if(minute!=close_minute && PositionSelect(_Symbol) && now-PositionGetInteger(POSITION_TIME)>=4*3600)
      {
         close_minute=minute;
         const ulong ticket=(ulong)PositionGetInteger(POSITION_TICKET);
         if(!orders.PositionClose(ticket) || orders.ResultRetcode()!=TRADE_RETCODE_DONE)
            Print("GOLD_TAPE_EXIT_REJECT ",orders.ResultRetcode());
      }
      return;
   }
   if(bar==0 || checked_bar==bar) return;
   checked_bar=bar;
   if(Setup==1 && MinutesNewYork(bar)!=9*60+45) return;

   MqlRates bars[];
   if(CopyRates(_Symbol,PERIOD_M15,bar-1,warmup,bars)!=warmup || bars[warmup-1].time!=bar-900)
   {
      missing_bars++;
      return;
   }
   double atr=0.;
   int side=0;
   if(Setup==1) side=OpeningReversal(bars,bar,atr);
   else if(Setup==2) side=ImpulseContinuation(bars,atr);
   else
   {
      side=ConfirmedSwingSweep(bars);
      if(side!=0)
      {
         atr=RetainedClosedATR(bars,warmup);
         if(Setup==4 && !SweepFiltersAgree(bars,side,atr)) side=0;
      }
   }
   if(side==0) return;
   raw_signals++;
   if(Blackout(now))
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
   const double price=side>0 ? tick.ask : tick.bid;
   double stop=price-side*1.5*atr;
   if(Setup>=3)
      stop=side>0 ? bars[warmup-1].low-.1*atr : bars[warmup-1].high+.1*atr;
   stop=NormalizeDouble(stop,_Digits);
   const double risk_distance=Setup>=3 ? MathAbs(price-stop) : 1.5*atr;
   const double target=NormalizeDouble(price+side*1.5*risk_distance,_Digits);
   const ENUM_ORDER_TYPE order_type=side>0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   const double lots=CappedResearchGoldLots(order_type,price,stop);
   if(lots==0.)
   {
      risk_vetoes++;
      return;
   }
   const bool sent=side>0 ? orders.Buy(lots,_Symbol,0.,stop,target,"GoldTapeResearch") :
                            orders.Sell(lots,_Symbol,0.,stop,target,"GoldTapeResearch");
   if(!sent || orders.ResultRetcode()!=TRADE_RETCODE_DONE)
   {
      order_rejects++;
      return;
   }
   if(lots==.01) fills_001++;
   else fills_002++;
}

double OnTester()
{
   if(RecordID!="")
   {
      int f=FileOpen(RecordID+"_screen.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
      if(f!=INVALID_HANDLE)
      {
         FileWrite(f,"setup","stop_atr","missing_bars","raw_signals","spread_vetoes","news_vetoes",
                   "risk_vetoes","order_rejects","fills_001","fills_002");
         FileWrite(f,Setup,1.5,missing_bars,raw_signals,spread_vetoes,news_vetoes,
                   risk_vetoes,order_rejects,fills_001,fills_002);
         FileClose(f);
      }
   }
   return RetainedExport();
}
