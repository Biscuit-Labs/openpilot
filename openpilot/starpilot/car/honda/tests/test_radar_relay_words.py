"""The Honda Bosch safety word of the patched radar's relay (2 | 64 | 512) against the Insight's signed gas (2 | 512), over
every 16-bit word: Python (relay_param_mask), panda (honda.h) and pandad (aol_policy.h) read the same words as a relay, no
word is both, and either one leaves nothing behind for the other.
"""
import ctypes
from pathlib import Path
import subprocess

import pytest

from opendbc.car.honda.radar_relay import relay_param_mask
from opendbc.car.honda.values import HondaFlags, HondaSafetyFlags

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'opendbc_repo').is_dir())
RELAY_BITS = 512 | 64
RELAY, INSIGHT, LONG = 1, 2, 4
INSIGHT_WORDS = {0: {514, 514 | 0x3000}, 32: {2594, 2594 | 0x3000}}

PANDA = '''
#include "opendbc/safety/tests/libsafety/safety.c"
int probe(unsigned int param, int experience) {
  set_alternative_experience(experience);
  set_safety_hooks(SAFETY_HONDA_BOSCH, (uint16_t)param);
  return (honda_radar_relay ? 1 : 0) | (honda_insight_gas_offset ? 2 : 0) | (honda_bosch_long ? 4 : 0);
}
int probe_param(void) { return current_safety_param; }
int probe_tx(void) { return current_safety_config.tx_msgs_len; }
'''
PANDAD = '''
#include "openpilot/starpilot/car/honda/aol_policy.h"
extern "C" int probe_relay_bits(unsigned int raw) {
  const uint16_t param = honda_param_without_angle(static_cast<uint16_t>(raw));
  return param ^ honda_param_without_relay(param);
}
extern "C" int probe_aol(unsigned int raw) { return honda_stock_aol_param(static_cast<uint16_t>(raw)); }
'''


@pytest.fixture(scope='module')
def native(tmp_path_factory):
  tmp = tmp_path_factory.mktemp('relay_words')
  include = [f for path in (ROOT, ROOT / 'opendbc_repo', ROOT / 'openpilot') for f in ('-I', str(path))]
  libs = []
  for name, source, command in (
    ('panda.c', PANDA, ['cc', '-std=gnu11', '-nostdlib', '-fno-builtin', '-DALLOW_DEBUG']),
    ('pandad.cc', PANDAD, ['c++', '-std=c++17']),
  ):
    path = tmp / name
    path.write_text(source)
    subprocess.run([*command, '-Wall', '-Wextra', '-Werror', '-Wno-pointer-to-int-cast' if name == 'panda.c' else '-O1', '-fPIC', '-shared',
                    *include, str(path), '-o', str(path) + '.so', '-lgcc'], check=True)   # libgcc: the comma's compiler calls it for atomics
    libs.append(ctypes.CDLL(str(path) + '.so'))
  return libs


def test_python_panda_and_pandad_agree_on_every_word(native):
  panda, pandad = native
  relays = 0
  for param in range(0x10000):
    relay = relay_param_mask(param)
    assert relay in (0, RELAY_BITS), param
    assert pandad.probe_relay_bits(param) == relay, param
    if relay:
      relays += 1
      assert pandad.probe_aol(param) == pandad.probe_aol(param & ~RELAY_BITS), param
    for experience in (0, 32):
      state = panda.probe(param, experience)
      assert bool(state & RELAY) == bool(relay), (param, experience)
      assert bool(state & INSIGHT) == (param in INSIGHT_WORDS[experience]), (param, experience)
      assert state & (RELAY | INSIGHT) != RELAY | INSIGHT, (param, experience)
      if relay:
        # openpilot's word comes back whole, so the host's exact comparison of the receipt holds
        assert state & LONG and panda.probe_param() == param and panda.probe_tx() > 0, (param, experience)
  assert relays == 1 << (16 - 6)   # the six bits of the rule are fixed, the other ten are free


def test_relay_and_insight_leave_nothing_behind(native):
  panda, _ = native
  for insight, experience in ((514, 0), (2594, 32), (12802, 0), (14882, 32)):
    for relay in (578, 2658, 4096 | 2658):
      assert panda.probe(insight, experience) & 3 == INSIGHT
      assert panda.probe(relay, experience) & 3 == RELAY
      assert panda.probe(insight, experience) & 3 == INSIGHT
      for plain in (0, 2, 2082, 512, 1570):
        assert panda.probe(relay, experience) & 3 == RELAY
        assert panda.probe(plain, experience) & 3 == 0
        assert panda.probe(insight, experience) & 3 == INSIGHT
        assert panda.probe(plain, experience) & 3 == 0


def test_the_relay_words_are_the_flags():
  assert HondaSafetyFlags.RADAR_RELAY == RELAY_BITS
  assert HondaSafetyFlags.INSIGHT_GAS_OFFSET == 512
  for words in INSIGHT_WORDS.values():
    assert not any(relay_param_mask(word) for word in words)


def test_no_two_honda_flags_share_a_value():
  # an IntFlag turns a reused value into a silent alias of the first name: __members__ still lists both
  members = HondaFlags.__members__
  values = [int(flag) for flag in members.values()]
  assert len(set(values)) == len(values), sorted(name for name, flag in members.items() if values.count(int(flag)) > 1)
  assert all(value.bit_count() == 1 and value < 1 << 32 for value in values)   # CarParams.flags is a UInt32
