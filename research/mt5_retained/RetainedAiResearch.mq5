#define RETAINED_AI_RESEARCH
#include "RetainedAtlas.mq5"

void OnDeinit(const int reason)
{
   RetainedAiClose();
}
