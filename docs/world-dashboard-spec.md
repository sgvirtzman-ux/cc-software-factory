# Opal Works: a real-time animated world for the factory

Status: draft spec, v0.1 · Working title: **Opal Works** (see open decision D1)
Audience: the agent that builds it. Read it top to bottom once, then use §13 (acceptance criteria) as the checklist.

## 0. The pitch

The board (`factory/dashboard.html`) is for running the factory. **Opal Works is for watching it.** It is a second page,
served by the same `factory/bin/dashboard` server, that draws the factory as one connected isometric world floating in the
dark: a floating cutaway island where every job is a product riding an assembly line through the districts of the
pipeline, and every agent is a little robot worker who shows up when their stage begins and leaves when their file is written.
Nothing in it is decoration pretending to be data. When a job moves, a product moves. When a human is needed, the alarm
goes off.

It should look like a Kurtzgesagt cutaway diorama crossed with a Super Mario "connected world" map, in the Opal palette. It
should be good enough to put on a wall-mounted TV and leave running, and it should be worth opening on a slow Friday just to
see what the builders are up to. It does not need to be a good place to manage work. The board already is.

## 1. Goals and non-goals

Goals

1. A job's real stage, round, gate result, review verdicts and escalation state are always legible from the animation
   alone, with no hovering.
2. It looks alive between events. Jobs change stage every few minutes, not every few seconds, so idle life matters.
3. Every stage of the pipeline has a distinct place, a distinct crew and a distinct motion.
4. Escalation to a human is unmistakable from across a room.
5. It keeps working when the factory is quiet, busy, restarting or offline.
6. It runs on the machine's existing stack: nothing to install, no build step, no network.

Non-goals (v1)

- Starting, stopping, approving, rejecting or giving feedback on jobs. Read-only. (The HUD links to the board for that.)
- Showing the backlog of unstarted issues. The factory has no file for them; see §7.4.
- Historical replay or a timeline scrubber. The factory keeps no event log; an optional one is tracked in its own follow-up issue (see D5).
- Changing how the factory runs, what it writes, or `factory/config.json`.
- Phones. It must not break at narrow widths, but it is designed for a desktop browser and a TV.

## 2. Hard constraints (from this repo)

These come from reading the code. Breaking one breaks the factory or its gate.

