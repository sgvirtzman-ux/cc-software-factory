"""Reviewer routing and advisory reviewers, end to end with GitHub mode and a fake `gh`.

route: risk and intake's surfaces pick the reviewers; `deliverable_surfaces`
adds `db` to every job that delivers files; `advisory_reviewers` marks the ones
on trial. job: advisory CHANGES never send a job back or hold it from approval,
but the round still waits for them. The agent files, the dashboard and the
floor page match config.json. job model: config.json `agent_models` sets the
model for intake, spec-writer, builder and approver, ignores reviewer keys with
a warning and refuses bad values. job effort: an `{"model", "effort"}` entry
there sets the effort too; route records reviewers' effort from the same object
form in `agents.effort`, and refuses a bad entry in either routing table."""
import json, os, re, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import FAKE_BIN, Checks, workdir
from pipeline import Factory

check = Checks()

def gh_cfg(cfg):
    cfg["tracker"] = {"type": "github"}; cfg["codehost"] = {"type": "github"}; cfg["concurrency"] = 20
ghdir = workdir("fake-gh-reviewers"); gstate = ghdir / "gh_state.json"; glog = ghdir / "gh_log.jsonl"
gstate.write_text(json.dumps({"issues": {str(n): {"title": f"Issue {n}", "body": "b", "author": "alice", "labels": ["factory"],
    "state": "OPEN", "comments": []} for n in range(31, 48)}}))
glog.write_text("")
f = Factory("reviewers", gh_cfg, {"PATH": f"{FAKE_BIN}{os.pathsep}{os.environ['PATH']}", "FAKE_GH_STATE": str(gstate),
                                   "FAKE_GH_LOG": str(glog)})
cfg_path = f.repo / "factory/config.json"


def accept(issue, risk, surfaces, deliverable="code"):
    jid = f.job("create", issue).stdout.strip()
    (f.dir(jid) / "intake.md").write_text(f"DECISION: ACCEPT\nRISK: {risk}\nSURFACES: {surfaces}\nRESCOPED: no\n"
                                          f"DELIVERABLE: {deliverable}\n\n## Summary\n- ok\n\n## Scope\nDo it.\n")
    return jid, f.bin("route", jid).stdout.strip()


def to_review(jid, deliverable="code"):
    d = f.dir(jid)
    f.job("advance", jid, "spec"); (d / "spec.md").write_text("# A change\n"); f.job("advance", jid, "build")
    if deliverable == "code":
        f.commit_and_push(jid, f"{jid}.txt", "x\n")
    else:
        f.write_files(jid, {"01-fix.sql": "UPDATE t SET a = 1 WHERE id = 42;\n"})
    (d / "build.md").write_text("STATUS: READY\n\n# Build\n\n## Summary\n- done\n\n## Deliverables\nRun 01.\n\n## Log\n")
    f.job("advance", jid, "gate")
    g = f.bin("gate", jid, ok=False)
    assert "GATE: PASS" in g.stdout, g.stdout + g.stderr
    f.job("advance", jid, "review")


def review(jid, r, verdict):
    rd = f.dir(jid) / f"round-{f.state(jid)['round']}"
    (rd / f"review-{r}.md").write_text(f"VERDICT: {verdict}\n\n## Summary\n- {verdict.lower()}\n\n## Findings\nNone.\n")


# ---- Routing ---------------------------------------------------------------
j1, out = accept("31", "low", "none")
check("low risk, no surfaces: the code reviewer alone, nothing advisory",
      f.state(j1)["agents"] == {"reviewers": {"code": "sonnet"}} and "advisory" not in out, (f.state(j1)["agents"], out))

j2, out = accept("32", "medium", "db")
a = f.state(j2)["agents"]
check("medium risk with the db surface: code, silent-failures and db, the last two advisory",
      a["reviewers"] == {"code": "sonnet", "silent-failures": "sonnet", "db": "opus"}
      and a["advisory"] == ["silent-failures", "db"], a)
check("route prints which reviewers are advisory",
      "silent-failures sonnet (advisory)" in out and "db opus (advisory)" in out and "code sonnet," in out, out)

