"""Importing a menu from a file: a spreadsheet saved as CSV, or Menu Control's
own JSON. Every row goes through the same rules as the editor
(menu.ItemFields), and nothing is written until the whole file is clean.

CSV: a header row, then one row per item.
    section, name, description, prices, tags, allergens, calories, sold_out, coming_soon, featured, hidden,
    name_alt, description_alt (the menu's second language)
  - prices   "4.50", or sizes: "Small 4.50; Large 5.50"
  - tags     "Vegan; GF"
  - allergens by name or key: "Milk; Tree nuts" or "milk; tree_nuts"
  - sold_out / coming_soon / featured / hidden   yes/no (optional columns)
  Only section and name are required; columns can be in any order.

JSON: {"sections": [{"name", "description", "items": [{"name", "description",
       "prices": [{"label", "amount"}], "tags", "allergens", "sold_out",
       "coming_soon", "featured", "hidden"}]}], "theme": {...}}   (theme optional)
"""
import csv
import io
import json
import re

from pydantic import ValidationError

from app.menu import ALLERGENS, ItemFields, SectionFields, apply_item

MAX_BYTES = 1_000_000
MAX_SECTIONS = 40
MAX_ITEMS_PER_SECTION = 150

_BY_LABEL = {**{k: k for k in ALLERGENS}, **{v.lower(): k for k, v in ALLERGENS.items()},
             "dairy": "milk", "egg": "eggs", "tree nut": "tree_nuts", "treenuts": "tree_nuts", "nuts": "tree_nuts",
             "peanut": "peanuts", "red 40": "red_40", "yellow 5": "yellow_5_6", "yellow 6": "yellow_5_6",
             "yellow 5/6": "yellow_5_6", "blue 1": "blue_1"}
_TRUE = {"yes", "y", "true", "1", "x"}


class ImportProblem(Exception):
    pass


