"""Jira with `tracker.subtasks`: each job is tracked on a sub-task of its issue.

Intake's NEEDS-INFO and REJECT stay on the issue; from intake's ACCEPT on, every
comment, label, status move and attachment goes on the sub-task, whose key the
PR title and the branch use, and the issue is left alone. Covers check-tracker,
the queue (which never takes the factory's own sub-tasks for new work),
needs-human, feedback from the sub-task, rejection (the sub-task closes), the
handoff and merge (the sub-task moves to QA Ready), a files job (QA Ready at
handoff, delivered once the sub-task closes), and a workspace issue whose other
repos' parts become sibling sub-tasks."""
import json, os, shutil, subprocess, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import BASE_ENV, LIB, REPO, Checks, minimal_path, workdir
import fake_jira as fj
from pipeline import Factory
sys.path.insert(0, str(LIB))
from tracker import adf_to_text

check = Checks()
srv = fj.serve()
I = fj.STATE["issues"]
I.clear()
fj.STATE["next"] = 100
JIRA_ENV = {"JIRA_EMAIL": "bot@example.com", "JIRA_API_TOKEN": "secret-token", "NO_PROXY": "127.0.0.1",
            "no_proxy": "127.0.0.1", "PATH": minimal_path()}
TRACKER = {"type": "jira", "site": f"http://127.0.0.1:{srv.server_port}", "project": "PROJ",
           "ready_status": "Sprint Ready", "start_status": "In Progress", "merged_status": "QA Ready",
           "subtasks": {}}
desc = {"type": "doc", "version": 1, "content": [{"type": "paragraph", "content": [{"type": "text", "text": "x"}]}]}


def ticket(key, title, labels=("factory",)):
    I[key] = {"summary": title, "labels": list(labels), "status": "Sprint Ready", "description": desc, "comments": []}


def comment(key, who, text):
    I[key]["comments"].append({"id": str(len(I[key]["comments"]) + 1), "author": who, "created": fj.stamp(),
                               "body": {"type": "doc", "version": 1, "content": [
                                   {"type": "paragraph", "content": [{"type": "text", "text": text}]}]}})


def last(key):
    return adf_to_text(I[key]["comments"][-1]["body"]) if I[key]["comments"] else ""


def subtasks_of(key):
    return [k for k, v in I.items() if v.get("parent") == key]


# ================= one repo, git mode ==================
print("--- one repo")


def patch(cfg):
    cfg["tracker"] = dict(TRACKER)
    cfg["codehost"] = {"type": "git"}
    cfg["branch_format"] = "dev_{issue}_{slug}"


f = Factory("jira-subtasks", patch, JIRA_ENV)
r = f.job("check-tracker")
check("check-tracker: the sub-task type and its four statuses exist",
      "subtasks: each job is tracked on a Sub-task: To Do → In Progress → QA Ready → Closed" in r.stdout, r.stdout)
check("check-tracker: the queue takes issues and sub-tasks each in their own statuses",
      'issuetype not in subTaskIssueTypes() AND status in ("Sprint Ready", "In Progress")' in r.stdout
      and 'issuetype in subTaskIssueTypes() AND status in ("To Do", "In Progress")' in r.stdout, r.stdout)
cfg_path = f.repo / "factory/config.json"
good = cfg_path.read_text()
for bad, want in (({"issue_type": "Subtask"}, "no issue type named 'Subtask'"),
                  ({"closed_status": "Done"}, "subtasks.closed_status: Sub-task in PROJ has no status named 'Done'")):
    cfg_path.write_text(json.dumps(dict(f.cfg, tracker=dict(TRACKER, subtasks=bad))))
    r = f.job("check-tracker", ok=False)
    check(f"check-tracker catches a wrong {next(iter(bad))}", r.returncode != 0 and want in r.stderr, r.stderr)
cfg_path.write_text(good)

# --- NEEDS-INFO stays on the issue: there's no sub-task yet
ticket("PROJ-1", "Add a dark mode toggle")
j1 = f.job("create", "PROJ-1").stdout.strip(); d1 = f.dir(j1)
(d1 / "intake.md").write_text("DECISION: NEEDS-INFO\nRISK: low\nSURFACES: none\nRESCOPED: no\n\n"
                              "## Summary\n- unclear\n\n## Questions\n1. Header or settings?\n")
f.job("advance", j1, "needs-info")
check("NEEDS-INFO: the question and the label go on the issue; no sub-task",
      "Header or settings?" in last("PROJ-1") and "factory:needs-info" in I["PROJ-1"]["labels"]
      and not subtasks_of("PROJ-1"), (I["PROJ-1"]["labels"], subtasks_of("PROJ-1")))
