"""Brand & appearance: the store's colors, fonts, text size, line spacing
and logo. One theme drives the TVs, the website menu and the menu page;
saving it moves the store's version, so all of them pick it up without a
reload."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.auth import current_store, owned
from app.db import get_db
from app.menu import FONTS, HEX, store_out
from app.models import Store, Upload

router = APIRouter(prefix="/api", tags=["brand"])


class ThemeIn(BaseModel):
    primary: str
    accent: str
    background: str
    text: str
    heading_font: str
    body_font: str
    scale: int = Field(100, ge=70, le=140)
    line_height: float = Field(1.35, ge=1.1, le=2.0)
    logo_upload_id: Optional[int] = None

    @field_validator("primary", "accent", "background", "text")
    @classmethod
    def _hex(cls, v):
        if not HEX.match(v or ""):
            raise ValueError("Colors look like #1F2A44.")
        return v.upper()

    @field_validator("heading_font", "body_font")
    @classmethod
    def _font(cls, v):
        if v not in FONTS:
            raise ValueError("Pick one of the listed fonts.")
        return v

    @field_validator("line_height")
    @classmethod
    def _lh(cls, v):
        return round(v, 2)


@router.put("/store/theme")
def save_theme(data: ThemeIn, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    if data.logo_upload_id is not None:
        owned(db, Upload, data.logo_upload_id, store)
    store.theme = data.model_dump(exclude={"logo_upload_id"})
    store.logo_upload_id = data.logo_upload_id
    db.commit()
    return store_out(store)

