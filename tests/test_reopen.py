"""Reopened tickets, end to end. A ticket whose job finished (merged or delivered)
and that QA reopens gets a new job linked to the old one; a ticket that was
built outside the factory and reopened gets a job told so. Jira in git mode
with a fake Jira and a teammate's clone that merges, and GitHub Issues with a
fake `gh`."""
import json, os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import FAKE_BIN, LIB, Checks, minimal_path, workdir
import fake_jira as fj
from pipeline import Factory
sys.path.insert(0, str(LIB))
import tracker
from tracker import adf_to_text as adf_text

check = Checks()
adf = lambda t: {"type": "doc", "version": 1, "content": [{"type": "paragraph", "content": [{"type": "text", "text": t}]}]}

# ---- timestamps and reopened_after, directly
ts = tracker.parse_time
check("parse_time reads Jira's colonless offset and job.json's Z",
      ts("2026-11-30T13:22:40.984-0800") == ts("2026-11-30T21:22:40.984Z") and ts("nonsense") is None and ts(None) is None)
job = {"started": "2026-11-30T21:00:00Z"}
check("reopened_after: a reopen after the job started is news",
      tracker.reopened_after(job, {"at": "2026-11-30T13:22:40.984-0800"}) is not None)
check("reopened_after: one before it started isn't",
      tracker.reopened_after(job, {"at": "2026-11-30T12:59:59.000-0800"}) is None)
check("reopened_after: the reopen a job was started for isn't, even in the same second",
      tracker.reopened_after(dict(job, reopened={"at": "2026-11-30T21:00:00.400+0000"}),
                             {"at": "2026-11-30T21:00:00.400+0000"}) is None)
check("reopened_after: nor is the factory's own move back into Reopened when it rejected the job",
      tracker.reopened_after(dict(job, put_back={"at": "2026-11-30T22:00:00.000+0000"}),
                             {"at": "2026-11-30T22:00:00.000+0000"}) is None)
check("reopened_after: no reopen, or no time, is nothing",
      tracker.reopened_after(job, None) is None and tracker.reopened_after(job, {"at": None}) is None)

# ================= Jira, git mode ==================
print("--- Jira + git mode")
srv = fj.serve()
I = fj.STATE["issues"]
I.clear()
fj.STATE["next"] = 100
def jira_git(cfg):
    cfg["tracker"] = {"type": "jira", "site": f"http://127.0.0.1:{srv.server_port}", "project": "PROJ",
                      "ready_status": "Sprint Ready", "start_status": "In Progress", "merged_status": "QA Ready",
                      "reopened_status": "Reopened", "trusted_commenters": ["Dee Bea"]}
    cfg["codehost"] = {"type": "git"}
    cfg["branch_format"] = "feature/{issue}"  # no {id}: a reopen must still get its own branch
f = Factory("reopen-jira", jira_git, {"JIRA_EMAIL": "bot@example.com", "JIRA_API_TOKEN": "secret-token",
                                      "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1", "PATH": minimal_path()})
QA, STRANGER = fj.TEAMMATE, fj.STRANGER
def comment(key, who, text):
    I[key]["comments"].append({"id": str(len(I[key]["comments"]) + 1), "author": who, "created": fj.stamp(), "body": adf(text)})
def ticket(key, title, status="Sprint Ready"):
    I[key] = {"summary": title, "labels": ["factory"], "status": status, "description": adf(f"{title}, please."), "comments": []}

r = f.job("check-tracker")
check("check-tracker: reopened_status exists, and the queue takes Reopened tickets",
      "reopened_status: 'Reopened' exists" in r.stdout and 'status in ("Sprint Ready", "In Progress", "Reopened")' in r.stdout,
      r.stdout + r.stderr)

