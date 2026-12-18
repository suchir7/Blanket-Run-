# Blanket Run

Get warmth where it's needed. Blanket Run coordinates verified winter relief supplies, shelter needs, and volunteer deliveries.

## Development status

The local MVP workflows are implemented and acceptance-tested. Local development uses a persistent API adapter so the application can be exercised without AWS credentials. It does not claim that AWS services are configured; production deployment remains a separate step after checking account access, region, billing credits, and estimated costs.

## Run locally

Requirements: Node.js 20+, npm, Python 3.11+.

1. In `backend`, create the first coordinator with `python app.py create-admin`, then run `python app.py` (API at http://localhost:8000).
2. In `frontend`, run `npm install`, then `npm run dev`.

The API persists local account and operations data to `backend/data.json` (ignored by Git). Local sign-in uses backend-managed sessions; it is not the future Cognito integration.

Before the first run, create the coordinator account interactively:

```powershell
cd backend
python app.py create-admin
```

Then start the API with `python app.py`. Volunteers can sign up directly.
Shelter signups require coordinator approval from **Access requests**. Public
signup cannot create coordinator accounts.

## Verify the local MVP

Run the focused backend API tests from the `backend` folder:

```powershell
python -m unittest -v test_app.py
```

The 26 API tests cover account signup/sign-in/logout, hashed credentials and sessions, shelter approval, coordinator bootstrap over legacy identities, protected routes, register-then-verify and pending donation lots, deterministic request matches, 50-way pickup claim concurrency, same-volunteer claim retries, shelter receipt confirmation, cancellation, pickup/delivery state transitions, redirect/return handling, safe release of excess unpicked reservations, volunteer issue reporting, stale versions, and deterministic AI request parsing.

The coordinator pickup board includes all nonterminal tasks, including claimed and in-transit deliveries; volunteers can browse available pickups and see their claimed tasks on My route.

In `frontend`, run `npm run build` to type-check and build the production bundle.

## Local authenticated workflow

1. Create a coordinator with `python app.py create-admin`, then start the API and frontend.
2. Sign in as coordinator and approve a shelter account.
3. Log verified stock, sign in as the shelter account to create a request, and allocate stock as coordinator.
4. Sign in as a volunteer, claim the task, and advance it through pickup, transit, and delivery.
5. Sign back in as the shelter account and confirm the arrived quantity.
6. Exercise request editing, stale-version handling, cancellation, redirect, and return flows with the appropriate role.

AWS deployment, Cognito, Bedrock model access, deployed concurrency testing, and Amplify hosting are intentionally not claimed in this repository until AWS resources are configured.

## Non-AWS checklist

- [x] Local account signup/sign-in, cookie sessions, shelter approval, and coordinator bootstrap.
- [x] Donation register/verify flow.
- [x] Shelter request create/edit/version checks.
- [x] Matching, allocation, and pickup task creation.
- [x] Claim concurrency behavior and pickup/delivery state transitions.
- [x] Shelter receipt confirmation.
- [x] Cancellation, redirect, return, and re-verification lot flows.
- [x] Request reductions reconcile excess unpicked reservations without restoring picked-up stock.
- [x] Volunteer issue reports are restricted to assigned active tasks and visible in the coordinator board/audit trail.
- [x] Deterministic AI request parsing fallback with human review.
- [x] 26 focused backend tests and frontend production build.
- [x] Local font stacks; no external font request dependency.
- [x] Coordinator, volunteer and shelter screens checked at 360, 390, 768, 1024 and 1440px with no horizontal page overflow.
- [x] Interactive browser checks cover role loading, modal accessibility, mobile navigation, and core delivery workflows.
- [x] Local demo video recorded.
- [ ] Human stakeholder review on physical desktop/mobile devices.
- [ ] Confirm current event rules, complete team-specific disclosures, and submit the video/write-up.

## Architecture target

React + Vite + TypeScript frontend; Python Lambda API; API Gateway; DynamoDB; Amplify hosting. Backend operations own authorization, inventory invariants, request versions, allocation and pickup claim conditions. See `docs/architecture.md`.
