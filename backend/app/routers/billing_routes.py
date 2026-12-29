"""The shop's plan, and paying for Pro through Stripe (app/billing.py).

  GET   /api/billing                 the plan, the price, what Free includes
  POST  /api/billing/checkout        a Stripe Checkout page for Pro (owner only)
  POST  /api/billing/checkout-done   back from Checkout: take the subscription now
  POST  /api/billing/portal          Stripe's page for the card, invoices, cancelling (owner only)
  POST  /api/billing/webhook         Stripe: something changed
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import billing
from app.auth import current_user, require_owner
from app.db import get_db
from app.models import Screen, User
from app.routers.account import public_url

router = APIRouter(prefix="/api/billing", tags=["billing"])


def _fail(e: billing.BillingError):
    raise HTTPException(e.status, str(e))


@router.get("")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    store = user.store
    billing.sync_quantity(db, store)
    n = billing.locations(db, store)
    return {**billing.plan(db, store), "available": billing.configured(), "owner": user.role == "owner",
            "locations": n, "screens": db.query(Screen).filter(Screen.store_id == store.id).count(),
            "free_screens": billing.FREE_SCREENS, "trial_days": billing.TRIAL_DAYS,
            "price": {"first": billing.FIRST_LOCATION, "more": billing.MORE_LOCATIONS,
                      "monthly": billing.monthly_price(n)}}


@router.post("/checkout")
def checkout(request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)):
    if not billing.configured():
        raise HTTPException(503, "Payments aren't switched on yet. Every shop has Pro until they are.")
    p = billing.plan(db, user.store)
    if p["why"] in ("subscribed", "comp"):
        raise HTTPException(409, "This shop already has Pro.")
    try:
        return {"url": billing.checkout_url(db, user.store, user, public_url(request))}
    except billing.BillingError as e:
        _fail(e)


class Done(BaseModel):
    session_id: str = Field(min_length=1, max_length=255)


@router.post("/checkout-done")
def checkout_done(data: Done, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not billing.configured():
        raise HTTPException(503, "Payments aren't switched on yet.")
    try:
        billing.finish_checkout(db, user.store, data.session_id)
    except billing.BillingError as e:
        _fail(e)
    db.commit()
    return billing.plan(db, user.store)


@router.post("/portal")
def portal(request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)):
    if not billing.configured():
        raise HTTPException(503, "Payments aren't switched on yet.")
    try:
        return {"url": billing.portal_url(db, user.store, public_url(request))}
    except billing.BillingError as e:
        _fail(e)


@router.post("/webhook")
async def webhook(request: Request, db: Session = Depends(get_db)):
    if not billing.configured():
        raise HTTPException(503, "Payments aren't switched on.")
    event = billing.verify_event(await request.body(), request.headers.get("stripe-signature", ""))
    if event is None:
        raise HTTPException(400, "Bad signature.")
    try:
        billing.handle_event(db, event)
    except billing.BillingError as e:
        # Stripe tries again later, which is what we want if it was briefly unreachable.
        raise HTTPException(502, str(e))
    return {"ok": True}
