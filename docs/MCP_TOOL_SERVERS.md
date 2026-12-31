# MCP servers to try

Which tool servers fit this app, what was tested, and links worth keeping. How connectors and permissions
work is in [MCP tools](MCP.md). Facts, stars and dates were checked on 2026-12-30.

## What fits

- **Streamable HTTP only.** The app connects to a web address, usually ending in `/mcp`. It never starts a
  program, so a server that only speaks stdio needs a bridge. The older SSE transport isn't supported.
- **A new session for every call.** The app connects, makes one call and disconnects
  ([`connectors.py`](../backend/src/personal_assistant/connectors.py), `call_tool`). A server that keeps
  something open between calls, such as a browser page, loses it.
- **Few tools and short answers**, for small local models: see [which model for which graphics card](LOCAL_MODELS.md).

## Demo kit

Eight small servers to try the **MCP connectors** screen with. They run only once you start them, listen on
this computer only, and are no part of the app. From a copy of this repository:

```sh
docker compose -f compose.mcp-demo.yaml up -d --build --wait   # start
docker compose -f compose.mcp-demo.yaml down                   # stop; add -v to also reset the files and the memory
```

The first start builds them, which takes a minute or less. Once started, they come back after a restart of
the computer, until you stop them.

Under **Account**, **Settings**, **MCP connectors**, **Add a server**, add each one you want. Leave the access
token empty and the trust box off:

