# Printsys

Printsys is a Django application for managing printing inventory, with a Django
Unfold admin interface. The local Docker setup uses Python 3.13, PostgreSQL 17,
and Gunicorn, with an optional Nginx proxy.

For a high-level overview of the application and its hosting, see the
[architecture documentation](docs/architecture.md).
Access rules, rollout commands and the reusable relationship picker are described
in [access control](docs/access-control.md).
Shared UI patterns are described in the [reactive components guide](docs/reactive-components.md).
The dashboard's Export toggle, report calculations, and PDF download are described
in the [dashboard export guide](docs/dashboard-export.md).

## Prerequisites

- Docker Engine or Docker Desktop, running and accessible to your user.
- Docker Compose (`docker compose`).
- Available host ports: `8000` for Django, `5432` for PostgreSQL, and `8001` if
  you start Nginx.

Run all commands below from the project root, where `docker-compose.dev.yml`
is located. Python and PostgreSQL do not need to be installed on your host.
The shell examples use Bash or a compatible shell.

## 1. Configure the environment

Create a `.env` file in the project root, or update your existing file with
these local development values:

```dotenv
DJANGO_SECRET_KEY=local-dev-only-change-this-secret-key
DEBUG=1
DJANGO_LOGLEVEL=DEBUG
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DATABASE_ENGINE=postgresql
DATABASE_NAME=printsys
DATABASE_USERNAME=printsys
DATABASE_PASSWORD=local-dev-password
DATABASE_HOST=postgres
DATABASE_PORT=5432
```

Use `postgres` as the database host: it is the Compose service name reachable
from the Django container. Avoid spaces in the comma-separated allowed hosts.
Keep `.env` out of version control; it is already ignored by Git. These example
credentials are for local development only.

If your existing environment defines `DATABASE_URL`, remove it for this setup;
Django gives it precedence over the individual database settings above.

The current settings treat any nonempty `DEBUG` value (including `0` or `False`)
as enabled. Use an empty value (`DEBUG=`) to disable it. `DJANGO_LOGLEVEL` is
passed into the container, but the current logging settings hard-code `DEBUG`.

## 2. Build the image and start PostgreSQL

```bash
docker compose -f docker-compose.dev.yml build django
docker compose -f docker-compose.dev.yml up -d postgres
docker compose -f docker-compose.dev.yml exec postgres sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Wait until the last command reports `accepting connections` before continuing.
If PostgreSQL is still starting, run that command again. Compose's `depends_on`
only starts PostgreSQL first; this configuration has no database readiness check.

## 3. Initialize the application

Apply the database migrations, collect static assets, and create your login:

```bash
docker compose -f docker-compose.dev.yml run --rm django python manage.py migrate
docker compose -f docker-compose.dev.yml run --rm --user "$(id -u):$(id -g)" django python manage.py collectstatic --noinput
docker compose -f docker-compose.dev.yml run --rm django python manage.py createsuperuser
```

Follow the prompts to choose a username, email, and password. The static-files
command uses your host user's UID/GID so it can write to the mounted
`staticfiles/` directory on Linux. Although the image collects static files
during its build, the local directory mounts hide those files at runtime, so
this separate collection step is needed.

Migrations and account creation do not run automatically when the container
starts.

## 4. Start Django

```bash
docker compose -f docker-compose.dev.yml up -d django
docker compose -f docker-compose.dev.yml ps
```

Open [http://localhost:8000/admin/](http://localhost:8000/admin/) and sign in
with the superuser account you created. The root URL also redirects to the
admin. Microsoft SSO credentials are optional for local username/password login.

To follow the application logs:

```bash
docker compose -f docker-compose.dev.yml logs -f django
```

## Optional: load initial inventory data

On a fresh database, load the provided categories, stock movement purposes, and
items. Categories must be loaded before items because items reference them.

```bash
docker compose -f docker-compose.dev.yml exec django python manage.py loaddata fixtures/itemcategory.json fixtures/stockmovementpurpose.json fixtures/item.json
```

Fixtures use fixed primary keys. Loading them again can overwrite corresponding
records, so use this step to seed a fresh development database.

## Everyday commands

Start the application again after stopping it:

```bash
docker compose -f docker-compose.dev.yml up -d postgres django
```

Stop and remove the containers (database data is retained):

```bash
docker compose -f docker-compose.dev.yml down
```

Apply migrations after pulling changes:

```bash
docker compose -f docker-compose.dev.yml exec django python manage.py migrate
```

Rebuild and recreate Django after changing Python dependencies or the Dockerfile:

```bash
docker compose -f docker-compose.dev.yml up -d --build django
```

The project directory is mounted into `/app`, and Gunicorn runs with `--reload`,
so Python code edits usually reload automatically. After changing `.env`, run
`docker compose -f docker-compose.dev.yml up -d django` to recreate the container
with the updated environment. Re-run `collectstatic` after static asset changes.

## Optional Nginx proxy

```bash
docker compose -f docker-compose.dev.yml up -d nginx
```

Nginx proxies to Django at [http://localhost:8001/](http://localhost:8001/).
Compose mounts the collected `staticfiles/` directory into Nginx at `/static/`
as read-only. Run the static collection command in step 3 before using the proxy.

## Troubleshooting

- **Docker is unavailable or permission is denied:** start Docker Desktop or
  Docker Engine and ensure your user can run `docker info` successfully.
- **A port is already allocated:** stop the conflicting service or change the
  host side of its port mapping in `docker-compose.dev.yml`. If you change the
  PostgreSQL host port, keep `DATABASE_PORT=5432` for container-to-container access.
- **Database connection refused:** check PostgreSQL readiness using the command
  in step 2, and inspect `docker compose -f docker-compose.dev.yml logs postgres`.
- **Database authentication fails after changing `.env`:** PostgreSQL's initial
  database/user/password values only apply when its data volume is first created.
  Restore the original credentials or deliberately reset the development database.
- **`DisallowedHost`:** add the hostname you are visiting to
  `DJANGO_ALLOWED_HOSTS`, then recreate Django.
- **Missing tables:** run the migration command in step 3.
- **Missing CSS on port 8000:** re-run the static collection command in step 3.
  On port 8001, also ensure Nginx was recreated with the static-files volume
  described above.

To completely reset your local database, the following command removes the
PostgreSQL data volume and **permanently deletes all local database records**:

```bash
docker compose -f docker-compose.dev.yml down -v
```

Then repeat steps 2–4 and optionally load the fixtures again.
