# Spec: Linear as a tracker (issue #142)

Issue: [#142 Add Linear (linear.app) as a ticket queue source system](https://github.com/sgvirtzman-ux/opal/issues/142)
(mirrored from Linear SWE-24). The issue has no body; this spec defines the scope.

## 1. Scope

### Goal

`config.json` `"tracker": {"type": "linear", ...}` makes the factory run its
whole loop off a Linear team's issues, the way `"type": "jira"` does today:
queue, intake comments and replies, labels, status moves on accept, merge and
reject, reopen detection, filing new issues, and `check-tracker`. Code still
lives on the configured code host (`github` or `git`); only the tracker changes.

### In scope (v1)

1. A `Linear` adapter class in `factory/lib/tracker.py` that implements every
   method `GitHub` and `Jira` implement, and returns issues in the shared shape
   from the module docstring.
2. `trackers.load()` accepts `type: "linear"`.
3. Removal of the GitHub-or-Jira assumptions in `factory/bin/job` (source name,
   reopened-status hint).
4. A fake Linear GraphQL server and a test suite that mirrors `test_jira.py`,
   plus Linear sections in `test_queue.py` and `test_reopen.py`.
5. Docs: README, INSTALL (choose, config, credentials, labels, verify, update),
   DESIGN, the factory skill, and the intake and spec-writer agent descriptions.

### Out of scope (v1). Each could be a follow-up ticket.

| Item | Why it's deferred |
|---|---|
| Sub-issue mode (Jira's `tracker.subtasks` equivalent) | Linear has sub-issues, but the Jira sub-task code paths are about 150 lines of special cases. Ship the plain flow first. `parent` is always `None` in v1. |
| File attachments (`attaches = True`) | Linear needs a three-step upload (`fileUpload` mutation, then a PUT to signed storage, then a markdown link in a comment). v1 inlines files in the comment, as GitHub does. |
| OAuth app actor (`actor=app`) | A personal API key covers the factory's single-operator model. OAuth would allow `createAsUser` and app-attributed comments, but needs an app registration and a token refresh flow. |
| Webhooks instead of polling | The factory polls today on every tracker. Polling stays within rate limits (see §5). |
| Projects, cycles, estimates, assignees | The factory doesn't use the equivalents on Jira either. |
| Linear's own GitHub integration | The factory neither drives nor disables it. It is documented as a known interaction (§4.6). |

### Risk and surfaces

- **Risk: medium.** It is a new adapter behind an existing interface, but it
  touches the trust boundary: who counts as the author, and which comments are
  the factory's own.
- **Surfaces:** `security` (API key handling, comment trust), `code`. There is
  no UI or db work. The dashboard already renders `issue_ref` and `issue_url`
  as generic values.

## 2. Linear facts this design relies on

These were checked against Linear's API docs and the published SDK schema
(`packages/sdk/src/schema.graphql` in `linear/linear`):

- One GraphQL endpoint: `https://api.linear.app/graphql`. The response can be
  HTTP 200 with a top-level `errors` array, so the adapter must check `errors`
  on every response.
- Auth with a personal API key: `Authorization: <key>`, with **no** `Bearer`
  prefix. OAuth tokens use `Bearer`.
- `issue(id:)` accepts the identifier (`ENG-123`) directly. So does
  `issueUpdate(id:)`. No UUID lookup is needed for reads or updates.
- Workflow states belong to a team. They have a `name` and a `type`, which is
  one of `triage`, `backlog`, `unstarted`, `started`, `completed` or
  `canceled`. **Any state can move to any other state:** there is no
  transition graph, so Jira's `ready_path` and `transition_to` search don't
  apply.
- Labels are entities with ids, scoped to a team or to the workspace. The
  mutations are `issueAddLabel(id, labelId)`, `issueRemoveLabel(id, labelId)`
  and `issueLabelCreate`.
- Comments: `commentCreate(input: {issueId, body})`. The body is Markdown, both
  ways, so **Jira's ADF conversion is not needed**. `CommentCreateInput` has no
  metadata or property field, so Linear has no hidden comment marker
  (see §4.3).
- `IssueHistory` has `createdAt`, `actor`, `fromState` and `toState`. Reopen
  detection reads it.
- Relations: `issueRelationCreate(input: {issueId, relatedIssueId, type: related})`.
- Rate limits: 2,500 requests per hour per user, shared by all of that user's
  keys. There is also a complexity budget of 3,000,000 points per hour, with at
  most 10,000 points per query. A limited request gets HTTP 429 with
  `extensions.code = RATELIMITED` and a `Retry-After` header.

## 3. Configuration

```json
"tracker": {
  "type": "linear",
  "team": "ENG",
  "ready_status": "Todo",
  "start_status": "In Progress",
  "merged_status": "In Review",
  "reopened_status": null,
  "trusted_commenters": []
}
```

| Key | Required | Default | Meaning |
|---|---|---|---|
| `team` | yes | none | Team **key** (the `ENG` in `ENG-12`). Issues the factory files go to this team. |
| `merged_status` | yes | none | Workflow state name to move to when the work merges. |
| `ready_status` | no | none | If set, the queue is `factory`-labeled issues in this state, `start_status` or `reopened_status`. If unset, the queue is labeled issues whose state type isn't `triage`, `completed` or `canceled` and whose state isn't `merged_status`. |
| `start_status` | no | none | State to move to when intake accepts. |
| `reopened_status` | no | none | The state QA moves a failed ticket to. Required for reopen detection; see §4.4. |
| `api_url` | no | `https://api.linear.app/graphql` | Not documented for users. It exists so the tests can point at the fake server. |
| `trusted_commenters` | no | `[]` | Existing generic key. On Linear the values are user ids, display names or emails (see §4.3). |

Not supported, and rejected by `check-tracker` if present: `ready_path`,
`subtasks`, `issue_type`, `link_type`. Each rejection gets a one-line reason.

**Credentials:** the `LINEAR_API_KEY` environment variable. It goes in
`.claude/settings.local.json`, as Jira's variables do, and never in
`config.json`.

## 4. Implementation

### 4.1 `factory/lib/tracker.py`: `class Linear`

```python
class Linear:
    kind = "linear"
    name = "Linear"     # display name; see 4.2
    attaches = False    # v1: deliverable files go inline in the comment
    subtasks = None     # v1: no sub-issue mode; keeps subtasks_on() false
```

**HTTP: `_gql(op_name, query, variables)`**
- POSTs `{"operationName", "query", "variables"}` to `api_url` with
  `Authorization: $LINEAR_API_KEY`. It uses `urllib` from the standard library,
  as Jira does, so there is still nothing to install.
- Every query is a **named operation** (for example `query FactoryIssue`). The
  fake server dispatches on `operationName`, so it never has to parse GraphQL.
- Raises `TrackerError` on HTTP errors, on a non-empty `errors` array, and on
  `success: false` from a mutation. The error names the operation and the first
  error message, and is truncated to 500 characters, as in Jira.
- On a 429 or `RATELIMITED` error, it retries **once** after `Retry-After`
  seconds, capped at 60. If that also fails, it raises `TrackerError` with
  "Linear rate limit".
- Missing key: `TrackerError("set LINEAR_API_KEY in the environment (see INSTALL.md: Linear)")`.

**Lookups, cached for the life of the instance**
- `_team()`: `teams(filter: {key: {eq: team}})` gives the team's id and its
  states (`id`, `name`, `type`). Raises if no team matches.
- `_state_id(name)`: a case-insensitive match against the team's states.
- `_label_id(name, create=False)`: looks the label up by name among the
  team's and the workspace's labels. If it's missing and `create=True`, it
  creates it as a team label (`issueLabelCreate`) and caches it. Only
  `add_label` and `create` pass `create=True`. A label that doesn't exist can't
  be removed, so `remove_labels` skips it.

**Ids**
- `parse_id(text)`: uses the same `KEY` regex as Jira, upper-cases the match,
  and returns `None` otherwise.
- `ref(id)` returns `id`. `sort_key` returns `(team, int(n))`, as in Jira.
- `url(id)` returns the `url` field from the last fetch, or fetches it.
  It never builds the URL from the workspace slug.
- `pr_link(issue)` returns `(f"{id}: ", f"Linear: [{id}]({url})")`. It
  deliberately uses no magic word such as `Fixes ENG-12` (see §4.6).

**Reads**
- `me()`: `viewer { id name displayName email }` gives
  `{"id": id, "name": displayName or name}`.
- `fetch(id)` runs one query, `issue(id:)`, for `identifier title description
  url creator{...} labels{nodes{name}} state{name type} comments(first: 100)`,
  then follows `comments.pageInfo` until it is exhausted. It maps the result to
  the shared shape:
  - `author`: `creator`. If `creator` is null (an integration created the
    issue), use `{"id": None, "name": "unknown"}`.
  - `open`: `state.type not in ("completed", "canceled")`.
  - `parent`: always `None` in v1.
  - `reopened`: `self.reopen(id, state)`.
  - `comments`: `user`, or `botActor.name` when there is no user. `created`
    comes from `createdAt` and `body` from `body`. `factory` is set as in §4.3.
    Comments sort by `createdAt` ascending, because Linear doesn't guarantee
    the order.
- `status(id)` returns `state.name`.
- `list_queue(label)`: `issues(filter: {team: {key: {eq}}, labels: {name:
  {eq: label}}, state: <see §3>}, first: 100)`. It paginates up to 200 issues,
  as Jira does, sorts by `sort_key`, and returns
  `[{"id", "title", "reopened": is_reopened(state)}]`.

**Writes**
- `comment(id, body, factory=True)`: `commentCreate`. When `factory` is true,
  it first checks that `body` starts with a `### Factory` heading; §4.3 relies
  on that. Every factory comment already starts that way. Make it an assertion
  so a regression fails a test.
- `add_label(id, label)` resolves the label (creating it if missing), then
  calls `issueAddLabel`. `remove_labels(id, labels)` calls `issueRemoveLabel`
  for each label that exists.
- `create(title, body, labels)`: `issueCreate` with `teamId`, `title[:255]`,
  the Markdown `description`, and `labelIds`. Returns the `identifier`.
- `relate(id, other)`: `issueRelationCreate` with type `related`. Returns
  `None`, or a warning string on failure, as Jira does.
- `transition_to(id, status)`: if the issue is already in that state, return
  `None`. Otherwise call `issueUpdate(id, {stateId})`. Returns `None` on
  success, or the reason it failed. An unknown state name gives
  `"team ENG has no state named 'X' (it has: ...)"`.
- `make_ready(id)`: `transition_to(ready_status)` if `ready_status` is set,
  else `None`. Linear allows any move, so there's no path walking.
- `on_started` and `on_rejected` have the same semantics as `Jira.on_started`
  and `Jira.on_rejected` without sub-tasks. `on_rejected` puts the issue back
  only if it's still in `start_status`.
- `on_merged(job, how)` matches Jira's non-subtask branch, including its
  reopened-since check.
- `on_files_handoff` returns `None`. `merge_followup(job)` returns
  `f" and moves this issue to {merged_status}"`.
- `notify_escalation(job)` matches Jira: it comments with a pointer to the PR.

**`check(label)`**
- Prints the viewer.
- Raises `TrackerError` if the team doesn't exist, or if a configured status
  isn't one of the team's states. It lists the states that do exist.
- Raises on unsupported keys (§3).
- Prints a description of the queue filter and the number of issues in it.
- Reports which factory labels exist, and which will be created on first use.

**`load()`**
- Adds `if kind == "linear": return Linear(tracker, config["labels"])`.
- Updates the error text to `use github, jira or linear`.
- Updates the module docstring so it names Linear in the `id`, `ref`,
  `reopened` and `attaches` notes.

### 4.2 `factory/bin/job`

- Lines 541 and 1893 have `source = "GitHub" if kind == "github" else "Jira"`.
  Replace both with `tracker().name`, and add `name = "GitHub"` and
  `name = "Jira"` to the two existing adapters. Leave the `"quoted data from
  {source}"` wording in `issue.md` as it is.
- Lines 1582 and 1583: the reopened-status hint checks `kind == "jira"`.
  Change it to `getattr(tracker(), "reopened_status", None)`.
- `REFILE_MAX_CHARS = 30000` stays. It is safe for Linear too.
- In the docstrings and `--help` text (lines 16, 39 and 81), add "or Linear"
  and the example `ENG-12`.
- No other changes. `issue_ref`, `issue_url`, `track()` and `subtasks_on()`
  are already generic, and `subtasks = None` keeps the sub-task paths off.

### 4.3 Which comments are the factory's own (trust boundary)

GitHub marks factory comments with `<!-- factory -->` and Jira uses a comment
property. Linear has neither, and HTML comments in Markdown aren't guaranteed
to survive. **Rule:** a comment is the factory's if `user.id == me().id`
**and** its body, with leading `#` and spaces removed, starts with `Factory`.
This is the same fallback Jira already uses.

The consequence: if the operator's own Linear account runs the factory, the
operator's human replies still count as replies, unless they start with
"Factory". INSTALL recommends a dedicated Linear member for the API key, as it
does for Jira.

Matching for `trusted_commenters` and the author: compare against the user's
`id`, `displayName` and `email`, case-insensitively. The `trusted()` helper in
`bin/job` already compares `id` and `name`. Pass `email` through in the author
dict, and extend `trusted()` to look at it when present. That is a three-line
change.

### 4.4 Reopen

- **With `reopened_status` set** (Jira semantics, the only reopen support in v1):
  the issue is reopened while its state matches. `list_queue`'s cheap flag is
  `is_reopened(state.name)`. `fetch()` reads `at`, `by` and `from` from the
  newest `IssueHistory` entry whose `toState.name` matches. History is
  paginated (`history(first: 50)`, following `pageInfo`).
- **Without it:** `reopened` is always `None`, and reopen detection is off.
  INSTALL says so. This is deliberate. The queue sweep (`factory/bin/job`
  around line 1691) decides from `list_queue`'s cheap `reopened` flag whether
  to fetch. If that flag were always `False`, a reopen would be missed
  silently. If it were always `True`, every issue the factory never worked on
  would read as "reopened, never worked on" and be refiled. GitHub-style
  detection (a move out of `completed`) would need state history inside the
  queue query. That is a possible follow-up, not v1.

### 4.5 Labels

Linear labels must exist before they can be applied. The adapter creates
missing factory labels as team labels the first time they're used, so INSTALL's
**Labels** step for Linear is "nothing to do". Colons, as in
`factory:needs-info`, need checking against a real workspace (see §7, Q4).
Linear label *groups* show as `Group/Label` in its UI, but a colon in a plain
label name should be fine.

### 4.6 Linear's GitHub integration

If the team has Linear's GitHub integration on, Linear links any PR whose
branch or title contains `ENG-12`. The factory's PR titles do, through
`pr_link`. Linear may then apply its own "on PR merge" state automation, which
races with `on_merged`. The factory moves the issue only when it isn't already
in the target state, so the two agree if `merged_status` equals the state
Linear's automation targets. INSTALL must say: either set `merged_status` to
match, or turn off the team's merge automation. `check-tracker` can't detect
the integration, so this is documented only.

## 5. Rate-limit budget

A `/factory run` sweep costs one queue query, plus one fetch per in-flight
job, plus one history query per reopened candidate. At `concurrency: 3` with
10 queued issues, that's about 15 requests. Each job's lifecycle costs about
30 to 60 requests. That is well under 2,500 per hour. Keep queries under
10,000 complexity points by fetching at most 100 comments per page and leaving
out connections the adapter doesn't need.

## 6. Acceptance criteria

The tests run against `tests/fake_linear.py`, through the real `factory/bin/job`.

**Fake server.** It's a `ThreadingHTTPServer` with the same structure as
`fake_jira.py`. It dispatches on `operationName`, and rejects unknown operation
names with a GraphQL error so a typo fails loudly. It checks that the
`Authorization` header equals the test key, with no `Bearer`. It keeps `STATE`
with issues, states, labels, comments, history and relations, and has a
`move()` helper that writes history the way Linear records it.

**`tests/test_linear.py`.** Each item below is a `check(...)`:

1. `check-tracker` prints the viewer and each configured state, and fails with
   a clear message for an unknown team, an unknown state, and `subtasks` or
   `ready_path` set.
2. The queue lists a labeled issue in `ready_status` as `new`. It skips one in
   a `completed` state, one in `triage`, and one in `merged_status`.
3. `create eng-1` accepts the lower-case id and writes a job whose
   `issue_ref` is `ENG-1` and whose PR prefix is `ENG-1: `.
4. `issue.md` carries the Markdown description as written, says "Linear", and
   names the creator. A comment from someone who isn't trusted is left out.
5. NEEDS-INFO posts a comment that starts with `### Factory` and adds
   `factory:needs-info`, which the adapter creates if it doesn't exist.
6. A reply from the creator resumes the job. A comment from someone who isn't
   trusted doesn't. The operator's own reply, which doesn't start with
   "Factory", does.
7. ACCEPT moves the issue from `ready_status` to `start_status`. Merge moves it
   to `merged_status` and comments with the PR link. A merge whose state is
   unknown returns a warning and records it on the issue, but the merge stands.
8. Rejecting a started job puts it back in `ready_status` and removes the
   labels. If a person has moved the issue since, it stays where they put it.
9. `new-issue` files the issue in the team with the `factory` label and prints
   its identifier. A refile is related to the original with type `related`.
10. Files deliverables go inline in the comment (`attaches` is false).
11. Errors: a missing `LINEAR_API_KEY` gives a clear `TrackerError`. A GraphQL
    `errors` array returned with HTTP 200 raises an error that names the
    operation. A single 429 followed by a success completes the call.
12. `spec_hold` works as on Jira: it parks the job with a label and comment,
    and `approve-spec` removes the label.

**Shared suites**

13. `test_queue.py` gets a "Linear, git mode" section that mirrors the Jira
    one, including `--startable` agreeing with the plain queue.
14. `test_reopen.py` gets a Linear section with `reopened_status` set. A
    reopen after a merge must produce a new linked job. A reopened issue the
    factory never worked on must produce a refiled issue. With
    `reopened_status` unset, an issue moved from Done back to Todo must stay
    plain `new` work and must not be refiled.
15. `run_all.py` lists `test_linear.py`. All suites pass, including the
    Windows encoding checks.

**Docs**

16. INSTALL step 0 offers Linear. The step that covers the config key shows
    the `tracker` block. A "Linear credentials" section explains how to create
    a personal API key, recommends a dedicated member, and gives the
    `settings.local.json` example and the gitignore check. The Labels step
    says there's nothing to do. Verify runs `check-tracker`. **Updating an
    install** says the new keys are opt-in.
17. README, DESIGN ("The tracker is pluggable"), the `SKILL.md` description
    and tracker lines, and the intake and spec-writer descriptions say
    "GitHub, Jira or Linear".
18. The INSTALL note on Linear's GitHub integration (§4.6) is present.

## 7. Open questions

These are the questions put to the operator. Their answers can change this
spec before build.

1. Is the comment-ownership rule in §4.3 acceptable (factory comments are the
   viewer's comments that start with "Factory"), given that Linear has no
   hidden marker?
2. Should v1 leave out sub-issue mode and file attachments?
3. Should reopen detection require `reopened_status` in v1, with no detection
   when it is unset (§4.4)?
4. Should the adapter create missing labels itself (§4.5), instead of
   requiring the operator to create them?
5. Should authentication use a personal API key (`LINEAR_API_KEY`), with OAuth
   deferred?

Linear SWE-24 couldn't be read for extra context, because the Linear connector
isn't authorized in this session.
