/* Opal Works: start-up. Reads the URL, picks where the job files come from (the
   server, or the demo), and runs the loop: poll, place, show.

   ?demo=1            the scripted demo instead of the real jobs/ folder
   &seed=<n>          make the demo repeatable
   &speed=<x>         run the demo's clock x times faster
   &at=<seconds>      start the demo's clock here, to watch one part of it
   &freeze=<seconds>  hold the demo at one moment, for screenshots
   ?camera=tour       start with the Tour camera (overview: without it); the
                      choice is remembered, and the URL wins
   ?debug=1           the debug panel: force a demo job to a stage, cut the
                      power, pause the clock, see the numbers */
(function (OW) {
  const params = new URLSearchParams(location.search)
  const on = (name) => params.has(name) && !['0', 'false', 'off'].includes(params.get(name))
  const number = (name) => {
    const v = Number(params.get(name))
    return params.get(name) && Number.isFinite(v) ? v : null
  }

  // The server's files, read the way the board reads them.
  function serverSource() {
    const failed = (url, status) => Object.assign(new Error(`${url}: HTTP ${status}`), { status })
    const fromDisk = () => new Error('Opened as a file, so Opal Works can\'t read jobs/. Run factory/bin/dashboard '
      + '(/factory run starts it) and open world.html at the address it prints, or add ?demo=1 for the demo')
    return {
      async text(url) {
        if (location.protocol === 'file:') throw fromDisk()
        const res = await fetch(url, { cache: 'no-store' })
        if (!res.ok) throw failed(url, res.status)
        return res.text()
      },
      // python -m http.server serves an HTML index for directories; read its links.
      async list(url) {
        if (location.protocol === 'file:') throw fromDisk()
        const res = await fetch(url, { cache: 'no-store' })
        if (!res.ok) throw failed(url, res.status)
        const doc = new DOMParser().parseFromString(await res.text(), 'text/html')
        return [...doc.querySelectorAll('a')].flatMap((a) => {
          try { return [decodeURIComponent(a.getAttribute('href'))] } catch { return [] }
        })
      },
    }
  }

  // A preference that outlives the page. localStorage can throw (private windows, blocked storage).
  const remember = (key, value) => { try { localStorage.setItem(`opalworks.${key}`, value) } catch { /* not remembered, then */ } }
  const remembered = (key) => { try { return localStorage.getItem(`opalworks.${key}`) } catch { return null } }

  const demo = on('demo') ? OW.demo.createSource({ seed: number('seed'), speed: number('speed'), freeze: number('freeze'), at: number('at') }) : null
  // The debug panel can cut the power: every read then fails the way it does when the server is gone.
  const files = demo || serverSource()
  let cut = false
  const gone = () => Promise.reject(new TypeError('Failed to fetch (power cut from the debug panel)'))
  const store = OW.data.createStore({
    source: { text: (url) => (cut ? gone() : files.text(url)), list: (url) => (cut ? gone() : files.list(url)) },
    now: demo ? demo.now : undefined,
    isColor: (c) => CSS.supports('color', c),
  })

  let snapshot = null
  let world = null
  let hovered = null // the job under the pointer or the keyboard
  let opened = null // the job whose panel is open
  let opener = null // what to give focus back to when the panel closes
  let alarmed = null // the job that just came to need a human: the plate is its, while the siren is on
  let lastSeq = 0
  let snapNext = false
  let failures = 0
  let touring = ['tour', 'overview'].includes(params.get('camera')) ? params.get('camera') === 'tour' : remembered('camera') === 'tour'

  const hud = OW.hud.create({
    demo: Boolean(demo),
    onOpen: open,
    onClose: close,
    onHover: (id) => { hovered = id; show() },
    onTour: (wanted) => tour(wanted, true),
  })
  const view = OW.render.create({
    canvas: document.getElementById('world'),
    layer: document.getElementById('products'),
    still: Boolean(demo && demo.frozen),
    tour: touring,
    onOpen: open,
    onHover: (id) => { hovered = id; show() },
  })
  if (!view) {
    // No canvas to draw on: the list is the page.
    document.body.classList.add('no-canvas')
    hud.tray(true)
  }

  hud.tour(touring)

  // The Tour camera on or off; a choice made on the page is remembered.
  function tour(wanted, keep = false) {
    touring = wanted
    if (keep) remember('camera', wanted ? 'tour' : 'overview')
    hud.tour(wanted)
    if (view) view.tour(wanted)
  }

  function open(id, from) {
    opened = id
    opener = from || document.activeElement
    show({ focus: true })
  }

  function close() {
    opened = null
    show()
    if (opener && opener.isConnected) opener.focus()
    opener = null
  }

  // The HUD and the focus ring, from what is known now.
  function show({ focus = false } = {}) {
    if (!snapshot) return
    if (opened && !snapshot.byId.has(opened)) opened = null
    if (hovered && !snapshot.byId.has(hovered)) hovered = null
    // While its siren is on, a job that just came to need a human has the plate, unless someone is looking at another.
    const live = alarmed && performance.now() < alarmed.until && snapshot.byId.has(alarmed.id) && snapshot.byId.get(alarmed.id).stage === 'needs-human'
    if (alarmed && !live) alarmed = null
    const focused = snapshot.byId.get(hovered || opened || (live ? alarmed.id : null)) || null
    hud.banner(snapshot.problems)
    hud.alerts(snapshot)
    hud.plate(focused, snapshot)
    hud.items(snapshot)
    hud.panel(opened ? snapshot.byId.get(opened) : null, store.now(), { focus })
    if (view) view.select(focused ? focused.id : null)
  }

  async function poll() {
    const result = await store.poll()
    if (result.seq <= lastSeq) return // the same poll, already handled
    lastSeq = result.seq
    if (!result.ok) {
      // The last known world stays up, with the power out; the lantern says why the factory can't be read.
      hud.status(false, result.snapshot ? 'connection lost' : 'no connection')
      hud.outage(result.error, Boolean(result.snapshot))
      if (view) view.power(false)
      // More than one poll missed: what happened meanwhile is not replayed when it is back.
      if (++failures > 1) snapNext = true
      return
    }
    failures = 0
    hud.outage(null)
    if (view) view.power(true)
    snapshot = result.snapshot
    world = OW.state.place(snapshot, world)
    // First load, a hidden tab, or the first poll after coming back: no replay, just the state.
    const animate = !result.first && !document.hidden && !snapNext
    snapNext = false
    if (view) view.update(world, snapshot, animate ? result.events : null)
    if (animate) {
      const escalation = result.events.filter((e) => e.type === 'move' && e.to === 'needs-human').pop()
      if (escalation) {
        alarmed = { id: escalation.job, until: performance.now() + OW.alarm.totalMs }
        setTimeout(show, OW.alarm.totalMs + 50)
      }
    }
    show()
    hud.status(true, `${demo ? 'demo' : 'jobs/'} · ${new Date().toLocaleTimeString()}`)
  }

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) return
    snapNext = true
    if (view) view.snap()
    poll()
  })

  poll()
  setInterval(poll, OW.tables.timing.pollMs)

  // For checking the page by hand, and for the debug panel.
  OW.app = {
    store, demo, poll, tour,
    get snapshot() { return snapshot },
    get world() { return world },
    get touring() { return touring },
    get cut() { return cut },
    // Cut the power, or give it back: every read fails while it is cut.
    power(off) { cut = off === true; poll() },
    inspect: () => (view ? view.inspect() : null),
    camera: () => (view ? view.camera() : null),
  }
  if (on('debug')) OW.debug.create({ app: OW.app, root: document.getElementById('debug') })
})(globalThis.OpalWorks = globalThis.OpalWorks || {})
