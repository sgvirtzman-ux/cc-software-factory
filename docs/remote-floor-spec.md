# Remote Opal Works: the factory floor on a tablet or a wall TV

Status: draft spec, v0.1
Audience: the agent that builds it. Read it top to bottom once, then use §11 (acceptance criteria) as the checklist.

## 0. The pitch

Opal Works (`factory/floor.html`) is good enough to leave running on a wall TV, but today it only runs on the machine
that runs the factory: `factory/bin/dashboard` serves on 127.0.0.1 on purpose, so job files never reach the network.

This adds a **publisher**: a small process that runs next to the factory, reads the job files the way the pages do,
boils them down to one redacted `snapshot.json`, and uploads it, with the page files, to static hosting (Azure Blob
static website first, S3 and others through sinks). The same floor page, loaded from there on a known device, reads the
snapshot instead of the job files. Nothing is pushed to the factory, nothing on the factory machine listens on the
network, and nothing that is a file's contents ever leaves the machine.

The read-only board (`factory/dashboard.html`) gets the same treatment later, as an option (phase 5).

## 1. Goals and non-goals

Goals

1. Opal Works runs on a tablet and a wall TV, away from the factory machine, showing the same jobs within about ten
   seconds of the local page.
2. What leaves the machine is an explicit allowlist, decided here and enforced in one place.
3. The remote page says honestly when the factory has stopped or gone quiet, using the floor's existing power-out state.
4. Standard library only, Windows included, no build step, no new writers in `factory/jobs/`. The same rules as the rest
   of the factory.
5. Remote screens pick up new page versions on their own, so a TV left running for weeks doesn't drift.

Non-goals (v1)

- Several factories on one view (later; the format leaves room, see D8).
- Issue text, specs, reviews, check logs, decision text or deliverable contents, ever (D2).
- Any write action from a remote page. Both pages are read-only today and stay that way.
- Sign-in (Entra ID, Static Web Apps password protection, Front Door). Possible later; v1 uses a capability URL (D1).
- Push or WebSockets. Remote pages poll, like the local ones.
- Replay of history from before the page was opened. That is #66 (`events.jsonl`); see D7.

## 2. Decisions

| # | Decision | Why |
|---|---|---|
| D1 | **Access is a capability URL.** Everything is uploaded under an unguessable path prefix: `https://<account>.<zone>.web.core.windows.net/<token>/floor.html`, where `<token>` is `secrets.token_urlsafe(32)`. Anyone holding the URL can watch; nobody else can find it. The site root holds only `robots.txt` (`Disallow: /`). Pages carry `<meta name="referrer" content="no-referrer">` and `<meta name="robots" content="noindex">`. Rotating the token is one command. | The audience is a few known devices (a tablet, a wall TV). A TV can't do SSO, and Blob static websites have no auth at all, so the URL is the key. |
| D2 | **The snapshot is an allowlist, never a copy.** It holds what the floor already derives from the files (§4) and nothing else. Unknown `job.json` keys are dropped, not passed through. | The local page's "no file contents" guarantee survives going remote. Issue titles and cost are published (approved). |
| D3 | **A separate publisher process, `factory/bin/publish`,** started by `/factory run` next to the dashboard when publishing is configured. It never writes in `factory/jobs/` and never listens on a port. | Keeps "no new writers". The factory runs the same whether publishing works or not. |
| D4 | **Pluggable sinks:** `azure-blob` (container SAS, PUT), `s3` (SigV4, standard library), `command` (any upload CLI, argv with placeholders, no shell) and `folder` (a local or shared folder). | Azure first, S3 available, and no hard dependency on any vendor or SDK. |
| D5 | **Settings and secrets live outside the repo:** `~/.opal/publish.json` by default (`--settings` or `OPAL_PUBLISH_SETTINGS` to change it), never in `config.json`. INSTALL adds a Claude Code `deny` rule for reading that file. The full URL and the SAS are never printed in a way that reaches a transcript (§6). | Same convention as `tools/safe-sqlcmd`: secrets sit outside every repo and out of agents' reach. |
| D6 | **Remote cadence:** the publisher reads the files every 2 s, uploads at most every 5 s and only on change, and re-uploads at least every 30 s as a heartbeat. Remote pages poll every 5 s. | Approved "5–10 s is fine for now". Heartbeats tell "quiet" apart from "gone". |
| D7 | **Transitions are kept by the publisher** (the last 50 stage moves, diffed from its own 2 s reads, in memory) and replayed by the remote floor, so a job that goes `approve → merging → merged` inside one upload window still animates each move. When #66 lands, the publisher reads `events.jsonl` instead, and nothing on the page changes. | The floor works out events by diffing polls; a slower cadence would make products teleport. |
| D8 | **Room for later:** the snapshot carries `factory.name`, and every factory has its own token prefix, so a later multi-factory view can read several snapshots side by side. | "Later" for multi-factory, without a format break. |
| D9 | **Power out means what it says.** A clean stop uploads a final snapshot with `"stopped": true` (the page says "The factory stopped at 10:42"). A snapshot older than 90 s by the server's clock is "lost contact" (the page says "No word from the factory since 10:42"). Both use the existing power-out state. | Approved: the last state stays up with the power out. |