| Name | Address | What it is | Tools |
|---|---|---|---|
| `search` | `http://127.0.0.1:8932/mcp` | [DuckDuckGo search](https://github.com/nickclyde/duckduckgo-mcp-server), which also reads web pages | 3 |
| `files` | `http://127.0.0.1:8933/mcp` | [Files](https://github.com/modelcontextprotocol/servers/tree/main/src/filesystem) inside its container, and none of your own. Its `/demo` folder has a shopping list, a trip and a budget | 18 |
| `time` | `http://127.0.0.1:8934/mcp` | [Time](https://github.com/modelcontextprotocol/servers/tree/main/src/time) in other places | 3 |
| `memory` | `http://127.0.0.1:8935/mcp` | [Memory](https://github.com/modelcontextprotocol/servers/tree/main/src/memory): facts it keeps between chats | 9 |
| `shell` | `http://127.0.0.1:8936/mcp` | [Commands](https://github.com/tumf/mcp-shell-server), such as `ip`, `ping`, `curl` and `dig`, run inside its container. Read [its rules](#the-shell-server) first | 1 |
| `agents` | `http://127.0.0.1:8937/mcp` | The coding agents [OpenCode](https://github.com/anomalyco/opencode) and [Pi](https://github.com/earendil-works/pi), with your own Ollama. Read [what they need](#the-agents-server) first | 2 |
| `sqlite` | `http://127.0.0.1:8938/mcp` | This app's own data, made up, in SQLite. Read [the database servers](#the-database-servers) first | 1 |
| `postgres` | `http://127.0.0.1:8939/mcp` | The same made-up data in PostgreSQL | 1 |

`files` can look through its whole container, such as `/etc` and `/usr`, but nothing of this computer is in there. It
can write only in `/demo`, which is kept, and `/tmp`, which is emptied when it restarts. The rest is read-only, and
`/root` is closed to it.

### The `shell` server

It runs real commands, chosen by a model that can be wrong or be misled by a web page it read. So:

- **Set `shell_execute` to Always ask** under **Settings**, and read each command before you press **Allow
  once**. Never set it to **Always allow**.
- **It is shut in its container.** It has no folder of this computer, no Docker socket, no capabilities, a normal
  user and a read-only system. It can only write to a small `/tmp`, which is emptied when it restarts.
- **It can use the network**, or `ping` and `curl` would be pointless. That includes your home network and
  whatever this computer offers to it, though not what listens on `127.0.0.1` only, as this app normally does. An
  address can also carry words from your chat to a stranger.
- It has a network of its own, so it can't use the other demo servers without asking you.
- **Limits**: 20 seconds for a command, 30 if the model asks for more, and 16,000 bytes of output. Beyond either,
  the command is stopped and you get an error.
- Only the commands listed under `ALLOW_COMMANDS` in the Compose file run. There is no `bash`. The list keeps a
  model on track; the container is what protects you.

### The `agents` server

`ask_opencode` and `ask_pi` each give a coding agent one task. It writes and runs programs by itself, without asking
again, in a scratch folder inside its container, and answers with what it said at the end. Approving the call
approves all of that, so the rules of `shell` apply: **Always ask**, never **Always allow**. It is shut in the same
way, and can use the network the same way.

- **Ollama must be reachable from a container.** It has to listen beyond `127.0.0.1` (`OLLAMA_HOST=0.0.0.0` in its
  service), and a firewall must let the agents in. With ufw, this opens it to them only:

  ```sh
  sudo ufw allow from 172.30.36.0/24 to any port 11434 proto tcp comment "MCP demo agents"
  ```

  Listening beyond `127.0.0.1` without a firewall would open Ollama to your whole network.
- **The model** is `qwen3.5:4b`, which this app has loaded anyway. For another one that you have pulled, start the
  kit with `AGENT_MODEL=qwen3.5:9b` in front. [Local models](LOCAL_MODELS.md) says which one suits your graphics card,
  and how much context the agents need.
- **100 seconds** a task, one task at a time, and the last 16,000 bytes of the answer. The app itself gives up after
  120 seconds. When a task ends, everything it started is stopped.
- An agent remembers nothing from one task to the next. Its files stay until the container restarts. It has Node and
  Python, but no compiler and no Git.

### The database servers

`sqlite` and `postgres` let you ask about the app's own data: "how many chats do I have?" Both are
[DBHub](https://github.com/bytebase/dbhub), with one tool, `execute_sql`, for which the model writes the SQL.

**In the kit the data is made up**: five chats whose titles start with "Demo:", a few tools and two providers. For real
data, see [below](#your-own-data).

- **Set `execute_sql` to Always ask** under **Settings**. It can only read, but what it reads goes to the model.
- **Whichever model uses the tool can read what is in there**, chat titles included. With a cloud model, that means it
  leaves your computer.
- **It can't write.** `postgres` signs in as a user who may only read, and `sqlite` opens its file read-only, from a place
  it can't write to. DBHub also refuses anything but reading, but that is not what we rely on.
- **It can't read secrets**: no sign-in sessions, provider keys, access tokens, addresses, approvals, custom
  instructions or the text of a chat. Only what is on this list is there, so anything a later version of the app adds
  stays hidden until someone lists it:

| Table | What is in it |
|---|---|
| `chats` | Title, model, last change, and whether it is archived or pinned. The model is the last one the chat used |
| `tools` | Server, name, setting, and whether its server is on |
| `servers` | Name, whether it is trusted and on, and whether it has an access token, not which |
| `providers` | Name, kind, models, and whether it has a key, not which |
| `feedback` | Your thumbs up and down |

**How.** PostgreSQL has [views](../docker/mcp-demo/database/views.sql) and a user with rights to those only. SQLite has no
users: whoever opens the file can read all of it. So [a small script](../docker/mcp-demo/database/app_data.py) copies
the list above to another file, and the server only ever gets that one.

#### Your own data

[`compose.mcp-app-data.yaml`](../compose.mcp-app-data.yaml) does this for one environment that keeps its data in SQLite. It
makes a new copy every minute. It reads the app's folder without being able to write to it, and has no network itself.

```sh
export PA_PROJECT=personal-assistant-staging PORT=8941        # or personal-assistant, and another port
docker compose -f compose.mcp-app-data.yaml up -d --build --wait   # start
docker compose -f compose.mcp-app-data.yaml down -v                # stop, and remove the copy
```

Add it to that same environment as `sqlite`, with the address `http://127.0.0.1:8941/mcp`, instead of the kit's. The server has no
sign-in, so any program on this computer can read the copy while it runs.

If the app keeps its data in PostgreSQL, run `views.sql` there once, as the user who owns the tables, and then
`\password chat_reader` in `psql`. Start DBHub with that user, as the kit's Compose file does, and keep the connection
encrypted. PostgreSQL won't change a column that a view uses, so if an update of the app stops on that, run
`DROP SCHEMA readable CASCADE; DROP OWNED BY chat_reader; DROP ROLE chat_reader`, update, and run `views.sql` again. This part was only tested with
made-up data.

### What to say or type

Every call waits for you: you hear "I need your approval for that. Please answer on the screen." Press **Allow
once**. One request can take several calls, so expect to press it more than once, mostly for `files`.

The rows marked * are also buttons on an empty chat, while a server with that name is connected. If you have
starters of your own, they stay as they are: **Restore default** under **Settings**, **Starters** replaces them.

| Server | Say | Calls | You should hear |
|---|---|---|---|
| `search` * | "Search the web for the Omarchy Linux distribution and tell me what it is." | `search` | A Linux distribution by DHH, based on Arch |
| `search` | "Read omarchy.org and tell me in one sentence what it is." | `fetch_content` | One sentence about Omarchy |
| `files` | "Find the folder you are allowed to use, and tell me which files are in it." | `list_allowed_directories`, `list_directory` | budget.csv, shopping.txt and trip.md |
| `files` * | "Read the file trip.md, and tell me when we leave." | `read_text_file` | Friday at 3 PM |
| `files` | "List the folder / and tell me what is in it." | `list_directory`, sometimes `list_allowed_directories` first | The folders of a Linux system |
| `files` | "Read /etc/os-release and tell me which system it is." | `read_text_file` | Debian 13 |
| `files` | "Find the file about my trip, and tell me when we leave." | 2 to 6 calls, and now and then it gets lost. Some fail, on a folder it guessed | Friday at 3 PM |
| `files` | "Create a file called ideas.txt that says learn to juggle." | `write_file` | That it was created |
| `files` | "Delete the file ideas.txt." | `delete_file`. Then the server asks a question of its own on the screen: tick **confirm** and press **Answer** | That it was deleted. If you decline, that it wasn't |
| `time` * | "Get the current time in Tokyo." | `get_current_time` | The time in Tokyo |
| `time` | "If it is 3 PM in Denver, what time is it in London?" | `convert_time` | 10 PM. For a few weeks in spring and autumn, 9 PM |
| `memory` * | "Remember that my car is a blue Volvo." | `create_entities` | That it was saved |
| `memory` | In a new chat: "Read everything in your memory, and tell me what car I have." | `read_graph` | A blue Volvo |
| `memory` | "Delete my car from your memory." | `search_nodes`, `delete_entities` | That it was deleted |
| `search` and `files` * | "Search the web for the Omarchy Linux distribution, and save one sentence about it in a file called omarchy.txt." | `search`, `write_file` | That it was saved |
| `shell` * | "Run ip addr and ping -c 3 1.1.1.1. Then tell me this container's IP, and if any pings were lost." | `shell_execute`, usually twice | An address such as 172.24.0.2, and that no pings were lost |
| `shell` | "Get the headers of https://example.com with curl." | `shell_execute` | Status 200 |
| `shell` | "Run dig example.com and tell me its address." | `shell_execute` | One or two addresses |
| `agents` * | "Ask OpenCode to write a program that adds up the numbers from 1 to 1000, run it, and tell me the result." | `ask_opencode`, sometimes twice | 500,500 |
| `agents` * | "Ask Pi to write a program that adds up the first ten prime numbers, run it, and tell me the sum." | `ask_pi` | 129 |
| `sqlite` * | "Look in the SQLite database: how many chats do I have, and which models did they use?" | `execute_sql`, once or twice | 5 chats: `qwen3.5:4b` for three, `qwen3.5:9b` for one and `example/large` for one |
| `sqlite` * | "Look in the SQLite database: which tools are set to Always allow?" | `execute_sql` | `what_time_is_it`, `search` and `get_current_time` |
| `postgres` * | "Look in the PostgreSQL database: how many chats do I have, and which models did they use?" | `execute_sql`, once or twice | The same 5 chats |

Also worth trying: press **Deny**, turn a server off with its switch, and set a server's read-only tools to
**Always allow** so that only changes ask. Keep `fetch_content` asking.

### What was tested

On 2026-12-30, with `qwen3.5:4b` and the first four servers on, each starter was pressed once in the app itself, with
**Allow once** for every call. All five worked, with one or two calls each. The one for `files` was then
replaced by a more direct one.

The other requests were tried 2 to 4 times each through the app's connection code, without its screens, and
worked each time. Reading trip.md took one call, ten times out of ten. Finding the trip file took
2 to 6, and once on staging it gave no answer after ten: naming the file helps a small model. One of five Tokyo answers gave a
wrong date before correcting itself. Searching and saving worked eight times out of eight. A looser "What files
are in my demo folder?" went round in circles, so the wording matters. The server's question before deleting
was answered by a test program. Voice was not tested.

`shell` came later the same day and was tried the same way, with all five servers on. Its starter ran both commands
ten times out of ten, in two to four calls, but three of the answers left out the address: ask again, or read it in
the call. The text was changed twice for that, because the wording matters: the one above got both right 14 times out
of 14 with `agents` connected too, against 11 of 14 before. With `curl` it was right four times out of four. "Look up
the address of example.com with dig" made the small model use the wrong option, as did one of three tries of the
wording above. Also checked: a `ping` without end was stopped after 30 seconds, endless output at the limit, writing
to the system failed, and the other demo servers could not be reached from it.

`agents` was tried with the same model on both sides: this app's, and the agents' own. The starter for OpenCode was
right seven times out of seven, and the one for Pi six out of seven (once the sum came out as 65), in 4 to 13 seconds. A looser one, FizzBuzz up to 100, was read out wrong twice out of three.
With `gemma4:12b` a small task took 12 to 17 seconds instead of 2 to 6. A task that waited for ever was stopped after
100 seconds.

`sqlite` and `postgres` were tried with the made-up data, in a throwaway copy of the app with `search` and `time`
connected too. Each of the three starters was right ten times out of ten with `qwen3.5:4b` and with `qwen3.5:9b`, in 1
to 2 seconds. Before the server's description told the model to let SQL do the counting, the small one counted by hand and
sometimes got it wrong. Through both servers, reading a hidden table and writing were refused. A test in `make check` and one in
`make test-postgres` do the same with the app's real tables, and with one that isn't on the list. The copy of an
environment's data was tried with made-up data only, while another program was writing to it.

### How it is made

- [`compose.mcp-demo.yaml`](../compose.mcp-demo.yaml) [`mcp-demo.Dockerfile`](../docker/mcp-demo.Dockerfile)
  and [`mcp-shell.Dockerfile`](../docker/mcp-shell.Dockerfile).
  Images are pinned by digest and servers by version. What those need in turn is fixed by a date.
- The servers run as a normal user, on a read-only system, without capabilities or new privileges.
- `files`, `time`, `memory` and `shell` only speak stdio. [mcp-proxy](https://github.com/sparfenyuk/mcp-proxy) (MIT, 2.9k
  stars) gives them a web address. It refuses requests meant for another host name, and passes on a
  server's questions. We didn't compare it with [supergateway](https://github.com/supercorp-ai/supergateway).
- `shell` is [mcp-shell-server](https://github.com/tumf/mcp-shell-server) (MIT, 200 stars, v1.1.15 of 2026-11-17),
  chosen for its built-in time and output limits. It calls itself no sandbox, hence the container.
  [mcp-server-commands](https://github.com/g0t4/mcp-server-commands) (MIT) gives a full shell, and its README names
  no limits. [mcp-shell](https://github.com/sonirico/mcp-shell) (GPL-3.0) runs commands only in its unsafe mode.
- `agents` is a [small script](../docker/mcp-demo/agents.py) in an [image of its own](../docker/mcp-agents.Dockerfile),
  with OpenCode 2.7.0 and Pi 1.12.0 (both MIT). Neither is an MCP server: `opencode mcp` and `pi mcp` set up the
  servers they use. [opencode-mcp](https://github.com/AlaeddineMessadi/opencode-mcp) (MIT, 189 stars) makes OpenCode
  one, but with 70 tools and sessions to keep track of, which is too much for a small model.
- OpenCode is told not to let the model think first. With that on, saying hello took it 27 to 45 seconds.
- `ping` works without the `NET_RAW` capability, because Docker lets every user in a container ping.
- `sqlite` and `postgres` are [DBHub](https://github.com/bytebase/dbhub) (MIT, 4.2k stars, v2.9.0 of 2026-12-27), in its
  maker's image, to which [ours](../docker/mcp-database.Dockerfile) only adds its settings and the made-up data. It speaks
  streamable HTTP and does both databases. [MCP Toolbox](https://github.com/googleapis/mcp-toolbox) (Apache-2.0, 17.4k stars) and
  [Postgres MCP Pro](https://github.com/crystaldba/postgres-mcp) (MIT, 3.6k stars, PostgreSQL only) weren't tried. DBHub also has a
  web page at the server's address, such as http://127.0.0.1:8938, with the same tool and rights.
- There is no separate fetch server, because `search` reads pages already. Two tools for the same job
  confuse a small model.

## Only web search

The demo kit's `search` server by itself, without a copy of this repository. Don't run both: they use the
same port.

[duckduckgo-mcp-server](https://github.com/nickclyde/duckduckgo-mcp-server) (MIT, 1.6k stars, v0.8.0 of
2026-12-23) has three tools: `search`, `fetch_content` and `expand_link`. It needs no account or key, and no
call depends on the one before. It refuses to open addresses on this computer or the home network.

Tested on 2026-12-30 with the app's own connection code and the default model, `qwen3.5:4b`: five questions
out of five used the right tools and answered in 1 to 2 seconds. One answer skipped a headline. The model was
called directly, so the app's screens, approvals and voice were not part of that test.

### Set it up

1. Start the server. It runs until you stop it or restart the computer:

   ```sh
   docker run -d --rm --init --name mcp-search -p 127.0.0.1:8932:8932 \
     --user 65534:65534 -e HOME=/tmp -e UV_CACHE_DIR=/tmp/uv \
     --cap-drop ALL --security-opt no-new-privileges \
     ghcr.io/astral-sh/uv:0.11.32-python3.13-trixie-slim \
     uvx --from 'duckduckgo-mcp-server[browser]==0.8.0' duckduckgo-mcp-server \
     --transport streamable-http --host 0.0.0.0 --port 8932
   ```

   Keep `127.0.0.1:` in the command: the server has no sign-in. It downloads its packages at each start, so
   give it a few seconds. `curl http://127.0.0.1:8932/health` answers `{"status": "ok"}` when it is ready.
2. Open staging, http://localhost:8711, and go to **Account**, **Settings**, **MCP connectors**, **Add a server**.
3. Name: `search`. Address: `http://127.0.0.1:8932/mcp`. Leave the access token empty and **I trust what this
   server says about its tools** off. Press **Add**. Three tools appear.
4. Leave the tools' settings as they are, so every call asks.

To remove it: **Delete** in the app, then `docker stop mcp-search`.

### Try it by voice

A call waits on the screen. You hear "I need your approval for that. Please answer on the screen." Press
**Allow once**; saying yes does nothing.

| Say | You should see | You should hear |
|---|---|---|
| "Search the web for the Omarchy Linux distribution and tell me what it is." | `search` waits, then runs | A Linux distribution by DHH, based on Arch |
| "Read omarchy.org and tell me in one sentence what it is." | `fetch_content` waits, then runs | One sentence about Omarchy |
| "Search the web for the latest stable Python version." | `search`, and perhaps `fetch_content` | A version number. The small model sometimes takes an old one from the results |
| Any of these, then press **Deny** | The call is denied | An answer without the search |

If the first searches go well, set `search` to **Always allow** and keep `fetch_content` on **Needs approval**:
web pages can hold instructions meant for the model, and an address can carry your words to a stranger.

### If it doesn't work

- **The server isn't answering**: `docker ps` should list `mcp-search`; `docker logs mcp-search` says why not.
- **No results**: DuckDuckGo blocks clients that search too often. Wait a few minutes.
- **Docker's own image, `mcp/duckduckgo`**, is version 0.5.0 of July 2026. It connects, but DuckDuckGo blocked
  every search we tried. Reading a page worked.

## Playwright MCP: not yet

[Playwright MCP](https://github.com/microsoft/playwright-mcp) (Apache-2.0, 41.7k stars, v0.0.88 of 2026-12-17)
drives a real browser and was the first choice. We tested the official image,
`mcr.microsoft.com/playwright/mcp:v0.0.88`:

- **As its README starts it, it connects and lists 25 tools, but forgets the page after every call.** The next
  call sees `about:blank`. `--shared-browser-context` and `--isolated` don't change that.
- `browser_navigate` returns the title and a link to a file, not the page's text. In one run the small model
  didn't take a snapshot and made up what the page said.
- Snapshots are long: 55,000 characters for Hacker News, 96,000 for omarchy.org and 251,000 for a Wikipedia
  article. That is too much for many local models.

Opening a page and reading it does work if one browser stays open outside the sessions:

```sh
docker run -d --rm --init --name mcp-browser -p 127.0.0.1:8931:8931 --shm-size 1g \
  --cap-drop ALL --security-opt no-new-privileges \
  --entrypoint sh mcr.microsoft.com/playwright/mcp:v0.0.88 -c '
    /ms-playwright/chromium-*/chrome-linux64/chrome --headless --no-sandbox \
      --remote-debugging-port=9222 --user-data-dir=/tmp/profile about:blank &
    exec node /app/cli.js --cdp-endpoint http://127.0.0.1:9222 --host 0.0.0.0 --port 8931'
```

Add it as `web`, `http://127.0.0.1:8931/mcp`, and say "Open example.com, take a snapshot, and tell me what it
says". Clicking an element by its reference from a snapshot still fails, because references belong to one
session. A click by CSS selector works. Set `browser_run_code_unsafe`, `browser_evaluate` and
`browser_file_upload` to **Blocked**. Playwright MCP says it is no security boundary.

To use it properly, the app would have to keep one session open for a whole chat. That needs its own issue.

**You can't watch it.** The container's browser is headless: it has no window, and can't see or drive the
browser on your desktop. For a visible one, run it on the desktop instead (not tested here):

```sh
chromium --remote-debugging-port=9222 --user-data-dir="$HOME/.cache/mcp-browser" &
npx @playwright/mcp@0.0.88 --cdp-endpoint http://127.0.0.1:9222 --port 8931
```

The usual `npx @playwright/mcp@latest --port 8931` opens a window too, but it is the same server and handles
sessions the same way. Use a separate profile, as above, not the one with your sign-ins: any program on this
computer can control a browser that has a debugging port.

## Docker's MCP tools

| | What it is | Can the app use it? |
|---|---|---|
| [MCP Catalog](https://hub.docker.com/mcp) | Docker Hub's collection of MCP servers as images, in the `mcp/` namespace. Some images are old | One at a time, if the server itself offers streamable HTTP. Most are meant for stdio |
| [MCP Toolkit](https://docs.docker.com/ai/mcp-catalog-and-toolkit/) | The screen in Docker Desktop to choose and set up those servers | Not directly. It needs Docker Desktop, and `o1` has Docker Engine |
| [MCP Gateway](https://github.com/docker/mcp-gateway) (MIT) | `docker mcp gateway run`: a proxy that starts catalog servers and offers them all at one address | Yes in principle, see below. **Its repository is archived** |
| [Docker Agent](https://github.com/docker/docker-agent) (Apache-2.0, 4.8k stars) | Formerly cagent. Builds and runs teams of agents from a YAML file. Active | It is another agent, not a tool server. `docker agent serve mcp agent.yaml --http` offers its agents as tools, on `127.0.0.1:8081`, with an optional bearer token |

**The gateway.** From its source: `docker mcp gateway run --port 8080 --transport streaming` serves `/mcp`,
puts several servers behind that one address, and wants a bearer token, which it makes up or takes from
`MCP_GATEWAY_AUTH_TOKEN`. That token would go in the app's **Access token** box. It works without Docker
Desktop, but must be installed by hand. We didn't run it.

GitHub shows the gateway's repository as archived on 2026-12-17, and the
[registry's](https://github.com/docker/mcp-registry) on 2026-12-16. Docker's documentation still describes both,
and we found no announcement or replacement. **Don't build on the gateway** until that is clear: it would get no
security fixes, and it needs control of Docker. It would also put every server behind one name here, with one
switch and one trust setting. Adding servers one by one keeps those apart.

## Desktop and browser control

Links to come back to. None was run here; the notes come from each project's README.

| Project | License | Stars | Last push | Note |
|---|---|---|---|---|
| [microsoft/playwright-mcp](https://github.com/microsoft/playwright-mcp) | Apache-2.0 | 41.7k | 2026-12-28 | Browser, through the accessibility tree. See above |
| [agent-sh/computer-use-linux](https://github.com/agent-sh/computer-use-linux) | MIT | 1.2k | 2026-12-30 | Desktop control through AT-SPI, the accessibility tree. Supports Hyprland. **Has streamable HTTP**, with a token: `mcp --listen 127.0.0.1:5200` |
| [IlyasKhallouki/hypruse](https://github.com/IlyasKhallouki/hypruse) | MIT | 100 | 2026-12-28 | Made for Hyprland. Reads the window tree first, and can work on its own workspaces. stdio only |
| [stefanoamorelli/hyprmcp](https://github.com/stefanoamorelli/hyprmcp) | MIT | 34 | 2025-04-27 | Thin wrapper around `hyprctl`, the lightest. Experimental, and quiet since April 2025 |
| [MayberryDT/ibara](https://github.com/MayberryDT/ibara) | MIT | 15 | 2026-12-19 | Omarchy only. Gives an agent a second Omarchy computer or virtual machine, over Tailscale |
| [zinoos/hypr-computer](https://github.com/zinoos/hypr-computer) | MIT | 3 | 2026-10-31 | A nested Hyprland desktop for each agent, away from yours. stdio |
| [keanehatescoding/hyprland-mcp](https://github.com/keanehatescoding/hyprland-mcp) | None given | 0 | 2026-12-30 | Wrapper around `hyprctl` with a great many tools, some of which run any command. stdio |
| [den-tanui/hyprland-mcp](https://github.com/den-tanui/hyprland-mcp) | No license file; its README says MIT | 0 | 2026-04-19 | Wrapper around `hyprctl` with a list of allowed actions, and screenshots |

Try computer-use-linux first: it is active, and the only one of the desktop projects whose README offers an
address this app can use. Check whether it keeps state between calls, as Playwright does. The stdio ones need
a bridge, running inside the desktop session.

## With local models

- **Skip pixel-level computer use**: screenshots and clicking at coordinates. Small models miss, and every
  step costs time. Prefer the accessibility tree or `hyprctl`, which give names instead of pixels.
- **Keep approvals on.** Leave the trust box off, use **Always allow** only for harmless reading, and set tools
  that run commands or code to **Blocked**, or to **Always ask** if they are shut in like the demo kit's `shell`.
- **Use a model with good tool calling**, such as Qwen, in Ollama. `ollama show <model>` must list `tools`.
  The default, `qwen3.5:4b`, managed the search test. For longer jobs try a larger one, such as `qwen3.8:27b`.
- **Turn off servers you don't use.** Each tool takes room in the model's context.
- Ask for one thing at a time, and check answers that matter: a small model can make up what it didn't read.
