# Admin navigation and access control implementation plan

Status: implemented locally. The Django regression suite (177 tests, including the final widget edge cases) and nine JavaScript test files pass. Production deployment is not included.

## Agreed scope

- Replace the top-level Users link with an expandable Admin section placed after Inventory.
- Admin contains Users, Groups, Roles, in that order.
- Retain direct user roles; add roles inherited from group membership.
- Ordinary write access never grants deletion.
- Only active superusers may create, change or delete roles, change role permissions, or assign/remove roles on users and groups.
- Preserve the existing audited movement correction and voiding workflow. Ordinary Stock History write permits correction, but voiding/deleting remains superuser-only.

## Access administration rules

Membership changes grant/revoke inherited roles. Therefore only superusers may add/remove group members, including through the user editor. Groups write permits creating a group and editing its name/description; membership and role assignments remain protected. This rule is included in the approved implementation.

The Roles matrix row offers No access or Read, with a fixed note that management requires a superuser. Do not offer an ineffective Read and write option or let roles grant superuser status.

No nested groups, explicit deny rules, per-record permissions, or separate deposit/withdraw grants in this version. Access is global per area.

## Permission contract

For ordinary areas, use No access, Read, Read and write. Write includes read. No access means no grant from that role, not an overriding deny. Effective access is the union of direct and inherited roles. Removing an assignment removes only that source. Inactive/anonymous users have no access; active superusers have all access. Re-evaluate access on the next request after any change.

| Area | Read | Read and write | Additional restrictions |
| --- | --- | --- | --- |
| Items | Item lists, details, current balances | Create and edit item details | No direct balance editing; no deletion |
| Items — Deposit and Withdraw | Inspect stock-action information in a read-only view | Submit deposits and withdrawals | Requires Items read; separate from item editing |
| Stock History | Movement history, movement details and audit trail | Audited movement corrections | Requires Items read; void/delete is superuser-only |
| Suppliers | Supplier lists, details and supplier-specific data | Create and edit suppliers | No deletion; movement/pricing history also requires Stock History read |
| Inventory settings | View item categories and stock purposes | Create/edit categories and purposes; activate/deactivate purposes | No deletion |
| Users | View non-secret account details and effective access | Create/edit ordinary accounts and activate/deactivate them | No role/membership assignment, privilege flags, or editing superuser/access-administrator accounts |
| Groups | View group details, members and assigned roles | Create groups and edit name/description | Only superusers change memberships or assigned roles; no deletion |
| Roles | View role names, descriptions and permission matrices | Not available | Management is superuser-only, regardless of legacy permissions |

Do not expose password hashes or authentication secrets to readers. Preserve the authenticated user's own password-change flow. Delegated Users write must not allow resetting superuser/access-administrator credentials, changing their login/SSO identifiers, or impersonating them. Identify protected accounts using effective administrative access, including inherited access. Block delegated creation of active access-bearing accounts through forged assignment fields.

When a role grants stock-action or history access, ensure that same role includes Items read. Show the dependency in the editor; validate it on the server. Disable writing an inconsistent role. Existing assignments must pass the same check at migration.

Stock Movement read controls both detailed and aggregate movement data: dashboard movement charts, summary and history reports, supplier purchase history, item history tabs and PDF exports. Current item balances remain available under Items read. Supplier-specific report breakdowns also require Suppliers read. Use Inventory settings read for the settings screens, while permitting minimal category/purpose options inside already-authorized item/stock forms without granting access to settings screens.

## Data model and permission integration

1. Reuse the existing `core.Role`, `User.roles`, Django `Permission`, Django `Group`, and `User.groups` relationships.
2. Add `core.GroupProfile`: one-to-one with `auth.Group`, a description, and a many-to-many relationship to Role. Create profiles for existing groups; treat a missing profile as no role grants.
3. Customize the existing Django Group admin registration instead of introducing a second group concept. Group forms expose role assignments through the profile, and membership through the existing User.groups relation.
4. Add a central registry for the eight areas, labels, supported levels, dependencies, and permission mappings. Map standard model operations to Django view/add/change permissions; add dedicated stock-action and grouped inventory-settings permissions. Keep the role editor as a curated projection over Role.permissions, not a second source of permission data.
5. Integrate direct and inherited role resolution consistently with Django authorization (`has_perm`, all-permissions and module-permission checks). Ensure active-user checks and superuser-only restrictions take precedence over all grants. Use request-local caching only, so stale access does not survive later requests.
6. Remove the unconditional active-user view allowance in BaseAdmin and replace it with area checks. Central restrictions override legacy delete grants and role-management grants for non-superusers.
7. Replace the raw permission picker. Validate submitted area/level values against the registry, derive allowlisted Django permissions on the server, and reject forged role-management and delete permissions.
8. Audit superuser changes to role definitions, direct assignments, group role assignments and memberships, including actor, target, before/after values and time. Save related edits and audit records atomically; reuse existing admin logging where adequate, extending it for relationship diffs.

