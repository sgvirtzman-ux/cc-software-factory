"""Opal Works (factory/world.html, factory/world/): the world page beside the board.

Served by factory/bin/dashboard under its own title; no network, no ES
modules, no markup built from job text; its tables agree with factory/bin/job,
factory/config.json and the board. Where `node` is on PATH, the page's data,
world-state and motion layers also run on their own, with no browser: every job
lands once, at its stage's district; unknown stages, done aging and repo colors
behave as on the board; events come from diffing one poll against the last;
the demo walks the clean path. Without node those checks are skipped, and say so."""
import ast, json, os, re, shutil, socket, subprocess, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import BASE_ENV, REPO, Checks

check = Checks()
FACTORY = REPO / "factory"
WORLD = FACTORY / "world"
DASH = str(FACTORY / "bin" / "dashboard")
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
read = lambda p: p.read_text(encoding="utf-8")

page = read(FACTORY / "world.html")
board = read(FACTORY / "dashboard.html")
scripts = re.findall(r'<script src="([^"]+)"></script>', page)
sources = {"world.html": page, **{p.relative_to(FACTORY).as_posix(): read(p) for p in sorted(WORLD.rglob("*"))
                                  if p.is_file() and "LICENSE" not in p.name}}

# ---- Served by the dashboard server, under its own title ---------------------

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); return s.getsockname()[1]

def get(url):
    try:
        with OPENER.open(url, timeout=3) as r:
            return r.status, r.read()
    except OSError as e:
        return None, str(e).encode()

