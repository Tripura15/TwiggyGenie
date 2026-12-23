# Twiggy Genie Frontend

React + Vite + TypeScript + Tailwind CSS web dashboard for **Twiggy Genie — Order food from any AI assistant**.

## Setup & Run

1. Copy `.env.example` to `.env` if you need a custom backend URL (default `http://localhost:8000`).
2. Install dependencies:
   ```powershell
   npm install
   ```
3. Run development server (`http://localhost:5173`):
   ```powershell
   npm run dev
   ```
4. Build production bundle:
   ```powershell
   npm run build
   ```

## Security Notes

- Never put Gemini API keys or server secrets in `VITE_*` variables.
- All diet, allergen, open-restaurant, confirmation ID, and > ₹2,000 high-value order checks are enforced by the FastAPI backend.
