/* Opal Works: the debug panel (?debug=1).

   For building and showing the page, not for running the factory: the world is
   read-only, and this panel never writes a job file. It takes hold of the demo
   instead (?demo=1): force any job to any stage, into the Alarm Bay for any of
   the causes, and back out of it by any of the ways a person resolves one;
   pause the demo's clock or step it. With or without the demo it can cut the
   power (every read fails, as when the server stops) and give it back, and it
   shows the numbers: frames a second, the transit queue, the alarm, the bays,
   and the world's authoritative state as JSON.

   Built from DOM nodes and text; nothing here is markup from job data. */
(function (OW) {
  const T = OW.tables
  const STAGES = T.stages.map((s) => s.stage)
  const CAUSES = T.alarm.causes.map((c) => c.kind)
  const RESOLVE = [['feedback', 'build'], ['reject', 'rejected'], ['merged', 'merged']]

  function el(tag, props, ...children) {
    const node = document.createElement(tag)
    for (const [key, value] of Object.entries(props || {})) {
      if (value === null || value === undefined || value === false) continue
      if (key === 'text') node.textContent = value
      else if (key.startsWith('on')) node.addEventListener(key.slice(2), value)
      else node.setAttribute(key, value === true ? '' : value)
    }
    node.append(...children.flat().filter(Boolean))
    return node
  }

  function create({ app, root }) {
    const demo = app.demo
    const jobs = el('select', { 'aria-label': 'Job', disabled: !demo })
    const stages = el('select', { 'aria-label': 'Stage', disabled: !demo }, STAGES.map((s) => el('option', { value: s, text: s })))
    const numbers = el('div', { 'aria-live': 'off' })
    const state = el('pre')
    const details = el('details', {}, el('summary', { text: 'world state' }), state)
    const button = (text, onclick, extra) => el('button', { type: 'button', text, onclick, disabled: extra && extra.disabled, 'aria-pressed': extra && extra.pressed })

    // Move the chosen job, by rewriting the demo's files for it; the next poll sees it like any other change.
    function force(stage, cause) {
      if (!demo || !jobs.value) return
      demo.force(jobs.value, stage ? { stage, cause } : null)
      app.poll()
    }

    const power = button('cut the power', () => { app.power(!app.cut); power.setAttribute('aria-pressed', String(app.cut)); power.textContent = app.cut ? 'give it back' : 'cut the power' }, { pressed: 'false' })
    const pause = button('pause', () => { demo.pause(!demo.paused); pause.textContent = demo.paused ? 'run' : 'pause'; app.poll() }, { disabled: !demo })

    root.append(...[
      el('h2', { text: 'Debug' }),
      numbers,
      el('div', { class: 'row' }, el('span', { text: 'power' }), power),
      el('div', { class: 'row' }, el('span', { text: 'job' }), jobs, stages, button('force', () => force(stages.value, null), { disabled: !demo }), button('release', () => force(null), { disabled: !demo })),
      el('div', { class: 'row' }, el('span', { text: 'escalate' }), CAUSES.map((c) => button(c, () => force('needs-human', c), { disabled: !demo }))),
      el('div', { class: 'row' }, el('span', { text: 'resolve' }), RESOLVE.map(([name, stage]) => button(name, () => force(stage, null), { disabled: !demo }))),
      el('div', { class: 'row' }, el('span', { text: 'clock' }), pause, button('+5 s', () => { demo.step(5); app.poll() }, { disabled: !demo }), button('+30 s', () => { demo.step(30); app.poll() }, { disabled: !demo })),
      demo ? null : el('div', { text: 'Forcing jobs and the clock need ?demo=1: the real factory is read-only.' }),
      details,
    ].filter(Boolean))
    root.hidden = false

    function refresh() {
      const snapshot = app.snapshot
      const i = app.inspect()
      if (snapshot) {
        const ids = snapshot.jobs.map((v) => v.id)
        if (jobs.dataset.shown !== ids.join()) {
          const keep = jobs.value
          jobs.replaceChildren(...snapshot.jobs.map((v) => el('option', { value: v.id, text: `${v.num} ${v.stage}` })))
          jobs.dataset.shown = ids.join()
          if (ids.includes(keep)) jobs.value = keep
        }
        for (const o of jobs.options) { const v = snapshot.byId.get(o.value); if (v && o.textContent !== `${v.num} ${v.stage}`) o.textContent = `${v.num} ${v.stage}` }
      }
      const world = app.world
      if (!i || !world) return
      const bays = world.pads.filter((p) => p.station === 'build')
      const live = i.alarm.incidents.map((x) => `${x.job.split('-')[0]} ${x.phase}`).join(', ')
      numbers.textContent = [
        `${i.fps} fps`,
        `queue ${i.queue.active} playing, ${i.queue.waiting} waiting`,
        `bays ${bays.filter((p) => !p.free).length}/${bays.length}`,
        `alarm ${i.alarm.waiting ? `on, ${i.alarm.waiting} waiting` : 'calm'}${live ? ` (${live})` : ''}`,
        `siren ${i.alarm.siren.toFixed(2)}, wash ${i.alarm.haze.toFixed(2)}`,
        `power ${i.power.on ? 'on' : 'out'} ${Math.round(i.power.run * 100)}%`,
        `camera ${i.tour.on ? 'tour' : 'overview'} x${i.look.f.toFixed(2)}`,
        demo ? `clock ${demo.seconds().toFixed(0)} s${demo.paused ? ' (paused)' : ''}, forced ${demo.forced().size}` : null,
      ].filter(Boolean).join(' · ')
      if (details.open) {
        state.textContent = JSON.stringify({
          alarm: world.alarm,
          products: world.products.map((p) => ({ id: p.id, station: p.station, slot: p.slot, facets: p.facets })),
          crew: world.crew.filter((c) => !c.offDuty).map((c) => c.key),
          people: world.people.map((p) => p.who),
          districts: Object.fromEntries(world.districts.map((d) => [d.id, d.count])),
        }, null, 1)
      }
    }
    setInterval(refresh, 500)
    refresh()
    return { refresh }
  }

  OW.debug = { create }
})(globalThis.OpalWorks = globalThis.OpalWorks || {})
