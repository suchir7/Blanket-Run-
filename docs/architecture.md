# Architecture and implementation notes

## Product boundaries
Blanket Run coordinates verified blanket and jacket inventory, shelter requests, coordinator allocations, volunteer pickup and delivery, and safe reconciliation of changed shelter needs. Demo data is synthetic.

## Architecture diagram

### Implemented local MVP

```mermaid
flowchart LR
    Browser["Browser<br/>React + Vite + TypeScript"]
    API["Local Python HTTP API<br/>role checks · workflow rules · audit events"]
    Store[("backend/data.json<br/>persistent demo state")]

    Browser -->|"HTTP + X-Demo-User"| API
    API -->|"locked read / write"| Store
```

The browser's demo identity is only a development selector. The API resolves
the identity and enforces role and ownership checks; the JSON file is local
development storage, not a production database.

The signup and sign-in screens are a UI preview only. They do not create
accounts, send credentials, or establish sessions. Planned onboarding allows
volunteer self-registration, routes shelter registrations for approval, and
keeps coordinator access admin-managed. The future API must derive permissions
from verified Cognito identity and server-managed role assignments, never from
a role selected in the browser.

### Deferred AWS target

```mermaid
flowchart LR
    Browser["Responsive web app<br/>React + Vite + TypeScript"]
    Hosting["AWS Amplify<br/>(not deployed)"]
    Gateway["Amazon API Gateway<br/>(not configured)"]
    Lambda["Python Lambda API<br/>(not implemented)"]
    DB[("Amazon DynamoDB<br/>(not configured)")]

    Browser -. "future hosting" .-> Hosting
    Hosting -. "future HTTPS API" .-> Gateway
    Gateway -. "future invocation" .-> Lambda
    Lambda -. "future transactions / conditions" .-> DB
```

The target diagram is a deployment plan, not a claim that AWS resources have
been provisioned or tested.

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

## Target AWS architecture
- Amplify hosts the responsive React application.
- API Gateway exposes a modular Python Lambda API.
- DynamoDB stores inventory lots, versioned shelter requests, allocations, pickup tasks, deliveries, and audit events.
- State-changing operations validate actor and role server-side. Inventory allocation uses DynamoDB transactions; pickup claims use a conditional write on the authoritative task item.

## Local development
The local backend is a development adapter with persistent JSON storage, for fast functional iteration without AWS access. It is not the production data store and demo identity selection is not production authentication. Keep business rules isolated so the adapter can be replaced by DynamoDB repositories and Lambda/API Gateway handlers.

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

The local adapter requires a known demo identity for protected reads and derives role/ownership from that identity. It uses a process lock and persistent JSON file for development. It is not a production DynamoDB implementation and should not be treated as evidence of distributed atomicity. Production AWS deployment will require verified identity tokens, DynamoDB transactions/conditional writes, and an independently deployable Lambda/API implementation.

The local API enforces demo role checks and shelter ownership for shelter request reads/updates. Shelter receipt confirmation accepts an actual received quantity and records discrepancies against the delivered quantity.

## AWS account and cost gate
No AWS resource has been created. Before deployment, inspect configured region, account permissions, credits/billing, and costs for Amplify, API Gateway, Lambda, and DynamoDB. Do not provision paid resources until this check is complete.
