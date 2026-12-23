# CloudPilot AI - Deployment and Recovery

## Architecture

CloudPilot AI runs with Docker Compose:

- API: FastAPI on 127.0.0.1:8000.
- Frontend: React production build served by Nginx on 127.0.0.1:8080.
- Host agent: systemd service named cloudpilot-agent.

The host agent monitors Ubuntu and sends metrics to the API.

Persistent application data is stored in ./data.
Application logs are stored in ./logs.

Both directories are mounted into the API container.

## Resource limits

| Service | Memory | CPU |
|---|---:|---:|
| API | 1 GiB | 1.5 cores |
| Frontend | 256 MiB | 0.5 core |

These are maximum resource limits, not reserved allocations.

## Start and stop

Start or rebuild:

    cd ~/cloudpilot-ai
    sudo docker compose up -d --build

Check containers:

    sudo docker compose ps

View logs:

    sudo docker compose logs --tail=100 api frontend

Stop containers:

    sudo docker compose stop

Start existing containers:

    sudo docker compose start

## Automatic backups

The API runs an automatic SQLite backup scheduler.

- Checks for a backup when the API starts.
- Creates a backup if none exists or the latest is at least 24 hours old.
- Uses SQLite's online backup API.
- Verifies database integrity and foreign keys.
- Retains the seven newest automatic backups.
- Retries failed backup cycles after five minutes.

Automatic backups are stored in:

    data/backups/

Automatic backup filenames begin with:

    cloudpilot_auto_

Manually created backups are not included in automatic pruning.

Database row-retention cleanup is not automatically scheduled.

## Verify backups

List automatic backups:

    ls -lh data/backups/cloudpilot_auto_*.sqlite3

Check backup scheduler logs:

    sudo docker compose logs api | grep -i backup

## Host startup and recovery

Docker containers use the unless-stopped restart policy.

The host agent is managed by systemd and starts automatically:

    sudo systemctl status cloudpilot-agent

Check Docker:

    sudo systemctl status docker

After a host reboot:

    sudo docker compose ps
    sudo systemctl status cloudpilot-agent

If a container has exited:

    cd ~/cloudpilot-ai
    sudo docker compose up -d

Note: Docker restart policies restart containers after process exits.
A health check reporting unhealthy does not, by itself, restart a running
container. Inspect logs and restart a persistently unhealthy service.

## Database restore procedure

Restoring a database requires stopping application processes first.

1. Stop the host agent:

       sudo systemctl stop cloudpilot-agent

2. Stop application containers:

       cd ~/cloudpilot-ai
       sudo docker compose stop api frontend

3. Identify the backup:

       ls -lh data/backups/

4. Restore using the existing backup manager from the project virtualenv.
   Replace BACKUP_FILE with the exact backup filename:

       source venv/bin/activate

       python3 -c "from src.api.backup_manager import restore_backup; print(restore_backup('data/backups/BACKUP_FILE', application_stopped=True))"

5. Start the application:

       sudo docker compose up -d

6. Restart the host agent:

       sudo systemctl start cloudpilot-agent

7. Verify:

       sudo docker compose ps
       sudo systemctl status cloudpilot-agent

The restore manager first creates a safety backup of the current database.
It verifies the selected backup and verifies the restored database.

Do not delete the safety backup until the application has been checked.

## Important security notes

- Keep .env private and do not commit it.
- Keep Docker ports bound to loopback unless a deliberate secure
  reverse-proxy deployment is configured.
- For HTTPS deployments, configure secure cookies and the correct
  allowed origins.
- Preserve data/ and data/backups/ when updating application code.
- Do not run destructive cleanup or delete backups without checking
  the recovery requirements.

## Host agent installation

The host agent runs as a dedicated systemd service under the normal application user.

Create its private environment directory and file:

```bash
mkdir -p ~/.config/cloudpilot
chmod 700 ~/.config/cloudpilot
nano ~/.config/cloudpilot/agent.env
chmod 600 ~/.config/cloudpilot/agent.env
```

