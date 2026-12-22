"""herdr-oom-guard picks the biggest Herdr pane job and trips before systemd-oomd."""

from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "bin/bin/herdr-oom-guard"
GIB = 2**30


def load(cgroup_root, proc):
    env = {"HERDR_OOM_GUARD_CGROUP_ROOT": str(cgroup_root), "HERDR_OOM_GUARD_PROC": str(proc)}
    with mock.patch.dict(os.environ, env):
        loader = SourceFileLoader("herdr_oom_guard", str(SCRIPT))
        module = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(module)
    return module


class HerdrOomGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.cgroups, self.proc = base / "cgroup", base / "proc"
        self.guard = load(self.cgroups, self.proc)
        self.slice = self.guard.app_slice()

    def tearDown(self):
        self.tmp.cleanup()

    def unit(self, name, pids):
        path = self.slice / name
        path.mkdir(parents=True, exist_ok=True)
        (path / "cgroup.procs").write_text("".join(f"{pid}\n" for pid in pids))

    def process(self, pid, comm, anon, swap=0, ppid=1, pgid=None, sid=None, state="S"):
        path = self.proc / str(pid)
        path.mkdir(parents=True)
        (path / "stat").write_text(f"{pid} ({comm}) {state} {ppid} {pgid or pid} {sid or pid} 0 -1\n")
        (path / "status").write_text(
            f"Name:\t{comm}\nVmRSS:\t{anon // 1024 + 9000000} kB\nRssAnon:\t{anon // 1024} kB\n"
            f"VmSwap:\t{swap // 1024} kB\n")
        (path / "cmdline").write_bytes(f"{comm}\0--flag\0".encode())

    def pane_with_agent(self):
        """herdr-core 10 > shell 11 > claude 12, which has a helper 13."""
        self.process(10, "herdr-core", 8 * GIB)
        self.process(11, "bash", 0, ppid=10)
        self.process(12, "claude", GIB, ppid=11, sid=11)
        self.process(13, "mcp (server)", GIB // 4, ppid=12, pgid=12, sid=11)

    def test_picks_largest_pane_process_counting_swap(self):
        self.pane_with_agent()
        self.process(14, "cargo-test", GIB, swap=3 * GIB, ppid=11, sid=11)
        self.unit("hc-hold-abc.service", [10, 11, 12, 13, 14])
        self.unit("chrome.scope", [20])
        self.process(20, "chrome", 30 * GIB)
        victim = self.guard.pick_victim()
        self.assertEqual((victim.pids, victim.size, victim.comm, victim.cmdline),
                         ([14], 4 * GIB, "cargo-test", "cargo-test --flag"))

    def test_counts_a_tool_call_as_one_job_across_scopes(self):
        self.pane_with_agent()
        self.process(20, "bash", 0, ppid=12)
        self.process(21, "timeout", 0, ppid=20, sid=20)
        self.unit("hc-hold-abc.service", [10, 11, 12, 13, 20, 21])
        # Moved to scopes: one by systemd-run, one orphaned, one browser with its own session.
        self.process(22, "vf", GIB // 3, ppid=21, sid=20)
        self.process(23, "chrome-headless", GIB // 3, ppid=1, sid=20)
        self.process(24, "chrome-headless", GIB // 2, ppid=22)
        self.unit("run-p1.scope", [22])
        self.unit("app-org.chromium.Chromium-1.scope", [23, 24])
        victim = self.guard.pick_victim()
        self.assertEqual(victim.pids, [20, 21, 22, 23, 24])
        self.assertEqual(victim.key, ("session", 20))

    def test_never_groups_an_agent_with_its_helpers(self):
        self.pane_with_agent()
        self.unit("hc-hold-abc.service", [10, 11, 12, 13])
        self.assertEqual(self.guard.pick_victim().pids, [12])

    def test_finds_processes_in_nested_cgroups(self):
        self.unit("hc-hold-abc.service", [])
        self.unit("hc-hold-abc.service/pane-1", [30])
        self.process(30, "node", 2 * GIB)
        self.assertEqual(self.guard.pick_victim().pids, [30])

    def test_leaves_small_processes_alone(self):
        self.unit("hc-hold-abc.service", [10])
        self.process(10, "bash", 100 * 2**20)
        self.assertIsNone(self.guard.pick_victim())

    def test_skips_processes_that_exited(self):
        self.unit("hc-hold-abc.service", [10, 11, 99])
        self.process(10, "node", 1 * GIB)
        self.process(11, "node", 1 * GIB, state="Z")
        self.assertEqual(self.guard.pick_victim().pids, [10])

    def test_kill_takes_processes_started_during_the_grace_period(self):
        self.pane_with_agent()
        self.process(20, "vf", 2 * GIB, ppid=12)
        self.unit("hc-hold-abc.service", [10, 11, 12, 13, 20])
        victim = self.guard.pick_victim()
        self.process(21, "ffmpeg", GIB, ppid=20, sid=20)
        self.guard.TERM_GRACE_SECONDS = 0
        with mock.patch.object(self.guard.os, "kill") as kill:
            self.guard.kill(victim)
        term, sigkill = self.guard.signal.SIGTERM, self.guard.signal.SIGKILL
        self.assertCountEqual([c.args for c in kill.call_args_list],
                              [(20, term), (20, sigkill), (21, sigkill)])

    def test_tmp_counts_only_when_it_is_in_memory(self):
        self.proc.mkdir(parents=True)
        (self.proc / "mounts").write_text("/dev/sda / ext4 rw 0 0\n")
        self.assertEqual(self.guard.tmp_usage(), 0)
        (self.proc / "mounts").write_text("tmpfs /tmp tmpfs rw 0 0\n")
        stat = mock.Mock(f_blocks=100, f_bfree=40, f_frsize=4096)
        with mock.patch.object(self.guard.os, "statvfs", return_value=stat):
            self.assertEqual(self.guard.tmp_usage(), 60 * 4096)

    def test_tmp_warns_again_only_after_growth_or_a_cleanup(self):
        watch = self.guard.TmpWatch()
        used = [7, 8, 9, 12, 13, 2, 8]
        self.assertEqual([watch.due(n * GIB) for n in used], [False, True, False, True, False, False, True])

    def test_memory_and_swap_both_needed(self):
        trigger = self.guard.Trigger()
        self.assertIsNone(trigger.reason(0.95, 0.30, 0, 0))
        self.assertIsNone(trigger.reason(0.50, 0.95, 0, 0))
        self.assertIn("swap", trigger.reason(0.90, 0.80, 0, 0))

    def test_pressure_must_be_sustained(self):
        trigger = self.guard.Trigger()
        self.assertIsNone(trigger.reason(0.5, 0.5, 40, 100))
        self.assertIsNone(trigger.reason(0.5, 0.5, 40, 103))
        self.assertIsNone(trigger.reason(0.5, 0.5, 10, 104))
        self.assertIsNone(trigger.reason(0.5, 0.5, 40, 105))
        self.assertIn("pressure", trigger.reason(0.5, 0.5, 40, 110))

    def test_reads_meminfo_and_pressure(self):
        self.proc.mkdir(parents=True)
        (self.proc / "meminfo").write_text(
            "MemTotal: 1000 kB\nMemFree: 50 kB\nMemAvailable: 100 kB\nSwapTotal: 400 kB\nSwapFree: 100 kB\n")
        mem, swap = self.guard.memory_state()
        self.assertAlmostEqual(mem, 0.9)
        self.assertAlmostEqual(swap, 0.75)
        self.slice.mkdir(parents=True)
        (self.slice / "memory.pressure").write_text(
            "some avg10=60.00 avg60=1.00 avg300=0.00 total=1\nfull avg10=42.50 avg60=1.00 avg300=0.00 total=1\n")
        self.assertEqual(self.guard.full_pressure(), 42.5)


if __name__ == "__main__":
    unittest.main()
