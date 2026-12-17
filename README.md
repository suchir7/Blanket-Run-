# Blanket Run

Get warmth where it's needed. Blanket Run coordinates verified winter relief supplies, shelter needs, and volunteer deliveries.

## Development status

The local MVP workflows are implemented and acceptance-tested. Local development uses a persistent API adapter so the application can be exercised without AWS credentials. It does not claim that AWS services are configured; production deployment remains a separate step after checking account access, region, billing credits, and estimated costs.

## Run locally

Requirements: Node.js 20+, npm, Python 3.11+.

1. In `backend`, run `python app.py` (API at http://localhost:8000).
2. In `frontend`, run `npm install`, then `npm run dev`.

The API persists demo data to `backend/data.json` (ignored by Git). Demo identities are for development only, not authentication.

## Verify the local MVP

Run the focused backend API tests from the `backend` folder:

```powershell
python -m unittest -v test_app.py
```

The tests cover register-then-verify and pending donation lots, deterministic request matches, 50-way pickup claim concurrency, same-volunteer claim retries, shelter receipt confirmation (including partial quantities), cancellation, canonical pickup/delivery states, redirect/return handling, safe release of excess unpicked reservations after request changes, role-scoped reads, volunteer issue reporting, stale versions, coordinator visibility of active pickup states, and deterministic AI request parsing.

The current focused suite contains 20 API tests, including canonical completion/ledger balance and redirect capacity checks.

The coordinator pickup board includes all nonterminal tasks, including claimed and in-transit deliveries; volunteers can browse available pickups and see their claimed tasks on My route.

In `frontend`, run `npm run build` to type-check and build the production bundle.

## Local demo run

1. Start `python app.py` in `backend`.
2. Start `npm run dev` in `frontend`.
3. Select the Coordinator demo identity to review inventory, shelter needs, allocations, matches, and ledger checks.
4. Verify a donation, allocate stock to a shelter request, and show the resulting pickup task.
5. Switch to a Volunteer identity, claim the task, confirm pickup, mark in transit, and mark delivered.
6. Switch to the Harbor House Shelter identity and confirm the arrived quantity.
7. Use the shelter request edit flow to test stale-version handling and request changes.
8. For redirect/return demonstrations, use an in-transit coordinator pickup and the available coordinator controls.

Demo identities are development-only and must not be described as production authentication. AWS deployment, Cognito, Bedrock model access, deployed concurrency testing, and Amplify hosting are intentionally not claimed in this repository until AWS resources are configured.

## Non-AWS checklist

- [x] Local role workspaces and demo identities.
- [x] Donation register/verify flow.
- [x] Shelter request create/edit/version checks.
- [x] Matching, allocation, and pickup task creation.
- [x] Claim concurrency behavior and pickup/delivery state transitions.
- [x] Shelter receipt confirmation.
- [x] Cancellation, redirect, return, and re-verification lot flows.
- [x] Request reductions reconcile excess unpicked reservations without restoring picked-up stock.
- [x] Volunteer issue reports are restricted to assigned active tasks and visible in the coordinator board/audit trail.
- [x] Deterministic AI request parsing fallback with human review.
- [x] Focused backend acceptance tests and frontend production build.
- [x] Local font stacks; no external font request dependency.
- [x] Coordinator, volunteer and shelter screens checked at 360, 390, 768, 1024 and 1440px with no horizontal page overflow.
- [x] Interactive browser checks cover role loading, modal accessibility, mobile navigation, and core delivery workflows.
- [x] Local demo video recorded.
- [ ] Human stakeholder review on physical desktop/mobile devices.
- [ ] Confirm current event rules, complete team-specific disclosures, and submit the video/write-up.

## Architecture target

React + Vite + TypeScript frontend; Python Lambda API; API Gateway; DynamoDB; Amplify hosting. Backend operations own authorization, inventory invariants, request versions, allocation and pickup claim conditions. See `docs/architecture.md`.
