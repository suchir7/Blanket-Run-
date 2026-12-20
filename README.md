# Blanket Run

### Winter relief, coordinated from donation to doorstep.

Blanket Run helps community teams verify winter supplies, respond to shelter
needs, and coordinate accountable volunteer deliveries.

> **Project status:** Local-first MVP complete · GitHub Pages/AWS staging prepared, not deployed

## What it does

| For | Workflows |
| --- | --- |
| **Coordinators** | Verify donations, track stock, review shelter access, allocate supplies, monitor pickups, and inspect activity. |
| **Shelters** | Request supplies, update needs, follow request progress, and confirm delivered quantities. |
| **Volunteers** | Browse and claim pickups, update delivery progress, and report operational issues. |

The workflow connects the handoffs:

**Verified donation → available inventory → shelter request → allocation → volunteer delivery → shelter confirmation**

The request assistant extracts a draft from plain text for human review; it
does not submit requests automatically.

## Run locally

### Requirements

- Python 3.11 or newer
- Node.js 20 or newer and npm

### 1. Start the API

From the repository root, open a terminal:

```powershell
cd backend
python app.py create-admin
python app.py
```

The first command interactively creates the coordinator account. Run it once;
the second command starts the API at `http://localhost:8000`.

### 2. Start the web app

Open a second terminal from the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL (usually `http://localhost:5173`). Volunteers can sign up
directly. Shelter accounts need coordinator approval from **Access requests**.
Coordinator accounts are created by an administrator, not through public
signup.

For the deployed AWS staging app, `backend/bootstrap_admin.py` creates the
first coordinator. To add another coordinator, run it with
`--allow-additional` after setting the staging AWS environment variables; it
prompts for the new coordinator's details in the terminal.

## Verify

Run the backend tests:

```powershell
cd backend
python -m unittest -v test_app.py
```

Build and type-check the frontend:

```powershell
cd frontend
npm run build
```

The backend tests cover authentication and authorization, shelter approval,
inventory and request workflows, concurrent pickup claims, delivery state
changes, and request parsing. See the [local development guide](docs/local-development.md)
for the full workflow and troubleshooting steps.

## Architecture and data boundaries

The local application consists of a React, Vite, and TypeScript frontend and a
Python HTTP API. The API persists local accounts and operational data in
`backend/data.json` (ignored by Git). Local account passwords are hashed and
sessions use an HttpOnly cookie.

**Local authentication and JSON storage are for development—not production.**
The local app is not connected to Amazon Cognito. No GitHub Pages or AWS
resources are provisioned. Inventory and requests begin with seeded local
data. The request assistant currently uses a deterministic parser rather than
a hosted AI service.

For the temporary AWS staging boundary and implementation status, see the
[architecture notes](docs/architecture.md) and the separate
[build plan](docs/build-plan.md).

## Project layout

```text
backend/      Python API and API tests
frontend/     React web application
docs/         Local setup, architecture, and build plan
infra/        AWS staging templates and guarded deployment/cleanup scripts
```

## Documentation

- [Local development and testing](docs/local-development.md)
- [Architecture and AWS boundary](docs/architecture.md)
- [Build plan and remaining work](docs/build-plan.md)
