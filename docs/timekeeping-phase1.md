# Phase 1 implementation and review

Implemented in the `timekeeping` worktree, based on committed develop `2df0d5f`.
The user accepted the Phase 1 UI review. Develop’s access-control work is now
merged, retaining role grants and independent timekeeping participation. Phase 2 follows in the
[import delivery notes](timekeeping-phase2.md). No production or running development
schema was migrated, and the supplied biometric export was not imported.

## Delivered

- Settings at `/admin/timekeeping/settings/`: Employees and Shift schedules views,
  shared sortable/paginated tables, native modal editing and full-page fallbacks.
- User participation independent of login/admin access; existing User selection,
  source-scoped leading-zero biometric IDs, inactive filtering and retained history.
  `User.save()` no longer silently grants `is_staff`; existing saved flags are not
  changed. Existing admin regression fixtures explicitly request staff access.
- Dated default shift changes close the previous assignment and preserve it.
  Database constraints reject duplicate source identities and multiple open defaults;
  transactional services and stale-edit tokens guard conflicting writes.
- Dedicated shift editor with staged day-group/time-period/rule changes through the
  existing native modal shell. Parent Save commits atomically; Discard reloads the
  saved configuration. Validation covers seven weekdays, period gaps/overlaps,
  overnight offsets and conflicting IN/OUT rules. Relative end-of-shift windows
  support the agreed two-hour final OUT configuration.
- Timestamped configuration snapshots/audit, effective dates, archived referenced
  shifts and confirmed deletion of unused shifts with retained history.
- Reusable semantic expandable-table template and dynamic renderer in
  `core/static/core/accordion.js`, used for staged shift day groups. Stable row keys
  preserve expansion during edits; selection/action clicks remain independent.
  Nested report/import integrations follow in Phases 2/4. Interval timeline and
  issue-indicator components are still Phase 4 work.
- Core participation migration and initial timekeeping migration. No payroll,
  leave-request workflow, attendance imports, calculation engine or report lifecycle
  implementation is included in this increment.

Initial configuration routes are active-superuser-only until the separate roles
project provides the full operation permission design. No new custom roles exist.
Source keys identify physical devices/namespaces; changing a mapping adds evidence
without reassigning the old identity to another User. Shift day configuration uses
normalized child records; audit snapshots retain the earlier complete configuration.
Historical report snapshots will be added with the report revision models later.

## Verification

- 166 Django tests passed against a separately named PostgreSQL test database,
  including ten Phase 1 tests and existing core/inventory regressions.
- All JavaScript checks under `tests/*.test.cjs` passed, including accordion
  expansion/collapse, independent selection, stable-key reordering, focus restoration
  and non-expandable rows.
- Migration/model consistency check passed with no generated changes.
- SQLite was insufficient for the existing PostgreSQL-specific inventory migrations;
  PostgreSQL was used for the successful runs.
- Tests ran from a temporary source copy inside the existing development runtime;
  `/app`, its active source mount and application database were not migrated or
  replaced. Only disposable, separately named test databases were created/destroyed.

Run the Django suite in a configured PostgreSQL development environment with:

```bash
python manage.py test core inventory timekeeping --settings=timekeeping.test_settings --noinput
node tests/accordion.test.cjs
```

The test settings explicitly name `test_timekeeping_phase1_isolated` as the disposable
Django test database. Do not run concurrent suites against that same test name.

## Remaining review/integration

1. Review Employees/Add/inactive behavior and login separation, source ID collisions,
   dated shift changes, and retained employee history.
2. Review two-thirds-width schedules, nested staged editing, overnight controls, Save/
   Discard, modal focus and errors in narrow/light/dark layouts in a browser.
3. Verify archive/delete and audit history with representative configuration data.
4. Access-control integration joins both core schema branches through
   `0003_merge_access_timekeeping`. Access Management provisions staff eligibility
   on account creation; ordinary User/participation saves preserve existing flags.
   Timekeeping operations remain active-superuser-only until their own area
   permissions are explicitly designed.
5. Phase 1 review was accepted and Phase 2 has been implemented for review. The approved reference
   day remains future calculation-engine acceptance data, not an executed engine test.
