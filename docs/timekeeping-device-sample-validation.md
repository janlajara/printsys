# Biometric sample validation: 001_GLog.txt

Read-only inspection of the user-provided file at `/home/jan/Downloads/001_GLog.txt`.
This records structural/timestamp validation plus one user-confirmed attendance
reference case. It does not validate every row's attendance or production User
matching/calculation behavior. The original file was not changed or copied into the repository;
no employee names or identifier list are reproduced here.

SHA-256: `9cbc7884fd0a13baed9e2c6fb28d09d58b9ec7ae49918a19f64286cffc2e8ec0`.

## Observed structure

| Item | Observed value |
| --- | --- |
| Size/encoding | 174,401 bytes; ASCII-compatible text; CRLF lines |
| Header/data rows | 1 header; 3,290 data rows |
| Delimiter | Tab; preserve empty header fields and padded Name as raw evidence |
| Data columns | 5 consistently on every data row |
| Header columns | 8 because of repeated/trailing tabs; do not infer data layout from header width |
| Timestamp range | 1 Sep 2025 09:00 through 6 Oct 2025 07:15, interpreted in the agreed Asia/Manila timezone |
| Calendar dates with punches | 30 |
| Distinct employee identifiers | 22; all nine-character numeric strings with leading zeros |
| Machine value | `1` on all rows; not enough to establish a globally unique source namespace |
| Timestamp parse results | All 3,290 valid using the mapping below; no date/time parse failures |
| Ordering | File timestamps are nondecreasing; No runs continuously from 1 to 3290 |
| Event direction | Absent; neither No nor Mchn is an IN/OUT value |
| Timestamp precision | Minutes only; seconds absent, not proof that the device actually recorded at second zero |

## Proposed configurable format mapping

| Setting | Value |
| --- | --- |
| Format name | Biometric GLog — 5-column TSV |
| Header rows to skip | 1 |
| Delimiter | Tab; do not split on generic whitespace |
| Encoding | ASCII-compatible/UTF-8 for this sample |
| Column 1: No | Source sequence number; retain as evidence, not event direction |
| Column 2: Mchn | Machine field; retain alongside the configured stable device/source namespace |
| Column 3: EnNo | Exact employee identifier; preserve all leading zeros; match source + identifier |
| Column 4: Name | Optional source display/evidence; trim field padding for display only; never fuzzy-match/create User from it |
| Column 5: DateTime | Combined local timestamp |
| Timestamp pattern | `YYYY/MM/DD  HH:mm` (two spaces between date and time) |
| Timezone | Asia/Manila, snapshotted with the batch |
| Direction mapping | No event column. Timestamp-only events are confirmed; chronological IN/OUT alternation within the resolved work date is agreed, with review for uncertain sequences and duplicate candidates before pairing. |

The source pattern can be represented exactly. If accepting variable internal
whitespace later, make normalization explicit and preserve the raw field. Header
padding must not shift the five-column data mapping. Test parsing should display
extracted identifiers/timestamps and Event as not provided; it must not perform
User matching or silently infer IN/OUT at this stage.

## Data-quality findings and limits

- There are 335 repeated `(machine, identifier, timestamp)` groups, containing
  347 rows beyond the first occurrence. There are 2,943 distinct combinations.
  The user confirmed these are **separate physical swipes**, made repeatedly to
  confirm registration. They are not 347 rows to discard automatically. Direction
  and seconds are absent, so preserve every row and require conservative review,
  confirmation/selection or reasoned exclusion before using these groups in pairing.
- Among distinct same-employee timestamps within a calendar date, 60 adjacent pairs
  are no more than one minute apart; 153 are no more than five minutes apart.
  The five-minute count includes the one-minute count. These are review candidates,
  not automatic duplicate/exclusion rules or work intervals.
- After grouping by distinct timestamps, 153 employee/calendar-date groups have an
  odd count. This does not prove missing OUT: agreed processing uses originating
  scheduled work dates, and overnight punches can cross calendar dates. Do not
  infer completed intervals or confirmed absences from calendar-date parity.
- Seven raw rows are before 06:00. Night/early timestamps alone do not establish
  overnight work or a valid pair. Effective shifts and dated overrides are needed.
- Full-file attendance still needs confirmed employee mappings, effective schedules
  and checked interpretations/results. One selected day is user-confirmed below;
  no production report or attendance record was imported.
- This sample cannot validate second-bearing input formats; those require a
  separate seconds-bearing device export or an explicitly synthetic test fixture.

## Supplied regular-shift fixture and selected reference day

The user supplied the regular schedule: Monday–Thursday 07:00–18:00, Friday
07:00–16:00, Saturday/Sunday rest. Paid breaks are 09:00–09:15 and 15:00–15:15;
unpaid lunch is 12:00–13:00. Scheduled credit is 10 hours Monday–Thursday and
8 Friday, totaling 48 weekly. The user confirmed OUT/IN punches for both paid
breaks and lunch, normally eight punches for a complete day. Paid-break OUT/IN gaps
retain paid credit; lunch is unpaid. Do not double-count worked paid-break minutes
or invent missing events to reach eight. This does not establish an individual employee's
assignment or actual credited hours.

