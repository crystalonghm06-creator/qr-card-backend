from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from supabase import create_client
from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone
from fastapi.staticfiles import StaticFiles
import os

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
CASHIER_PIN = os.getenv("CASHIER_PIN", "123456")
ACTIVATION_CODE = os.getenv("ACTIVATION_CODE", "ACT123")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


# 📄 View card page
@app.get("/card/{card_id}", response_class=HTMLResponse)
def view_card(request: Request, card_id: str):
    res = supabase.table("cards").select("*").eq("card_id", card_id).single().execute()

    if not res.data:
        raise HTTPException(status_code=404, detail="Card not found")

    card = res.data

    # Expiry check
    if card["expires_at"]:
        expires_at = datetime.fromisoformat(card["expires_at"].replace("Z", "+00:00"))
        if datetime.now(timezone.utc) > expires_at and card["status"] != "expired":
            supabase.table("cards").update({
                "status": "expired"
            }).eq("card_id", card_id).execute()
            card["status"] = "expired"

    return templates.TemplateResponse(
        "card.html",
        {"request": request, "card": card}
    )


# 👉 Show activation code page
@app.get("/card/{card_id}/activate", response_class=HTMLResponse)
def activate_form(request: Request, card_id: str):
    return templates.TemplateResponse(
        "activate.html",
        {"request": request, "card_id": card_id}
    )


# ▶ Activate card (POST)
@app.post("/card/{card_id}/activate", response_class=HTMLResponse)
def activate_card(request: Request, card_id: str, activation_code: str = Form(...)):
    res = supabase.table("cards").select("*").eq("card_id", card_id).single().execute()
    card = res.data

    if not card or card["status"] != "inactive":
        raise HTTPException(status_code=400, detail="Cannot activate")

    # ❌ Wrong activation code → show error on page
    if activation_code != card["activation_code"]:
        return templates.TemplateResponse(
            "activate.html",
            {
                "request": request,
                "card_id": card_id,
                "error": "Invalid activation code"
            }
        )

    now = datetime.now(timezone.utc)
    expires_date = (now + timedelta(days=180)).date()

    expires_at = datetime(
        year=expires_date.year,
        month=expires_date.month,
        day=expires_date.day,
        hour=23,
        minute=59,
        second=59,
        tzinfo=timezone.utc
    )

    supabase.table("cards").update({
        "status": "active",
        "activated_at": now.isoformat(),
        "expires_at": expires_at.isoformat()
    }).eq("card_id", card_id).execute()

    return RedirectResponse(url=f"/card/{card_id}", status_code=303)

# 💳 Redeem page
@app.get("/redeem/{card_id}", response_class=HTMLResponse)
def redeem_page(request: Request, card_id: str):
    return templates.TemplateResponse(
        "redeem.html",
        {"request": request, "card_id": card_id}
    )


# 🔐 Redeem submit
@app.post("/redeem/{card_id}", response_class=HTMLResponse)
def redeem(request: Request, card_id: str, pin: str = Form(...)):
    # ❌ Wrong PIN → show error on page
    if pin != CASHIER_PIN:
        return templates.TemplateResponse(
            "redeem.html",
            {
                "request": request,
                "card_id": card_id,
                "error": "Invalid cashier PIN"
            }
        )

    res = supabase.table("cards").select("*").eq("card_id", card_id).single().execute()
    card = res.data

    if not card or card["status"] != "active":
        return templates.TemplateResponse(
            "redeem.html",
            {
                "request": request,
                "card_id": card_id,
                "error": "Card cannot be redeemed"
            }
        )

    supabase.table("cards").update({
        "status": "used"
    }).eq("card_id", card_id).execute()

    return RedirectResponse(
    url=f"/redeem-success/{card_id}",
    status_code=303)


@app.get("/redeem-success/{card_id}", response_class=HTMLResponse)
def redeem_success(request: Request, card_id: str):
    return templates.TemplateResponse(
        "redeem_success.html",
        {
            "request": request,
            "card_id": card_id
        }
    )