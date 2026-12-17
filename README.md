# Blanket Run

Get warmth where it's needed. Blanket Run coordinates verified winter relief supplies, shelter needs, and volunteer deliveries.

## Development status

Phase 1 foundation in progress. Local development uses a persistent local API so workflows can be developed without AWS credentials. This is explicitly a local adapter; it does not claim that AWS services are configured. AWS deployment is a later step after checking account access, region, billing credits, and estimated costs.

## Run locally

Requirements: Node.js 20+, npm, Python 3.11+.

1. In `backend`, run `python app.py` (API at http://localhost:8000).
2. In `frontend`, run `npm install`, then `npm run dev`.

The API persists demo data to `backend/data.json` (ignored by Git). Demo identities are for development only, not authentication.

## Architecture target

React + Vite + TypeScript frontend; Python Lambda API; API Gateway; DynamoDB; Amplify hosting. Backend operations own authorization, inventory invariants, request versions, allocation and pickup claim conditions. See `docs/architecture.md`.
