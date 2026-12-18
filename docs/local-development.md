# Local development guide

## Prerequisites

- Node.js 20 or newer
- npm
- Python 3.11 or newer

## Start the application

From the repository root:

```powershell
cd backend
python app.py
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The local API listens on `http://localhost:8000`.

## Test

Backend:

```powershell
cd backend
python -m unittest -v test_app.py
```

Frontend:

```powershell
cd frontend
npm run build
```

## Demo identities

The local adapter is development-only and not production authentication:

| Identity | Role |
| --- | --- |
| Maya Chen | Coordinator |
| Arjun Rao | Volunteer |
| Leah Kim | Volunteer |
| Harbor House | Shelter |

## Sign-in and signup preview

The app opens on a sign-in/signup preview. These forms are not connected to an
identity provider and do not send or store credentials; do not enter real
account details. Use **Explore local demo with sample data** to enter the
existing demo workspaces. Volunteer self-registration, shelter approval, and
admin-managed coordinator access are planned for the Cognito integration.

## Local reset

Delete `backend/data.json` while the backend is stopped. The API then recreates the seeded in-memory dataset on its next read/start. Tests may create temporary JSON state and restore the prior file; stop the API before running tests if avoiding concurrent file access.

## Full local demo

1. Start both processes.
2. Select Coordinator.
3. Open Inventory and verify a pending donation lot, or use the donation modal for register-and-verify.
4. Open Shelter needs, choose a stock lot, enter a quantity, and allocate.
5. Open Volunteer pickups or switch to a volunteer and claim the created task.
6. Advance the task through pickup, transit, and delivered states; report an operational issue on an active task if needed.
7. Switch to Harbor House and enter the actual received quantity.
8. Test a shelter request edit, including reducing the request below unpicked reservations and checking the released stock.
9. Test stale-version handling.
10. For redirect/return, use an in-transit coordinator task and its compatible-request/return controls.

## Responsive behavior

The interface uses role-specific navigation and stacked layouts on narrow screens. Browser checks cover coordinator, volunteer, and shelter views at 360px, 390px, 768px, 1024px, and 1440px without horizontal page overflow. These automated browser checks do not replace stakeholder testing on physical devices.

## Troubleshooting

- `Cannot reach API`: confirm `python app.py` is running and port 8000 is available.
- Frontend port conflict: Vite prints the selected port; use that URL and confirm `VITE_API_URL` if the API is on another address.
- Stale demo state: stop the API, delete `backend/data.json`, and restart.
- 401/403: the selected demo identity/header does not have the route role.

## AWS status

No AWS resources are provisioned or claimed by this repository's local development adapter. AWS deployment, production DynamoDB/Lambda implementation, and deployed testing are separate later work.