j3, out = accept("33", "low", "none", deliverable="files")
check("a files job gets the db reviewer though intake listed no surface",
      f.state(j3)["agents"]["reviewers"] == {"code": "sonnet", "db": "opus"}, f.state(j3)["agents"])
j4, _ = accept("34", "high", "ui, security, db", deliverable="both")
check("a both job that already lists db gets it once, alongside the other surfaces",
      list(f.state(j4)["agents"]["reviewers"]) == ["code", "silent-failures", "ux", "ui", "security", "db"],
      f.state(j4)["agents"])

# A config that still has the old key instead of review_routing: route fails plainly and doesn't read it.
saved_routing_cfg = cfg_path.read_text()
cfg = json.loads(saved_routing_cfg); cfg["routing"] = cfg.pop("review_routing"); cfg_path.write_text(json.dumps(cfg, indent=2))
j8 = f.job("create", "38").stdout.strip()
(f.dir(j8) / "intake.md").write_text("DECISION: ACCEPT\nRISK: low\nSURFACES: none\nRESCOPED: no\nDELIVERABLE: code\n\n"
                                     "## Summary\n- ok\n\n## Scope\nDo it.\n")
r = f.bin("route", j8, ok=False)
cfg_path.write_text(saved_routing_cfg)
check("a config without review_routing makes route fail with one plain error naming it",
      r.returncode != 0 and r.stderr.startswith("route:") and len(r.stderr.splitlines()) == 1 and "review_routing" in r.stderr
      and "Traceback" not in r.stderr and "routing" not in r.stderr.replace("review_routing", "")
      and not f.state(j8)["agents"], (r.returncode, r.stderr, f.state(j8)["agents"]))

# ---- Advisory verdicts -----------------------------------------------------
to_review(j2)
review(j2, "code", "PASS"); review(j2, "silent-failures", "CHANGES")
f.job("sync", j2)
r = f.job("advance", j2, "approve", ok=False)
check("the round still waits for every advisory review",
      r.returncode != 0 and "missing reviews from: db" in r.stderr, r.stderr)
review(j2, "db", "CHANGES")
s = f.job("sync", j2).stdout
check("sync marks advisory verdicts",
      "code:PASS silent-failures:CHANGES(advisory) db:CHANGES(advisory)" in s, s)
r = f.job("advance", j2, "build", ok=False)
check("advisory CHANGES alone don't send the job back to build",
      r.returncode != 0 and "every blocking review passed" in r.stderr, r.stderr)
f.job("advance", j2, "approve")
check("advisory CHANGES don't hold the job from approval", f.state(j2)["stage"] == "approve", f.state(j2)["stage"])

j5, _ = accept("35", "high", "none")
to_review(j5)
review(j5, "code", "CHANGES"); review(j5, "silent-failures", "CHANGES"); f.job("sync", j5)
r = f.job("advance", j5, "approve", ok=False)
check("a blocking CHANGES still holds approval, and the refusal names only it",
      r.returncode != 0 and "reviews want CHANGES: code" in r.stderr and "silent" not in r.stderr, r.stderr)
f.job("advance", j5, "build")
check("a blocking CHANGES sends the job to the next round", f.state(j5)["round"] == 2, f.state(j5))

to_review(j3, deliverable="files")
review(j3, "code", "PASS"); review(j3, "db", "PASS"); f.job("sync", j3); f.job("advance", j3, "approve")
check("a files job's review round completes with the db review", f.state(j3)["stage"] == "approve", f.state(j3)["stage"])

# ---- A reviewer that failed its respawn ------------------------------------
ja, _ = accept("45", "medium", "none")
to_review(ja)
review(ja, "code", "PASS"); f.job("sync", ja)
for stage in ("approve", "build", "needs-human"):
    r = f.job("advance", ja, stage, ok=False)
    check(f"with a review missing, a plain advance to {stage} still refuses and the job stays in review",
          r.returncode != 0 and "missing reviews from: silent-failures" in r.stderr and f.state(ja)["stage"] == "review",
          (r.stderr, f.state(ja)["stage"]))
