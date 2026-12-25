#!/usr/bin/env python3
"""Keep a pool of single-job GitHub Actions runner containers behind a LAN-blocking firewall.

Each slot is one container with its own CPU cores. The container gets a just-in-time runner configuration that is good
for one job, so neither the GitHub token nor the Docker socket is ever inside a container that runs repository code.
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

REPO = os.environ.get("GITHUB_REPO", "")
TOKEN_FILE = "/run/secrets/github_token"
PREFIX = "openpilot-ci"
NETWORK = "openpilot-ci"
BRIDGE = "br-openpilot-ci"
CHAIN = "OPENPILOT-CI"
# Everything that is not the public internet: LAN, other containers, the server itself, the tailnet, link-local, multicast.
BLOCKED = ("0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
           "192.168.0.0/16", "224.0.0.0/4", "240.0.0.0/4")
CORES_PER_SLOT = {"x64": int(os.environ.get("X64_CORES", "4")), "arm64": 4}
# Every slot has these. Tests and the code under test pin themselves to CPUs 0-3, which every hosted machine has. Their
# second hardware threads belong to no slot, which leaves those free for the server's other services.
SHARED_CPUS = "0,1,2,3"
POLL_SECONDS = 5


def run(*args, check=True):
  result = subprocess.run(args, text=True, capture_output=True)
  if check and result.returncode:
    raise RuntimeError(f"{' '.join(args[:4])}: {result.stderr.strip()[-500:]}")
  return result


def physical_cores(root="/sys/devices/system/cpu"):
  """Thread groups of each physical core, e.g. ["0,24", "2,26", ...], one socket after the other."""
  cores = {}
  for name in os.listdir(root):
    if re.fullmatch(r"cpu\d+", name):
      topology = f"{root}/{name}/topology"
      with open(f"{topology}/thread_siblings_list") as f:
        threads = f.read().strip()
      with open(f"{topology}/physical_package_id") as f:
        cores[threads] = (int(f.read()), int(re.match(r"\d+", threads).group()))
  return sorted(cores, key=cores.get)


def plan_slots(cores, x64, arm64):
  """Give each slot the shared CPUs plus cores of its own, going round the pool again when it runs out."""
  shared = set(SHARED_CPUS.split(","))
  pool, slots, position = [core for core in cores if not shared & set(core.split(","))], {}, 0
  for arch, count in (("arm64", arm64), ("x64", x64)):
    size = CORES_PER_SLOT[arch] - len(shared) // 2
    if count and not 0 < size <= len(pool):
      raise ValueError(f"an {arch} runner cannot have {CORES_PER_SLOT[arch]} cores on this server")
    for index in range(count):
      slots[f"{PREFIX}-{arch}-{index}"] = (arch, ",".join([SHARED_CPUS] + [pool[(position + k) % len(pool)] for k in range(size)]))
      position += size
  return slots


def firewall_rules():
  return [f"-A {CHAIN} -d {net} -j DROP" for net in BLOCKED]


def ensure_firewall(iptables="iptables-legacy", ip6tables="ip6tables-legacy"):
  """Drop runner traffic to private addresses in raw PREROUTING: ahead of Docker's and Tailscale's own rules."""
  jump = ["PREROUTING", "-i", BRIDGE, "-j", CHAIN]
  if run(iptables, "-w", "-t", "raw", "-S", CHAIN, check=False).stdout.splitlines()[1:] != firewall_rules():
    run(iptables, "-w", "-t", "raw", "-N", CHAIN, check=False)
    run(iptables, "-w", "-t", "raw", "-F", CHAIN)
    for rule in firewall_rules():
      run(iptables, "-w", "-t", "raw", *rule.split())
  if run(iptables, "-w", "-t", "raw", "-C", *jump, check=False).returncode:
    run(iptables, "-w", "-t", "raw", "-I", *jump)
  drop6 = ["PREROUTING", "-i", BRIDGE, "-j", "DROP"]
  if run(ip6tables, "-w", "-t", "raw", "-C", *drop6, check=False).returncode:
    run(ip6tables, "-w", "-t", "raw", "-I", *drop6)


def ensure_network():
  if run("docker", "network", "inspect", NETWORK, check=False).returncode:
    run("docker", "network", "create", "--driver", "bridge", "--opt", f"com.docker.network.bridge.name={BRIDGE}",
        "--opt", "com.docker.network.bridge.enable_icc=false", NETWORK)


def read_token(path=TOKEN_FILE):
  """The first line of the token file; stray keystrokes after it (a paste into cat) are ignored and never logged."""
  with open(path) as f:
    match = re.match(r"\s*([A-Za-z0-9_]+)", f.read())
  if not match:
    raise ValueError("secrets/github_token does not start with a token")
  return match.group(1)


def write_cpu_counts(folder="/cpus"):
  """Files shown to jobs as the kernel's list of online CPUs. os.cpu_count() reads that list and ignores a container's
  CPU limit, so without this scons starts one compiler per server thread and runs out of memory."""
  for arch, cores in CORES_PER_SLOT.items():
    with open(f"{folder}/{arch}", "w") as f:
      f.write(f"0-{cores * 2 - 1}\n")


def api(method, path, body=None):
  token = read_token()
  request = urllib.request.Request(f"https://api.github.com/repos/{REPO}/actions/runners{path}", method=method,
                                   data=json.dumps(body).encode() if body is not None else None,
                                   headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "ci-dispatcher"})
  with urllib.request.urlopen(request, timeout=30) as response:
    data = response.read()
  return json.loads(data) if data else {}


def docker_args(slot, arch, cpus, runner):
  platform = {"x64": "linux/amd64", "arm64": "linux/arm64"}[arch]
  return ["docker", "run", "--detach", "--rm", "--init", "--name", slot, "--label", f"{PREFIX}={runner}",
          "--platform", platform, "--network", NETWORK, "--dns", "1.1.1.1", "--dns", "8.8.8.8",
          "--cpuset-cpus", cpus, "--cpu-shares", "256", "--memory", os.environ.get("RUNNER_MEMORY", "14g"),
          "--pids-limit", "8192", "--shm-size", "1g", "--storage-opt", f"size={os.environ.get('RUNNER_DISK', '40G')}",
          "--volume", f"{os.environ.get('HOST_DIR', '.')}/cpus/{arch}:/sys/devices/system/cpu/online:ro",
          "--env", "JIT_CONFIG", f"openpilot-ci-runner:{arch}",
          "bash", "-c", 'c="$JIT_CONFIG"; unset JIT_CONFIG; exec ./run.sh --jitconfig "$c"']


def start(slot, arch, cpus):
  runner = f"{slot}-{uuid.uuid4().hex[:8]}"
  config = api("POST", "/generate-jitconfig", {"name": runner, "runner_group_id": 1, "work_folder": "_work",
                                                "labels": ["self-hosted", "Linux", arch.upper(), f"openpilot-{arch}"]})
  result = subprocess.run(docker_args(slot, arch, cpus, runner), text=True, capture_output=True,
                          env=dict(os.environ, JIT_CONFIG=config["encoded_jit_config"]))
  if result.returncode:
    api("DELETE", f"/{config['runner']['id']}")
    raise RuntimeError(f"{slot}: {result.stderr.strip()[-500:]}")
  print(f"started {runner} on CPUs {cpus}")


def running():
  """Slot name -> registered runner name, for this pool's containers in any state."""
  out = run("docker", "ps", "--all", "--filter", f"label={PREFIX}", "--format", '{{.Names}} {{.Label "' + PREFIX + '"}}').stdout
  return dict(line.split() for line in out.splitlines())


