input bool SmallBracket=false;
input bool FiveDollarGuard=false;
double cash_equity_peak=100.;
bool cash_halted=false;
double SmallGap(){
   const double tick=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);
   const double oneLot=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_VALUE_LOSS);
   if(tick<=0 || oneLot<=0) return 0.;
   const double budget=MathMin(100.,AccountInfoDouble(ACCOUNT_EQUITY))*.01-.10;
   return MathFloor((budget+.000000001)/(.01*oneLot))*tick;
}
#define RETAINED_STRUCTURE_RESEARCH
#define OnTick PortfolioTick
#define RETAINED_PRE_ENTRY(lots,price) SmallAllowed(direction,px,sl)
#include "SmallCashCore.mqh"
#undef OnTick
#include "LunaNotifications.mqh"

input int OpenCap=1;
input bool TrailProfit=false;
input int Book=3; // 1 portfolio, 2 archived Luna basket starts, 3 both.
const long luna_magic=92851;
int cursor=0;
bool started=false;
long trail_updates=0;

bool SmallAllowed(int side,double entry,double stop)
{
   if(PositionsTotal()>=OpenCap) return false;
   double equity=AccountInfoDouble(ACCOUNT_EQUITY);
   double pnl=0,margin=0;
   ENUM_ORDER_TYPE type=side>0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   if(!OrderCalcProfit(type,_Symbol,.01,entry,stop,pnl) || pnl>=0) return false;
   double risk=-pnl+.10;
   if(risk>MathMin(100.,equity)*.01+.00001) return false;
   for(int i=0;i<PositionsTotal();i++){
      if(!PositionGetTicket(i)) return false;
      double sl=PositionGetDouble(POSITION_SL);
      if(sl<=0 || !OrderCalcProfit((ENUM_ORDER_TYPE)PositionGetInteger(POSITION_TYPE),_Symbol,
         PositionGetDouble(POSITION_VOLUME),PositionGetDouble(POSITION_PRICE_CURRENT),sl,pnl)) return false;
      risk+=MathMax(0.,-pnl)+.10;
   }
   if(FiveDollarGuard && (cash_halted || equity-risk<cash_equity_peak-5.)) return false;
   return risk<=equity*.02+.00001 && OrderCalcMargin(type,_Symbol,.01,entry,margin)
      && AccountInfoDouble(ACCOUNT_MARGIN_FREE)>margin+risk;
}

void OnTick(){
   const datetime now=TimeCurrent();
   MqlTick q;
   if(!SymbolInfoTick(_Symbol,q)) return;
   if(FiveDollarGuard){
      double equity=AccountInfoDouble(ACCOUNT_EQUITY);
      cash_equity_peak=MathMax(cash_equity_peak,equity);
      if(equity<=cash_equity_peak-5.) cash_halted=true;
      if(cash_halted){
         for(int i=PositionsTotal()-1;i>=0;i--){ulong ticket=PositionGetTicket(i);if(ticket) orders.PositionClose(ticket);}
         return;
      }
   }
   if(TrailProfit){
      for(int i=PositionsTotal()-1;i>=0;i--){
         ulong ticket=PositionGetTicket(i);
         if(ticket==0) continue;
         bool buy=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY;
         double mark=buy?q.bid:q.ask, entry=PositionGetDouble(POSITION_PRICE_OPEN);
         if((mark-entry)*(buy?1:-1)<1.) continue;
         double next=NormalizeDouble(mark+(buy?-.5:.5),_Digits),old=PositionGetDouble(POSITION_SL);
         if((next-old)*(buy?1:-1)<.10) continue;
         if(orders.PositionModify(ticket,next,PositionGetDouble(POSITION_TP)) && orders.ResultRetcode()==TRADE_RETCODE_DONE) trail_updates++;
      }
   }
   if(Book!=2) PortfolioTick();
   if(Book==1) return;
   if(!started){while(cursor<ArrayRange(luna_event,0) && luna_event[cursor][0]<now) cursor++; started=true;}
   while(cursor<ArrayRange(luna_event,0) && luna_event[cursor][0]<=now){
      long due=luna_event[cursor][0],kind=luna_event[cursor++][1];
      if(kind==0){
         for(int i=PositionsTotal()-1;i>=0;i--){ulong t=PositionGetTicket(i); if(t && PositionGetInteger(POSITION_MAGIC)==luna_magic) orders.PositionClose(t);}
         continue;
      }
      if((kind!=1 && kind!=-1) || now-due>60) continue;
      double entry=kind==1?q.ask:q.bid;
      double distance=SmallGap();
      if(distance<=q.ask-q.bid) continue;
      double sl=NormalizeDouble(entry-kind*distance,_Digits);
      if(!SmallAllowed((int)kind,entry,sl)) continue;
      orders.SetExpertMagicNumber(luna_magic);
      if(kind==1) orders.Buy(.01,_Symbol,0.,sl,0.,"Luna basket start");
      else orders.Sell(.01,_Symbol,0.,sl,0.,"Luna basket start");
   }
}
void OnDeinit(const int reason){if(structure_log!=INVALID_HANDLE) FileClose(structure_log); Print("SmallCash trailing modifications ",trail_updates);}