## Screens and interactions

### Navigation

Update sidebar configuration in `printsys/settings.py` and indentation rules in `templates/admin/nav_sidebar.html`. Keep Dashboard first, Inventory second, Admin last. Filter all submenu entries by readable areas and hide empty sections. Admin contains one Access Management submenu. Its Users, Groups and Roles tabs share one layout, with visible tabs filtered by readable areas. Each tab uses the Inventory settings bordered table section with its title and Add action in the section header. Tables occupy the left two-thirds on desktop and full width on narrow screens. Legacy list URLs redirect to their matching tab. Keep only the User record’s Account settings (including personal fields), Access and Microsoft SSO tabs. Both sidebar groups use the same submenu styles and only the current page is highlighted. Preserve current table, modal, form, keyboard and responsive conventions.

### Users

- List: name, username/email, active status, groups, direct roles; existing search and pagination conventions.
- Detail: a combined Account settings tab with First name and Last name first, followed by account fields, plus Access, preserving Microsoft SSO for linked accounts. Use the shared hash-linked tabs with arrow-key/Home/End navigation and error-tab selection.
- Access: Use two equal desktop columns across the content area. Place Groups in its own bordered section on the left, followed by a bordered Roles section with Direct roles above Inherited roles. Groups and Direct roles use the same reusable searchable chips and fill the entire left column within section padding. Put Effective access in its own bordered section on the right. Label inherited roles by source group. Stack the columns on narrow screens. Assignment controls select existing records only; create groups and roles on their dedicated pages.
- Use consistent label spacing and field-group padding for the vertically stacked role fields.
- Place the Active status pill immediately beside the email, aligned left. In the effective-access table, use fixed table layout with Area at 40%, Access at 25% and Source at 35%, wrapping text within each column. Column widths must remain stable when assignments change.
- In the effective-access Source column, show only role names, without group names or direct/inherited labels. Deduplicate repeated roles. Keep group attribution in the separate Inherited roles section.
- Superusers can edit membership and direct roles. Other readers see the same information read-only; ordinary account writes do not submit assignment fields.
- Expose privilege flags only to superusers. Protect the last active superuser from demotion, deactivation or deletion; this plan recommends the same guard for removing one's own superuser access.

### Groups

- List: name, description, member count and assigned roles.
- Detail: name/description, Members, Assigned roles.
- Use a two-thirds/one-third desktop layout: Name and Description followed by Members in the left column; Assigned roles in the right column, aligned to the top. Stack the columns on narrow screens, retaining that reading order. Keep Save in the header and Delete group in the footer.
- Superusers may update members and roles from either the group or user editor. Other group writers edit metadata only. Plain readers get no Save action.
- Show Delete group at the bottom of the group form for superusers only, following the existing button template; keep Save in the header. Confirm the affected membership/access before deletion using the shared dialog shell, Close control, and Cancel followed by Confirm delete. Delete membership links and the group profile with the group; retain user accounts and role definitions, record the audit event, and recalculate inherited access. Return to the group list after deletion.
- Assigned role links require Roles read; without it, render the name as text. Minimal assigned-role/group names may appear in authorized access summaries without exposing unrelated role/group details.

### Roles

- List: name and description, retaining existing table conventions.
- Detail: name, description, permission matrix with one selection per area.
- Omit the “Write includes read · No ordinary deletion” display note. Enclose the Permissions heading, matrix and validation errors in a separate bordered field group using the same padding, border and corner radius as the Name/Description section.
- Constrain the role detail form to the left two-thirds of the desktop content area, with Name, Description and Permissions together; leave the right third open. Use full width on narrow screens. Keep Save in the page header and Delete role in the footer.
- Superusers see editable fields and Save; role readers see a read-only matrix and no management controls.
- Show Delete role at the bottom of the role form for superusers only, following the existing button template; keep Save in the header. Confirm that deletion removes every direct user and group assignment using the shared dialog shell, Close control, and Cancel followed by Confirm delete; preserve access supplied by other roles and retain an audit record of the deleted role and assignments. Return to the role list after deletion.
- Roles row explicitly states management is superuser-only. No delete permissions appear in the matrix.