# A ticket the team built by hand, Done, then reopened by QA with a comment saying why (CASS-1385's story).
ticket("PROJ-40", "Apply partial payments once", status="Done")
comment("PROJ-40", QA, "AC8 not working: the item goes to Pending instead of Released when Profiles fails.")
comment("PROJ-40", STRANGER, "+1, seeing this too")
r = f.job("queue")
check("a Done ticket isn't in the queue", "PROJ-40" not in r.stdout, r.stdout)
fj.move("PROJ-40", "Reopened", who=fj.REPORTER)
r = f.job("queue")
check("reopened outside the factory: queue lists it as new", "new\tPROJ-40\t-\t-\tApply partial payments once" in r.stdout, r.stdout)
r = f.job("create", "PROJ-40")
j40 = r.stdout.strip()
s = f.state(j40)
md = (f.dir(j40) / "issue.md").read_text()
check("create: job.json records the reopen, and no earlier job",
      s["reopened"]["from"] == "Done" and s["reopened"]["by"] == "Jane Reporter" and s["reopened"]["at"]
      and "reopen_of" not in s and s["branch"] == "feature/PROJ-40", s)
check("issue.md: reopened, done outside the factory, scope to what's still wrong",
      "This ticket was reopened on " in md and "by Jane Reporter (it was Done)" in md
      and "outside the factory" in md and "don't build the ticket again" in md, md)
check("issue.md: QA's comment is in (trusted_commenters, by display name)", "AC8 not working" in md and "@Dee Bea" in md, md)
check("issue.md: the stranger's comment stays out, and is named as left out",
      "+1, seeing this too" not in md and "left out: Random Person (1)" in md, md)
check("create warns about the left-out commenter", "Random Person" in r.stderr and "trusted_commenters" in r.stderr, r.stderr)
(f.dir(j40) / "intake.md").write_text("DECISION: ACCEPT\nRISK: medium\nSURFACES: none\nRESCOPED: yes\n\n## Summary\n- fix AC8\n\n## Scope\nAC8.\n")
f.bin("route", j40)
f.job("advance", j40, "spec")
check("ACCEPT moves the reopened ticket to In Progress", I["PROJ-40"]["status"] == "In Progress", I["PROJ-40"]["status"])
(f.dir(j40) / "spec.md").write_text("# Fix AC8\n")
f.job("advance", j40, "build")
(f.dir(j40) / "build.md").write_text("STATUS: BLOCKED\n\n## Blocked\nNeeds a call.\n")
f.job("advance", j40, "needs-human")
fj.TRANSITIONS["In Progress"].append("Reopened")
r = f.job("reject", j40, stdin="The team will take this one.\n")
fj.TRANSITIONS["In Progress"].remove("Reopened")
check("rejecting a started reopen job puts the ticket back in Reopened, not Sprint Ready",
      I["PROJ-40"]["status"] == "Reopened" and "warning" not in r.stderr, (I["PROJ-40"]["status"], r.stderr))
ticket("PROJ-44", "Reject without a way back", status="Reopened")
j44 = f.job("create", "PROJ-44").stdout.strip()
(f.dir(j44) / "intake.md").write_text("DECISION: ACCEPT\nRISK: low\nSURFACES: none\nRESCOPED: no\n\n## Summary\n- ok\n\n## Scope\nX.\n")
f.bin("route", j44)
f.job("advance", j44, "spec")
(f.dir(j44) / "spec.md").write_text("# X\n")
f.job("advance", j44, "build")
(f.dir(j44) / "build.md").write_text("STATUS: BLOCKED\n\n## Blocked\nNeeds a call.\n")
f.job("advance", j44, "needs-human")
r = f.job("reject", j44, stdin="Not now.\n")
check("no move from In Progress back to Reopened: it goes to Sprint Ready instead, without a warning",
      I["PROJ-44"]["status"] == "Sprint Ready" and "warning" not in r.stderr, (I["PROJ-44"]["status"], r.stderr))

# A ticket the factory built and merged, then QA reopens it.
ticket("PROJ-41", "Add a greeting")
j41 = f.to_handoff_ready("PROJ-41", "Add a greeting", "greeting.txt")
f.job("merge", j41)
f.team_merge(f.state(j41)["branch"], "no-ff")
f.job("queue")
s41 = f.state(j41)
check("the first job merged, ticket to QA Ready", s41["stage"] == "merged" and I["PROJ-41"]["status"] == "QA Ready",
      (s41["stage"], I["PROJ-41"]["status"]))
