"""Tables. Every row that belongs to a shop carries `store_id`.

Each store has a `version` counter. Any write to the store or anything it
owns bumps it (see `_bump_store_versions` below), and every TV and website
menu keys its polling and its ETag off it. That is what makes a sold-out
switch reach the screens without anyone having to remember to "publish".
"""
import secrets
from datetime import datetime

from sqlalchemy import (JSON, Boolean, Column, DateTime, ForeignKey, Integer, LargeBinary,
                        String, Text, UniqueConstraint, event)
from sqlalchemy.orm import Session, relationship

from app.db import Base


def new_public_id() -> str:
    # 12 characters from a 32-letter alphabet: unguessable, short enough to
    # read out, and safe in a URL or an HTML attribute.
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(12))


class Store(Base):
    __tablename__ = "stores"

    id = Column(Integer, primary_key=True)
    public_id = Column(String, unique=True, nullable=False, index=True, default=new_public_id)
    name = Column(String, nullable=False)
    template = Column(String, nullable=False, default="blank")
    theme = Column(JSON, nullable=False, default=dict)
    timezone = Column(String, nullable=False, default="America/New_York")
    # How a sold-out item shows on the TV and the website: "strike" keeps it
    # on the menu, crossed out; "hide" takes it off.
    sold_out_display = Column(String, nullable=False, default="strike")
    # How long a staff phone stays unlocked after the PIN: "pin" (until the
    # PIN or link changes), "30d", or "12h" (one shift). routers/staff.py.
    staff_unlock = Column(String, nullable=False, default="pin")
    # Whether staff phones may add items (a name, a price, allergens). Off
    # until the owner turns it on; they still can't edit or delete anything.
    staff_can_add = Column(Boolean, nullable=False, default=False)
    show_calories = Column(Boolean, nullable=False, default=True)
    # The plan (app/billing.py). A new shop has Pro free until trial_ends_at.
    # plan_comp: Pro at no charge (shops from before billing, the samples).
    trial_ends_at = Column(DateTime, nullable=True)
    plan_comp = Column(Boolean, nullable=False, default=False)
    # The menu's second language, as customers should see it named
    # ("Español"). None = one language.
    alt_language = Column(String, nullable=True)
    # The logo, an Upload of this store's. A plain id rather than a foreign
    # key: uploads already point at stores, and SQLite can't build or drop
    # two tables that point at each other. routers/brand.py checks it.
    logo_upload_id = Column(Integer, nullable=True)
    version = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    sections = relationship("Section", back_populates="store", cascade="all, delete-orphan",
                            order_by="Section.position")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False, default="owner")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_login_at = Column(DateTime, nullable=True)

    store = relationship("Store")


class Invite(Base):
    """A one-time link that lets someone join a shop's team as a manager.
    Only a hash of the link's token is kept."""
    __tablename__ = "invites"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String, unique=True, nullable=False, index=True)
    role = Column(String, nullable=False, default="manager")
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)


class AuthSession(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    # Only a SHA-256 of the token is stored, so a copy of the database
    # can't be used to sign in.
    token_hash = Column(String, unique=True, nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_used_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)

    user = relationship("User")


class PasswordReset(Base):
    """A one-time link to choose a new password. Only a hash of the token is
    kept; it works once, for 30 minutes."""
    __tablename__ = "password_resets"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String, unique=True, nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)


class Section(Base):
    __tablename__ = "sections"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    position = Column(Integer, nullable=False, default=0)
    is_hidden = Column(Boolean, nullable=False, default=False)
    # Set when the section was made from a Square category (square.py).
    square_category_id = Column(String, nullable=True, index=True)
    # Shown only on these weekdays (0 = Monday) and between these times, in
    # the shop's time zone: a breakfast or lunch menu. None = always.
    days = Column(JSON, nullable=True)
    start_time = Column(String, nullable=True)
    end_time = Column(String, nullable=True)
    name_alt = Column(String, nullable=True)
    description_alt = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    store = relationship("Store", back_populates="sections")
    items = relationship("Item", back_populates="section", cascade="all, delete-orphan",
                         order_by="Item.position")


