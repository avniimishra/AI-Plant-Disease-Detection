# PlantGuard AI Frontend

React 19 + Vite frontend for PlantGuard AI, styled with Tailwind CSS v4.

## Setup

```bash
cd frontend
npm install
cp .env.example .env   # optional: override the API base URL
npm run dev
```

The app calls the FastAPI backend at `http://127.0.0.1:8000` by default. Set
`VITE_API_URL` in `frontend/.env` to point at another backend (see `.env.example`,
which uses `http://localhost:8000`). Vite embeds `VITE_*` variables at build time,
so restart `npm run dev` or rebuild after changing `.env`.

## Available scripts

- `npm run dev` — start the Vite development server
- `npm run build` — build for production into `dist/`
- `npm run preview` — preview the production build
- `npm run lint` — run Oxlint

## Routes

- `/login`, `/register` — public JWT authentication (token stored in `localStorage`)
- `/dashboard` — protected dashboard: leaf image upload (`POST /predict`), summary stats, Top-3 pie chart (`recharts`), and PDF report download
- `/assistant` — protected RAG advisory & conversational chatbot (`POST /advisory`, `POST /chat`)
- `/history` — protected scan history (`GET /predictions`) with filtering and PDF report download (`GET /predictions/{id}/report`)

Dark mode is toggled from the navbar and persisted via `ThemeContext`.