r = f.job("create", "PROJ-41", ok=False)
check("create refuses a second job while the ticket isn't reopened",
      r.returncode != 0 and f"already has job {j41} (merged)" in r.stderr and "moved to Reopened" in r.stderr, r.stderr)
comment("PROJ-41", QA, "The greeting is missing its exclamation mark.")
fj.move("PROJ-41", "Reopened", who=QA)
r = f.job("queue")
check("queue: the reopened ticket is new again, naming the finished job",
      f"new\tPROJ-41\t-\t-\treopened after {j41} was merged: Add a greeting" in r.stdout, r.stdout)
j41b = f.to_handoff_ready("PROJ-41", "Add the exclamation mark", "greeting2.txt")
s = f.state(j41b)
md = (f.dir(j41b) / "issue.md").read_text()
check("the reopen is a new job, linked to the old one, with its own branch",
      j41b != j41 and s["reopen_of"] == j41 and s["reopened"]["by"] == "Dee Bea" and s["reopened"]["from"] == "QA Ready"
      and s["branch"] == "feature/PROJ-41-reopen-1", s)
check("issue.md: names the earlier job, how it shipped, and where its files are",
      f"after the factory's job {j41} had finished it: merged, through branch `feature/PROJ-41`" in md
      and f"{f.dir(j41).as_posix()}/" in md and "exclamation mark" in md, md)
check("the old job stays merged, untouched", f.state(j41)["stage"] == "merged" and f.state(j41)["ended"] == s41["ended"])
check("the new branch starts from main, with the first job's change in it",
      (Path(s["worktree"]) / "greeting.txt").exists())
r = f.job("header", "PROJ-41")
check("an issue key means its latest job", f"Job: {j41b}." in r.stdout, r.stdout)
r = f.job("summary")
check("summary lists both jobs for the issue", j41 in r.stdout and j41b in r.stdout, r.stdout)
f.job("merge", j41b)
f.team_merge(s["branch"], "no-ff")
f.job("queue")
check("the reopen job merges like any other: QA Ready again", f.state(j41b)["stage"] == "merged"
      and I["PROJ-41"]["status"] == "QA Ready", (f.state(j41b)["stage"], I["PROJ-41"]["status"]))
r = f.job("queue")
check("and isn't picked up again: no new job for an old reopen", "PROJ-41" not in r.stdout, r.stdout)
fj.move("PROJ-41", "Reopened", who=QA)
r = f.job("queue")
check("a second reopen starts a third job", f"new\tPROJ-41\t-\t-\treopened after {j41b} was merged" in r.stdout, r.stdout)
r = f.job("create", "PROJ-41")
check("third job: linked to the second, branch numbered", f.state(r.stdout.strip())["reopen_of"] == j41b
      and f.state(r.stdout.strip())["branch"] == "feature/PROJ-41-reopen-2", f.state(r.stdout.strip()))

# Handed off, squash-merged by the team (git can't see it), moved to QA by hand, reopened.
ticket("PROJ-42", "Squash and reopen")
j42 = f.to_handoff_ready("PROJ-42", "Squash and reopen", "squash.txt")
f.commit_and_push(j42, "squash2.txt", "second\n")  # two commits squashed into one: git can't trace it
f.job("merge", j42)
f.team_merge(f.state(j42)["branch"], "squash")
fj.move("PROJ-42", "QA Ready")
comment("PROJ-42", QA, "Fails on an empty name.")
fj.move("PROJ-42", "Reopened", who=QA)
r = f.job("queue")
check("reopened while handed off: a wait row that says what to do",
      f"wait\tPROJ-42\t{j42}\thandoff\treopened while handed off: if its PR merged, `job merged {j42}`" in r.stdout, r.stdout)
