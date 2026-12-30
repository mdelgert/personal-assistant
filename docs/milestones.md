# Milestones

Each ends with a demo and Matthew's go-ahead. The issues are on
[GitHub](https://github.com/mdelgert/personal-assistant/milestones).

| | Milestone | Done when |
|---|---|---|
| M0 | Setup | The repository guards are proven |
| M1a | Chat | Sign in, stream a reply and reload it. Staging runs, then Matthew triggers the first production deploy, with a tested restore |
| M1b | Permission core, layers 1-3 | The full settings-and-modes grid passes with one real MCP server; choices survive a restart; forged approvals fail; the eval baseline is saved; Auto stays off until its checker passes |
| M2 | Images and models | Paste an image, switch models, manage and fully delete chats |
| M3 | Full connectors | Several servers, OAuth, images, structured results and progress; tokens survive a restart |
| M4 | Offline | Works without internet |
| M5 | Voice | Speech starts before the text finishes; interrupting saves only what was heard; voice follows the same permissions |
| M6 | Server questions, layer 4 | Both flows work alongside layers 1-3 |

- **M1b includes a basic MCP client:** one server, tool listing and text results. No OAuth, images or
  progress.
- **After M1a:** run a small, disposable voice experiment to check real audio speed. Its code isn't
  merged. Also ask Matthew about two parallel coding agents.
- **Domain names, HTTPS and a proxy** are a later, optional item outside these milestones.
- **M6 can move earlier** if a connector Matthew needs depends on server questions.
