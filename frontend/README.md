# Power Price Intelligence: frontend

React + TypeScript + Tailwind + Recharts. It only talks to the FastAPI backend and never makes up data.

## Run
1. Start the backend from the project root: `uvicorn backend.main:app --reload --port 8000`
2. In this folder: `npm install` (first time only), then `npm run dev`
3. Open http://localhost:5173

The API address can be changed on the Settings page (or in `.env` as `VITE_API_URL`).