## Endpoint and template enforcement

### Shared presentation and interaction contract

- Sidebar entries open the existing sortable/searchable lists; record links open details; the single Add action creates a record, then opens its saved detail page.
- Follow the existing sidebar drawer on small screens, including open/close controls and Escape. Do not substitute horizontal navigation tabs for the application sidebar.
- Keep record names in the page heading only. Detail breadcrumbs link to the model list and omit the record-name leaf.
- Use the shared bordered two-column form surfaces and multiline Description fields. Replace bulky Available/Chosen widgets with the selected reusable relationship-picker variants below. Read-only assignments appear as plain values rather than disabled editable controls.
- Hold edits in the current form until Save. Other pages retain committed values until a successful save. On the User Access tab, inherited roles and effective access preview pending group and role selections immediately; show only granted areas, with an explicit empty state. The preview does not save assignments. Validate required fields and role dependencies inline; preserve the submitted values and expose the tab with errors.
- Reuse the success toast for create/update/delete; keep validation errors inline. Save remains on the current record; deletion returns to its list.
- The mockup exercises these interactions with local sample data only. Application enforcement, persistence and failure handling follow the implementation and testing stages below.

### Selected reusable assignment picker

Confirmed design: use the shared RelationshipPicker searchable removable chips for Group members, User groups and direct roles, and assigned roles on groups. All chip fields, including Group members and assigned roles and User groups and direct roles, fill their available field width and open the selector when the field or the plus button inside its right edge is clicked. Keep the plus vertically centered beside wrapping chips. The plus selects existing records; there are no related-object creation shortcuts. All use the same component template, JavaScript, styles, search and form submission. Inherited roles remain informational.

Build one shared relationship picker with configurable `list` and `chips` presentation modes, sharing the same selection state, allowed options, form submission, permissions and accessibility behavior. The list mode shows selected members, optionally their email, per-row removal and a Manage action; its dialog stages changes until Apply, and Cancel discards dialog changes. The chips mode shows selected groups or roles inline, per-chip removal and a searchable add dropdown. Collapse additional chips behind a "+N more" control; expanded selection exposes all selected records.

- Implementation: a Django multiple-choice widget rendered by `components/forms/relationship_picker.html`, enhanced by shared JavaScript and styles. Preserve ordinary repeated field names and selected IDs, Django validation, native multiple-select fallback and existing form submission.
- Configure the presentation mode, field label, stable ID/name, selected values, allowed option queryset, primary label, optional secondary text (such as email), empty/search labels, optional help/error messages, maximum visible selections and read-only mode. Do not embed membership/role-specific policy in the component.
- Support keyboard operation, Escape/outside-click dismissal, accessible control labels, announced selection changes, duplicates prevention, empty/search/no-results/loading/failure states and responsive layout. Keep remove controls individually labeled with the record name. Preserve focus after selection/removal.
- Search locally for small supplied option sets. For large directories, use an authorized, paginated search endpoint rather than loading every user into the page. Validate selected IDs against the current permitted queryset when saving; client selections never grant authority.
- All additions/removals remain pending in the parent form. A picker Done/Apply action only closes the picker or applies its local selection; the form's Save commits assignments. The User Access tab previews inherited/effective access from pending selections using a superuser-only, read-only endpoint. Other pages and actual authorization continue to reflect committed assignments until Save.
- Read-only mode has no add/remove affordances. Collapsed selections remain inspectable. Only superusers receive editable assignment controls for this feature; enforce the same restriction on the server.
- Preserve the established Save, Delete, dialog, validation and success-toast conventions around the component. No separate per-picker save request or new permission system.

Apply the same checks to full pages, HTMX fragments, forms, POSTs, password actions, object-history pages, bulk actions and direct URLs. Reject forbidden writes with 403 even if a caller supplies hidden fields manually. Retain CSRF and HTTP-method protections.

