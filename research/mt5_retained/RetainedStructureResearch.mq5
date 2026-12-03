#define RETAINED_STRUCTURE_RESEARCH
#include "RetainedAtlas.mq5"

void OnDeinit(const int reason)
{
   if(structure_log!=INVALID_HANDLE) FileClose(structure_log);
}
