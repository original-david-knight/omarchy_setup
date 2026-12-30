# claude-rm-gate

Claude Code asks before some `rm` commands in every mode, including
`--dangerously-skip-permissions`. It asks when a target could be a system or home
directory, or when it cannot tell what the target is, as in `rm -rf $F/tmp/*`.
Nobody is watching an unattended session, so the prompt waits two minutes and
then denies the command.

`claude-rm-gate` is a `PermissionRequest` hook that answers that prompt at once.

- **Approved:** every `rm` target in the command is inside a scratch directory.
- **Denied:** a target is hidden behind a variable, a `cd` or another command.
  Claude is told why, and how to rewrite the command.
- **Left to you:** every target is already a full literal path and Claude Code
  still objects, as with `rm -rf ~`. You get the usual prompt and its two-minute limit.

It only acts on Bash commands that contain `rm` or `rmdir`, and only in
bypass-permissions mode. In other modes the prompt still reaches you.

## Scratch directories

Edit the `SCRATCH` list at the top of `bin/bin/claude-rm-gate`. Changes apply to
the next prompt, with no restart. Anything below a listed directory can be
deleted without asking, so do not list a directory that also holds work you want
to keep. Emptying a listed directory itself, as in `rm -rf /tmp/*`, is
not approved, because running programs keep sockets and files there.

## What counts as proof

The hook parses the command with `shfmt` and follows plain assignments, `cd`,
`&&` and `||`. A target is unproven when a variable may be unset or changed, when a `cd` may
fail, when a path goes through `..` or a symlink out of the scratch directory, and
when `rm` runs through `sudo`, `xargs`, `bash -c`, a function or `$(...)`. A wrong
denial costs one retry. If `shfmt` is missing, the usual prompt appears.

It guards against mistakes, not against a command written to deceive it.

## Install, test, remove

`./install_claude_rm_gate.sh` installs `shfmt` and registers the hook in
`~/.claude/settings.json`. `./stow_all.sh` links the script into `~/bin`. Sessions
that are already open may need a restart to load a new hook.

```bash
python3 -m unittest tests.test_claude_rm_gate
```

To remove it, delete its `PermissionRequest` entry from `~/.claude/settings.json`.
Claude Code's own switch, `CLAUDE_CODE_EVEN_MORE_DANGEROUSLY_SKIP_PERMISSIONS=1`,
also stops the prompt, but it lets `rm -rf ~` run unasked.