comment("PROJ-1", fj.REPORTER, "In the header.")
r = f.job("queue")
check("the reporter's answer on the issue resumes the job", f"resume\tPROJ-1\t{j1}\tneeds-info\tauthor replied" in r.stdout, r.stdout)
f.job("advance", j1, "intake")

# --- ACCEPT opens the sub-task; the issue is left alone from here on
(d1 / "intake.md").write_text("DECISION: ACCEPT\nRISK: low\nSURFACES: none\nRESCOPED: no\n\n"
                              "## Summary\n- ok\n\n## Scope\nBuild the toggle in the header.\n\n## Why\nFits.\n")
f.bin("route", j1)
parent_comments = len(I["PROJ-1"]["comments"])
r = f.job("advance", j1, "spec")
subs = subtasks_of("PROJ-1")
check("ACCEPT: one sub-task, filed under the issue", len(subs) == 1 and "warning" not in r.stderr, (subs, r.stderr))
sub1 = subs[0]
s = f.state(j1)
check("the sub-task: the issue's title, labeled factory, moved To Do → In Progress",
      I[sub1]["summary"] == "Add a dark mode toggle" and I[sub1]["labels"] == ["factory"]
      and I[sub1]["status"] == "In Progress", I[sub1])
desc1 = adf_to_text(I[sub1]["description"])
check("the sub-task's description links the issue and holds intake's scope",
      "PROJ-1" in desc1 and "Build the toggle in the header." in desc1 and "Fits." not in desc1, desc1)
check("ACCEPT comment on the sub-task, not the issue",
      "Factory intake: ACCEPT" in last(sub1) and len(I["PROJ-1"]["comments"]) == parent_comments, last(sub1))
check("the issue is untouched: still Sprint Ready, labels as before",
      I["PROJ-1"]["status"] == "Sprint Ready" and I["PROJ-1"]["labels"] == ["factory"], I["PROJ-1"])
check("job.json: tracked on the sub-task, PR title and Jira link use its key",
      s["ticket"] == sub1 and s["parent"] == "PROJ-1" and s["issue"] == "PROJ-1"
      and s["pr_title_prefix"] == f"{sub1}: " and f"[{sub1}]" in s["pr_link_line"], s)
check("the branch is named for the sub-task, and the worktree is on it",
      s["branch"].startswith(f"dev_{sub1}_") and f.git("rev-parse", "--abbrev-ref", "HEAD", cwd=s["worktree"]).strip() == s["branch"],
      s["branch"])
check("header names the issue and the sub-task", f"Issue: PROJ-1. Tracked on: {sub1}." in f.job("header", j1).stdout)
r = f.job("queue")
check("queue: the job resumes under its issue; its sub-task isn't new work",
      f"resume\tPROJ-1\t{j1}\tspec" in r.stdout and sub1 not in r.stdout, r.stdout)
r = f.job("create", sub1, ok=False)
check("create refuses the factory's own sub-task", r.returncode != 0 and f"the sub-task job {j1} is tracked on" in r.stderr, r.stderr)

# --- build to handoff: the handoff is on the sub-task
(d1 / "spec.md").write_text("# Dark mode toggle\n")
f.job("advance", j1, "build")
f.commit_and_push(j1, "toggle.txt", "on\n")
(d1 / "build.md").write_text("STATUS: READY\n\n## Summary\n- adds the toggle\n")
f.job("advance", j1, "gate")
assert "GATE: PASS" in f.bin("gate", j1, ok=False).stdout
f.job("advance", j1, "review"); f.pass_reviews(j1); f.job("sync", j1); f.job("advance", j1, "approve")
(d1 / "decision.md").write_text("APPROVE\n\n## Summary\n- meets the spec\n\n## Why\nGood.\n")
r = f.job("merge", j1)
c = last(sub1)
check("handoff: on the sub-task, with its key in the suggested PR title and the QA Ready note",
      f.state(j1)["stage"] == "handoff" and "ready for a pull request" in c
      and f"Suggested title: {sub1}: Dark mode toggle" in c and "moves this sub-task to QA Ready" in c, r.stderr + c)
check("handoff: the label goes on the sub-task; the issue still untouched",
      "factory:ready-for-pr" in I[sub1]["labels"] and I["PROJ-1"]["labels"] == ["factory"]
      and len(I["PROJ-1"]["comments"]) == parent_comments and I["PROJ-1"]["status"] == "Sprint Ready",
      (I[sub1]["labels"], I["PROJ-1"]))
