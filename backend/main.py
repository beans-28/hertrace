"""HERtrace API (FastAPI + Supabase). Run: uvicorn main:app --reload"""
import os, random, time
import bcrypt, jwt
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
db = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
SECRET = os.getenv("JWT_SECRET", "change-me-in-env")

app = FastAPI(title="HERtrace API")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])


# ---------- helpers ----------
def clean_phone(p: str) -> str:
    return "".join(c for c in p if c.isdigit() or c == "+")


def make_token(user_id: str) -> str:
    return jwt.encode({"sub": user_id, "exp": int(time.time()) + 7 * 86400},
                      SECRET, algorithm="HS256")


def current_user(authorization: str = Header(None)) -> str:
    """Reads 'Authorization: Bearer <token>' and returns the user id."""
    try:
        return jwt.decode(authorization.split()[1], SECRET,
                          algorithms=["HS256"])["sub"]
    except Exception:
        raise HTTPException(401, "Please sign in again")


def public(u: dict) -> dict:
    return {"id": u["id"], "name": u["name"], "phone": u["phone"]}


def send_otp(user_id: str) -> str:
    code = f"{random.randint(0, 999999):06d}"
    db.table("users").update(
        {"otp": code, "otp_expires": int(time.time()) + 300}
    ).eq("id", user_id).execute()
    print(f"[SMS demo] OTP code: {code}")   # production: send via Twilio
    return code


def find_user(phone: str):
    rows = db.table("users").select("*").eq("phone", clean_phone(phone)).execute().data
    return rows[0] if rows else None


# ---------- schemas ----------
class RegisterIn(BaseModel):
    name: str
    phone: str
    password: str


class LoginIn(BaseModel):
    phone: str
    password: str


class VerifyIn(BaseModel):
    phone: str
    code: str


class PhoneIn(BaseModel):
    phone: str


class ProfileIn(BaseModel):
    name: str


class ContactIn(BaseModel):
    name: str
    rel: str = "Friend"
    phone: str


class TripIn(BaseModel):
    type: str          # 'safe' | 'dev' | 'sos'
    title: str
    sub: str = ""
    msg: str = ""
    trig: str = ""
    esc: str = ""


@app.get("/")
def health():
    return {"status": "HERtrace API running"}


# ---------- AUTH ----------
@app.post("/auth/register", status_code=201)
def register(r: RegisterIn):
    phone = clean_phone(r.phone)
    if len(phone) < 10 or len(r.password) < 6 or not r.name.strip():
        raise HTTPException(400, "Enter a valid name, number and a 6+ character password")
    hashed = bcrypt.hashpw(r.password.encode(), bcrypt.gensalt()).decode()
    u = find_user(phone)
    if u and u["verified"]:
        raise HTTPException(409, "This number is already registered")
    if u:   # unverified: let them try again
        db.table("users").update({"name": r.name.strip(), "password_hash": hashed}).eq("id", u["id"]).execute()
        uid = u["id"]
    else:
        uid = db.table("users").insert({"name": r.name.strip(), "phone": phone,
                                        "password_hash": hashed}).execute().data[0]["id"]
    return {"phone": phone, "dev_otp": send_otp(uid)}


@app.post("/auth/resend")
def resend(p: PhoneIn):
    u = find_user(p.phone)
    if not u:
        raise HTTPException(404, "Number not found")
    return {"dev_otp": send_otp(u["id"])}


@app.post("/auth/verify")
def verify(v: VerifyIn):
    u = find_user(v.phone)
    if not u or u["otp"] != v.code or (u["otp_expires"] or 0) < time.time():
        raise HTTPException(400, "Wrong or expired code")
    db.table("users").update({"verified": True, "otp": None}).eq("id", u["id"]).execute()
    return {"token": make_token(u["id"]), "user": public(u)}


@app.post("/auth/login")
def login(l: LoginIn):
    u = find_user(l.phone)
    if not u or not bcrypt.checkpw(l.password.encode(), u["password_hash"].encode()):
        raise HTTPException(401, "Wrong mobile number or password")
    if not u["verified"]:
        raise HTTPException(403, "Verify your number first (register again to get a new code)")
    return {"token": make_token(u["id"]), "user": public(u)}


@app.get("/me")
def me(uid: str = Depends(current_user)):
    rows = db.table("users").select("*").eq("id", uid).execute().data
    if not rows:
        raise HTTPException(401, "Please sign in again")
    return public(rows[0])


@app.put("/me")
def update_me(p: ProfileIn, uid: str = Depends(current_user)):
    rows = db.table("users").update({"name": p.name.strip()}).eq("id", uid).execute().data
    return public(rows[0])


# ---------- CONTACTS: full CRUD (per user) ----------
@app.get("/contacts")
def list_contacts(uid: str = Depends(current_user)):
    return (db.table("contacts").select("*").eq("user_id", uid)
            .order("priority").order("created_at").execute().data)


@app.post("/contacts", status_code=201)
def add_contact(c: ContactIn, uid: str = Depends(current_user)):
    last = (db.table("contacts").select("priority").eq("user_id", uid)
            .order("priority", desc=True).limit(1).execute().data)
    priority = (last[0]["priority"] if last else 0) + 1
    return db.table("contacts").insert(
        {**c.model_dump(), "priority": priority, "user_id": uid}).execute().data[0]


@app.put("/contacts/{contact_id}")
def edit_contact(contact_id: str, c: ContactIn, uid: str = Depends(current_user)):
    rows = (db.table("contacts").update(c.model_dump())
            .eq("id", contact_id).eq("user_id", uid).execute().data)
    if not rows:
        raise HTTPException(404, "Contact not found")
    return rows[0]


@app.delete("/contacts/{contact_id}")
def delete_contact(contact_id: str, uid: str = Depends(current_user)):
    rows = (db.table("contacts").delete()
            .eq("id", contact_id).eq("user_id", uid).execute().data)
    if not rows:
        raise HTTPException(404, "Contact not found")
    return {"deleted": contact_id}


# ---------- TRIPS / INCIDENT HISTORY (per user) ----------
@app.get("/trips")
def list_trips(uid: str = Depends(current_user)):
    return (db.table("trips").select("*").eq("user_id", uid)
            .order("created_at", desc=True).execute().data)


@app.post("/trips", status_code=201)
def add_trip(t: TripIn, uid: str = Depends(current_user)):
    return db.table("trips").insert({**t.model_dump(), "user_id": uid}).execute().data[0]


@app.delete("/trips/{trip_id}")
def delete_trip(trip_id: str, uid: str = Depends(current_user)):
    rows = (db.table("trips").delete()
            .eq("id", trip_id).eq("user_id", uid).execute().data)
    if not rows:
        raise HTTPException(404, "Record not found")
    return {"deleted": trip_id}