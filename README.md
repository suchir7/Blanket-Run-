# Blanket Run

### Winter relief, coordinated from donation to doorstep.

Blanket Run helps community teams verify winter supplies, respond to shelter
needs, and coordinate accountable volunteer deliveries.

> **Project status:** Local MVP complete · AWS staging deployed for testing, not production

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

## Architecture and services

### Deployed staging

The public staging app is available at
[suchir7.github.io/Blanket-Run-/](https://suchir7.github.io/Blanket-Run-/).
Its frontend is built and published to GitHub Pages by GitHub Actions from
`main`; there is no `gh-pages` branch.

```mermaid
flowchart LR
    Browser["Browser"]
    Pages["GitHub Pages<br/>React + Vite static frontend"]
    Cognito["Amazon Cognito<br/>sign-up and sign-in"]
    Gateway["Amazon API Gateway<br/>HTTP API + JWT authorizer"]
    Api["AWS Lambda<br/>Python API"]
    State[("Amazon DynamoDB<br/>application state")]
    Package[("Private Amazon S3<br/>Lambda deployment package")]
    Logs["Amazon CloudWatch Logs"]

    Browser --> Pages
    Browser --> Cognito
    Browser -->|"Cognito ID token"| Gateway
    Gateway --> Api
    Api --> State
    Api --> Logs
    Package -. "deployment code" .-> Api
```

| Service | Purpose |
| --- | --- |
| **GitHub Actions and GitHub Pages** | Build the frontend and host its static files over HTTPS. |
| **Amazon Cognito** | User pool for email/password sign-up and sign-in. A pre-sign-up Lambda auto-confirms staging accounts; shelter accounts still require coordinator approval in the app. |
| **Amazon API Gateway (HTTP API)** | Public API endpoint; validates Cognito ID tokens on application routes and handles browser CORS preflight. |
| **AWS Lambda** | Runs the Python API and enforces server-side roles and workflow rules. |
| **Amazon DynamoDB** | Stores the staging application state as one JSON document, protected by a distributed write lock; the table uses provisioned capacity. |
| **Private Amazon S3** | Holds the Lambda deployment package only; it does not host the website. |
| **Amazon CloudWatch Logs** | Stores short-retention Lambda logs. |
| **AWS CloudFormation** | Defines the staging AWS resources in `infra/staging.yaml`. |

The API is in AWS region **`ap-south-2` (Hyderabad)** at
`https://z9fru2w4ql.execute-api.ap-south-2.amazonaws.com`. The frontend calls
it directly; CORS is restricted to the GitHub Pages origin. The DynamoDB
single-document design is for low-volume staging, not a production-scale data
model.

**We do not use AWS Amplify, EC2, CloudFront, or Bedrock.** GitHub Pages hosts
the frontend; AWS hosts the API and its data services. AWS backend usage can
incur charges.

### Local development

The local application uses a React, Vite, and TypeScript frontend with a
Python HTTP API. It persists local accounts and operational data in
`backend/data.json` (ignored by Git); local account passwords are hashed and
sessions use an HttpOnly cookie. This local authentication and JSON storage
are for development only and are separate from the deployed Cognito and
DynamoDB staging services. Inventory and requests begin with seeded local
data. The request assistant uses a deterministic parser rather than a hosted
AI service.

For more detail, see the [architecture notes](docs/architecture.md) and the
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
