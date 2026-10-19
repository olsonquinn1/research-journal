# Research journal

A small, private, portable journal for later querying and visualization. Canonical data is JSON; Markdown and SQLite are derived. No server, deployment, network client, scheduler, scraper, conversation downloader, or HomeLab changes are included. The raw conversation archive is a separate project; conversation downloading remains operator-only.

## Layout and local use

Requires Python 3.11+ with the system IANA timezone database (`America/New_York`), no third-party Python packages.

- `entries/YYYY-MM-DD.json`: exactly one canonical record per New York local date.
- `entries/YYYY-MM-DD.md`: short generated summary beside each record.
- `schema/journal.schema.json`: JSON Schema Draft 2020-12.
- `journal.py`: validation, deterministic summaries, optional disposable index.
- `examples/2000-01-15.json` and `.md`: explicitly synthetic fixture, never user history.
- `tests/test_journal.py`: focused offline tests.

The provisional October 14, 2026 entry was supplied and reviewed by the operator; it is not an independently acquired chat inventory. The synthetic example remains separate. An empty validation result means zero records checked, not that chats were discovered or covered.

```sh
python journal.py validate
python journal.py summarize
python journal.py index                       # .cache/journal.sqlite
python journal.py validate --allow-synthetic examples/2000-01-15.json
python journal.py summarize --allow-synthetic examples/2000-01-15.json
python -m unittest discover -s tests -v
```

Commands default to `entries/*.json`. Explicit paths are also accepted. Synthetic records require deliberate `--allow-synthetic`; never put them in `entries/`. `summarize` replaces derived Markdown next to supplied JSON only. `index --output PATH.sqlite` replaces that disposable output atomically after validating inputs, removing stale rows. Use only a dedicated index output path. SQLite and sidecars are ignored; delete and rebuild whenever needed. Do not treat the index as canonical or commit it.

## Recording rules

Only use operator-supplied evidence. Do not acquire a corpus automatically. Capture concise summaries, not raw conversations, internal assistant notes, credentials, financial or health details, or unrelated private information. Schema validation cannot determine truth, privacy, or whether a source actually grants authority; an operator must review these before committing.

Use the date of each activity in `America/New_York`, including daylight saving time. An explicit-offset `occurred_at` assigns each item to that day; `last_updated` may be later when evidence arrives. When the operator supplies a day but no exact event time, use `occurred_at: null` with an explicit `timestamp_limitation`; never fabricate a timestamp. One day's record has stable ID `journal:YYYY-MM-DD`. Choose persistent opaque IDs for claims and sources (for example `claim:<uuid>` and `source:<uuid>`), not array positions. Reuse an ID for the same entity across days; never repurpose an ID. Project tags are stable lowercase slugs.

Each source records its exact supplied chat title, chat ID, message ID and HTTPS link. Never reconstruct or guess a missing locator: set it to `null` and explain the gap in `locator_limitation`. Synthetic locators in the fixture are deliberately non-resolving and are not source evidence. Source references must resolve within the record; `related_ids` may point to stable entities on other days, including not-yet-imported records. Consumers must tolerate unresolved related edges.

Every activity, decision, outcome and open thread has independent fields:

- `evidence_class`: `user_statement`, `operator_reported_outcome`, or `independently_verified`. An operator report is not independent verification; the latter needs a concrete method/result in `verification_note` and source evidence.
- `stage`: `proposal`, `execution`, `deployment`, or `observation`. A proposal does not establish execution, and execution does not establish deployment. Record these as separate claims when evidence supports each.
- `authority`: status, precise scope and source references. A proposal, a reported result, or presence in this journal does not grant authority. Requested, explicitly authorized and denied statuses require cited evidence; use `unknown` when authority is unestablished.

Empty arrays mean nothing recorded from supplied evidence, not that nothing occurred. `work_style` is always labeled `interpretation`, is concise and evidence-linked, and must not be presented as a verified personal trait. Conflicting evidence should remain visible in separate linked claims and limitations, rather than silently collapsed.

`provisional` means review or evidence is pending. `complete` means reviewed for the **declared supplied scope only**, never exhaustive chat coverage. Every record includes a discovery method, a concrete coverage scope, limitations, and `complete_chat_coverage_claimed: false`. Record unavailable chats, missing locators, failed discovery or other material gaps explicitly. Do not infer completed work from intent.

## Observable information-access notes

Use existing `coverage.limitations` strings for a compact **Access v1** block. No schema, validator or index migration is required; summaries already render these notes. The block is a readable convention, not a new required field or a general telemetry system. Older entries remain valid.

For each reviewed retrieval date, append these seven labeled lines, keeping each concise:

- `Access v1 / dates:` activity date/timezone and retrieval date/timezone; distinguish later retrieval from the day's user activity.
- `Access v1 / difficulty:` qualitative assessment, unless counts or elapsed time were actually measured; state measurement gaps and never invent a score.
- `Access v1 / accessible:` categories actually read or supplied, including provenance and source-specific availability.
- `Access v1 / friction:` observed discovery/reconciliation gaps and exact short retrieval errors; no speculative root cause.
- `Access v1 / impact:` effect on coverage/confidence and claims left unverified.
- `Access v1 / fallback:` permitted fallback actually used, without implying that summaries replace independent verification.
- `Access v1 / proposal:` practical streamlining suggestion explicitly labeled as proposed, with no implied implementation or expanded authority.

Record observable facts only: no raw transcripts, hidden reasoning, internal assistant notes, secrets or unrelated private details. Link supplied authority/evidence through existing `sources` where available; explicitly mark missing locators. Preserve earlier notes when adding a later retrieval date, increment the entry revision and regenerate Markdown. Keep the day provisional when coverage remains partial.

A useful proposed handoff is a small per-project record containing exact chat title/link/message ID, event timestamp/timezone, commit or local-only status, test evidence and verifier, deployment state, and open next action. This is an optional proposal, not permission to export conversations, build integrations, run tests or change access. These notes describe information access; they do not themselves grant operational authority.

## Revisions and later indexing

For corrections, preserve record/entity IDs, increment `revision`, update `last_updated`, and append a contiguous revision entry with timestamp, concise change description and affected IDs. Do not rewrite earlier revision descriptions. `changed_ids` may include retired IDs; Git snapshots retain their previous values. Commit the JSON and regenerated Markdown together. Git provides full prior snapshots; the embedded revision list provides portable change metadata, not a duplicate conversation archive. The validator checks revision continuity and timestamp order, but cannot enforce historical immutability without comparison to prior commits.

SQLite contains `days` (including full canonical JSON), `claims`, `sources`, `edges` (evidence/authority/related), and `tags`. Claim/source keys include the day because entities may recur across days. All details including revision history and coverage remain in `days.record_json`. A future HomeLab reader can consume JSON directly or rebuild SQLite without changing this format. No integration is installed here.

The standard-library validator implements only the JSON Schema keywords used by the bundled schema, plus semantic checks (local dates, IDs, references, authority evidence and revisions). It is not a general JSON Schema engine. If extending the schema with new keywords, extend the validator and tests too. The schema forbids unknown fields to catch accidental drift; it cannot prevent sensitive text inside otherwise valid fields.

## Maintenance boundaries

This scaffold does not schedule daily runs. The approved ongoing silent daily journal workflow may maintain entries from supplied evidence, review changes, validate, regenerate summaries, and commit quietly to the approved private repository. No notification, deployment, permission expansion, or token creation is needed or included. Repository visibility must be verified as private before any publication; use only existing authorized access and never publish a fallback copy elsewhere.