f.job("advance", ja, "needs-human", "--reviewer-failed")
dec = (f.dir(ja) / "decision.md").read_text()
check("--reviewer-failed escalates a missing review, naming the reviewer, the round, missing and (advisory)",
      f.state(ja)["stage"] == "needs-human"
      and dec.startswith("ESCALATE\n\n## Why\nRound 1 has no valid review from: silent-failures.\n")
      and "- `silent-failures` (advisory): round-1/review-silent-failures.md is missing." in dec
      and "`code`" not in dec and "feedback" in dec and "reject" in dec
      and "## Summary" not in dec and "## For the human" not in dec, dec)
st = json.loads(gstate.read_text())
last = st["prs"][str(f.state(ja)["pr"])]["comments"][-1]
check("the reviewer-failed escalation is posted on the PR and the issue is labeled",
      last.startswith("<!-- factory -->") and "### Factory: needs a human" in last and "silent-failures" in last
      and "factory:needs-human" in st["issues"]["45"]["labels"], (last, st["issues"]["45"]["labels"]))

jb, _ = accept("46", "medium", "none")
to_review(jb)
(f.dir(jb) / "round-1" / "review-code.md").write_text("Looks fine to me.\n")
review(jb, "silent-failures", "PASS")
f.job("advance", jb, "needs-human", "--reviewer-failed")
dec = (f.dir(jb) / "decision.md").read_text()
check("--reviewer-failed escalates an invalid review, naming it as having no verdict line",
      f.state(jb)["stage"] == "needs-human" and "Round 1 has no valid review from: code." in dec
      and "- `code`: round-1/review-code.md has no verdict line" in dec and "advisory" not in dec, dec)

jc, _ = accept("47", "medium", "none")
to_review(jc)
review(jc, "code", "PASS"); review(jc, "silent-failures", "CHANGES")
r = f.job("advance", jc, "needs-human", "--reviewer-failed", ok=False)
check("--reviewer-failed refuses when every review has a verdict, and changes nothing",
      r.returncode != 0 and "every review in round 1 has a verdict" in r.stderr and f.state(jc)["stage"] == "review"
      and not (f.dir(jc) / "decision.md").exists(), (r.stderr, f.state(jc)["stage"]))
r = f.job("advance", jc, "build", "--reviewer-failed", ok=False)
r2 = f.job("advance", j5, "needs-human", "--reviewer-failed", ok=False)
check("--reviewer-failed refuses for any move but review → needs-human, and changes nothing",
      r.returncode != 0 and "only for review → needs-human" in r.stderr and f.state(jc)["stage"] == "review"
      and r2.returncode != 0 and "only for review → needs-human" in r2.stderr and f.state(j5)["stage"] == "build"
      and not (f.dir(j5) / "decision.md").exists(), (r.stderr, r2.stderr))
r = f.job("advance", jc, "needs-human", "--force", ok=False)
check("advance takes no third argument but --reviewer-failed",
      r.returncode != 0 and "bad arguments" in r.stderr and f.state(jc)["stage"] == "review", r.stderr)

# Promoting a reviewer out of the trial: take it off advisory_reviewers and its CHANGES block again.
cfg = json.loads(cfg_path.read_text()); cfg["advisory_reviewers"] = ["db"]; cfg_path.write_text(json.dumps(cfg, indent=2))
j6, out = accept("36", "medium", "none")
to_review(j6)
review(j6, "code", "PASS"); review(j6, "silent-failures", "CHANGES"); f.job("sync", j6)
r = f.job("advance", j6, "approve", ok=False)
check("a reviewer taken off advisory_reviewers blocks again",
      "advisory" not in out and "advisory" not in f.state(j6)["agents"]
      and r.returncode != 0 and "reviews want CHANGES: silent-failures" in r.stderr, (out, r.stderr))
# Jobs already routed keep the advisory list they were routed with.
check("a job routed earlier keeps its advisory list", f.state(j2)["agents"]["advisory"] == ["silent-failures", "db"])

# ---- Agents and config agree -----------------------------------------------
cfg = json.loads((f.repo / "factory/config.json").read_text())
routed = set()
for table in (cfg["review_routing"], cfg["surface_reviewers"]):
    for m in table.values():
        routed |= set(m)
