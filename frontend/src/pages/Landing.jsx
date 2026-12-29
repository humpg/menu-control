import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { session } from '../lib/api';
import WebMenu from '../menu/WebMenu';
import LiveDemo, { shownTo, useSite } from '../components/LiveDemo';
import { PRICE, PRO_FEATURES, freeFeatures, priceLine } from '../lib/plans';

// The front page. The demo in the middle is the live sample shop
// (components/LiveDemo.jsx).
// Nothing here says a shop needs no POS: a shop that keeps its items in
// Square can connect it, once that is switched on (square_available).
//
// The page has two faces. On a site that takes shops it offers sign-up and
// shows the plans. On a demo site (backend app/demo.py, DEMO_SITE=1) it
// says the software is free and open source and links to the code, with no
// sign-up, prices or terms.

// Where the code is published: what the demo's "Get it on GitHub" opens.
const SOURCE_URL = 'https://github.com/humpg/menu-control';

const STEPS = [
  ['Build your menu', 'Start from an ice cream, café, bakery or cheesesteak template, with a section for today’s specials ready to fill. Or start from scratch.'],
  ['Pair the screens in your shop', 'Any TV, monitor or projector with a web browser, or a streaming stick plugged in. Open the address on it and type the code it shows into your phone.'],
  ['Paste one line', 'Add your menu to Squarespace, Wix, WordPress or any website. It matches your in-store menus and stays in step with them.'],
];
const FEATURES = [
  ['Today’s specials in seconds', 'Put up the day’s features at opening, from your phone or your team’s. Your in-store menus change within seconds, your website within half a minute.'],
  ['Sold out, coming soon, or hidden', 'One tap when something runs out. Tease what’s on its way, or take something off the menus without deleting it.'],
  ['Fits any screen', 'Text shrinks to fit each screen, and a long menu turns into pages that rotate.'],
  ['A QR code on the counter', 'Print a table tent. Customers open your menu, and its allergen filter, on their own phones.'],
  ['Your look', 'Your colors, fonts and logo, the same on every screen.'],
  ['Announcements on a schedule', 'Photos and messages between menu pages, on the days and hours you choose.'],
  ['No app to install on the TV', 'It runs in the browser your screen already has. If the internet drops, your in-store menus keep showing.'],
];

function Card({ title, kicker, children }) {
  return (
    <div className="bg-white border border-line rounded-2xl p-5 shadow-sm">
      <div className="text-xs font-bold uppercase tracking-widest text-muted">{kicker}</div>
      <h3 className="font-bold text-lg mt-1">{title}</h3>
      <div className="text-sm text-ink-soft mt-2 space-y-2">{children}</div>
    </div>
  );
}

function Source({ name, badge, tone, children }) {
  return (
    <div className="rounded-xl border border-line p-3">
      <div className="flex items-center gap-2">
        <span className="font-semibold text-ink flex-1">{name}</span>
        <span className={`text-[11px] font-bold rounded-full px-2 py-0.5 ${tone}`}>{badge}</span>
      </div>
      <p className="mt-1">{children}</p>
    </div>
  );
}

// A still picture of the phone's Add form, so the card shows what it means.
function MiniAdd() {
  return (
    <div aria-hidden className="rounded-xl border border-line bg-[#F4F3EF] p-2.5 mt-1 space-y-2">
      <div className="flex gap-1.5">
        <span className="flex-1 rounded-lg bg-white border border-line px-2.5 py-1.5 text-ink">Peach Cobbler</span>
        <span className="w-16 rounded-lg bg-white border border-line px-2.5 py-1.5 text-ink">5.75</span>
      </div>
      <div className="flex items-center gap-1.5 text-xs">
        <span className="rounded-full bg-ink text-white px-2.5 py-1 font-semibold">★ Feature</span>
        <span className="rounded-full bg-white border border-line px-2.5 py-1 font-semibold">Coming soon</span>
        <span className="flex-1" />
        <span className="rounded-full bg-ink text-white px-3.5 py-1 font-bold">Add</span>
      </div>
    </div>
  );
}

