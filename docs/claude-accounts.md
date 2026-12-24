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
- Under the buttons, one line per account shows its sign-in:

  | Text | Meaning |
  | --- | --- |
  | Signed in until Jan 19 | Nothing to do. |
  | Sign-in ends Jan 13, in 4 days | It ends within five days. Use **Renew**. |
  | Sign-in expired Jan 13 | The account stopped working. Use **Renew**. |
  | Renewal overdue | Everything App should have renewed the account's token, but it expired more than ten minutes ago. Check that `pm` runs. If it does, use **Renew**. |

  The last three are red. While any account shows one, the robot icon has a
  small red dot.
- **Renew** opens a terminal and signs in to that account in the browser. If
  the browser signs in a different account, nothing is saved, and the terminal
  names the account it got. Use a private window or switch the claude.ai
  account in the browser, then try again.
- **+ Add** signs in to an account that is not in the list yet. It does not
  switch to it. Click the new account to switch. When Claude Code has no login
  at all, the added account becomes its login.
- An account marked ⟳ has an expired sign-in. Clicking it does the same as
  **Renew**.

A sign-in lasts about four weeks, even for an account in daily use. Only
signing in with the browser starts a new one. **Renew** and **+ Add** do not
touch the login of running sessions on another account. Renewing the account
that Claude Code is using replaces its login with a new one for the same
account.

New Claude sessions, `security-watch`, and agents delegated from the bar all
use the selected account. Running sessions may keep using the previous
account, so restart them after a switch.

From a terminal:

```bash
claude-account list          # * marks the account in use
claude-account signin work   # renew an account's sign-in in the browser
claude-account usage work --json
claude-account use work      # an email or a unique prefix of one
claude-account add
claude-account save
```

## How it works

`bin/bin/claude-account` stores each account's login under
`~/.local/state/claude-accounts/<email>.json` (directory 0700, files 0600):
the `claudeAiOauth` entry of `~/.claude/.credentials.json` and the
`oauthAccount` profile from `~/.claude.json`. This file is the account's slot,
and the slots decide which accounts the panel shows. Switching saves the live login
back into its account's file, writes the chosen account's pair into place,
deletes the collector's cached limits (they belong to the previous account),
and runs `omarchy-agent-usage-update --limits-only claude`, which re-probes in
well under a second. The header reads "Account · Switching…" until it is done.
Every other key in both files is left alone. Nothing here is tracked
in the repo; a new machine starts with one account and `+ Add`.

### Who renews a login

A login has a short-lived access token and a refresh token. Each renewal
replaces both, and the old refresh token stops working. A renewal does not move
the end of the sign-in, which `refreshTokenExpiresAt` gives.

Everything App's `pm` keeps one login per account in
`~/.claude-accounts/<name>/` and checks them every minute. It renews each
account two hours before its access token expires, used or not, and copies the
result to every place on every machine that holds the account, `~/.claude`
included. It does not know about the slots here.

`claude-account` therefore looks for an account's login in its slot, in the
`pm` folders, and in `~/.claude`, and uses the one that expires last. It matches
them by account UUID. It ignores a folder whose account has no slot. When a
folder holds the account, `claude-account` never renews it, because that would
spend the refresh token `pm` needs. The hover check then says "Waiting for
Everything App to renew this sign-in" if the token has expired. An account with
no folder is renewed in its slot when you hover over it. That renewal checks
the account identity and saves any new refresh token before it reads usage. It
does not change the active Claude Code login or profile.

### Signing in

`claude auth login` replaces the login of the config folder it runs in, and all
running sessions share `~/.claude`. So **Renew** and **+ Add** run it in a
private temporary folder under `~/.local/state/claude-accounts/`. The folder is
removed when the sign-in ends, fails, or its terminal closes. The new login is
then written to the account's slot, to each `pm` folder that holds the account,
and to `~/.claude` only if that account is live there. Only the `claudeAiOauth`
entry of a credentials file changes. The account's cached allowance is deleted,
because it may hold an old refusal.

### Whose login is live

Running sessions can write their login back after a switch, and the profile in
`~/.claude.json` can describe another account. Each save therefore files the
live login under the account it actually belongs to, never under the account
last selected. A token that carries a saved account's UUID, or that matches a
saved one, names its account directly. Any other is asked of Anthropic's
`/api/oauth/profile` endpoint, cached for five minutes. A login that can not be
identified (expired and offline) is not saved anywhere, so it can never
overwrite another account's file. Each list also refiles the live login. The
panel lists the accounts when the shell starts, every minute while it is open
or shows the red dot, and otherwise every 30 minutes.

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

The first runs `claude-account` in a scratch home with a fake `claude`. It
checks switching, **Renew** and **+ Add**, that the live files stay
byte-identical when another account signs in, a wrong or interrupted sign-in,
and each sign-in state. The second tests Claude quota fetching, renewal, cache
separation, and errors, and that an account `pm` renews is never renewed here.
The third tests Antigravity quota parsing, caching, backoff, lapsed tokens, and
`agy.json` sync. The fourth runs the wrapper over the installed stock panel
offscreen. It checks the visible Claude allowances, the sign-in lines, the red
dot, the terminal that **Renew** and **+ Add** open, other-account hover values,
Antigravity remaining bars and reset countdowns, then switches Claude accounts
through a stub CLI.
