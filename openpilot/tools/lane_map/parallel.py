"""The map builder's work spread over processes, with the same results in the same order as without.

LANE_MAP_WORKERS says how many (cloud/selfhost/docker-compose.yml); unset, everything runs in this process. Workers are forked,
so the function and all it refers to, the loaded drives above all, are shared and not copied; only results travel back.
"""
import multiprocessing
import os
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

_fn: Callable | None = None     # what the workers forked next run
_inside = False                 # in a worker: no workers of its own


def workers() -> int:
  try:
    n = int(os.environ.get('LANE_MAP_WORKERS') or 1)
  except ValueError:
    n = 1
  return 1 if _inside else max(1, min(n, os.cpu_count() or 1))


def _start():
  global _inside
  _inside = True


def _call(item):
  return _fn(item)


def run(fn: Callable, items: Iterable, chunk: int = 1) -> list:
  """[fn(i) for i in items]. fn must not count on changing anything here: it may run in another process."""
  global _fn
  items = list(items)
  n = min(workers(), -(-len(items) // chunk))
  if n <= 1:
    return [fn(i) for i in items]
  _fn = fn
  try:
    with ProcessPoolExecutor(n, mp_context=multiprocessing.get_context('fork'), initializer=_start) as pool:
      return list(pool.map(_call, items, chunksize=chunk))
  except BrokenProcessPool:     # a worker was killed, most likely out of memory
    print(f'parallel: a worker died, running {len(items)} jobs one by one')
    return [fn(i) for i in items]
  finally:
    _fn = None
