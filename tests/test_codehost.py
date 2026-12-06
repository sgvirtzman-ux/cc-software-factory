"""Code hosts, end to end. Git mode with Jira: a local bare repo is the host and a
teammate's clone merges (no-ff, rebase, squash). GitHub mode with a fake `gh`:
the factory opens, escalates and merges the PR."""
import json, os, signal, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import FAKE_BIN, LIB, Checks, minimal_path, workdir
import fake_jira as fj
from pipeline import Factory
sys.path.insert(0, str(LIB))
from tracker import adf_to_text as adf_text

check = Checks()
header_commit = lambda path: next(l.split(": ", 1)[1] for l in path.read_text().splitlines() if l.startswith("COMMIT: "))

# ================= git mode + Jira ==================
print("--- git mode + Jira")
srv = fj.serve()
I = fj.STATE["issues"]
PR_URL = "https://dev.azure.com/example-org/Proj/_git/app/pullrequestcreate?sourceRef={branch}&targetRef={base}"
def jira_git(cfg):
    cfg["tracker"] = {"type": "jira", "site": f"http://127.0.0.1:{srv.server_port}", "project": "PROJ",
                      "ready_status": "Sprint Ready", "start_status": "In Progress", "merged_status": "QA Ready"}
    cfg["codehost"] = {"type": "git", "pr_url": PR_URL}
f = Factory("git-mode", jira_git, {"JIRA_EMAIL": "bot@example.com", "JIRA_API_TOKEN": "secret-token",
                                   "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1", "PATH": minimal_path()})
I.clear()
desc = {"type": "doc", "version": 1, "content": [{"type": "paragraph", "content": [{"type": "text", "text": "x"}]}]}
for n, title in [(11, "Greeting"), (12, "Rebased"), (13, "Squashed"), (14, "Feedback"), (15, "Rejected"), (16, "Clash"), (17, "Nameless")]:
    I[f"PROJ-{n}"] = {"summary": title, "labels": ["factory"], "status": "Sprint Ready", "description": desc, "comments": []}

r = f.job("check-tracker")
check("check-tracker shows origin and the PR link (gh isn't even on PATH)",
      "origin: " in r.stdout and "origin has main" in r.stdout and "sourceRef=factory%2F000-example&targetRef=main" in r.stdout, r.stdout + r.stderr)

j11 = f.to_handoff_ready("PROJ-11", "Add a greeting", "greeting.txt")
s = f.state(j11)
check("build → gate in git mode: no PR, pushed head recorded", s["pr"] is None and s["pushed_head"], s)
f.team_commit_on_main("team1.txt")  # main moves on while the job is in review
r = f.job("merge", j11)
s = f.state(j11)
check("APPROVE → handoff", s["stage"] == "handoff" and "handoff" in r.stdout, r.stdout + r.stderr)
check("handoff: branch synced with the new main and pushed",
      f.remote_has(s["branch"]) and "team1.txt" in f.git("ls-tree", "-r", "--name-only", f"origin/{s['branch']}", cwd=f.team if f.git("fetch", "-q", "origin", cwd=f.team) == "" else f.team))
c = json.dumps(I["PROJ-11"]["comments"][-1]["body"])
check("handoff: Jira comment has heading, branch, create-PR link, title, QA Ready note",
      "ready for a pull request" in c and s["branch"] in c and f"sourceRef=factory%2F{j11}" in c
      and "PROJ-11: Add a greeting" in c and "moves this ticket to QA Ready" in c, c[:600])
check("handoff: comment names the gated commit and the pushed head (the sync merge), which is what origin has",
      f.gated(j11) in c and s["pushed_head"] in c and s["pushed_head"] != f.gated(j11)
      and "which adds only the factory" in c and s["pushed_head"] == f.origin_head(s["branch"]),
      (f.gated(j11), s["pushed_head"], f.origin_head(s["branch"]), c))
check("handoff: label added, ticket still In Progress",
      "factory:ready-for-pr" in I["PROJ-11"]["labels"] and I["PROJ-11"]["status"] == "In Progress", I["PROJ-11"])
r = f.job("queue")
check("queue: handoff is a wait row, not merged yet", f"wait\tPROJ-11\t{j11}\thandoff\topen a PR from {s['branch']}" in r.stdout, r.stdout)
r = f.job("merged", j11, ok=False) if False else None
r = f.job("advance", j11, "merged", ok=False)
check("advance → merged refuses before the team merges", r.returncode != 0 and "isn't on origin/main" in r.stderr, r.stderr)

