/* Opal Works: start-up. Reads the URL, picks where the job files come from (the
   server, or the demo), and runs the loop: poll, place, show.

   ?demo=1            the scripted demo instead of the real jobs/ folder
   &seed=<n>          make the demo repeatable
   &speed=<x>         run the demo's clock x times faster
   &at=<seconds>      start the demo's clock here, to watch one part of it
   &freeze=<seconds>  hold the demo at one moment, for screenshots */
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

  const demo = on('demo') ? OW.demo.createSource({ seed: number('seed'), speed: number('speed'), freeze: number('freeze'), at: number('at') }) : null
  const store = OW.data.createStore({
    source: demo || serverSource(),
    now: demo ? demo.now : undefined,
    isColor: (c) => CSS.supports('color', c),
  })

  let snapshot = null
  let world = null
  let hovered = null // the job under the pointer or the keyboard
  let opened = null // the job whose panel is open
  let opener = null // what to give focus back to when the panel closes
  let lastSeq = 0
  let snapNext = false

  const hud = OW.hud.create({
    demo: Boolean(demo),
    onOpen: open,
    onClose: close,
    onHover: (id) => { hovered = id; show() },
  })
  const view = OW.render.create({
    canvas: document.getElementById('world'),
    layer: document.getElementById('products'),
    still: Boolean(demo && demo.frozen),
    onOpen: open,
    onHover: (id) => { hovered = id; show() },
  })
  if (!view) {
    // No canvas to draw on: the list is the page.
    document.body.classList.add('no-canvas')
    hud.tray(true)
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
    const focused = snapshot.byId.get(hovered || opened) || null
    hud.banner(snapshot.problems)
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
      // The last known world stays up; only the status says the factory can't be read.
      hud.status(false, result.snapshot ? `Can't read the factory (${result.error}). Showing it as last seen.` : result.error)
      return
    }
    snapshot = result.snapshot
    world = OW.state.place(snapshot, world)
    // First load, a hidden tab, or the first poll after coming back: no replay, just the state.
    const animate = !result.first && !document.hidden && !snapNext
    snapNext = false
    if (view) view.update(world, snapshot, animate ? result.events : null)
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

  // For checking the page by hand, and for the debug panel to come.
  OW.app = {
    store, demo,
    get snapshot() { return snapshot },
    get world() { return world },
    inspect: () => (view ? view.inspect() : null),
    camera: () => (view ? view.camera() : null),
  }
})(globalThis.OpalWorks = globalThis.OpalWorks || {})
