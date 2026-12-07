# Deployment (Rozi's server)

Live URL: **https://rozi.tail7d5bfc.ts.net:10000/reservation**

| Piece | Value |
|---|---|
| Server | Ubuntu 24.04, home network behind NAT, reached over Tailscale |
| App | Chainlit on `127.0.0.1:8020`, root path `/reservation`, run by a systemd **user** unit (no sudo) |
| Public HTTPS | Tailscale Funnel, port 10000, path `/reservation` (port 10000 `/` belongs to another app) |
| Code | `~/projects/active/harbor-reservation-assistant` (clone of the private GitHub repo) |
| Data | SQLite in `data/` there; synthetic, no backup; the reset command is the recovery |
| Secrets | `.env` there (mode 600), never committed. Separate DeepSeek key with a small prepaid balance |
| Tracing | `LANGSMITH_TRACING=false`, forced by the unit file as well |

## First install

```bash
cd ~/projects/active
git clone git@github.com:rozi-bb/harbor-reservation-assistant.git
cd harbor-reservation-assistant
~/.local/bin/uv sync --frozen --no-dev
sed 's/^LANGSMITH_TRACING=.*/LANGSMITH_TRACING=false/' .env.example > .env && chmod 600 .env
# Rozi: edit .env and set DEEPSEEK_API_KEY (server-only key)
~/.local/bin/uv run --frozen --no-dev python -m agent.store reset

mkdir -p ~/.config/systemd/user
cp deploy/reservation-assistant.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now reservation-assistant

# Use `tailscale funnel`, not `tailscale serve`: `serve` on port 10000 turns
# Funnel off for the whole port, which also hides the other app on `/`.
tailscale funnel --bg --https=10000 --set-path=/reservation http://127.0.0.1:8020/reservation
```

User lingering must be on (`loginctl show-user $USER -p Linger` → `Linger=yes`) so the service runs without a login session.

## Release (update to the latest `main`)

```bash
cd ~/projects/active/harbor-reservation-assistant
git pull --ff-only
~/.local/bin/uv sync --frozen --no-dev
~/.local/bin/uv run --frozen --no-dev python -m agent.store reset   # wipes bookings and conversations
cp deploy/reservation-assistant.service ~/.config/systemd/user/ && systemctl --user daemon-reload
systemctl --user restart reservation-assistant
```

## Check and operate

| What | Command |
|---|---|
| Status | `systemctl --user status reservation-assistant` |
| Logs (no message text is logged) | `journalctl --user -u reservation-assistant -n 50` |
| Local health | `curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8020/reservation/` → `200` |
| Funnel routes | `tailscale funnel status` |
| Reset demo data | the `agent.store reset` command above, then restart |
| Take the app offline | `tailscale funnel --https=10000 --set-path=/reservation off` |

## Cost and abuse limits

- The DeepSeek prepaid balance is the hard money cap.
- `service.run_turn` refuses long messages and threads over the turn cap before any LLM call.
- All reviewers share one database, so booking IDs keep increasing until the next reset.