f.team_merge(s["branch"], "no-ff")
r = f.job("queue")
s = f.state(j11)
check("no-ff merge detected: job merged", s["stage"] == "merged", (s["stage"], r.stdout, r.stderr))
check("merged: Jira moved to QA Ready, label off, comment says merged into main",
      I["PROJ-11"]["status"] == "QA Ready" and "factory:ready-for-pr" not in I["PROJ-11"]["labels"]
      and "was merged into `main`. Moved to QA Ready." in adf_text(I["PROJ-11"]["comments"][-1]["body"]),
      (I["PROJ-11"]["status"], I["PROJ-11"]["labels"], adf_text(I["PROJ-11"]["comments"][-1]["body"])))
check("merged: worktree removed, remote branch deleted", not Path(s["worktree"]).exists() and not f.remote_has(s["branch"]))

j12 = f.to_handoff_ready("PROJ-12", "Rebase me", "rebased.txt", second="rebased2.txt")  # two commits, both gated and reviewed
f.job("merge", j12)
f.team_commit_on_main("team2.txt")
f.team_merge(f.state(j12)["branch"], "rebase")
f.job("queue")
check("rebase merge detected by patch: job merged, QA Ready",
      f.state(j12)["stage"] == "merged" and I["PROJ-12"]["status"] == "QA Ready", (f.state(j12)["stage"], I["PROJ-12"]["status"]))

j13 = f.to_handoff_ready("PROJ-13", "Squash me", "squashed.txt", second="squashed2.txt")
f.job("merge", j13)
f.team_merge(f.state(j13)["branch"], "squash")
f.job("queue")
check("squash merge isn't auto-detected (stays handoff)", f.state(j13)["stage"] == "handoff", f.state(j13)["stage"])
r = f.job("merged", "PROJ-13")
check("job merged (by issue key) finishes it: merged, QA Ready",
      f.state(j13)["stage"] == "merged" and I["PROJ-13"]["status"] == "QA Ready", (r.stdout, r.stderr))

j14 = f.to_handoff_ready("PROJ-14", "Needs a tweak", "tweak.txt")
f.job("merge", j14)
r = f.job("feedback", j14, stdin="The PR reviewer wants the file renamed.\n")
s = f.state(j14)
check("feedback on handoff: back to build, round 2, label off",
      s["stage"] == "build" and s["round"] == 2 and "factory:ready-for-pr" not in I["PROJ-14"]["labels"], (s["stage"], s["round"]))
check("feedback file says it came after hand-off", "after the branch was handed off" in (f.dir(j14) / "feedback-1.md").read_text())

j15 = f.to_handoff_ready("PROJ-15", "Not wanted", "nope.txt")
f.job("merge", j15)
br = f.state(j15)["branch"]
r = f.job("reject", j15, stdin="We'll do it differently.\n")
check("reject on handoff: remote branch deleted, labels off, back to Sprint Ready",
      not f.remote_has(br) and not any(l.startswith("factory") for l in I["PROJ-15"]["labels"])
      and I["PROJ-15"]["status"] == "Sprint Ready", (f.remote_has(br), I["PROJ-15"]["labels"], I["PROJ-15"]["status"], r.stderr))

# Syncing with main fails: a real conflict names the files; any other failure shows git's own words.
j16 = f.to_handoff_ready("PROJ-16", "Clash", "clash.txt")
f.team_commit_on_main("clash.txt")  # the same file, different content
f.job("merge", j16)
why = (f.dir(j16) / "decision.md").read_text()
check("merge conflict: needs-human, names the conflicting file", f.state(j16)["stage"] == "needs-human"
      and "conflicts with main in: clash.txt" in why and "CONFLICT" in why, why)
