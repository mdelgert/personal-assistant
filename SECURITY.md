# Security

Report a vulnerability privately with
[GitHub's form](https://github.com/mdelgert/personal-assistant/security/advisories/new).
Please don't open a public issue, and don't include real chats, keys or passwords.

Only the latest commit on `main` is supported. One person maintains this in their spare time, so
there is no promised response time.

The app is for one person on one computer. It listens on `127.0.0.1` only, unless
its owner [opens it to other devices](docs/REMOTE_ACCESS.md), which needs a password. Without a password,
everyone who can use that computer is its owner; that is by design. What we would like to hear about:
a tool that runs without the approval its settings ask for, another website or computer reaching the
app, a way past the sign-in, and keys or chats that leak into logs, pages or backups.
