import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { session } from '../lib/api';
import LiveDemo, { useSite } from '../components/LiveDemo';
import { PRICE } from '../lib/plans';

// /square: the page for shops that keep their items in Square, and the
// address to give Square itself. Everything it says about the connection
// follows backend app/square.py and docs/square-setup.md; change them
// together. Until Square can be connected here (site-info's
// square_available) the top of the page says Coming soon, words its
// promise as what will happen and doesn't offer to connect, so the page
// can go live before the connection does.

const OWNERSHIP = [
  ['From Square', 'Change these in Square',
    'Item names, descriptions, sizes and prices, each item’s first photo, and the sold-out marks for the location you pick.'],
  ['Allergens, entered once', 'From your Square ingredients',
    'The ingredients you list on a food and drink item in Square become the allergen filter your customers use on your website and QR menu.'],
  ['Yours in Menu Control', 'Change these from your phone',
    'Today’s specials, featured, coming soon and hidden, tags, the order things appear in, and anything you sell that isn’t in Square.'],
];

const ACCESS = [
  ['Two permissions, both read-only', 'Your item library, and your business name and locations. Nothing about sales, customers or payments.'],
  ['Menu Control never changes Square', 'It reads. It has no permission to add, edit or delete anything in your Square account.'],
  ['You sign in on Square’s own page', 'Menu Control never sees your Square password, and the sign-in it keeps is stored encrypted.'],
  ['Disconnect any time', 'From Menu Control or from your Square account. Your items stay on your menu as ordinary items you can edit.'],
];

const BEHAVIOR = [
  ['Within minutes', 'Menu Control checks Square every three minutes, and straight away when Square says something changed.'],
  ['Sizes', 'When one size is sold out in Square it drops off the price list. When every size is out, the item shows as sold out.'],
  ['One location', 'Your menu follows the Square location you pick. Items not sold there, and archived items, are left out.'],
  ['Sections', 'Your Square categories become sections the first time. After that, move items between sections freely.'],
];

const STEPS = [
  ['Connect Square', 'Sign in on Square’s page and pick the location this menu follows. Your items arrive with their prices and photos.'],
  ['Pair the screens in your shop', 'Any TV, monitor or projector with a web browser, or a streaming stick plugged in. Open the address on it and type the code it shows into your phone.'],
  ['Paste one line', 'Add the same menu to your website. Print a QR code for the counter.'],
];