f.team_merge(f.state(j1)["branch"], "no-ff")
r = f.job("queue")
check("merge: the job is merged, the sub-task moves to QA Ready with a comment, its label comes off",
      f.state(j1)["stage"] == "merged" and I[sub1]["status"] == "QA Ready" and "Factory: merged" in last(sub1)
      and "Moved to QA Ready" in last(sub1) and "factory:ready-for-pr" not in I[sub1]["labels"], (r.stdout, r.stderr, I[sub1]))
check("merge: the issue is still left alone", I["PROJ-1"]["status"] == "Sprint Ready"
      and len(I["PROJ-1"]["comments"]) == parent_comments, I["PROJ-1"])
check("queue: the issue's job is merged; the sub-task isn't listed", f"skip\tPROJ-1\t{j1}\tmerged" in r.stdout
      and sub1 not in r.stdout, r.stdout)

# --- needs-human, feedback from the sub-task, then rejection closes the sub-task
ticket("PROJ-2", "Blocked work")
j2 = f.job("create", "PROJ-2").stdout.strip(); d2 = f.dir(j2)
(d2 / "intake.md").write_text("DECISION: ACCEPT\nRISK: low\nSURFACES: none\nRESCOPED: no\n\n## Summary\n- ok\n\n## Scope\nDo it.\n")
f.bin("route", j2); f.job("advance", j2, "spec")
sub2 = f.state(j2)["ticket"]
(d2 / "spec.md").write_text("# Blocked work\n"); f.job("advance", j2, "build")
(d2 / "build.md").write_text("STATUS: BLOCKED\n\n## Blocked\nWhich API version?\n")
f.job("advance", j2, "needs-human")
check("needs-human: the question and the label go on the sub-task",
      "Which API version?" in last(sub2) and "factory:needs-human" in I[sub2]["labels"]
      and "factory:needs-human" not in I["PROJ-2"]["labels"] and len(I["PROJ-2"]["comments"]) == 0, I[sub2]["labels"])
comment(sub2, fj.REPORTER, "Use v2.")
comment(sub2, fj.STRANGER, "Use v9!")
r = f.job("feedback", j2, "--from-issue")
fb = (d2 / "feedback-1.md").read_text()
check("feedback --from-issue reads the sub-task, trusting the issue's reporter there",
      f"Comments on {sub2}" in fb and "Use v2." in fb and "Use v9!" not in fb and "Random Person" in r.stderr, fb + r.stderr)
check("feedback: the needs-human label comes off the sub-task", "factory:needs-human" not in I[sub2]["labels"], I[sub2]["labels"])
(d2 / "build.md").write_text("STATUS: BLOCKED\n\n## Blocked\nStill stuck.\n")
f.job("advance", j2, "needs-human")
r = f.job("reject", j2, stdin="Doing it by hand.\n")
check("reject: the sub-task is closed, with the reason, and loses the waiting label",
      I[sub2]["status"] == "Closed" and "Doing it by hand." in last(sub2)
      and "factory:needs-human" not in I[sub2]["labels"] and "warning" not in r.stderr, (I[sub2], r.stderr))
check("reject: the issue loses only its queue label and keeps its status",
      I["PROJ-2"]["labels"] == [] and I["PROJ-2"]["status"] == "Sprint Ready" and len(I["PROJ-2"]["comments"]) == 0, I["PROJ-2"])

# --- intake REJECT: on the issue, which loses its label; no sub-task
ticket("PROJ-3", "A crypto miner")
j3 = f.job("create", "PROJ-3").stdout.strip()
(f.dir(j3) / "intake.md").write_text("DECISION: REJECT\nRISK: high\nSURFACES: none\nRESCOPED: no\n\n## Summary\n- no\n")
f.job("advance", j3, "rejected")
check("intake REJECT: comment on the issue, label off, no sub-task",
      "Factory intake: REJECT" in last("PROJ-3") and "factory" not in I["PROJ-3"]["labels"] and not subtasks_of("PROJ-3"),
      I["PROJ-3"])