agents = f.repo / ".claude/agents"
missing = [r for r in routed if not (agents / f"reviewer-{r}.md").exists()]
check("every reviewer config.json routes has an agent file", not missing, missing)
bad = []
for r in routed - set(missing):
    text = (agents / f"reviewer-{r}.md").read_text()
    fm = text.split("---")[1]
    if f"\nname: reviewer-{r}\n" not in fm or "\nmodel:" in fm or f"round-<N>/review-{r}.md" not in text:
        bad.append(r)
check("each reviewer agent is named for its file, names no model, and writes review-<r>.md", not bad, bad)
READ_IN_FULL = "Read both files in full before you review: read a long file in parts until you reach its end, never only its start."
BEFORE_REPLY = ("## Before you reply\n\nYour review is the file `<job folder>/round-<N>/review-{r}.md`, not your reply. "
                "Until that file is written there is no review: the orchestrator goes by the file, never by your reply, "
                "so a reply without the file counts for nothing. Write the file before you reply. Then reply with one "
                "line: the first line of review-{r}.md as it is on disk, copied exactly, so your reply and your file "
                "can't disagree.")
squash = lambda s: " ".join(s.split())
bad = [r for r in sorted(routed - set(missing))
       if squash(READ_IN_FULL) not in squash((agents / f"reviewer-{r}.md").read_text())
       or squash(BEFORE_REPLY.format(r=r)) not in squash((agents / f"reviewer-{r}.md").read_text())]
check("every reviewer agent carries the same read-in-full and write-before-reply wording", not bad, bad)
surfaces = {s for d in cfg["deliverable_surfaces"].values() for s in d}
check("deliverable_surfaces names only configured surfaces", surfaces <= set(cfg["surface_reviewers"]), surfaces)
intake = (f.repo / ".claude/agents/intake.md").read_text()
check("intake defines every configured surface",
      all(re.search(rf"`{s}` if ", intake) for s in cfg["surface_reviewers"]), list(cfg["surface_reviewers"]))
dash = (f.repo / "factory/dashboard.html").read_text()
check("the dashboard orders every routed reviewer's file", all(f"'review-{r}'" in dash for r in routed), routed)
# Opal Works draws a lens station and a verdict chip per reviewer from this table.
world = (f.repo / "factory/floor/tables.js").read_text()
check("the floor page knows every routed reviewer", all(f'{{ "name": "{r}", "short": "' in world for r in routed), routed)

# ---- Agent models ----------------------------------------------------------
PIPELINE = ("intake", "spec-writer", "builder", "approver")
saved_cfg = cfg_path.read_text()


def set_agent_models(models):
    cfg = json.loads(saved_cfg); cfg["agent_models"] = models; cfg_path.write_text(json.dumps(cfg, indent=2))


rs = {a: f.job("model", a, ok=False) for a in PIPELINE}
check("no agent_models: job model prints nothing and exits 0 for each of the four agents",
      all(r.returncode == 0 and r.stdout == "" and r.stderr == "" for r in rs.values()),
      {a: (r.returncode, r.stdout, r.stderr) for a, r in rs.items()})

set_agent_models({"intake": "fable", "builder": "sonnet"})
rs = {a: f.job("model", a, ok=False) for a in PIPELINE}
check("an agent agent_models lists gets its model",
      rs["builder"].stdout == "sonnet\n" and rs["intake"].stdout == "fable\n"
      and rs["builder"].returncode == 0 and rs["intake"].returncode == 0,
      {a: (r.returncode, r.stdout, r.stderr) for a, r in rs.items()})
check("an agent agent_models doesn't list gets nothing, and exits 0",
      all(rs[a].returncode == 0 and rs[a].stdout == "" for a in ("spec-writer", "approver")),
      {a: (r.returncode, r.stdout, r.stderr) for a, r in rs.items()})

set_agent_models({"reviewer-code": "opus"})
r = f.job("model", "builder", ok=False)
check("a reviewer key in agent_models is ignored with a warning",
      r.returncode == 0 and r.stdout == "" and "job: warning:" in r.stderr and "reviewer-code is ignored" in r.stderr,
      (r.returncode, r.stdout, r.stderr))
