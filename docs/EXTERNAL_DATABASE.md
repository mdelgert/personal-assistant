# An external database

**In short:** SQLite stays the default, and nobody has to run a database. For Matthew's homelab, use **PostgreSQL 18.7**
in a small Debian VM on Proxmox, turned on with one setting, `DATABASE_URL`. Back it up to the Synology with pgBackRest.

Versions and facts were checked on 2026-12-30. To set it up, follow [Staging, step by step](#staging-step-by-step).
Production can't use it yet: see [Building it](#building-it).

## How the app stores data today

Everything is in one Docker volume per environment, mounted at `/data`.

| File | Holds | Written by | In the app's backups |
|---|---|---|---|
| `app.db` | Settings, model services, MCP servers, tool settings, approvals, ratings, sign-in sessions | The app | Yes |
| `conversations.db` | Chats, with their pictures and text files | Pydantic AI's Harness | Yes |
| `provider-keys.key` | The key that encrypts model service keys and MCP tokens in `app.db` | The app | No, on purpose |
| `server-sign-ins/`, `server-sign-ins.key` | OAuth sign-ins to MCP servers, encrypted, and their key | The MCP library | No, on purpose |
| `speech/`, `gpu-cache/`, `test-notes.json` | Downloads and test data | The app | No. They can be made again |
| `backups/` | Copies of the two databases | The app | |

- **There was no ORM and no layer between.** The app wrote about 30 SQL statements for Python's own `sqlite3`, and nine,
  later ten, numbered SQL files changed the tables. The chats go through the Harness's `ConversationStore`, which is a
  layer: the same library has a PostgreSQL version of it.
- **The browser keeps no chats.** assistant-ui asks the server for the list and the messages. Only preferences of that
  one device, such as the voice, are in the browser.
- **What tied it to SQLite:** `INSERT OR REPLACE`, `?` for values, yes or no saved as 0 or 1, `STRICT` tables,
  `PRAGMA user_version`, and backups that copy files.

## Which database

| | Fits this app | Two computers | License | Verdict |
|---|---|---|---|---|
| **PostgreSQL 18.7** | The Harness has a chat store for it. SQLAlchemy and Alembic know it best | Yes, it is made for it | PostgreSQL License | **Recommended** |
| SQLite on a network drive | No change needed | **No.** See below | Public domain | Never |
| SQLite here, copied by [Litestream](https://litestream.io) 0.5.21 | No change needed | A copy only: the data still lives on the test box | Apache-2.0 | Good if you never want a VM |
| libSQL server (`sqld`) 0.24.32 | No Harness store. Its Python client is from September 2025 | Yes | MIT | No: no server release since February 2025. Its maker now works on a rewrite, still a prerelease (0.9.0) |
| MariaDB 12.3.4 LTS | No Harness store, so we would write and maintain one | Yes | GPL-2.0 | Works, but costs more for nothing extra |
| MongoDB | The Harness has a store, but the app's own tables would need a second way of saving | Yes | SSPL, not free software | No |

**Why not a network drive.** SQLite's own documentation says that its write-ahead log, which the app uses,
["does not work over a network filesystem"](https://www.sqlite.org/wal.html), because the programs that share it must
share memory. Without that log it still depends on file locks and flushes that network drives
[do not promise](https://www.sqlite.org/useovernet.html). The usual result is a damaged database, found late.

**Why 18.7 and not 19.0.** 19.0 came out on 2026-11-19 and has had no fixes yet. 18 gets fixes until November 2030.
From 2027 there is a small release every second month: the next is on
[2027-02-11](https://www.postgresql.org/developer/roadmap/).

## How the app supports both

**SQLAlchemy 2.1 Core, not its ORM, with Alembic.** One description of the tables, in Python, serves both databases.

| Way | For | Against |
|---|---|---|
| **SQLAlchemy Core and Alembic** (chosen) | One set of queries and migrations. It handles values, yes or no, and a pool of connections. Well known | Four small packages. All queries were rewritten once |
| SQLAlchemy ORM | Less code when many objects refer to each other | These are nine small tables that don't. The ORM would only add hidden queries |
| A thin layer of our own | No new packages | Every migration written twice, and more SQL quirks to know by heart with each new query |
| The ORM's or Core's async side | Fits an async server | The app already runs these short queries in worker threads. Async would change every caller, permissions included, for no gain with one owner |

**The driver is [pg8000](https://github.com/tlocke/pg8000) 1.31.8** (BSD-3-Clause), for the app and the chats. It is
plain Python and brings no other libraries. `psycopg` is faster and better known, but its ready-made package bundles a
dozen C libraries, whose licenses would all have to be checked and shipped. With one owner, the speed doesn't matter.

### What differs, and what to do

| Topic | SQLite | PostgreSQL | Rule here |
|---|---|---|---|
| Add or replace | `INSERT OR REPLACE` | `ON CONFLICT` | Use `put()` in `database.py` |
| Yes or no | 0 or 1 | `boolean` | A `Boolean` column, and `.is_(False)` in queries |
| Time | No type for it | `timestamptz` | Seconds since 1970, in a `Double` column. `REAL` is too coarse in PostgreSQL |
| JSON | Text | `jsonb` | JSON as `Text`. The app never searches inside it |
| Order of text | By bytes | By language | Make the database with the `C.UTF-8` order, so both agree |
| The character NUL in text | Allowed | Refused | JSON writes it as `\u0000`, which is fine in a `Text` column, not in `jsonb` |
| Full-text search | FTS5 | `tsvector` | Not used. If it comes, it needs its own code for each |
| Changing a table | Mostly by copying it | `ALTER` | Alembic's batch mode, which does the right thing on each |
| Undoing a failed change | Works | Works | Each update is one transaction |

### How CI tests both

`make check` runs every backend test with SQLite and no network, as before. `make test-postgres` runs the same tests
with PostgreSQL. It starts the official `postgres` image, pinned by version and digest, and shares that container's empty
network, so nothing can be reached from outside. It is the same on your computer and in CI. The image is pulled from its
maker and never published by us.

### The published image, from start to end

`make test-external IMAGE=ghcr.io/mdelgert/personal-assistant:<commit>` tries a published image with PostgreSQL 18.7, in
throwaway containers. It needs Ollama and takes about four minutes. It isn't part of CI, which has no real model. It checks:

- the tables are made in an empty database, over checked TLS;
- signing in, a chat with a real model, a tool, a rating and a question that waits for the owner;
- after a restart: the same chats, ratings, settings, tool permissions and waiting question, which can then be allowed;
- a `pg_dump` restored into a new PostgreSQL has the same rows in every table, and the app works with it while the
  first one is off;
- the data moved to SQLite, on to PostgreSQL and back, with the same chats and settings after each step and a new
  message in between;
- all the browser tests. These need answers that are always the same, so there the model is made up.

`compose.external-test.yaml` has the containers. It never touches staging or production.

## The VM

A VM, not a container (LXC): Proxmox itself [recommends one](https://pve.proxmox.com/pve-docs/chapter-pct.html) where
isolation and live migration matter, and mounting the NAS is simpler. An unprivileged LXC with 1 GB also works, if every
watt counts. The difference at rest is small, and no new hardware is needed.

| | |
|---|---|
| Proxmox VE | 9.3. Version 8 has had no updates since August 2026 |
| Guest | Debian 13.8, minimal, with `qemu-guest-agent` and `unattended-upgrades` |
| CPU and memory | 2 cores of type `host`, 2 GB, ballooning off |
| Disk | 32 GB **on the Proxmox host's own SSD**, VirtIO SCSI, discard on. Not on the NAS: a restart of the NAS would stop the database |
| Network | A fixed address in the UniFi console, and a DNS name such as `db.home.example` |
| Start | At boot, before anything that needs it |
| Packages | `postgresql-18` 18.7-1.pgdg13+5 and `pgbackrest` 2.60.2-1.pgdg13+1, from [PostgreSQL's own Debian repository](https://wiki.postgresql.org/wiki/Apt) |

That is generous. Staging's databases are under 4 MB today.

Settings to change in `postgresql.conf`: `shared_buffers = 512MB`, `listen_addresses` with the VM's own address,
`ssl_min_protocol_version = 'TLSv1.3'`, and the archive settings [below](#backups). Leave `fsync`, `full_page_writes` and
`synchronous_commit` on: they are what survives a power cut.

### One database and one user for each environment

```sql
-- As postgres. Repeat for pa_production with another password.
CREATE ROLE pa_staging LOGIN PASSWORD '...' CONNECTION LIMIT 20;
CREATE DATABASE pa_staging OWNER pa_staging TEMPLATE template0
  ENCODING 'UTF8' LOCALE_PROVIDER builtin BUILTIN_LOCALE 'C.UTF-8';
REVOKE ALL ON DATABASE pa_staging FROM PUBLIC;
```

Neither user can open the other's database. `openssl rand -hex 32` makes a good password, with no characters that a web
address would need to escape.

### Only the app's computer gets in

- `pg_hba.conf` lists exactly who may connect, and only encrypted. Remove the other `host` lines:

  ```text
  hostssl  pa_staging     pa_staging     192.168.1.20/32  scram-sha-256
  hostssl  pa_production  pa_production  192.168.1.20/32  scram-sha-256
  ```

- In the Proxmox firewall, allow port 5432 only from that address, and SSH only from your own computer.
- Never forward the port in UniFi. A separate VLAN is fine, but not needed.

### Encryption

The app always checks the server's certificate and name. A small certificate authority of your own is enough:

```bash
# On your own computer. Keep ca.key there: whoever has it can pose as the database.
openssl req -x509 -newkey rsa:3072 -nodes -days 3650 -subj "/CN=Home database CA" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" -keyout ca.key -out ca.crt
openssl req -newkey rsa:3072 -nodes -subj "/CN=db.home.example" -keyout server.key -out server.csr
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 3650 \
  -extfile <(echo "subjectAltName=DNS:db.home.example") -out server.crt
```

`server.crt` and `server.key` go to the VM (`ssl_cert_file`, `ssl_key_file`; the key belongs to `postgres`, mode 600).
`ca.crt` goes to the app's computer. A certificate from Let's Encrypt works too, and then the app needs no file.

## Settings

| `DATABASE_URL` | The app uses |
|---|---|
| Not set | SQLite in `/data`, as always |
| `postgresql://pa_staging:PASSWORD@db.home.example/pa_staging?sslrootcert=/database/ca.crt` | That database, over checked TLS |
| The same without `sslrootcert` | The same, for a certificate that every computer trusts |
| With `?sslmode=disable` | No encryption. Only for a database on the same computer |

It holds a password, so it belongs in the environment's private file, next to the password hash, never in the
repository. Two things stay in `/data` in both cases: **the two keys** and the MCP sign-ins. If the volume is lost, enter
the keys of model services again and sign in to the MCP servers again. Chats and settings are not affected.

**If the database can't be reached** when the app starts, the app waits a minute for it, then gives up and starts over.
While it runs, it answers with an error until the database is back. That is the price of an external database: the app
now needs the VM, the network and its own computer. SQLite needs only the last one.

## Staging, step by step

The examples use `db.home.example` for the VM's name, 192.168.1.30 for its address and 192.168.1.20 for the app's
computer. Use your own. These commands were tried on a clean Debian 13.8.

**1. On the VM**, made as [above](#the-vm), as root:

```bash
apt update && apt install -y openssl ca-certificates postgresql-common
/usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y
apt install -y postgresql-18=18.7-1.pgdg13+5 pgbackrest=2.60.2-1.pgdg13+1
```

**2. On your own computer**, make the three certificate files as in [Encryption](#encryption). Copy `server.crt` and
`server.key` to the VM. There, in the folder with those two:

```bash
install -o postgres -g postgres -m 600 server.crt server.key /etc/postgresql/18/main/
cat >/etc/postgresql/18/main/conf.d/personal-assistant.conf <<'END'
listen_addresses = 'localhost,192.168.1.30'
shared_buffers = 512MB
ssl_min_protocol_version = 'TLSv1.3'
ssl_cert_file = '/etc/postgresql/18/main/server.crt'
ssl_key_file = '/etc/postgresql/18/main/server.key'
END
sed -i '/^host/d' /etc/postgresql/18/main/pg_hba.conf
echo 'hostssl  pa_staging  pa_staging  192.168.1.20/32  scram-sha-256' >>/etc/postgresql/18/main/pg_hba.conf
systemctl restart postgresql@18-main
```

**3. Still on the VM**, run `openssl rand -hex 32` for a password, then `su postgres -c psql` and in it:

```sql
CREATE ROLE pa_staging LOGIN CONNECTION LIMIT 20;
CREATE DATABASE pa_staging OWNER pa_staging TEMPLATE template0
  ENCODING 'UTF8' LOCALE_PROVIDER builtin BUILTIN_LOCALE 'C.UTF-8';
REVOKE ALL ON DATABASE pa_staging FROM PUBLIC;
\password pa_staging
```

The last line asks for the password, so it isn't kept in a history or a log.

**4. On the app's computer**, in the repository's folder that the staging timer uses:

```bash
git pull --ff-only   # scripts/deploy.sh must be the version that knows DATABASE_URL
install -D -m 644 ca.crt ~/.config/personal-assistant/database/staging/ca.crt
openssl s_client -starttls postgres -connect db.home.example:5432 -verify_hostname db.home.example \
  -CAfile ~/.config/personal-assistant/database/staging/ca.crt </dev/null 2>/dev/null | grep 'Verify return code'
```

It must say `Verify return code: 0 (ok)`. Nothing has changed for the app so far.

**5. Turn it on.** Add this line to `~/.config/personal-assistant/staging.env` with an editor, then restart:

```text
DATABASE_URL=postgresql://pa_staging:PASSWORD@db.home.example/pa_staging?sslrootcert=/database/ca.crt
```

```bash
scripts/deploy.sh staging restart
```

It should end with "staging: runs with its current settings". The password for signing in is the same. Chats and settings
start empty, so sign in again. To bring them along, use [migrate-db](#moving-the-data) instead of this step. On the VM, `su postgres -c "psql pa_staging -c '\dt'"` lists the app's tables.

**To go back**, remove the line and restart the same way. The chats and settings from before are there again.

**While it is on**, `scripts/deploy.sh` makes no backup before an update, and says so. If a new version fails, the
version before it comes back and the database stays as it is. A new version may already have changed its tables, so that
only works because the app's migrations add things and don't take them away. For anything worse, use the backups below.

## Backups

With an external database the app makes no backups of its own. These are on the VM:

| What | How | Saves you from |
|---|---|---|
| **pgBackRest** to the first Synology, over NFS, encrypted. Full each Sunday, changes each night, kept 4 weeks | `repo1-path`, `repo1-cipher-type=aes-256-cbc`, `repo1-retention-full=4` | A lost VM or disk |
| **WAL archive**, all the time, to the same place | `archive_mode = on`, `archive_command = 'pgbackrest --stanza=main archive-push %p'`, `archive_timeout = 15min` | A mistake: go back to any minute. At most 15 minutes are lost |
| **`pg_dump`** of each database, each night, kept 14 days | `pg_dump -Fc pa_production > ...` | Wanting only one database back, or moving to a newer PostgreSQL |
| **The second Synology** gets a copy | Snapshot Replication or Hyper Backup | A lost NAS |
| **The VM itself**, each week | Proxmox's own backup | Setting it up again |

- Set `archive-async=y` and `archive-push-queue-max=4GiB`. If the NAS is off for long, pgBackRest then gives up on the
  archive before the VM's disk is full and the database stops. The next full backup starts a new, complete archive.
- **Going back in time restores the whole server, both environments.** To bring back only one, restore to a second VM,
  then move that database over with `pg_dump` and `pg_restore`.
- Keep pgBackRest's passphrase somewhere other than the VM and the NAS.
- **Try a restore before you rely on it**, then every few months.
- The DS918+ is old. DSM 7.3 gets
  [updates until October 2027](https://kb.synology.com/en-me/WP/Software_Life_Cycle_Policy/2) and critical fixes for a
  year more. Whether DS918+ gets a newer one could not be confirmed.

pgBackRest was [declared unmaintained in April 2026 and then rescued](https://pigsty.io/docs/pgbackrest/news/) by several
companies in May. It has had regular releases since, the latest on 2026-12-21. If that changes, Barman 3.21.1 (GPL-3.0)
does the same job.

## Moving the data

Start with SQLite, and move up later or never. One command copies everything and then uses the other database: all chats
with their pictures, settings, model services, MCP servers, tool permissions, ratings, waiting approvals and sign-ins.

```bash
scripts/deploy.sh staging migrate-db --to postgresql   # asks for the address, the same as for DATABASE_URL
scripts/deploy.sh staging migrate-db --to sqlite       # the way back
```

First do steps 1 to 4 of [Staging, step by step](#staging-step-by-step). The app is off while it copies, for seconds with
a small database. You can also give the address itself instead of `postgresql`, but then your shell remembers the password.

- **The old database is only read.** To undo a move, change the `DATABASE_URL` line back and run
  `scripts/deploy.sh staging restart`. What was said since the move is then only in the other one.
- **It compares before it switches:** the rows of every table and the messages of every chat, and it opens each chat. If
  anything is different or fails, the app starts again with the database it had.
- **A target with data is refused.** That includes going back to SQLite, where the data from before the move still is. Add
  `--force` to replace it. The command says what it replaces, and first saves it as an ordinary backup in `/data/backups`.
  In PostgreSQL all of it is one transaction; SQLite's files are swapped only once the new ones are finished.
- After `--to sqlite`, the address stays in the settings file as a comment.
- **Production can't do this yet.**
- The keys and the MCP sign-ins stay in `/data`, where both use them. Nothing has to be entered again.

Without `scripts/deploy.sh`: stop the app, then run `python -m personal_assistant.move_data` in its image, with the same
volume and settings. It explains itself. Then change `DATABASE_URL`.

## Building it

| Step | What | Estimate | State |
|---|---|---|---|
| A | This document ([#231](https://github.com/mdelgert/personal-assistant/issues/231)) | | Done |
| B | SQLAlchemy and Alembic, still only SQLite. The first migration is the tables as they are ([#232](https://github.com/mdelgert/personal-assistant/issues/232)) | 700 lines | Done ([#237](https://github.com/mdelgert/personal-assistant/pull/237)) |
| C | `DATABASE_URL`, the chats in PostgreSQL, tests on both in CI ([#233](https://github.com/mdelgert/personal-assistant/issues/233)) | 700 lines | Done |
| D | Deploying with it: the certificate, no backup of files that aren't used, exact steps for staging ([#234](https://github.com/mdelgert/personal-assistant/issues/234)) | 350 lines | Done |

Each step works by itself, so stopping after any of them is safe. Moving the data came later
([#245](https://github.com/mdelgert/personal-assistant/issues/245)). Not planned: the MCP sign-ins and the keys in the
database, switching in Settings while the app runs, and production on an external database, which first needs a backup that `scripts/deploy.sh` can
make and check.
