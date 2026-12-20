# Blanket Run build plan

This file tracks delivery stages and remaining work. For local setup and test
commands, see the [local development guide](local-development.md).

## Status at a glance

| Stage | Status | Outcome |
| --- | --- | --- |
| Local MVP | **Complete** | Authenticated volunteer, shelter, and coordinator workflows run against the local API. |
| Acceptance review | **Pending** | Stakeholder review, physical-device checks, and any event-specific requirements. |
| AWS deployment | **Prepared; not deployed** | GitHub Pages HTTPS frontend and Hyderabad serverless backend are ready for review; no resources are provisioned. |

## 1. Local MVP — complete

- Backend-managed signup, sign-in, session persistence, and sign-out.
- Volunteer self-registration; shelter access requests with coordinator approval; coordinator bootstrap managed outside public signup.
- Role-checked donation, inventory, shelter request, allocation, pickup, delivery, and receipt-confirmation workflows.
- Request version checks, safe reservation reconciliation, audit events, and volunteer issue reports.
- A request parser that creates a human-reviewed draft without submitting or changing operational data.
- Backend tests and frontend production build. Responsive layouts and the primary account/approval flows have also been checked in a browser.

The local API uses development JSON storage and local account sessions. Seeded
inventory, requests, and pickups are example starting data, not live service
data. The request parser is deterministic, not a hosted AI feature.

## 2. Acceptance review — pending

- Review the complete workflows with project stakeholders.
- Check the app on the target physical desktop and mobile devices.
- Confirm any current event rules, team-specific disclosures, and submission
  requirements.
- Record and submit any required final demo or project materials.

Resolve feedback from this review before treating the local MVP as accepted.

## 3. AWS staging deployment — prepared; not deployed

No GitHub Pages or AWS resources are provisioned. The proposed temporary
staging design uses GitHub Pages for the HTTPS frontend and Cognito, API
Gateway HTTP API, Lambda, and provisioned DynamoDB in Hyderabad. A private S3
bucket stores the Lambda package only. This avoids CloudFront, whose
distribution creation was blocked by an unresolved AWS account restriction.
Deploy only after rechecking the account plan, regional eligibility, and
costs.

### Cost guardrails

- Treat free-tier eligibility and the stated budget as hard constraints. Check
  current regional pricing and the account's free-tier status before choosing
  or creating a service; free-tier allowances are not a guarantee of zero cost.
- API Gateway HTTP API has a 1 million requests/month free allowance for up to
  12 months for eligible new AWS accounts. The current Hyderabad public rate
  for additional HTTP API requests is $1.05 per million, before data transfer.
  HTTP APIs have no hard monthly request quota; API Gateway throttling is not a
  spending cap. Recheck the account's remaining
  credits before deployment.
  Never upgrade the Free plan or rely on credits for ongoing use.
- Prefer the smallest managed/serverless design that meets the review needs.
  Avoid idle compute, NAT gateways, always-on databases, and paid AI services
  unless there is a demonstrated need and explicit approval.
- Configure budget alerts and review actual usage. Alerts help monitor spend
  but are not a hard spending cap.
- Use synthetic staging data. Tag resources by project and environment, and
  remove temporary resources after review; verify cleanup in the AWS console.
- Do not provision resources until the service plan, estimated costs, and
  region have been reviewed and approved.

1. Prefer a named IAM deployment principal; root deployment requires the
   explicit `-AllowRoot` opt-in. Authenticate `gh` for `suchir7/Blanket-Run-`
   and push the Pages workflow to `main`.
2. Obtain explicit approval, then run `infra/deploy-staging.ps1 -Execute`;
   review and test the deployed flows.
3. Decide how local data should be migrated or replaced; do not treat seeded
   development data as production records.
4. Test deployed authentication, authorization, workflow invariants, logging,
   and operational recovery before release.
5. Remove the Pages site, public build variables, and temporary AWS resources
   after stakeholder review with `infra/remove-staging.ps1 -Execute`, then
   verify cleanup in GitHub and the AWS console.

Optional hosted AI features, including a model-backed request assistant, belong
in a later, separately scoped phase. They must retain human review and must
not make operational changes without explicit user action.
