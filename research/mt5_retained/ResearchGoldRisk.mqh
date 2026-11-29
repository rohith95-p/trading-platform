#ifndef RESEARCH_GOLD_RISK_MQH
#define RESEARCH_GOLD_RISK_MQH

double CappedResearchGoldLots(const ENUM_ORDER_TYPE order_type,const double price,const double stop,
                             const double max_lots=.02)
{
   const double risk_ceiling=35.0, cost_reserve=5.0;
   double loss=0.;
   if(!OrderCalcProfit(order_type,_Symbol,.01,price,stop,loss) || loss>=0.
      || !MathIsValidNumber(loss) || -loss+cost_reserve>risk_ceiling)
      return 0.;
   if(max_lots>=.03 && -3.*loss+cost_reserve<=risk_ceiling) return .03;
   if(max_lots>=.02 && -2.*loss+cost_reserve<=risk_ceiling) return .02;
   return .01;
}

#endif
