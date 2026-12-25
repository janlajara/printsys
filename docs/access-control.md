# Access control

Admin is the last navigation section and contains Users, Groups and Roles. Each
link requires read access. Direct user roles and roles inherited through groups
combine; the highest grant wins. No access on one role never cancels another role.
New users start without roles. Inactive accounts have no application access.
Access Management provisions new app accounts with staff login eligibility; role
grants still control each area. Generic User saves and timekeeping participation
changes preserve existing staff/login flags. Assigning a role to a nonstaff record
alone does not enable admin login.

Only superusers define roles, assign them, or change group membership. Group
writers edit names/descriptions only. User writers manage ordinary accounts;
superuser and access-administrator accounts remain protected. Ordinary write
never grants deletion. Stock History write allows audited corrections; voiding
stock movements remains superuser-only.

## Initial rollout

Back up the deployment database before updating it. Apply the schema and review
the legacy mapping before enabling access for existing ordinary users:

```bash
python manage.py migrate
python manage.py migrate_access
```

The default command only reports changes. Unknown permissions and partial write
grants stop the mapping instead of broadening access. Review and resolve those
cases, then explicitly apply the reviewed mapping:

```bash
python manage.py migrate_access --apply
python manage.py collectstatic --noinput
```

The mapping converts native user/group grants into visible roles, preserves
existing item editors' stock-action access, and gives existing active ordinary
users an explicit legacy inventory-reader role. It removes delegated deletion and
role management. The command records a completion marker; running it again does
not grant baseline access to newly created users. If the dry run reports no
existing ordinary users or grants, no legacy assignments need to be translated.

The schema migration itself does not assign roles or modify existing grants.
Code rollback alone can restore older implicit access; restore access data and
application behavior together when rolling back a completed cutover.

## Reusable relationship picker

`core.access_forms.RelationshipPicker(collection, mode)` renders an ordinary
multiple-choice field enhanced by `core/relationship_picker.js` and
`core/access.css`. Use `list` for members/group membership and `chips` for role
assignments. Native selected values remain the form payload. Widget search uses
an authenticated, superuser-only, paginated endpoint. Initial options are bounded
for large directories; the no-JavaScript link loads the complete native selector.
Django validates submitted IDs against the field's permitted queryset.

The list's Manage dialog stages choices until Apply; Cancel discards them. Chips
update only the local form. The parent Save commits either variant. Read-only
screens render values without assignment controls. Inherited/effective summaries
show saved access until the form succeeds. Use the shared field surfaces and
existing button, dialog and toast components when reusing the widget.

## Verification

Run the Django suite in its isolated test database and the JavaScript checks:

```bash
python manage.py test --noinput
node --test tests/*.test.cjs
```

Access tests cover direct/inherited union, revocation, inactive accounts, crafted
assignment posts, administrator account protection, ordinary deletion denial,
separate stock permissions, reports/exports, settings and migration behavior.
