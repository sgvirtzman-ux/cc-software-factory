/* Opal Works: the demo (?demo=1).

   A stand-in for the server: scripted jobs, written as the files the factory
   would write, read through the same data layer as the real thing. Nothing is
   fetched. The whole fake factory is a pure function of (seed, seconds), so
   ?seed= makes a run repeatable and ?freeze= holds it at one moment.

   Phase 1 of the epic covers the clean path: code jobs that go from intake to
   merged with every verdict a PASS. The scenario lives in tables.js. */
(function (OW) {
  const D = OW.tables.demo
  const STEPS = D.scenarios[0].steps
  const EPOCH = Date.UTC(2026, 0, 5, 9, 0, 0)
  const COST = { intake: 0, spec: 0.04, build: 0.13, gate: 0.44, review: 0.44, approve: 0.71, merging: 0.76, merged: 0.76 }

  function seeded(seed) {
    let s = seed >>> 0
    return () => {
      s = (s + 0x6d2b79f5) >>> 0
      let t = Math.imul(s ^ (s >>> 15), 1 | s)
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296
    }
  }

  const stamp = (seconds) => new Date(EPOCH + seconds * 1000).toISOString().replace(/\.\d+Z$/, 'Z')
  const slug = (title) => title.replace(/^Demo:\s*/, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').split('-').filter(Boolean).slice(0, 4).join('-')

  // Job number k of a run: who it is and when each of its stages starts.
  function script(seed, k) {
    const rand = seeded(seed * 7919 + k * 104729 + 1)
    const title = D.titles[(k + seed) % D.titles.length]
    const variant = D.variants[Math.floor(rand() * D.variants.length)]
    const start = k * D.everySeconds + rand() * 6
    // Each stage a little longer or shorter, the whole run still the scripted length.
    const raw = STEPS.map((s) => s.seconds * (0.85 + rand() * 0.3))
    const scale = STEPS.reduce((n, s) => n + s.seconds, 0) / raw.reduce((n, s) => n + s, 0)
    const begins = []
    let at = 0
    for (const r of raw) { begins.push(at); at += r * scale }
    const reviewers = { ...D.config.routing[variant.risk] }
    for (const s of variant.surfaces) Object.assign(reviewers, D.config.surface_reviewers[s])
    const advisory = D.config.advisory_reviewers.filter((r) => r in reviewers)
    return { k, id: `${String(k + 1).padStart(3, '0')}-${slug(title)}`, title, variant, start, begins, reviewers, advisory }
  }

  // The files job `s` has written by second `t`, or null before its folder exists.
  function jobFiles(s, t) {
    const tau = t - s.start
    if (tau < 0) return null
    const files = new Map()
    if (tau < 1.5) return files // the folder is there a moment before job.json is
    let i = 0
    while (i < STEPS.length - 1 && tau >= s.begins[i + 1]) i++
    const stage = STEPS[i].stage
    const index = (name) => STEPS.findIndex((x) => x.stage === name)
    const reached = (name) => i >= index(name)
    const into = (name) => (tau - s.begins[index(name)]) / (s.begins[index(name) + 1] - s.begins[index(name)])
    const names = Object.keys(s.reviewers)

    files.set('issue.md', `# ${s.title}\n\nA scripted issue for the Opal Works demo.\n`)
    if (reached('spec') || into('intake') > 0.85) {
      files.set('intake.md', `DECISION: ACCEPT\nRISK: ${s.variant.risk}\nSURFACES: ${s.variant.surfaces.join(', ') || 'none'}\nRESCOPED: no\n\n## Summary\n- Accepted as written\n`)
    }
    if (reached('build')) files.set('spec.md', `# ${s.title}\n`)
    if (reached('gate') || (reached('build') && into('build') > 0.95)) files.set('build.md', 'STATUS: READY\n\n## Summary\n- Built\n')
    const gated = reached('review') || (stage === 'gate' && into('gate') > 0.6)
    if (gated) files.set('round-1/checks.md', 'GATE: PASS\n\n## Summary\n- checks.sh passed\n')
    const verdicts = {}
    names.forEach((r, n) => {
      const done = reached('approve') || (stage === 'review' && into('review') > 0.35 + (0.55 * n) / names.length)
      verdicts[r] = done ? 'PASS' : 'pending'
      if (done) files.set(`round-1/review-${r}.md`, 'VERDICT: PASS\n\n## Summary\n- Looks right\n')
    })
    if (reached('merging') || (stage === 'approve' && into('approve') > 0.7)) files.set('decision.md', 'APPROVE\n\n## Summary\n- Every review passed\n')

    const done = stage === 'merged'
    files.set('job.json', JSON.stringify({
      id: s.id, issue: 101 + s.k, title: s.title, issue_url: null,
      pr: reached('gate') ? 201 + s.k : null, pr_url: null,
      branch: `factory/${s.id}`, repo: null, worktree: null,
      stage, round: reached('build') ? 1 : 0, round_limit: D.config.max_rounds,
      // `job sync` copies intake.md in when the job moves on, not before.
      intake: reached('spec') ? { decision: 'ACCEPT', rescoped: false, risk: s.variant.risk, repo: null, surfaces: s.variant.surfaces } : null,
      agents: reached('spec') ? { reviewers: s.reviewers, ...(s.advisory.length ? { advisory: s.advisory } : {}) } : null,
      ...(reached('spec') ? { deliverable: 'code' } : {}),
      gate: reached('review') ? 'PASS' : null,
      reviews: reached('review') ? verdicts : {},
      cost_usd: Math.round((COST[stage] + (reached('approve') ? 0.12 * names.length : 0)) * 100) / 100,
      started: stamp(s.start + 1.5),
      ended: done ? stamp(s.start + s.begins[STEPS.length - 1]) : null,
    }, null, 2))
    return files
  }

  // Every file of the fake factory at second `t`: "jobs/<id>/<file>" -> text.
  // A job's folder goes away `keepSeconds` after it started, as when someone
  // tidies factory/jobs/, so a long run never grows.
  function build(seed, t) {
    const files = new Map([['config.json', JSON.stringify(D.config)]])
    const folders = []
    const first = Math.max(0, Math.ceil((t - D.keepSeconds) / D.everySeconds))
    for (let k = first; k * D.everySeconds <= t; k++) {
      const s = script(seed, k)
      const own = jobFiles(s, t)
      if (!own) continue
      folders.push(s.id)
      for (const [name, text] of own) files.set(`jobs/${s.id}/${name}`, text)
    }
    return { files, folders }
  }

  const missing = (url) => Object.assign(new Error(`${url}: HTTP 404`), { status: 404 })

  // The `source` the data layer reads, in place of the server.
  function createSource({ seed = null, speed = null, freeze = null } = {}) {
    const run = seed === null ? Math.floor(Math.random() * 1e6) : Math.abs(Math.floor(seed))
    const rate = speed !== null && speed > 0 ? speed : 1
    const began = performance.now()
    const seconds = () => (freeze !== null ? Math.max(0, freeze) : D.startSeconds + ((performance.now() - began) / 1000) * rate)
    let built = null
    let builtAt = -Infinity
    // One poll reads many files; give them all the same moment.
    const fs = () => {
      if (performance.now() - builtAt > 200) { built = build(run, seconds()); builtAt = performance.now() }
      return built
    }
    return {
      seed: run,
      frozen: freeze !== null,
      seconds,
      now: () => EPOCH + seconds() * 1000,
      async text(url) {
        const text = fs().files.get(url)
        if (text === undefined) throw missing(url)
        return text
      },
      async list(url) {
        if (url === 'jobs/') return fs().folders.map((f) => `${f}/`)
        throw missing(url)
      },
    }
  }

  OW.demo = { createSource, build, script, jobFiles, EPOCH }
})(globalThis.OpalWorks = globalThis.OpalWorks || {})