j7, _ = accept("37", "low", "none")
check("a reviewer key in agent_models doesn't change the reviewers' models",
      f.state(j7)["agents"]["reviewers"] == {"code": "sonnet"}, f.state(j7)["agents"])

for name, models in (('"builder": ""', {"builder": ""}), ('"builder": 5', {"builder": 5}),
                     ('"builder": null', {"builder": None}), ('"agent_models": []', [])):
    set_agent_models(models)
    r = f.job("model", "builder", ok=False)
    check(f"agent_models with {name} is an error",
          r.returncode != 0 and r.stdout == "" and "agent_models" in r.stderr
          and (not isinstance(models, dict) or "builder" in r.stderr), (r.returncode, r.stdout, r.stderr))
cfg_path.write_text(saved_cfg)

r = f.job("model", "reviewer-code", ok=False)
check("job model refuses a reviewer and names the four agents",
      r.returncode != 0 and all(a in r.stderr for a in PIPELINE) and "review_routing" in r.stderr, r.stderr)

# ---- Agent effort ----------------------------------------------------------
LEVELS = "low, medium, high, xhigh, max"

rs = {a: f.job("effort", a, ok=False) for a in PIPELINE}
check("no agent_models: job effort prints nothing and exits 0 for each of the four agents",
      all(r.returncode == 0 and r.stdout == "" and r.stderr == "" for r in rs.values()),
      {a: (r.returncode, r.stdout, r.stderr) for a, r in rs.items()})

set_agent_models({"builder": {"model": "opus", "effort": "xhigh"}, "intake": {"effort": "high"}})
ms = {a: f.job("model", a, ok=False) for a in PIPELINE}
es = {a: f.job("effort", a, ok=False) for a in PIPELINE}
check("an object entry gives job model its model and job effort its effort",
      ms["builder"].stdout == "opus\n" and es["builder"].stdout == "xhigh\n", (ms["builder"].stdout, es["builder"].stdout))
check("an object entry with only effort keeps the frontmatter model and sets the effort",
      ms["intake"].stdout == "" and es["intake"].stdout == "high\n", (ms["intake"].stdout, es["intake"].stdout))
check("job effort for an agent agent_models doesn't list prints nothing",
      es["approver"].stdout == "" and es["spec-writer"].stdout == "", (es["approver"].stdout, es["spec-writer"].stdout))
check("job model and job effort exit 0 with object entries, without warnings",
      all(r.returncode == 0 and r.stderr == "" for r in [*ms.values(), *es.values()]),
      {a: (ms[a].returncode, ms[a].stderr, es[a].returncode, es[a].stderr) for a in PIPELINE})

set_agent_models({"builder": "opus", "intake": {"model": "fable"}})
es = {a: f.job("effort", a, ok=False) for a in PIPELINE}
check("a plain string entry, an object without effort and an unlisted agent set no effort",
      all(r.returncode == 0 and r.stdout == "" for r in es.values()) and f.job("model", "intake").stdout == "fable\n",
      {a: (r.returncode, r.stdout, r.stderr) for a, r in es.items()})

for name, models in (('"effort": "extreme"', {"builder": {"model": "opus", "effort": "extreme"}}),
                     ('"effort": 5', {"builder": {"effort": 5}}),
                     ('an unknown key', {"builder": {"model": "opus", "speed": "fast"}}),
                     ('{}', {"builder": {}})):
    set_agent_models(models)
    for cmd in ("model", "effort"):
        r = f.job(cmd, "builder", ok=False)
        check(f"agent_models builder with {name} is an error from job {cmd}",
              r.returncode != 0 and r.stdout == "" and "agent_models" in r.stderr and "builder" in r.stderr
              and len(r.stderr.splitlines()) == 1 and ("effort" not in name or LEVELS in r.stderr)
              and ("unknown" not in name or "speed" in r.stderr), (r.returncode, r.stdout, r.stderr))

set_agent_models({"reviewer-code": {"model": "opus", "effort": "high"}})
r = f.job("effort", "builder", ok=False)
check("a reviewer key in agent_models is ignored with a warning by job effort too",
      r.returncode == 0 and r.stdout == "" and "job: warning:" in r.stderr and "reviewer-code is ignored" in r.stderr,
      (r.returncode, r.stdout, r.stderr))