j17 = f.to_handoff_ready("PROJ-17", "Nameless", "nameless.txt")
f.team_commit_on_main("team3.txt")  # main moved, so syncing makes a merge commit
env, empty = f.env, workdir("no-git-identity")
f.env = {k: v for k, v in env.items() if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
f.env.update(HOME=str(empty), XDG_CONFIG_HOME=str(empty), GIT_CONFIG_NOSYSTEM="1",
             GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="user.useConfigOnly", GIT_CONFIG_VALUE_0="true")
f.job("merge", j17)
f.env = env
why = (f.dir(j17) / "decision.md").read_text()
check("merge fails without a git identity: says so, doesn't claim a conflict", f.state(j17)["stage"] == "needs-human"
      and "git couldn't merge main into the branch" in why and "conflict" not in why.lower()
      and "tell me who you are" in why.lower(), why)

# A worktree that can't be removed when the job finishes (on Windows, a build server or editor still
# using the folder; here, `git worktree lock`) must not undo the move: it used to fail the merged move
# after the ticket was told, so every queue run posted "merged" again and the queue itself failed.
I["PROJ-18"] = {"summary": "Stuck folder", "labels": ["factory"], "status": "Sprint Ready", "description": desc, "comments": []}
j18 = f.to_handoff_ready("PROJ-18", "Stuck folder", "stuck.txt")
f.job("merge", j18)
f.team_merge(f.state(j18)["branch"], "no-ff")
wt18, br18 = f.state(j18)["worktree"], f.state(j18)["branch"]
f.git("worktree", "lock", wt18, "--reason", "a build server is still running in it")
merged_notes = lambda: sum("Factory: merged" in adf_text(c["body"]) for c in I["PROJ-18"]["comments"])
r1, r2 = f.job("queue", ok=False), f.job("queue", ok=False)
check("worktree that won't go: job merged anyway, one merged comment, queue still works, one warning",
      r1.returncode == 0 and r2.returncode == 0 and f.state(j18)["stage"] == "merged" and merged_notes() == 1
      and I["PROJ-18"]["status"] == "QA Ready" and "couldn't remove its worktree" in r1.stderr
      and "couldn't remove" not in r2.stderr and f.state(j18).get("worktree_left") is True,
      (r1.returncode, r1.stderr, r2.stderr, merged_notes(), f.state(j18)))
f.git("worktree", "unlock", wt18)
f.job("queue")
check("once it's free, the next queue removes the worktree and branch, and clears the mark",
      not Path(wt18).exists() and not f.git("branch", "--list", br18).strip() and "worktree_left" not in f.state(j18)
      and merged_notes() == 1, (Path(wt18).exists(), f.git("branch", "--list", br18), f.state(j18)))
# A job that never got a worktree leaves any branch by its name alone when it finishes.
I["PROJ-19"] = {"summary": "Never started", "labels": ["factory"], "status": "Sprint Ready", "description": desc, "comments": []}
j19 = f.job("create", "PROJ-19").stdout.strip()
f.git("branch", f.state(j19)["branch"])  # someone's own branch that happens to have the name
(f.dir(j19) / "intake.md").write_text("DECISION: REJECT\nRISK: low\nSURFACES: none\nRESCOPED: no\n\n## Summary\n- no\n")
f.job("advance", j19, "rejected")
check("rejected at intake: a branch with the job's name is left alone",
      f.state(j19)["stage"] == "rejected" and f.git("branch", "--list", f.state(j19)["branch"]).strip(),
      f.git("branch", "--list", f.state(j19)["branch"]))
# ---- Review, approval and the merge are bound to the commit the round's gate checked.
def ticket(n, title):
    I[f"PROJ-{n}"] = {"summary": title, "labels": ["factory"], "status": "Sprint Ready", "description": desc, "comments": []}
    return f"PROJ-{n}"
def drop_commit_line(fac, jid):
    p = fac.dir(jid) / "round-1" / "checks.md"
    p.write_text("".join(l for l in p.read_text().splitlines(True) if not l.startswith("COMMIT:")))
decision = lambda fac, jid: (fac.dir(jid) / "decision.md").read_text()
merge_checks = lambda fac, jid: fac.dir(jid) / "round-1" / "merge-checks.md"

# A commit made after approval: nothing is synced, pushed or handed over.
j31 = f.to_handoff_ready(ticket(31, "Late commit"), "Late commit", "late.txt")
gated, stray = f.gated(j31), f.commit(j31, "late2.txt")
f.team_commit_on_main("team4.txt")  # a sync would make a merge commit
r = f.job("merge", j31)
s, why = f.state(j31), decision(f, j31)
check("commit after approval: merge ends in needs-human, decision.md names both commits",
      s["stage"] == "needs-human" and gated in why and stray in why and gated != stray, (s["stage"], why, r.stdout, r.stderr))
check("commit after approval: no sync merge, origin still at the gated commit, no merge gate, no handoff comment",
      f.head(j31) == stray and f.origin_head(s["branch"]) == gated and not merge_checks(f, j31).exists()
      and not any("ready for a pull request" in adf_text(c["body"]) for c in I["PROJ-31"]["comments"]),
      (f.head(j31), f.origin_head(s["branch"]), merge_checks(f, j31).exists()))

# checks.md without its COMMIT line: no evidence of what was reviewed, so no merge and no approval.
j32 = f.to_handoff_ready(ticket(32, "No evidence"), "No evidence", "evidence.txt")
drop_commit_line(f, j32)
head = f.head(j32)
f.team_commit_on_main("team5.txt")
f.job("merge", j32)
s, why = f.state(j32), decision(f, j32)
check("missing COMMIT: merge ends in needs-human, decision.md says there's no gated commit",
      s["stage"] == "needs-human" and "has no gated commit" in why and "none recorded" in why, (s["stage"], why))
check("missing COMMIT: nothing synced or pushed",
      f.head(j32) == head and f.origin_head(s["branch"]) == head and not merge_checks(f, j32).exists(),
      (head, f.head(j32), f.origin_head(s["branch"])))
j33 = f.to_review(ticket(33, "No evidence in review"), "No evidence in review", "evidence2.txt")
drop_commit_line(f, j33)
r = f.job("advance", j33, "approve", ok=False)
check("missing COMMIT in review: approve refuses and points at needs-human", r.returncode != 0 and f.state(j33)["stage"] == "review"
      and "has no gated commit" in r.stderr and f"advance {j33} needs-human" in r.stderr, r.stderr)
f.job("advance", j33, "needs-human")
check("missing COMMIT in review: needs-human takes it, with every review PASS",
      f.state(j33)["stage"] == "needs-human" and "has no gated commit" in decision(f, j33), decision(f, j33))

# `job merge` killed while its merge gate runs leaves the job in merging, HEAD at the factory's own sync
# merge. Running it again accepts that commit and nothing else.
hold, reached, checks_sh = f.work / "hold-merge-gate", f.work / "merge-gate-reached", f.repo / "factory/checks.sh"
plain_checks = checks_sh.read_text()
checks_sh.write_text(plain_checks + f'if [ -f "{hold}" ]; then touch "{reached}"; sleep 600; fi\n')
def merge_killed_at_gate(jid):
    hold.write_text("")
    p = subprocess.Popen([str(f.repo / "factory/bin/job"), "merge", jid], env=f.env, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    deadline = time.monotonic() + 120
    while not reached.exists() and p.poll() is None and time.monotonic() < deadline:
        time.sleep(0.05)
    os.killpg(p.pid, signal.SIGKILL); p.wait()  # the job, its gate and the checks script
    got_there = reached.exists()
    hold.unlink(); reached.unlink(missing_ok=True)
    return got_there
j34 = f.to_handoff_ready(ticket(34, "Interrupted"), "Interrupted", "interrupted.txt")
f.team_commit_on_main("team6.txt")
got_there = merge_killed_at_gate(j34)
s, gated = f.state(j34), f.gated(j34)
check("merge killed during its gate: still merging, the sync merge recorded before the gate ran, nothing pushed",
      got_there and s["stage"] == "merging" and f.head(j34) != gated
      and s.get("merge_sync") == {"round": 1, "gated": gated, "head": f.head(j34)} and f.origin_head(s["branch"]) == gated,
      (got_there, s["stage"], s.get("merge_sync"), f.head(j34), gated))
r = f.job("merge", j34)
s = f.state(j34)
check("re-run: the factory's own sync merge is accepted, gated and pushed; job handed off",
      s["stage"] == "handoff" and s["pushed_head"] == s["merge_sync"]["head"] == f.head(j34) == f.origin_head(s["branch"])
      and header_commit(merge_checks(f, j34)) == s["pushed_head"], (s["stage"], r.stdout, r.stderr, decision(f, j34)))
j35 = f.to_handoff_ready(ticket(35, "Interrupted, then changed"), "Interrupted, then changed", "interrupted2.txt")
f.team_commit_on_main("team7.txt")
got_there = merge_killed_at_gate(j35)
gated, sync_merge, stray = f.gated(j35), f.head(j35), f.commit(j35, "ontop.txt")
r = f.job("merge", j35)
s, why = f.state(j35), decision(f, j35)
check("re-run with a commit on top of the sync merge: needs-human, both commits named, nothing pushed",
      got_there and s["stage"] == "needs-human" and gated in why and stray in why and f.head(j35) == stray
      and s["merge_sync"]["head"] == sync_merge and f.origin_head(s["branch"]) == gated and not merge_checks(f, j35).exists(),
      (got_there, s["stage"], why, r.stdout, r.stderr))
checks_sh.write_text(plain_checks)

# A commit made after the gate, while the reviews run: approve refuses, needs-human is the way out.
j36 = f.to_review(ticket(36, "Commit in review"), "Commit in review", "inreview.txt")
gated, stray = f.gated(j36), f.commit(j36, "inreview2.txt")
r = f.job("advance", j36, "approve", ok=False)
check("commit after the gate, in review: approve refuses, naming both commits",
      r.returncode != 0 and f.state(j36)["stage"] == "review" and gated in r.stderr and stray in r.stderr
      and f"advance {j36} needs-human" in r.stderr, r.stderr)
f.job("advance", j36, "needs-human")
why = decision(f, j36)
check("commit after the gate, in review: needs-human takes it (every review PASS, round 1), decision.md names both commits",
      f.state(j36)["stage"] == "needs-human" and gated in why and stray in why, why)
f.job("feedback", j36, stdin="Keep the extra commit and review it.\n")
check("commit after the gate, in review: feedback sends it to build for round 2",
      f.state(j36)["stage"] == "build" and f.state(j36)["round"] == 2, (f.state(j36)["stage"], f.state(j36)["round"]))
reviewers = {p.name: p.read_text().split("---")[1] for p in (f.repo / ".claude/agents").glob("reviewer-*.md")}
check("no reviewer's frontmatter names a model: config.json review_routing sets it", len(reviewers) >= 4
      and not [n for n, fm in reviewers.items() if "\nmodel:" in fm], reviewers.keys())
srv.shutdown()

# ================= github mode + GitHub Issues (unchanged behaviour) =================
print("--- github mode + GitHub Issues")
def gh_cfg(cfg):
    cfg["tracker"] = {"type": "github"}; cfg["codehost"] = {"type": "github"}
ghdir = workdir("fake-gh"); gstate = ghdir / "gh_state.json"; glog = ghdir / "gh_log.jsonl"
gstate.write_text(json.dumps({"issues": {n: {"title": t, "body": "b", "author": "alice", "labels": ["factory"],
    "state": "OPEN", "comments": []} for n, t in (("21", "Add subtract"), ("22", "Blocked one"), ("23", "Clash"),
                                                    ("24", "Late commit"), ("25", "Moved head"))}}))
glog.write_text("")
g = Factory("github-mode", gh_cfg, {"PATH": f"{FAKE_BIN}{os.pathsep}{os.environ['PATH']}", "FAKE_GH_STATE": str(gstate), "FAKE_GH_LOG": str(glog)})
j21 = g.to_handoff_ready("21", "Add a subtract function", "subtract.txt")
st = json.loads(gstate.read_text())
pr = st["prs"].get("100")
check("build → gate opens the draft PR (no longer the builder's job)",
      pr and pr["draft"] and pr["head"] == g.state(j21)["branch"] and pr["base"] == "main"
      and pr["title"] == "Add a subtract function" and pr["body"].startswith("Closes #21\n\n- adds subtract.txt")
      and g.state(j21)["pr"] == 100, pr)
r = g.job("merge", j21)
st = json.loads(gstate.read_text())
check("APPROVE → PR marked ready and merged with --merge, job merged",
      st["prs"]["100"]["state"] == "MERGED" and st["prs"]["100"]["method"] == "--merge" and g.state(j21)["stage"] == "merged",
      (st["prs"]["100"], r.stdout, r.stderr))
calls = [json.loads(l) for l in glog.read_text().splitlines()]
check("the merge asked GitHub for the pushed head only (--match-head-commit), which is the gated commit here",
      [c for c in calls if c[:2] == ["pr", "merge"]] == [["pr", "merge", "100", "--merge", "--match-head-commit", g.state(j21)["pushed_head"]]]
      and g.state(j21)["pushed_head"] == g.gated(j21), [c for c in calls if c[:2] == ["pr", "merge"]])
check("no issue comment for the merge on GitHub (Closes #n does it)",
      not any(c[:2] == ["issue", "close"] for c in calls), [c for c in calls if c[0] == "issue"])

# A PR the builder already opened (older builder prompt) is reused, not duplicated.
jid = g.job("create", "22").stdout.strip(); d = g.dir(jid)
(d / "intake.md").write_text("DECISION: ACCEPT\nRISK: low\nSURFACES: none\nRESCOPED: no\n\n## Summary\n- ok\n")
g.bin("route", jid); g.job("advance", jid, "spec"); (d / "spec.md").write_text("# Blocked one\n"); g.job("advance", jid, "build")
g.commit_and_push(jid, "b.txt", "b\n")
st = json.loads(gstate.read_text())
st["prs"]["200"] = {"head": g.state(jid)["branch"], "base": "main", "title": "old", "body": "", "draft": True,
                    "state": "OPEN", "comments": [], "url": "https://github.com/o/r/pull/200"}
gstate.write_text(json.dumps(st))
(d / "build.md").write_text("STATUS: READY\n\n## Summary\n- b\n")
g.job("advance", jid, "gate")
check("existing PR reused", g.state(jid)["pr"] == 200 and len(json.loads(gstate.read_text())["prs"]) == 2, g.state(jid)["pr"])
# Escalate: needs-human marks the PR ready and comments on it.
g.bin("gate", jid); g.job("advance", jid, "review")
g.pass_reviews(jid); g.job("sync", jid); g.job("advance", jid, "approve")
(d / "decision.md").write_text("ESCALATE\n\n## Summary\n- needs a product call\n")
g.job("advance", jid, "needs-human")
st = json.loads(gstate.read_text())
check("ESCALATE: PR 200 ready, decision commented, issue labeled",
      not st["prs"]["200"]["draft"] and "needs a product call" in st["prs"]["200"]["comments"][-1]
      and "factory:needs-human" in st["issues"]["22"]["labels"], st["prs"]["200"])
r = g.job("queue")
check("queue: needs-human row points at the PR", f"merge PR #200, or give feedback" in r.stdout, r.stdout)

# A merge that can't sync with main escalates on the PR (it used to refuse: "only git mode hands a branch over").
j23 = g.to_handoff_ready("23", "Clash on GitHub", "gclash.txt")
g.team_commit_on_main("gclash.txt")
r = g.job("merge", j23)
st = json.loads(gstate.read_text())
pr23 = st["prs"][str(g.state(j23)["pr"])]
check("github merge conflict: needs-human, decision on the PR, PR not merged",
      g.state(j23)["stage"] == "needs-human" and pr23["state"] == "OPEN"
      and "conflicts with main in: gclash.txt" in pr23["comments"][-1], (r.stdout, r.stderr, pr23))

# A commit made after approval never reaches GitHub: no sync, no push, no merge.
merge_calls = lambda pr: [c for c in (json.loads(l) for l in glog.read_text().splitlines()) if c[:3] == ["pr", "merge", str(pr)]]
j24 = g.to_handoff_ready("24", "Late commit on GitHub", "glate.txt")
gated, stray = g.gated(j24), g.commit(j24, "glate2.txt")
r = g.job("merge", j24)
s, why = g.state(j24), decision(g, j24)
check("github, commit after approval: needs-human, decision.md names both commits, PR open and never asked to merge",
      s["stage"] == "needs-human" and gated in why and stray in why
      and json.loads(gstate.read_text())["prs"][str(s["pr"])]["state"] == "OPEN" and not merge_calls(s["pr"]),
      (s["stage"], why, merge_calls(s["pr"]), r.stdout, r.stderr))
check("github, commit after approval: no sync merge, origin still at the gated commit, no merge gate",
      g.head(j24) == stray and g.origin_head(s["branch"]) == gated and not merge_checks(g, j24).exists(),
      (g.head(j24), g.origin_head(s["branch"])))

# Someone pushes to the PR's branch after the factory's push: GitHub refuses the merge.
j25 = g.to_handoff_ready("25", "Moved head", "gmoved.txt")
st = json.loads(gstate.read_text())
st["push_before_merge"] = str(g.state(j25)["pr"])
gstate.write_text(json.dumps(st))
r = g.job("merge", j25)
s = g.state(j25)
pr25 = json.loads(gstate.read_text())["prs"][str(s["pr"])]
check("github, PR head moved after the factory's push: needs-human, PR open, the merge asked for the pushed head only",
      s["stage"] == "needs-human" and pr25["state"] == "OPEN" and "Head branch was modified" in decision(g, j25)
      and merge_calls(s["pr"]) == [["pr", "merge", str(s["pr"]), "--merge", "--match-head-commit", s["pushed_head"]]]
      and g.origin_head(s["branch"]) != s["pushed_head"] == g.gated(j25),
      (s["stage"], pr25, merge_calls(s["pr"]), r.stdout, r.stderr))

check.finish()
