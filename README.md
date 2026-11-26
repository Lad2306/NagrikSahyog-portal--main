# NagrikSahyog

Civic cooperation platform: citizens report street problems, universities attach student-team blueprints, CSR funders back one idea, and district government watches the record like a live CCTV.

## Colour palette

Warm civic India — **forest teal + saffron + cream**. If you want a different combination (for example navy-only, or tricolour-heavy), say so and it can be swapped in CSS variables.

| Token | Hex | Use |
| --- | --- | --- |
| Teal | `#0B6E4F` | Trust, navbar, maps |
| Saffron | `#E07A2F` | Primary buttons |
| Gold | `#F2C14E` | Accents, tracker |
| Cream | `#F7F1E3` | Page background |
| Navy | `#1B365D` | Text / government watch |

## Stack

- Frontend: CSS3, Tailwind, vanilla ES6 modules, Chart.js, Leaflet.js
- Backend: Python, Flask async API, Uvicorn (ASGI via `asgiref`)
- RDBMS: SQLite + SQLAlchemy async (`aiosqlite`)
- NoSQL: JSON document store by default, MongoDB if `MONGO_URI` is set (AI reviews, activity logs, idea comparisons)
- AI: Google Gemini (photo / GPS / duplicate check, idea comparison). Heuristic fallback if no API key.

## Run locally

```powershell
cd C:\Users\dhruv kheraniya\Desktop\NagrikSahyog
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python seed.py
uvicorn run:app --reload --host 0.0.0.0 --port 8000
```

Open `http://127.0.0.1:8000` (works on desktop and phone on the same Wi-Fi).

Optional: put a Gemini key in `.env` as `GEMINI_API_KEY=...`

## Demo logins

| Portal | Username | Password |
| --- | --- | --- |
| Citizen | `citizen` | `Citizen@123` |
| University | `university` | `University@123` |
| Funder / CSR | `funder` | `Funder@123` |
| Government (Delhi) | `government` | `Government@123` |

Shared government seat: `delhiwatch2` / `Government@123` (counts toward the 5-login cap).