class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    # [{"label": "Small", "amount": 4.5}, ...]; a single price has label "".
    prices = Column(JSON, nullable=False, default=list)
    tags = Column(JSON, nullable=False, default=list)
    allergens = Column(JSON, nullable=False, default=list)
    is_sold_out = Column(Boolean, nullable=False, default=False)
    is_hidden = Column(Boolean, nullable=False, default=False)
    is_featured = Column(Boolean, nullable=False, default=False)
    # Shown with a "Coming soon" mark: on the menu, not orderable yet. Never
    # on together with is_sold_out (menu.set_status keeps them apart).
    is_coming_soon = Column(Boolean, nullable=False, default=False)
    calories = Column(String, nullable=True)              # "250", or "250–480" across sizes
    # A photo (an Upload of the same shop). From Square, square_image_id
    # remembers which Square image it is, so a sync doesn't fetch it again.
    photo_upload_id = Column(Integer, ForeignKey("uploads.id", ondelete="SET NULL"), nullable=True)
    square_image_id = Column(String, nullable=True)
    # The same in the shop's second language (Store.alt_language), if set.
    name_alt = Column(String, nullable=True)
    description_alt = Column(Text, nullable=True)
    # Items that come from Square: Square owns the name, description and
    # prices, and `square_sold_out` mirrors Square's own sold-out mark (which
    # apps can read but not set). `is_sold_out` stays Menu Control's own switch;
    # customers see an item as sold out when either is on.
    square_item_id = Column(String, nullable=True, index=True)
    square_sold_out = Column(Boolean, nullable=False, default=False)
    # The allergens Square lists for the item (its food and beverage
    # ingredients, as Menu Control keys; square.py). Kept apart from `allergens`,
    # which stays the owner's own ticks, so Square can add and remove its
    # own without touching the owner's. Customers see both together
    # (menu.customer_allergens). None or [] means Square lists none.
    square_allergens = Column(JSON, nullable=True)
    position = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    section = relationship("Section", back_populates="items")
    photo = relationship("Upload", foreign_keys=[photo_upload_id], lazy="selectin")


def new_screen_token() -> str:
    return secrets.token_urlsafe(24)


class Screen(Base):
    """A paired TV. Its token is the only thing the TV holds; anyone with it
    can read what the screen shows, nothing more."""
    __tablename__ = "screens"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    token = Column(String, unique=True, nullable=False, index=True, default=new_screen_token)
    name = Column(String, nullable=False)
    # "auto" follows the TV's own shape; "portrait"/"landscape" force it.
    orientation = Column(String, nullable=False, default="auto")
    # Turns the whole picture, for a TV hung on its side whose browser
    # can't rotate its own output.
    rotate = Column(Integer, nullable=False, default=0)
    layout = Column(String, nullable=False, default="columns")  # columns | featured
    columns = Column(Integer, nullable=False, default=0)        # 0 = choose for the shape
    section_ids = Column(JSON, nullable=True)                   # None = every section
    show_descriptions = Column(Boolean, nullable=False, default=True)
    show_header = Column(Boolean, nullable=False, default=True)
    page_seconds = Column(Integer, nullable=False, default=15)
    # What the owner told us about the display (routers/screens.py
    # DisplayIn): its kind, make and model, size, viewing distance, and the
    # drawing choices worked out from them. None until it's set up, and
    # then the TV falls back to its own window shape.
    display = Column(JSON, nullable=True)
    # What the TV's browser itself reports: window size, pixel ratio and
    # browser, so the dashboard can spot a mismatch with `display`.
    reported = Column(JSON, nullable=True)
    # Until when the TV shows the edge-and-shape test card instead of the menu.
    test_until = Column(DateTime, nullable=True)
    last_seen_at = Column(DateTime, nullable=True)
    # A QR code in the corner that opens the website menu on a phone.
    show_qr = Column(Boolean, nullable=False, default=False)
    show_photos = Column(Boolean, nullable=False, default=False)   # item photos in the rows, not just featured
    language = Column(String, nullable=False, default="primary")    # primary | alt | both
    location_id = Column(Integer, ForeignKey("locations.id", ondelete="SET NULL"), nullable=True)  # None = primary
    # Offline alerts (app/alerts.py): whether to send them, and since when
    # this screen has been reported offline (None while it's fine).
    alerts = Column(Boolean, nullable=False, default=True)
    offline_since = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    slides = relationship("Slide", back_populates="screen", cascade="all, delete-orphan",
                          order_by="Slide.position")


