# CloudPilot AI

CloudPilot AI is a self-hosted infrastructure monitoring and operations
intelligence platform. It combines host monitoring, infrastructure discovery,
incident analysis, forecasting, and operational visibility in one interface.

## Features

- Host resource and availability monitoring.
- Infrastructure inventory, relationships, topology, and change visibility.
- Network monitoring, diagnostics, and root-cause analysis.
- Docker container discovery and resource telemetry.
- Incident management, correlation, risk assessment, and recommendations.
- Resource forecasting, early-warning alerts, and fleet capacity intelligence.
- Observability and backup health monitoring.
- Role-based access control with Super Admin, Owner, User, and group permissions.
- Multi-factor authentication, recovery codes, session security, and audit events.
- SQLite backup verification and recovery support.

CloudPilot does not automatically remediate infrastructure.

## Architecture

- Backend: Python, FastAPI, SQLite.
- Frontend: React and Vite, served in production by Nginx.
- Host monitoring: systemd-managed Python agent.
- Container telemetry: restricted systemd Docker collector and timer.
- Deployment: Docker Compose.

## Requirements

- Ubuntu Linux host.
- Docker Engine and Docker Compose plugin.
- Python 3.14 for the host agent.
- Git.
- Sufficient disk space for application data and database backups.

## Installation

Clone the repository:

```bash
git clone https://github.com/Biswajit780/cloudpilot-ai.git
cd cloudpilot-ai
```

Follow the complete installation and configuration instructions in
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Development

Backend tests:

```bash
source venv/bin/activate
pytest -q
```

Frontend checks:

```bash
cd frontend
npm ci
npm run lint
npm run build
```

## Local access

- Frontend: http://127.0.0.1:8080
- API: http://127.0.0.1:8000
- API health: http://127.0.0.1:8000/health

## Security

- Configure strong, unique administrator credentials and secrets.
- Preserve the MFA encryption key after enrolling accounts.
- Keep .env and agent environment files private.
- Use HTTPS and set CP_COOKIE_SECURE=true before exposing the application through HTTPS.
- Review docs/DEPLOYMENT.md before deploying outside localhost.

## Project status

Version: 0.1.0
Status: Release preparation

CloudPilot AI is under active development. Review the deployment guide and
verify the environment before production use.
