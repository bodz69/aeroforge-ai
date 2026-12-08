# AeroForge systemd user services

The units use the application checkout at `/opt/aeroforge/app`, the Python
environment at `/opt/aeroforge/venv`, and the data directory configured in
`worker.env`. Run setup as the service user on `aeroforge-server`.

From the application checkout, initialize or migrate the database before starting
the worker and watchdog.

```sh
cd /opt/aeroforge/app
/opt/aeroforge/venv/bin/python -m aeroforge.ops init --data-dir /opt/aeroforge/data
```

Create `~/.config/aeroforge/worker.env` with these settings for the server
deployment. Both the worker and watchdog read this file.

```ini
AEROFORGE_DATA_DIR=/opt/aeroforge/data
AEROFORGE_WORKER_HANDLER=aeroforge.workers.uav_experiments:handle
AEROFORGE_OLLAMA_URL=http://127.0.0.1:11434
AEROFORGE_SIM_HOST=aeroforge-sim
AEROFORGE_SIM_ROOT=/opt/aeroforge
```

The SSH executor defaults to `aeroforge-server` when `AEROFORGE_SIM_HOST` is
unset. On the server, configure the service user's `aeroforge-sim` SSH alias
to connect to `127.0.0.1`. The recorded deployment uses a key restricted to
loopback. `AEROFORGE_SIM_ROOT` is the absolute remote root and defaults to
`/opt/aeroforge`. [Deployment record](../../STATUS.md)

Install the units and enable the worker and watchdog timer.

```sh
mkdir -p ~/.config/systemd/user
cp deploy/systemd/aeroforge-worker.service deploy/systemd/aeroforge-watchdog.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now aeroforge-worker.service aeroforge-watchdog.timer
```
