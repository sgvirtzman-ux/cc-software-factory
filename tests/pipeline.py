"""Helpers that drive a factory job through its stages the way the agents would."""
import json, os, shutil, subprocess
from pathlib import Path
from support import BASE_ENV, REPO, workdir

SRC = REPO
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main"]

class Factory:
    def __init__(self, name, config_patch, env_extra):
        self.work = workdir(name)
        self.repo = self.work / "repo"
        shutil.copytree(SRC, self.repo, ignore=shutil.ignore_patterns(".git", "__pycache__", "tests"))
        (self.repo / "factory/checks.sh").write_text("#!/usr/bin/env bash\nset -euo pipefail\ntest -f README.md\n")
        cfg = json.loads((self.repo / "factory/config.json").read_text())
        config_patch(cfg)
        (self.repo / "factory/config.json").write_text(json.dumps(cfg, indent=2))
        self.cfg = cfg
        self.env = dict(BASE_ENV, CLAUDE_CONFIG_DIR=str(self.work / "cfg"), **env_extra)
        self.git("init", "-q"); self.git("add", "-A"); self.git("commit", "-qm", "init")
        self.origin = self.work / "origin.git"
        self.git("init", "-q", "--bare", str(self.origin), cwd=self.work)
        self.git("remote", "add", "origin", str(self.origin)); self.git("push", "-q", "origin", "main")
        self.team = self.work / "team"  # a teammate's clone, for merging on the "host"
        self.git("clone", "-q", str(self.origin), str(self.team), cwd=self.work)

    def git(self, *a, cwd=None):
        r = subprocess.run(GIT + list(a), cwd=cwd or self.repo, capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"git {' '.join(a)} failed: {r.stderr}")
        return r.stdout

    def job(self, *a, stdin=None, ok=True):
        r = subprocess.run([str(self.repo / "factory/bin/job"), *a], input=stdin, capture_output=True,
                           text=True, env=self.env)
        if ok and r.returncode != 0:
            raise SystemExit(f"FAILED job {' '.join(a)}:\n{r.stdout}{r.stderr}")
        return r

    def bin(self, name, *a, ok=True):
        r = subprocess.run([str(self.repo / "factory/bin" / name), *a], capture_output=True, text=True, env=self.env)
        if ok and r.returncode != 0:
            raise SystemExit(f"FAILED {name} {' '.join(a)}:\n{r.stdout}{r.stderr}")
        return r

    def dir(self, jid): return self.repo / "factory/jobs" / jid
    def state(self, jid): return json.loads((self.dir(jid) / "job.json").read_text())

    def to_review(self, issue, title, filename, second=None):
        """create → intake ACCEPT → spec → build (commit + push; `second` adds another commit) → gate → review PASS."""
        jid = self.job("create", issue).stdout.strip()
        d = self.dir(jid)
        (d / "intake.md").write_text("DECISION: ACCEPT\nRISK: low\nSURFACES: none\nRESCOPED: no\n\n## Summary\n- ok\n\n## Scope\nDo it.\n")
        self.bin("route", jid)
        self.job("advance", jid, "spec")
        (d / "spec.md").write_text(f"# {title}\n\n> Issue: x\n")
        self.job("advance", jid, "build")
        self.commit_and_push(jid, filename, "first\n")
        if second:
            self.commit_and_push(jid, second, "second\n")
        (d / "build.md").write_text(f"STATUS: READY\n\n# Build: {title}\n\n## Summary\n- adds {filename}\n\n## Log\n")
        self.job("advance", jid, "gate")
        g = self.bin("gate", jid, ok=False)
        assert "GATE: PASS" in g.stdout, g.stdout + g.stderr
        self.job("advance", jid, "review")
        self.pass_reviews(jid)
        self.job("sync", jid)
        return jid

    def to_handoff_ready(self, issue, title, filename, second=None):
        """to_review → approve, with an APPROVE decision."""
        jid = self.to_review(issue, title, filename, second)
        self.job("advance", jid, "approve")
        (self.dir(jid) / "decision.md").write_text("APPROVE\n\n## Summary\n- meets the spec\n\n## Why\nGood.\n")
        return jid

    def pass_reviews(self, jid):
        """Write VERDICT: PASS for every reviewer the job was routed to, in its current round."""
        st = self.state(jid)
        for r in st["agents"]["reviewers"]:
            (self.dir(jid) / f"round-{st['round']}" / f"review-{r}.md").write_text("VERDICT: PASS\n\n## Summary\n- fine\n")

    def write_files(self, jid, files):
        """Replace the job's deliverables/ with {name: text}."""
        out = self.dir(jid) / "deliverables"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir()
        for name, text in files.items():
            (out / name).write_text(text)

    def to_files_approved(self, issue, title, files, deliverable="files", code_file=None):
        """Like to_handoff_ready, for a job that delivers files (and code too, for `both`)."""
        jid = self.job("create", issue).stdout.strip()
        d = self.dir(jid)
        (d / "intake.md").write_text(f"DECISION: ACCEPT\nRISK: high\nSURFACES: none\nRESCOPED: no\n"
                                     f"DELIVERABLE: {deliverable}\n\n## Summary\n- ok\n\n## Scope\nA data fix.\n")
        self.bin("route", jid)
        self.job("advance", jid, "spec")
        (d / "spec.md").write_text(f"# {title}\n\n> Issue: x\n")
        self.job("advance", jid, "build")
        self.write_files(jid, files)
        if code_file:
            self.commit_and_push(jid, code_file, "code\n")
        (d / "build.md").write_text(f"STATUS: READY\n\n# Build: {title}\n\n## Summary\n- writes the scripts\n\n"
                                    "## Findings\nOrder 42's items never left Unprocessed: no release rule ran.\n\n"
                                    "## Deliverables\nRun 01 then 02. To undo, run 03.\n\n## Log\n")
        self.job("advance", jid, "gate")
        g = self.bin("gate", jid, ok=False)
        assert "GATE: PASS" in g.stdout, g.stdout + g.stderr
        self.job("advance", jid, "review")
        self.pass_reviews(jid)
        self.job("sync", jid)
        self.job("advance", jid, "approve")
        (d / "decision.md").write_text("APPROVE\n\n## Summary\n- the scripts do what the spec asks\n\n## Why\nGood.\n\n"
                                       "## Acceptance criteria\n1. adds the column: met\n")
        return jid

    def commit_and_push(self, jid, filename, content):
        wt = Path(self.state(jid)["worktree"])
        (wt / filename).write_text(content)
        self.git("add", filename, cwd=wt); self.git("commit", "-qm", f"add {filename}", cwd=wt)
        self.git("push", "-q", "-u", "origin", self.state(jid)["branch"], cwd=wt)

    def commit(self, jid, filename):
        """A commit in the job's worktree that isn't pushed. Returns its SHA."""
        wt = Path(self.state(jid)["worktree"])
        (wt / filename).write_text("stray\n")
        self.git("add", filename, cwd=wt); self.git("commit", "-qm", f"add {filename}", cwd=wt)
        return self.head(jid)

    def head(self, jid):
        return self.git("rev-parse", "HEAD", cwd=self.state(jid)["worktree"]).strip()

    def gated(self, jid):
        """COMMIT from the current round's checks.md."""
        text = (self.dir(jid) / f"round-{self.state(jid)['round']}" / "checks.md").read_text()
        return next(l.split(": ", 1)[1] for l in text.splitlines() if l.startswith("COMMIT: "))

    def origin_head(self, branch):
        out = self.git("ls-remote", str(self.origin), f"refs/heads/{branch}", cwd=self.work)
        return out.split()[0] if out.strip() else None

    def team_commit_on_main(self, filename):
        self.git("pull", "-q", "origin", "main", cwd=self.team)
        (self.team / filename).write_text("team\n")
        self.git("add", filename, cwd=self.team); self.git("commit", "-qm", f"team {filename}", cwd=self.team)
        self.git("push", "-q", "origin", "main", cwd=self.team)

    def team_merge(self, branch, how):
        t = self.team
        self.git("fetch", "-q", "origin", cwd=t); self.git("checkout", "-q", "main", cwd=t)
        self.git("reset", "-q", "--hard", "origin/main", cwd=t)
        if how == "no-ff":
            self.git("merge", "-q", "--no-ff", "-m", f"Merged PR: {branch}", f"origin/{branch}", cwd=t)
        elif how == "rebase":
            self.git("checkout", "-q", "-B", "tmp", f"origin/{branch}", cwd=t)
            self.git("rebase", "-q", "origin/main", cwd=t)
            self.git("checkout", "-q", "main", cwd=t); self.git("merge", "-q", "--ff-only", "tmp", cwd=t)
        elif how == "squash":
            self.git("merge", "-q", "--squash", f"origin/{branch}", cwd=t)
            self.git("commit", "-qm", f"Squashed PR: {branch}", cwd=t)
        self.git("push", "-q", "origin", "main", cwd=t)

    def remote_has(self, branch):
        return bool(self.git("ls-remote", "--heads", str(self.origin), branch, cwd=self.work).strip())
