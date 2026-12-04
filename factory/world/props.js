/* Opal Works: the set pieces that move or change with the jobs.

   The scenery (scene.js) is drawn once and reused; these are drawn every frame,
   in depth order with the products and the crew: the lens stations and their
   dust sheets, the gate's lamps and beam, the stamp press, beacons, boats, the
   return truck, the rail trolley, a letter in flight.

   Plain drawing functions: each takes the art kit's pen and where to draw. */
(function (OW) {
  const A = OW.art
  const { C, mix, alpha, rr } = A
  const MONO = 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace'
  const SANS = '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif'
  const STEEL = C.lifted

  // A lens station with someone at it, or a verdict in: a post with a lens that looks at the turntable.
  function lensPost(pen, st, ring, z, live) {
    const s = ring.scale
    pen.drum(st.x, st.y, z, 0.07 * s, 0.95 * s, mix(STEEL, C.white, 0.12))
    const toward = (ring.x - ring.y) - (st.x - st.y) > 0 ? 1 : -1
    pen.at(st.x, st.y, z + 1.0 * s, (g) => {
      g.scale(toward * s, s)
      g.beginPath(); rr(g, -5, -4.5, 11, 9, 3); g.fillStyle = mix(STEEL, C.white, 0.2); g.fill()
      g.beginPath(); g.arc(6.5, 0, 4, 0, Math.PI * 2); g.fillStyle = live ? mix(C.cyan, C.white, 0.35) : mix(C.charcoal, C.blue, 0.25); g.fill()
      g.lineWidth = 1.4; g.strokeStyle = mix(STEEL, C.white, 0.34); g.stroke()
    })
  }

  // A station nobody was routed to: under a dust sheet.
  function dustSheet(pen, st, ring, z, light) {
    const s = ring.scale
    const cloth = mix(mix(C.muted, C.lifted, 0.55), C.charcoal, 0.45 * (1 - light))
    pen.at(st.x, st.y, z, (g) => {
      g.scale(s, s)
      g.beginPath()
      g.moveTo(-13, 3); g.quadraticCurveTo(-13, -14, -8, -24); g.quadraticCurveTo(0, -32, 8, -24); g.quadraticCurveTo(13, -14, 13, 3)
      g.quadraticCurveTo(8, 6.5, 4, 3.5); g.quadraticCurveTo(0, 7, -5, 3.5); g.quadraticCurveTo(-9, 6.5, -13, 3); g.closePath()
      g.fillStyle = cloth; g.fill()
      g.strokeStyle = alpha(C.black, 0.2); g.lineWidth = 1.2; g.lineCap = 'round'
      g.beginPath(); g.moveTo(-4, -24); g.quadraticCurveTo(-7, -10, -6, 1); g.moveTo(4, -23); g.quadraticCurveTo(6, -10, 7, 1); g.stroke()
      g.strokeStyle = alpha(C.white, 0.14)
      g.beginPath(); g.moveTo(-11.5, -2); g.quadraticCurveTo(-11, -15, -6.5, -24); g.stroke()
    })
  }

  // A reviewer's lens on the product: a thin line for a gem, scan rings for a canister.
  function beam(pen, from, to, rings, t, strength) {
    const g = pen.g
    const [a, b] = [pen.pt(from.x, from.y, from.z), pen.pt(to.x, to.y, to.z)]
    g.save()
    g.globalCompositeOperation = 'lighter'
    g.lineCap = 'round'
    g.strokeStyle = alpha(C.cyan, 0.16 * strength); g.lineWidth = Math.max(2, 5 * pen.k)
    g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke()
    g.strokeStyle = alpha(mix(C.cyan, C.white, 0.4), 0.6 * strength); g.lineWidth = Math.max(0.75, 1.2 * pen.k)
    g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke()
    if (rings) {
      for (let i = 0; i < 2; i++) {
        const f = (t * 0.45 + i / 2) % 1
        g.strokeStyle = alpha(C.cyan, 0.5 * strength * Math.sin(f * Math.PI))
        g.lineWidth = Math.max(0.75, 1.4 * pen.k)
        g.beginPath(); g.ellipse(b.x, b.y + (0.5 - f) * 34 * pen.k, 20 * pen.k, 7.5 * pen.k, 0, 0, Math.PI * 2); g.stroke()
      }
    }
    g.restore()
  }

  // The gate arch's lamp row. mode: off, run (ticking through), pass, fail.
  function gateLamps(pen, gate, mode, t) {
    for (let i = 0; i < 4; i++) {
      const y = gate.y - 0.96 + i * 0.64
      const top = gate.z + gate.top + 0.24
      const on = mode === 'run' ? Math.floor(t * 3) % 4 === i : mode !== 'off'
      const color = mode === 'pass' ? C.pass : mode === 'fail' ? C.magenta : C.cyan
      pen.at(gate.x + 0.33, y, top, (g) => {
        g.beginPath(); g.arc(0, 0, 3.4, 0, Math.PI * 2)
        g.fillStyle = on ? color : mix(C.charcoal, C.blue, 0.2); g.fill()
      })
      if (on) pen.glow(gate.x + 0.33, y, top, 0.5, color, 0.5)
    }
  }

  // The scanner's sheet of light between the pillars, at height f (0..1) of the arch.
  function scan(pen, gate, f, color, strength) {
    const g = pen.g
    const zz = gate.z + 0.3 + f * (gate.top - 0.7)
    const [a, b] = [pen.pt(gate.x, gate.y - gate.half + 0.24, zz), pen.pt(gate.x, gate.y + gate.half - 0.24, zz)]
    g.save()
    g.globalCompositeOperation = 'lighter'
    g.lineCap = 'round'
    g.strokeStyle = alpha(color, 0.2 * strength); g.lineWidth = Math.max(3, 9 * pen.k)
    g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke()
    g.strokeStyle = alpha(mix(color, C.white, 0.4), 0.75 * strength); g.lineWidth = Math.max(1, 1.6 * pen.k)
    g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke()
    g.restore()
  }

  // The stamp press over the approver's bed. down: 0 hanging, 1 on the product.
  function press(pen, at, z, down, color) {
    const top = z + 2.5
    const head = top - 0.55 - down * 0.72
    pen.drum(at.x + 1.05, at.y - 0.12, z, 0.1, 2.5, mix(STEEL, C.white, 0.1))
    pen.line([[at.x - 1.05, at.y - 0.12, top], [at.x + 1.05, at.y - 0.12, top]], 6, mix(STEEL, C.white, 0.16))
    pen.line([[at.x, at.y - 0.12, top], [at.x, at.y - 0.12, head]], 3, mix(STEEL, C.white, 0.3))
    pen.at(at.x, at.y - 0.12, head, (g) => {
      g.beginPath(); rr(g, -13, -2, 26, 11, 3.5); g.fillStyle = color; g.fill()
      g.beginPath(); rr(g, -13, 6, 26, 3.4, 1.6); g.fillStyle = mix(color, C.black, 0.4); g.fill()
      g.beginPath(); rr(g, -13, -2, 4, 11, 2); g.fillStyle = mix(color, C.white, 0.4); g.fill()
    })
  }

  // The tower's signal lamps, bottom to top. modes: one of off, pilot, run, pass, human per lamp.
  function lampStack(pen, at, lamps, t) {
    lamps.forEach((mode, i) => {
      const z = at.z + 0.2 + i * 0.3
      const color = mode === 'pass' ? C.pass : mode === 'human' ? C.magenta : C.cyan
      const level = mode === 'off' ? 0 : mode === 'pilot' ? 0.35 : mode === 'run' ? 0.6 + 0.4 * Math.sin(t * 2.4) : 1
      pen.at(at.x, at.y, z, (g) => {
        g.beginPath(); rr(g, -4.6, -3.6, 9.2, 7.2, 2.6)
        g.fillStyle = level ? mix(mix(C.charcoal, C.blue, 0.2), color, level) : mix(C.charcoal, C.blue, 0.2); g.fill()
      })
      if (level > 0.4) pen.glow(at.x, at.y, z, 0.7, color, 0.45 * level)
    })
  }

  // A lamp on a post. level 0 is dark.
  function beacon(pen, at, color, level) {
    pen.at(at.x, at.y, at.z, (g) => {
      g.beginPath(); rr(g, -5.5, -9, 11, 10, 4.5)
      g.fillStyle = level > 0.02 ? mix(mix(C.charcoal, color, 0.25), color, level) : mix(C.charcoal, C.blue, 0.2); g.fill()
    })
    if (level > 0.02) pen.glow(at.x, at.y, at.z + 0.15, 1.5, color, 0.5 * level)
  }

  // The Alarm Bay's wall panel: who is waiting for a person.
  function panel(pen, at, nums, more) {
    pen.at(at.x, at.y + 0.04, at.z, (g) => {
      g.transform(1, 0.5, 0, 1, 0, 0) // lie along the wall
      g.textAlign = 'center'; g.textBaseline = 'middle'
      g.fillStyle = C.magenta; g.font = `700 11px ${MONO}`
      g.fillText(nums + (more ? ` +${more}` : ''), 0, -4)
      g.fillStyle = C.muted; g.font = `600 5.5px ${SANS}`
      g.fillText('WAITING FOR YOU', 0, 6.5)
    })
  }

  // The flag on the ticket tower: up when a delivered job is on the shelf.
  function flag(pen, at, up, t, calm) {
    pen.line([[at.x, at.y, at.z], [at.x, at.y, at.z + 1.2]], 1.6, mix(STEEL, C.white, 0.3))
    const h = at.z + 0.25 + up * 0.7
    pen.at(at.x, at.y, h, (g) => {
      const flap = calm ? 0 : Math.sin(t * 3) * 1.6
      g.beginPath(); g.moveTo(0.8, -8); g.quadraticCurveTo(8, -9 + flap, 15, -5.5 + flap); g.quadraticCurveTo(8, -2 + flap, 0.8, -1); g.closePath()
      g.fillStyle = up > 0.5 ? mix(C.purple, C.white, 0.25) : mix(STEEL, C.white, 0.1); g.fill()
    })
  }

  // A cargo boat. `cargo(g)` draws what it carries, around its deck.
  function boat(pen, x, y, color, bob, alphaLevel, cargo) {
    pen.at(x, y, 0, (g) => {
      g.globalAlpha = alphaLevel
      g.translate(0, bob)
      g.fillStyle = alpha(C.black, 0.3); g.beginPath(); g.ellipse(0, 5, 25, 7, 0, 0, Math.PI * 2); g.fill()
      g.beginPath(); g.moveTo(-23, -5); g.lineTo(24, -5); g.quadraticCurveTo(20, 6, 12, 6); g.lineTo(-14, 6); g.quadraticCurveTo(-21, 4, -23, -5); g.closePath()
      g.fillStyle = mix(STEEL, C.blue, 0.34); g.fill()
      g.beginPath(); rr(g, -23, -7.5, 47, 4, 2); g.fillStyle = mix(STEEL, C.white, 0.26); g.fill()
      g.beginPath(); rr(g, -19, -16, 11, 9.5, 2.4); g.fillStyle = mix(STEEL, C.white, 0.12); g.fill()
      g.beginPath(); rr(g, -17, -14, 4.5, 3.6, 1); g.fillStyle = mix(C.amber, C.white, 0.25); g.fill()
      g.strokeStyle = C.muted; g.lineWidth = 1.2; g.beginPath(); g.moveTo(-13.5, -16); g.lineTo(-13.5, -30); g.stroke()
      g.beginPath(); g.moveTo(-13, -30); g.lineTo(-3, -27); g.lineTo(-13, -24); g.closePath(); g.fillStyle = color || mix(STEEL, C.white, 0.3); g.fill()
      if (cargo) { g.save(); g.translate(8, -7); cargo(g); g.restore() }
    })
  }

  // The return truck, parked by the Receiving Dock while a reopened job is being taken in.
  function truck(pen, x, y, z, level) {
    const g = pen.g
    g.save()
    g.globalAlpha = level
    pen.block(x - 1.1, y - 0.5, z + 0.18, 1.5, 1.0, 0.85, mix(STEEL, C.amber, 0.14), { r: 0.14 })
    pen.block(x + 0.44, y - 0.46, z + 0.18, 0.66, 0.92, 0.62, mix(STEEL, C.white, 0.14), { r: 0.16 })
    pen.wallX(x + 1.1, () => { g.beginPath(); rr(g, y - 0.34, z + 0.42, 0.68, 0.28, 0.07); g.fillStyle = mix(C.amber, C.white, 0.3); g.fill() })
    for (const ox of [-0.7, 0.62]) pen.at(x + ox, y + 0.5, z + 0.16, (c) => { c.beginPath(); c.arc(0, 0, 5, 0, Math.PI * 2); c.fillStyle = mix(C.charcoal, C.black, 0.2); c.fill(); c.beginPath(); c.arc(0, 0, 2, 0, Math.PI * 2); c.fillStyle = C.faint; c.fill() })
    pen.at(x - 0.35, y + 0.5, z + 0.62, (c) => {
      c.transform(1, 0.5, 0, 1, 0, 0)
      c.fillStyle = mix(C.text, C.lifted, 0.1); c.font = `800 6.5px ${SANS}`; c.textAlign = 'center'; c.textBaseline = 'middle'
      c.fillText('RETURN', 0, 0)
    })
    g.restore()
  }

  // The lantern the crew gather around when a job merges.
  function lantern(pen, x, y, z, t, level, calm) {
    const flick = calm ? 1 : 0.88 + 0.12 * Math.sin(t * 9) * Math.sin(t * 5.3)
    pen.drum(x, y, z, 0.07, 1.25, mix(STEEL, C.white, 0.2))
    pen.at(x, y, z + 1.3, (g) => {
      g.globalAlpha = level
      g.beginPath(); rr(g, -5, -11, 10, 12, 3.5); g.fillStyle = mix(C.amber, C.white, 0.35 * flick); g.fill()
      g.beginPath(); rr(g, -6.5, -13, 13, 3, 1.5); g.fillStyle = mix(STEEL, C.white, 0.3); g.fill()
    })
    pen.glow(x, y, z + 1.4, 2.6, C.amber, 0.5 * level * flick)
    pen.pool(x, y, z, 3.2, C.amber, 0.26 * level * flick)
  }

  // What a product hangs from on the rework rail, or from the crane.
  function trolley(pen, x, y, top, hold, color) {
    pen.line([[x, y, top], [x, y, hold]], 1.3, C.muted)
    pen.at(x, y, top, (g) => {
      g.beginPath(); rr(g, -7, -3, 14, 7, 2.5); g.fillStyle = color || mix(STEEL, C.amber, 0.4); g.fill()
      g.fillStyle = mix(C.charcoal, C.black, 0.2)
      for (const ox of [-4, 4]) { g.beginPath(); g.arc(ox, -3.4, 2.1, 0, Math.PI * 2); g.fill() }
    })
  }

  // A letter folded into a plane: a question for the author, or the answer coming back.
  function plane(pen, x, y, z, heading, level) {
    pen.at(x, y, z, (g) => {
      g.globalAlpha = level
      g.rotate(heading)
      g.beginPath(); g.moveTo(8, 0); g.lineTo(-6, -5); g.lineTo(-3, 0); g.closePath(); g.fillStyle = C.text; g.fill()
      g.beginPath(); g.moveTo(8, 0); g.lineTo(-6, 4); g.lineTo(-3, 0); g.closePath(); g.fillStyle = mix(C.text, C.lifted, 0.35); g.fill()
    })
  }

  // The round counter on a bench: which round the job on it is in.
  function plate(pen, x, y, z, round, limit) {
    pen.at(x, y, z, (g) => {
      const worn = round > 1
      g.beginPath(); rr(g, -11, -6.5, 22, 13, 4); g.fillStyle = alpha(C.charcoal, 0.9); g.fill()
      g.fillStyle = worn ? C.amber : C.muted
      g.font = `700 8px ${MONO}`; g.textAlign = 'center'; g.textBaseline = 'middle'
      g.fillText(`R${round}/${limit}`, 0, 0.5)
    })
  }

  // The maintenance drone: decoration, so small, slow and dull.
  function drone(pen, x, y, z, t) {
    pen.at(x, y, z, (g) => {
      g.translate(0, Math.sin(t * 2.2) * 1.5)
      g.beginPath(); rr(g, -5, -3, 10, 6, 3); g.fillStyle = mix(C.faint, C.lifted, 0.5); g.fill()
      g.strokeStyle = alpha(C.muted, 0.55); g.lineWidth = 1
      g.beginPath(); g.moveTo(-9, -4); g.lineTo(-3, -4); g.moveTo(3, -4); g.lineTo(9, -4); g.stroke()
      g.beginPath(); g.arc(0, 1.2, 1.1, 0, Math.PI * 2); g.fillStyle = alpha(C.cyan, 0.35 + 0.3 * Math.sin(t * 3)); g.fill()
    })
  }

  OW.props = { lensPost, dustSheet, beam, gateLamps, scan, press, lampStack, beacon, panel, flag, boat, truck, lantern, trolley, plane, plate, drone }
})(globalThis.OpalWorks = globalThis.OpalWorks || {})
