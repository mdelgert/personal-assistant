# MCP servers to try

Which tool servers fit this app, what was tested, and links worth keeping. How connectors and permissions
work is in [MCP tools](MCP.md). Facts, stars and dates were checked on 2026-12-30.

## What fits

- **Streamable HTTP only.** The app connects to a web address, usually ending in `/mcp`. It never starts a
  program, so a server that only speaks stdio needs a bridge. The older SSE transport isn't supported.
- **A new session for every call.** The app connects, makes one call and disconnects
  ([`connectors.py`](../backend/src/personal_assistant/connectors.py), `call_tool`). A server that keeps
  something open between calls, such as a browser page, loses it.
- **Few tools and short answers**, for small local models.

## Start here: web search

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
| "Search the web for the latest stable Python version." | `search`, and perhaps `fetch_content` | A version number |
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
  that run commands or code to **Blocked**.
- **Use a model with good tool calling**, such as Qwen, in Ollama. `ollama show <model>` must list `tools`.
  The default, `qwen3.5:4b`, managed the search test. For longer jobs try a larger one, such as `qwen3.8:27b`.
- **Turn off servers you don't use.** Each tool takes room in the model's context.
- Ask for one thing at a time, and check answers that matter: a small model can make up what it didn't read.