Configure CP_AGENT_TOKEN with the same value used by the API and set CP_API_URL to the API address.

The systemd service must use the following settings, adjusted for the installing username and repository path:

```ini
[Unit]
Description=CloudPilot AI Host Monitoring Agent
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=simple
User=vboxuser
Group=vboxuser
WorkingDirectory=/home/vboxuser/cloudpilot-ai
Environment=PYTHONUNBUFFERED=1
ExecStart=/bin/bash -c "source /home/vboxuser/.config/cloudpilot/agent.env && exec /home/vboxuser/cloudpilot-ai/venv/bin/python -m src.agent.server_agent"
Restart=always
RestartSec=5
NoNewPrivileges=true
ProtectSystem=full
ProtectHome=false

[Install]
WantedBy=multi-user.target
```

Enable and verify the service:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now cloudpilot-agent
sudo systemctl status cloudpilot-agent --no-pager
sudo journalctl -u cloudpilot-agent -n 50 --no-pager
```

## Docker collector installation

The restricted Docker collector runs as a root-owned oneshot systemd service. Its timer invokes it periodically.

Install the collector script:

```bash
sudo install -o root -g root -m 755 scripts/cloudpilot-docker-collector.py /usr/local/sbin/cloudpilot-docker-collector.py
```

Create `/etc/systemd/system/cloudpilot-docker-collector.service` with:

```ini
[Unit]
Description=CloudPilot restricted Docker metrics collector
After=docker.service
Requires=docker.service

[Service]
Type=oneshot
User=root
ExecStart=/usr/bin/python3 /usr/local/sbin/cloudpilot-docker-collector.py
NoNewPrivileges=true
ProtectSystem=full
ProtectHome=true
PrivateTmp=true
```

Create `/etc/systemd/system/cloudpilot-docker-collector.timer` with:

```ini
[Unit]
Description=Collect CloudPilot Docker metrics periodically

[Timer]
OnBootSec=15s
OnUnitActiveSec=30s
AccuracySec=5s
Unit=cloudpilot-docker-collector.service

[Install]
WantedBy=timers.target
```

Enable and verify the collector timer:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now cloudpilot-docker-collector.timer
sudo systemctl status cloudpilot-docker-collector.timer --no-pager
sudo systemctl status cloudpilot-docker-collector.service --no-pager
```

The collector writes container telemetry to `/run/cloudpilot/containers.json`. The output must be readable by the host monitoring agent.

## Fresh installation

### Prerequisites

- Ubuntu Linux
- Git
- Docker Engine and Docker Compose plugin
- Python 3.14 with venv support
- Node.js 26 and npm for frontend development

### Clone and prepare

```bash
git clone https://github.com/Biswajit780/cloudpilot-ai.git
cd cloudpilot-ai
python3.14 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Initial environment configuration

Create the environment file only if one does not already exist:

```bash
if [ ! -f .env ]; then cp .env.example .env; fi
chmod 600 .env
```

Generate unique application secrets:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
python -c "from getpass import getpass; from pwdlib import PasswordHash; print(PasswordHash.recommended().hash(getpass(\"Administrator password: \")))"
```

Configure CP_ADMIN_USERNAME, CP_ADMIN_PASSWORD_HASH, CP_JWT_SECRET, CP_AGENT_TOKEN, CP_MFA_ENCRYPTION_KEY, CP_COOKIE_SECURE, and CP_ALLOWED_ORIGINS in .env.

The agent environment file must use the same CP_AGENT_TOKEN as the API.
Preserve the MFA encryption key after enrolling accounts. Never replace it during an ordinary update.

### Initial application startup

```bash
sudo docker compose config --quiet
sudo docker compose up -d --build
sudo docker compose ps
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8080/health
```

Open http://127.0.0.1:8080 to access CloudPilot AI.
