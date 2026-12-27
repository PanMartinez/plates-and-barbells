# Plates and Barbells

A self-hosted app for logging gym workouts, planning progression, and keeping a weekly menu
with a shopping list.

- `backend/`: FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL (Python 3.12, managed with `uv`)
- `frontend/`: React + TypeScript + Vite PWA, Tailwind, TanStack Query, typed client from OpenAPI
- `training-plan.json`, `meal-plan.json`: the initial plans, imported on first start
- [`docs/ai-authoring-guide.md`](docs/ai-authoring-guide.md): how an AI writes plans and targets;
  served by the API and the MCP server
- [`docs/design.md`](docs/design.md): the visual design every screen follows
- [`docs/roadmap.md`](docs/roadmap.md): what is done and what comes next
- `deploy/`: Docker Compose, Caddy, backup and restore for the server

## Local setup (backend)

You need PostgreSQL 16 and [uv](https://docs.astral.sh/uv/).

```sh
createdb plates
createdb plates_test               # used by the tests

cd backend
cp .env.example .env               # then set INITIAL_EMAIL and INITIAL_PASSWORD
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

On first start the API creates your user from `INITIAL_EMAIL` / `INITIAL_PASSWORD` and
imports `training-plan.json` and `meal-plan.json` through the normal import path. This happens
once; after that the plans are ordinary data you can edit, export and re-import.

Interactive API docs: <http://localhost:8000/docs>. Use **POST /auth/login**, copy the token,
then click **Authorize** and paste it.

To change the password later: `uv run python -m app.cli set-password <email>`.

## Local setup (frontend)

You need Node 24.

```sh
cd frontend
cp .env.example .env.local         # VITE_API_URL=http://localhost:8000
npm install
npm run dev                        # http://localhost:5173
```

After changing the API, regenerate the typed client: `npm run gen:api` (needs the backend's
`uv` environment). The generated `src/api/schema.d.ts` is committed.

### How offline logging works

Every set is saved on the phone (IndexedDB) first and queued in an outbox. The outbox sends
writes in order whenever it can: right after a write, when the connection returns, when the app
comes back to the foreground, and every 10 seconds while anything is waiting. Writes are PUTs
keyed by ids the phone generates, so sending one twice never creates a duplicate. A write the
server rejects for good is kept under Settings, never thrown away. The badge in the corner says
whether everything has reached the server.

### How targets are worked out

When a workout is completed, the API proposes a target for each exercise that has been done, with
a reason. Accept them all or change any of them; they show up in the gym either way.

- The engine is `backend/app/domain/progression.py`: pure functions, no database. All settings
  come from the program's `rules`.
- Targets are always worked out from the whole log. A corrected past session, a late report,
  a new week or a re-imported plan updates them the next time the plan is read
  (`backend/app/services/targets.py`).
- A target you set yourself stands until you next do that exercise.
- Ladder stages never change by themselves. The app offers a move; you confirm it.

### How rest and pain work

- **Rest** belongs to each exercise of a workout (`rest_seconds` in the plan package). Set it under
  **Plans** when you build the workout. An item that does not say gets 2 minutes; 0 means no timer.
- **Pains and injuries** is a log of its own, opened from Today or History: what it is, where, how bad,
  since when and until when. It works offline, and Claude can read it. It never changes a target.
- A plan can switch on a **pain rule** (`rules.pain_hold`), which holds one ladder's load after a pain
  score in the workout report. No plan has one by default, and the next-day question is asked only
  when the rule uses it.

### How plans are edited

Plans, workouts, ladders and rules are edited under **Plans**. The editor works on a draft of the
plan's package, kept on the device until it is saved. Saving goes through the same two steps as
importing a file (check and preview, then apply), so there is one set of rules for both.

- Workouts, slots and ladders keep their ids, so targets and history survive an edit.
- A new plan always gets an id of its own and never overwrites another one.
- Exercises belong to the library, not to a plan: editing one changes it everywhere.
- Past sessions are corrected under **History**. Targets follow the next time the plan is read.

### How meals work

- **Menu** shows a day's recipes in order, its totals against the targets, and its prep steps.
- The **shopping list** belongs to a meal plan. The menu, list and ticks also work offline: changes
  go through the same outbox as logged sets.
- **Rebuild from menu** adds up the week's ingredients (`backend/app/domain/shopping.py`), one line
  per item and unit. Units are never converted. Items you added or edited, and those from an
  imported list, are never changed; the list says when the menu uses more than they cover.
- An ingredient can name the item it is bought as (`shopping_item`), such as "Rice" as
  "Rice in bags".
- Recipes are a library shared by all meal plans: editing one changes it on every menu.
- Editing a meal plan never touches its shopping list. Importing a file over an existing plan does
  replace the hand-added items, and the preview says so.

### How Claude works with the app

The app never calls an AI itself. Claude reaches it in one of two ways, chosen under
**Settings > Claude**:

- **With the connector**, Claude uses the MCP server at `/mcp` (`backend/app/mcp_server.py`). It
  reads the log and saves targets as suggestions. **Analyze with Claude** opens Claude with the
  question filled in, and copies it too.
- **Without it**, the same button copies the workout, rules and targets as JSON. Paste that into
  Claude, then paste its answer back: the app checks it and shows the changes before you accept.

Claude's targets wait next to the current ones and change nothing in the gym until you accept them.
They may swap an exercise, for the next time only. Importing a plan through the connector does take
effect at once, so keep Claude's approval for that tool on.

To connect Claude, create a **Claude connector** token under Settings > Claude. It opens `/mcp` and
nothing else, and can be revoked at any time.

- **Claude Code**, also with a local server:

  ```sh
  claude mcp add --transport http plates http://localhost:8000/mcp \
    --header "Authorization: Bearer <token>"
  ```

- **Claude on the web, desktop and phone** needs the API on a public HTTPS address
  (see Deployment).
  Add a custom connector with `https://<api address>/mcp`, choose API key as the sign-in, and send
  the token as `Authorization: Bearer`.

There is no OAuth server, because Claude does not need one. ChatGPT does, and is planned for after
the public version.

`docs/ai-authoring-guide.md` is read from disk by the API (`AUTHORING_GUIDE` changes the path). A
test compares its field tables and examples with the code.

## Deployment

The API and PostgreSQL run on a server with Docker Compose, and the app is a static site on Vercel.
`<domain>` stands for a domain you own.

### 1. DNS

| Type | Name | Value |
|---|---|---|
| `A` | `api.<domain>` | the server's IPv4 address |
| `AAAA` | `api.<domain>` | its IPv6 address; leave this out if it has none |
| `CNAME` | `app.<domain>` | the target Vercel shows when you add the domain there |

Create the `api` record first: Caddy needs it to get the HTTPS certificate.

### 2. The API on the droplet

You need Docker with Compose v2, a clone of this repository, and ports 80 and 443 open.

```sh
cd plates-and-barbells/deploy
cp .env.example .env && chmod 600 .env      # then fill it in; every value is explained there
docker compose up -d --build --wait
curl https://api.<domain>/health            # {"status":"ok"}
```

The first start creates your user and imports both plans. Once you have signed in, clear
`INITIAL_PASSWORD` in `.env`.

- **Update:** push to `main`, then run `deploy/deploy.sh` on your computer. It builds the new version,
  backs up the database and restarts the API, which also runs migrations. `--force` repeats it
  without new commits. It uses the SSH host `dance-system` and the clone in `/home/deploy/plates`;
  set `SSH_TARGET` and `APP_DIR` for another server.
- **Logs:** `docker compose logs -f plates-api`
- **Change the password:** `docker compose exec plates-api python -m app.cli set-password <email>`
- **Change the email you sign in with:**
  `docker compose exec plates-api python -m app.cli set-email <current> <new>`

**If the server already has a web server on ports 80 and 443,** set `COMPOSE_PROFILES=` (empty) in
`.env` and point that server at `127.0.0.1:8000` (`API_PORT` changes the port). For nginx, inside
the HTTPS `server` block for `api.<domain>`:

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_buffering off;
    client_max_body_size 5m;
}
```

**If that web server is a container of another project,** it cannot reach `127.0.0.1` on the server.
Run `docker network create proxy` once, set `COMPOSE_PROFILES=` (empty) and
`COMPOSE_FILE=compose.yaml:compose.shared-proxy.yaml`, connect that container to the `proxy` network
too, and have it forward `api.<domain>` to `plates-api:8000`.

### 3. The app on Vercel

1. Import the repository and set **Root Directory** to `frontend`. `frontend/vercel.json` holds
   the rest.
2. Add the environment variable `VITE_API_URL` = `https://api.<domain>`. It is built into the site,
   so deploy again after changing it.
