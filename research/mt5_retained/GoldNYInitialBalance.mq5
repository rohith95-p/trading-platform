#property strict
#property description "Locally defined New York opening range hypothesis for XAUUSD. MT5 tester only."

#define OnInit RetainedInit
#define OnTick RetainedTick
#include "RetainedAtlas.mq5"
#undef OnInit
#undef OnTick

const int opening_magic=7391;
int atr_handle=INVALID_HANDLE;
int entered_day=-1;
datetime last_bar=0;

datetime NthSunday(const int year,const int month,const int nth,const int utc_hour)
{
   MqlDateTime date={};
   date.year=year; date.mon=month; date.day=1; date.hour=utc_hour;
   datetime first=StructToTime(date);
   TimeToStruct(first,date);
   return first+(((7-date.day_of_week)%7)+(nth-1)*7)*86400;
}

int NewYorkOffset(const datetime now)
{
   MqlDateTime date;
   TimeToStruct(now,date);
   return now>=NthSunday(date.year,3,2,7) && now<NthSunday(date.year,11,1,6) ? 4*3600 : 5*3600;
}

bool ReadOpeningRange(const datetime start,double &high,double &low)
{
   MqlRates range[];
   if(CopyRates(_Symbol,PERIOD_M15,start,start+3599,range)!=4) return false;
   high=range[0].high;
   low=range[0].low;
   for(int i=0;i<4;i++)
   {
      if(range[i].time!=start+i*900) return false;
      high=MathMax(high,range[i].high);
      low=MathMin(low,range[i].low);
   }
   return high>low;
}

int OnInit()
{
   if(RetainedInit()!=INIT_SUCCEEDED || StringFind(_Symbol,"XAUUSD")!=0) return INIT_FAILED;
   atr_handle=iATR(_Symbol,PERIOD_M15,14);
   return atr_handle==INVALID_HANDLE ? INIT_FAILED : INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   if(atr_handle!=INVALID_HANDLE) IndicatorRelease(atr_handle);
}

void OnTick()
{
   datetime now=TimeCurrent();
   int offset=NewYorkOffset(now);
   datetime local=now-offset;
   int day=(int)(local/86400);
   int minute=(int)(local%86400)/60;
   if(PositionsTotal()>0)
   {
      double floating=AccountInfoDouble(ACCOUNT_PROFIT);
      if(minute>=15*60+30 || (PayoutGuard && floating<=-60.))
      {
         if(!orders.PositionClose(_Symbol) || orders.ResultRetcode()!=TRADE_RETCODE_DONE)
            Print("OPENING_RANGE_CLOSE_REJECT ",orders.ResultRetcode());
      }
      return;
   }
   if(minute<10*60+45 || minute>12*60 || entered_day==day) return;
   datetime bar=iTime(_Symbol,PERIOD_M15,0);
   if(bar==0 || bar==last_bar || now-bar>=15*60) return;
   // This experiment checks only the first observed tick of an eligible bar.
   last_bar=bar;
   if(FundedProtector && Blackout(now)) return;
   MqlRates previous[];
   double atr[];
   if(CopyRates(_Symbol,PERIOD_M15,1,1,previous)!=1 || previous[0].time!=bar-900
      || CopyBuffer(atr_handle,0,1,1,atr)!=1 || !MathIsValidNumber(atr[0]) || atr[0]<=0.)
      return;
   double high=0.,low=0.;
   datetime open=(datetime)((long)day*86400+offset+9*3600+30*60);
   if(!ReadOpeningRange(open,high,low)) return;
   int side=previous[0].close>high+.1*atr[0] ? 1 : (previous[0].close<low-.1*atr[0] ? -1 : 0);
   if(side==0) return;
   MqlTick quote;
   if(!SymbolInfoTick(_Symbol,quote) || quote.bid<=0 || quote.ask<quote.bid
      || (quote.ask-quote.bid)/_Point>350.00001) return;
   double lots=PayoutGuard ? .01 : .02;
   double price=side==1 ? quote.ask : quote.bid;
   double sl=NormalizeDouble(price-side*atr[0],_Digits);
   double tp=NormalizeDouble(price+side*1.5*atr[0],_Digits);
   double risk=0.;
   ENUM_ORDER_TYPE order_type=side==1 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   if(!OrderCalcProfit(order_type,_Symbol,lots,price,sl,risk) || MathAbs(risk)+5.>35.) return;
   entered_day=day;
   orders.SetExpertMagicNumber(opening_magic);
   bool ok=side==1 ? orders.Buy(lots,_Symbol,0.,sl,tp,"NYInitialBalance") :
                     orders.Sell(lots,_Symbol,0.,sl,tp,"NYInitialBalance");
   if(!ok || orders.ResultRetcode()!=TRADE_RETCODE_DONE)
      Print("OPENING_RANGE_ENTRY_REJECT ",orders.ResultRetcode());
}