def forget_dead_runners(alive):
  """Remove registrations of this pool whose container is gone (a reboot, or a killed container)."""
  for runner in api("GET", "?per_page=100").get("runners", []):
    if runner["name"].startswith(f"{PREFIX}-") and runner["status"] == "offline" and runner["name"] not in alive:
      api("DELETE", f"/{runner['id']}")
      print(f"removed stale registration {runner['name']}")


def main():
  signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
  slots = plan_slots(physical_cores(), int(os.environ.get("X64_RUNNERS", "8")), int(os.environ.get("ARM64_RUNNERS", "0")))
  write_cpu_counts()
  last_cleanup, delay = 0.0, POLL_SECONDS
  while True:
    try:
      # Fail closed: no container starts in a pass where the network or firewall could not be confirmed.
      ensure_network()
      ensure_firewall()
      if not os.path.isfile(TOKEN_FILE) or not os.path.getsize(TOKEN_FILE):
        print("waiting for a GitHub token in ./secrets/github_token")
        time.sleep(60)
        continue
      current = running()
      if time.monotonic() - last_cleanup > 600 or not last_cleanup:
        forget_dead_runners(set(current.values()))
        last_cleanup = time.monotonic()
      for slot, (arch, cpus) in slots.items():
        if slot not in current:
          start(slot, arch, cpus)
      delay = POLL_SECONDS
    except (OSError, RuntimeError, ValueError) as error:
      detail = error.read().decode(errors="replace")[:300] if isinstance(error, urllib.error.HTTPError) else ""
      delay = min(delay * 2, 300)
      print(f"{error} {detail}; retrying in {delay} s")
    time.sleep(delay)


if __name__ == "__main__":
  main()
