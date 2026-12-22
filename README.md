# odak-server

The central server of ODAK (Observe, Detect, Analyze, Know). It receives the aggregated numbers that the edge modules in the stores send, and it manages accounts and store links. It never receives video.

The [aggregate data format](docs/aggregate-format.md) describes what the edge sends to the server. The server validates every payload against its [JSON Schema](schemas/aggregate-v1.schema.json).

## Development setup

You need Python 3.13 and PostgreSQL (version 16 or later).

### 1. Install PostgreSQL

- **Windows:** install PostgreSQL from https://www.postgresql.org/download/windows/ and remember the password you give the `postgres` user. Add its `bin` folder (for example `C:\Program Files\PostgreSQL\18\bin`) to `PATH` so that `psql` works.
- **macOS:** `brew install postgresql@18`, then `brew services start postgresql@18`.
- **Linux (Debian/Ubuntu):** `sudo apt install postgresql`.

### 2. Create the database

Choose a password for the `odak` database user, then run `psql` as the PostgreSQL administrator (`psql -U postgres` on Windows, `sudo -u postgres psql` on Linux, `psql -d postgres` on macOS):

```sql
CREATE ROLE odak LOGIN CREATEDB PASSWORD 'choose-a-password';
CREATE DATABASE odak OWNER odak;
```

`CREATEDB` lets the tests create and drop their own test database.

### 3. Create the virtual environment

From the repository root, create a virtual environment and activate it.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On Linux or macOS:

```sh
python3.13 -m venv .venv
source .venv/bin/activate
```

Install the pinned dependencies with the environment active.

```sh
python -m pip install -r requirements.lock
```

### 4. Configure the environment

Copy `.env.example` to `.env` and fill in `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD`. The server reads `.env` on start; real environment variables take precedence. `.env` is ignored by Git: never commit it.

```sh
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

| Variable | Meaning |
|---|---|
| `DJANGO_SECRET_KEY` | Required. A long random value. |
| `DJANGO_DEBUG` | `true` only for development. Default `false`. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names. Default `localhost,127.0.0.1`. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated origins allowed to send signed-in POSTs, e.g. the dashboard development server `http://localhost:5173`. |
| `DJANGO_SECURE_COOKIES` | `true` behind HTTPS, so cookies are sent only over HTTPS. Default `false`. |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` | Database connection. |
| `ODAK_DEMO_MEMBER_PASSWORD`, `ODAK_DEMO_OUTSIDER_PASSWORD` | Optional. Passwords of the two demo accounts that `setup_demo` creates (see [Demo store](#demo-store)). If empty or unset, the command asks for them in a terminal; with `--no-input`, or without a terminal, it stops instead. |

### 5. Migrate, create an admin account and run the server

```sh
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open http://localhost:8000/admin/ and sign in with the account you created.

### 6. Run the tests

```sh
python -m pytest
```

The tests need the database server running; they create and remove a separate test database.

## Administration

In the MVP the team manages everything in the Django admin (`/admin/`):

- **Users:** dashboard accounts.
- **Stores:** code (e.g. `store-01`), name and IANA time zone (e.g. `Europe/Istanbul`), with their aisles and linked accounts. Store and aisle codes are the codes used in the edge configuration and in the [aggregate data format](docs/aggregate-format.md).
- **Edge token:** select one or more stores in the store list and run *Generate a new edge token*. The tokens are shown once on the page that follows, which browsers are told not to cache; copy them into the edge configuration. Only their SHA-256 hashes are stored, and the raw tokens never enter the session or the message store, so they cannot be shown again. Generating a new token replaces the old one. The action needs the *Can change store* permission.
- **Store memberships:** which account may see which store.

### Demo store