## 3. How it fits together

```
factory machine                                       Azure Blob static website ($web)
───────────────                                       ────────────────────────────────
factory/bin/job ──writes──> factory/jobs/             /robots.txt
                                  │                   /<token>/floor.html, floor/*.js, assets/*
factory/bin/publish ──reads───────┘                   /<token>/snapshot.json   (Cache-Control: no-cache)
        │  builds redacted snapshot, diffs                     ▲            ▲
        └──PUT (sink)──────────────────────────────────────────┘            │ GET every 5 s
                                                                    tablet, wall TV
```

- The **page files** are uploaded once at start and again when their hash changes. Order: assets and scripts first,
  HTML last, so a device that reloads mid-upload never gets a new page with old scripts.
- `snapshot.json` is uploaded with `Cache-Control: no-cache`, so devices revalidate with `If-None-Match` and get a `304`
  between changes. Page files get `Cache-Control: no-cache` too. Their hash is in the snapshot (`pages_version`), and a
  remote page that sees a new `pages_version` reloads itself, keeping its URL (kiosk and sound settings live there).
- Content types are set on upload: `text/html`, `text/javascript`, `font/woff2`, `image/svg+xml`, `image/x-icon`,
  `application/json`, `text/plain`.
- **Only these files are ever uploaded:** `floor.html`, `floor/*.js`, `assets/*`, `snapshot.json`, `robots.txt`, and
  later `dashboard.html` when the board is enabled. This is a fixed list in code. `config.json`, `jobs/`, `bin/`,
  `lib/`, `checks.sh` and the settings file are never uploaded, whatever the settings say.

## 4. The snapshot (format 1)

```json
{
  "format": 1,
  "factory": { "name": "opal" },
  "published_at": "2026-12-06T18:04:05Z",
  "stopped": false,
  "interval_s": 5,
  "heartbeat_s": 30,
  "pages": ["floor"],
  "pages_version": "<sha256 of the published page files, first 16 hex>",
  "config": {
    "concurrency": 3, "max_rounds": 3, "done_compact_days": 3, "done_hide_days": 7,
    "repos": { "<name>": { "color": "<color or null>" } }
  },
  "jobs": {
    "<job-id>": {
      "job": { "<allowlisted job.json keys only>": "..." },
      "intake": { "<allowlisted KEY: value header lines of intake.md>": "..." },
      "rounds": { "1": { "checks": "GATE: PASS", "review-code": "VERDICT: PASS", "merge-checks": "..." } },
      "build": "STATUS: READY",
      "decision": "ESCALATE",
      "cause": { "kind": "builder-blocked", "keyNeeded": true },
      "deliverables": 2
    }
  },
  "transitions": [ { "seq": 41, "at": "2026-12-06T18:03:58Z", "job": "<job-id>", "from": "approve", "to": "merging", "round": 1 } ]
}
```

Rules:

- **`job`**: only keys the pages read: `id`, `issue`, `title`, `issue_url`, `pr`, `pr_url`, `repo`, `kind`, `stage`,
  `round`, `round_limit`, `intake` (`decision`, `rescoped`, `risk`, `surfaces`), `agents.reviewers`, `gate`, `reviews`,
  `cost_usd`, `started`, `ended`. Check the exact list against `factory/floor/data.js` and `dashboard.html` when
  building, and keep it in one place in code. **`worktree` is never published** (it names local paths and the user).
