/* Opal Works, layer 2: world state.

   Where every product is, derived from the job views alone. This is the
   authority: the renderer only animates toward it. No drawing and no DOM.

   Coordinates are isometric tiles: x runs down and to the right of the screen,
   y down and to the left, z up. tables.js lays the island out in map units
   (u across the screen, v down it); toTile() turns one into the other. */
(function (OW) {
  const T = OW.tables

  const toTile = (u, v) => ({ x: u + v, y: v - u })

  // ---- Geometry: the island, built once from the tables ---------------------

  let built = null

  function geometry() {
    if (built) return built
    const districts = new Map()
    for (const d of T.districts) {
      const c = toTile(d.at[0], d.at[1])
      districts.set(d.id, {
        id: d.id, name: d.name, hue: d.hue,
        litOnly: d.litOnly === true, onlyWhenUsed: d.onlyWhenUsed === true,
        rect: { x: c.x - d.size[0] / 2, y: c.y - d.size[1] / 2, w: d.size[0], h: d.size[1] },
        lift: 0.5,
      })
    }
    const stations = new Map()
    const nodes = new Map()
    const station = (key, table, extra) => {
      const r = districts.get(table.district).rect
      const [fx, fy, fw, fh] = table.area
      const area = { x: r.x + fx * r.w, y: r.y + fy * r.h, w: fw * r.w, h: fh * r.h }
      stations.set(key, { key, district: table.district, area, bays: table.bays === true, ...extra })
      nodes.set(key, { x: area.x + area.w / 2, y: area.y + area.h / 2, z: 0, station: true })
    }
    for (const s of T.stages) station(s.stage, s, { column: s.column })
    station('unknown', T.unknown, { column: null })
    for (const [name, [u, v, z]] of Object.entries(T.joints)) nodes.set(name, { ...toTile(u, v), z, station: false })

    const edges = T.edges.map(([a, b, kind]) => {
      const [p, q] = [nodes.get(a), nodes.get(b)]
      return { a, b, kind, length: Math.hypot(p.x - q.x, p.y - q.y) }
    })
    const hc = toTile(T.harbor.at[0], T.harbor.at[1])
    const harbor = { name: T.harbor.name, rect: { x: hc.x - T.harbor.size[0] / 2, y: hc.y - T.harbor.size[1] / 2, w: T.harbor.size[0], h: T.harbor.size[1] } }

    // The island's outline: a superellipse in map units, so it sits level on the screen.
    const outline = []
    const { at, radius, power } = T.island
    for (let i = 0; i < 72; i++) {
      const a = (i / 72) * Math.PI * 2
      const [c, s] = [Math.cos(a), Math.sin(a)]
      const u = at[0] + radius[0] * Math.sign(c) * Math.abs(c) ** (2 / power)
      const v = at[1] + radius[1] * Math.sign(s) * Math.abs(s) ** (2 / power)
      outline.push(toTile(u, v))
    }
    built = { districts, stations, nodes, edges, harbor, outline, depth: T.island.depth }
    return built
  }

  // The district under a point, for the height a product rides at.
  function liftAt(x, y) {
    for (const d of geometry().districts.values()) {
      const r = d.rect
      if (x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h) return d.lift
    }
    return 0
  }

  // ---- Slots ----------------------------------------------------------------

  // Lay `capacity` cells out in an area, as large as they fit up to `spacing`
  // tiles apart. A crowded station shrinks its products; it never hides one.
  function grid(area, capacity, spacing) {
    let best = null
    for (let cols = 1; cols <= capacity; cols++) {
      const rows = Math.ceil(capacity / cols)
      const size = Math.min(spacing, area.w / cols, area.h / rows)
      if (!best || size > best.size + 1e-9) best = { cols, rows, size }
    }
    const cells = []
    for (let i = 0; i < capacity; i++) {
      const col = i % best.cols
      const row = Math.floor(i / best.cols)
      // Centre a short last row.
      const inRow = row === best.rows - 1 ? capacity - row * best.cols : best.cols
      cells.push({
        x: area.x + area.w / 2 + (col - (inRow - 1) / 2) * (area.w / best.cols),
        y: area.y + area.h / 2 + (row - (best.rows - 1) / 2) * (area.h / best.rows),
        scale: best.size / spacing,
      })
    }
    return cells
  }

  // A job keeps its slot while it stays at a station, so products don't shuffle
  // when a neighbour leaves. New arrivals take the lowest free slot.
  function assign(ids, before) {
    const here = new Set(ids)
    const slots = (before || []).map((id) => (here.has(id) ? id : null))
    const placed = new Set(slots.filter(Boolean))
    for (const id of ids) {
      if (placed.has(id)) continue
      const free = slots.indexOf(null)
      if (free === -1) slots.push(id)
      else slots[free] = id
    }
    while (slots.length && slots[slots.length - 1] === null) slots.pop()
    return slots
  }

  // ---- The world ------------------------------------------------------------

  // (snapshot, the world before) -> the world now. `prev` only supplies who
  // held which slot; everything else comes from the snapshot.
  function place(snapshot, prev) {
    const geo = geometry()
    const concurrency = snapshot.config.concurrency
    const at = new Map([...geo.stations.keys()].map((k) => [k, []]))
    for (const view of snapshot.jobs) at.get(view.station).push(view.id)

    const slots = {}
    const products = []
    const pads = []
    const used = new Map([...geo.districts.keys()].map((id) => [id, 0]))
    for (const [key, station] of geo.stations) {
      const ids = at.get(key)
      slots[key] = assign(ids, prev ? prev.slots[key] : null)
      used.set(station.district, used.get(station.district) + ids.length)
      // A bay per concurrent job, shown even when empty; overflow bays when more jobs are live.
      const capacity = Math.max(station.bays ? concurrency : 0, slots[key].length)
      if (!capacity) continue
      const cells = grid(station.area, capacity, T.product.spacing)
      const district = geo.districts.get(station.district)
      cells.forEach((cell, slot) => {
        const id = slots[key][slot] || null
        if (station.bays) pads.push({ station: key, district: station.district, slot, x: cell.x, y: cell.y, z: district.lift, scale: cell.scale, free: id === null })
        if (!id) return
        const view = snapshot.byId.get(id)
        products.push({
          id, station: key, district: station.district, slot,
          x: cell.x, y: cell.y, z: district.lift,
          scale: cell.scale * (view.compact ? T.product.compactScale : 1),
        })
      })
    }
    products.sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
    const districts = [...geo.districts.values()]
      .filter((d) => !d.onlyWhenUsed || used.get(d.id) > 0)
      .map((d) => ({ ...d, count: used.get(d.id), lit: used.get(d.id) > 0 }))
    return { districts, products, pads, slots, byId: new Map(products.map((p) => [p.id, p])) }
  }

  OW.state = { geometry, place, grid, assign, liftAt, toTile }
})(globalThis.OpalWorks = globalThis.OpalWorks || {})