`setup_demo` creates everything the end-of-semester demo needs on the server (ODK-71). The steps of the whole demo are in the [demo runbook](https://github.com/odak-analysis/odak-edge/blob/main/docs/demo-runbook.md).

```sh
python manage.py setup_demo
```

It creates:

- the store `mockstore-s5` ("Mock store (Sprint 5 recording)", `Europe/Istanbul`) and its aisle `aisle-1` ("Table aisle");
- the account `demo-manager`, linked to the store, and the account `demo-outsider`, not linked to any store, to show the access check;
- an edge token, printed once. Copy it into `ODAK_EDGE_TOKEN` on the edge. Do not run the command on a shared screen.

The passwords come from `ODAK_DEMO_MEMBER_PASSWORD` and `ODAK_DEMO_OUTSIDER_PASSWORD`; when a variable is empty or not set, the command asks for the password in the terminal (PowerShell or Command Prompt; Git Bash may not count as a terminal, and the command then stops with a message). Passwords are checked with the same rules as the admin. With `--no-input` it never asks and stops if a password is missing. Nothing is written before every password has been accepted.

The command can be run again safely:

- It creates no duplicates and deletes nothing. A wrong store name, time zone or aisle name is corrected.
- Existing accounts keep their passwords, and the existing edge token keeps working. Add `--new-token` to replace the token; the old token then stops working.
- It warns, without changing anything, when a demo account is staff or a superuser, cannot sign in (inactive or without a password), or when `demo-outsider` is linked to the store.
- It prints what it did only after everything has been saved; if it stops with an error, nothing was saved.

## API

All endpoints use JSON. Sign-in uses a Django session cookie (`sessionid`, HTTP-only).

### CSRF and cookies

Every unsafe request (`POST`, `PUT`, `PATCH`, `DELETE`) must send the CSRF token:

1. Call `GET /api/auth/session` first. It always sets the `csrftoken` cookie, whether or not you are signed in.
2. Send the cookie value in the `X-CSRFToken` header of each unsafe request.

During development the dashboard forwards `/api` to this server from its Vite development server, so the browser sees one origin and sends the cookies. Add the development server origin (for example `http://localhost:5173`) to `DJANGO_CSRF_TRUSTED_ORIGINS`.

### Endpoints

| Method and path | Result |
|---|---|
| `GET /api/auth/session` | `200 {"user": {"username": "..."}}` when signed in, otherwise `401`. Sets the CSRF cookie. |
| `POST /api/auth/login` with `{"username": "...", "password": "..."}` | `200 {"user": {...}}`; `401` for a wrong username or password; `400` for a malformed body; `403` without a valid CSRF token. |
| `POST /api/auth/logout` | `204`. Ends the session. |

Errors have the form `{"detail": "message"}`. This includes a failed CSRF check on any `/api/` route: `403` with a `detail` that explains how to send the token. Pages outside `/api/`, such as the admin, keep Django's HTML CSRF page.

### Access rule for store data

Every store data endpoint uses `stores.access.store_access_required`:

- `401` without a session.
- `403` for a store that does not exist or is not linked to the account. Both answers are identical, so they never reveal whether a store exists, and they contain no store data. Superusers need a link too.

### Store data endpoints

- The answers of `/api/stores` and `/api/stores/<store code>/overview` carry `Cache-Control: no-store, private`, so no browser or proxy keeps a copy of a store's data.
- A request with a method an endpoint does not accept gets `405` with an `Allow` header and a JSON `detail`.
- The hourly rows are read-only in the admin (*Aggregates*): only the edge writes them.

### Edge: send aggregates

`POST /api/edge/aggregates`

The edge computer signs in with its store's edge token (see *Administration*), not with a session, so it needs no CSRF token. The body is a payload in the [aggregate data format v1](docs/aggregate-format.md).

```http
POST /api/edge/aggregates
Authorization: Bearer <edge token>
Content-Type: application/json

{
  "version": 1,
  "store_id": "store-01",
  "sent_at": "2026-12-01T11:05:00+03:00",
  "records": [
    { "date": "2026-12-01", "hour": 10, "entry_count": 15 },
    { "date": "2026-12-01", "hour": 10, "aisle_id": "aisle-02", "visit_count": 4, "total_dwell_seconds": 135.5 }
  ]
}
```

```json
{ "stored": { "entries": 1, "aisles": 1 } }
```

| Status | When |
|---|---|
| `200` | The payload was saved. A record whose key was sent before replaces the stored values, so repeating a payload changes nothing. |
| `400` | The body is not JSON, breaks the schema, repeats a key, or names an aisle code that the store does not have. `detail` gives the reason. Nothing from the payload is saved. |
| `401` | No `Authorization: Bearer` header, or a token that belongs to no store. |
| `403` | `store_id` is not the store that the token belongs to. |

### Dashboard: list stores

`GET /api/stores` returns the stores linked to the signed-in account, or `401`.

```json
{
  "stores": [
    { "code": "store-01", "name": "Bornova", "time_zone": "Europe/Istanbul" }
  ]
}
```

### Dashboard: store overview

`GET /api/stores/<store code>/overview?date=YYYY-MM-DD` returns one day of a store. Without `date`, it uses today in the store's time zone. It follows the access rule above, and answers `400` for a date that is not `YYYY-MM-DD`.

```json
{
  "store": { "code": "store-01", "name": "Bornova", "time_zone": "Europe/Istanbul" },
  "date": "2026-12-05",
  "total_entries": 22,
  "entries_by_hour": [
    { "hour": 0, "entry_count": null },
    { "hour": 9, "entry_count": 0 },
    { "hour": 10, "entry_count": 15 },
    { "hour": 11, "entry_count": 7 }
  ],
  "aisles": [
    { "code": "aisle-01", "name": "Dairy", "visits": 6, "average_dwell_seconds": 32.6 },
    { "code": "aisle-02", "name": "Bakery", "visits": 0, "average_dwell_seconds": null }
  ]
}
```

- `entries_by_hour` always has 24 items, for hours 0–23 (shortened above). `entry_count` is `null` for an hour the edge did not measure and `0` for a measured hour without entries.
- `total_entries` is the sum of the measured hours.
- `aisles` lists every aisle of the store. `average_dwell_seconds` is the total dwell time divided by the visits, rounded to one decimal, and `null` when there were no visits.

## Add or update a dependency

1. Add or change the package in `pyproject.toml` with an exact version (`==`).
2. Regenerate `requirements.lock` with [uv](https://docs.astral.sh/uv/) (`python -m pip install uv`). The `--universal` option writes one lock for Windows, Linux and macOS.

   ```sh
   uv pip compile pyproject.toml --extra dev --universal --python 3.13 --output-file requirements.lock
   ```

3. Run the tests, and commit `pyproject.toml` and `requirements.lock` together.

## Related repositories

| Repository | Content |
|---|---|
| [`odak-edge`](https://github.com/odak-analysis/odak-edge) | In-store edge analysis module and setup tool |
| [`odak-dashboard`](https://github.com/odak-analysis/odak-dashboard) | Web dashboard |
| [`odak-docs`](https://github.com/odak-analysis/odak-docs) | Submitted project documents |

## Contributing

Branch, commit, pull request and review rules: https://github.com/odak-analysis/.github/blob/main/CONTRIBUTING.md
