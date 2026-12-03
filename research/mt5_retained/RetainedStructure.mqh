// Tester-only vector input. Each row represents one closed M15 candle.
input string StructureFile="";
input bool IncludeNewSetups=false;
input bool StructureStandalone=false;
input double StandaloneStopATR=2.;
input double StandaloneMaxLots=.02;
input bool ResearchFundedSizing=false;
input double ResearchFixedTwoBudget=0.;

struct StructureRow
{
   datetime block;
   int magic, direction, keep, retest, failed_break;
};

StructureRow structure_rows[];
int structure_index=0, structure_log=INVALID_HANDLE;
datetime structure_last_entry_day=0;

bool StructureNewMagic(const long magic) { return magic==7331 || magic==7332; }

bool StructureSetup(const string record_id)
{
   if(record_id=="" || StructureFile=="" ||
      (StructureStandalone && (!IncludeNewSetups || (StandaloneStopATR!=1.5 && StandaloneStopATR!=2.) ||
                               (StandaloneMaxLots!=.02 && StandaloneMaxLots!=.03))))
      return false;
   int file=FileOpen(StructureFile,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
   if(file==INVALID_HANDLE) return false;
   string schema=FileReadString(file);
   if(schema!="utc_block" || FileReadString(file)!="retained_magic" ||
      FileReadString(file)!="retained_direction" || FileReadString(file)!="keep" ||
      FileReadString(file)!="retest" || FileReadString(file)!="failed_break")
   {
      FileClose(file);
      return false;
   }
   while(!FileIsEnding(file))
   {
      StructureRow row;
      row.block=(datetime)FileReadNumber(file);
      row.magic=(int)FileReadNumber(file);
      row.direction=(int)FileReadNumber(file);
      row.keep=(int)FileReadNumber(file);
      row.retest=(int)FileReadNumber(file);
      row.failed_break=(int)FileReadNumber(file);
      const int n=ArraySize(structure_rows);
      if(row.block<=0 || row.block%900!=0 || (n>0 && row.block<=structure_rows[n-1].block) ||
         (row.magic!=0 && row.magic!=7320 && row.magic!=7324) || MathAbs(row.direction)>1 ||
         (row.magic==0)!=(row.direction==0) || (row.keep!=0 && row.keep!=1) ||
         MathAbs(row.retest)>1 || MathAbs(row.failed_break)>1)
      {
         FileClose(file);
         return false;
      }
      if(ArrayResize(structure_rows,n+1,4096)<0) { FileClose(file); return false; }
      structure_rows[n]=row;
   }
   FileClose(file);
   if(ArraySize(structure_rows)==0) return false;
   structure_log=FileOpen(record_id+"_structure.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
   if(structure_log==INVALID_HANDLE) return false;
   FileWrite(structure_log,"time_msc","utc_block","retained_magic","retained_direction","retained_keep",
             "retest","failed_break","chosen_magic","chosen_direction","signal_match");
   return true;
}

bool StructureFind(const datetime block,StructureRow &row)
{
   const int count=ArraySize(structure_rows);
   while(structure_index<count && structure_rows[structure_index].block<block) structure_index++;
   if(structure_index>=count || structure_rows[structure_index].block!=block) return false;
   row=structure_rows[structure_index];
   return true;
}

bool StructurePositionOpen()
{
   for(int i=PositionsTotal()-1;i>=0;i--)
   {
      if(PositionGetTicket(i)>0 && PositionGetString(POSITION_SYMBOL)==_Symbol &&
         StructureNewMagic(PositionGetInteger(POSITION_MAGIC))) return true;
   }
   return false;
}

void StructureCloseExpired(const datetime minute,CTrade &trade)
{
   for(int i=PositionsTotal()-1;i>=0;i--)
   {
      const ulong ticket=PositionGetTicket(i);
      if(ticket==0 || PositionGetString(POSITION_SYMBOL)!=_Symbol ||
         !StructureNewMagic(PositionGetInteger(POSITION_MAGIC))) continue;
      if(minute%86400>=72000 || minute-PositionGetInteger(POSITION_TIME)>=28800)
      {
         trade.SetExpertMagicNumber(PositionGetInteger(POSITION_MAGIC));
         if(!trade.PositionClose(ticket) || trade.ResultRetcode()!=TRADE_RETCODE_DONE)
            Print("STRUCTURE_TIME_EXIT_REJECT ",ticket," ",trade.ResultRetcode());
      }
   }
}

bool StructureSelect(const datetime minute,const MqlTick &quote,int &chosen,int &direction)
{
   const datetime block=RetainedBlock(minute);
   StructureRow flags;
   ZeroMemory(flags);
   const bool found=StructureFind(block,flags);
   const int legacy=chosen, legacy_direction=direction;
   const bool signal_match=legacy==0 || (found && flags.magic==legacy && flags.direction==direction);
   const bool new_signal=IncludeNewSetups && minute==block && (flags.retest!=0 || flags.failed_break!=0);
   if(!signal_match || (legacy!=0 && flags.keep==0) || (IncludeNewSetups && StructurePositionOpen()))
      chosen=direction=0;
   if(chosen==0 && new_signal && PositionsTotal()==0 && structure_last_entry_day!=RetainedDay(minute))
   {
      chosen=(flags.retest!=0 ? 7331 : 7332);
      direction=(flags.retest!=0 ? flags.retest : flags.failed_break);
   }
   if(legacy==0 && !new_signal) return false;
   FileWrite(structure_log,quote.time_msc,(long)block,legacy,legacy_direction,flags.keep,
             flags.retest,flags.failed_break,chosen,direction,(int)signal_match);
   return true;
}