f.job("merged", j42)
c = adf_text(I["PROJ-42"]["comments"][-1]["body"])
check("marking it merged leaves the ticket in Reopened, and says why",
      f.state(j42)["stage"] == "merged" and I["PROJ-42"]["status"] == "Reopened"
      and "stays in Reopened" in c and "as a new job" in c, (I["PROJ-42"]["status"], c))
r = f.job("queue")
check("then the reopen is new work", f"new\tPROJ-42\t-\t-\treopened after {j42} was merged" in r.stdout, r.stdout)

# The same race, but the factory notices the merge itself (a no-ff merge) on the queue run.
ticket("PROJ-43", "Merge and reopen")
j43 = f.to_handoff_ready("PROJ-43", "Merge and reopen", "merge.txt")
f.job("merge", j43)
f.team_merge(f.state(j43)["branch"], "no-ff")
fj.move("PROJ-43", "QA Ready")
fj.move("PROJ-43", "Reopened", who=QA)
r = f.job("queue")
check("merge noticed after QA reopened: job merged, ticket stays Reopened, reopen is new work",
      f.state(j43)["stage"] == "merged" and I["PROJ-43"]["status"] == "Reopened"
      and f"new\tPROJ-43\t-\t-\treopened after {j43} was merged" in r.stdout, (I["PROJ-43"]["status"], r.stdout))

# After a rejected job. PROJ-40's reopen job was rejected ("the team will take it"), which pulled the
# label and put the ticket back in Reopened. Labeling it again doesn't restart that same reopen...
I["PROJ-40"]["labels"].append("factory")
r = f.job("queue")
check("rejected, relabeled, not reopened again: skipped, and the note says how to retry",
      f"skip\tPROJ-40\t{j40}\trejected\trejected; to retry, reopen the ticket or delete factory/jobs/{j40}" in r.stdout,
      r.stdout)
r = f.job("create", "PROJ-40", ok=False)
check("...and create refuses it", r.returncode != 0 and "only once the ticket is reopened" in r.stderr, r.stderr)
# ...but QA retesting and reopening it again does.
fj.move("PROJ-40", "QA Ready")
comment("PROJ-40", QA, "Retested AC8 with a released order: the item is still left Pending.")
fj.move("PROJ-40", "Reopened", who=QA)
r = f.job("queue")
check("reopened after the rejection: new again, naming the rejected job",
      f"new\tPROJ-40\t-\t-\treopened after {j40} was rejected: Apply partial payments once" in r.stdout, r.stdout)
j40b = f.job("create", "PROJ-40").stdout.strip()
s, md = f.state(j40b), (f.dir(j40b) / "issue.md").read_text()
check("the new job links the rejected one and records the new reopen",
      s["reopen_of"] == j40 and s["reopened"]["by"] == "Dee Bea" and s["reopened"]["from"] == "QA Ready", s)
check("issue.md: rejected, nothing merged, where its findings are, and the work before it came from outside",
      f"after the factory's job {j40} on it was rejected; nothing from that job was merged" in md
      and "rejection.md says why it was rejected, and intake.md, spec.md, build.md what it found" in md
      and f"Job {j40} was itself for a reopen" in md and "by people outside the factory" in md
      and "still left Pending" in md, md)
# A ticket that was never built: rejected at intake, later closed and reopened, and labeled again.
ticket("PROJ-45", "Not this quarter")
j45 = f.job("create", "PROJ-45").stdout.strip()
(f.dir(j45) / "intake.md").write_text("DECISION: REJECT\nRISK: low\nSURFACES: none\nRESCOPED: no\n\n## Summary\n- later\n\n## Why\nNot now.\n")
f.job("advance", j45, "rejected")
check("intake REJECT pulls the label", "factory" not in I["PROJ-45"]["labels"], I["PROJ-45"]["labels"])
fj.move("PROJ-45", "Done")
fj.move("PROJ-45", "Reopened", who=fj.REPORTER)
I["PROJ-45"]["labels"].append("factory")
j45b = f.job("create", "PROJ-45").stdout.strip()
md = (f.dir(j45b) / "issue.md").read_text()
check("never built, rejected at intake, reopened: a new job told intake.md says why, not that work exists",
      f.state(j45b)["reopen_of"] == j45 and "intake.md says why it was rejected." in md
      and "Scope this job with that rejection in mind" in md and "itself for a reopen" not in md, md)
