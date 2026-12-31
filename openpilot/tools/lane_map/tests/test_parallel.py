import os

import numpy as np
import pytest

from openpilot.tools.lane_map import align, parallel


@pytest.fixture
def four(monkeypatch):
  monkeypatch.setenv('LANE_MAP_WORKERS', '4')
  monkeypatch.setattr(os, 'cpu_count', lambda: 4)


def test_results_in_order_from_other_processes(four):
  shared = np.arange(50)
  got = parallel.run(lambda i: (int(shared[i]) * 2, os.getpid(), parallel.workers()), range(50), chunk=3)
  assert [g[0] for g in got] == [2 * i for i in range(50)]
  assert os.getpid() not in {g[1] for g in got}
  assert {g[2] for g in got} == {1}        # no workers of a worker's own


def test_an_error_is_the_callers(four):
  with pytest.raises(ZeroDivisionError):
    parallel.run(lambda i: 1 / i, [1, 0, 2])


def test_a_killed_worker_does_not_stop_the_build(four):
  me = os.getpid()
  assert parallel.run(lambda i: i if os.getpid() == me else os._exit(1), range(5)) == list(range(5))


def test_without_the_setting_it_stays_in_this_process(monkeypatch):
  monkeypatch.delenv('LANE_MAP_WORKERS', raising=False)
  assert set(parallel.run(lambda _: os.getpid(), range(4))) == {os.getpid()}


def test_separations_of_two_pairs_stay_apart():
  m = align.Measurements()
  for value in (1.0, 2.0):
    c = align.Calls()
    first = c.new_nuisances(2)
    c.add('opp_edge', 0, [0.0, 1.0], 1, [0.0, 1.0], np.eye(2), [value, value], 0.1, first + np.array([0, 1]))
    c.into(m)
  assert m.nuis == [0, 1, 2, 3] and m.n_nuis == 4 and m.value == [1.0, 1.0, 2.0, 2.0]