- **`intake`**: only the header keys `data.js` reads.
- **Round files, `build.md`, `decision.md`**: first line only, and only when it matches the verdict shapes the pages
  already recognise (`GATE: PASS|FAIL`, `VERDICT: PASS|CHANGES`, `STATUS: READY|BLOCKED`, `APPROVE`, `ESCALATE`,
  `REJECTED`, …). Anything else is published as `null`, never as free text.
- **`cause`**: worked out on the factory machine by a Python port of `escalationCause()` in `data.js` (kind and
  `keyNeeded` only, never the text it was read from). A test runs both over the same fixtures so they can't drift.
- **`deliverables`**: a count. File names are not published.
- **`config`**: only the keys listed above. No prices, labels, tracker settings or protected paths.
- **`transitions`**: at most 50, oldest first, `seq` increasing for the life of the publisher process.
- A `job.json` that doesn't parse (caught mid-write) keeps its last good version, as on the pages. A job folder with no
  `job.json` yet is skipped.
- Size: about 1 KB a job. Fifty jobs is about 50 KB, so the heartbeat costs a device about 150 MB a day, well inside
  Azure's free egress.

## 5. The publisher: `factory/bin/publish`

```
publish                 run until stopped (what /factory run starts)
publish --once          build and upload one snapshot (and the pages if changed), then exit
publish --init          write a settings template with a fresh token to the settings path; never overwrite one
publish --check         validate settings, upload a probe, read it back through site_url, report pass/fail
publish --url           print the full capability URL (meant for your own terminal, see §6)
publish --rotate        new token; upload everything under it; delete the old prefix if the sink can, else say how
```

Behaviour:

- **One per factory.** A lock keyed by the factory's path, in the OS temp folder (`msvcrt` on Windows, `fcntl`
  elsewhere, as the factory already does). A second start says it's already running and exits 0.
- **Not configured is not an error.** No settings file, or `"enabled": false`, makes it say so and exit 0. `/factory run`
  then carries on silently.
- **Bad settings fail at start** (exit 1, one plain line naming the key). Upload errors after start never stop it: it
  backs off 5 s → 10 s → 20 s → 60 s, prints one line per distinct error at most every 10 minutes, and says when it's
  back. The remote page shows the outage on its own after 90 s, which is the honest signal.
- **Clean stop** (Ctrl-C, SIGTERM): uploads a final snapshot with `"stopped": true`, then exits.
- **Quiet**: one line at start (sink type, masked URL, pages), then only errors and recoveries.

Settings (`~/.opal/publish.json`):

```json
{
  "enabled": true,
  "factory_name": "opal",
  "pages": ["floor"],
  "token": "<from --init>",
  "site_url": "https://<account>.<zone>.web.core.windows.net",
  "sink": { "type": "azure-blob", "container_url": "https://<account>.blob.core.windows.net/$web", "sas": "<SAS query string>" }
}
```

Other sinks:

- `{"type": "s3", "bucket": "...", "region": "...", "prefix": ""}`. Credentials come from `AWS_ACCESS_KEY_ID`,
  `AWS_SECRET_ACCESS_KEY` and `AWS_SESSION_TOKEN`, or from `access_key_id`/`secret_access_key` in the settings.
  SigV4 is signed with the standard library. Profiles and SSO aren't read in v1; use the `command` sink with
  `aws s3 cp` for those.
- `{"type": "command", "argv": ["az", "storage", "blob", "upload", "--file", "{file}", "--name", "{key}", ...]}` runs
  once per file. The placeholders are `{file}`, `{key}`, `{content_type}` and `{cache_control}`. There is no shell, a
  30 s timeout, and a non-zero exit counts as a failed upload.
- `{"type": "folder", "path": "..."}` writes a temp file and then renames it, so a static server reading the folder
  never serves half a file.

`/factory run` step 0 starts it after the dashboard, in the background, the same way: if it can't start, say so in one
line and carry on, because the factory doesn't need it.

## 6. Security

- **What is public to anyone holding the URL:** issue titles, issue and PR numbers and links, repo names, stages,
  rounds, verdicts, escalation cause kind, deliverable counts, cost, start and end times. Nothing else.
- **The URL is the secret.** The publisher prints it masked (`https://<account>…/••••••/floor.html`).
  `publish --url` prints it whole and warns that it shouldn't be run through an agent. The SAS and the S3 keys are
  never printed, logged or put in an error message (errors name the sink and the HTTP status only).