# --- a files job: attachments on the sub-task, QA Ready at handoff, delivered once it's closed
ticket("PROJ-4", "Backfill regions")
SQL = {"01-backfill.sql": "UPDATE notary SET region = 'west';\n"}
j4 = f.to_files_approved("PROJ-4", "Backfill regions", SQL)
sub4 = f.state(j4)["ticket"]
r = f.job("merge", j4)
check("files handoff: attached to the sub-task, which moves to QA Ready and gets the label",
      f.state(j4)["stage"] == "handoff" and [a["filename"] for a in I[sub4].get("attachments", [])] == list(SQL)
      and I[sub4]["status"] == "QA Ready" and "factory:ready-to-run" in I[sub4]["labels"]
      and "warning" not in r.stderr, (I[sub4], r.stderr))
check("files handoff: nothing on the issue", not I["PROJ-4"].get("attachments") and not I["PROJ-4"]["comments"]
      and I["PROJ-4"]["status"] == "Sprint Ready", I["PROJ-4"])
r = f.job("queue")
check("queue: waits for the files on the sub-task", f"wait\tPROJ-4\t{j4}\thandoff\treview and run the files on {sub4}" in r.stdout, r.stdout)
fj.move(sub4, "Closed")
r = f.job("queue")
check("queue: the sub-task closed, so the job is delivered and the label comes off",
      f.state(j4)["stage"] == "delivered" and "factory:ready-to-run" not in I[sub4]["labels"], (r.stdout, r.stderr))

# ================= workspace: other repos' parts are sibling sub-tasks ==================
print("--- workspace")
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main"]


def git(*a, cwd):
    r = subprocess.run(GIT + list(a), cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(a)} in {cwd}: {r.stderr}")
    return r.stdout


work = workdir("jira-subtasks-ws")
wsroot = work / "clones"
wsroot.mkdir()
for d in ("factory", ".claude"):
    shutil.copytree(REPO / d, wsroot / d, ignore=shutil.ignore_patterns("__pycache__", "jobs"))
for name in ("repo-a", "repo-b", "repo-c"):
    origin = work / "hosted" / f"{name}.git"
    git("init", "-q", "--bare", str(origin), cwd=work)
    r = wsroot / name; r.mkdir()
    git("init", "-q", cwd=r); (r / "README.md").write_text(name)
    git("add", "-A", cwd=r); git("commit", "-qm", "init", cwd=r)
    git("remote", "add", "origin", str(origin), cwd=r); git("push", "-q", "origin", "main", cwd=r)
cfg = json.loads((wsroot / "factory/config.json").read_text())
cfg["tracker"] = dict(TRACKER)
cfg["codehost"] = {"type": "git"}
cfg["repos"] = {n: {"description": f"the {n} service"} for n in ("repo-a", "repo-b", "repo-c")}
(wsroot / "factory/config.json").write_text(json.dumps(cfg, indent=2))
env = dict(BASE_ENV, CLAUDE_CONFIG_DIR=str(work / "cfg"), **JIRA_ENV)


def job(*a, stdin=None, ok=True):
    r = subprocess.run([str(wsroot / "factory/bin/job"), *a], input=stdin, capture_output=True, text=True, env=env)
    if ok and r.returncode != 0:
        raise SystemExit(f"FAILED job {' '.join(a)}:\n{r.stdout}{r.stderr}")
    return r


def wjd(jid): return wsroot / "factory/jobs" / jid
def wst(jid): return json.loads((wjd(jid) / "job.json").read_text())
def route(jid): subprocess.run([str(wsroot / "factory/bin/route"), jid], env=env, check=True, capture_output=True)


I.clear()  # a new factory: the one-repo part's issues aren't its queue
ticket("PROJ-20", "Export orders as CSV")
j20 = job("create", "PROJ-20").stdout.strip()
(wjd(j20) / "intake.md").write_text(
    "DECISION: ACCEPT\nRISK: low\nSURFACES: none\nRESCOPED: yes\nREPO: repo-a\n\n## Summary\n- ok\n\n"
    "## Scope\nThe API part.\n\n## Other repos\n### repo-b: Add a CSV button\nA button that downloads the export.\n\n"
    "### repo-c: Archive old exports\nWAITS: merge\nMove exports older than a year.\n")
route(j20)
links_before = list(fj.STATE.get("links", []))
r = job("advance", j20, "spec")
s20 = wst(j20)
sub_a = s20["ticket"]
parts = {x["repo"]: x["issue"] for x in s20["split_issues"]}
check("split: the job's own sub-task and one per other repo, all under the issue",
      sorted(subtasks_of("PROJ-20")) == sorted([sub_a, parts["repo-b"], parts["repo-c"]]) and "warning" not in r.stderr,
      (subtasks_of("PROJ-20"), r.stderr))
