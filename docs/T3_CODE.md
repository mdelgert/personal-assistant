# Connect T3 Code

[T3 Code](https://github.com/pingdotgg/t3code) has an MCP server, so the assistant can tell you which
coding threads are running, read what an agent answered, or send one a message.

1. In T3 Code, open **Settings**, **Sharing & access** and copy the **MCP URL**. Or run `t3 mcp url`.
2. In the assistant, open **Account**, **Settings**, **MCP connectors**,
   **Add a server**. Name it `t3` and paste the address.
3. Press **Sign in to t3**. T3's page asks what the assistant may do. Start with **Read only**.
4. Ask "What are my latest T3 threads?"

T3 allows a sign-in at `http://127.0.0.1` or `http://localhost` when both run on one computer, or
at an `https` address.

- With more than **Read only**, a call that you approve can start an agent that changes files.
- T3 has many tools. If a small model gets confused, choose a larger one for that chat, or turn off
  `t3` while you don't need it.

This is how T3's own guide describes it; the app has not been tested with T3 Code yet.