class Slide(Base):
    """An extra full-screen card a TV shows between menu pages: an
    announcement or a picture, optionally only on some days or hours."""
    __tablename__ = "slides"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    screen_id = Column(Integer, ForeignKey("screens.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String, nullable=False, default="announcement")  # announcement | image | video
    # How an announcement is laid out: headline | price | photo_caption | split.
    # The photo ones use upload_id as well as the title and text.
    style = Column(String, nullable=False, default="headline")
    title = Column(String, nullable=True)
    body = Column(Text, nullable=True)
    upload_id = Column(Integer, ForeignKey("uploads.id", ondelete="SET NULL"), nullable=True)
    seconds = Column(Integer, nullable=False, default=10)
    position = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    # Schedule, in the store's own time zone. Any part left empty is "always".
    start_date = Column(String, nullable=True)   # YYYY-MM-DD
    end_date = Column(String, nullable=True)
    days = Column(JSON, nullable=True)           # [0..6], Monday = 0
    start_time = Column(String, nullable=True)   # HH:MM
    end_time = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    screen = relationship("Screen", back_populates="slides")
    upload = relationship("Upload")


class Upload(Base):
    """An image the store uploaded, re-encoded by the server. Served at
    /media/<filename>; the name is random, so it can't be guessed."""
    __tablename__ = "uploads"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String, unique=True, nullable=False)
    width = Column(Integer, nullable=False)
    height = Column(Integer, nullable=False)
    bytes = Column(Integer, nullable=False)
    kind = Column(String, nullable=False, default="image")          # image | video (an MP4 as uploaded)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class StaffLink(Base):
    """The shop's one staff link: whoever has the link and the PIN can flip
    Sold out and Featured from a phone, and nothing else. Replacing it (new
    link or new PIN) or turning it off signs every staff phone out."""
    __tablename__ = "staff_links"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, unique=True)
    token = Column(String, unique=True, nullable=False, index=True)
    pin_hash = Column(String, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class StaffSession(Base):
    """A phone that has unlocked the staff link. A different table from
    owner sessions, so a staff token can never pass `current_user`."""
    __tablename__ = "staff_sessions"

    id = Column(Integer, primary_key=True)
    link_id = Column(Integer, ForeignKey("staff_links.id", ondelete="CASCADE"), nullable=False, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String, unique=True, nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_used_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    # Which location this phone is at (the staff link is the brand's).
    location_id = Column(Integer, ForeignKey("locations.id", ondelete="SET NULL"), nullable=True)


class SquareConnection(Base):
    """A store's link to its Square account. Tokens are stored encrypted
    (square.py); `sync_cursor` is Square's `latest_time` from the last sync,
    so the next one asks only for what changed since."""
    __tablename__ = "square_connections"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, unique=True)
    merchant_id = Column(String, nullable=False, index=True)
    merchant_name = Column(String, nullable=True)
    location_id = Column(String, nullable=True)
    location_name = Column(String, nullable=True)
    access_token = Column(Text, nullable=False)
    refresh_token = Column(Text, nullable=False)
    token_expires_at = Column(DateTime, nullable=True)
    token_refreshed_at = Column(DateTime, nullable=True)
    sync_cursor = Column(String, nullable=True)
    last_synced_at = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)
    needs_reconnect = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class SquareOAuthState(Base):
    """The one-time `state` that ties Square's redirect back to the store
    that started it. Only a hash is kept; it lasts 10 minutes."""
    __tablename__ = "square_oauth_states"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    state_hash = Column(String, unique=True, nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)


class InstagramConnection(Base):
    """A store's link to its Instagram professional account, for posting
    today's menu to its story (instagram.py). The token is a long-lived
    Instagram User token (60 days, renewed weekly), stored encrypted."""
    __tablename__ = "instagram_connections"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, unique=True)
    ig_user_id = Column(String, nullable=False, index=True)
    username = Column(String, nullable=True)
    access_token = Column(Text, nullable=False)
    token_expires_at = Column(DateTime, nullable=True)
    token_refreshed_at = Column(DateTime, nullable=True)
    needs_reconnect = Column(Boolean, nullable=False, default=False)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class InstagramOAuthState(Base):
    """The one-time `state` that ties Instagram's redirect back to the store
    that started it. Only a hash is kept; it lasts 10 minutes."""
    __tablename__ = "instagram_oauth_states"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    state_hash = Column(String, unique=True, nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)


