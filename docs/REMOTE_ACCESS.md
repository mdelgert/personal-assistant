# Use it from your phone

The app listens on its own computer only. To open it from a phone or another computer, choose one:

| Way | Good for |
|---|---|
| [Tailscale Serve](#tailscale-serve) | The easier one. HTTPS without a domain name, an open port or a firewall rule |
| [Your own reverse proxy](#your-own-reverse-proxy) | You already have a domain name and a proxy, such as Nginx Proxy Manager |

**Voice needs HTTPS.** Browsers only give a page the microphone over HTTPS or on `localhost`. Over plain
`http://` on your network you can type and read, but not talk, and your password crosses the network
unencrypted.

**Whoever signs in is the owner**, with every chat, tool and setting. The app refuses to start with another
name or an open port but no password. After five wrong passwords, each further try waits 30 seconds, for
everyone. That slows guessing of a short password but doesn't stop it, so use a long one if anyone outside your
home can reach the page.

The commands below are for the two environments that [`scripts/setup-environment.sh`](setup.md) makes:
`staging` (port 8711) or `production` (port 8710). They restart the app and undo the change if it doesn't start.
For the installer or `docker run`, see [Other installations](#other-installations).

## Your own reverse proxy

The proxy ends HTTPS and passes plain HTTP to the app. In this example it is another computer:

| Placeholder | Is |
|---|---|
| `pa.example.com` | The name you open on the phone. Your DNS points it at the proxy |
| `<proxy-ip>` | The proxy's address on your network, such as `192.168.1.5` |
| `<app-ip>` | The address of the computer that runs the app, such as `192.168.1.40` |
| `<port>` | `8711` for staging, `8710` for production |

**Before you start**, you need:

- The app running and healthy on its own computer: `curl http://127.0.0.1:<port>/api/health` answers `"status":"ok"`.
- A proxy that is already running, with a certificate for the name. On a home network, a wildcard
  certificate from a DNS challenge needs no port open to the internet.
- DNS on your network that answers the name with `<proxy-ip>`, not with `<app-ip>`.
- **Addresses that stay the same.** Reserve a DHCP lease for the app's computer and for the proxy, usually in the
  router's settings. The proxy forwards to `<app-ip>`, and the firewall and the app trust `<proxy-ip>`, so either
  one changing breaks access. `ip -4 addr` shows this computer's address.
- `ufw`, or another firewall, turned on. If you use SSH, allow it before you turn the firewall on.

Do steps 1 to 4 once for each environment, each with its own name, port and proxy host.

**1. A password.** It is typed twice and not shown. Only its hash is saved.

```sh
scripts/setup-environment.sh staging --set-password
```

**2. The firewall**, on the app's computer. Do this before step 3 opens the port. Allow only the proxy:

```sh
sudo ufw allow from <proxy-ip> to any port <port> proto tcp
sudo ufw status verbose    # must say "Status: active" and "deny (incoming)"
```

To take the rule out again, put `delete` after `ufw`: `sudo ufw delete allow from ...`.

**3. The name and the proxy.** This restarts the app, and refuses if there is no password yet.

```sh
scripts/setup-environment.sh staging --remote pa.example.com <proxy-ip>
```

It writes these lines to `~/.config/personal-assistant/<environment>.env`, and leaves the others alone:

```
UVICORN_HOST=0.0.0.0
PA_ALLOWED_HOSTS=pa.example.com
FORWARDED_ALLOW_IPS=<proxy-ip>
```

`UVICORN_HOST` is where the app listens. `PA_ALLOWED_HOSTS` is what it may be called, besides `localhost`; put
commas between several. `FORWARDED_ALLOW_IPS` is who may say that a request came over HTTPS. Never use `*`.
`scripts/setup-environment.sh staging --local` takes all three out again.

**4. The proxy.** Serve the app at the root of a name, not under a path.

In **Nginx Proxy Manager**, add a proxy host:

| Tab | Setting |
|---|---|
| Details | Domain name `pa.example.com`, scheme `http`, forward to `<app-ip>`, port `<port>` |
| Details | **Websockets Support** on (voice needs it), **Cache Assets** off |
| Details | Access List: one that allows only your network, see below |
| SSL | A certificate for the name, and **Force SSL** on |

It passes on the name and the HTTPS header by itself.

In plain **nginx**, inside the `server` block that has the certificate:

```nginx
location / {
    proxy_pass http://<app-ip>:<port>;
    proxy_http_version 1.1;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $remote_addr;
    # Voice is a web socket.
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection $connection_upgrade;
    proxy_read_timeout 1h;
    # Attached files and pictures.
    client_max_body_size 100m;
}
```

`$connection_upgrade` needs this once, outside the `server` block:

```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}
```

**5. Keep it on your network.** If your proxy also serves the internet, so would this name. In Nginx Proxy
Manager, make an **Access List** with your network, such as `192.168.1.0/24`, under **Access** as *allow*, and
choose it in the proxy host. Leave its user names empty: the app has its own sign-in. In plain nginx, add
`allow 192.168.1.0/24;` and `deny all;` to the `location`.

**6. Check it.** On the app's computer:

```sh
ss -ltn | grep <port>                       # 0.0.0.0:<port>, not 127.0.0.1:<port>
sudo ufw status | grep <port>               # ALLOW, from <proxy-ip> only
getent hosts pa.example.com                 # <proxy-ip>
curl -H 'Host: pa.example.com' http://127.0.0.1:<port>/api/health    # not "Unknown host"
curl https://pa.example.com/api/health      # through the proxy: "status":"ok" and "sign_in":true
```

The last one gets `403` if the proxy's access list leaves out this computer. Then open `https://pa.example.com`
on the phone, sign in, send a message and try voice.

### If it doesn't work

Run the checks above in order. The first one that fails is the one to fix.

| What you see | Likely cause |
|---|---|
| `502`, `504` or it hangs | The proxy can't reach the app. The next three rows say why |
| ... and `ss` shows `127.0.0.1:<port>` | The app still listens on its own computer only. Do step 3. A proxy host and a firewall rule don't change this |
| ... and `ufw status` has no rule for the port | The firewall drops the proxy's requests, which shows as a long wait, then `504` (after 90 seconds in Nginx Proxy Manager). Do step 2 |
| ... and both are right | The proxy host has the wrong address, port or scheme. It must be `http`, and `<app-ip>` must still be this computer's address |
| The name isn't found, or opens something else | DNS doesn't answer with `<proxy-ip>`. The phone may use other DNS, such as mobile data, a VPN or private DNS |
| A certificate warning | The proxy host has no certificate for this name |
| `--remote` says there is no password | Do step 1 first |
| "Unknown host" | The name isn't in `PA_ALLOWED_HOSTS`, or the proxy doesn't pass it on |
| "Requests from another site are refused" when you sign in | `FORWARDED_ALLOW_IPS` isn't the address the proxy connects from, or `X-Forwarded-Proto` is missing |
| `403` from the proxy itself | Its access list doesn't include your phone |
| Everything works but voice | Websockets Support is off |

## Tailscale Serve

[Tailscale](https://tailscale.com) connects your own devices, wherever they are. Its Serve feature gives the app
an HTTPS address that only they can open. You need Tailscale on this computer and on the phone, with HTTPS
certificates turned on in its admin console.

```sh
scripts/setup-environment.sh staging --set-password
scripts/setup-environment.sh staging --remote <computer>.<tailnet>.ts.net 127.0.0.1
sudo tailscale serve --bg http://127.0.0.1:8711
tailscale serve status     # shows the address to open
```

The proxy is this computer itself, so the app goes on listening on `127.0.0.1` only. Don't use
`tailscale funnel`: that opens the address to the whole internet. These steps follow Tailscale's documentation
and haven't been tried with this app yet.

## Only on your network, without HTTPS

This is enough for typing. Allow your devices in the firewall, and use the app computer's own address as the name:

```sh
scripts/setup-environment.sh staging --remote <app-ip> <app-ip>
```

Then open `http://<app-ip>:8711`.

## Other installations

Give the container [a password](DOCKER.md#a-password), and the three lines from step 3 with `-e`. The
installer has no option for this yet.
