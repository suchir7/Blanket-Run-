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

## Local accounts

The sign-in and signup forms use the local API. Volunteer accounts become
active immediately; shelter accounts remain pending until a coordinator
approves them. Coordinator accounts cannot be created through public signup.

Create the first coordinator interactively before starting the API:

```powershell
cd backend
python app.py create-admin
```

The command prompts for a name, email, and password and refuses to create a
second coordinator through this bootstrap path. Start the API with `python app.py`,
open the frontend, and sign in with that account. Coordinators can
review shelter registrations under **Access requests**. Volunteers can sign up
directly; approved shelter users can sign in and create requests.

Passwords are stored as salted PBKDF2 hashes. Sessions use an HttpOnly cookie;
the browser does not store passwords or user identities. This local account
adapter is not the future Cognito integration.

## Local reset

Delete `backend/data.json` while the backend is stopped. The API then recreates the seeded in-memory dataset on its next read/start. Tests may create temporary JSON state and restore the prior file; stop the API before running tests if avoiding concurrent file access.

## Local authenticated workflow

1. Create a coordinator with `python app.py create-admin`, then start both processes.
2. Sign in as coordinator and approve a shelter account from **Access requests**.
3. Use **Inventory** to log verified stock.
4. Sign in as the approved shelter account and create a supply request.
5. As coordinator, allocate stock to the request.
6. Sign in as a volunteer, claim the pickup, and advance it through pickup, transit, and delivery; report an operational issue on an active task if needed.
7. Sign in as the shelter account and confirm the arrived quantity.
8. Test request edits, stale-version handling, and safe reservation release.
9. For redirect/return, use an in-transit coordinator task and its compatible-request/return controls.

## Responsive behavior

The interface uses role-specific navigation and stacked layouts on narrow screens. Browser checks cover coordinator, volunteer, and shelter views at 360px, 390px, 768px, 1024px, and 1440px without horizontal page overflow. These automated browser checks do not replace stakeholder testing on physical devices.

## Troubleshooting

- `Cannot reach API`: confirm `python app.py` is running and port 8000 is available.
- Frontend port conflict: Vite prints the selected port; use that URL and confirm `VITE_API_URL` if the API is on another address.
- Reset local accounts and data: stop the API, delete `backend/data.json`, restart it, and run `python app.py create-admin` again.
- 401/403: confirm you are signed in with an account that has the required role; sign out and back in if the session has expired.

## AWS status

No AWS resources are provisioned or claimed by this repository's local development adapter. Temporary AWS staging code is prepared separately but not deployed; production DynamoDB/Lambda design and deployed testing remain later work.
