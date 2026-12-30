# Windows

**Not tested on Windows yet.** The app is a Linux container, so it runs in WSL 2, the part of
Windows that runs Linux.

In PowerShell, this makes an Ubuntu of its own and installs everything there. It asks first:

```powershell
irm https://raw.githubusercontent.com/mdelgert/personal-assistant/main/scripts/get-windows.ps1 | iex
```

To remove it with all its chats: `wsl --unregister personal-assistant`, and delete the shortcut on
the desktop.

## By hand

1. In PowerShell: `wsl --install`, then restart Windows.
2. In the Ubuntu it installs, install [Docker Engine](https://docs.docker.com/engine/install/ubuntu/)
   and [Ollama](https://ollama.com/download/linux).
3. In Ubuntu, run the [install command](../README.md#install).
4. Open http://localhost:8710 in your browser on Windows.

## Other programs on Windows

`localhost` inside the app means that Ubuntu, so an Ollama or MCP server that runs on Windows itself
isn't reached at `127.0.0.1`, unless WSL uses mirrored networking.
