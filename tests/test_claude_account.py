"""claude-account swaps logins in a scratch home and never touches the real one."""

import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "bin/bin/claude-account"
NOW = int(time.time() * 1000)
HOUR = 3_600_000
DAY = 24 * HOUR
LATER = NOW + HOUR
A, B, C = "a@example.com", "b@example.com", "c@example.com"

# Signs in as sign-in.json says, the way `claude auth login` would, and only
# ever into a config folder of its own.
FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, pathlib, sys, time
home = pathlib.Path(os.environ["HOME"])
with open(home / "claude.log", "a") as log:
    print(json.dumps(sys.argv[1:]), file=log)
if not os.environ.get("CLAUDE_CONFIG_DIR"):
    sys.exit("fake claude: CLAUDE_CONFIG_DIR is not set")
folder = pathlib.Path(os.environ["CLAUDE_CONFIG_DIR"])
answer = json.loads((home / "sign-in.json").read_text())
if "oauth" in answer:
    (folder / ".credentials.json").write_text(json.dumps({"claudeAiOauth": answer["oauth"]}))
if "profile" in answer:
    (folder / ".claude.json").write_text(json.dumps({"oauthAccount": answer["profile"]}))
if answer.get("hang"):
    (home / "waiting").touch()
    time.sleep(30)
