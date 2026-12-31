# MCP tools

The assistant uses tools through [MCP](https://modelcontextprotocol.io) servers. One is built in: a
clock. Add yours under **Account**, **Settings**, **MCP connectors**, **Add a server**: a short name, and the web address,
which usually ends in `/mcp`. The app never starts programs, so a server must already be running.
[Servers to try](MCP_TOOL_SERVERS.md) has a demo kit: six small servers and what to ask them.

| The server | What to do |
|---|---|
| needs nothing | Nothing |
| asks for a sign-in | Press **Sign in**. Its own page sends you back |
| gave you an access token | Paste it when you add the server. It is encrypted, and sent only to `https`, or to this computer |

The screen has a box for each server. Open it to see its tools. The switch turns a server off and keeps its
tools' settings. **Delete** forgets them too. Built-in servers can also be turned off, deleted and added back.

## What a tool may do

| Setting | Meaning |
|---|---|
| Always allow | It runs |
| Needs approval | It asks, and you can choose to always allow it |
| Always ask | It asks every time |
| Blocked | It never runs |

- Set a whole server, a group of its tools at once, or each tool by itself. A group whose tools differ
  says Mixed.
- **Unconfirmed tools** are treated as tools that make changes: the server didn't say what they do, or it
  says they only read and you haven't said that you trust it.
- New tools ask, until you have looked at them.
- **I trust what this server says about its tools** changes that: the tools it calls read-only run
  without asking, and its others count as looked at. The risk is that a server writes this about itself.
  A careless or dishonest one could call a tool read-only that changes, sends or deletes something.
- A server can also ask you a question of its own while a tool runs. No setting stops that.
- If a tool changes, it asks again.
- An approval is for one exact call and expires. Nothing said aloud can give one.
- A tool's answer can hold instructions from someone else. Read the details before you allow a call.
- Many tools slow down a small model and can confuse it. Turn off servers you don't use.

## Try a test server

[MCP Everything](https://github.com/modelcontextprotocol/servers/tree/main/src/everything) is the MCP
project's own test server. Its image on Docker Hub was too old when we looked in December 2026, so
build it:

```sh
git clone --depth 1 -b v2.10.0 https://github.com/modelcontextprotocol/servers.git
docker build -f servers/src/everything/Dockerfile -t mcp-everything:v2.10.0 servers
docker run -d --name mcp-everything -p 127.0.0.1:3001:3001 --cap-drop ALL mcp-everything:v2.10.0 streamableHttp
```

Add it as `everything`, with the address `http://127.0.0.1:3001/mcp`, and ask "Use get-sum to add 2
and 3". Keep `127.0.0.1:` in the command: the server has no sign-in.
