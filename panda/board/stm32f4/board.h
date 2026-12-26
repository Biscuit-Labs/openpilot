// ///////////////////////////////////////////////////////////// //
// Hardware abstraction layer for all different supported boards //
// ///////////////////////////////////////////////////////////// //
#include "board/boards/board_declarations.h"
#include "board/boards/unused_funcs.h"

// ///// Board definition and detection ///// //
#include "board/stm32f4/lladc.h"
#include "board/drivers/harness.h"
#include "board/drivers/fan.h"
#include "board/stm32f4/llfan.h"
#include "board/drivers/clock_source.h"
#include "board/boards/dos.h"

// low byte of bcdDevice: a DOS found through the UNO straps (MR.ONE C3XL clone), never a real comma 3 DOS
#define HW_VARIANT_UNO_STRAPS 0x01U

void detect_board_type(void) {
  set_gpio_output(GPIOC, 14, 1);
  set_gpio_output(GPIOC, 5, 1);
  if (!detect_with_pull(GPIOB, 1, PULL_UP) && !detect_with_pull(GPIOB, 7, PULL_UP)) {
    hw_type = HW_TYPE_DOS;
    current_board = &board_dos;
  } else if (!detect_with_pull(GPIOB, 15, PULL_UP)) {
    // comma 3 clone boards (MR.ONE "lite") carry the old UNO straps but are wired as a DOS
    hw_type = HW_TYPE_DOS;
    hw_variant = HW_VARIANT_UNO_STRAPS;
    current_board = &board_dos;
  } else {
    // unknown board: hw_type stays unknown
  }

  // Return A13 to the alt mode to fix SWD
  set_gpio_alternate(GPIOA, 13, GPIO_AF0_SWJ);
}
