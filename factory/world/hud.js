/* Opal Works: the HUD. The title plate, the Items list and the job panel.

   Plain DOM over the canvas, built from the same job views the world is. The
   Items list holds everything the island shows and needs no canvas at all.

   Job titles come from issue text, which is untrusted: everything here goes in
   as text nodes and attributes, never as markup. */
(function (OW) {
  const SHORT = OW.data.SHORT
  const MAX_COINS = 12
  const MARK = { PASS: '✓', CHANGES: '△', FAIL: '×', pending: '·' }

  const $ = (id) => document.getElementById(id)
  const money = (n) => `$${n.toFixed(2)}`

  // el('a', { class, href, text, onclick }, ...children): strings become text.
  function el(tag, props, ...children) {
    const node = document.createElement(tag)
    for (const [key, value] of Object.entries(props || {})) {
      if (value === null || value === undefined || value === false) continue
      if (key === 'text') node.textContent = value
      else if (key.startsWith('on')) node.addEventListener(key.slice(2), value)
      else node.setAttribute(key, value === true ? '' : value)
    }
    node.append(...present(children))
    return node
  }

  const present = (children) => children.flat().filter((c) => c !== null && c !== undefined && c !== false)
  // Replace what a node holds; nothing for a null, so a missing part is just missing.
  const fill = (node, ...children) => node.replaceChildren(...present(children))

  // Redraw a part only when what it shows has changed, so a poll every two
  // seconds doesn't pull focus or a hover out from under anyone.
  function changed(node, what) {
    const key = JSON.stringify(what)
    if (node.dataset.shown === key) return false
    node.dataset.shown = key
    return true
  }

  // ---- Verdict chips: the board's labels and values -------------------------

  function chip(label, verdict, waiting, title, advisory) {
    const cls = ['PASS', 'CHANGES', 'FAIL'].includes(verdict) ? verdict : verdict === 'pending' ? (waiting ? 'wait' : '') : 'bad'
    return el('span', { class: `chip ${advisory ? 'adv' : ''} ${cls}`, title: `${title}: ${verdict}` },
      el('span', { class: 'mark', 'aria-hidden': 'true', text: MARK[verdict] || '?' }),
      label,
      el('span', { class: 'sr', text: ` ${verdict}${advisory ? ', advisory' : ''}` }))
  }

  function roundRow(view, r) {
    const current = r.round === view.round
    const cells = [chip('gate', r.gate, current && view.stage === 'gate', 'gate', false)]
    if (r.gate === 'PASS') {
      for (const name of view.reviewers) {
        const adv = view.advisory.includes(name)
        cells.push(chip(SHORT[name] || name, r.reviews[name] || 'pending', current && view.stage === 'review',
          adv ? `${name} (advisory)` : name, adv))
      }
    }
    return el('div', { class: 'round' }, el('span', { class: 'r', text: `R${r.round}` }), el('span', { class: 'cells' }, cells))
  }

  const where = (view) => (view.known ? view.districtName : `Unknown stage "${view.stage}"`)
    + (view.round ? `, round ${view.round}` : '')

  const waiting = (view) => (view.stage === 'needs-human'
    ? `needs a human${view.cause && view.cause.text ? `: ${view.cause.text}` : ''}`
    : view.flag)

  // Workspace mode: the job's repo, in the color the board gives it.
  function repoTag(view) {
    if (!view.repo) return null
    const tag = el('span', { class: 'repo', text: view.repo })
    tag.style.setProperty('--repo', view.repoColor)
    return tag
  }

  function links(view) {
    return view.links.map((l) => (l.url
      ? el('a', { href: l.url, target: '_blank', rel: 'noopener', text: l.text })
      : el('span', { text: l.text })))
  }

  function create({ demo, onOpen, onClose, onHover }) {
    let trayOpen = false
    let panelFor = null

    // ---- Status, banner ----------------------------------------------------

    function status(ok, text) {
      const node = $('status')
      node.className = ok ? 'status' : 'status error'
      fill(node, el('span', { class: 'dot' }), text)
    }

    function banner(problems) {
      const node = $('banner')
      if (changed(node, problems)) fill(node, ...problems.map((p) => el('div', { class: 'banner', text: p })))
    }

    // ---- Title plate ---------------------------------------------------------

    function coins(view) {
      const slots = Math.min(view.roundLimit, MAX_COINS)
      const out = []
      for (let n = 1; n <= slots; n++) {
        const state = n < view.round || (n === view.round && !view.live) ? 'used' : n === view.round ? 'used now' : ''
        out.push(el('span', { class: `coin ${state}` }))
      }
      return out
    }

    function plate(view, snapshot) {
      const node = $('plate')
      const shown = view
        ? [view.id, view.title, view.stage, view.round, view.roundLimit, view.cost, view.risk, view.live, waiting(view), view.repo]
        : [snapshot.jobs.length, snapshot.running, snapshot.cost, snapshot.hidden]
      if (!changed(node, shown)) return
      node.classList.toggle('human', Boolean(view && view.stage === 'needs-human'))
      $('plate-row').hidden = !view
      if (!view) {
        const n = snapshot.jobs.length
        fill($('plate-kicker'), 'Opal Works')
        $('plate-title').textContent = n ? `${n} job${n === 1 ? '' : 's'} on the island` : 'No jobs on the island'
        $('plate-sub').textContent = `${snapshot.running} running · ${money(snapshot.cost)} API-equivalent`
          + (snapshot.hidden ? ` · ${snapshot.hidden} finished over ${snapshot.hideDays}d ago, hidden` : '')
        return
      }
      fill($('plate-kicker'), `${view.num} · ${view.slug}`,
        repoTag(view))
      $('plate-title').textContent = view.title
      $('plate-sub').textContent = [where(view), waiting(view)].filter(Boolean).join(' · ')
      const left = Math.max(0, view.roundLimit - view.round)
      fill($('plate-coins'), ...coins(view))
      $('plate-coins').setAttribute('aria-label', `round ${view.round} of ${view.roundLimit}`)
      fill($('plate-lives'), el('span', { class: 'times', 'aria-hidden': 'true', text: '×' }), String(left),
        el('span', { class: 'sr', text: ` round${left === 1 ? '' : 's'} left` }))
      $('plate-lives').title = `${left} round${left === 1 ? '' : 's'} left`
      $('plate-cost').textContent = money(view.cost)
      $('plate-risk').textContent = view.risk ? `${view.risk} risk` : ''
      $('plate-risk').className = `risk ${view.risk ? `risk-${view.risk}` : ''}`
    }

    // ---- Items: every job, as a list -----------------------------------------

    function row(view) {
      const r = view.verdicts
      return el('tr', { 'data-job': view.id, class: view.stage === 'needs-human' ? 'human' : null },
        el('td', { class: 'num', text: view.num }),
        el('td', { class: 'title' },
          el('button', { type: 'button', class: 'open', 'data-job': view.id, text: view.title })),
        el('td', {}, view.known ? `${view.districtName} · ${view.stage}` : el('span', { class: 'bad', text: `unknown stage "${view.stage}"` }),
          waiting(view) ? el('span', { class: `flag ${view.stage === 'needs-human' ? '' : 'wait'}`, text: ` ${waiting(view)}` }) : null),
        el('td', { class: 'num', text: view.round ? `${view.round}/${view.roundLimit}` : '—' }),
        el('td', {}, view.round && r ? roundRow(view, r) : '—'),
        el('td', { class: 'num', text: money(view.cost) }))
    }

    function items(snapshot) {
      const body = $('items-rows')
      const shown = snapshot.jobs.map((v) => [v.id, v.title, v.stage, v.round, v.roundLimit, v.cost, v.verdicts, waiting(v)])
      $('items-toggle').textContent = `Items · ${snapshot.jobs.length}`
      if (!changed(body, [shown, snapshot.hidden, snapshot.hideDays])) return
      const focus = document.activeElement && body.contains(document.activeElement) ? document.activeElement.dataset.job : null
      // Newest first, as in a column of the board.
      fill(body, ...[...snapshot.jobs].reverse().map(row))
      $('items-note').textContent = snapshot.hidden ? `${snapshot.hidden} finished over ${snapshot.hideDays}d ago, hidden`
        : snapshot.jobs.length ? '' : 'No jobs yet.'
      if (focus) {
        const again = [...body.querySelectorAll('button.open')].find((b) => b.dataset.job === focus)
        if (again) again.focus()
      }
    }

    function tray(open, { focus = false } = {}) {
      trayOpen = open
      $('items').hidden = !open
      $('items-toggle').setAttribute('aria-expanded', String(open))
      if (open && focus) $('items-close').focus()
    }

    // ---- The job panel -------------------------------------------------------

    // Show a job's panel, or hide it (view null). `focus` moves the keyboard in
    // when the panel has just been opened.
    function panel(view, nowMs, { focus = false } = {}) {
      const node = $('panel')
      if (!view) {
        panelFor = null
        node.hidden = true
        delete node.dataset.shown
        return
      }
      node.hidden = false
      const opened = panelFor !== view.id
      panelFor = view.id
      const time = OW.data.elapsed(view, nowMs)
      const rounds = view.rounds || (view.round && view.verdicts ? [view.verdicts] : [])
      if (changed(node, [view.id, view.title, view.stage, view.round, view.roundLimit, view.cost, view.risk, rounds, time,
        view.links, view.hint, waiting(view), view.repo, view.reopen, view.kind, view.filesCount])) {
        node.classList.toggle('human', view.stage === 'needs-human')
        fill($('panel-num'), `${view.num} · ${view.slug}`,
          repoTag(view))
        $('panel-title').textContent = view.title
        fill($('panel-where'), `${where(view)} · ${view.stage}`,
          waiting(view) ? el('span', { class: `flag ${view.stage === 'needs-human' ? '' : 'wait'}`, text: waiting(view) }) : null)
        fill($('panel-rounds'), ...rounds.map((r) => roundRow(view, r)),
          view.rounds === null && view.round > 1 ? el('div', { class: 'note', text: 'Earlier rounds are on the board.' }) : null)
        fill($('panel-meta'), ...[
          view.risk ? el('span', { class: `risk-${view.risk}`, text: `${view.risk} risk` }) : null,
          view.kind !== 'code' ? el('span', { text: view.kind === 'both' ? 'code + files' : 'files' }) : null,
          view.filesCount !== null ? el('span', { text: `${view.filesCount} file${view.filesCount === 1 ? '' : 's'}` }) : null,
          view.reopen ? el('span', { text: view.reopen }) : null,
          el('span', { text: money(view.cost) }),
          time ? el('span', { text: time }) : null,
        ])
        fill($('panel-links'), ...links(view))
        fill($('panel-hint'), ...view.hint.map((line) => el('div', { text: line })))
        $('panel-hint').hidden = !view.hint.length
        // The demo's jobs are scripted; the board has never heard of them.
        $('panel-board').hidden = demo
        $('panel-board').href = `dashboard.html#job=${encodeURIComponent(view.id)}`
        $('panel-demo').hidden = !demo
      }
      if (opened && focus) $('panel-title').focus()
    }

    // ---- Wiring ----------------------------------------------------------------

    $('demo-tag').hidden = !demo
    $('items-toggle').addEventListener('click', () => tray(!trayOpen, { focus: true }))
    $('items-close').addEventListener('click', () => { tray(false); $('items-toggle').focus() })
    $('panel-close').addEventListener('click', () => onClose())
    $('items-rows').addEventListener('click', (e) => {
      const tr = e.target.closest('tr[data-job]')
      if (tr) onOpen(tr.dataset.job, e.target.closest('button.open') || tr.querySelector('button.open'))
    })
    $('items-rows').addEventListener('mouseover', (e) => {
      const tr = e.target.closest('tr[data-job]')
      onHover(tr ? tr.dataset.job : null)
    })
    $('items-rows').addEventListener('mouseleave', () => onHover(null))
    $('items-rows').addEventListener('focusin', (e) => onHover(e.target.dataset.job || null))
    $('items-rows').addEventListener('focusout', () => onHover(null))
    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape') return
      if (panelFor) onClose()
      else if (trayOpen) { tray(false); $('items-toggle').focus() }
    })

    return { status, banner, plate, items, tray, panel, get trayOpen() { return trayOpen } }
  }

  OW.hud = { create }
})(globalThis.OpalWorks = globalThis.OpalWorks || {})