| # | Constraint | Why |
|---|---|---|
| C1 | New page at `factory/world.html`, plus assets under `factory/world/`. Served by the existing `factory/bin/dashboard` with no server changes. | The server serves the whole `factory/` folder, localhost only. Do not add endpoints. |
| C2 | No build step, no npm, no CDN, no web fonts from the network, no network requests except same-origin reads under `jobs/` and `config.json`. Any vendored library or font is committed in `factory/world/` with its license file (as `assets/inter-LICENSE.txt` is). | Offline, "nothing to install" is the repo's ethos. |
| C3 | Use classic `<script src>` files or one inline script. **Not** ES modules loaded by URL. | `http.server` takes its MIME types from the OS; on Windows machines `.js` can be served as `text/plain`, which breaks module scripts but not classic ones. The repo supports Windows. |
| C4 | Do not edit `factory/config.json`. Read it for existing keys only: `concurrency`, `repos` (and each repo's `color`), `done_compact_days`, `done_hide_days`, `max_rounds`, `advisory_reviewers`, `routing`, `surface_reviewers`. Keep Opal-Works-only preferences in `localStorage` and URL parameters. | `config.json` is in `protected_paths`: a job branch that touches it fails the gate. |
| C5 | Do not edit `factory/bin/job`, `gate`, `route` or `checks.sh`. | Same reason, and `job` is the only writer of `job.json`. |
| C6 | Poll the way the board does: `jobs/` directory listing, each `jobs/<id>/job.json`, and a job's `round-N/` files, every 2 s with `cache: 'no-store'`. Treat a job folder with no `job.json` yet as not existing yet. Reuse the board's round cache idea so finished rounds are not refetched. | One read path, already proven. |
| C7 | Job titles come from issue text, which is untrusted. Draw them on canvas or insert them with the same `esc()` the board uses. Never `innerHTML` raw job data. | Issue text reaches agents as quoted data for the same reason. |
| C8 | The page title must **not** be `<title>Opal</title>`. Use `<title>Opal Works</title>`. | `factory/bin/dashboard` decides "is the dashboard already running" by looking for that exact title in `dashboard.html`; a second page with the same title would only confuse people reading tabs. |
| C9 | Python 3.10+, standard library only, for anything added under `tests/`. | The test suites' rule. |

Files the builder may touch outside `factory/world*`: `factory/dashboard.html` (two small additions, §9.5),
`tests/test_world.py` (new), `tests/test_reviewers.py` (one added check, §14), `tests/run_all.py` (register the suite),
`tests/README.md`, `README.md`, `INSTALL.md`, `DESIGN.md` (a paragraph each). Nothing else.

## 3. Creative direction

### 3.1 What to take from each reference

| Reference | Take this | Leave this |
|---|---|---|
| **Cutaway house** (isometric adobe cross-section on black, narrator holding it) | The core visual device. Every district is an open-front **cutaway room** seen in isometric, so you can see the crew inside. The whole world floats on the void with a soft pool of shadow/glow underneath it. Warm glowing windows and fires against deep blue-black. Faceless flat characters, no outlines, tiny props that tell the story (ladder, pots, fire, grain). | The narrator character. (Optional easter egg only.) |
| **Campfire circle** (dark crowd, one hot light, rim-lit characters, dim shadow crowd at the edges) | The **lighting model**: only active areas are fully lit; idle areas fall to deep shadow with only rim light. Characters get a 2 to 3 px rim light on the lit side. Radial colored light pools on the floor. Sparks rising. Also the **gathering ritual**: crew form a circle around the product for merge (celebration) and for escalation (worried huddle). | Literal campfire. Use a brazier or lantern, not an open fire, in the factory. |
| **Isometric village** (flat tile terrain, pink-white blocks, ladders, tiny people, fields, sheep, water) | The **ground**: flat, tile-based terrain with a lighter top face and darker side faces, paths worn between buildings, tiny ambient life, a body of water on one edge with little boats. Buildings with ladders, roof hatches and round windows. | Pastel/earth palette. Everything gets re-lit in Opal hues. |
| **Mario world map** (biomes joined into one map, castles and towers as set pieces, paths with nodes) | The **connected world** idea: districts with distinct biome themes, **joined by visible paths** (here, conveyors and ramps), with node dots on the path. Landmark buildings you can recognize from far away. Chunky, friendly proportions. | Any Nintendo character, enemy, item, logo, sprite or sound. All art and audio must be original (§12). |
| **Level HUD** (title top-left with subtitle, three empty coin slots, lives counter, red pill buttons in corners, yellow ring on the current node) | The **HUD**: a title plate top-left for the focused job, a three-slot coin row, a counter, pill buttons in the four corners. The current node is marked with a glowing ring. Cleared nodes fill in. | Mario's face, "×05" literally, red/blue button colors. |
| **Switch-block / sky railway map** (colored block bridges, a rail line, a path that crosses itself) | Visual precedent for **return loops that cross the main route** without confusing it: the rework belt runs overhead on a rail. | |

### 3.2 Palette

Start from the board's tokens (`dashboard.html :root`). **No new hues.** Derive every tint and shade by mixing a token with
black or white in code. The one exception is skin tone (§3.4).

| Token | Hex | Meaning (keep the board's meanings) |
|---|---|---|
| void | `#000000` to `#05070f` | The sky. The page is black like the board. |
| charcoal / card / line | `#0b0f1b` / `#0f1424` / `#1e2539` | Building shadow sides, steel, floor seams. |
| lifted steel | `#151b2e`, `#1e2539`, `#2a3350` | Lit faces of buildings and benches. |
| cyan `--opal-cyan` | `#00e5ff` | **Running / active.** Also the default rim light. |
| blue `--opal-blue` | `#3b82f6` | Structure, belts, neutral machinery, water. |
| purple `--opal-purple` | `#885cfc` | **Merged / done.** Also the build district's ambience. |
| magenta `--opal-magenta` | `#ec4899` | **Needs a human / alarm / failure.** Used for nothing else. |
| pass | `#4ade80` | PASS stamps and lamps. |
| changes | `#fbbf24` | CHANGES stamps, waiting, forge glow, warm window light. |
| text / muted / faint | `#eceef4` / `#8b91a7` / `#5a6178` | HUD text. |

Suggested ramps (highlight, base, mid, shadow); tune by eye, keep within each hue:

- cyan `#8cf6ff · #00e5ff · #0aa7bd · #08616f`
- blue `#93bbfa · #3b82f6 · #2a5cb8 · #1c3a74`
- purple `#b79bfd · #885cfc · #6340b8 · #3f2975`
- magenta `#f59bc6 · #ec4899 · #b0336f · #6e2045`

Rules:

1. **Semantic colors are reserved.** Magenta only ever means alarm or a human. Green only ever means PASS. Do not use magenta
   for "pretty" things (flowers, bunting, the logo-colored hairline excepted). A viewer who has never seen the page should
   learn "pink flashing = go help" in one event.
2. The background is a vertical gradient from a cyan-tinted deep navy at the top to black at the bottom (the Kurtzgesagt
   teal-to-maroon sky, re-hued), with a very sparse star/dust layer drifting slowly.
3. Roof-lit faces get the lifted-steel ramp; side faces get charcoal; each district tints its floor with its own hue at 12 to
   20% so districts read as biomes (§5).
4. Glow: additive blend, soft radial gradients, no blur filters on large layers (performance, §11).
5. No outlines on shapes. Edges are defined by value steps and rim light, as in the references.

### 3.3 Shape language

Rounded rectangles and capsules, generous corner radii (about 20% of the shorter side), no sharp spikes except on the
alarm. Buildings are chunky blocks with a lighter top face and a darker side face, one round window and one hatch per
building. Machines are made of a handful of primitives. Scale: a worker is about 1/8 of a building's height.

### 3.4 Characters

**The cast is robots and people, and the split carries meaning.** Agents are **robots**: every worker that does a stage's
job (intake, spec-writer, builder, reviewers, approver) is a robot. **People** are the humans at the edges of the factory:
the operator, the issue's author at their window (needs-info), the courier at the hand-off pad, the QA truck driver
(reopens). So "a person appears" always means "a human is involved", which reinforces the alarm: when a person walks onto
the floor, a human is needed or acting. Never put a person at a bench doing a stage's work.

Both are Kurtzgesagt-style: flat, faceless, no outlines, small hands and feet, generous proportions.

- **Robots**: rounded capsule bodies with a visor strip instead of a face, a small antenna or ear-lamp, two or four limbs, and
  a body tint from the palette. The visor shows a tiny state glyph (a dot while working, a check or wrench on a verdict, a
  zzz when off duty). Build from a small kit (4 body shapes, 6 head/antenna shapes, 8 tints, a prop slot) so a robot is a
  **seeded recipe**: the same role always looks like the same robot (the seed is the role plus the job number) and wears its
  role's prop.
- **People**: tall hair shapes in indigo or charcoal, simple clothes in palette tints. Skin tone is the one place outside the
  palette: use a warm range (suggested `#f2c3a0 #d99a6c #b0713f #7a4a2a #4f3020`) so the cast is diverse.

Model tier is shown by a small **insignia** on a robot's chest, not by color: Fable three stars, Opus two, Sonnet one, Haiku a
dot. (Read the model from `job.agents.reviewers[r]` and from `config.json` `routing`; the intake, spec-writer, builder and
approver tiers are fixed: Fable, Opus, Opus, Opus.) People wear no insignia.

### 3.5 Typography and HUD style

Inter (already bundled) at 700 to 900 with a thick dark drop shadow and a slight letter-spacing for plate titles, to get the
chunky "level title" feel without bundling a new font. Monospace stays for numbers and ids, as on the board. A bundled
rounded display font under the SIL OFL is allowed (C2) but not needed.

## 4. The world

One floating island on the void, drawn in fixed isometric projection (2:1 diamond tiles). It is one continuous map: every
district connects to the next by a visible path, so the eye can follow a product from the first dock to the last. Logical
size: about 2:1 landscape, so it fills a 16:9 screen.

Reading order is left-to-right, upper-left to lower-right, like the board's columns. The rework loop and the human bay must
be visible in the overview without panning.

```
          ┌ Receiving ┐   ┌ Blueprint ┐   ┌──── Forge Floor ────┐
 [tracker]│  intake   ├──►│   spec    ├──►│  build ──► gate arch│
 (tube)   │ +waiting  │   │           │   └─────────┬─────┬─────┘
          │  shelf    │   └───────────┘       rework│     │
          └─────┬─────┘                       (rail) │     ▼
            scrap chute                              │  ┌── Lens Ring ──┐
                                                     └──┤ review bays   │
        ┌─ Alarm Bay ─┐◄─ rescue cart ──────────────────┤ (×concurrency)│
        │ needs-human │                                 └───────┬───────┘
        └─────────────┘                                         ▼
   ┌ Hand-off Pad ┐   ┌ Done shelf ┐◄── Main Line ◄── Control Tower (approve → merge)
   └──────────────┘   └────────────┘      ⛵ harbor
```

This is a topology sketch, not a layout. The builder is free to curve the path, stack levels with ladders and ramps (as in the
village reference) and rearrange, as long as the topology and reading order survive.

### 4.1 Districts

Every district is a cutaway room (open to the camera, one side wall cut away) with an idle state and a working state. "Bays"
means one slot per concurrent job: the number is `config.json` `concurrency` (default 3); if more live jobs exist than bays,
add overflow bays dynamically rather than hiding a job.

| Stage(s) | District | Hue | What is here | Working state | Idle state |
|---|---|---|---|---|---|
| `intake` | **Receiving Dock** | cyan | A pneumatic-tube station (from "the tracker"), a sorting bench, a stamp table, a magnifier on a boom. A *waiting shelf* beside it. A scrap chute at the far end. | Inspector (Fable insignia) pulls the parcel from the tube, examines it under the magnifier, stamps it. | Lights low, inspector dozing on a stool, tube dark. |
| `needs-info` | (Receiving Dock, waiting shelf) | amber | The parcel sits on the shelf with a "?" bubble; a paper plane / letter flies out toward a window labeled "author". | The "?" bubble pulses slowly. | n/a |
| `spec` | **Blueprint Terrace** | blue | Drafting tables with glowing grid tops, rolled blueprints, a lamp. | Drafter (Opus) draws; the parcel unfolds into a blueprint, then a kit of parts. | Grid tops dim. |
| `build` | **Forge Floor** | purple with amber forge glow | The largest district. Benches, a small crane, a forge, tool walls, a parts bin. One bench per bay. | Builder (Opus) assembles the product: hammering, welding sparks, steam, parts flying in. | Forge banked to embers; builders at a break table. |
| `gate` | **Gate Arch** | blue to cyan | A scanner arch over the exit belt of the Forge Floor with a lamp row. | Beam sweeps the product; lamps tick through. PASS: green sweep, the product moves on. FAIL: buzzer, magenta flash, the belt reverses and the product is bounced back. | Lamps off. |
| `review` | **Lens Ring** (one ring per bay) | blue-purple | A turntable at the centre with up to six lens stations around it (§6.2). Unrouted stations are covered with dust sheets. | The routed reviewers walk in, take their stations, and beam their lens at the product. Stamps land as files land. | Dust sheets over everything, the turntable still. |
| `approve` | **Control Tower** | purple to magenta | A tall tower with a big stamp press and a signal lamp stack. | Approver (Opus) reads, hovers the stamp. APPROVE: stamp comes down, green. ESCALATE: the lamp stack goes magenta. | Tower dark but for a small pilot lamp. |
| `merging` | **Main Line / Loading Dock** | blue | The long belt from the tower to the harbor, a crane, cargo boats. | The product rides the belt; the crane loads it onto a boat. | Water still, a boat moored. |
| `needs-human` | **Alarm Bay** | magenta | A hazard-striped pad, a beacon tower, a rescue-cart rail, a big wall panel showing the job's number. An operator's desk with a lit lamp (the person). | See §8: the alarm. | Pad clean, beacon dark. |
| `handoff` | **Hand-off Pad** | cyan to amber | A calm pickup platform with a beacon and a sealed crate. A courier cart waits. This is **not** an alarm. | A gentle amber/cyan beacon pulses; a "ready for pickup" tag hangs on the crate. | n/a |
| `merged` | **Harbor and Done Shelf** | purple | The product sails off or is shelved in a glass display case, a small gem on a plinth. | See §8.5. | Shelf shows past products. |
| `delivered` | (Done Shelf, files lane) | purple | A canister is dropped down a tube to a tower marked "ticket". | Same as merged, different transport. | |
| `rejected` | **Scrap Chute** | faded | The product tips off the Receiving Dock into the chute; the crew-less pit has a bin that glows briefly then settles. | A stamp, a shrug, the chute. | |

The stage `needs-human` has several causes; the Alarm Bay's accident type depends on the cause (§8.2).

## 5. Products

A product is the visible form of a job. It is always **one object per job**, and it is the thing you click.

### 5.1 By deliverable kind

`job.deliverable || 'code'` (the board's rule). Raw form at intake, finished form at the end.

| Kind | Raw (intake to spec) | Finished (from build) | Notes |
|---|---|---|---|
| `code` | A rough, uncut **crystal** (the Opal gem, unfaceted). | A cut **gem** in the Opal mark's shape; each stage the job clears **lights a facet** in that stage's hue. | The gem is the product the factory exists to make. |
| `files` | A blank **canister** with a paper label. | A sealed **data canister** (cylinder, stacked-disc motif) with a wax seal and a file-count tag (the number of files in `deliverables/`). | Never merges. It ends by being run by a human. |
| `both` | A crystal in a crate, with a canister strapped to the side. | A gem and a canister, riding together, with a chain between them. | Gem merges, canister waits for a human; show that split at the end (§8.5). |

### 5.2 Modifiers (all optional, all from fields the board already reads)

| Field | Looks like |
|---|---|
| `intake.risk` `high` | A heavy crate with hazard stripes; moves slower, needs two porters or the crane. `medium`: a single amber strap. `low`: nothing. |
| `intake.surfaces` includes `ui` / `security` / `db` | A painted band (ui), a padlock (security), a small cylinder badge (db). |
| `intake.rescoped` | A "trimmed" chamfer: the crystal was cut down to size at intake. |
| `round` > 1 | One **patch** (a tape cross) per extra round. Round 3 looks well-worn. |
| `repo` (workspace mode) | A ribbon in the repo's color, the same color the board uses (§7.2). Also the color of the dock the product lands at. |
| `reopen_of` / `refiled_from` / `reopened` | Arrives from the *return truck* with a "RETURN" sticker rather than from the tube. |
| `split_from` / `split_issues` | At intake acceptance a small splitter on the belt peels off child parcels to other repos' lanes. Child parcels are drawn small, tagged with the repo color; they are **not** separate jobs here unless they have their own folder in `jobs/`. |
| cost | A faint coin counter above the product. It ticks up only when `cost_usd` changes (it is updated by `job sync`, which does not run continuously). |

Do not scale or restyle a product by cost or elapsed time beyond the coin counter; wide variance there is noise.

## 6. Crew (the agents)

**Principle: agents are ephemeral workers.** A worker appears (walks in from the district's crew door, or pops out of a
hatch) when their stage starts, and leaves when their file lands or the stage ends. Idle districts show **off-duty crew**
(dozing, playing cards, watering a plant) so the world shows spare capacity honestly. Decoration (birds, clouds, a
maintenance drone on a rail, tiny boats) is allowed and must never be mistaken for work: keep it small, slow, and
desaturated.

### 6.1 Roles

| Role | Model tier | Prop | Signature motion |
|---|---|---|---|
| intake | Fable | magnifier, rubber stamp | Squints, tilts, stamps. NEEDS-INFO: writes a letter and posts it. REJECT: drops the parcel in the chute and brushes off their hands. |
| spec-writer | Opus | pencil, compass | Draws at the drafting table; unrolls the blueprint. |
| builder | Opus | hammer, welder, wrench | The busiest. Hammers, welds, carries parts, wipes brow. On BLOCKED, holds up a sign (§8.2). |
| reviewer-code | Sonnet / Opus (by risk) | magnifier | Reads the product's "code strip" (a scroll) line by line. |
| reviewer-ux | Sonnet | a small test-user figure | Sits the product in a chair and watches it use a tiny kiosk. |
| reviewer-ui | Sonnet | calipers, swatch fan | Holds swatches against the product, measures margins. |
| reviewer-security | Opus | key ring, scanner wand | Rattles the padlock, scans for gaps. |
| reviewer-silent-failures | Sonnet | stethoscope; finger to lips ("shh") | Listens at the product for a faint hidden tick. |
| reviewer-db | Opus | clipboard, tiny forklift | Weighs the canister, checks the seals. |
| approver | Opus | the big stamp | Reads in the tower window, then lowers the stamp. |
| the operator (a person) | n/a | wrench, radio | Not an agent, and not a robot. Appears only around escalation and hand-off (§8.3). |

### 6.2 Reviewers and the Lens Ring

Reviewers run in parallel and the round waits for all of them. The turntable shows that: **one lens station per routed
reviewer**, six possible: code, ux, ui, security, silent-failures (labeled `shh` as on the board), db. Only the stations in
`job.agents.reviewers` are staffed; the others stay under dust sheets.

- A reviewer in `job.agents.advisory` is **on trial**: their station is drawn with a dashed hologram outline and a trainee
  badge, and their stamp is an outline, not a fill, matching the board's dashed chips. Their CHANGES does not send the job
  back, so it must not look like a blocker.
- A verdict lands when its file `round-N/review-<r>.md` appears with a `VERDICT:` first line. Until then the station's beam
  is on and the lamp is cyan. Then: PASS is a green check seal pressed onto the product; CHANGES is an amber wrench seal.
- Never color alone: PASS is a check, CHANGES is a wrench, FAIL (gate) is an X, advisory is dashed. This is also the
  colorblind rule (§10).
- Whenever the product is a gem the beams are thin cyan lines; for a canister they are scan rings.

## 7. Data contract

### 7.1 What is read, and what it means

Everything comes from files the board already reads. Do not invent fields.

| Source | Field / line | Used for |
|---|---|---|
| `jobs/<id>/job.json` | `id`, `title`, `stage`, `round`, `round_limit`, `started`, `ended`, `cost_usd` | Position, HUD, coin counter, done-age. |
| | `deliverable` (default `code`) | Product kind (§5.1). |
| | `intake.risk`, `intake.surfaces`, `intake.rescoped`, `intake.decision` | Modifiers (§5.2). |
| | `agents.reviewers` (name to model), `agents.advisory` | Which lens stations are staffed; which are on trial; tier insignia. |
| | `gate`, `reviews` | Fast path for verdicts (confirm with the files, below, as the board does). |
| | `repo` | Repo ribbon and dock. |
| | `pr`, `pr_url`, `issue`, `issue_url`, `issue_ref`, `ticket`, `ticket_ref`, `ticket_url`, `branch` | HUD links and the hand-off tag. |
| | `reopen_of`, `refiled_from`, `reopened`, `split_from`, `split_issues` | Arrival by return truck; the splitter. |
| `jobs/<id>/round-N/checks.md` | first line `GATE: PASS \| FAIL` | The gate arch result for round N. |
| `jobs/<id>/round-N/review-<r>.md` | first line `VERDICT: PASS \| CHANGES` | A reviewer's stamp. File absent means pending. |
| `jobs/<id>/decision.md` | first line `APPROVE \| ESCALATE`; `## Why` text | The approver's call, and the cause of an escalation (§8.2). |
| `jobs/<id>/build.md` | first line `STATUS: READY \| BLOCKED`; `### Live data request` | A builder-blocked escalation. |
| `jobs/<id>/intake.md` | `DECISION:`, `RISK:`, `SURFACES:`, `DELIVERABLE:`, `REPO:` | Only as a fallback, if `job.json` has not been synced yet. |
| `jobs/<id>/deliverables/` | the listing | File count on the canister tag. |
| `config.json` | see C4 | Bays, repo colors, done-age rules, round limit. |

### 7.2 Behavior that must match the board

- Unknown `stage`: show a small error plate on the island *and* an on-screen banner (as the board does); never crash or hide
  the job.
- Done aging: a finished job (`merged`, `delivered`, `rejected`) is shown in full until `done_compact_days`, then compact (a
  small gem on the shelf), then removed after `done_hide_days`; say how many were hidden. A `rejected` job is compact from the
  start. Missing or null config means never.
- Repo colors: config `repos` order unless the repo sets its own `color`; fall back to the board's hash-color function. Copy
  the board's `REPO_COLORS` list so the two pages agree.
- Escalated and handed-off jobs show the same instructions the board shows on the card hint (merge PR #n; open a PR from
  branch; run the files), as HUD text, not in the world.

### 7.3 Detecting events

The factory has no event stream. Derive events by **diffing each poll against the last snapshot** of every job:

| Diff | Event |
|---|---|
| job appears | `arrive` (new products come from the tube; or from the return truck if reopen fields are set) |
| `stage` changes | `move(from, to)` |
| `round` increases | `new-round` (patch, counter) |
| `gate` pending to PASS / FAIL | `gate-result` |
| a review verdict appears or changes | `verdict(reviewer, v)` |
| `decision.md` first line appears | `decision` |
| `cost_usd` changes | `coin` |
| job disappears (hidden by done aging, or folder removed) | `leave` quietly (fade, never a fanfare) |

### 7.4 What is not knowable (do not fake it)

- **Backlog.** `job create` runs on demand; unstarted issues have no folder. Do not draw an "inbox" of future work. The tube
  and the parcels only exist once a job exists.
- **Which agent is doing what at second granularity.** The only live signals are the stage, the round and the file system.
  Between files landing, a crew works in a loop animation; do not animate fake progress bars.
- **History before the page loaded.** On first load, place everything at its current station with no transitions (a short,
  tasteful "lights come on" intro is fine). Do not invent a backstory for what happened before.
- **How long a job has left.**

### 7.5 Catch-up and bursts

- Several events for one job in one poll (for example `build` to `review` while the tab was throttled): play at most
  **three** hops, sped up, then snap the remainder.
- When the tab has been hidden, on return **snap** to the current state; never replay a backlog. Events older than 10 s at
  the moment of display are skipped.
- A global event queue plays at most **two** transitions at once (camera and attention are limited); extras wait their turn,
  but state is never wrong for long: the world's positions are authoritative, animation is how they get there.
- An escalation event jumps the queue (§8.2).

## 8. The animation choreography

Real stage changes are rare. Everything below should feel good at one event every minute or so, and remain readable when six
arrive together.

### 8.1 The happy path

| Event | Sequence (about 3 to 6 s unless noted) |
|---|---|
| `arrive` | A parcel shoots down the tube and thunks into the sorting bench. The inspector wakes. |
| `intake` to `spec` (ACCEPT) | Stamp lands (green ring). Parcel rides the belt to the Blueprint Terrace. If `rescoped`, a chamfer is cut first. |
| `spec` to `build` | The blueprint rolls up into a kit; the belt carries the kit to a free bench. A builder walks in. |
| `build` to `gate` | The assembled product rolls onto the exit belt toward the arch. |
| `gate` PASS | Green sweep, a chime. The product proceeds. Gate FAIL: see 8.4. |
| `gate` to `review` | The product rides up to a free Lens Ring and onto the turntable; the routed reviewers walk in and take stations. |
| a verdict | The reviewer's beam flashes, their seal presses onto the product, the reviewer salutes and walks out. |
| all verdicts in, all blocking PASS | The turntable lowers the product onto a lift that rises to the Control Tower. |
| `review` to `build` (CHANGES) | The product is lifted onto the **rework rail**, rides overhead back to the Forge Floor, a patch is applied, the round counter ticks. A returning crew goes in. |
| `approve` to `merging` (APPROVE) | The stamp comes down (green). The product rides the Main Line. |
| `merging` to `merged` | See 8.5. |

### 8.2 The alarm (escalation)

The user's ask: an escalation to a human is an **accident on the factory floor with sirens**. Do it properly, and
differentiate causes, because the board's "Needs human" is one column and the causes are very different. All causes are
derivable from files (best effort; fall back to the generic jam if unreadable):

| Cause | How to detect it | Accident |
|---|---|---|
| Builder blocked | `build.md` first line `STATUS: BLOCKED`; `decision.md` `## Why` starts "The builder is blocked" | The builder jams a **locked vault door** on the bench: sparks, a "locked" padlock sign. If `### Live data request` is present, the sign says **key needed** and a small key icon blinks. |
| Gate failed on the last round | `## Why` starts "The gate failed in round" | A **short circuit** at the gate arch: sparks, smoke, the arch flickers. |
| Review rounds exhausted | `## Why` starts "Review rounds exhausted" | A **jam** at the review bay: the rework rail pile-up, gears stuck, smoke; the product wedged. |
| Approver escalated | `decision.md` first line `ESCALATE` and `## For the human` present, `## Why` not one of the above | A **fork in the conveyor**: the signal lamp stack goes magenta and the product stops at a switch that needs a lever pulled. |
| Merge failed | `## Why` mentions a merge conflict or a merge-time gate failure | A **collision at the loading dock**: the crane drops the crate, parts scatter. |

Choreography, for a live transition into `needs-human` (whichever cause):

1. **The accident** (about 2 s) at the district the product was in. A *screen-space shake* of at most 8 px that decays in
   0.4 s (none under reduced motion), a spark burst, a puff of smoke, the crew freezes and looks.
2. **The siren** (about 6 s of full effect): a rotating beacon on the Alarm Bay and on every district tower. Magenta light
   sweeps around the island as a slowly rotating cone (**not a full-screen strobe**, §10). The island's ambient light shifts
   toward magenta by 25%. The HUD plate for that job turns magenta and says what happened in plain words ("003 needs a human:
   review rounds exhausted").
3. **The rescue**: a rescue cart runs along its rail, the nearest crew load the product, and the cart carries it to the Alarm
   Bay's hazard pad. The camera follows, then returns to the overview.
4. **The settled alarm**: after the full effect, the siren drops to a calm state that can run for days without nagging:
   a slow beacon pulse (1 Hz or slower), a steady magenta lamp on the pad, a faint haze, the operator's desk lamp on. A
   small wall panel at the Alarm Bay shows the job number and "waiting for you". If audio is on, the siren sounds only
   during step 2 and then stops.
5. **Multiple escalations**: each job gets its own pad slot; the beacon pulses once per waiting job in a row; the HUD counts
   them.

Resolution, when the stage leaves `needs-human`:

- Back to `build` (feedback given): the operator (a person) walks in with a wrench and a clipboard, taps the product, the hazard
  light flicks off, a thumbs-up, and the product returns to the Forge Floor on the rescue cart. The island's ambient shade
  fades back over 3 s.
- To `rejected`: the operator stamps it, the cart tips it down the scrap chute.
- To `merged` (a human merged the PR): the happy-path merge celebration (8.5).
- When **no** job is in `needs-human` anywhere, the island must be fully calm. No lingering pink.

On first page load with a job already escalated, skip steps 1 to 3: show the settled alarm directly (step 4) and play the
siren for **no more than 2 s** at most, only if sound is enabled and the user has interacted.

### 8.3 The people

A small recurring set of people stands for the humans around the factory: the **operator** (whoever runs it), the **author**
(at a window above the Receiving Dock), the **courier** (hand-off pad) and the **QA driver** (return truck). They are the
only characters allowed to look back at the viewer and wave. The operator shows up at escalation resolution (above) and at
the hand-off pad when a human is about to merge; the author when `needs-info` posts a question or an answer arrives; the
courier at `handoff`; the QA driver when a reopened job arrives. Never drawn as a specific real person.

### 8.4 Gate failure and rework

- **Gate FAIL**: the arch buzzes, a magenta X flashes on the product, the belt reverses (the product is bounced back), builder
  gets the log (a scroll hits their bench). No reviewers spawn. This is a *round*, so the counter ticks and the product gets a
  patch. It is not an escalation; do not use the siren. (It uses the magenta X, and nothing louder.)
- **Review CHANGES**: see 8.1. Advisory CHANGES: an outline seal; the product does not move back.

### 8.5 Merge and done

On `merging` to `merged` (GitHub mode, the factory merged), or `handoff` to `merged` (git mode, a human merged):

1. The crew that touched this job (builder, reviewers, approver, up to 8 figures) walk to the Loading Dock and form the
   **gathering circle** around a brazier/lantern with the product in the middle, lit by rim light (the campfire reference).
   Sparks rise. About 3 s.
2. The crane lifts the product onto a cargo boat in the repo's dock. The boat sails to the island's edge and out of frame.
   For `both`: the gem sails; the canister stays at the Hand-off Pad with its "ready to run" tag.
3. A small gem is placed in a display case on the **Done Shelf**, with the job number on a plinth.
4. A short original chime (muted by default, §10).

`delivered` (a files job whose team ran them): the canister drops into a tube labeled "ticket" and a little flag goes up on the
ticket tower. `rejected`: see §4.1.

### 8.6 Hand-off

`handoff` is where the work is finished and a human just has to act (open the PR, run the files). It is **good news**:
calm beacon, a sealed crate, a courier cart waiting, an amber/cyan pulse, no siren. The HUD shows the board's hint text.
(Open decision D4 asks whether this should instead live in the Alarm Bay; the default is separate.)

### 8.7 Ambient life

At all times: slow cloud/dust drift, water shimmer, belts always moving at a walking pace (even empty), forge embers,
off-duty crew idling, a rare maintenance drone, a slow breathing of each district's lamp. Keep ambient motion at **≤ 25%**
of the visual energy of an event, so events pop.

### 8.8 When the factory is offline

If polling fails (server down, folder missing): the world goes into a **power outage**: lights fade to 15%, belts slow to a
stop, a "connection lost" lantern swings from the HUD with the error text the board would show. When polling recovers, lights
come back up district by district, left to right, in about 1.5 s. Do not clear the world's last known state while offline.

## 9. HUD and interaction

### 9.1 HUD layout (inspired by the level HUD; four corners)

- **Top-left: the title plate**, for the focused job (hover, click, or auto-follow). Large title, subtitle line = the district
  name in plain words ("Forge Floor, round 2"). Below it, **three coin slots** (or `round_limit` slots if different): empty is
  a dashed circle, a used round is a filled gold coin, the current round pulses. To the right of the coins, a counter: **rounds
  left** (`round_limit - round`) in the "lives" position, and the job's cost. A risk tag.
- **Top-right**: a pill button **Menu** (legend, settings, keyboard help) and a small status line (`jobs/ · time`, as the board).
- **Bottom-left**: pill button **Map view** (the overview camera). Below it, the camera mode: Overview, Follow, Tour.
- **Bottom-right**: pill button **Items** (the product tray: a list of all jobs with stage, round, cost, one-line each; click
  one to focus). Next to it, the sound toggle.
- **Bottom center**: a thin ticker of the last few events in plain words ("003 passed the gate", "004 needs a human"). Also
  fed to an `aria-live="polite"` region (§10).

HUD pills use the Opal gradient hairline and charcoal, never red/blue/yellow plates.

### 9.2 Path trail

When a job is focused, draw its journey on the world as a **trail of nodes** along the paths, like the map dots in the
reference: filled for stages it has cleared, a glowing cyan ring on the current one (the "yellow ring"), hollow for the
stages ahead. A rework loop is shown as a loop on the trail with a patch icon.

### 9.3 Camera

Overview (everything), Focus (zoom to a district or product, smooth ease, roofs peel back for the cutaway), Follow (tracks a
job), and **Tour** (an auto-director for wall displays: it holds the overview, and when an event happens it eases to the
district for the event's duration, then back; an escalation always takes priority). Zoom with wheel/pinch, pan by drag, double
click to focus, `Esc` to overview. The camera never leaves the island's bounds.

### 9.4 Click and hover

Hover or keyboard focus on a product or a crew member shows a plate (the title plate). Click opens a small job panel with
the board's essentials: title, stage, round, verdict chips (same labels as the board: `gate`, `code`, `ux`, `ui`, `sec`,
`shh`, `db`), cost, elapsed, links (issue, sub-task, PR), the card's hint text, and a **Open in board** button (§9.5).

### 9.5 Link with the board

Two small, safe changes to `factory/dashboard.html`:

1. A "World" link in the header, next to the status.
2. `#job=<id>` in the URL opens that job's drawer on load (and when the hash changes). Opal Works' **Open in board** uses it.

Opal Works gets a matching "Board" link. The board's markdown viewer and file drawer are not duplicated in the world page.

### 9.6 Kiosk and URL parameters

- `?kiosk=1`: hide the Menu/status clutter, hide the cursor after 3 s idle, start in Tour, request fullscreen on the first
  click.
- `?demo=1`: run the simulator (§12). `&seed=<n>` makes it deterministic. `&speed=<x>` scales time.
- `?camera=overview|tour|follow`, `?sound=1`, `?quality=low|auto|high`.
- Persist menu choices in `localStorage` with try/catch (it can throw); URL parameters win.

## 10. Accessibility, comfort and safety

- **Photosensitive safety is a requirement, not polish.** Nothing flashes more than 3 times per second. The alarm is a slowly
  rotating light cone and a gentle ambient shift, **not** a full-frame red strobe. No large-area high-contrast alternation.
  Keep the maximum luminance change of any full-screen element under 10% per frame.
- `prefers-reduced-motion: reduce`: no shake, no camera moves except cuts, no particle bursts, belts static, crews in a fixed
  pose; state is conveyed with the HUD, stamps and a still beacon. The page must be fully informative without animation.
- Not color alone: shape and icon carry every status (check, wrench, X, dashed, padlock).
- Keyboard: Tab cycles through jobs (products) and the HUD; Enter opens the panel; `M` map view; `T` tour; `S` sound; `?`
  help; `Esc` closes/overview. Every interactive element has a visible focus ring in cyan.
- An `aria-live="polite"` region announces events in plain words, rate-limited to one per 3 s.
- A **List view** (the Items tray) gives the same information with no canvas, and works with a screen reader.
- Sound is **off by default** (browsers block autoplay anyway). All sound is synthesized with WebAudio (no files): a short
  rotating siren sweep (lower volume, 6 s max), stamp thunk, conveyor hum (very quiet, optional), a gate chime, a merge
  chime, an original six-note "level clear" jingle. Never use Nintendo's jingles or any recognizable theme.
- Contrast: HUD text at least 4.5:1 on its plate.

## 11. Technical approach

Recommended, not mandatory. If the builder chooses differently, record why in the PR.

- **One `<canvas>` with Canvas 2D** for the world, drawn procedurally by code (paths, gradients, rounded rects), plus a DOM
  overlay for the HUD and the list view. Static scenery is rendered once to offscreen canvases and reused, with the lit and
  dim variants of each district composited by alpha. Reason: 60 fps at 4K on a wall TV, additive-blended glow and
  particles, no layout cost, easy to pause. SVG-DOM for hundreds of animated parts is the likely cause of the framerate
  problems this spec is trying to avoid. Pre-rendering characters into small sprite sheets at load is acceptable.
- **Hand-written, small, dependency-free** timeline/tween helper, particle pool, isometric helpers (`toScreen`, `toWorld`,
  depth sorting by tile), a deterministic seeded RNG, a state machine per job and per crew member.
- **Separate three layers**, so each can be tested alone: (1) *data*: polling, parsing, snapshots, diffing, event
  derivation, with no drawing; (2) *world state*: where each product and crew member should be, derived purely from job data
  (this is authoritative); (3) *render and animation*: tweens from the current drawn pose to the target pose. Rendering must
  never be the source of truth.
- Suggested files: `world.html` (shell and HUD DOM), `world/data.js`, `world/state.js`, `world/render.js`,
  `world/art-*.js` (districts, characters, products), `world/hud.js`, `world/audio.js`, `world/demo.js`, `world/world.css`.
  Load as classic scripts (C3), with a tiny namespace object, not globals sprayed everywhere.
- **Performance budget**: 60 fps at 1080p on a mid-range laptop with 3 live jobs and the alarm on; never below 30 fps at 4K
  (`quality=auto` drops particle counts, then the glow layer, then resolution scale, in that order, to hold it).
  Device pixel ratio capped at 2. Hidden tab: stop `requestAnimationFrame`, keep polling at 2 s, snap on return. Memory:
  stable over 24 h (cap particles, destroy finished tweens, no growing arrays; test with the demo at `speed=50`).
- **Polling**: same as the board (C6). A request in flight is never doubled up; a poll error never throws away the last
  state. Cache a settled round's verdicts exactly as the board's `roundVerdicts` does.
- **Resilience**: any unexpected field shape logs one console warning per kind and degrades; it never stops the render loop. A
  thrown error in one district's art must not blank the island (catch per-layer, draw a placeholder).

## 12. Demo / simulation mode

This is required. The factory is quiet most of the day, and a spec like this cannot be developed, screenshotted or shown off
against a real, empty `factory/jobs/`.

`?demo=1` ignores the real folder and drives the same data layer from a scripted fake job set, using the same diffing and
events as real mode. It must cover **every** state and edge the world draws:

1. A clean code job, intake to merged (about 90 s at speed 1; `&speed=` scales it).
2. Intake NEEDS-INFO, then an answer, then ACCEPT.
3. Intake REJECT (scrap chute).
4. A `rescoped` job; a `high` risk job with `ui`, `security` and `db` surfaces (all six stations staffed, two advisory).
5. Gate FAIL, rework, gate PASS.
6. Review CHANGES from a blocking reviewer, rework, a second round with all PASS.
7. Advisory CHANGES that does **not** send the job back.
8. Each of the five escalation causes (§8.2), and resolutions: feedback to build, rejected, merged by a human.
9. `files` job (canister) to `handoff` to `delivered`; `both` job (gem + canister, merged gem, waiting canister).
10. Git-mode handoff (calm pad) then merged by a human.
11. A reopened job (return truck); a job with a `split_issues` splitter.
12. Workspace mode: three repos with three colors, three docks.
13. An unknown stage (the error plate and banner).
14. Power outage and recovery (a button in the debug panel).

Also: a **debug panel** (`?debug=1`) with: force any job to any stage, trigger any event, toggle each escalation cause,
pause/step the clock, show FPS, bays and the queue length, and show the world's authoritative state as JSON. And a
`?freeze=<seconds>` option to render deterministically at a point in the scripted timeline, for screenshots.

Simulator data must be clearly synthetic (job titles like "Demo: add a subtract function"), and `?demo=1` shows a persistent
"DEMO" tag in the HUD so nobody mistakes it for the real factory.

## 13. Acceptance criteria

Numbered so the review and the tests can cite them. "The page" means `factory/world.html` served by `factory/bin/dashboard`.

**Serving and constraints**

1. `GET /world.html` returns 200 on `factory/bin/dashboard`, its `<title>` is `Opal Works`, and `GET /dashboard.html` still
   has `<title>Opal</title>` (so "already running" detection still works).
2. The page makes no requests except same-origin reads of `jobs/` and `config.json`, and its own files. No `http(s)://` URL
   appears in `world.html` or `world/` outside comments and license files.
3. Nothing in `factory/world.html` or `factory/world/` is an ES module (`type="module"`, `import`/`export` statements).
4. `factory/config.json`, `factory/bin/job`, `gate`, `route`, `checks.sh` are byte-identical to `main` after the change.

**Data and board parity**

5. With real data: each job from `jobs/` appears exactly once, at the district for its `stage`, matching the board's column for
   it (intake/needs-info to Receiving Dock; spec; build/gate; review; approve/merging; needs-human; handoff; merged/delivered/rejected).
6. A job's round shows as the number of patches and the coin slots; its gate and each routed reviewer's verdict appear as the
   same labels and values as the board's chips. Advisory reviewers look provisional.
7. An unknown stage gives a visible banner and an error plate, never a crash.
8. `done_compact_days` and `done_hide_days` are honored; hidden jobs are counted, not lost. A `rejected` job is compact from
   the start.
9. Repo colors match the board for the same `config.json`.

**Animation and events**

10. A stage change shows a visible transit of the product between the two districts, within 2 s of the poll that saw it
    (the transit itself may take up to 6 s).
11. On first load nothing replays: every product is at its current station within 3 s, with no transit animations.
12. When a hidden tab becomes visible, the world reaches the current state within 1 s with no backlog replay.
13. Reviewers appear only for routed reviewers; stations for unrouted ones stay covered. Crew appear when their stage begins and
    leave when it ends.
14. Gate FAIL plays the bounce-back; it does **not** play the siren.

**Escalation**

15. Entering `needs-human` plays the accident, the siren and the rescue within 10 s total, in that order, for a live transition.
16. After the full effect, the alarm settles to a calm state (one beacon pulse per second at most). It persists as long as
    any job is in `needs-human`, and the island is fully calm 5 s after the last one leaves.
17. The five causes in §8.2 show five visibly different accidents, and a cause that cannot be read falls back to the generic
    jam without error.
18. `handoff` never uses the alarm.
19. No full-screen element changes luminance by more than 10% per frame, and no element flashes more than 3 times per second
    (verified by a unit test of the alarm's timing parameters and by inspection).

**Interaction and accessibility**

20. Every product is reachable and openable by keyboard; the job panel shows the same links as the board's card and an "Open
    in board" button that opens `dashboard.html#job=<id>`, which opens that job's drawer.
21. `prefers-reduced-motion: reduce` removes shake, bursts and camera moves and leaves the page fully informative.
22. The List view contains every job, with stage, round, verdicts, cost, and works without the canvas.
23. An `aria-live` region announces events, rate-limited.
24. Sound is off until the user turns it on; the siren never plays on page load without an interaction.

**Robustness and performance**

25. Stopping the server shows the power-outage state and keeps the last-known jobs; restarting restores them without a page reload.
26. With `?demo=1&speed=50` for 30 minutes, memory growth is bounded (no unbounded arrays; particle and tween pools are capped)
    and frames do not drop below 30 fps at 1080p.
27. 3 live jobs plus the alarm hold 60 fps at 1080p on a mid-range laptop; `quality=auto` degrades in the stated order.
28. Demo mode covers every item in §12 and shows a visible DEMO tag.

## 14. Tests and docs

- `tests/test_world.py`, in the style of `test_dashboard.py` (standard library only; run through `run_all.py`): server serves
  the page and the title rule (AC 1); the static scans for AC 2 and 3; a scan that every reviewer in `config.json`
  `surface_reviewers` and `routing` has an entry in the world's reviewer table (so adding a reviewer without a lens station
  fails a test, the same guard `test_reviewers.py` applies to the board); a parse of the `?demo` scenario listing to check it
  names every stage in `TRANSITIONS` (read from `factory/bin/job`) plus the five escalation causes; and a pure-logic test of
  the alarm timing parameters (AC 19) if the parameters are kept in a plain data file, which is a reason to do that.
- `tests/test_reviewers.py`: one added check that the world page knows each routed reviewer, next to the existing check on the
  board.
- A **screenshot procedure** in `tests/README.md`, not an automated test (a headless browser is not a repo dependency): how
  to run `?demo=1&freeze=<s>` for each notable moment with Playwright if present. A set of reference screenshots the builder
  made, committed to `docs/assets/world/` and linked from the README, is a good deliverable.
- Docs: a "Opal Works" section in `README.md` under Dashboard (URL, `?demo=1`, `?kiosk=1`), a line in `INSTALL.md`'s dashboard
  step so the new files are copied (`factory/world.html`, `factory/world/`), and a short paragraph in `DESIGN.md` on the
  principle (read-only, derived from job files, no new writers).

## 15. Suggested phasing

The factory's intake rescopes jobs that are too big, so file this as an epic and let it split, or hand over the phases
yourself. Each phase is shippable and leaves the world better than before.

1. **Skeleton**: data layer, snapshot diff, event derivation, world state, polling; the isometric island with all districts as
   plain colored blocks and products as colored gems moving between them; HUD title plate; the Items list view; demo mode with
   the happy path. Acceptance: 1 to 5, 7 to 11, 20, 22, 24, 28 (partial).
2. **The look and the crew**: the art kit (cutaway rooms, palette, lighting, rim light), characters, ephemeral crews and
   idle states, products by kind and modifier, review lens stations, verdict seals, gate arch, rework rail, merge circle and
   harbor, Done Shelf.
3. **The alarm and the drama**: the five accidents, the siren and the settled alarm, the rescue, the operator, hand-off pad,
   power outage, Tour camera.
4. **Polish and reach**: audio, kiosk, reduced motion, accessibility pass, performance pass, debug panel, docs and screenshots.

## 16. Intellectual property and attribution

The references are for *style*. Do not copy, trace or closely imitate any frame, character, prop layout or sound from
Kurtzgesagt or Nintendo material. No Mario, Peach, Bowser, pipes-as-pipes, power-ups, question blocks, castle silhouettes
that resemble theirs, or their jingles. The look is "flat vector cutaway diorama and connected map", which is a genre. Every
shape, character and sound here is original and generated by code. No logos of GitHub, Jira, Atlassian or Anthropic on the
island (the "tracker" is a generic tube; the Opal gem is the only logo, and it appears as the product, not a brand plate).

## 17. Open decisions

Answered 2026-12-04: D1, D3, D4, D6, D7, D8 and D10 take their default; D2 and D5 are decided as shown; D9 is deferred. A
default stands until someone changes it, so the builder is never blocked.

| # | Question | Default |
|---|---|---|
| D1 | Name: **Opal Works**? | Opal Works |
| D2 | Characters | **Decided: people and robots.** Agents are robots; humans at the edges (operator, author, courier, QA) are people (§3.4). |
| D3 | Should the page link back and forth with the board (a link on each, plus `#job=<id>` deep links)? | Yes (§9.5) |
| D4 | `handoff` (ready for a human to open a PR or run files): its own calm pad, or in the Alarm Bay? | Own calm pad |
| D5 | Add an append-only event log written by `factory/bin/job advance` so the world can replay history and start with a backstory? | **Decided: out of scope here.** Tracked in a separate follow-up issue. v1 is client-side diff only. |
| D6 | Sound: build the WebAudio sounds, or ship silent? | Build, off by default |
| D7 | Should products visibly differ by `risk` and `surfaces`, or only by deliverable kind? | Differ (§5.2) |
| D8 | Include the Tour auto-director and kiosk mode in v1? | Yes (§9.3, §9.6) |
| D9 | Is a heavier vendored renderer (for example PixiJS, committed with its license) acceptable if Canvas 2D proves too slow? | **Deferred.** Start on Canvas 2D; if the frame budget fails, stop and ask rather than vendor anything. |
| D10 | Show the siren's cause in words on the HUD (for example "review rounds exhausted"), or only as a visual accident? | Both |
