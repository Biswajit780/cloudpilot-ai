# CloudPilot AI Frontend

The frontend is a React application built with Vite and served in the
Docker Compose deployment by Nginx.

## Requirements

- Node.js 26
- npm (included with Node.js)

## Install dependencies

From the repository root:

```bash
cd frontend
npm ci
```

## Development

```bash
npm run dev
```

Vite prints the local development URL when the server starts. The development
server is intended for local development, not production hosting.

## Quality checks

```bash
npm run lint
npm run build
```

The production build is written to `dist/`.

## Docker deployment

From the repository root:

```bash
sudo docker compose build frontend
sudo docker compose up -d frontend
sudo docker compose ps
```

The production frontend is served by Nginx on `http://127.0.0.1:8080`.
