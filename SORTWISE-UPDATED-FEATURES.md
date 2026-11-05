# SortWise frontend update

## Included
- Removed the Rules item and Rules page from the frontend navigation.
- Added local registration, sign-in, and logout screens.
- Added appearance settings: Light / Dark / System, six accent colors, and compact layout.
- Added organization preference for whether to show the final confirmation dialog.
- Added native folder selection through the Electron preload bridge in Settings and Organize.

## Important limitations
- Account registration is a **local browser-profile demo**. It does not create a cloud account, sync across devices, or protect backend API routes. Do not use a reused or sensitive password. Production authentication requires a server-side identity system and authorization checks on every protected API route.
- A normal website cannot obtain an arbitrary absolute folder path from the operating system's file picker. The native picker is available in the Electron desktop shell.
- The selected folder must be within `SORTWISE_ALLOWED_ROOT` configured in `backend/.env`. This preserves the backend's filesystem sandbox. If you want the picker to show only allowed folders, set the allowed root to a parent directory you intentionally grant to SortWise, not your whole drive.
- The backend still contains its old Rules API for compatibility, but the Rules UI has been removed from the frontend.

## Run
1. Backend: `cd backend`, activate your venv, install `requirements.txt`, then run `python -m uvicorn app.main:app --reload`.
2. Browser frontend: from project root run `npm install` then `npm run dev`.
3. Native desktop picker: in another terminal run `cd desktop`, `npm install`, then `npm run dev` (the desktop script starts Vite and Electron).