port = free_port()
server = subprocess.Popen([DASH, "--port", str(port)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          encoding="utf-8", env=BASE_ENV)
try:
    server.stdout.readline()
    base = f"http://127.0.0.1:{port}/"
    status, body = get(base + "world.html")
    check("the dashboard server serves world.html", status == 200, status)
    check("its title is Opal Works", b"<title>Opal Works</title>" in body and b"<title>Opal</title>" not in body)
    status, body = get(base + "dashboard.html")
    check("the board keeps the title the server looks for", status == 200 and b"<title>Opal</title>" in body, status)
    missing = [s for s in scripts if get(base + s)[0] != 200]
    check("every script the page loads is served", scripts and not missing, missing or "no scripts found")
    r = subprocess.run([DASH, "--port", str(port)], capture_output=True, text=True, encoding="utf-8", env=BASE_ENV, timeout=20)
    check("a second start still reports the running one", r.returncode == 0 and "already running" in r.stdout, r.stdout + r.stderr)
finally:
    server.terminate(); server.wait()

# ---- No network, no modules, no markup from job text -------------------------

def code(text):
    """The text without its comments."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)

stripped = {name: code(text) for name, text in sources.items()}
found = lambda pattern: sorted(name for name, text in stripped.items() if re.search(pattern, text))
check("no http(s) URL outside comments", not found(r"(?i)https?://"), found(r"(?i)https?://"))
check("no protocol-relative URL", not found(r"""(?i)(src|href)\s*=\s*["']//|url\(\s*["']?//"""))
check("everything the page links is inside factory/",
      all(not u.startswith(("/", "..")) and ":" not in u for u in re.findall(r'(?:src|href)="([^"]+)"', page)))
check("the only reads are fetch() in main.js", found(r"\bfetch\(") == ["world/main.js"], found(r"\bfetch\("))
other = r"XMLHttpRequest|WebSocket|EventSource|sendBeacon|importScripts|serviceWorker|new Worker"
check("no other way out to the network", not found(other), found(other))
module = r"""(?m)type\s*=\s*["']module["']|^\s*(import|export)\b|\bimport\s*\("""
check("no ES modules: classic scripts only", not found(module), found(module))
check("scripts load from factory/world/, in the page", scripts and all(s.startswith("world/") and s.endswith(".js") for s in scripts), scripts)
check("styles are in the page, not a stylesheet the OS could mislabel", 'rel="stylesheet"' not in page and "<style>" in page)
markup = r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|createContextualFragment"
check("job text is never written as markup", not found(markup), found(markup))

# ---- The tables agree with the factory and the board -------------------------

m = re.search(r"/\* tables:begin \*/(.*)/\* tables:end \*/", sources["world/tables.js"], re.S)
tables = json.loads(m.group(1))
job_src = read(FACTORY / "bin" / "job")
transitions = ast.literal_eval(re.search(r"(?ms)^TRANSITIONS = (\{.*?^\})", job_src).group(1))
terminal = ast.literal_eval(re.search(r"(?m)^TERMINAL = (\{.*\})$", job_src).group(1))
check("transitions match factory/bin/job", {k: set(v) for k, v in tables["transitions"].items()} == transitions)
check("terminal stages match factory/bin/job", set(tables["terminal"]) == terminal)
stages = {s["stage"]: s for s in tables["stages"]}
every = set(transitions) | {t for ts in transitions.values() for t in ts} | terminal
check("every stage the factory has is a station", set(stages) == every, set(stages) ^ every)
districts = {d["id"] for d in tables["districts"]}
check("every station is in a district", all(s["district"] in districts for s in tables["stages"]) and tables["unknown"]["district"] in districts)

columns = {}
for label, listed in re.findall(r"\{ label: '([^']+)',[^}]*?stages: \[([^\]]*)\]", board):
    for stage in re.findall(r"'([^']+)'", listed):
        columns[stage] = label
check("each stage is in the board's column for it", columns and {s: t["column"] for s, t in stages.items()} == columns)
short = {k: v for _, k, v in re.findall(r"""('?)([\w-]+)\1: '([^']+)'""", re.search(r"const SHORT = \{([^}]*)\}", board).group(1))}
world_short = {r["name"]: r["short"] for r in tables["reviewers"]}
check("verdict chips use the board's labels", world_short == short, (world_short, short))
colors = re.findall(r"'([^']+)'", re.search(r"const REPO_COLORS = \[([^\]]*)\]", board).group(1))
check("repo colors are the board's list", tables["repoColors"] == colors)

config = json.loads(read(FACTORY / "config.json"))
routed = {r for table in (config["routing"], config["surface_reviewers"]) for m in table.values() for r in m}
check("every reviewer config.json routes is in the world's reviewer table", routed <= set(world_short), routed - set(world_short))

# The demo's scenario is a legal walk, from intake to merged.
walk = [s["stage"] for s in tables["demo"]["scenarios"][0]["steps"]]
legal = all(b in transitions.get(a, ()) or (b == "merged" and a not in terminal) for a, b in zip(walk, walk[1:]))
check("the demo's clean path is a legal walk from intake to merged", walk[0] == "intake" and walk[-1] == "merged" and legal, walk)
check("the demo is tagged on the page", 'id="demo-tag"' in page and "createSource" in sources["world/main.js"])

# ---- The board and the world link to each other ------------------------------

check("the board links to the world", 'href="world.html"' in board)
check("the world links to the board", 'href="dashboard.html"' in page)
check("Open in board uses dashboard.html#job=<id>", "dashboard.html#job=${encodeURIComponent(" in sources["world/hud.js"])
check("the board opens a job's drawer from #job=<id>", "#job=" in board and "hashchange" in board)

# ---- The page's logic, on its own (needs node) -------------------------------

LOGIC = r"""
const fs = require('fs'), path = require('path'), vm = require('vm')
const dir = process.argv[2]
const quiet = []
console.warn = (...a) => quiet.push(a.join(' '))
for (const f of ['tables', 'data', 'state', 'motion', 'demo']) vm.runInThisContext(fs.readFileSync(path.join(dir, f + '.js'), 'utf8'), { filename: f + '.js' })
const OW = globalThis.OpalWorks, T = OW.tables
const check = (name, cond, detail) => console.log((cond ? 'PASS ' : 'FAIL ') + name + (!cond && detail !== undefined ? '  [' + JSON.stringify(detail) + ']' : ''))
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)
const NOW = Date.UTC(2026, 11, 4, 12)
const ago = (days) => new Date(NOW - days * 86400000).toISOString()

// A fake factory/ folder: { path: text }. down = true is a server that has gone away.
function folder(files) {
  const io = { files, down: false, reads: [] }
  const gone = (url) => Object.assign(new Error(url + ': HTTP 404'), { status: 404 })
  io.source = {
    async text(url) { io.reads.push(url); if (io.down) throw new TypeError('Failed to fetch'); if (!(url in io.files)) throw gone(url); return io.files[url] },
    async list(url) {
      if (io.down) throw new TypeError('Failed to fetch')
      const names = new Set()
      for (const p of Object.keys(io.files)) if (p.startsWith(url)) { const rest = p.slice(url.length).split('/'); names.add(rest.length > 1 ? rest[0] + '/' : rest[0]) }
      for (const d of io.dirs || []) if (d.startsWith(url) && d !== url) names.add(d.slice(url.length).split('/')[0] + '/')
      if (!names.size && !(io.dirs || []).includes(url)) throw gone(url)
      return [...names]
    },
  }
  io.store = OW.data.createStore({ source: io.source, now: () => NOW, isColor: (c) => /^#[0-9a-f]{6}$/.test(c) })
  return io
}
const job = (id, stage, extra) => JSON.stringify({ id, issue: 1, title: 'T ' + id, stage, round: 0, round_limit: 3, intake: { decision: 'ACCEPT', risk: 'low', surfaces: [], rescoped: false },
  agents: { reviewers: { code: 'sonnet' } }, gate: null, reviews: {}, cost_usd: 0, started: ago(0.01), ended: null, pr: null, branch: 'factory/' + id, ...extra })
const put = (io, id, stage, extra) => { io.files['jobs/' + id + '/job.json'] = job(id, stage, extra) }

;(async () => {
  // ---- Every job once, at its stage's district (the spec's table, written out here) ----
  const WHERE = { intake: 'receiving', 'needs-info': 'receiving', spec: 'blueprint', build: 'forge', gate: 'gate', review: 'lens', approve: 'tower',
    merging: 'mainline', 'needs-human': 'alarm', handoff: 'handoff', merged: 'done', delivered: 'done', rejected: 'scrap' }
  let io = folder({ 'config.json': '{"concurrency": 3}' })
  Object.keys(WHERE).forEach((stage, i) => put(io, String(i + 1).padStart(3, '0') + '-' + stage, stage, { ended: ['merged', 'delivered', 'rejected'].includes(stage) ? ago(0.1) : null }))
  let r = await io.store.poll()
  let world = OW.state.place(r.snapshot, null)
  check('a first poll reads every job', r.ok && r.snapshot.jobs.length === 13, r.error)
  check('a first poll replays nothing: no events', r.first && r.events.length === 0)
  check('each job appears exactly once', world.products.length === 13 && new Set(world.products.map((p) => p.id)).size === 13)
  const wrong = world.products.filter((p) => p.district !== WHERE[r.snapshot.byId.get(p.id).stage]).map((p) => p.id)
  check("each job is at its stage's district", wrong.length === 0, wrong)
  const geo = OW.state.geometry()
  const inside = (p) => { const d = geo.districts.get(p.district).rect; return p.x >= d.x && p.x <= d.x + d.w && p.y >= d.y && p.y <= d.y + d.h }
  check('each product stands inside its district', world.products.every(inside))
  const rects = [...geo.districts.values()].map((d) => d.rect)
  const overlap = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h
  check('no two districts overlap', rects.every((a, i) => rects.every((b, j) => i >= j || !overlap(a, b))))
  check('the Unknown stage plate is off the island until it is needed', !world.districts.some((d) => d.id === 'unknown'))

  // ---- An unknown stage: a banner and a plate, never a crash or a hidden job ----
  put(io, '020-odd', 'teleporting')
  r = await io.store.poll(); world = OW.state.place(r.snapshot, world)
  check('an unknown stage is a problem to show', same(r.snapshot.problems, ['Job 020-odd has unknown stage "teleporting"']), r.snapshot.problems)
  check('its job is still on the island, on the error plate', world.byId.get('020-odd').district === 'unknown' && world.districts.some((d) => d.id === 'unknown'))
  check('a job that appears is an arrive event', same(r.events.map((e) => [e.type, e.job]), [['arrive', '020-odd']]), r.events)
  io.files['jobs/021-broken/job.json'] = '{"id": "021-broken", "stage": '
  io.files['jobs/022-list/job.json'] = '[1, 2]'
  r = await io.store.poll()
  check('a job.json that is not JSON, or not an object, is skipped without stopping the poll', r.ok && r.snapshot.jobs.length === 14 && quiet.length >= 2, quiet)

  // ---- Done aging -------------------------------------------------------------
  io = folder({ 'config.json': '{"done_compact_days": 3, "done_hide_days": 7}' })
  put(io, '001-fresh', 'merged', { ended: ago(1) }); put(io, '002-old', 'merged', { ended: ago(4) }); put(io, '003-gone', 'delivered', { ended: ago(8) })
  put(io, '004-no', 'rejected', { ended: ago(0.01) }); put(io, '005-live', 'build', { round: 1 })
  r = await io.store.poll(); world = OW.state.place(r.snapshot, null)
  const compact = Object.fromEntries(r.snapshot.jobs.map((v) => [v.id, v.compact]))
  check('done_compact_days: full, then compact; a rejected job compact from the start',
    same(compact, { '001-fresh': false, '002-old': true, '004-no': true, '005-live': false }), compact)
  check('done_hide_days: hidden, and counted', r.snapshot.hidden === 1 && r.snapshot.hideDays === 7 && !world.byId.has('003-gone'))
  check('a compact product is drawn smaller', world.byId.get('002-old').scale < world.byId.get('001-fresh').scale)
  io.files['config.json'] = '{"done_compact_days": null}'
  r = await io.store.poll()
  check('missing or null config means never', r.snapshot.hidden === 0 && !r.snapshot.byId.get('002-old').compact && r.snapshot.byId.get('004-no').compact)
  check('a job back from hiding arrives; nothing else happened', same(r.events.map((e) => [e.type, e.job]), [['arrive', '003-gone']]), r.events)

  // ---- Repo colors, as on the board -------------------------------------------
  io = folder({ 'config.json': JSON.stringify({ repos: { api: {}, web: { color: '#123456' }, app: { color: 'javascript:1' } } }) })
  for (const [i, repo] of ['api', 'web', 'app', 'elsewhere'].entries()) put(io, '00' + (i + 1) + '-r', 'build', { repo, round: 1 })
  put(io, '005-r', 'build', { round: 1 })
  r = await io.store.poll()
  let h = 0; for (const c of 'elsewhere') h = (h * 31 + c.codePointAt(0)) >>> 0
  check('repo colors: config order, a repo\'s own color, a hash past the list, none without a repo',
    same(r.snapshot.jobs.map((v) => v.repoColor), [T.repoColors[0], '#123456', T.repoColors[2], 'hsl(' + (h % 360) + ' 70% 72%)', null]), r.snapshot.jobs.map((v) => v.repoColor))
  world = OW.state.place(r.snapshot, null)
  const forge = world.products.filter((p) => p.station === 'build')
  check('more live jobs than bays: overflow bays, nobody hidden',
    forge.length === 5 && world.pads.filter((p) => p.station === 'build').length === 5 && new Set(forge.map((p) => p.x + ',' + p.y)).size === 5)
  delete io.files['jobs/002-r/job.json']
  r = await io.store.poll()
  const after = OW.state.place(r.snapshot, world)
  check('a job keeps its bay when a neighbour leaves', ['001-r', '003-r', '004-r', '005-r'].every((id) => after.byId.get(id).slot === world.byId.get(id).slot))
  check('a job that disappears leaves quietly', same(r.events.map((e) => [e.type, e.job, e.aged]), [['leave', '002-r', false]]), r.events)
  check('bays for concurrency even when empty', OW.state.place({ ...r.snapshot, jobs: [], byId: new Map() }, null).pads.filter((p) => p.station === 'review' && p.free).length === 3)

  // ---- Events: one poll against the last ---------------------------------------
  io = folder({ 'config.json': '{}' }); io.dirs = ['jobs/', 'jobs/001-a/']
  r = await io.store.poll()
  check('a job folder with no job.json yet does not exist yet', r.ok && r.snapshot.jobs.length === 0)
  put(io, '001-a', 'intake', { intake: null, agents: null })
  io.files['jobs/001-a/intake.md'] = 'DECISION: ACCEPT\nRISK: high\nSURFACES: ui, security\nRESCOPED: yes\nDELIVERABLE: both\n\n## Summary\n'
  r = await io.store.poll()
  let v = r.snapshot.byId.get('001-a')
  check('then it arrives', same(r.events.map((e) => [e.type, e.job, e.stage, e.returning]), [['arrive', '001-a', 'intake', false]]), r.events)
  check('intake.md fills in until job.json is synced', v.risk === 'high' && same(v.surfaces, ['ui', 'security']) && v.rescoped && v.kind === 'both', v)
  put(io, '001-a', 'gate', { round: 1, cost_usd: 0.5 })
  r = await io.store.poll()
  check('stage, round and cost changes are move, new-round and coin', same(r.events.map((e) => e.type), ['move', 'new-round', 'coin']) && r.events[0].from === 'intake' && r.events[0].to === 'gate', r.events)
  io.files['jobs/001-a/round-1/checks.md'] = 'GATE: FAIL\n'
  put(io, '001-a', 'build', { round: 2, cost_usd: 0.5 })
  r = await io.store.poll()
  check('a failed gate and the round after it', same(r.events.map((e) => [e.type, e.round, e.result || null]), [['gate-result', 1, 'FAIL'], ['move', undefined, null], ['new-round', 2, null]]), r.events)
  io.files['jobs/001-a/round-2/checks.md'] = 'GATE: PASS\n'
  put(io, '001-a', 'review', { round: 2, cost_usd: 0.5, agents: { reviewers: { code: 'sonnet', db: 'opus' }, advisory: ['db'] } })
  await io.store.poll()
  io.files['jobs/001-a/round-2/review-db.md'] = 'VERDICT: CHANGES\n'
  r = await io.store.poll()
  v = r.snapshot.byId.get('001-a')
  check('a verdict appears when its file does, advisory marked', same(r.events.map((e) => [e.type, e.reviewer, e.verdict, e.advisory]), [['verdict', 'db', 'CHANGES', true]]), r.events)
  check('rounds read as on the board: gate, then each routed reviewer', same(v.rounds, [{ round: 1, gate: 'FAIL', reviews: {} }, { round: 2, gate: 'PASS', reviews: { code: 'pending', db: 'CHANGES' } }]), v.rounds)
  io.reads.length = 0
  r = await io.store.poll()
  check('a settled earlier round is not read again', r.events.length === 0 && !io.reads.some((u) => u.includes('round-1/')) && io.reads.some((u) => u.includes('round-2/')), io.reads)
  io.files['jobs/001-a/round-2/review-code.md'] = 'VERDICT: PASS\n'
  io.files['jobs/001-a/decision.md'] = 'APPROVE\n'
  put(io, '001-a', 'approve', { round: 2, cost_usd: 0.5, agents: { reviewers: { code: 'sonnet', db: 'opus' }, advisory: ['db'] } })
  r = await io.store.poll()
  check('the approver\'s call is a decision event', same(r.events.map((e) => [e.type, e.decision || e.verdict || e.to]), [['verdict', 'PASS'], ['decision', 'APPROVE'], ['move', 'approve']]), r.events)

  // ---- A server that goes away, and comes back ---------------------------------
  io.down = true
  r = await io.store.poll()
  check('a failed poll says why and keeps the last state', !r.ok && /fetch/.test(r.error) && r.snapshot.byId.get('001-a').stage === 'approve' && io.store.snapshot === r.snapshot, r.error)
  io.down = false
  put(io, '001-a', 'merging', { round: 2, cost_usd: 0.5, agents: { reviewers: { code: 'sonnet', db: 'opus' }, advisory: ['db'] } })
  const [p1, p2] = [io.store.poll(), io.store.poll()]
  check('a poll in flight is never doubled up', p1 === p2)
  r = await p1
  check('back again: the diff is against the last good state', r.ok && same(r.events.map((e) => [e.type, e.from, e.to]), [['move', 'approve', 'merging']]), r.events)
  io = folder({})
  r = await io.store.poll()
  check('no jobs/ folder: the board\'s explanation, not an empty island', !r.ok && r.error.startsWith('No jobs/ folder next to this page') && r.snapshot === null, r.error)

  // ---- The board's words for a job that waits on a person -----------------------
  io = folder({ 'config.json': '{}' })
  put(io, '001-h', 'needs-human', { pr: 8, round: 3 }); put(io, '002-h', 'handoff', { round: 1 }); put(io, '003-h', 'handoff', { round: 1, deliverable: 'files' })
  put(io, '004-h', 'needs-info', { issue_ref: 'PROJ-7', issue_url: 'https' + '://jira.example/PROJ-7', ticket: 'PROJ-9', ticket_ref: 'PROJ-9', ticket_url: 'javascript:alert(1)', reopen_of: '001-x' })
  io.files['jobs/001-h/decision.md'] = 'ESCALATE\n\n## Why\nReview rounds exhausted. Outstanding CHANGES in round-3/ from: code.\n'
  io.files['jobs/003-h/deliverables/01.sql'] = 'x'; io.files['jobs/003-h/deliverables/02.csv'] = 'y'
  r = await io.store.poll()
  const [a, b, c, d] = r.snapshot.jobs
  check('needs-human: the card\'s hint, and why in plain words', same(a.hint, ['merge PR #8 to approve', 'or give feedback: /factory <anything>']) && a.cause.text === 'review rounds exhausted' && a.flag === 'your call', a)
  check('handoff: the card\'s flag and hint, by deliverable', b.flag === 'ready for PR' && b.hint[0] === 'open a PR from factory/002-h and merge it' && c.flag === 'ready for handoff' && c.hint[0] === 'run the files on the ticket, then close it')
  check('a files job counts its deliverables', c.kind === 'files' && c.filesCount === 2 && b.filesCount === null)
  check('links as on the card; only a web address becomes a link', same(d.links, [{ text: 'issue PROJ-7', url: 'https' + '://jira.example/PROJ-7' }, { text: 'sub-task PROJ-9', url: null }]) && d.reopen === 'reopen of 001', d.links)
  const why = (text, build) => OW.data.escalationCause('ESCALATE\n\n## Why\n' + text + '\n', build || null)
  const causes = [why('The builder is blocked:\n\nNo database.', 'STATUS: BLOCKED\n\n### Live data request\n1. q\n'), why('The gate failed in round 3, the last allowed round.'), why('Review rounds exhausted. Outstanding'),
    why('The branch conflicts with main in: a.py'), why('The gate failed after syncing with main.'), OW.data.escalationCause('ESCALATE\n\n## Why\nRisky.\n\n## For the human\nLook.\n', null), why('???'), OW.data.escalationCause(null, null)]
  check('the five escalation causes are told apart; anything else is unknown',
    same(causes.map((x) => x.kind), ['builder-blocked', 'gate-failed', 'rounds-exhausted', 'merge-failed', 'merge-failed', 'approver', 'unknown', 'unknown']) && causes[0].keyNeeded && !causes[1].keyNeeded, causes)

  // ---- Motion: how a move is walked ----------------------------------------------
  const M = OW.motion
  check('a move that skipped stages walks the stages between', same(M.stagePath('build', 'approve'), ['build', 'gate', 'review', 'approve']))
  const far = M.plan('intake', 'approve')
  check('at most three hops are played, then it snaps', far.hops === 5 && far.legs.length === 3 && far.snap && !M.plan('intake', 'spec').snap, far)
  check('rework rides the overhead rail; a failed gate goes back along the belt', M.route('review', 'build').some((n) => n.startsWith('rail')) && same(M.route('gate', 'build'), ['gate', 'build']))
  const legal = Object.entries(T.transitions).flatMap(([from, tos]) => [...tos, 'merged'].map((to) => [from, to]))
  const stuck = legal.filter(([from, to]) => { const p = M.plan(from, to); return !p || p.hops !== 1 || p.legs[0][0] !== from || p.legs[0][p.legs[0].length - 1] !== to })
  check('every legal move has a path, start to end', stuck.length === 0, stuck)
  check('a finished job, or an unknown stage, has no path: it is just placed', M.plan('merged', 'build') === null && M.plan('build', 'teleporting') === null && M.plan('teleporting', 'build') === null)
  check('a transit takes 1.5 to 5 seconds; catching up is faster', M.duration(1, 1) === 1500 && M.duration(999, 1) === 5000 && M.duration(999, 3) < 5000)

  const q = M.createQueue()
  for (const id of ['a', 'b', 'c', 'd']) q.push({ job: id, from: 'build', to: 'gate' }, 0)
  let t = q.tick(100)
  check('two transits at once; the rest wait', same(t.started.map((x) => x.job), ['a', 'b']) && same(q.size(), { waiting: 2, active: 2 }))
  q.push({ job: 'e', from: 'review', to: 'needs-human' }, 200)
  q.push({ job: 'c', from: 'gate', to: 'review' }, 300)
  q.finish('a'); t = q.tick(400)
  check('an escalation jumps the queue', same(t.started.map((x) => x.job), ['e']), t.started)
  q.finish('b'); t = q.tick(500)
  check('a job has one waiting move; a newer one moves its destination', same(t.started.map((x) => [x.job, x.from, x.to]), [['c', 'build', 'review']]), t.started)
  q.finish('e'); q.finish('c'); t = q.tick(10200)
  check('a move that waited over ten seconds is skipped, not replayed', t.started.length === 0 && same(t.skipped.map((x) => x.job), ['d']) && same(q.size(), { waiting: 0, active: 0 }), t)
  q.push({ job: 'f', from: 'build', to: 'gate' }, 0); q.tick(1); q.push({ job: 'f', from: 'gate', to: 'review' }, 2); t = q.tick(3)
  check('a job never plays two transits at once', t.started.length === 0 && q.state('f') === 'active' && q.size().waiting === 1)
  q.clear()
  check('clearing the queue forgets everything (a tab coming back)', same(q.size(), { waiting: 0, active: 0 }) && q.state('f') === null)

  // ---- The demo: the clean path, through the same data layer ----------------------
  const D = OW.demo
  const text = (run) => JSON.stringify([...run.files])
  check('the demo is a pure function of seed and time', text(D.build(3, 300)) === text(D.build(3, 300)) && text(D.build(3, 300)) !== text(D.build(4, 300)))
  let clock = 0
  const built = () => D.build(11, clock)
  const demo = OW.data.createStore({ now: () => D.EPOCH + clock * 1000, source: {
    async text(url) { const x = built().files.get(url); if (x === undefined) throw Object.assign(new Error('404'), { status: 404 }); return x },
    async list(url) { if (url !== 'jobs/') throw Object.assign(new Error('404'), { status: 404 }); return built().folders.map((f) => f + '/') } } })
  const moves = {}, kinds = new Set(), seen = new Set(); let first = null, ok = true, most = 0
  for (clock = 0; clock <= 400; clock += 0.5) {
    r = await demo.poll(); ok = ok && r.ok
    most = Math.max(most, r.snapshot.jobs.filter((x) => x.live).length)
    for (const e of r.events) {
      kinds.add(e.type)
      if (e.type === 'arrive') { seen.add(e.job); if (!first) first = { id: e.job, at: clock } }
      if (e.type === 'move') (moves[e.job] = moves[e.job] || []).push([e.from, e.to, clock])
      if (e.type === 'verdict' && e.verdict !== 'PASS') ok = false
    }
  }
  const mine = moves[first.id]
  check('a demo job walks the clean path, one stage at a time', ok && same(mine.map((m) => m[1]), T.demo.scenarios[0].steps.slice(1).map((s) => s.stage)) && mine.every((m, i) => i === 0 || m[0] === mine[i - 1][1]), mine)
  check('every demo move is one the factory makes', Object.values(moves).flat().every(([from, to]) => T.transitions[from].includes(to) || to === 'merged'))
  check('intake to merged takes about 90 seconds', Math.abs(mine[mine.length - 1][2] - first.at - 90) < 6, mine[mine.length - 1][2] - first.at)
  check('the demo makes every kind of event the clean path has', ['arrive', 'move', 'new-round', 'gate-result', 'verdict', 'decision', 'coin'].every((k) => kinds.has(k)), [...kinds])
  check('the demo keeps the bays busy, never past concurrency by much', most >= 3 && most <= 4, most)
  clock = 5000; r = await demo.poll()
  check('finished demo jobs age: compact, then hidden and counted', r.ok && r.snapshot.jobs.some((x) => x.compact) && r.snapshot.jobs.some((x) => x.done && !x.compact) && r.snapshot.hidden > 0)
  clock = 500000; r = await demo.poll()
  const sizes = demo.cacheSizes()
  check('a long demo run stays small: old job folders go, and the caches with them', r.ok && built().folders.length <= 31 && sizes.rounds + sizes.decisions <= 62, [built().folders.length, sizes])
})().catch((err) => { console.log('FAIL the logic checks ran to the end  [' + JSON.stringify(String(err && err.stack || err)) + ']') })
"""

node = shutil.which("node")
if node:
    r = subprocess.run([node, "-", str(WORLD)], input=LOGIC, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=BASE_ENV, timeout=120)
    lines = [l for l in r.stdout.splitlines() if l.startswith(("PASS ", "FAIL "))]
    for line in lines:
        name, _, detail = line[5:].partition("  [")
        check(name, line.startswith("PASS "), detail.rstrip("]"))
    check("the logic checks ran", r.returncode == 0 and len(lines) > 40, (r.stdout + r.stderr)[-2000:])
else:
    print("SKIP the page's logic checks (data, world state, motion, demo): no node on PATH")

check.finish()
