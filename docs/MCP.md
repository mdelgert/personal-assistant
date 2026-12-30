# MCP tools

The assistant uses tools through [MCP](https://modelcontextprotocol.io) servers. One is built in: a
clock. Add yours under **Account**, **Tools**, **Add a server**: a short name, and the web address,
which usually ends in `/mcp`. The app never starts programs, so a server must already be running.

| The server | What to do |
|---|---|
| needs nothing | Nothing |
| asks for a sign-in | Press **Sign in**. Its own page sends you back |
| gave you an access token | Paste it when you add the server. It is encrypted, and sent only to `https`, or to this computer |

The switch beside a server turns it off without forgetting its tools' settings.

## What a tool may do

| Setting | Meaning |
|---|---|
| Always allow | It runs |
| Needs approval | It asks, and you can choose to always allow it |
| Always ask | It asks every time |
| Blocked | It never runs |

- New tools ask, until you have looked at them. If you say that you trust a server when you add it,
  the tools it calls read-only run at once.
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