class StoryPost(Base):
    """One story sent to Instagram. Instagram fetches the picture from a
    public address (/api/instagram/story-image/<image_key>.jpg), so it's kept
    here until it's posted or has failed, then dropped; the row stays a day
    as a record, for the daily limit."""
    __tablename__ = "story_posts"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    image_key = Column(String, unique=True, nullable=False, index=True)
    image = Column(LargeBinary, nullable=True)
    status = Column(String, nullable=False, default="posting")     # posting | posted | failed
    error = Column(Text, nullable=True)
    container_id = Column(String, nullable=True)
    media_id = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)


class Subscription(Base):
    """A shop's Stripe subscription to Menu Control Pro, as Stripe last told us.
    Stripe holds the card and the invoices; this is only what's needed to
    know the plan and to send the owner to Stripe's own pages."""
    __tablename__ = "subscriptions"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    customer_id = Column(String, nullable=True, index=True)
    subscription_id = Column(String, nullable=True, index=True)
    item_id = Column(String, nullable=True)            # the subscription item whose quantity is the locations
    status = Column(String, nullable=True)             # Stripe's: active, trialing, past_due, canceled, ...
    quantity = Column(Integer, nullable=True)
    current_period_end = Column(DateTime, nullable=True)
    cancel_at_period_end = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class PairingRequest(Base):
    """A TV waiting to be paired. The TV shows `code`; the owner types it
    into the dashboard. Only the TV knows `secret`, so only it can collect
    the screen token once the code is claimed."""
    __tablename__ = "pairing_requests"

    id = Column(Integer, primary_key=True)
    code = Column(String, unique=True, nullable=False, index=True)
    secret_hash = Column(String, unique=True, nullable=False, index=True)
    screen_id = Column(Integer, ForeignKey("screens.id", ondelete="CASCADE"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)


# Tables whose rows show on the website menu. A write to any of them, or to
# the Store row itself, moves that store's version on. Screens and slides
# aren't here: they only reach TVs, whose feed carries its own ETag.
class Location(Base):
    """One of a brand's shops. The menu is the brand's; each location has
    its own marks (sold out, coming soon, hidden) and, if wanted, its own
    prices, its own screens, and its own website-menu id.

    The primary location is the shop as it was before there were locations:
    its marks live on the Item rows themselves, so a one-shop brand works
    exactly as before. Other locations keep theirs in ItemState."""
    __tablename__ = "locations"

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    public_id = Column(String, unique=True, nullable=False, index=True, default=new_public_id)
    position = Column(Integer, nullable=False, default=0)
    is_primary = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class ItemState(Base):
    """An item at a location that isn't the primary one. No row = available
    at the menu's own prices."""
    __tablename__ = "item_states"
    __table_args__ = (UniqueConstraint("location_id", "item_id"),)

    id = Column(Integer, primary_key=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String, nullable=False, default="available")    # available | sold_out | coming_soon | hidden
    price_override = Column(JSON, nullable=True)                     # [{label, amount}], or None for the menu's


_VERSIONED = (Section, Item, Location, ItemState)


@event.listens_for(Session, "before_flush")
def _bump_store_versions(session, _flush_context, _instances):
    store_ids = set()
    for obj in (*session.new, *session.dirty, *session.deleted):
        if isinstance(obj, _VERSIONED):
            if obj in session.dirty and not session.is_modified(obj, include_collections=False):
                continue
            if obj.store_id is not None:
                store_ids.add(obj.store_id)
        elif isinstance(obj, Store) and obj in session.dirty and obj not in session.deleted:
            if session.is_modified(obj, include_collections=False):
                store_ids.add(obj.id)
    for sid in store_ids:
        store = session.get(Store, sid)
        if store is not None and store not in session.deleted:
            store.version = (store.version or 0) + 1
