import importlib.util
import json
import subprocess
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("runner_dispatcher", Path(__file__).parents[1] / "runner/dispatcher.py")
dispatcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dispatcher)

CORES = [f"{cpu},{cpu + 24}" for cpu in [*range(0, 24, 2), *range(1, 24, 2)]]


def threads(cpus):
  return set(cpus.split(","))


class RunnerDispatcherTests(unittest.TestCase):
  def test_every_slot_has_the_cpus_that_tests_pin_to(self):
    slots = dispatcher.plan_slots(CORES, 12, 1)
    self.assertEqual(len(slots), 13)
    for _, cpus in slots.values():
      self.assertLessEqual({"0", "1", "2", "3"}, threads(cpus))
      self.assertEqual(len(threads(cpus)), 8)

  def test_own_cores_spread_evenly_and_leave_some_threads_for_the_server(self):
    slots = dispatcher.plan_slots(CORES, 12, 0)
    own = Counter(thread for _, cpus in slots.values() for thread in threads(cpus) - {"0", "1", "2", "3"})
    self.assertLessEqual(max(own.values()) - min(own.values()), 1)
    self.assertFalse({"24", "25", "26", "27"} & set(own))

  def test_a_runner_bigger_than_the_server_is_rejected(self):
    with self.assertRaises(ValueError):
      dispatcher.plan_slots(CORES[:1], 1, 0)

  def test_private_networks_are_blocked(self):
    rules = " ".join(dispatcher.firewall_rules())
    for network in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12", "100.64.0.0/10", "169.254.0.0/16"):
      self.assertIn(f"-d {network} -j DROP", rules)

  def test_job_container_gets_no_privileges_socket_or_token(self):
    args = dispatcher.docker_args("openpilot-ci-x64-0", "x64", "0,24", "runner")
    for forbidden in ("--privileged", "-v", "--mount", "--cap-add", "--publish"):
      self.assertNotIn(forbidden, args)
    volumes = [args[index + 1] for index, arg in enumerate(args) if arg == "--volume"]
    self.assertEqual([volume.split(":", 1)[1] for volume in volumes], ["/sys/devices/system/cpu/online:ro"])
    self.assertNotIn("docker.sock", " ".join(args))
    self.assertNotIn(dispatcher.TOKEN_FILE, " ".join(args))
    self.assertEqual(args[args.index("--network") + 1], dispatcher.NETWORK)
    self.assertIn("--rm", args)

  def test_jobs_see_as_many_cpus_as_their_slot_has(self):
    with tempfile.TemporaryDirectory() as folder:
      dispatcher.write_cpu_counts(folder)
      self.assertEqual(Path(folder, "x64").read_text(), "0-7\n")
      self.assertEqual(Path(folder, "arm64").read_text(), "0-7\n")

  def test_stray_keystrokes_after_the_token_are_ignored(self):
    with tempfile.NamedTemporaryFile("w") as f:
      f.write("github_pat_AbC_123\n\n\x1b[B\x1b[A")
      f.flush()
      self.assertEqual(dispatcher.read_token(f.name), "github_pat_AbC_123")

  def test_no_container_starts_when_the_firewall_fails(self):
    with patch.object(dispatcher, "physical_cores", return_value=CORES), patch.object(dispatcher, "ensure_network"), \
         patch.object(dispatcher, "write_cpu_counts"), \
         patch.object(dispatcher, "ensure_firewall", side_effect=RuntimeError("no iptables")), \
         patch.object(dispatcher, "start") as start, patch.object(dispatcher.signal, "signal"), \
         patch.object(dispatcher.time, "sleep", side_effect=SystemExit), self.assertRaises(SystemExit):
      dispatcher.main()
    start.assert_not_called()

  def test_failed_container_start_removes_its_registration(self):
    calls = []

    def api(method, path, body=None):
      calls.append((method, path))
      return {"encoded_jit_config": "x", "runner": {"id": 7}}
    failed = subprocess.CompletedProcess([], 125, "", "no space")
    with patch.object(dispatcher, "api", api), patch.object(dispatcher.subprocess, "run", return_value=failed), \
         self.assertRaises(RuntimeError):
      dispatcher.start("openpilot-ci-x64-0", "x64", "0,24")
    self.assertEqual(calls[-1], ("DELETE", "/7"))

  def test_only_this_pools_dead_runners_are_forgotten(self):
    runners = [{"id": 1, "name": "openpilot-ci-x64-0-dead", "status": "offline"},
               {"id": 2, "name": "openpilot-ci-x64-1-starting", "status": "offline"},
               {"id": 3, "name": "openpilot-ci-x64-2-busy", "status": "online"},
               {"id": 4, "name": "someone-elses", "status": "offline"}]
    deleted = []

    def api(method, path, body=None):
      if method == "DELETE":
        deleted.append(path)
      return json.loads(json.dumps({"runners": runners}))
    with patch.object(dispatcher, "api", api):
      dispatcher.forget_dead_runners({"openpilot-ci-x64-1-starting"})
    self.assertEqual(deleted, ["/1"])


if __name__ == "__main__":
  unittest.main()
