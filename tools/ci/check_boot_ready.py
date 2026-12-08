"""Check that a commit would boot on a comma device that runs its committed prebuilt binaries.

A prebuilt device skips build.py at boot (launch_chffrplus.sh), so it runs whatever native binaries the commit
carries. Two things catch a commit whose source has moved on without them:

  1. Every key in params_keys.h must be in the committed libparams_c.so. A key the library does not know makes
     Params raise UnknownKeyName, and when manager reads it (a process's should_run, for one) manager dies at boot.
  2. prebuilt.json must match the commit (tools/ci/check_prebuilt_receipt.py): a stale receipt means native inputs
     changed after the binaries were built, and Fast Update refuses the commit.
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_prebuilt_receipt import ReceiptError, check_receipt  # noqa: E402

PARAMS_KEYS = 'openpilot/common/params_keys.h'
PARAMS_LIB = 'openpilot/common/libparams_c.so'
SHORT_KEY = 8  # keys this long or shorter may be compiled to immediates, not stored as text
KEY_LINE = re.compile(r'^\s*\{"([^"]+)",\s*\{', re.MULTILINE)


def git_bytes(repo, *args):
  return subprocess.check_output(['git', '--no-optional-locks', '-C', str(repo), *args], timeout=60)


def missing_param_keys(repo, revision):
  """Keys declared in params_keys.h at revision that its committed libparams_c.so does not contain."""
  keys = KEY_LINE.findall(git_bytes(repo, 'show', f'{revision}:{PARAMS_KEYS}').decode())
  if not keys:
    raise ValueError(f'No keys found in {PARAMS_KEYS}; the checker needs updating')
  # Key names are string literals in the library's read-only data, but the linker tail-merges a literal into a
  # longer one ("CancelButtonControl" inside "LongCancelButtonControl"), so match substrings, not whole strings.
  # The compiler can build a short literal from instruction immediates instead, so short keys cannot be checked.
  lib = git_bytes(repo, 'show', f'{revision}:{PARAMS_LIB}')
  return [key for key in keys if len(key) > SHORT_KEY and key.encode() not in lib]


def check(repo, revision):
  """Return a list of (severity, message) problems; empty means the commit should boot."""
  problems = []
  try:
    missing = missing_param_keys(repo, revision)
  except subprocess.CalledProcessError:
    problems.append(('WILL NOT BOOT', f'{PARAMS_KEYS} or {PARAMS_LIB} is missing from the commit'))
  else:
    if missing:
      problems.append(('WILL NOT BOOT', f'{PARAMS_LIB} predates these params_keys.h keys, so manager crashes on '
                                        f'UnknownKeyName: {", ".join(missing)}'))
  try:
    check_receipt(repo, revision)
  except (ReceiptError, subprocess.CalledProcessError, ValueError) as error:
    problems.append(('STALE BUILD', f'{error}. Native binaries may not match the source, and Fast Update will refuse '
                                    'this commit'))
  return problems


def main():
  parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[2])
  parser.add_argument('revisions', nargs='*', default=['HEAD'])
  args = parser.parse_args()
  failed = False
  for revision in args.revisions:
    problems = check(args.repo, revision)
    short = git_bytes(args.repo, 'rev-parse', '--short', revision).decode().strip()
    for severity, message in problems:
      print(f'{severity} ({short}): {message}', file=sys.stderr)
    failed |= bool(problems)
  if failed:
    print('Fix: rebuild the device binaries and refresh the receipt with scripts/laptop_device_build.sh build '
          '(or scripts/native_device_build.sh on a device), then commit the outputs and prebuilt.json.', file=sys.stderr)
    return 1
  print('Boot check passed: committed binaries know every param key and the build receipt matches.')
  return 0


if __name__ == '__main__':
  sys.exit(main())
