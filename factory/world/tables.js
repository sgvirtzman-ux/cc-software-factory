/* Opal Works: the plain tables every layer reads.

   The block between the two markers is strict JSON, so tests/test_world.py can
   parse it and hold it against factory/bin/job, factory/config.json and the
   board (factory/dashboard.html). Keep it JSON: double quotes, no comments, no
   trailing commas.

   Layout is in map units: u runs across the screen in tile widths, v down it in
   tile heights. state.js turns them into isometric tile coordinates. */
(function (OW) {
  OW.tables = /* tables:begin */ {
    "stages": [
      { "stage": "intake", "column": "Intake", "district": "receiving", "live": true, "area": [0.06, 0.08, 0.88, 0.48] },
      { "stage": "needs-info", "column": "Intake", "district": "receiving", "area": [0.06, 0.68, 0.88, 0.26] },
      { "stage": "spec", "column": "Spec", "district": "blueprint", "live": true, "area": [0.08, 0.1, 0.84, 0.8] },
      { "stage": "build", "column": "Build", "district": "forge", "live": true, "bays": true, "area": [0.06, 0.1, 0.88, 0.8] },
      { "stage": "gate", "column": "Build", "district": "gate", "live": true, "area": [0.08, 0.1, 0.84, 0.8] },
      { "stage": "review", "column": "Review", "district": "lens", "live": true, "bays": true, "area": [0.06, 0.1, 0.88, 0.8] },
      { "stage": "approve", "column": "Approve", "district": "tower", "live": true, "area": [0.08, 0.1, 0.84, 0.8] },
      { "stage": "merging", "column": "Approve", "district": "mainline", "live": true, "area": [0.08, 0.1, 0.84, 0.8] },
      { "stage": "needs-human", "column": "Needs human", "district": "alarm", "area": [0.08, 0.1, 0.84, 0.8] },
      { "stage": "handoff", "column": "Needs human", "district": "handoff", "area": [0.1, 0.1, 0.8, 0.8] },
      { "stage": "merged", "column": "Done", "district": "done", "done": true, "area": [0.05, 0.08, 0.6, 0.84] },
      { "stage": "delivered", "column": "Done", "district": "done", "done": true, "area": [0.7, 0.08, 0.25, 0.84] },
      { "stage": "rejected", "column": "Done", "district": "scrap", "done": true, "area": [0.1, 0.1, 0.8, 0.8] }
    ],
    "unknown": { "district": "unknown", "area": [0.1, 0.1, 0.8, 0.8] },

    "transitions": {
      "intake": ["needs-info", "rejected", "spec"],
      "needs-info": ["intake", "rejected"],
      "spec": ["build"],
      "build": ["gate", "needs-human"],
      "gate": ["review", "build", "needs-human"],
      "review": ["approve", "build", "needs-human"],
      "approve": ["merging", "needs-human"],
      "merging": ["needs-human", "handoff"],
      "needs-human": ["build", "rejected"],
      "handoff": ["build", "rejected", "delivered"]
    },
    "terminal": ["merged", "rejected", "delivered"],

    "reviewers": [
      { "name": "code", "short": "code" },
      { "name": "ux", "short": "ux" },
      { "name": "ui", "short": "ui" },
      { "name": "security", "short": "sec" },
      { "name": "silent-failures", "short": "shh" },
      { "name": "db", "short": "db" }
    ],

    "repoColors": ["#6c9eff", "#ff79c6", "#f1fa8c", "#2dd4bf", "#a3e635", "#a78bfa", "#7dd3fc", "#fda4af"],

    "districts": [
      { "id": "receiving", "name": "Receiving Dock", "hue": "cyan", "at": [-13, 8.2], "size": [8, 6] },
      { "id": "blueprint", "name": "Blueprint Terrace", "hue": "blue", "at": [-4.5, 6.5], "size": [6, 6] },
      { "id": "forge", "name": "Forge Floor", "hue": "purple", "at": [5.5, 8], "size": [12, 8] },
      { "id": "gate", "name": "Gate Arch", "hue": "blue", "at": [14, 12.5], "size": [4, 3] },
      { "id": "lens", "name": "Lens Ring", "hue": "blue", "at": [12, 20.5], "size": [9, 7] },
      { "id": "tower", "name": "Control Tower", "hue": "purple", "at": [12.5, 31], "size": [6, 5] },
      { "id": "mainline", "name": "Main Line", "hue": "blue", "at": [4.5, 32], "size": [7, 4] },
      { "id": "done", "name": "Done Shelf", "hue": "purple", "at": [-4.5, 30.5], "size": [8, 5] },
      { "id": "handoff", "name": "Hand-off Pad", "hue": "amber", "at": [-13, 29], "size": [5, 5] },
      { "id": "alarm", "name": "Alarm Bay", "hue": "magenta", "at": [-5.5, 19.5], "size": [9, 6], "litOnly": true },
      { "id": "scrap", "name": "Scrap Chute", "hue": "faint", "at": [-14.5, 18], "size": [4, 4] },
      { "id": "unknown", "name": "Unknown stage", "hue": "magenta", "at": [4.2, 21.5], "size": [4, 3], "litOnly": true, "onlyWhenUsed": true }
    ],
    "harbor": { "name": "Harbor", "at": [1.2, 36.4], "size": [9, 3] },
    "island": { "at": [-1, 20.2], "radius": [18.4, 18.6], "power": 2.6, "depth": 1.6 },

    "joints": {
      "tube": [-18.7, 10.2, 0],
      "hub": [0.5, 15.5, 0],
      "dock": [-4.5, 35, 0],
      "rail-1": [8.6, 17.4, 2.4],
      "rail-2": [5, 14.4, 3],
      "rail-3": [4.6, 11.4, 2.4]
    },
    "edges": [
      ["tube", "intake", "belt"],
      ["intake", "spec", "belt"],
      ["spec", "build", "belt"],
      ["build", "gate", "belt"],
      ["gate", "review", "belt"],
      ["review", "approve", "belt"],
      ["approve", "merging", "belt"],
      ["merging", "dock", "belt"],
      ["dock", "merged", "belt"],
      ["dock", "delivered", "belt"],
      ["dock", "handoff", "belt"],
      ["intake", "needs-info", "belt"],
      ["hub", "needs-human", "rescue"],
      ["hub", "build", "rescue"],
      ["hub", "review", "rescue"],
      ["hub", "merging", "rescue"],
      ["intake", "rejected", "chute"],
      ["needs-info", "rejected", "chute"],
      ["needs-human", "rejected", "chute"],
      ["handoff", "rejected", "chute"],
      ["review", "rail-1", "rail"],
      ["rail-1", "rail-2", "rail"],
      ["rail-2", "rail-3", "rail"],
      ["rail-3", "build", "rail"]
    ],
    "routes": {
      "review>build": ["review", "rail-1", "rail-2", "rail-3", "build"],
      "gate>needs-human": ["gate", "build", "hub", "needs-human"],
      "approve>needs-human": ["approve", "merging", "hub", "needs-human"]
    },

    "product": { "spacing": 2.3, "compactScale": 0.55 },

    "timing": {
      "pollMs": 2000,
      "maxActive": 2,
      "maxHops": 3,
      "maxAgeMs": 10000,
      "tilesPerSecond": 4.5,
      "minTransitMs": 1500,
      "maxTransitMs": 5000,
      "catchUpSpeed": 2,
      "settleMs": 450,
      "fadeMs": 500,
      "pulseMs": 1600
    },

    "demo": {
      "startSeconds": 240,
      "everySeconds": 30,
      "keepSeconds": 900,
      "config": {
        "concurrency": 3,
        "max_rounds": 3,
        "done_compact_days": 0.002,
        "done_hide_days": 0.006,
        "routing": {
          "low": { "code": "sonnet" },
          "medium": { "code": "sonnet", "silent-failures": "sonnet" }
        },
        "surface_reviewers": { "ui": { "ux": "sonnet", "ui": "sonnet" } },
        "advisory_reviewers": ["silent-failures"]
      },
      "scenarios": [
        {
          "name": "clean",
          "what": "a clean code job, intake to merged, in about 90 seconds",
          "steps": [
            { "stage": "intake", "seconds": 10 },
            { "stage": "spec", "seconds": 12 },
            { "stage": "build", "seconds": 24 },
            { "stage": "gate", "seconds": 6 },
            { "stage": "review", "seconds": 20 },
            { "stage": "approve", "seconds": 8 },
            { "stage": "merging", "seconds": 10 },
            { "stage": "merged", "seconds": 0 }
          ]
        }
      ],
      "variants": [
        { "risk": "low", "surfaces": [] },
        { "risk": "low", "surfaces": ["ui"] },
        { "risk": "medium", "surfaces": [] }
      ],
      "titles": [
        "Demo: add a subtract function",
        "Demo: show a history of results on the page",
        "Demo: round results to two decimals",
        "Demo: add a clear button",
        "Demo: explain a divide-by-zero in plain words",
        "Demo: remember the last result",
        "Demo: add keyboard shortcuts",
        "Demo: make the page readable on a phone",
        "Demo: add a percent key"
      ]
    }
  } /* tables:end */
})(globalThis.OpalWorks = globalThis.OpalWorks || {})
