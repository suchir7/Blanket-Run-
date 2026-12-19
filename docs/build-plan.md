# Blanket Run build plan

This file tracks delivery stages and remaining work. For local setup and test
commands, see the [local development guide](local-development.md).

## Status at a glance

| Stage | Status | Outcome |
| --- | --- | --- |
| Local MVP | **Complete** | Authenticated volunteer, shelter, and coordinator workflows run against the local API. |
| Acceptance review | **Pending** | Stakeholder review, physical-device checks, and any event-specific requirements. |
| AWS deployment | **Deferred** | Start after repository and AWS account, region, and cost expectations are confirmed. |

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

## 3. AWS deployment — deferred

No AWS services are configured or deployed. Begin this stage only after
confirming the AWS account, target region, access permissions, and expected
costs.

### Cost guardrails

- Treat free-tier eligibility and the stated budget as hard constraints. Check
  current regional pricing and the account's free-tier status before choosing
  or creating a service; free-tier allowances are not a guarantee of zero cost.
- Prefer the smallest managed/serverless design that meets the review needs.
  Avoid idle compute, NAT gateways, always-on databases, and paid AI services
  unless there is a demonstrated need and explicit approval.
- Configure budget alerts and review actual usage. Alerts help monitor spend
  but are not a hard spending cap.
- Use synthetic staging data. Tag resources by project and environment, and
  remove temporary resources after review; verify cleanup in the AWS console.
- Do not provision resources until the service plan, estimated costs, and
  region have been reviewed and approved.

1. Agree on the production identity and authorization design using Amazon
   Cognito; preserve server-managed roles and shelter approval rules.
2. Design and implement the production API on API Gateway and Lambda, with
   DynamoDB persistence and appropriate conditional writes/transactions.
3. Decide how local data should be migrated or replaced; do not treat seeded
   development data as production records.
4. Configure frontend hosting, such as Amplify, and environment-specific
   settings.
5. Test deployed authentication, authorization, workflow invariants, logging,
   and operational recovery before release.

Optional hosted AI features, including a model-backed request assistant, belong
in a later, separately scoped phase. They must retain human review and must
not make operational changes without explicit user action.