- **The SAS is scoped:** container `$web` only, with Create and Write (plus Delete if you want `--rotate` to clean up),
  issued from a stored access policy so it can be revoked without rotating the account keys, and expiring in at most a
  year. `--check` warns when the SAS expires within 30 days.
- **The `$web` container stays at public access level "Private"**, so the blob endpoint can't list it. Only the
  static-website endpoint serves it, and that has no listing.
- **Agents can't read the settings.** INSTALL adds `Read(~/.opal/**)` (and the Windows form) to `deny` in
  `.claude/settings.json`.
- **The redaction allowlist is security-critical code.** Once this ships, recommend adding the publisher's allowlist
  module to the install's `protected_paths`, so a factory job can't widen it without a human.
- **Leak recovery:** `publish --rotate`, then update the bookmarks on your devices.
- `DESIGN.md` gets a guardrail entry: what leaves the machine, where it goes, and that it's off unless configured. It
  also updates "Two pages to look at it", which today says the pages never touch the network.

## 7. The remote floor

- **The source is picked once, at load.** `?source=snapshot|files` wins. Otherwise the page tries `snapshot.json`
  next to itself: if it's there, it's snapshot mode; if it isn't, it reads the files as today. Locally that costs one
  404 at load.
- **`SnapshotSource`** (new file `factory/floor/snapshot.js`, listed in INSTALL) implements the `text(url)` and
  `list(url)` interface `data.js` already uses, answered from the latest snapshot:
  - `jobs/` lists the job ids;
  - `jobs/<id>/job.json` and `config.json` come back as JSON text;
  - round, `build.md` and `decision.md` reads return the published first line;
  - `intake.md` returns the published header lines;
  - `deliverables/` lists placeholder names, as many as the count;
  - anything unpublished is a 404.

  One fetch per poll, not one per file.
- **The cause comes from the snapshot.** `data.js` takes `cause` from the snapshot when it's there, instead of reading
  `decision.md` and `build.md`. This is the one change to its logic.
- **Staleness is measured by the server's clock:** the response's `Date` minus `Last-Modified`, falling back to
  `published_at` against the device clock when those headers are missing. More than 90 s, or `"stopped": true`, puts the
  floor in power out, with the last good world still drawn and the lantern saying which (D9). It recovers on its own.
- **Unknown `format`:** power out, with "This page is older than the factory's snapshot; reload".
- **Transitions:** on each poll the floor replays transitions with `seq` above the last one it saw, in order, before it
  diffs. After a gap (`seq` jumped, or the publisher restarted) it falls back to diffing.
- **Board link:** shown only when `pages` includes `board`.
- **Unchanged:** kiosk, sound, camera and quality settings. The demo and `?debug=1` still work, and the debug panel's
  power cut still cuts the snapshot source.

## 8. The remote board (option, phase 5)

- `dashboard.html` reads through the same source interface instead of calling `fetch` directly and parsing directory
  listings. Local behaviour must not change: the drawer, file reading and summaries all stay.
- In snapshot mode, cards, chips, risk, cost, time, links and Done aging work from the snapshot. The file drawer is not
  offered, and clicking a card says "File contents aren't published".
- The status line says "Remote view · updated 10:42:05" instead of `jobs/ · <time>`.
- Enabled by adding `"board"` to `pages` in the settings.

## 9. Azure setup (goes in INSTALL)

