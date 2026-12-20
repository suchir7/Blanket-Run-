# Architecture and implementation notes

## Product boundaries
Blanket Run coordinates verified blanket and jacket inventory, shelter requests, coordinator allocations, volunteer pickup and delivery, and safe reconciliation of changed shelter needs. Demo data is synthetic.

## Architecture diagram

### Implemented local MVP

```mermaid
flowchart LR
    Browser["Browser<br/>React + Vite + TypeScript"]
    API["Local Python HTTP API<br/>role checks · workflow rules · audit events"]
    Store[("backend/data.json<br/>persistent local state")]

    Browser -->|"HTTP + HttpOnly session cookie"| API
    API -->|"locked read / write"| Store
```

The local API stores salted password hashes and hashed session tokens in the
development JSON store. The browser sends the opaque session in an HttpOnly
cookie; the API resolves the account and enforces role and ownership checks.
Volunteer self-registration is active immediately, shelter registration
requires coordinator approval, and coordinator accounts are created through
the interactive local bootstrap command. This adapter and its JSON store are
for local development, not production use.

The deployed AWS API derives permissions from Cognito identity and
server-managed role assignments, never from a role selected in the browser.
The local session format is not a Cognito integration.

### Deployed AWS staging

```mermaid
flowchart LR
    Browser["Browser"]
    Pages["GitHub Pages<br/>React + Vite static frontend"]
    Auth["Amazon Cognito<br/>sign-up and sign-in"]
    PreSignUp["Pre-sign-up Lambda<br/>auto-confirms staging accounts"]
    Gateway["Amazon API Gateway<br/>HTTP API + Cognito JWT authorizer"]
    Lambda["AWS Lambda<br/>Python API"]
    DB[("Amazon DynamoDB<br/>provisioned single state document")]
    S3[("Private Amazon S3<br/>Lambda deployment package")]
    Logs["Amazon CloudWatch Logs"]

    Browser --> Pages
    Browser --> Auth
    Auth --> PreSignUp
    Browser -->|"Cognito ID token"| Gateway
    Gateway --> Lambda
    Lambda --> DB
    Lambda --> Logs
    S3 -. "deployment code" .-> Lambda
```

This is a stakeholder-review staging deployment, not a production
architecture. GitHub Actions builds and publishes the frontend to GitHub Pages
from `main`; the live site is
`https://suchir7.github.io/Blanket-Run-/`. The frontend calls the API directly
at `https://z9fru2w4ql.execute-api.ap-south-2.amazonaws.com`, with CORS
restricted to the Pages origin. The API and data services run in `ap-south-2`
(Hyderabad). AWS CloudFormation defines the stack; a private S3 bucket stores
the Lambda deployment package, and CloudWatch Logs retains Lambda logs for a
short period. This deployment does not use Amplify, EC2, or CloudFront.

Cognito handles email/password authentication and issues ID tokens. The
pre-sign-up Lambda auto-confirms staging sign-ups without email verification.
API Gateway validates ID tokens, and the API resolves role assignments from
server-managed profiles. Shelter accounts remain pending until a coordinator
approves them. Coordinator accounts are created by an administrator.

DynamoDB stores the staging application state in one JSON document behind a
distributed write lock. The table uses provisioned capacity. This is a
low-volume staging design; use synthetic data only.

## AI feature direction

The local shelter request assistant calls `/ai/parse-request` and uses a
deterministic fallback; staff review and edit its suggestions before submitting
a request. When Bedrock is configured, the planned AI capabilities are:

- structured shelter-request drafting from plain language; and
- a coordinator briefing summarizing urgent unmet needs, available verified
  stock, active deliveries, and reported issues.

Both features remain advisory: they must not create requests, allocate stock,
or change deliveries without a user's explicit action. Coordinator summaries
should identify the underlying operational facts and their freshness.

## AWS staging boundary
- API Gateway HTTP API routes application requests to Lambda through a Cognito JWT-authorized default route, with a 5-request/second target throttle and 20-request burst. The public `/api/health` route supports health checks, and an unauthenticated `OPTIONS /{proxy+}` route handles CORS preflight.
- The Lambda also verifies the ID token and derives roles from server-managed profiles. DynamoDB is a single-document staging store, not a scalable production data model.
- AWS backend usage and storage can incur charges; review current billing and regional pricing before making infrastructure changes. The API throttle is a best-effort rate limit, not a monthly spending cap.

## Local development
The local backend is a development adapter with persistent JSON storage and backend-managed cookie sessions, for functional iteration without AWS access. It is not the staging data store or Cognito integration. Keep business rules isolated so the adapter can be replaced by DynamoDB repositories and Lambda/API Gateway handlers.

The adapter currently demonstrates:
- register-then-verify donation lots;
- deterministic, distance-aware request matches;
- versioned shelter request edits;
- atomic-in-process allocation and pickup claims;
- and coordinator resolution of request changes with committed deliveries.
- canonical pickup/delivery state routes, cancellation, in-transit redirect, and physical re-verification for returns;
- request reductions release or shrink only unpicked reservations, while committed deliveries remain accounted for;
- role-scoped reads and volunteer issue reports attached to assigned active tasks;
- and a deterministic `/ai/parse-request` fallback that never writes requests directly.

## Local correctness boundaries

The local adapter authenticates accounts using salted password hashes and opaque, hashed session tokens. It derives role/ownership from the active server-side account, not from a browser-selected identity. It uses a process lock and persistent JSON file for development. It is not the deployed staging authentication or persistence implementation, and it should not be treated as evidence of distributed atomicity.

The local API enforces role checks and shelter ownership for shelter request reads/updates. Shelter receipt confirmation accepts an actual received quantity and records discrepancies against the delivered quantity.

## Deployment and cost
The staging stack is deployed in Hyderabad. Its AWS services can incur charges;
check the AWS Billing console for current usage, credits, and pricing. Do not
assume free-tier eligibility or treat API throttling as a spend limit.
