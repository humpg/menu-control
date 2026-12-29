# Menu Control

A menu board for a food or drink shop that the shop runs itself. You keep
the menu in one place, on a small computer in the shop, and it shows on the
screens behind the counter. Change a price or mark something sold out from
a phone, and every screen follows within a few seconds.

It is free and open source. There is no account to buy and no monthly fee,
and your menu never leaves your shop.

**See it working:** there is a live demo, with made-up shops, at
https://menuboard.fly.dev. It shows a little more than a shop's own copy
includes; [What this version leaves out](#what-this-version-leaves-out)
lists the difference.

## What it does

- **The menu.** Sections, items, sizes and prices, tags, allergens, and
  sold out, featured or hidden for each item. Drag to reorder. Start from a
  template (ice cream, coffee, bakery, cheesesteak) or a blank menu.
- **Screens.** Any TV, monitor or projector that can open a web page. A
  screen shows a code, you type the code into the dashboard, and it is
  paired. The text is sized to fit and long menus turn into pages.
- **Slides.** Pictures or text between menu pages, on a schedule you set.
- **Look.** Presets, colors, fonts, text size and your logo, with a live
  preview.
- **Staff phones.** A link and a PIN that let staff flip Sold out and
  Featured, and nothing else.
- **Your team.** The owner invites managers by link.
- **When the network drops.** A screen that restarts with no connection
  still shows the last menu it had.

## Where it stands

- **Works today** on an ordinary computer. It has been run and tested on a
  Mac.
- **Raspberry Pi: not yet.** The plan is one Raspberry Pi that runs the app
  and shows the menu on a TV. That has not been run on a real Pi yet, and
  the setup guide is not written. Until it is, treat this as something to
  try, not something to depend on in your shop.

## Try it on your computer

You need Python 3.11 and Node.js 20 or newer. These commands are for a Mac
or Linux.

```sh
# 1. The server and its libraries
cd backend
python3.11 -m venv .venv
./.venv/bin/pip install -r requirements.txt

# 2. Build the web pages
cd ../frontend
npm ci
npm run build

# 3. Start it as one shop's own copy
cd ../backend
ONE_SHOP=1 ./.venv/bin/uvicorn app.main:app --port 8000
```

Then:

1. Open http://localhost:8000. The first page sets up your shop and makes
   you its owner. After that, nobody else can sign up; the rest of the team
   joins by your invitation.
2. Open http://localhost:8000/tv in another window. That is a screen. It
   shows a code.
3. In the dashboard, go to **Screens** and type the code in.

To reach it from a phone or a TV on the same network, add `--host 0.0.0.0`
to the last command and use the computer's network address in place of
`localhost`.

To run the tests:

```sh
cd backend
./.venv/bin/pip install -r requirements-dev.txt
./.venv/bin/python -m pytest tests -q
```

## What this version leaves out

A shop's own copy has no address on the internet, so anything a customer's
phone would have to reach is switched off:

- no menu on your website
- no QR code that opens the menu
- no connection to Square

And there is no email, so a forgotten password is reset on the computer
itself. This prints a link that works once, for 30 minutes:

```sh
cd backend
./.venv/bin/python -m app.resetlink you@example.com
```

## Good to know before you use it in a shop

- **Keep it on a network you trust.** It serves plain web pages, without
  the encryption a public website has. Use the staff Wi-Fi, not the guest
  Wi-Fi, and don't open it to the internet.
- **Your data is two things in one folder.** `backend/data/` holds one
  database file and your pictures. Copy that folder somewhere safe now and
  then. Starting the app with `NIGHTLY_BACKUPS=1` also keeps the last 14
  nightly copies of the database in `backend/data/backups`, on the same
  disk.
- **Allergens show only what you type in.** The app passes your allergen
  notes along. It doesn't check them, and it is not a guarantee to your
  customers.
- **Nobody is on call.** This is shared as it is, with no promise of
  support or fixes.

## What else is in the code

The same code can run as a hosted service for many shops: leave `ONE_SHOP`
off. That mode has sign-up, paid plans through Stripe, a Square connection,
posting to Instagram, a website menu and email. Each part stays off until
its settings are present. This release doesn't document or support them.

## How it's built

- **Backend:** Python with FastAPI and SQLAlchemy, storing everything in
  one SQLite file. The code is in `backend/app`, the tests in
  `backend/tests`.
- **Frontend:** React, Vite and Tailwind, in `frontend/`. It builds into
  `backend/static`, which the backend serves, so one program runs the
  whole thing.
- **Screens** ask the server for changes every 5 seconds and keep the last
  menu in the browser.
- **Nothing calls home.** The fonts are bundled, there is no tracking, and
  the app contacts an outside service only if you switch one on.

## Licence

Menu Control. Copyright (C) 2026 Neil Humphreys Goldenthal.

This program is free software: you can redistribute it and/or modify it
under the terms of the GNU Affero General Public License as published by
the Free Software Foundation, version 3.

This program is distributed in the hope that it will be useful, but WITHOUT
ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
FITNESS FOR A PARTICULAR PURPOSE. See the GNU Affero General Public License
for more details.

The full text is in [LICENSE](LICENSE). In plain words: you may use, copy
and change this for free. If you change it and let other people use your
version over a network, you must offer them your changed source code under
this same licence.

The fonts and libraries it uses belong to their own authors and keep their
own licences.
