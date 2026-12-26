# PlantGuard AI Frontend

React + Vite frontend for AI Plant Disease Detection, styled with Tailwind CSS v4.

## Setup

```bash
cd frontend
npm install
cp .env.example .env   # optional: override the API base URL
npm run dev
```

By default, the app calls the FastAPI backend at `http://127.0.0.1:8000`. Set
`VITE_API_BASE_URL` in `frontend/.env` to point at another backend.

## Available scripts

- `npm run dev` — start the Vite development server
- `npm run build` — build for production into `dist/`
- `npm run preview` — preview the production build
- `npm run lint` — run Oxlint

## Routes

- `/login`, `/register` — authentication (JWT stored in `localStorage`)
- `/dashboard` — protected landing page with leaf image upload, preview, and `POST /predict` results
- `/history` — protected prediction history page (`GET /predictions`)
