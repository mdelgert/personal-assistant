# Windows

**Not tested on Windows yet.** The app is a Linux container, so it runs in WSL 2, the part of
Windows that runs Linux.

1. In PowerShell: `wsl --install`, then restart Windows.
2. In the Ubuntu it installs, install [Docker Engine](https://docs.docker.com/engine/install/ubuntu/)
   and [Ollama](https://ollama.com/download/linux).
3. In Ubuntu, run the [install command](../README.md#install).
4. Open http://localhost:8710 in your browser on Windows.

`localhost` inside the app means that Ubuntu, so an Ollama or MCP server that runs on Windows itself
isn't reached at `127.0.0.1`, unless WSL uses mirrored networking.