cfg_path.write_text(saved_cfg)

r = f.job("effort", "reviewer-code", ok=False)
check("job effort refuses a reviewer, names the four agents and points at agents.effort",
      r.returncode != 0 and r.stdout == "" and all(a in r.stderr for a in PIPELINE) and "agents.effort" in r.stderr,
      r.stderr)


def set_routing(routing=None, surfaces=None):
    cfg = json.loads(saved_cfg); cfg["advisory_reviewers"] = ["silent-failures", "db"]
    cfg["review_routing"].update(routing or {}); cfg["surface_reviewers"].update(surfaces or {})
    cfg_path.write_text(json.dumps(cfg, indent=2))


set_routing({"medium": {"code": {"model": "opus", "effort": "high"}, "silent-failures": "sonnet"}})
j9, out = accept("39", "medium", "none")
a = f.state(j9)["agents"]
check("route records models as strings and the effort of the reviewers whose entry sets one",
      a["reviewers"] == {"code": "opus", "silent-failures": "sonnet"} and a["effort"] == {"code": "high"}, a)
check("route prints the effort after the model, before (advisory)",
      "code opus (high effort)," in out and "silent-failures sonnet (advisory)" in out and out.count("effort") == 1, out)

set_routing({"low": {"code": {"model": "sonnet"}}})
j10, out = accept("40", "low", "none")
check("object entries without effort record no effort key at all",
      f.state(j10)["agents"] == {"reviewers": {"code": "sonnet"}} and "effort" not in out, (f.state(j10)["agents"], out))

set_routing({"high": {"code": {"model": "opus", "effort": "high"}, "silent-failures": "sonnet"}},
            {"security": {"security": "opus", "code": "sonnet"}})
j11, _ = accept("41", "high", "security")
a = f.state(j11)["agents"]
check("a surface entry without effort replaces a risk entry with one, leaving the reviewer no effort",
      a["reviewers"]["code"] == "sonnet" and "code" not in a.get("effort", {}) and "effort" not in a, a)

set_routing({"high": {"code": {"model": "opus", "effort": "high"}, "silent-failures": "sonnet"}},
            {"security": {"security": {"model": "opus", "effort": "max"}, "code": {"model": "sonnet", "effort": "low"}}})
j12, out = accept("42", "high", "security")
a = f.state(j12)["agents"]
check("a surface entry with effort sets it, replacing the risk entry's",
      a["reviewers"] == {"code": "sonnet", "silent-failures": "sonnet", "security": "opus"}
      and a["effort"] == {"code": "low", "security": "max"} and "security opus (max effort)" in out, (a, out))

for issue, routing, surfaces, section, key in (("43", {"low": {"code": {"model": "sonnet", "effort": "extreme"}}}, None,
                                                "review_routing", "low.code"),
                                               ("44", None, {"db": {"db": {"effort": "high"}}}, "surface_reviewers", "db.db")):
    set_routing(routing, surfaces)
    jid = f.job("create", issue).stdout.strip()
    (f.dir(jid) / "intake.md").write_text("DECISION: ACCEPT\nRISK: low\nSURFACES: none\nRESCOPED: no\nDELIVERABLE: code\n\n"
                                          "## Summary\n- ok\n\n## Scope\nDo it.\n")
    r = f.bin("route", jid, ok=False)
    check(f"a bad {section} entry makes route fail with one line naming {key}, and records nothing",
          r.returncode != 0 and r.stderr.startswith("route:") and len(r.stderr.splitlines()) == 1
          and section in r.stderr and key in r.stderr and "Traceback" not in r.stderr
          and ("effort" not in str(routing) or LEVELS in r.stderr) and not f.state(jid)["agents"],
          (r.returncode, r.stderr, f.state(jid)["agents"]))
cfg_path.write_text(saved_cfg)

no_model = [a for a in PIPELINE if "\nmodel:" not in (agents / f"{a}.md").read_text().split("---")[1]]
check("the four agents' frontmatter names a default model", not no_model, no_model)

check.finish()