1. Create a StorageV2 account (LRS is plenty). Turn on **Static website**; the index document can be `index.html`
   (it's never uploaded, so the root 404s), and set no error document.
2. Leave `$web` at public access level **Private**.
3. On `$web`, add a stored access policy with Create and Write (and Delete for `--rotate`), expiring in at most a year,
   then generate a container SAS from it.
4. Run `factory/bin/publish --init`, then fill in `site_url`, `container_url` and `sas`.
5. Run `factory/bin/publish --check`, then `factory/bin/publish --url` in your own terminal, and open the URL on the
   device. For a TV, add `?kiosk=1`.

Rough cost: at most a few dollars a month in write operations at a 5 s cadence while the factory runs. Reads and egress
are well inside free allowances for a handful of devices.

## 10. Delivery

Five sub-issues. Phases 1 → 2 → 3 are the minimum to get the floor on the TV, in that order. Phases 4 and 5 can come
any time after 2.

1. **Publisher core and snapshot:** `factory/bin/publish` with the `folder` sink, the snapshot format and allowlist,
   the escalation-cause port with its parity test, transitions, the lock, heartbeat, stop, backoff and `--once`.
2. **Azure Blob sink and access:** the `azure-blob` sink, page upload (order, content types, cache headers,
   `pages_version`), the capability URL, `robots.txt`, `--init/--check/--url/--rotate`, settings outside the repo, the
   deny rule, `/factory run` step 0, and the docs (README, INSTALL, DESIGN).
3. **Remote floor:** `SnapshotSource`, source detection, the `cause` hand-off in `data.js`, staleness and stopped
   power-out, the format check, self-reload, transitions replay and the board link rule.
4. **S3 and command sinks:** SigV4 with the standard library, checked against AWS's published test vectors, plus the
   `command` sink.
5. **Remote board (optional):** §8.

## 11. Acceptance criteria

Publisher and snapshot

- [ ] With no settings file, or `"enabled": false`, `publish` exits 0 with one line, and `/factory run` carries on.
- [ ] A second `publish` for the same factory exits 0 saying one is already running (also under the simulated Windows
      suite).
- [ ] Given fixture jobs whose files contain sentinel strings in the issue body, spec, reviews' bodies, check logs,
      decision text, deliverable names and contents, `worktree` and unknown `job.json` keys, no sentinel appears
      anywhere in anything any sink received.
- [ ] A first line that doesn't match a known verdict shape is published as `null`.
- [ ] The Python and JavaScript escalation-cause functions agree on every fixture (run under `node` when present, as
      `test_floor.py` does).
- [ ] Nothing outside the fixed upload list is ever uploaded, even when the settings ask for it.
- [ ] Unchanged files cause no upload except the heartbeat, at most every 30 s. A change is uploaded within 5 s.
- [ ] A stage change that lasts less than one upload window still appears in `transitions`.
- [ ] A clean stop uploads `"stopped": true`. A sink that fails backs off, never exits, prints each distinct error at
      most once every 10 minutes, and says when it recovers.
- [ ] No output, log line or error message contains the token, the SAS or an AWS secret (checked by sentinel values).
- [ ] Nothing is written under `factory/jobs/`, and nothing listens on a port.

Azure sink and access

- [ ] Against a fake Blob server (standard library): every PUT has `x-ms-blob-type: BlockBlob`, the right content type
      and cache control, and lands under `<token>/`. Pages go assets first, HTML last.
- [ ] `--check` passes against the fake, fails with a plain line on 403 or a bad URL, and warns about a SAS expiring
      within 30 days.
- [ ] `--rotate` publishes under a new token, and deletes the old prefix or says how to.
- [ ] `--init` never overwrites an existing settings file.
- [ ] Both pages carry the `no-referrer` and `noindex` meta tags. `robots.txt` is at the root.
- [ ] INSTALL, README and DESIGN describe setup, what is published and the new guardrail. The `deny` rule is in the
      install steps.

Remote floor

- [ ] With `snapshot.json` next to it, the floor runs entirely from it, with one request per poll. Without it, the
      floor behaves exactly as today (the existing suites still pass).
- [ ] Every scenario in the demo, fed through `SnapshotSource`, gives the same world state as through the file source.
- [ ] `"stopped": true` and a snapshot more than 90 s old each put the floor in power out with their own lantern text.
      A fresh snapshot restores the power.
- [ ] An unknown `format` shows the reload message. A new `pages_version` reloads the page with its URL intact.
- [ ] Transitions replay in order. A `seq` gap falls back to diffing without errors.
- [ ] `test_floor.py`'s existing guarantees hold: no third-party network, no ES modules, no markup built from job
      text.

S3 and command sinks

- [ ] SigV4 matches AWS's published test vectors, and a fake S3 server accepts the signed PUTs.
- [ ] The `command` sink runs argv without a shell, fills the placeholders, times out at 30 s and treats a non-zero exit
      as a failure.

Remote board (option)

- [ ] Locally, the board is unchanged (`test_dashboard.py` and the drawer still work).
- [ ] In snapshot mode, cards and chips match the local board for the same jobs, there's no drawer, and the status
      line says "Remote view".

## 12. Related

- #61 Opal Works epic (the floor itself) · #66 `events.jsonl` (D7 switches to it when it lands)
- `factory/floor/data.js`: the `source` seam this builds on · `factory/bin/dashboard`: the localhost-only server this
  leaves alone