The user-confirmed reference is Tuesday 16 September 2025, identifier ending
`017`: source file rows 1468, 1483, 1502, 1516, 1542, 1551, 1565, 1570 have times
06:58, 09:00, 09:12, 12:00, 13:00, 15:02, 15:16, 18:00. There are no identical
minute timestamps within this day. The user confirmed the regular-shift assignment
and presented interpretation/results for this specific day; an even count or lack
of repeat timestamps alone is not evidence that other days pair correctly.
Break-punch conventions are confirmed. The user chose an explicit regular-shift
early IN adjustment to 07:00: the candidate 06:58 punch remains unchanged as raw
evidence, with work-credit start 07:00. The agreed rule applies to start-of-shift
IN punches from 05:00 through 07:00 inclusive; it does not apply outside that
window or to break-return punches. Do not treat the adjustment as device evidence.
The candidate 06:58 punch is inside the approved window. Keep actual timestamps
and raw row evidence unchanged.

The user confirmed that the regular shift currently has no grace period:
0 minutes/0 seconds. Preserve exact seconds and apply lateness before automatic
shift adjustments. Late includes late returns from paid breaks and lunch, using
the scheduled break end. The missed time also contributes once to Unaccounted;
do not double-count it. The candidate 15:16 return after a 15:15 paid-break end
therefore contributes 1 minute Late and the same 1 minute Unaccounted, as confirmed
by the user for this reference day.

The regular-shift late OUT policy also uses an explicit adjustment back to
18:00 Monday–Thursday or 16:00 Friday. The window is scheduled end through
2 hours after it, inclusive: 18:00–20:00 Monday–Thursday and 16:00–18:00 Friday.
Store this as a relative duration and preserve raw exits; only the resolved shift's
final OUT is adjusted. An OUT beyond that window requires review before confirming
work/overtime; retain source times and provisional state until resolved, without
automatically trimming or crediting the trailing time. A verified extra-work
exception within the window is allowed for the specific punch with a reason and
history, preserving the normal adjustment and using the verified time for draft
work/daily overtime recalculation. This does not change the shift's shared rule.

## Approved reference case TK-REG-001

The user confirmed that identifier `000000017` follows the regular shift on
Tuesday 16 September 2025 and that the presented interpretation and totals match
expectations. Preserve this as [approved reference data](timekeeping-reference-cases.json)
for future engine acceptance tests:

| Source punch | Inferred event | Work-credit time |
| --- | --- | --- |
| 06:58 | IN | 07:00 under the agreed early rule |
| 09:00 | OUT | 09:00 |
| 09:12 | IN | 09:12 |
| 12:00 | OUT | 12:00 |
| 13:00 | IN | 13:00 |
| 15:02 | OUT | 15:02 |
| 15:16 | IN | 15:16 |
| 18:00 | OUT | 18:00 |

The derived expectation is 600 minutes scheduled, 599 minutes credited Work
(including paid breaks), 1 minute Late, the same 1 minute Unaccounted, no leave,
and 0 overtime. Credit the paid-break windows once, including the periods outside
punch pairs; do not add worked paid-break minutes twice. The 15:15–15:16 return
gap is outside paid break and contributes to Late/Unaccounted once. The 06:58 early
punch does not generate extra work after the explicit 07:00 adjustment.

A separate interval-union calculation over this minute-resolution sample produced
these numbers, then the user approved the assignment and result. Exact expected
values are 36,000 scheduled seconds, 35,940 Work seconds (including 1,800 paid-break
seconds), 60 Late seconds and the same 60 Unaccounted seconds, with zero leave,
overtime and rest-day work. This is an approved planning fixture, not a passed
production-engine test; no production calculation engine has been implemented.

## Next confirmation and acceptance work

1. Device semantics and baseline inference are agreed: preserve timestamp-only
   raw punches; infer chronological IN → OUT alternation within each employee's
   resolved scheduled work date after duplicate-candidate review. Require review
   for uncertain sequences; an even count does not prove valid pairing. Keep
   effective direction/provenance separate from unchanged device evidence.
2. Same-minute handling is agreed: preserve distinct swipes, flag groups and
   require review/confirmation or reasoned exclusion before pairing. Validate
   repeat-import detection separately; never use minute timestamp alone to merge
   physical events or change pairing without review.
3. TK-REG-001 is approved for the selected regular-shift day. Use its exact expected
   values as an acceptance fixture, then validate repeated swipes, missing punches,
   Friday exits and overnight examples separately; do not generalize one approved
   assignment to all employees or dates.
4. Validate source-aware exact User mappings, overnight boundary allocation and
   work-date-based filters; preserve all rows and provisional status when uncertain.
5. Add the approved format preset and meaningful parsing/processing fixtures during
   implementation. This inspection is planning validation, not production parser code.
