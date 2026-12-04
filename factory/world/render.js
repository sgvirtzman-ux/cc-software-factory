/* Opal Works, layer 3: render and animation.

   Draws the island on one canvas and moves products toward where the world
   state says they are. It is never the source of truth: every pose here is on
   its way to a target from state.js. Phase 1 of the epic: districts are plain
   labeled blocks, products are plain gems and canisters.

   The scenery is drawn once to an offscreen canvas and reused; only products
   are drawn each frame. Over each product sits a transparent button, so a job
   can be hovered, focused, tabbed to and opened like any other control. */
(function (OW) {
  const T = OW.tables
  const HALF_W = 32 // a tile is 64 by 32 screen pixels at zoom 1, and one z is 32 up
  const HALF_H = 16
  const UP = 32
  const PRODUCT = 1.45 // how large a product is drawn, against the shapes below

  // The board's tokens. No new hues: every tint is one of these mixed with black or white.
  const C = {
    void: '#05070f', black: '#000000', white: '#ffffff',
    charcoal: '#0b0f1b', card: '#0f1424', line: '#1e2539', steel: '#151b2e', lifted: '#2a3350',
    cyan: '#00e5ff', blue: '#3b82f6', purple: '#885cfc', magenta: '#ec4899',
    pass: '#4ade80', amber: '#fbbf24',
    text: '#eceef4', muted: '#8b91a7', faint: '#5a6178',
  }
  const MONO = 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace'
  const SANS = '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif'

  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))
  // Hex in, hex out, so a mix can be mixed again.
  function mix(a, b, t) {
    const [p, q] = [rgb(a), rgb(b)]
    return '#' + p.map((v, i) => Math.round(v + (q[i] - v) * t).toString(16).padStart(2, '0')).join('')
  }
  const alpha = (hex, a) => `rgb(${rgb(hex).join(' ')} / ${a})`

  // A product's color says how its job stands, with the board's meanings.
  function tone(view) {
    if (!view.known) return 'unknown'
    if (view.stage === 'needs-human') return 'magenta'
    if (view.stage === 'needs-info' || view.stage === 'handoff') return 'amber'
    if (view.stage === 'rejected') return 'faint'
    if (view.done) return 'purple'
    return 'cyan'
  }
  const RAMPS = {
    cyan: ['#8cf6ff', '#00e5ff', '#0aa7bd', '#08616f'],
    purple: ['#b79bfd', '#885cfc', '#6340b8', '#3f2975'],
    magenta: ['#f59bc6', '#ec4899', '#b0336f', '#6e2045'],
    amber: [mix(C.amber, C.white, 0.5), C.amber, mix(C.amber, C.black, 0.3), mix(C.amber, C.black, 0.58)],
    faint: [C.muted, C.faint, mix(C.faint, C.black, 0.35), mix(C.faint, C.black, 0.6)],
    unknown: [C.muted, C.faint, mix(C.faint, C.black, 0.35), mix(C.faint, C.black, 0.6)],
  }

  const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2)
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v))

  // Deterministic scatter for the dust in the sky.
  function seeded(seed) {
    let s = seed >>> 0
    return () => {
      s = (s + 0x6d2b79f5) >>> 0
      let t = Math.imul(s ^ (s >>> 15), 1 | s)
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296
    }
  }

  const warned = new Set()
  function guard(what, draw) {
    try { draw() } catch (err) {
      if (!warned.has(what)) { warned.add(what); console.warn(`Opal Works: could not draw ${what}`, err) }
    }
  }

  // create() -> the renderer, or null where a canvas can't be drawn on (the
  // page then shows the list instead).
  function create({ canvas, layer, still = false, onHover, onOpen }) {
    const ctx = canvas.getContext('2d')
    if (!ctx) return null
    const geo = OW.state.geometry()
    const queue = OW.motion.createQueue()
    const sprites = new Map()
    const scene = document.createElement('canvas')
    const sctx = scene.getContext('2d')
    let world = null
    let snapshot = null
    let cam = { zoom: 1, ox: 0, oy: 0 }
    let size = { w: 0, h: 0, dpr: 1 }
    let sceneKey = null
    let selected = null
    let raf = 0
    let lastFrame = 0
    const t0 = performance.now()

    const screen = (x, y, z = 0) => ({
      x: (x - y) * HALF_W * cam.zoom + cam.ox,
      y: ((x + y) * HALF_H - z * UP) * cam.zoom + cam.oy,
    })

    // ---- Camera: the overview, fitted to the window ------------------------

    function fit() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const w = canvas.clientWidth
      const h = canvas.clientHeight
      size = { w, h, dpr }
      for (const c of [canvas, scene]) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr) }
      let [x0, x1, y0, y1] = [Infinity, -Infinity, Infinity, -Infinity]
      for (const p of geo.outline) {
        const [sx, sy] = [(p.x - p.y) * HALF_W, (p.x + p.y) * HALF_H]
        x0 = Math.min(x0, sx); x1 = Math.max(x1, sx); y0 = Math.min(y0, sy); y1 = Math.max(y1, sy)
      }
      y1 += geo.depth * UP
      // Room for the HUD: the title plate above, the pills below.
      const inset = { top: clamp(h * 0.11, 12, 96), bottom: clamp(h * 0.07, 12, 64), side: clamp(w * 0.015, 8, 28) }
      const zoom = Math.max(0.05, Math.min((w - inset.side * 2) / (x1 - x0), (h - inset.top - inset.bottom) / (y1 - y0)))
      cam = {
        zoom,
        ox: w / 2 - ((x0 + x1) / 2) * zoom,
        oy: inset.top + (h - inset.top - inset.bottom) / 2 - ((y0 + y1) / 2) * zoom,
      }
      sceneKey = null
      place()
    }

    // ---- Scenery, drawn once per layout ------------------------------------

    function poly(g, points, fill) {
      g.beginPath()
      points.forEach((p, i) => (i ? g.lineTo(p.x, p.y) : g.moveTo(p.x, p.y)))
      g.closePath()
      g.fillStyle = fill
      g.fill()
    }

    function corners(r, z) {
      return [screen(r.x, r.y, z), screen(r.x + r.w, r.y, z), screen(r.x + r.w, r.y + r.h, z), screen(r.x, r.y + r.h, z)]
    }

    function drawSky(g) {
      const sky = g.createLinearGradient(0, 0, 0, size.h)
      sky.addColorStop(0, mix(C.void, C.cyan, 0.07))
      sky.addColorStop(0.55, C.void)
      sky.addColorStop(1, C.black)
      g.fillStyle = sky
      g.fillRect(0, 0, size.w, size.h)
      const rand = seeded(7)
      for (let i = 0; i < 140; i++) {
        g.fillStyle = alpha(C.text, 0.08 + rand() * 0.3)
        g.fillRect(rand() * size.w, rand() * size.h, 1 + rand(), 1 + rand())
      }
    }

    function drawIsland(g) {
      const top = geo.outline.map((p) => screen(p.x, p.y))
      const drop = geo.depth * UP * cam.zoom
      // The glow pooled under the island.
      const centre = OW.state.toTile(T.island.at[0], T.island.at[1])
      const mid = screen(centre.x, centre.y)
      const glow = g.createRadialGradient(mid.x, mid.y + drop, 0, mid.x, mid.y + drop, size.w * 0.55)
      glow.addColorStop(0, alpha(C.blue, 0.2))
      glow.addColorStop(0.5, alpha(C.purple, 0.07))
      glow.addColorStop(1, alpha(C.purple, 0))
      g.fillStyle = glow
      g.fillRect(0, 0, size.w, size.h)
      // The cliff: each edge of the outline, dropped.
      const cliff = g.createLinearGradient(0, mid.y, 0, mid.y + (top.reduce((m, p) => Math.max(m, p.y), 0) - mid.y) + drop)
      cliff.addColorStop(0, C.steel)
      cliff.addColorStop(1, C.black)
      top.forEach((p, i) => {
        const q = top[(i + 1) % top.length]
        poly(g, [p, q, { x: q.x, y: q.y + drop }, { x: p.x, y: p.y + drop }], cliff)
      })
      poly(g, top, C.card)
      // Tiles, and the harbor, clipped to the ground.
      g.save()
      g.beginPath()
      top.forEach((p, i) => (i ? g.lineTo(p.x, p.y) : g.moveTo(p.x, p.y)))
      g.closePath()
      g.clip()
      let [x0, x1, y0, y1] = [Infinity, -Infinity, Infinity, -Infinity]
      for (const p of geo.outline) { x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y) }
      g.strokeStyle = alpha(C.line, 0.55)
      g.lineWidth = 1
      g.beginPath()
      for (let x = Math.ceil(x0); x <= x1; x += 2) { const [a, b] = [screen(x, y0), screen(x, y1)]; g.moveTo(a.x, a.y); g.lineTo(b.x, b.y) }
      for (let y = Math.ceil(y0); y <= y1; y += 2) { const [a, b] = [screen(x0, y), screen(x1, y)]; g.moveTo(a.x, a.y); g.lineTo(b.x, b.y) }
      g.stroke()
      const water = corners(geo.harbor.rect, 0)
      poly(g, water, mix(C.blue, C.black, 0.62))
      g.strokeStyle = alpha(C.blue, 0.45)
      g.beginPath()
      for (let i = 1; i < 6; i++) {
        const f = i / 6
        const a = screen(geo.harbor.rect.x + geo.harbor.rect.w * 0.12, geo.harbor.rect.y + geo.harbor.rect.h * f)
        const b = screen(geo.harbor.rect.x + geo.harbor.rect.w * 0.88, geo.harbor.rect.y + geo.harbor.rect.h * f)
        g.moveTo(a.x, a.y); g.lineTo(b.x, b.y)
      }
      g.stroke()
      g.restore()
      const h = geo.harbor.rect
      caption(g, geo.harbor.name, screen(h.x + h.w * 0.45, h.y + h.h * 0.45), false)
    }

    const PATHS = {
      belt: { width: 0.5, base: mix(C.line, C.blue, 0.22), dash: C.blue, dashAlpha: 0.9 },
      rescue: { width: 0.24, base: C.line, dash: C.muted, dashAlpha: 0.5 },
      chute: { width: 0.24, base: C.steel, dash: C.faint, dashAlpha: 0.6 },
      rail: { width: 0.2, base: C.lifted, dash: C.amber, dashAlpha: 0.7 },
    }

    function drawPaths(g) {
      const z = cam.zoom
      for (const kind of ['chute', 'rescue', 'belt', 'rail']) {
        const style = PATHS[kind]
        for (const e of geo.edges.filter((x) => x.kind === kind)) {
          const [p, q] = [geo.nodes.get(e.a), geo.nodes.get(e.b)]
          const [a, b] = [screen(p.x, p.y, p.z), screen(q.x, q.y, q.z)]
          if (kind === 'rail') {
            // The rework rail runs overhead: a pylon under each joint.
            g.strokeStyle = C.lifted
            g.lineWidth = Math.max(1, 3 * z)
            for (const n of [p, q]) {
              if (!n.z) continue
              const [hi, lo] = [screen(n.x, n.y, n.z), screen(n.x, n.y, OW.state.liftAt(n.x, n.y))]
              g.beginPath(); g.moveTo(hi.x, hi.y); g.lineTo(lo.x, lo.y); g.stroke()
            }
          }
          g.lineCap = 'round'
          g.strokeStyle = style.base
          g.lineWidth = Math.max(2, style.width * HALF_W * 2 * z)
          g.setLineDash([])
          g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke()
          g.strokeStyle = alpha(style.dash, style.dashAlpha)
          g.lineWidth = Math.max(1, 2 * z)
          g.setLineDash([6 * z, 9 * z])
          g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke()
          g.setLineDash([])
        }
      }
      // Where the paths meet off a district: a node dot, as on a map.
      for (const [name, n] of geo.nodes) {
        if (n.station) continue
        const p = screen(n.x, n.y, n.z)
        g.fillStyle = name === 'tube' ? C.cyan : name.startsWith('rail') ? mix(C.amber, C.black, 0.25) : C.lifted
        g.beginPath(); g.ellipse(p.x, p.y, 9 * z, 4.5 * z, 0, 0, Math.PI * 2); g.fill()
      }
      const tube = geo.nodes.get('tube')
      caption(g, 'tracker', screen(tube.x, tube.y), false)
    }

    function caption(g, text, at, lit) {
      const px = clamp(12.5 * cam.zoom, 9, 15)
      g.font = `700 ${px}px ${SANS}`
      if ('letterSpacing' in g) g.letterSpacing = `${px * 0.09}px`
      g.textAlign = 'center'
      g.textBaseline = 'top'
      g.lineJoin = 'round'
      g.lineWidth = 4
      g.strokeStyle = alpha(C.black, 0.85)
      const y = at.y + 8 * cam.zoom
      g.strokeText(text.toUpperCase(), at.x, y)
      g.fillStyle = lit ? C.text : C.muted
      g.fillText(text.toUpperCase(), at.x, y)
      if ('letterSpacing' in g) g.letterSpacing = '0px'
    }

    function drawDistrict(g, d) {
      const hue = d.hue === 'amber' ? C.amber : C[d.hue] || C.faint
      // A district with work in it is lit; an idle one falls back into shadow.
      // The Alarm Bay shows no pink at all until a job needs a human.
      const tint = d.lit ? 0.24 : d.litOnly ? 0 : 0.08
      const top = mix(d.lit ? C.lifted : C.line, hue, tint)
      const [a, b, c, e] = corners(d.rect, d.lift)
      const [, b0, c0, e0] = corners(d.rect, 0)
      poly(g, [e, c, c0, e0], mix(top, C.black, 0.45))
      poly(g, [c, b, b0, c0], mix(top, C.black, 0.62))
      poly(g, [a, b, c, e], top)
      for (const pad of world.pads.filter((p) => p.district === d.id)) {
        const p = screen(pad.x, pad.y, pad.z)
        const r = 1.05 * pad.scale * HALF_W * cam.zoom
        g.beginPath(); g.ellipse(p.x, p.y, r, r / 2, 0, 0, Math.PI * 2)
        if (pad.free) {
          g.setLineDash([4, 4]); g.strokeStyle = alpha(C.muted, 0.5); g.lineWidth = 1; g.stroke(); g.setLineDash([])
        } else {
          g.fillStyle = alpha(hue, 0.22); g.fill()
        }
      }
      caption(g, d.name, c0, d.lit)
    }

    function drawScene() {
      const g = sctx
      g.setTransform(size.dpr, 0, 0, size.dpr, 0, 0)
      g.clearRect(0, 0, size.w, size.h)
      guard('the sky', () => drawSky(g))
      guard('the island', () => drawIsland(g))
      guard('the paths', () => drawPaths(g))
      const order = [...world.districts].sort((p, q) => (p.rect.x + p.rect.w + p.rect.y + p.rect.h) - (q.rect.x + q.rect.w + q.rect.y + q.rect.h))
      for (const d of order) {
        guard(`district ${d.id}`, () => drawDistrict(g, d))
      }
    }

    // What the scenery depends on. When it changes, the scenery is drawn again.
    const layoutKey = () => world.districts.map((d) => `${d.id}:${d.lit ? 1 : 0}`).join(',')
      + '|' + world.pads.map((p) => `${p.station}${p.slot}${p.free ? 'f' : 'u'}${p.scale.toFixed(2)}`).join(',')

    // ---- Products -----------------------------------------------------------

    function gem(g, ramp) {
      poly(g, [{ x: -26, y: -24 }, { x: 0, y: -24 }, { x: 0, y: 2 }], ramp[1])
      poly(g, [{ x: 0, y: -24 }, { x: 26, y: -24 }, { x: 0, y: 2 }], ramp[2])
      poly(g, [{ x: -16, y: -37 }, { x: 0, y: -37 }, { x: 0, y: -24 }, { x: -26, y: -24 }], ramp[0])
      poly(g, [{ x: 0, y: -37 }, { x: 16, y: -37 }, { x: 26, y: -24 }, { x: 0, y: -24 }], ramp[1])
    }

    function canister(g, ramp) {
      g.fillStyle = ramp[2]
      g.beginPath(); g.ellipse(0, -3, 15, 6, 0, 0, Math.PI * 2); g.fill()
      g.fillStyle = ramp[1]
      g.fillRect(-15, -33, 15, 30)
      g.fillStyle = ramp[2]
      g.fillRect(0, -33, 15, 30)
      g.fillStyle = ramp[3]
      g.fillRect(-15, -21, 30, 3)
      g.fillStyle = ramp[0]
      g.beginPath(); g.ellipse(0, -33, 15, 6, 0, 0, Math.PI * 2); g.fill()
    }

    function drawProduct(g, s, pulse) {
      const p = screen(s.x, s.y, s.z)
      const k = cam.zoom * s.scale * PRODUCT
      const view = s.view
      const key = tone(view)
      const ramp = RAMPS[key]
      g.save()
      g.globalAlpha = s.alpha
      g.translate(p.x, p.y)
      // The ground under it: a shadow, the repo's ribbon, and the ring that marks the job in focus.
      g.fillStyle = alpha(C.black, 0.45)
      g.beginPath(); g.ellipse(0, 0, 22 * k, 9 * k, 0, 0, Math.PI * 2); g.fill()
      if (view.repoColor) {
        g.strokeStyle = view.repoColor
        g.lineWidth = Math.max(1.5, 3 * k)
        g.beginPath(); g.ellipse(0, 0, 25 * k, 11 * k, 0, 0, Math.PI * 2); g.stroke()
      }
      if (view.live) {
        g.strokeStyle = alpha(C.cyan, 0.25 + 0.55 * pulse)
        g.lineWidth = Math.max(1, 2 * k)
        g.beginPath(); g.ellipse(0, 0, (29 + 3 * pulse) * k, (13 + 1.5 * pulse) * k, 0, 0, Math.PI * 2); g.stroke()
      }
      if (selected === s.id) {
        g.strokeStyle = C.cyan
        g.lineWidth = Math.max(2, 3 * k)
        g.shadowColor = C.cyan
        g.shadowBlur = 12
        g.beginPath(); g.ellipse(0, 0, 34 * k, 16 * k, 0, 0, Math.PI * 2); g.stroke()
        g.shadowBlur = 0
      }
      g.save()
      g.scale(k, k)
      if (view.kind === 'files') canister(g, ramp)
      else if (view.kind === 'both') {
        g.save(); g.translate(-9, 0); gem(g, ramp); g.restore()
        g.save(); g.translate(22, 1); g.scale(0.62, 0.62); canister(g, ramp); g.restore()
      } else gem(g, ramp)
      g.restore()
      // Never color alone: a job that waits on a person says so with a mark.
      const mark = !view.known || view.stage === 'needs-info' ? '?' : view.stage === 'needs-human' ? '!' : view.stage === 'rejected' ? '×' : null
      const px = clamp(11 * k, 8, 13)
      g.textAlign = 'center'
      g.lineJoin = 'round'
      g.strokeStyle = alpha(C.black, 0.9)
      if (mark) {
        g.font = `800 ${clamp(17 * k, 10, 20)}px ${SANS}`
        g.textBaseline = 'bottom'
        g.lineWidth = 4
        g.strokeText(mark, 0, -40 * k)
        g.fillStyle = key === 'unknown' ? C.magenta : ramp[1] === C.faint ? C.muted : ramp[1]
        g.fillText(mark, 0, -40 * k)
      }
      g.font = `600 ${px}px ${MONO}`
      g.textBaseline = 'top'
      g.lineWidth = 3
      g.strokeText(view.num, 0, 6 * k)
      g.fillStyle = key === 'magenta' || key === 'unknown' ? C.magenta : C.text
      g.fillText(view.num, 0, 6 * k)
      g.restore()
    }

    // ---- Animation: poses on their way to their targets ---------------------

    function addButton(s) {
      const b = document.createElement('button')
      b.type = 'button'
      b.className = 'product'
      b.dataset.job = s.id
      b.addEventListener('click', () => onOpen(s.id))
      b.addEventListener('mouseenter', () => onHover(s.id))
      b.addEventListener('mouseleave', () => onHover(null))
      b.addEventListener('focus', () => onHover(s.id))
      b.addEventListener('blur', () => onHover(null))
      // Job order, so Tab walks the jobs the way the list reads.
      const after = [...layer.children].find((el) => el.dataset.job > s.id)
      layer.insertBefore(b, after || null)
      s.button = b
    }

    function label(s) {
      const v = s.view
      const text = `${v.num}, ${v.title}. ${v.districtName}, ${v.known ? v.stage : `unknown stage ${v.stage}`}`
        + (v.round ? `, round ${v.round}` : '')
      if (s.button.getAttribute('aria-label') !== text) s.button.setAttribute('aria-label', text)
    }

    function place() {
      for (const s of sprites.values()) {
        const p = screen(s.x, s.y, s.z)
        const k = cam.zoom * s.scale * PRODUCT
        const [w, h] = [Math.max(26, 60 * k), Math.max(30, 64 * k)]
        const css = `translate(${(p.x - w / 2).toFixed(1)}px, ${(p.y - h * 0.72).toFixed(1)}px)`
        if (s.css !== css) { s.button.style.transform = css; s.css = css }
        const dims = `${w.toFixed(0)}x${h.toFixed(0)}`
        if (s.dims !== dims) { s.button.style.width = `${w.toFixed(0)}px`; s.button.style.height = `${h.toFixed(0)}px`; s.dims = dims }
        // Not on stage yet (waiting to come down the tube) or on its way out: not a control.
        const off = s.leaving || s.wait
        if (s.off !== off) { s.button.hidden = off; s.off = off }
      }
    }

    function remove(s) {
      s.button.remove()
      sprites.delete(s.id)
      queue.drop(s.id)
    }

    function settle(s) {
      s.transit = null
      s.jump = false
      s.x = s.target.x; s.y = s.target.y; s.scale = s.target.scale
      s.extra = 0
      s.lift = s.target.z
      s.z = s.lift
    }

    function startTransit(item, now) {
      const s = sprites.get(item.job)
      if (!s || s.leaving) return queue.finish(item.job)
      const arriving = item.arrive === true
      let plan = arriving ? OW.motion.arrival() : OW.motion.plan(item.from, item.to)
      if (plan && arriving && item.to !== 'intake') {
        const rest = OW.motion.plan('intake', item.to)
        plan = rest ? { hops: rest.hops + 1, legs: [...plan.legs, ...rest.legs].slice(0, T.timing.maxHops), snap: rest.hops + 1 > T.timing.maxHops } : null
      }
      if (!plan) {
        // No way to walk it (an unknown stage, a move the factory doesn't make): put it there.
        queue.finish(item.job)
        s.wait = false
        s.jump = s.alpha > 0
        if (!s.jump) settle(s)
        return
      }
      const names = plan.legs.flatMap((leg, i) => (i ? leg.slice(1) : leg))
      const pts = names.map((n) => { const node = geo.nodes.get(n); return { x: node.x, y: node.y, e: node.z } })
      if (arriving) { s.x = pts[0].x; s.y = pts[0].y; s.lift = 0; s.extra = 0 } else pts.unshift({ x: s.x, y: s.y, e: s.extra })
      if (!plan.snap) pts.push({ x: s.target.x, y: s.target.y, e: 0 })
      const at = [0]
      for (let i = 1; i < pts.length; i++) at.push(at[i - 1] + Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y))
      s.wait = false
      s.transit = { pts, at, total: at[at.length - 1], t0: now, ms: OW.motion.duration(at[at.length - 1], plan.hops), scale0: s.scale, snap: plan.snap }
    }

    function step(s, now, dt) {
      const fade = dt / T.timing.fadeMs
      const tr = s.transit
      if (tr) {
        const f = clamp((now - tr.t0) / tr.ms, 0, 1)
        const d = ease(f) * tr.total
        let i = 1
        while (i < tr.at.length - 1 && tr.at[i] < d) i++
        const span = tr.at[i] - tr.at[i - 1]
        const t = span ? (d - tr.at[i - 1]) / span : 1
        const [a, b] = [tr.pts[i - 1], tr.pts[i]]
        s.x = a.x + (b.x - a.x) * t
        s.y = a.y + (b.y - a.y) * t
        s.extra = a.e + (b.e - a.e) * t
        s.scale = tr.scale0 + (s.target.scale - tr.scale0) * f
        if (f >= 1) {
          s.transit = null
          queue.finish(s.id)
          s.jump = tr.snap
        }
      } else if (s.jump) {
        // Out here, back in where it belongs.
        s.alpha = Math.max(0, s.alpha - fade * 2)
        if (s.alpha === 0) settle(s)
      } else if (!s.wait && queue.state(s.id) === null) {
        const pull = 1 - Math.exp(-dt / (T.timing.settleMs / 3))
        s.x += (s.target.x - s.x) * pull
        s.y += (s.target.y - s.y) * pull
        s.scale += (s.target.scale - s.scale) * pull
        s.extra += (0 - s.extra) * pull
        if (Math.abs(s.target.x - s.x) + Math.abs(s.target.y - s.y) < 0.01) { s.x = s.target.x; s.y = s.target.y; s.scale = s.target.scale }
      }
      const lift = OW.state.liftAt(s.x, s.y)
      s.lift += (lift - s.lift) * (1 - Math.exp(-dt / 90))
      s.z = s.lift + s.extra
      if (s.leaving) {
        s.alpha = Math.max(0, s.alpha - fade)
        if (s.alpha === 0) remove(s)
      } else if (!s.jump && !s.wait) {
        s.alpha = Math.min(1, s.alpha + fade)
      }
    }

    function frame(now) {
      raf = 0
      if (!world) return
      const dt = clamp(now - lastFrame, 0, 100)
      lastFrame = now
      const { started, skipped } = queue.tick(now)
      for (const item of started) startTransit(item, now)
      for (const item of skipped) {
        const s = sprites.get(item.job)
        if (s) { s.wait = false; s.jump = s.alpha > 0; if (!s.jump) settle(s) }
      }
      for (const s of [...sprites.values()]) step(s, now, dt)
      draw(now)
      place()
      schedule()
    }

    function draw(now) {
      const key = layoutKey()
      if (key !== sceneKey) { drawScene(); sceneKey = key }
      ctx.setTransform(1, 0, 0, 1, 0, 0)
      ctx.clearRect(0, 0, canvas.width, canvas.height)
      ctx.drawImage(scene, 0, 0)
      ctx.setTransform(size.dpr, 0, 0, size.dpr, 0, 0)
      // The board's pulse on a running card, here a ring under a running product.
      const pulse = still ? 0.5 : 0.5 + 0.5 * Math.sin(((now - t0) / T.timing.pulseMs) * Math.PI * 2)
      const order = [...sprites.values()].sort((a, b) => (a.x + a.y) - (b.x + b.y) || (a.id < b.id ? -1 : 1))
      for (const s of order) {
        if (s.alpha > 0) guard('a product', () => drawProduct(ctx, s, pulse))
      }
    }

    // Frames only while the tab can be seen.
    function schedule() {
      if (!raf && !document.hidden) raf = requestAnimationFrame(frame)
    }

    function snap() {
      queue.clear()
      for (const s of [...sprites.values()]) {
        if (s.leaving) { remove(s); continue }
        s.wait = false
        settle(s)
        s.alpha = 1
      }
      lastFrame = performance.now()
      if (world) { draw(lastFrame); place() }
    }

    // The world moved on: take the new targets, and queue what the events say
    // to show. `events` null means "don't animate": first load, or a hidden tab.
    function update(nextWorld, nextSnapshot, events) {
      world = nextWorld
      snapshot = nextSnapshot
      const now = performance.now()
      for (const p of world.products) {
        let s = sprites.get(p.id)
        if (!s) {
          s = { id: p.id, x: p.x, y: p.y, z: p.z, lift: p.z, extra: 0, scale: p.scale, alpha: events && !still ? 0 : 1, target: p, view: null, transit: null, jump: false, wait: false, leaving: false }
          sprites.set(p.id, s)
          addButton(s)
        }
        s.target = p
        s.view = snapshot.byId.get(p.id)
        s.leaving = false
        label(s)
      }
      for (const s of sprites.values()) {
        if (!world.byId.has(s.id)) { s.leaving = true; s.transit = null; queue.drop(s.id) }
      }
      if (!events) return snap()
      for (const e of events) {
        const s = sprites.get(e.job)
        if (!s || s.leaving) continue
        if (e.type === 'arrive' && e.stage === 'intake' && !e.returning) {
          // Off stage until its turn to come down the tube.
          s.wait = true
          s.alpha = 0
          queue.push({ job: e.job, to: 'intake', arrive: true }, now)
        } else if (e.type === 'move') {
          queue.push({ job: e.job, from: e.from, to: e.to }, now)
        }
      }
      schedule()
    }

    function select(id) {
      selected = id
      schedule()
    }

    new ResizeObserver(() => { fit(); if (world) { draw(performance.now()); place() } }).observe(canvas)
    document.addEventListener('visibilitychange', schedule)
    // Canvas text falls back until the bundled font is in: draw the scenery again when it is.
    if (document.fonts && document.fonts.load) {
      Promise.all([document.fonts.load(`700 12px ${SANS}`), document.fonts.ready]).then(() => { sceneKey = null; schedule() }, () => {})
    }
    fit()

    return {
      update, snap, select,
      // For the debug panel to come, and for checking the page by hand.
      inspect: () => ({
        zoom: cam.zoom,
        queue: queue.size(),
        sprites: [...sprites.values()].map((s) => ({ id: s.id, x: s.x, y: s.y, z: s.z, alpha: s.alpha, moving: s.transit !== null, target: { x: s.target.x, y: s.target.y }, station: s.target.station })),
      }),
    }
  }

  OW.render = { create }
})(globalThis.OpalWorks = globalThis.OpalWorks || {})