// The allergen filter, shown for what it is: a customer on their phone
// ticking what they avoid, beside why it matters to a shop.
const ALLERGEN_POINTS = [
  ['Every item says what it contains', 'You tick its allergens once, when you add it. Milk, eggs, peanuts, tree nuts, wheat, gluten, soy, sesame, fish, shellfish and coconut.'],
  ['Including the color dyes', 'Red 40, Yellow 5 & 6 and Blue 1, which parents ask about and most menus leave out.'],
  ['Always the menu you have today', 'It’s the same menu as your screens, so the special you added at opening can be filtered too, and sold-out items stay marked.'],
  ['Where customers look', 'On your website, your menu page, and the QR code on the counter, with a note about shared equipment.'],
];

function AllergenSection({ menu }) {
  return (
    <section className="bg-white border-y border-line">
      <div className="max-w-5xl mx-auto px-5 py-14 grid md:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] gap-10 items-center">
        <figure className="m-0 order-2 md:order-1 flex flex-col items-center">
          <figcaption className="text-xs sm:text-sm font-semibold mb-2">A customer’s phone</figcaption>
          <div className="w-full max-w-[340px] rounded-[2.2rem] border-[10px] border-[#111] bg-paper shadow-xl overflow-hidden">
            <div className="h-[560px] overflow-y-auto">
              <WebMenu menu={menu} options={{ heading: true, allergens: 'filter', maxColumns: 1, descriptions: false }} />
            </div>
          </div>
          <p className="text-sm text-ink-soft mt-3 text-center">Try it: tap <strong>Milk</strong>, or <strong>Blue 1</strong>.</p>
        </figure>
        <div className="order-1 md:order-2">
          <div className="text-xs font-bold uppercase tracking-widest text-muted">Allergen filter</div>
          <h2 className="text-2xl sm:text-3xl font-bold tracking-tight mt-1">“Is there anything without nuts?” Answered before they ask.</h2>
          <p className="text-ink-soft mt-3">
            Customers tick what they need to avoid, and the menu shows only what’s left, with what each item contains.
            Fewer questions at a busy counter, and a better answer for the people who need one.
          </p>
          <ul className="mt-6 space-y-4">
            {ALLERGEN_POINTS.map(([title, body]) => (
              <li key={title} className="flex gap-3">
                <span aria-hidden className="mt-1.5 w-2 h-2 rounded-full bg-ok shrink-0" />
                <div>
                  <div className="font-semibold">{title}</div>
                  <div className="text-sm text-ink-soft">{body}</div>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <FdaList />
    </section>
  );
}

// The allergens Menu Control offers, set against the FDA's own list: the nine
// major food allergens packaged food must name, plus what customers also
// ask about. Every claim here is checked against the FDA pages linked
// below it (November 2026).
const FDA_NINE = ['Milk', 'Eggs', 'Fish', 'Crustacean shellfish', 'Tree nuts', 'Peanuts', 'Wheat', 'Soybeans', 'Sesame'];
const ALSO_ASKED = [
  ['Gluten', 'Wheat is the major allergen. “Gluten-free” has its own FDA meaning: under 20 parts per million of gluten.'],
  ['Coconut', 'In January 2025 the FDA stopped counting coconut as a tree nut on labels. Menu Control keeps it as its own choice, so a coconut allergy can still be filtered.'],
  ['Red 40, Yellow 5 & 6, Blue 1', 'Certified color additives that packaged food must name in its ingredients. In April 2025 the FDA announced a plan to phase these dyes out.'],
];
const FDA_SOURCES = [
  ['FDA: Food allergies', 'https://www.fda.gov/food/food-labeling-nutrition/food-allergies'],
  ['FDA: Allergen labeling questions and answers', 'https://www.fda.gov/food/food-allergensgluten-free-guidance-documents-regulatory-information/frequently-asked-questions-food-allergen-labeling-guidance-industry'],
  ['FDA: Gluten and food labeling', 'https://www.fda.gov/food/nutrition-education-resources-materials/gluten-and-food-labeling'],
  ['FDA: Color additives in foods', 'https://www.fda.gov/food/color-additives-information-consumers/color-additives-foods'],
  ['21 CFR 101.22(k): naming certified colors', 'https://www.law.cornell.edu/cfr/text/21/101.22'],
];

function FdaList() {
  return (
    <div className="max-w-5xl mx-auto px-5 pb-14">
      <div className="rounded-2xl border border-line bg-paper p-5 sm:p-7">
        <div className="text-xs font-bold uppercase tracking-widest text-muted">Built on the FDA’s list</div>
        <h3 className="text-xl sm:text-2xl font-bold tracking-tight mt-1">The same nine allergens customers know from packaged food</h3>
        <p className="text-ink-soft mt-2 max-w-3xl">
          U.S. law requires packaged food to name nine major food allergens: the eight in the Food Allergen Labeling and
          Consumer Protection Act of 2004, plus sesame, added by the FASTER Act from January 1, 2023. Food made at your counter
          usually has no label at all, which is why customers ask. Menu Control uses the same nine, so your menu answers in the terms
          they already trust.
        </p>
        <div className="flex flex-wrap gap-2 mt-5" aria-label="The FDA's nine major food allergens">
          {FDA_NINE.map((a, i) => (
            <span key={a} className="inline-flex items-center gap-2 rounded-full border border-line bg-white pl-1.5 pr-3 py-1 text-sm font-semibold">
              <span aria-hidden className="w-6 h-6 rounded-full bg-ink text-white text-[11px] font-bold flex items-center justify-center tabular-nums">{i + 1}</span>
              {a}
            </span>
          ))}
        </div>
        <div className="text-xs font-bold uppercase tracking-widest text-muted mt-7">And what customers also ask about</div>
        <div className="grid sm:grid-cols-3 gap-4 mt-2">
          {ALSO_ASKED.map(([name, body]) => (
            <div key={name} className="rounded-xl border border-line bg-white p-4">
              <div className="font-semibold">{name}</div>
              <p className="text-sm text-ink-soft mt-1">{body}</p>
            </div>
          ))}
        </div>
        <p className="text-xs text-muted mt-5">
          Menu Control shows the allergens each shop enters for its own recipes. It helps customers choose; it isn’t a
          certification, and shared equipment still means asking.
        </p>
        <p className="text-xs text-muted mt-2">
          Sources:{' '}
          {FDA_SOURCES.map(([label, href], i) => (
            <span key={href}>{i > 0 && ' · '}<a href={href} target="_blank" rel="noopener noreferrer" className="underline">{label}</a></span>
          ))}
        </p>
      </div>
    </div>
  );
}

// The three ways a screen in the shop can show the menu. What each says
// follows src/lib/displays.js (which TVs have a browser, which sticks need
// one installed, which can't open web pages) and player/README.md. The
// player kit isn't built or sold yet, so it says Coming soon and gives no
// price.
function ScreenArt({ kind }) {
  const tv = <><rect x="14" y="8" width="132" height="76" rx="5" fill="#111" /><rect x="20" y="14" width="120" height="64" rx="2" fill="currentColor" opacity=".9" />
    <rect x="30" y="24" width="44" height="5" rx="2.5" fill="#fff" opacity=".9" />
    {[36, 46, 56, 66].map((y) => <g key={y}><rect x="30" y={y} width="62" height="3.5" rx="1.75" fill="#fff" opacity=".55" /><rect x="116" y={y} width="14" height="3.5" rx="1.75" fill="#fff" opacity=".55" /></g>)}
    <rect x="60" y="84" width="40" height="4" rx="2" fill="#111" /></>;
  return (
    <svg viewBox="0 0 160 96" className="w-full h-auto text-ink" aria-hidden>
      {tv}
      {kind === 'stick' && <g><rect x="140" y="58" width="16" height="7" rx="2" fill="#555" /><rect x="148" y="52" width="8" height="19" rx="3" fill="#333" /></g>}
      {kind === 'pi' && <g>
        <path d="M146 62 C 152 62, 152 74, 146 78" stroke="#555" strokeWidth="2" fill="none" />
        <rect x="124" y="76" width="30" height="16" rx="3" fill="#c51a4a" /><circle cx="131" cy="84" r="2" fill="#fff" opacity=".8" />
      </g>}
      {kind === 'browser' && <g fill="none" stroke="#fff" strokeWidth="1.3" opacity=".9">
        <circle cx="128" cy="26" r="6" /><ellipse cx="128" cy="26" rx="2.6" ry="6" /><path d="M122 26h12" />
      </g>}
    </svg>
  );
}

const SCREEN_OPTIONS = [
  { key: 'browser', name: 'The TV’s own browser', kicker: 'Nothing to buy', badge: 'Available', tone: 'bg-ok/10 text-ok',
    lead: 'Many smart TVs can open a web page by themselves. Open the address, type the code it shows into your phone, and you’re done.',
    works: ['Samsung (the Internet app)', 'LG (the Web Browser app)', 'Commercial displays that open a web address at start-up', 'Any monitor with a computer behind it'],
    best: 'Shops whose TV already has a browser.' },
  { key: 'stick', name: 'A streaming stick', kicker: 'Any TV with HDMI', badge: 'Available', tone: 'bg-ok/10 text-ok',
    lead: 'No browser on the TV, or an older TV? Plug a streaming stick into a spare HDMI port, install a free browser on it, and open the address there.',
    works: ['Fire TV Stick or Cube, with Amazon’s Silk Browser', 'Chromecast with Google TV or Google TV Streamer, with a browser from Google Play'],
    note: 'Roku, Apple TV and Vizio SmartCast can’t open web pages. A Roku or Vizio TV still works with one of these sticks plugged in.',
    best: 'Roku, Vizio and older TVs, and monitors.' },
  { key: 'pi', name: 'The Menu Control player', kicker: 'Plug in and forget', badge: 'Coming soon', tone: 'bg-soon/10 text-soon',
    lead: 'A small box made for one job. Plug it into the TV’s HDMI port and into power, and it opens your menu full screen by itself, every time.',
    works: ['No remote, keyboard or browser to set up', 'Joins your Wi-Fi from your phone, or just plug in a network cable', 'Says on screen when the Wi-Fi changes, and how to fix it'],
    best: 'Wall screens nobody wants to touch again.' },
];

// Free and Pro (backend app/billing.py).
function Pricing({ signedIn, square }) {
  const card = 'bg-white rounded-2xl shadow-sm p-6 flex flex-col';
  return (
    <section id="pricing" className="max-w-4xl mx-auto px-5 py-12">
      <div className="text-xs font-bold uppercase tracking-widest text-muted text-center">Pricing</div>
      <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-center mt-1">Free for one shop. Pro when you want more.</h2>
      <p className="text-center text-ink-soft mt-2">Every new shop gets {PRICE.trialDays} days of Pro, with no card. Then stay on Free, or keep Pro.</p>
      <div className="grid md:grid-cols-2 gap-4 mt-8">
        <div className={`${card} border border-line`}>
          <h3 className="font-bold text-lg">Free</h3>
          <div className="mt-1"><span className="text-3xl font-bold">$0</span> <span className="text-muted">for good</span></div>
          <ul className="text-sm text-ink-soft mt-4 space-y-1.5 list-disc pl-5 flex-1">{freeFeatures(square).map((f) => <li key={f}>{f}</li>)}</ul>
        </div>
        <div className={`${card} border-2 border-ink`}>
          <h3 className="font-bold text-lg">Pro</h3>
          <div className="mt-1"><span className="text-3xl font-bold">${PRICE.first}</span> <span className="text-muted">a month</span></div>
          <div className="text-sm text-muted">+ ${PRICE.more} a month for each extra location</div>
          <p className="text-sm font-semibold mt-4">Everything in Free, and:</p>
          <ul className="text-sm text-ink-soft mt-1.5 space-y-1.5 list-disc pl-5 flex-1">{PRO_FEATURES.map((f) => <li key={f}>{f}</li>)}</ul>
        </div>
      </div>
      <p className="text-center text-xs text-muted mt-4">
        {priceLine()}. Cancel any time. If Pro ends, nothing on your screens goes blank.
      </p>
      {!signedIn && <div className="text-center mt-6"><Link to="/signup" className="btn btn-primary">Start free</Link></div>}
    </section>
  );
}

// The demo site's last section, in place of the plans: what a shop gets by
// running its own copy, what that copy leaves out, and where to get it.
// It follows the README of the published code (what it does, what this
// version leaves out, where it stands); keep the two in step.
const OWN_COPY_HAS = [
  'The menu: sections, items, sizes and prices, tags and allergens',
  'Sold out, featured or hidden, for each item',
  'Screens: any TV, monitor or projector that can open a web page',
  'Slides between menu pages, on a schedule',
  'Your look: colors, fonts, text size and your logo',
  'Staff phones: a link and a PIN',
  'Your team, by the owner’s invitation',
];
const OWN_COPY_LACKS = [
  'The menu on your website',
  'The QR code that opens the menu on a customer’s phone, with its allergen filter',
];

function GetIt() {
  const card = 'bg-white rounded-2xl shadow-sm p-6 border border-line';
  const list = 'text-sm text-ink-soft mt-4 space-y-1.5 list-disc pl-5';
  return (
    <section id="get-it" className="max-w-4xl mx-auto px-5 py-12">
      <div className="text-xs font-bold uppercase tracking-widest text-muted text-center">Free and open source</div>
      <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-center mt-1">No account and no monthly fee. You run your own copy.</h2>
      <p className="text-center text-ink-soft mt-2 max-w-2xl mx-auto">
        Menu Control is software you download and run on a computer in your shop, and your menu stays on that computer.
        This site is a demo of it, with made-up shops.
      </p>
      <div className="grid md:grid-cols-2 gap-4 mt-8">
        <div className={card}>
          <h3 className="font-bold text-lg">In your shop’s own copy</h3>
          <ul className={list}>{OWN_COPY_HAS.map((f) => <li key={f}>{f}</li>)}</ul>
        </div>
        <div className={card}>
          <h3 className="font-bold text-lg">Shown here, but not in that copy</h3>
          <p className="text-sm text-ink-soft mt-4">
            A shop’s own copy has no address on the internet, so anything a customer’s phone would have to reach is switched off:
          </p>
          <ul className={`${list} !mt-2`}>{OWN_COPY_LACKS.map((f) => <li key={f}>{f}</li>)}</ul>
          <p className="text-sm text-ink-soft mt-3">
            The code for these is included, but this release doesn’t document or support running it on the internet.
          </p>
        </div>
      </div>
      <p className="text-center text-sm text-ink-soft mt-6 max-w-2xl mx-auto">
        <span className="font-semibold text-ink">Where it stands:</span> it works today on an ordinary computer.
        Running it on a Raspberry Pi hasn’t been tested yet and that guide isn’t written,
        so treat it as something to try, not something to depend on in your shop.
      </p>
      <div className="text-center mt-6">
        <a href={SOURCE_URL} className="btn btn-primary">Get it on GitHub</a>
        <p className="text-xs text-muted mt-3">The setup steps are in the README there. Free to use, copy and change under the AGPL-3.0 licence.</p>
      </div>
    </section>
  );
}

function ScreenOptions() {
  return (
    <section className="max-w-5xl mx-auto px-5 pb-14">
      <div className="text-xs font-bold uppercase tracking-widest text-muted text-center">The screens in your shop</div>
      <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-center mt-1">Use the TV you have. Three ways to put your menu on it.</h2>
      <p className="text-center text-ink-soft mt-2 max-w-2xl mx-auto">
        Any TV, monitor or projector works. Each screen pairs the same way: open the address, and type the code it shows into your phone.
        When you add a screen, Menu Control asks what it is and tells you which way fits.
      </p>
      <div className="grid md:grid-cols-3 gap-4 mt-8">
        {SCREEN_OPTIONS.map((o) => (
          <div key={o.key} className="bg-white border border-line rounded-2xl shadow-sm overflow-hidden flex flex-col">
            <div className="bg-paper border-b border-line px-8 pt-6 pb-4"><ScreenArt kind={o.key} /></div>
            <div className="p-5 flex-1 flex flex-col">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold uppercase tracking-widest text-muted flex-1">{o.kicker}</span>
                <span className={`text-[11px] font-bold rounded-full px-2 py-0.5 ${o.tone}`}>{o.badge}</span>
              </div>
              <h3 className="font-bold text-lg mt-1">{o.name}</h3>
              <p className="text-sm text-ink-soft mt-2">{o.lead}</p>
              <ul className="text-sm mt-3 space-y-1.5">
                {o.works.map((w) => (
                  <li key={w} className="flex gap-2"><span aria-hidden className="mt-1.5 w-1.5 h-1.5 rounded-full bg-ok shrink-0" /><span>{w}</span></li>
                ))}
              </ul>
              {o.note && <p className="text-xs text-muted mt-3">{o.note}</p>}
              <p className="text-sm mt-auto pt-4"><span className="font-semibold">Best for:</span> <span className="text-ink-soft">{o.best}</span></p>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

export default function Landing() {
  const signedIn = !!session.get();
  const { info, shops, setShops } = useSite();
  // Square is only named once it can be connected here.
  const square = !!info?.square_available;
  // Which face the page shows (see the top of this file). Until the server
  // has answered, `ready` is false and neither face's buttons are drawn, so
  // a demo site never flashes a sign-up button while it loads.
  const ready = !!info;
  const demo = !!info?.demo;
  // The allergen section always uses the ice cream shop: its flavors carry
  // the most allergens, dyes included. It follows taps on the demo phone.
  const allergenMenu = shownTo(shops.find((s) => s.key === 'ice_cream')?.menu);
  useEffect(() => {
    document.title = demo
      ? 'Menu Control: a free, open-source menu board for shops. Live demo'
      : 'Menu Control: change today’s menu from your phone, on every screen and your website';
  }, [demo]);
  const navButton = 'whitespace-nowrap max-[420px]:px-3 max-[420px]:text-sm';

  return (
    <div className="min-h-dvh flex flex-col">
      <header className="flex items-center justify-between px-5 py-4 max-w-5xl w-full mx-auto">
        <span className="font-bold text-lg">Menu Control</span>
        <nav className="flex gap-2">
          {signedIn ? <Link to="/app" className="btn btn-primary">Open your menu</Link> : ready && (
            <>
              <Link to="/login" className={`btn btn-ghost ${navButton}`}>Sign in</Link>
              {demo
                ? <a href={SOURCE_URL} className={`btn btn-primary ${navButton}`}>Get it on GitHub</a>
                : <Link to="/signup" className={`btn btn-primary ${navButton}`}>Get started</Link>}
            </>
          )}
        </nav>
      </header>

      <main className="flex-1">
        <section className="max-w-3xl mx-auto px-5 pt-10 pb-8 text-center">
          {demo && (
            <div className="inline-block text-xs font-bold uppercase tracking-widest rounded-full bg-ok/10 text-ok px-3 py-1 mb-5">
              Free and open source
            </div>
          )}
          <h1 className="text-4xl sm:text-5xl font-bold tracking-tight">Today’s specials, on every screen and your website. From your phone.</h1>
          <p className="mt-5 text-lg text-ink-soft">
            For shops whose offerings change from day to day. Tap what’s on today, what’s sold out and what’s coming soon,
            and the screens in your shop (any TV, monitor or projector with a web browser) and your website change with you.
            {square ? ' Keep your items in Square, or just in Menu Control.' : ''} No special hardware, no designer.
          </p>
          {demo ? (
            <>
              {/* A demo site: where to get the software, and that this page is only a demo of it. */}
              <a href={SOURCE_URL} className="btn btn-primary mt-7 text-lg px-6">Get it on GitHub</a>
              <p className="text-sm text-muted mt-3">
                This page is a live demo with made-up shops. To use Menu Control, you run your own
                copy. <a href="#get-it" className="underline">What that takes</a>
              </p>
            </>
          ) : ready && !signedIn && (
            <>
              <Link to="/signup" className="btn btn-primary mt-7 text-lg px-6">Start with a sample menu</Link>
              {info.signup_code_required && <p className="text-sm text-muted mt-3">Sign-up is by invitation while we get started.</p>}
            </>
          )}
        </section>

        <LiveDemo shops={shops} setShops={setShops} />

        {allergenMenu && <AllergenSection menu={allergenMenu} />}

        <section className="max-w-5xl mx-auto px-5 pb-14">
          <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-center">Adding to your menu is just as quick</h2>
          <p className="text-center text-ink-soft mt-2 max-w-2xl mx-auto">
            New flavor today? Put it up from the phone in the time it takes to say it. The rest of your menu lives in a simple dashboard.
          </p>
          <div className="grid md:grid-cols-3 gap-4 mt-8">
            <Card title="From the phone" kicker="Seconds">
              <p>Tap <strong>+ Add</strong>, type the name and price, and it’s on your screens and website. Mark it featured or coming soon as you add it.</p>
              <p>Your team can do it too, if you switch that on. They still can’t change or delete what you made.</p>
              <MiniAdd />
            </Card>
            <Card title="In your dashboard" kicker="Everything else">
              <p>Sizes and prices, descriptions, tags and allergens. Drag items and sections into the order customers see.</p>
              <p>Announcements and photos between menu pages, on the days and hours you choose.</p>
            </Card>
            <Card title="Bring your menu in" kicker="No retyping">
              <Source name="From a spreadsheet" badge="Available" tone="bg-ok/10 text-ok">
                Save it from Excel or Google Sheets as CSV. You see what it found before anything changes.
              </Source>
              {/* Shown only once Square can be connected here: no "Coming soon". */}
              {square && (
                <Source name="From Square" badge="Available" tone="bg-ok/10 text-ok">
                  Keep your items in Square? Menu Control follows it: new items, prices and sold-out marks.
                </Source>
              )}
            </Card>
          </div>
        </section>

        <ScreenOptions />

        <section className="bg-white border-y border-line">
          <div className="max-w-5xl mx-auto px-5 py-12 grid sm:grid-cols-3 gap-6">
            {STEPS.map(([title, body], i) => (
              <div key={title}>
                <div className="w-9 h-9 rounded-full bg-ink text-white font-bold flex items-center justify-center">{i + 1}</div>
                <h2 className="font-bold text-lg mt-3">{title}</h2>
                <p className="text-ink-soft mt-1">{body}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="max-w-5xl mx-auto px-5 py-12 grid sm:grid-cols-2 lg:grid-cols-3 gap-x-8 gap-y-6">
          {FEATURES.map(([title, body]) => (
            <div key={title}>
              <h3 className="font-bold">{title}</h3>
              <p className="text-ink-soft mt-1 text-sm">{body}</p>
            </div>
          ))}
        </section>

        {/* Last section: how to get it on a demo site, the plans anywhere else. */}
        {demo ? <GetIt /> : ready && <Pricing signedIn={signedIn} square={square} />}
      </main>

      <footer className="text-center text-sm text-muted py-6 border-t border-line space-x-3">
        <span>Menu Control</span>
        {demo ? (
          <>
            <span>Free and open source</span>
            <a href={SOURCE_URL} className="underline">Source code on GitHub</a>
          </>
        ) : ready && (
          <>
            <Link to="/terms" className="underline">Terms</Link>
            <Link to="/privacy" className="underline">Privacy</Link>
          </>
        )}
      </footer>
    </div>
  );
}