3. Under **Domains**, add `app.<domain>` and create the `CNAME` it shows.

The API accepts one browser address, `APP_ORIGIN` in `deploy/.env`. Preview deployments therefore
load but cannot sign in.

### 4. The phone

Open `https://app.<domain>`, sign in, and add it to the home screen from the browser's share or
menu button. Sign in again in the installed app if it asks: iPhones keep its storage separate.

### Backup and restore

Both are run by hand in `deploy/` on the server, while the app is running.

```sh
./backup.sh                                 # prints the file it wrote in deploy/backups/
./restore.sh backups/plates-<time>.dump     # asks first; replaces all current data
```

To run it every night and keep the last 14, add this to `crontab -e`:

```
45 2 * * * KEEP=14 <path to the clone>/deploy/backup.sh >> <path to the clone>/deploy/backups/backup.log 2>&1
```

A backup on the same server does not survive losing that server, so copy it elsewhere. `restore.sh`
backs up the current data first and loads the file next to the live database, so a damaged file
changes nothing. On a new server, do step 2 and then restore.

To move the data of a local setup to the server, create the file with
`pg_dump --format=custom --no-owner plates > local.dump`, copy it over and restore it.

## Checks

```sh
cd backend
uv run pytest                      # needs the plates_test database (or TEST_DATABASE_URL)
uv run ruff check . && uv run ruff format --check .

cd ../frontend
npm test && npm run lint && npm run typecheck
```

## Plan packages

Training plans and meal plans are exported and imported as JSON "plan packages".

| Endpoint | Purpose |
|---|---|
| `POST /packages/validate` | Step 1: check a package and preview what it would create or change |
| `POST /packages/import` | Step 2: apply it (validated again first) |
| `GET /programs/{id}/export`, `GET /meal-plans/{id}/export` | Export as a package |
| `GET /exports/history.csv` | Every logged set as CSV |
| `GET /schemas` | Links to the JSON Schemas (public, no login) |
| `GET /authoring-guide` | The guide for AI models (public, no login) |

Both endpoints accept `mode=update|copy` (what to do when the id already exists) and
`activate=true|false`. Version 1 packages are upgraded automatically; the current version is 2.
Importing never deletes logged sessions or sets, and never deletes exercises or recipes.
