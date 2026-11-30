# Claude Code accounts

Multiple Claude subscriptions, one `~/.claude`. When one account's weekly limit runs
low, switch Claude Code to the other from the bar's Agents panel. Settings,
transcripts, skills, plugins, and MCP sign-ins stay shared; only the
subscription login changes.

## Using it

Open the Agents panel (the robot icon) and use the **Account** row under
**Claude Code**:

- The row shows the active account's allowances (general weekly, Fable weekly,
  and session when present) using the same remaining-capacity bar style as
  Antigravity and Codex: percentages remaining, bars draining toward empty, and
  refresh countdowns.
- Each provider uses a distinct bar color from the active theme: Antigravity
  keeps the theme accent/green bar, Claude uses orange, and Codex uses magenta
  (any limit at or below 10% remaining turns urgent red).
- Hover over another account to check its general and Fable allowances. The
  tooltip shows when each window resets. A failed check says why and marks
  any still-valid cached values as stale. A window past its reset time no
  longer appears as full allowance.
- Click an account to switch to it. The limits below (session, weekly, and
  model windows) refresh for the new account within a second.
- Tokens by day and by model do not change: they are counted from this
  machine's transcripts, which do not record the account, so they always
  cover both accounts together.
- **+ Add** opens a terminal, saves the current login, and runs
  `claude auth login`. Sign in to the other account in the browser it opens.
  Use a private window or log claude.ai out first, or the browser signs you
  straight back into the current account.
- An account marked ⟳ has a sign-in that expired from disuse. Clicking it
  runs the same sign-in flow.

New Claude sessions, `security-watch`, and agents delegated from the bar all
use the selected account. Running sessions may keep using the previous
account, so restart them after a switch.

From a terminal:

```bash
claude-account list          # * marks the account in use
claude-account usage work --json
claude-account use work      # an email or a unique prefix of one
claude-account add
claude-account save
```

## How it works

`bin/bin/claude-account` stores each account's login under
`~/.local/state/claude-accounts/<email>.json` (directory 0700, files 0600):
the `claudeAiOauth` entry of `~/.claude/.credentials.json` and the
`oauthAccount` profile from `~/.claude.json`. Switching saves the live login
back into its account's file, writes the chosen account's pair into place,
deletes the collector's cached limits (they belong to the previous account),
and runs `omarchy-agent-usage-update --limits-only claude`, which re-probes in
well under a second. The header reads "Account · Switching…" until it is done.
Every other key in both files is left alone. Nothing here is tracked
in the repo; a new machine starts with one account and `+ Add`.

Claude Code rotates refresh tokens, so a stored login goes stale while a
session for that account is still running. Each save therefore files the live
login under the account it actually belongs to, never under the account last
selected. A token that matches a saved one names its account directly; any
other is asked of Anthropic's `/api/oauth/profile` endpoint, cached for five
minutes. A login that can not be identified (expired and offline) is not
saved anywhere, so it can never overwrite another account's file. Opening the
panel also refiles the live login, which keeps each slot's token current.

A login left unused for a few weeks expires; `refreshTokenExpiresAt` in its
file says when. Re-adding the account replaces it. An expired access token
with a still-valid refresh token can renew in its saved slot when you hover
over that account. The renewal checks the account identity and saves any
rotated refresh token before reading usage. It does not change the active
Claude Code login or profile.

The hover check reads Anthropic's usage endpoint over HTTPS. A successful
snapshot is reused for five minutes. A failed request waits at least one
minute before retrying, or longer when Anthropic supplies a bounded
`Retry-After`. Quota caches live under
`~/.cache/claude-accounts/` with private file permissions. They contain
allowances and timestamps, not credentials. Only hovering another account
starts a quota request; the active account uses the stock limit feed.

## The panel

`david.agents` replaces `omarchy.agents` in both bar layouts. It loads the
installed stock `Panel.qml` by URL, as the shell does, and changes nothing in
it; the same technique as `david.bar`. The panel lists every agent on one page,
one section each. Whenever the stock panel builds Claude's section, the wrapper
creates the Account row inside that popup window and places it between the
section name and the stock limits. If a future Omarchy
release reshapes the panel, the row is skipped with a warning in the shell log
and the stock panel keeps working.

Omarchy 4.5 ships its own account switch (the panel's + button and
`omarchy agent account`). It gives each added account a separate
`CLAUDE_CONFIG_DIR`, which only reaches `claude` launched through Omarchy's mise
wrapper; here `claude` is `~/.local/bin/claude`. Add accounts with this row's
**+ Add**, not the stock +.

The shell watches its plugin folders, which hold only symlinks, so editing the
linked `Panel.qml` does not reload it. Run `omarchy restart shell`.

Extending the stock panel as a QML type does not work in the live shell: the
shell rewrites its files to `qs://` URLs and the stock panel's inline
components then fail to resolve (`DayRow is not a type`). One side effect of
wrapping: Tab does not move from this panel to its bar neighbors.

## Antigravity quota

Omarchy's packaged `omarchy-agent-usage-agy` collector queries
`daily-cloudcode-pa.googleapis.com/v1internal:retrieveUserQuotaSummary`, which
no longer returns the Gemini quota group. `bin/bin/agy-quota` queries
`aicode.googleapis.com/v1alpha/remote:getUserQuotaSummary` read-only using Antigravity's
existing OAuth token, caches snapshots privately under `~/.cache/agy-quota/`
(60-second TTL, 0600 permissions, no credentials stored), and optionally syncs
the limits back into `~/.local/state/omarchy/agents/usage/agy.json` so the bar
alarm stays accurate.

`david.agents` injects an Antigravity quota block below Antigravity's section
header showing weekly and 5-hour remaining percentages, progress bars, and
refresh countdowns, while hiding the broken stock limits column.

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_claude_account.py' -v
python3 -m unittest discover -s tests -p 'test_claude_usage.py' -v
python3 -m unittest discover -s tests -p 'test_agy_quota.py' -v
python3 -m unittest discover -s tests -p 'test_agents_accounts.py' -v
```

The first swaps logins in a scratch home. The second tests Claude quota fetching,
renewal, cache separation, and errors in a scratch home. The third tests
Antigravity quota parsing, caching, backoff, lapsed tokens, and `agy.json` sync.
The fourth runs the wrapper over the installed stock panel offscreen, checks the
visible Claude allowances, other-account hover values, Antigravity remaining
bars and reset countdowns, then switches Claude accounts through a stub CLI.