check("split: the job's sub-task is named for its repo and labeled for it",
      I[sub_a]["summary"] == "Export orders as CSV (repo-a)" and sorted(I[sub_a]["labels"]) == ["factory", "factory:repo-a"]
      and I[sub_a]["status"] == "In Progress", I[sub_a])
check("split: an independent part is a queued sub-task in To Do; a waiting one isn't queued",
      I[parts["repo-b"]]["summary"] == "Add a CSV button" and sorted(I[parts["repo-b"]]["labels"]) == ["factory", "factory:repo-b"]
      and I[parts["repo-b"]]["status"] == "To Do" and I[parts["repo-c"]]["labels"] == ["factory:repo-c"], I)
check("split: the parts name the job's sub-task; no issue links, no moves",
      f"Split from {sub_a}" in adf_to_text(I[parts["repo-b"]]["description"])
      and f"It waits for {sub_a} to merge" in adf_to_text(I[parts["repo-c"]]["description"])
      and fj.STATE.get("links", []) == links_before, adf_to_text(I[parts["repo-b"]]["description"]))
check("split: the list of parts is on the job's sub-task, not the issue",
      "split into other repos" in last(sub_a) and f"`repo-b`: {parts['repo-b']}" in last(sub_a)
      and not I["PROJ-20"]["comments"], last(sub_a))
r = job("queue")
check("queue: the queued part is new work; the job's own sub-task and the waiting part aren't listed",
      f"new\t{parts['repo-b']}" in r.stdout and sub_a not in r.stdout and parts["repo-c"] not in r.stdout, r.stdout)
jb = job("create", parts["repo-b"]).stdout.strip()
check("the part's job knows where it was split from", f"for the part of {sub_a} that belongs in its repo"
      in (wjd(jb) / "issue.md").read_text(), (wjd(jb) / "issue.md").read_text())
(wjd(jb) / "intake.md").write_text("DECISION: ACCEPT\nRISK: low\nSURFACES: none\nRESCOPED: no\n\n## Summary\n- ok\n\n## Scope\nThe button.\n")
route(jb)
count = len(I)
r = job("advance", jb, "spec")
sb = wst(jb)
check("a part that's a sub-task already is tracked on itself: no new sub-task, moved To Do → In Progress",
      len(I) == count and sb["ticket"] == parts["repo-b"] and sb["parent"] == "PROJ-20" and sb["repo"] == "repo-b"
      and I[parts["repo-b"]]["status"] == "In Progress" and "Factory intake: ACCEPT" in last(parts["repo-b"])
      and "warning" not in r.stderr, (sb, r.stderr))
r = job("queue")
check("queue: both jobs resume, under the issue and the part", f"resume\tPROJ-20\t{j20}" in r.stdout
      and f"resume\t{parts['repo-b']}\t{jb}" in r.stdout, r.stdout)

# --- a job from before tracker.subtasks was turned on: its held-back ticket still walks to the ready status
def set_subtasks(on):
    cfg["tracker"] = dict(TRACKER, ready_path=["Grooming Ready"])
    if not on:
        del cfg["tracker"]["subtasks"]
    (wsroot / "factory/config.json").write_text(json.dumps(cfg, indent=2))


set_subtasks(False)
ticket("PROJ-30", "Rename the export")
j30 = job("create", "PROJ-30").stdout.strip()
(wjd(j30) / "intake.md").write_text(
    "DECISION: ACCEPT\nRISK: low\nSURFACES: none\nRESCOPED: yes\nREPO: repo-a\n\n## Summary\n- ok\n\n"
    "## Scope\nThe API part.\n\n## Other repos\n### repo-c: Follow the rename\nWAITS: merge\nUse the new name.\n")
route(j30)
job("advance", j30, "spec")
old_split = wst(j30)["split_issues"][0]["issue"]
check("before the switch: the held-back part is a ticket of its own, in Open, not queued",
      not I[old_split].get("parent") and I[old_split]["status"] == "Open" and I[old_split]["labels"] == ["factory:repo-c"],
      I[old_split])
set_subtasks(True)
r = job("merged", j30)
check("after the switch, the old job merges: its held-back ticket is queued and walked to Sprint Ready",
      I[old_split]["status"] == "Sprint Ready" and "factory" in I[old_split]["labels"] and "warning" not in r.stderr,
      (I[old_split], r.stderr))
r = job("queue")
check("queue: the old job's held-back ticket is new work", f"new\t{old_split}" in r.stdout, r.stdout)

srv.shutdown()
check.finish()
