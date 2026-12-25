# Phase 2 implementation and review

Implemented in the `timekeeping` worktree following the accepted Phase 1 UI review.
Imports and a report-input shell are available in the isolated review instance on
port 8020. The main development checkout, its running database and the separately
owned roles/permissions work are unchanged.

## Delivered

- Imports navigation with Upload logs and Import formats tabs; Settings remains last.
  Shared breadcrumbs, detail headers, top-right Save/Discard, tables, buttons,
  confirmation modal and empty states follow existing conventions.
- One editable format with source key, delimiter, encoding, quoting, header rows,
  one-based columns, combined/split date/time patterns, timezone, optional explicit
  directions and optional stable per-swipe device event ID. No format versions.
  Includes GLog five-column TSV and split date/time CSV presets.
- Test parsing uses unsaved form settings and extracts Row/Source/Employee identifier/
  Local timestamp/Event. It never matches Users, creates evidence or calculates
  attendance. Used formats can be deleted; batch snapshots survive.
- Native file upload and inclusive originating work-date filters. Parsing retains
  exact raw records, including headers, blank/invalid/outside-range rows and physical
  line numbers for quoted multiline records. Identifiers retain leading zeros.
  Missing direction remains null and displays as Punch.
- Import preview uses the shared accordion with independent selection checkboxes,
  fixed Report width, concise outcomes and row-level validation. Existing reports
  default checked when new valid punches exist; New defaults clear. Its compact
  required dates appear below the punch table. Browser and server reject missing,
  reversed, non-covering or overlapping new ranges. Selection/dates survive refresh.
- Counts and Import share the footer. Unresolved rows need explicit skip
  acknowledgment before import; their evidence is retained without report credit.
  Import stays on this page and shows persisted results with report links.
- Original files are retained as bounded binary database values with SHA-256,
  complete parser snapshots, normalized rows and actor/filter provenance. Canonical
  Punch evidence remains separate from revision membership. Application-level guards
  reject edits to committed evidence, snapshots and published inputs.
- Source-aware exact identity matching and dated assignment/schedule allocation,
  including next-day OUTs for overnight work dates. Existing report schedule
  snapshots win over later live edits. Ambiguous/out-of-window allocations remain
  unresolved; import does not invent a work date or direction.
- Report/revision/day/schedule/input foundation: selected drafts keep vN; selected
  published reports automatically get Draft vN+1, copying captured schedules and
  inputs; an active draft is reused. Unchecked reports stay unchanged. New ranges
  capture participating employee dates, including dates with no punches.
- Commit locks, stale-preview fingerprints, evidence uniqueness and idempotent batch
  tokens guard concurrent imports, overlapping new ranges and duplicate credit.
  Future report lifecycle mutations must share the import/range lock and increment
  revision tokens. There is no attendance-report Archive.

## Repeat exports and repeated physical swipes

A normalized **complete export** fingerprint plus occurrence number recognizes
repeat evidence while preserving repeated physical swipes, including identical
same-minute timestamps. Original timestamps remain the matching basis even when
an effective report input is later corrected or excluded. A configured unique
per-swipe event ID can establish identity across different exports.

When only a portion of a different export overlaps existing timestamp-only evidence,
physical-event identity cannot be established reliably. Preview flags it as an
unresolved possible repeat; it never silently merges or creates additional credit.
Operators can skip these rows with acknowledgment and retain their evidence.
Full resolution/correction tools belong to later review work. Do not map the GLog
export row sequence or machine number as a globally unique per-swipe event ID.
Same-minute new swipes are all retained and carry review flags for the later engine.

## Bounds and review data

Imports accept delimited TXT/CSV/TSV, with a 10 MB/50,000-record limit and at most
367 selected work dates per batch/report creation. These are initial synchronous
processing bounds, not a retention policy. Files and row evidence have no automatic
expiry. Database backup/retention planning must account for these preserved blobs.

The review app includes a synthetic preview covering a draft, a synthetic published
foundation fixture and uncovered dates, with two sample employees and repeated
swipes. It does not import the supplied biometric file or claim calculated results
for those fixtures. Actual publication is intentionally unavailable until Phase 5.

## Validation and remaining scope

The implementation tests cover two parser layouts, GLog structure, UTC conversion,
DST ambiguity, physical multiline row preservation, invalid input, undirected events,
repeat imports, separate repeated swipes, custom ranges, mixed/unchecked report
impacts, draft reuse, snapshots, stale previews, used-format deletion, CSRF and
server-side access. PostgreSQL transaction tests exercise simultaneous repeat
imports and competing overlapping new ranges. See the implementation-phase status
for the latest verification totals (198 Django tests, including 42 timekeeping
checks, plus all nine JavaScript suites).

Browser review checks the mixed preview, required/overlapping range errors, automatic
New expansion and refresh retention. The new report UI is an input shell only;
calculation results, interval timelines and inline corrections remain Phases 3–4.
Publish/reopen/discard/delete/printing remain Phase 5. Payroll and leave request
management remain future plans outside this release. Operation permissions still
use active superusers. Develop’s access-control integration is merged, but adding
timekeeping areas to its permission matrix remains a separate policy decision.
