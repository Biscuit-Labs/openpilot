#ifndef SAFETY_MODES_HONDA_INSIGHT_GAS_OFFSET_H
#define SAFETY_MODES_HONDA_INSIGHT_GAS_OFFSET_H

#include <stdbool.h>
#include <stdint.h>

// Shared by Panda and pandad. Bit 9 also occurs in MDX TJA profiles, so
// match the full classic Bosch Long word, including the Insight angle row.
#define HONDA_INSIGHT_GAS_OFFSET_FLAG 512U
#define HONDA_INSIGHT_GAS_OFFSET_CAPABILITY "honda-insight-acc-offset/atm-v1:01df-128"

#if defined(ALLOW_DEBUG) || defined(__cplusplus)
static inline bool honda_insight_gas_offset_config(uint16_t param, int experience) {
  const uint16_t torque = HONDA_INSIGHT_GAS_OFFSET_FLAG | 2U;
  const uint16_t marked = HONDA_INSIGHT_GAS_OFFSET_FLAG | 2082U;
  return ((experience == 0) && ((param == torque) || (param == (torque | 0x3000U)))) ||
         ((experience == 32) && ((param == marked) || (param == (marked | 0x3000U))));
}
#endif

#endif  // SAFETY_MODES_HONDA_INSIGHT_GAS_OFFSET_H
