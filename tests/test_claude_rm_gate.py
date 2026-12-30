"""claude-rm-gate approves deletes inside scratch directories and denies the rest at once."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "bin/bin/claude-rm-gate"


def ask(command, cwd="/home", mode="bypassPermissions", tool="Bash"):
    request = {"tool_name": tool, "permission_mode": mode, "cwd": cwd, "tool_input": {"command": command}}
    result = subprocess.run([str(SCRIPT)], input=json.dumps(request), capture_output=True, text=True, check=True)
    return json.loads(result.stdout)["hookSpecificOutput"]["decision"] if result.stdout else None


@unittest.skipUnless(shutil.which("shfmt"), "shfmt is not installed")
class ClaudeRmGateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def check(self, behavior, commands):
        for command in commands:
            with self.subTest(command=command):
                decision = ask(command)
                self.assertEqual(decision["behavior"], behavior, decision)

    def test_approves_scratch_targets(self):
        d = self.dir
        self.check("allow", [
            f"F={d}; rm -rf $F/log/* $F/tmp/*",
            f"F={d}\nrm -rf \"$F\"/* ${{F:?}}/x",
            f"A={d}; B=$A/sub; mkdir -p $B; rm -f -- $B/*.rc",
            f"cd {d}; rm -f f/*",
            f"cd {d}/new && rm -f f/*",
            f"cd {d}/new || exit 1; rm -f f/*",
            f"D={d}; for i in 1 2; do rm -f $D/*; done",
            f"D={d}; if true; then rm -rf $D/{{a,b}}; fi",
            f"D={d}; (rm -f $D/*) & wait",
            f"D={d}; rm -f $D/*; python3 - <<'X'\nprint('rm -rf /')\nX",
            "rm -rf /tmp/one-build /var/tmp/x",
        ])

    def test_denies_targets_outside_scratch(self):
        self.check("deny", [
            "rm -rf $HOME/*", "D=/home; rm -rf $D/*", "D=/tmp; rm -rf $D/*", "cd /tmp; rm -rf *",
            f"D={self.dir}/..; rm -rf $D/../home/*", f"D={self.dir}; rm -f $D/*; rm -rf ~/x",
        ])

    def test_asks_the_user_when_the_path_is_already_spelled_out(self):
        for command in [
            "rm -rf ~", "rm -rf /", "rm -rf -- /home/*", "rm -rf /tmpfoo/*", "echo hi; rm -rf /home/x",
            "rm -rf /tmp", "rm -rf /tmp/", "rm -rf /tmp/*", "sudo rm -rf /etc/x",
            f"rm -rf {self.dir}/../../home/*",
        ]:
            with self.subTest(command=command):
                self.assertIsNone(ask(command))

    def test_leaves_the_prompt_alone_when_shfmt_is_missing(self):
        request = {"tool_name": "Bash", "permission_mode": "bypassPermissions", "cwd": "/home",
                   "tool_input": {"command": "rm -rf $F/*"}}
        result = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(request),
                                capture_output=True, text=True, env={"PATH": self.dir})
        self.assertEqual(result.stdout, "")
        self.assertNotIn(result.returncode, (0, 2))

    def test_denies_when_the_variable_may_be_empty_or_changed(self):
        d = self.dir
        self.check("deny", [
            "rm -rf $F/log/* $F/tmp/*",
            "F=$(cat where); rm -rf $F/*",
            f"rm -rf $F/*; F={d}",
            f"false && F={d}; rm -rf $F/*",
            f"if false; then F={d}; fi; rm -rf $F/*",
            f"(F={d}); rm -rf $F/*",
            f"F={d} & rm -rf $F/*",
            f"F={d}; F=; rm -rf $F/*",
            f"F={d}; read F; rm -rf $F/*",
            f"F={d}; . ./env.sh; rm -rf $F/*",
            f"F={d}; unset F; rm -rf $F/*",
            f"F={d}; f() {{ F=/home; }}; f; rm -rf $F/*",
            f"F={d}; while true; do rm -rf $F/*; F=/home; done",
            f"F={d}; for F in /home; do :; done; rm -rf $F/*",
            f"F={d}; export F=/home; rm -rf $F/*",
            f"IFS=/; F={d}; rm -rf $F/*",
            f"F='{d} /home'; rm -rf $F/*",
            f"F={d}; ((F=1)); rm -rf $F/*",
            f"F={d}; rm -rf ${{F%/*}}/*",
        ])

    def test_denies_relative_targets_when_cd_may_fail(self):
        d = self.dir
        self.check("deny", [
            f"cd {d}/missing; rm -rf *",
            f"cd {d}/missing && true; rm -rf *",
            f"(cd {d}); rm -rf *",
            f"cd {d}; cd -; rm -rf *",
            f"cd {d}; f() {{ cd /home; }}; f; rm -rf *",
        ])

    def test_denies_rm_it_cannot_follow(self):
        d = self.dir
        self.check("deny", [
            f"rm -f {d}/x; sudo rm -rf $D/x",
            f"rm -f {d}/x; bash -c 'rm -rf $D/*'",
            f"rm -f {d}/x; ls | xargs rm -rf",
            f"rm -f {d}/x; bash <<X\nrm -rf /home/x\nX",
            f"D={d}; rm -f {d}/x; echo $(rm -rf $D/x)",
            f"D={d}; f() {{ rm -rf $D/x; }}; f",
            f"D={d}; case a in a) rm -rf $D/x;; esac",
            f"rm -f {d}/x; t() {{ \"$@\"; }}; t rm -rf /home/x",
            f"rm -f {d}/x; \\rm -rf $D/x",
            f"R=rm; rm -f {d}/x; $R -rf /home/x",
            f"D=/home; rm -f {d}/x; /bin/rm -rf $D/x",
            f"D=/home; rm -f {d}/x; time rm -rf $D/x",
            "rm -rf 'unterminated",
        ])

    def test_denies_scratch_paths_that_link_elsewhere(self):
        Path(self.dir, "link").symlink_to("/home")
        self.check("deny", [f"D={self.dir}/link; rm -rf $D/*", f"cd {self.dir}/link; rm -rf *"])
        self.check("allow", [f"rm -f {self.dir}/link"])

    def test_denial_tells_claude_what_to_do(self):
        message = ask("rm -rf $F/*")["message"]
        self.assertIn('"${VAR:?}"', message)
        self.assertIn("/var/tmp", message)

    def test_leaves_other_prompts_to_the_user(self):
        self.assertIsNone(ask("rm -rf /tmp/x", mode="default"))
        self.assertIsNone(ask("git push"))
        self.assertIsNone(ask("rm -rf /tmp/x", tool="Write"))


if __name__ == "__main__":
    unittest.main()