Expected touch points:

- `core/models.py`, new access policy/backend module, migrations, admin forms and `core/admin.py`.
- `printsys/settings.py`, sidebar and shared navigation/form/table templates.
- `inventory/admin.py`: item CRUD, deposit/withdraw handlers and action visibility, supplier detail fragments, movement history/corrections and category/purpose model-admin routes.
- `inventory/settings_views.py`: split settings read from write; delete remains superuser-only.
- `inventory/movement_history.py` and related templates: remove hardcoded superuser-only correction visibility; retain superuser-only voiding.
- `core/views.py`, `inventory/dashboard.py`, `inventory/reporting.py` and export templates: authorize before building or querying restricted report content. Hide unavailable sections and reject unauthorized fragment/PDF requests. Show a useful empty dashboard when no inventory area is readable.
- Any supplier/item embedded data must honor the permission for the information returned, including pricing and movement summaries.

## Migration and rollout

1. Produce a read-only access inventory: current users, superusers, direct roles, role permissions, direct user permissions and native group permissions. Do not put credentials in the report.
2. Add new schema and permission definitions without changing behavior. Populate GroupProfile for existing groups. Account for Django permission creation timing with an idempotent post-migration management command.
3. Prepare a dry-run mapping to the curated matrix. Preserve valid direct roles and memberships. Translate native group/user grants into explicit role assignments so they remain visible in effective-access summaries. Stop for unmapped permissions or partial add/change combinations; do not silently broaden them to Read and write.
4. Make currently implicit inventory viewing explicit for existing active users through a clearly named legacy viewer role (Items, Suppliers and Stock History read, reflecting verified current behavior). Do not automatically give this role to future accounts. Report the proposed assignments before applying them.
5. Report deliberate reductions: ordinary delete removed, stock actions separated from item edits, and role/membership administration restricted to superusers. Existing item writers need explicit stock-action write where intended; the dry run identifies them.
6. Apply the reviewed mapping, then switch authorization and navigation together. Retain the migration report and a database backup. Verify an active superuser still has access before cutover.
7. Rehearse the migration against a representative database copy. Before cutover, schema additions are reversible. After cutover, rollback must restore access data and behavior together; reverting code alone could restore removed access. Deployment is a later action, outside this planning request.

## Delivery sequence and completion checks

1. **Policy and schema:** implement the registry, group profile, authorization integration and audit records. Verify union, dependencies, inactivity, superuser override and next-request revocation.
2. **Admin screens:** implement group forms, role matrix, user access summaries and protected account handling. Verify superuser-only role and membership writes with crafted POSTs as well as UI interactions.
3. **Inventory/report enforcement:** update all view/action/fragment/export paths; verify item writers cannot move stock without the stock grant and history writers cannot void records.
4. **Navigation:** add Admin last, filter menus and tabs, and ensure read-only screens have no mutation controls.
5. **Migration and regression:** run dry-run/apply/idempotency checks, update tests that assume all active users can read inventory, and run the full existing Django suite plus targeted permission integration tests.

Representative acceptance cases:

- No-role account can sign in but cannot read protected inventory or administrative data.
- A direct read role plus an inherited write role yields write; removing the group drops back to read.
- Removing one source does not revoke a grant still provided by another source.
- An inactive user with a powerful role cannot access pages, fragments or actions.
- Ordinary Users/Groups writers cannot assign roles, change membership, edit privilege flags, or alter protected administrator credentials through either editor or alternate endpoints.
- Ordinary Roles readers cannot create/edit/delete roles even if legacy Django permissions claim otherwise.
- Ordinary writers cannot delete items, suppliers, settings, users, groups, roles or stock movements, including via bulk actions.
- Stock History write can correct with the existing audit/concurrency behavior; only a superuser can void.
- Hidden data cannot be obtained through dashboard summaries, charts, PDF export, supplier fragments or direct history URLs.
- The last active superuser cannot be removed, and ordinary account creation grants no roles by default.

## Scope boundaries

The approved plan and mockup are implemented in the application. The additive schema migration and static assets have been applied locally. The local legacy-access dry run reported no existing ordinary users or grants to translate; no legacy role assignments were applied. Production deployment and its database migration remain separate rollout actions. Live authenticated-browser visual verification requires a signed-in session; server-rendered screens and access boundaries are covered by the tests.