export default function ForSquare() {
  const signedIn = !!session.get();
  const { info, shops, setShops } = useSite();
  const square = !!info?.square_available;
  const will = square ? '' : 'will ';
  const cta = square && signedIn ? ['/app/square', 'Connect Square']
    : signedIn ? ['/app', 'Open your menu']
      : square ? ['/signup', 'Start free, then connect Square'] : ['/signup', 'Start with a sample menu'];
  useEffect(() => { document.title = 'Menu Control for Square sellers: your Square menu on every screen in your shop'; }, []);

  return (
    <div className="min-h-dvh flex flex-col">
      <header className="flex items-center justify-between px-5 py-4 max-w-5xl w-full mx-auto">
        <Link to="/" className="font-bold text-lg">Menu Control</Link>
        <nav className="flex gap-2">
          {signedIn ? <Link to="/app" className="btn btn-primary">Open your menu</Link> : (
            <>
              <Link to="/login" className="btn btn-ghost whitespace-nowrap max-[420px]:px-3 max-[420px]:text-sm">Sign in</Link>
              <Link to="/signup" className="btn btn-primary whitespace-nowrap max-[420px]:px-3 max-[420px]:text-sm">Get started</Link>
            </>
          )}
        </nav>
      </header>

      <main className="flex-1">
        <section className="max-w-3xl mx-auto px-5 pt-10 pb-8 text-center">
          <div className="flex items-center justify-center gap-2">
            <span className="text-xs font-bold uppercase tracking-widest text-muted">For Square sellers</span>
            {info && (
              <span className={`text-[11px] font-bold rounded-full px-2 py-0.5 ${square ? 'bg-ok/10 text-ok' : 'bg-soon/10 text-soon'}`}>
                {square ? 'Available' : 'Coming soon'}
              </span>
            )}
          </div>
          <h1 className="text-4xl sm:text-5xl font-bold tracking-tight mt-3">Your Square menu, on every screen in your shop.</h1>
          <p className="mt-5 text-lg text-ink-soft">
            Keep your items and prices where they already are. Menu Control {will}read{square ? 's' : ''} them from Square and
            show{square ? 's' : ''} them on the screens in your shop and on your website. Change a price or mark something
            sold out in Square, and they {will}follow within minutes.
          </p>
          <Link to={cta[0]} className="btn btn-primary mt-7 text-lg px-6">{cta[1]}</Link>
          {info && !square && (
            <p className="text-sm text-muted mt-3">
              The Square connection is being tested and isn’t open yet. A menu you start now will be ready for it.
            </p>
          )}
          {!signedIn && info?.signup_code_required && <p className="text-sm text-muted mt-2">Sign-up is by invitation while we get started.</p>}
        </section>

        <p className="text-center text-sm text-ink-soft max-w-2xl mx-auto px-5 pb-5">
          This is the live sample shop. With Square connected, the same screens {will}also change when you edit an item or
          mark it sold out in Square.
        </p>
        <LiveDemo shops={shops} setShops={setShops} />

        <section className="bg-white border-y border-line">
          <div className="max-w-5xl mx-auto px-5 py-14">
            <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-center">What comes from Square, and what stays yours</h2>
            <p className="text-center text-ink-soft mt-2 max-w-2xl mx-auto">
              Square stays where your items live. Menu Control adds the part of the day Square doesn’t hold: what’s special, what’s coming, what to show first.
            </p>
            <div className="grid md:grid-cols-3 gap-4 mt-8">
              {OWNERSHIP.map(([title, kicker, body]) => (
                <div key={title} className="bg-paper border border-line rounded-2xl p-5">
                  <div className="text-xs font-bold uppercase tracking-widest text-muted">{kicker}</div>
                  <h3 className="font-bold text-lg mt-1">{title}</h3>
                  <p className="text-sm text-ink-soft mt-2">{body}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="max-w-5xl mx-auto px-5 py-14 grid md:grid-cols-2 gap-10">
          <div>
            <div className="text-xs font-bold uppercase tracking-widest text-muted">Your Square account</div>
            <h2 className="text-2xl font-bold tracking-tight mt-1">What Menu Control can see, and what it can’t touch</h2>
            <ul className="mt-6 space-y-4">
              {ACCESS.map(([title, body]) => (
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
          <div>
            <div className="text-xs font-bold uppercase tracking-widest text-muted">Keeping up</div>
            <h2 className="text-2xl font-bold tracking-tight mt-1">How your menu follows Square</h2>
            <dl className="mt-6 space-y-4">
              {BEHAVIOR.map(([title, body]) => (
                <div key={title}>
                  <dt className="font-semibold">{title}</dt>
                  <dd className="text-sm text-ink-soft">{body}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section className="max-w-3xl mx-auto px-5 pb-14">
          <div className="rounded-2xl border border-line bg-white p-5 sm:p-7">
            <div className="text-xs font-bold uppercase tracking-widest text-muted">Good to know</div>
            <h2 className="text-xl font-bold tracking-tight mt-1">Mark sold out in Square, and every screen follows</h2>
            <p className="text-ink-soft mt-2">
              Square lets other apps read its sold-out mark but not set it. So a sold-out tap on the Menu Control staff phone changes
              your screens and your website, and your register keeps selling the item until you mark it in Square too. Mark
              it in Square first and you only do it once.
            </p>
          </div>
        </section>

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

        <section className="max-w-3xl mx-auto px-5 py-12 text-center">
          <h2 className="text-2xl sm:text-3xl font-bold tracking-tight">The Square connection is part of Free</h2>
          <p className="text-ink-soft mt-2">
            One location and up to two screens, with the website menu, the allergen filter and staff phones, for $0.
            Pro, at ${PRICE.first} a month, adds more screens and locations.
          </p>
          <Link to={cta[0]} className="btn btn-primary mt-6">{cta[1]}</Link>
        </section>
      </main>

      <footer className="text-center text-sm text-muted py-6 border-t border-line space-x-3">
        <Link to="/" className="underline">Menu Control</Link>
        <Link to="/terms" className="underline">Terms</Link>
        <Link to="/privacy" className="underline">Privacy</Link>
      </footer>
    </div>
  );
}
