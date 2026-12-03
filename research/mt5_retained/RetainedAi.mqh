// Local tester only. The pinned demo and standard baseline do not include this file.
input string AIModelFile=""; // Empty means export with the original fixed priority.

#define AI_FEATURES 5
int ai_ledger=INVALID_HANDLE;
int ai_atr_display=INVALID_HANDLE;
long ai_valid_from_ms=0;
double ai_intercept=0., ai_win_r=0., ai_loss_r=0., ai_min_r=0.;
double ai_weight[AI_FEATURES];

bool RetainedAiLoadModel()
{
   if(AIModelFile=="") return true;
   int file=FileOpen(AIModelFile,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
   if(file==INVALID_HANDLE) return false;
   string version=FileReadString(file);
   ai_valid_from_ms=(long)FileReadNumber(file);
   ai_win_r=FileReadNumber(file);
   ai_loss_r=FileReadNumber(file);
   ai_min_r=FileReadNumber(file);
   ai_intercept=FileReadNumber(file);
   for(int i=0;i<AI_FEATURES;i++) ai_weight[i]=FileReadNumber(file);
   string end=FileReadString(file);
   bool complete=FileIsEnding(file);
   FileClose(file);
   if(version!="retained_ai_v1" || end!="end" || !complete || ai_valid_from_ms<=0 ||
      !MathIsValidNumber(ai_win_r) || ai_win_r<=0. ||
      !MathIsValidNumber(ai_loss_r) || ai_loss_r>0. ||
      !MathIsValidNumber(ai_min_r) || ai_min_r<0. || !MathIsValidNumber(ai_intercept)) return false;
   for(int i=0;i<AI_FEATURES;i++) if(!MathIsValidNumber(ai_weight[i])) return false;
   return true;
}

bool RetainedAiSetup(const string record_id)
{
   if(record_id=="" || !RetainedAiLoadModel())
   {
      Print("AI_RESEARCH_INVALID_RECORD_OR_MODEL ",AIModelFile);
      return false;
   }
   ai_ledger=FileOpen(record_id+"_candidates.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
   if(ai_ledger==INVALID_HANDLE) return false;
   FileWrite(ai_ledger,"decision_ms","magic","direction","spread_atr","atr_fraction",
             "signed_body_atr","signed_trend_atr","features_valid","baseline_selected",
             "policy_selected","score_present","expected_r");
   if(MQLInfoInteger(MQL_VISUAL_MODE))
   {
      bool already_visible=false;
      const int panes=(int)ChartGetInteger(0,CHART_WINDOWS_TOTAL);
      for(int pane=0;pane<panes;pane++)
         for(int index=0;index<ChartIndicatorsTotal(0,pane);index++)
            if(ChartIndicatorName(0,pane,index)=="ATR(14)") already_visible=true;
      if(!already_visible)
      {
         ai_atr_display=iATR(_Symbol,PERIOD_M15,14);
         if(ai_atr_display!=INVALID_HANDLE) ChartIndicatorAdd(0,panes,ai_atr_display);
      }
   }
   return true;
}

void RetainedAiClose()
{
   if(ai_ledger!=INVALID_HANDLE) FileClose(ai_ledger);
   if(ai_atr_display!=INVALID_HANDLE) IndicatorRelease(ai_atr_display);
}

void RetainedAiShowDecision(const MqlTick &quote,const int magic,const int direction,
                            const bool picked,const bool scored,const double expected)
{
   if(!MQLInfoInteger(MQL_VISUAL_MODE)) return;
   string name="AI decision "+IntegerToString(magic)+" "+IntegerToString(quote.time_msc);
   string action=(picked ? "Selected by policy" : "Skipped by policy");
   string context=(scored ? "Expected net R: "+DoubleToString(expected,3) : "Score unavailable / fixed control");
   if(ObjectCreate(0,name,OBJ_ARROW,0,quote.time,direction>0 ? quote.ask : quote.bid))
   {
      ObjectSetInteger(0,name,OBJPROP_ARROWCODE,picked ? (direction>0 ? 233 : 234) : 159);
      ObjectSetInteger(0,name,OBJPROP_COLOR,picked ? clrDodgerBlue : clrSilver);
      ObjectSetString(0,name,OBJPROP_TOOLTIP,action+"\n"+context);
   }
   Comment(action,"\n",(magic==7324 ? "London Momentum Tight" : "Asian Range Filtered"),"\n",context);
}

bool RetainedAiMarket(const datetime scan,const MqlTick &quote,double &spread_atr,
                      double &atr_fraction,double &body_atr,double &trend_atr)
{
   double atr=RetainedATR(scan);
   if(!MathIsValidNumber(atr) || atr<=0.) return false;
   const datetime block=RetainedBlock(scan);
   MqlRates bars[5];
   if(CopyRates(_Symbol,PERIOD_M15,block-1,5,bars)!=5 || bars[4].time!=block-900) return false;
   for(int i=1;i<5;i++) if(bars[i].time-bars[i-1].time!=900) return false;
   const double mid=(quote.bid+quote.ask)*.5;
   if(mid<=0. || quote.ask<quote.bid) return false;
   spread_atr=(quote.ask-quote.bid)/atr;
   atr_fraction=atr/mid;
   body_atr=(bars[4].close-bars[4].open)/atr;
   trend_atr=(bars[4].close-bars[0].close)/atr;
   return MathIsValidNumber(spread_atr) && MathIsValidNumber(atr_fraction) &&
          MathIsValidNumber(body_atr) && MathIsValidNumber(trend_atr);
}

int RetainedAiSelect(const int &magics[],const int &directions[],const datetime scan,
                     const MqlTick &quote)
{
   int baseline=-1;
   for(int i=0;i<ArraySize(directions);i++)
      if(directions[i]!=0) { baseline=i; break; }
   if(baseline<0) return -1;

   double spread=0., atr_fraction=0., body=0., trend=0.;
   const bool valid=RetainedAiMarket(scan,quote,spread,atr_fraction,body,trend);
   const bool scoring=(AIModelFile!="" && valid && quote.time_msc>=ai_valid_from_ms);
   double expected_r[3]={};
   int selected=(AIModelFile=="" ? baseline : -1);
   double best=ai_min_r;
   if(scoring)
   {
      for(int i=0;i<ArraySize(directions);i++)
      {
         if(directions[i]==0) continue;
         double logit=ai_intercept+ai_weight[0]*(magics[i]==7324 ? 1. : 0.)+
                      ai_weight[1]*spread+ai_weight[2]*atr_fraction+
                      ai_weight[3]*body*directions[i]+ai_weight[4]*trend*directions[i];
         double p=1./(1.+MathExp(-MathMax(-60.,MathMin(60.,logit))));
         expected_r[i]=p*ai_win_r+(1.-p)*ai_loss_r;
         if(expected_r[i]>best) { best=expected_r[i]; selected=i; }
      }
   }
   for(int i=0;i<ArraySize(directions);i++)
   {
      int direction=directions[i];
      if(direction==0) continue;
      FileWrite(ai_ledger,quote.time_msc,magics[i],direction,spread,atr_fraction,body*direction,
                trend*direction,(int)valid,(int)(i==baseline),(int)(i==selected),(int)scoring,expected_r[i]);
      RetainedAiShowDecision(quote,magics[i],direction,i==selected,scoring,expected_r[i]);
   }
   return selected;
}