def _split(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [p.strip() for p in re.split(r"[;|,]", str(value)) if p.strip()]


def _allergens(value, where, problems) -> list[str]:
    out = []
    for a in _split(value):
        key = _BY_LABEL.get(a.lower())
        if key is None:
            problems.append(f"{where}: unknown allergen “{a}”.")
        elif key not in out:
            out.append(key)
    return out


_PRICE = re.compile(r"^(?P<label>.*?)\s*\$?(?P<amount>\d+(?:\.\d{1,2})?)$")


def _prices(value, where, problems) -> list[dict]:
    if isinstance(value, list):
        return value
    out = []
    for part in [p.strip() for p in str(value or "").split(";") if p.strip()]:
        m = _PRICE.match(part)
        if not m:
            problems.append(f"{where}: can't read the price “{part}”. Use 4.50, or Small 4.50; Large 5.50.")
            continue
        out.append({"label": m["label"].strip().rstrip(":"), "amount": float(m["amount"])})
    return out


def _flag(value) -> bool:
    return value is True or str(value or "").strip().lower() in _TRUE


def _from_csv(text: str) -> dict:
    reader = csv.DictReader(io.StringIO(text))
    fields = [(f or "").strip().lower() for f in (reader.fieldnames or [])]
    if "name" not in fields or "section" not in fields:
        raise ImportProblem("The first row must be column names, including “section” and “name”.")
    reader.fieldnames = fields
    sections: dict[str, dict] = {}
    for row in reader:
        name = (row.get("name") or "").strip()
        if not name and not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue                          # blank line
        section = (row.get("section") or "").strip() or "Menu"
        sections.setdefault(section, {"name": section, "items": []})["items"].append({**row, "_line": reader.line_num})
    return {"sections": list(sections.values())}


def parse(text: str, fmt: str) -> tuple[dict, list[str]]:
    """The menu in the file, checked, as {sections, theme}; and any problems.
    Nothing is written here."""
    if len(text.encode()) > MAX_BYTES:
        raise ImportProblem("That file is too big. Keep it under 1 MB.")
    if fmt == "csv":
        raw = _from_csv(text)
    elif fmt == "json":
        try:
            raw = json.loads(text)
        except ValueError as e:
            raise ImportProblem(f"That isn't valid JSON ({e.msg}, line {e.lineno}).")
        if not isinstance(raw, dict) or not isinstance(raw.get("sections"), list):
            raise ImportProblem("The JSON needs a “sections” list.")
    else:
        raise ImportProblem("Use a .csv or .json file.")

    problems: list[str] = []
    sections = []
    if len(raw["sections"]) > MAX_SECTIONS:
        problems.append(f"Up to {MAX_SECTIONS} sections.")
    for si, sec in enumerate(raw["sections"][:MAX_SECTIONS]):
        sname = str(sec.get("name") or "").strip()
        try:
            sf = SectionFields(name=sname, description=sec.get("description"), name_alt=sec.get("name_alt"),
                               description_alt=sec.get("description_alt"))
        except ValidationError as e:
            problems.append(f"Section {si + 1}: {e.errors()[0]['msg'].replace('Value error, ', '')}")
            continue
        items = []
        raw_items = sec.get("items") or []
        if len(raw_items) > MAX_ITEMS_PER_SECTION:
            problems.append(f"“{sname}”: up to {MAX_ITEMS_PER_SECTION} items per section.")
        for ii, it in enumerate(raw_items[:MAX_ITEMS_PER_SECTION]):
            where = f"Line {it['_line']}" if "_line" in it else f"“{sname}” item {ii + 1}"
            if not str(it.get("name") or "").strip():
                problems.append(f"{where}: every item needs a name.")
                continue
            prices = _prices(it.get("prices"), where, problems)
            allergens = _allergens(it.get("allergens"), where, problems)
            try:
                f = ItemFields(name=str(it.get("name") or "").strip(), description=it.get("description") or None,
                               prices=prices, tags=_split(it.get("tags")), allergens=allergens,
                               is_sold_out=_flag(it.get("sold_out")) and not _flag(it.get("coming_soon")),
                               is_coming_soon=_flag(it.get("coming_soon")), is_featured=_flag(it.get("featured")),
                               calories=(str(it["calories"]).strip() or None) if it.get("calories") not in (None, "") else None,
                               name_alt=it.get("name_alt") or None, description_alt=it.get("description_alt") or None,
                               is_hidden=_flag(it.get("hidden")))
            except ValidationError as e:
                err = e.errors()[0]
                field = ".".join(str(x) for x in err["loc"]) or "item"
                problems.append(f"{where} ({field}): {err['msg'].replace('Value error, ', '')}")
                continue
            items.append(f)
        sections.append((sf, items))

    theme = raw.get("theme") if fmt == "json" else None
    if theme is not None:
        from app.routers.brand import ThemeIn
        try:
            theme = ThemeIn(**theme).model_dump(exclude={"logo_upload_id"})
        except ValidationError as e:
            problems.append(f"Theme: {e.errors()[0]['msg'].replace('Value error, ', '')}")
            theme = None
    return {"sections": sections, "theme": theme}, problems


def summary(parsed: dict) -> dict:
    return {
        "sections": [{"name": sf.name, "items": len(items),
                      "sample": [f.name for f in items[:4]]} for sf, items in parsed["sections"]],
        "items": sum(len(items) for _, items in parsed["sections"]),
        "theme": bool(parsed["theme"]),
    }


def apply(db, store, parsed: dict, mode: str):
    """Write the parsed menu into the store: added after what's there, or
    replacing it. One transaction: it all goes in, or none of it does."""
    from app.models import Item, Section
    if mode == "replace":
        for s in db.query(Section).filter(Section.store_id == store.id).all():
            db.delete(s)
        db.flush()
        start = 0
    else:
        last = db.query(Section).filter(Section.store_id == store.id).order_by(Section.position.desc()).first()
        start = (last.position + 1) if last else 0
    existing = db.query(Section).filter(Section.store_id == store.id).count() if mode == "add" else 0
    if existing + len(parsed["sections"]) > MAX_SECTIONS:
        raise ImportProblem(f"That would make {existing + len(parsed['sections'])} sections; a menu can have up to {MAX_SECTIONS}.")
    for n, (sf, items) in enumerate(parsed["sections"]):
        section = Section(store_id=store.id, name=sf.name, description=sf.description, position=start + n,
                          name_alt=sf.name_alt, description_alt=sf.description_alt)
        db.add(section)
        db.flush()
        for pos, f in enumerate(items):
            item = Item(store_id=store.id, section_id=section.id, position=pos)
            apply_item(item, f)
            db.add(item)
    if parsed["theme"]:
        store.theme = {**(store.theme or {}), **parsed["theme"]}
    db.commit()