srv.shutdown()

# ================= GitHub Issues + PRs ==================
print("--- GitHub Issues + PRs")
def gh_cfg(cfg):
    cfg["tracker"] = {"type": "github"}; cfg["codehost"] = {"type": "github"}
ghdir = workdir("reopen-gh"); gstate = ghdir / "gh_state.json"; glog = ghdir / "gh_log.jsonl"
gstate.write_text(json.dumps({"issues": {n: {"title": t, "body": "b", "author": "alice", "labels": ["factory"],
    "state": "OPEN", "comments": []} for n, t in (("51", "Add subtract"), ("52", "Never closed"), ("53", "Built by hand"))}}))
glog.write_text("")
g = Factory("reopen-github", gh_cfg, {"PATH": f"{FAKE_BIN}{os.pathsep}{os.environ['PATH']}",
                                      "FAKE_GH_STATE": str(gstate), "FAKE_GH_LOG": str(glog)})
def gh_issue(n, **kw):
    st = json.loads(gstate.read_text()); st["issues"][n].update(kw); gstate.write_text(json.dumps(st))
def gh_reopen(n, who="qa-person"):
    st = json.loads(gstate.read_text()); i = st["issues"][n]
    i.update(state="OPEN", stateReason="REOPENED")
    i.setdefault("events", []).append({"event": "reopened", "created_at": fj.stamp(), "actor": {"login": who}})
    gstate.write_text(json.dumps(st))

j51 = g.to_handoff_ready("51", "Add a subtract function", "subtract.txt")
g.job("merge", j51)
gh_issue("51", state="CLOSED", stateReason="COMPLETED")  # what `Closes #51` does when the PR merges
check("GitHub: merged, and the closed issue is out of the queue",
      g.state(j51)["stage"] == "merged" and "\t51\t" not in g.job("queue").stdout)
gh_reopen("51")
r = g.job("queue")
check("GitHub: a reopened issue whose job merged is new again", f"new\t51\t-\t-\treopened after {j51} was merged" in r.stdout, r.stdout)
r = g.job("create", "51")
j51b = r.stdout.strip()
s = g.state(j51b)
check("GitHub: new job linked to the merged one, its own branch",
      s["reopen_of"] == j51 and s["reopened"]["by"] == "qa-person" and s["branch"] == f"factory/{j51b}", s)
check("GitHub: issue.md says it was reopened after the earlier job",
      f"after the factory's job {j51} had finished it: merged, through PR #100" in (g.dir(j51b) / "issue.md").read_text())

# A merged job's issue that stayed open (its PR targeted a non-default branch, so `Closes` didn't fire) isn't a reopen.
j52 = g.to_handoff_ready("52", "Never closed", "never.txt")
g.job("merge", j52)
r = g.job("queue")
check("GitHub: merged but never closed or reopened: skipped, no new job",
      f"skip\t52\t{j52}\tmerged" in r.stdout and "new\t52" not in r.stdout, r.stdout)
r = g.job("create", "52", ok=False)
check("GitHub: create refuses it too", r.returncode != 0 and "only once the ticket is reopened" in r.stderr, r.stderr)

# Closed by a person's own PR, then reopened and labeled: a job told it was reopened.
gh_issue("53", state="CLOSED", stateReason="COMPLETED")
gh_reopen("53", who="bob")
r = g.job("create", "53")
md = (g.dir(r.stdout.strip()) / "issue.md").read_text()
check("GitHub: reopened outside the factory: the note says so",
      "This ticket was reopened on " in md and "by bob (it was closed)" in md and "outside the factory" in md, md)

check.finish()
