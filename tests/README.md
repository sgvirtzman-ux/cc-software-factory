# Tests

End-to-end suites for the factory's scripts. Each one runs the real
`factory/bin/*` scripts as subprocesses against fakes, in fresh temp folders:

- a Jira Cloud server (`fake_jira.py`), modeled on a real company-managed workflow;
- a `gh` CLI (`bin/gh`) that records every call;
- local bare git repos standing in for the code host, with a teammate's clone that
  merges the factory's branches.

Standard library only; no network. Run them on macOS or Linux (`test_windows.py`
simulates Windows; it can't run there). One suite uses more when it's there:
`test_world.py` runs the world page's logic under `node` if `node` is on PATH.

```bash
python3 tests/run_all.py              # everything; GitHub regression against HEAD
python3 tests/run_all.py origin/main  # regression against another ref
python3 tests/test_workspace.py       # one suite, with each check printed
```

| Suite | Covers |
| --- | --- |
| `test_jira.py` | Jira tracker: queue, intake comments, reply detection, labels, ready → start → merged moves, rejects, new issues, ADF (quotes hold only what Jira accepts); non-ASCII issue text through Windows-style cp1252 pipes; a failed `create` leaves no job folder; a builder's live data request reaches the ticket whole |
| `test_jira_subtasks.py` | Jira `tracker.subtasks`: check-tracker; NEEDS-INFO and intake REJECT stay on the ticket; ACCEPT files a sub-task (its key in the PR title and branch) and the ticket is never touched again; the queue never takes the factory's own sub-tasks for new work; needs-human, `feedback --from-issue` (the reporter trusted on the sub-task), reject (the sub-task closes), handoff and merge (QA Ready), a files job (QA Ready at handoff, delivered when the sub-task closes); in a workspace, other repos' parts as sibling sub-tasks, a part tracked on itself |
| `test_codehost.py` | Git mode (handoff; no-ff, rebase and squash merges; a conflict, and a sync that fails for another reason; a finished job whose worktree can't be removed still finishes, once, and is cleaned up later) and GitHub mode (draft PR, escalate, merge, a conflict at merge) |
| `test_workspace.py` | Workspace mode: several repos, intake's `REPO`, label override, `branch_format`, CRLF checks scripts; an issue that spans repos filed as one linked ticket per other repo, `WAITS: yes` queued at handoff (low/medium risk) or merge (high risk, `WAITS: merge`), heads-ups on feedback or reject after an early release, no re-splitting, filing failures as warnings |
| `test_deliverables.py` | Jobs that deliver files (SQL, CSV) instead of or as well as code: the gate's file checks and digest, Jira attachments and GitHub inline blocks, re-delivery as `-v2`, files edited after review never handed over, `feedback --from-issue` (trusted commenters only), a closed ticket as `delivered`, and a `both` job whose PR is marked ready but never merged |
| `test_reopen.py` | Reopened tickets: a finished job's ticket reopened by QA (Jira) or reopened (GitHub) gets a new linked job on its own branch, never twice for one reopen; a reopened ticket no job worked on gets a linked ticket to work from instead (reused, not filed twice, after a failure part way); trusted QA comments in `issue.md`, others named as left out; a reopen of a handed-off, squash-merged job; the merge that leaves a reopened ticket alone; rejects going back to `Reopened`; a reopen after a rejected job (but not a relabel, or the factory's own move back) |
| `test_reviewers.py` | Reviewer routing: risk and surfaces pick the reviewers, files jobs always get `db`, advisory reviewers' CHANGES never send a job back or block approval (but the round waits for them), a reviewer taken off `advisory_reviewers` blocks again; every routed reviewer has a matching agent file, intake surface, dashboard entry and world-page entry |
| `test_windows.py` | Python launcher, msvcrt locking, Git Bash vs WSL, all simulated |
| `test_dashboard.py` | `factory/bin/dashboard`: localhost only, already running, port taken |
| `test_world.py` | Opal Works (`factory/world.html`): served under its own title; no network, no ES modules, no markup built from job text; its stages, transitions, columns, chip labels, repo colors and reviewers agree with `factory/bin/job`, `config.json` and the board; no color but the board's tokens, their ramps, the repo colors and skin; every reviewer has a lens station, a prop and a motion; the demo's scenarios are legal walks that cover every stage and every case the world draws. With `node` on PATH, its data, world-state and motion layers also run with no browser: each job once at its stage's district, unknown stages, done aging, repo colors, events from diffing polls, a server that goes away, the transit queue; the crew (on shift when a stage starts, off it when it ends; reviewers only at routed stations, the rest under dust sheets; a reviewer gone when its file lands), the people, a product's facets and seals; each demo scenario walked through the same data layer; the alarm (every escalated job on a pad slot of its own, with its cause; the timeline of an escalation; the settled beacon; the power going out and coming back left to right; what the Tour camera watches). The alarm's limits are checked from the plain numbers in `tables.js`, with or without `node`: the accident, the siren and the rescue start in that order and end inside ten seconds, the settled beacon pulses once a second at most, nothing flashes more than three times a second, no full-screen light changes by more than a tenth in one frame, and the hand-off pad never uses the alarm. Without `node` the logic checks are skipped and the suite says so |
| `test_github.py` | Regression: the GitHub Issues + PRs setup behaves exactly as at a git ref (default `HEAD`) |

Before committing a change to `factory/`, run `python3 tests/run_all.py`: every
suite must pass and the regression must report "all the same". A deliberate
behaviour change shows as a DIFF; say so in the PR.

The suites set their own git identity (`BASE_ENV` in `support.py`), so they
need no `user.name` or `user.email` on the machine.

Every factory process the suites start runs with `EncodingWarning` as an error
(`STRICT_ENCODING` in `support.py`), so a file read or write, or a text-mode
subprocess, that doesn't name its encoding fails the run. Windows defaults to
cp1252, which can't hold issue text like "→"; name `encoding="utf-8"` (and
`errors="replace"` for command output) every time.
