import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.ci.check_boot_ready import missing_param_keys

HEADER = '''inline static std::unordered_map<std::string, ParamKeyAttributes> keys = {
    {"AlwaysAllowUploads", {PERSISTENT, BOOL, "0"}},
    {"LongCancelButtonControl", {PERSISTENT, BOOL, "0"}},
    {"CancelButtonControl", {PERSISTENT, BOOL, "0"}},
    {"ICBM", {PERSISTENT, BOOL, "0"}},
%s};
'''


class TestParamKeys(unittest.TestCase):
  def setUp(self):
    self.temp = tempfile.TemporaryDirectory()
    self.addCleanup(self.temp.cleanup)
    self.repo = Path(self.temp.name)
    self.environment = {name: value for name, value in os.environ.items()
                        if name not in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE')}
    self.git('init', '-b', 'release')
    self.git('config', 'user.name', 'Boot Test')
    self.git('config', 'user.email', 'boot@example.invalid')
    (self.repo / 'openpilot/common').mkdir(parents=True)
    # The linker tail-merges CancelButtonControl into LongCancelButtonControl, and ICBM is built from immediates.
    (self.repo / 'openpilot/common/libparams_c.so').write_bytes(b'\x7fELF\0AlwaysAllowUploads\0LongCancelButtonControl\0')

  def git(self, *args):
    return subprocess.check_output(['git', '-C', str(self.repo), *args], env=self.environment, text=True).strip()

  def commit(self, extra=''):
    (self.repo / 'openpilot/common/params_keys.h').write_text(HEADER % extra)
    self.git('add', '-A')
    self.git('commit', '-qm', 'snapshot')
    return self.git('rev-parse', 'HEAD')

  def test_built_keys_pass(self):
    self.assertEqual(missing_param_keys(self.repo, self.commit()), [])

  def test_key_added_without_rebuild_is_reported(self):
    revision = self.commit('    {"LaneMapEnabled", {PERSISTENT, BOOL, "1"}},  // comment\n')
    self.assertEqual(missing_param_keys(self.repo, revision), ['LaneMapEnabled'])


if __name__ == '__main__':
  unittest.main()
