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

The future AWS API must derive permissions from verified Cognito identity and
server-managed role assignments, never from a role selected in the browser.
The local session format is not a Cognito integration.

### Temporary AWS staging target (prepared, not deployed)

```mermaid
flowchart LR
    Browser["Responsive web app<br/>React + Vite + TypeScript"]
    Pages["GitHub Pages<br/>HTTPS static frontend"]
    Auth["Amazon Cognito<br/>self-sign-up; no email verification"]
    Gateway["API Gateway HTTP API<br/>Cognito JWT authorizer"]
    Lambda["Python Lambda API"]
    DB[("Provisioned DynamoDB<br/>single staging state document")]

    Browser --> Pages
    Browser --> Auth
    Browser --> Gateway
    Gateway --> Lambda
    Lambda --> DB
```

This is a temporary stakeholder-review design, not a production architecture.
The deployment scripts are prepared, but GitHub Pages is not enabled and AWS
resources have not been provisioned. The static frontend is hosted by GitHub
Pages over HTTPS; it calls the Hyderabad API directly with CORS restricted to
the Pages origin. This avoids CloudFront, whose distribution creation was
blocked by an unresolved AWS account restriction. Use synthetic data only.
Shelter accounts require coordinator approval; the first coordinator is
bootstrapped separately.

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
- GitHub Pages serves the static app over HTTPS. A private Hyderabad S3 bucket stores only the Lambda deployment package; API Gateway accepts browser requests only from the configured Pages origin.
- API Gateway HTTP API routes application requests to Lambda through a Cognito JWT-authorized default route, with a 5-request/second target throttle and 20-request burst. The public `/api/health` route supports health checks, and an unauthenticated `OPTIONS /{proxy+}` route handles CORS preflight. The Lambda also verifies the ID token and derives roles from server-managed profiles.
- Cognito self-sign-up is auto-confirmed for temporary staging without email verification. Do not use real or sensitive user data.
- DynamoDB stores a single JSON state document behind a distributed write lock. This preserves current workflow behavior for low-volume synthetic staging; it is not the scalable production data model.
- The HTTP API allowance is 1 million requests per month for up to 12 months for eligible new accounts. Hyderabad overage pricing is currently $1.05 per million requests, with possible data-transfer charges. The throttle is a best-effort rate limit, not a monthly spending cap. Recheck account eligibility and pricing immediately before deployment; never upgrade the Free plan without explicit approval. GitHub Pages is expected to avoid AWS frontend-hosting charges; AWS backend usage and storage can still incur charges.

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

The local adapter authenticates accounts using salted password hashes and opaque, hashed session tokens. It derives role/ownership from the active server-side account, not from a browser-selected identity. It uses a process lock and persistent JSON file for development. It is not a production DynamoDB implementation and should not be treated as evidence of distributed atomicity. Production AWS deployment will require verified identity tokens, DynamoDB transactions/conditional writes, and an independently deployable Lambda/API implementation.

The local API enforces role checks and shelter ownership for shelter request reads/updates. Shelter receipt confirmation accepts an actual received quantity and records discrepancies against the delivered quantity.

## AWS account and cost gate
Read-only checks confirmed the configured Hyderabad region and an active AWS Free plan. No AWS resources have been created. Deployment requires the active Free plan and an explicit typed confirmation; root credentials require the additional `-AllowRoot` opt-in. Prefer a named IAM principal, and recheck plan status, credits, regional pricing, and free-tier eligibility before approving deployment.