sys.exit(answer.get("exit", 0))
"""


def login(name, tier="default_claude_max_20x", **fields):
    return {"accessToken": f"access-{name}", "refreshToken": f"refresh-{name}", "expiresAt": LATER,
            "refreshTokenExpiresAt": NOW + 20 * DAY, "rateLimitTier": tier, "subscriptionType": "max", **fields}


def uuid(email):
    return "uuid-" + email[0]


def profile(email, **fields):
    return {"emailAddress": email, "displayName": email.split("@")[0], **fields}


def known(email):
    return profile(email, accountUuid=uuid(email))


class ClaudeAccountTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.claude = self.home / ".claude"
        self.claude.mkdir()
        self.state = self.home / "state"
        self.bin = self.home / "bin"
        self.bin.mkdir()
        # The bar refresh is fire-and-forget; stub it so tests stay offline.
        stub = self.bin / "omarchy-agent-usage-update"
        stub.write_text('#!/bin/sh\necho "$@" >> "$HOME/refresh.log"\n')
        stub.chmod(0o755)
        claude = self.bin / "claude"
        claude.write_text(FAKE_CLAUDE)
        claude.chmod(0o755)
        self.env = dict(os.environ, HOME=str(self.home), XDG_STATE_HOME=str(self.state),
                        XDG_CACHE_HOME=str(self.home / ".cache"),
                        PATH=f"{self.bin}:{os.environ['PATH']}")
        self.env.pop("CLAUDE_CONFIG_DIR", None)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args, check=True):
        result = subprocess.run([str(SCRIPT), *args], env=self.env, capture_output=True, text=True)
        if check:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def write_live(self, oauth, email):
        (self.claude / ".credentials.json").write_text(json.dumps(
            {"claudeAiOauth": oauth, "mcpOAuth": {"server": {"token": "keep"}}}))
        (self.home / ".claude.json").write_text(json.dumps({"numStartups": 7, "oauthAccount": known(email)}))

    def write_slot(self, email, oauth, account=None):
        slots = self.state / "claude-accounts"
        slots.mkdir(parents=True, exist_ok=True)
        (slots / f"{email}.json").write_text(json.dumps(
            {"email": email, "claudeAiOauth": oauth, "oauthAccount": account or profile(email)}))

    def write_folder(self, email, oauth):
        folder = self.home / ".claude-accounts" / email.split("@")[0]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / ".credentials.json").write_text(json.dumps(
            {"claudeAiOauth": oauth, "mcpOAuth": {"folder": email}}))
        (folder / ".claude.json").write_text(json.dumps({"oauthAccount": known(email)}))

    def two_accounts(self):
        """A is live and B is the background one; pm holds a folder for each."""
        self.write_live(login("a", accountUuid=uuid(A)), A)
        for email in (A, B):
            self.write_slot(email, login(email[0]), known(email))
            self.write_folder(email, login(email[0]))

    def browser_answers(self, **answer):
        (self.home / "sign-in.json").write_text(json.dumps(answer))

    def slot(self, email):
        return json.loads((self.state / f"claude-accounts/{email}.json").read_text())

    def folder(self, email):
        return json.loads((self.home / ".claude-accounts" / email.split("@")[0] / ".credentials.json").read_text())

    def login_files(self):
        """Every file that can hold a login, with its exact bytes."""
        return {path: path.read_bytes() for path in (
            self.claude / ".credentials.json", self.home / ".claude.json",
            *(self.state / "claude-accounts").glob("*@*.json"),
            *(self.home / ".claude-accounts").glob("*/.c*.json")) if path.exists()}

    def rows(self):
        return {row["email"]: row for row in json.loads(self.run_cli("list", "--json").stdout)["accounts"]}

    def assert_no_sign_in_folder_left(self):
        self.assertEqual([p.name for p in (self.state / "claude-accounts").iterdir() if p.is_dir()], [])

    def live(self):
        return (json.loads((self.claude / ".credentials.json").read_text()),
                json.loads((self.home / ".claude.json").read_text()))

    def test_use_swaps_login_and_keeps_everything_else(self):
        self.write_slot("a@example.com", login("a"))
        self.write_slot("b@example.com", login("b", "default_claude_max_5x"))
        self.write_live(login("a"), "a@example.com")
        probe_cache = self.home / ".cache/omarchy/agent-usage/claude-limits.json"
        probe_cache.parent.mkdir(parents=True)
        probe_cache.write_text('{"limits": "account a"}')

        self.run_cli("use", "b")

        # The bar re-probes at once, without account A's cached limits.
        self.assertFalse(probe_cache.exists())
        self.assertEqual((self.home / "refresh.log").read_text(), "--limits-only claude\n")

        credentials, config = self.live()
        self.assertEqual(credentials["claudeAiOauth"]["accessToken"], "access-b")
        self.assertEqual(credentials["mcpOAuth"], {"server": {"token": "keep"}})
        self.assertEqual(config["oauthAccount"]["emailAddress"], "b@example.com")
        self.assertEqual(config["numStartups"], 7)
        self.assertEqual(os.stat(self.claude / ".credentials.json").st_mode & 0o777, 0o600)

        listing = json.loads(self.run_cli("list", "--json").stdout)
        self.assertEqual(listing["active"], "b@example.com")
        self.assertEqual({a["email"]: a["plan"] for a in listing["accounts"]},
                         {"a@example.com": "Max 20x", "b@example.com": "Max 5x"})

    def test_switching_back_carries_tokens_refreshed_while_active(self):
        self.write_slot("a@example.com", login("a"))
        self.write_slot("b@example.com", login("b"))
        self.write_live(login("b"), "b@example.com")
        self.run_cli("use", "a")
        # Claude Code refreshes A's token while A is live.
        refreshed = dict(login("a"), accessToken="access-a2", refreshToken="refresh-a2")
        self.write_live(refreshed, "a@example.com")
        slots = self.state / "claude-accounts"
        # Identity of a refreshed token comes from the cache the profile
        # endpoint would fill; seed it so the test stays offline.
        key = hashlib.sha256(b"refresh-a2").hexdigest()
        (slots / ".identity-cache.json").write_text(json.dumps({key: {"email": "a@example.com", "at": time.time()}}))

        self.run_cli("use", "b")
        self.run_cli("use", "a")

        credentials, _ = self.live()
        self.assertEqual(credentials["claudeAiOauth"]["refreshToken"], "refresh-a2")

    def test_unidentified_login_is_never_filed_under_another_account(self):
        self.write_slot("a@example.com", login("a"))
        self.write_slot("b@example.com", login("b"))
        expired = dict(login("stranger"), expiresAt=1)
        self.write_live(expired, "a@example.com")

        self.run_cli("use", "b")

        slot_a = json.loads((self.state / "claude-accounts/a@example.com.json").read_text())
        self.assertEqual(slot_a["claudeAiOauth"]["refreshToken"], "refresh-a")

    def test_unknown_account_fails_without_changes(self):
        self.write_slot("a@example.com", login("a"))
        self.write_live(login("a"), "a@example.com")
        result = self.run_cli("use", "nobody", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.live()[0]["claudeAiOauth"]["accessToken"], "access-a")

    def test_signin_of_the_other_account_leaves_the_live_login_alone(self):
        self.two_accounts()
        live = [self.claude / ".credentials.json", self.home / ".claude.json"]
        before = [path.read_bytes() for path in live]
        quota = self.home / ".cache/claude-accounts" / (hashlib.sha256(B.encode()).hexdigest() + ".json")
        quota.parent.mkdir(parents=True)
        quota.write_text('{"status": "Usage sign-in refused.", "retryAt": 99999999999999}')
        self.browser_answers(oauth=login("b2", accountUuid=uuid(B)), profile=known(B))

        self.run_cli("signin", "b")

        self.assertEqual([path.read_bytes() for path in live], before)
        self.assertEqual(self.slot(B)["claudeAiOauth"]["refreshToken"], "refresh-b2")
        self.assertEqual(self.folder(B)["claudeAiOauth"]["refreshToken"], "refresh-b2")
        self.assertEqual(self.folder(B)["mcpOAuth"], {"folder": B})
        self.assertEqual(self.slot(A)["claudeAiOauth"]["refreshToken"], "refresh-a")
        self.assertEqual(self.folder(A)["claudeAiOauth"]["refreshToken"], "refresh-a")
        self.assertFalse(quota.exists())
        self.assertFalse((self.home / "refresh.log").exists())
        self.assert_no_sign_in_folder_left()
        self.assertEqual(json.loads((self.home / "claude.log").read_text()),
                         ["auth", "login", "--claudeai", "--email", B])

    def test_signin_of_the_live_account_renews_the_live_login(self):
        self.two_accounts()
        self.browser_answers(oauth=login("a2", accountUuid=uuid(A)), profile=known(A))

        self.run_cli("signin", A)

        credentials, config = self.live()
        self.assertEqual(credentials["claudeAiOauth"]["refreshToken"], "refresh-a2")
        self.assertEqual(credentials["mcpOAuth"], {"server": {"token": "keep"}})
        self.assertEqual(config["numStartups"], 7)
        self.assertEqual(self.slot(A)["claudeAiOauth"]["refreshToken"], "refresh-a2")
        self.assertEqual(self.folder(A)["claudeAiOauth"]["refreshToken"], "refresh-a2")
        self.assertEqual((self.home / "refresh.log").read_text(), "--limits-only claude\n")

    def test_signin_renews_a_live_login_too_old_to_name_its_account(self):
        # The profile beside it names B, which must not count.
        self.write_slot(A, login("a"))
        self.write_slot(B, login("b"), known(B))
        self.write_live(login("a"), B)
        self.browser_answers(oauth=login("b2", accountUuid=uuid(B)), profile=known(B))
        self.run_cli("signin", B)
        self.assertEqual(self.live()[0]["claudeAiOauth"]["refreshToken"], "refresh-a")

        self.browser_answers(oauth=login("a2", accountUuid=uuid(A)), profile=known(A))
        self.run_cli("signin", A)
        self.assertEqual(self.live()[0]["claudeAiOauth"]["refreshToken"], "refresh-a2")

    def test_signin_refuses_another_account_or_an_unfinished_sign_in(self):
        self.two_accounts()
        before = self.login_files()
        same_name = dict(known(C), emailAddress=B)
        for answer in (
                dict(oauth=login("a2", accountUuid=uuid(A)), profile=known(A)),
                dict(oauth=login("c", accountUuid=uuid(C)), profile=same_name),
                dict(oauth=login("b2", accountUuid=uuid(B)), profile=known(B), exit=1),
                dict(oauth={}, profile=known(B)),
                dict(oauth=login("b2")),
                {}):
            with self.subTest(answer=answer):
                self.browser_answers(**answer)
                result = self.run_cli("signin", B, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("Traceback", result.stderr)
                self.assertIn("Nothing was changed", result.stderr)
                self.assertEqual(self.login_files(), before)
                self.assert_no_sign_in_folder_left()
        self.browser_answers(oauth=login("a2", accountUuid=uuid(A)), profile=known(A))
        self.assertIn(A, self.run_cli("signin", B, check=False).stderr)

    def test_an_interrupted_sign_in_leaves_no_login_behind(self):
        self.two_accounts()
        self.browser_answers(oauth=login("b2", accountUuid=uuid(B)), profile=known(B), hang=True)
        for ending in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
            with self.subTest(ending=ending):
                waiting = self.home / "waiting"
                waiting.unlink(missing_ok=True)
                process = subprocess.Popen([str(SCRIPT), "signin", B], env=self.env, start_new_session=True,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                deadline = time.time() + 10
                while not waiting.exists() and time.time() < deadline:
                    time.sleep(0.02)
                folders = [p for p in (self.state / "claude-accounts").iterdir() if p.is_dir()]
                self.assertEqual([os.stat(p).st_mode & 0o777 for p in folders], [0o700])
                # The panel can still list accounts while the browser is open.
                subprocess.run([str(SCRIPT), "list"], env=self.env, check=True, timeout=5,
                               stdout=subprocess.DEVNULL)
                before = self.login_files()
                process.send_signal(ending)
                self.assertNotEqual(process.wait(timeout=10), 0)
                self.assert_no_sign_in_folder_left()
                self.assertEqual(self.login_files(), before)

    def test_add_files_the_new_account_without_switching(self):
        self.write_live(login("a", accountUuid=uuid(A)), A)
        self.write_slot(A, login("a"), known(A))
        live = [self.claude / ".credentials.json", self.home / ".claude.json"]
        before = [path.read_bytes() for path in live]
        self.browser_answers(oauth=login("c", accountUuid=uuid(C)), profile=known(C))

        self.run_cli("add")

        self.assertEqual([path.read_bytes() for path in live], before)
        self.assertEqual({email: row["active"] for email, row in self.rows().items()}, {A: True, C: False})
        self.assertEqual(self.slot(C)["claudeAiOauth"]["refreshToken"], "refresh-c")
        self.assert_no_sign_in_folder_left()

    def test_add_signs_claude_code_in_when_it_has_no_login(self):
        self.write_live({}, A)
        self.browser_answers(oauth=login("c", accountUuid=uuid(C)), profile=known(C))

        self.run_cli("add")

        credentials, config = self.live()
        self.assertEqual(credentials["claudeAiOauth"]["refreshToken"], "refresh-c")
        self.assertEqual(credentials["mcpOAuth"], {"server": {"token": "keep"}})
        self.assertEqual(config["oauthAccount"]["emailAddress"], C)

    def test_use_installs_the_login_pm_renewed_over_a_stale_slot(self):
        self.two_accounts()
        self.write_folder(B, login("b-renewed", expiresAt=LATER + HOUR))
        self.run_cli("use", "b")
        self.assertEqual(self.live()[0]["claudeAiOauth"]["refreshToken"], "refresh-b-renewed")
        self.assertEqual(self.live()[1]["oauthAccount"]["emailAddress"], B)

    def test_a_live_login_beside_another_accounts_profile_is_not_taken_for_it(self):
        newer = login("a", expiresAt=LATER + HOUR)
        self.write_slot(A, newer, known(A))
        self.write_slot(B, login("b"), known(B))
        self.write_live(newer, B)
        self.run_cli("use", B)
        self.assertEqual(self.live()[0]["claudeAiOauth"]["refreshToken"], "refresh-b")

    def test_list_states_each_sign_in(self):
        self.write_live(login("a", accountUuid=uuid(A)), A)
        self.write_slot(A, login("a"), known(A))
        past = NOW - HOUR
        for state, fields, held in (
                ("current", {}, True),
                ("current", {"expiresAt": past}, False),
                ("current", {"expiresAt": NOW - 60_000}, True),
                ("current", {"refreshTokenExpiresAt": 0}, True),
                ("overdue", {"expiresAt": past}, True),
                ("overdue", {"expiresAt": past, "refreshTokenExpiresAt": NOW + DAY}, True),
                ("expiring", {"refreshTokenExpiresAt": NOW + 4 * DAY}, True),
                ("expiring", {"refreshTokenExpiresAt": NOW + 4 * DAY}, False),
                ("expired", {"refreshTokenExpiresAt": past}, False),
                ("expired", {"refreshTokenExpiresAt": past, "expiresAt": past}, True)):
            with self.subTest(state=state, fields=fields, held=held):
                self.write_slot(B, login("b", **fields), known(B))
                if held:
                    self.write_folder(B, login("b", **fields))
                else:
                    (self.home / ".claude-accounts/b/.credentials.json").unlink(missing_ok=True)
                row = self.rows()[B]
                self.assertEqual(row["signInState"], state)
                self.assertEqual(row["signInExpiresAt"], fields.get("refreshTokenExpiresAt", NOW + 20 * DAY))

    def test_a_folder_claude_code_emptied_still_counts_as_the_accounts(self):
        self.write_live(login("a", accountUuid=uuid(A)), A)
        self.write_slot(B, login("b", expiresAt=NOW - HOUR), known(B))
        self.write_folder(B, {})
        self.assertEqual(self.rows()[B]["signInState"], "overdue")

        self.browser_answers(oauth=login("b2", accountUuid=uuid(B)), profile=known(B))
        self.run_cli("signin", B)
        self.assertEqual(self.folder(B)["claudeAiOauth"]["refreshToken"], "refresh-b2")
        self.assertEqual(self.rows()[B]["signInState"], "current")

    def test_folders_without_a_slot_or_with_broken_files_are_passed_over(self):
        self.two_accounts()
        self.write_folder(C, login("c"))
        for name, credentials, config in (("junk", "{", "["), ("list", "[]", "[]"),
                                          ("odd", '{"claudeAiOauth": 5}', '{"oauthAccount": "x"}')):
            folder = self.home / ".claude-accounts" / name
            folder.mkdir()
            (folder / ".credentials.json").write_text(credentials)
            (folder / ".claude.json").write_text(config)
        self.write_folder(B, login("b-odd", expiresAt="soon"))
        (self.state / "claude-accounts/broken.json").write_text('{"email": 5, "claudeAiOauth": {}}')

        self.assertEqual(set(self.rows()), {A, B})
        self.run_cli("use", B)
        self.assertEqual(self.live()[0]["claudeAiOauth"]["refreshToken"], "refresh-b")


if __name__ == "__main__":
    unittest.main()
