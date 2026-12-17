# HERtrace
Silent-SOS commuter safety system: smart bracelet + mobile app + cloud backend.

- `app/` front end (mobile-size web demo, plain HTML/CSS/JS)
- `backend/` FastAPI REST API
- `supabase/` PostgreSQL schema
- `firmware/` ESP32 code (pending)
- `docs/` research paper notes and Figma link

## Run
1. Run `supabase/schema.sql` in the Supabase SQL editor.
2. `cd backend`, create `.env` from `.env.example`, then:
   `pip install -r requirements.txt` and `uvicorn main:app --reload`
3. Open `app/hertrace.html` with VS Code Live Server.