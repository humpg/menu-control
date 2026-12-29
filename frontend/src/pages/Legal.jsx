import { Link, Navigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';

// DRAFT terms and privacy policy, written to match what the app does today
// (what it stores, who hosts it, what the allergen filter is and isn't).
// They need a lawyer's review before anyone is charged. Bracketed parts are
// for the owner to fill in. When either changes, update `UPDATED`.
const UPDATED = 'November 5, 2026';
const P = {
  company: '[COMPANY LEGAL NAME]',
  contact: '[SUPPORT EMAIL]',
  state: '[STATE]',
};

function Page({ title, children }) {
  // A demo site (backend app/demo.py) is not a service anyone signs up to,
  // so it has no terms or privacy policy to show: these addresses go back
  // to the demo. Nothing is drawn until the server has said which this is.
  const { data: info, isLoading: asking } = useQuery({ queryKey: ['site-info'], queryFn: api.siteInfo });
  if (asking) return null;
  if (info?.demo) return <Navigate to="/" replace />;
  return (
    <div className="max-w-2xl mx-auto px-5 py-10">
      <Link to="/" className="font-bold">Menu Control</Link>
      <div role="note" className="mt-6 rounded-xl border border-warn/40 bg-warn/10 px-4 py-3 text-sm">
        Draft, under review. These terms aren’t final yet; while sign-up is by invitation, they describe how the service works today.
      </div>
      <h1 className="text-3xl font-bold mt-6">{title}</h1>
      <p className="text-sm text-muted mt-1">Last updated {UPDATED}</p>
      <div className="mt-6 space-y-4 leading-relaxed [&_h2]:text-lg [&_h2]:font-bold [&_h2]:mt-8 [&_ul]:list-disc [&_ul]:pl-6 [&_ul]:space-y-1">
        {children}
      </div>
    </div>
  );
}

export function Terms() {
  return (
    <Page title="Terms of service">
      <p>Menu Control is run by {P.company} (“we”). By creating an account you agree to these terms on behalf of your business.</p>

      <h2>What the service does</h2>
      <p>Menu Control lets a business keep its menu in one place and show it on the screens in its shop (TVs, monitors, projectors and the like), on its own website, and on a menu page, and lets its staff mark items sold out from a phone. It doesn’t take orders or payments from your customers and doesn’t connect to a point-of-sale system.</p>

      <h2>Your menu is your responsibility</h2>
      <p>You’re responsible for everything you put in Menu Control: item names, descriptions, prices, tags, pictures and allergen information. Check it, keep it current, and make sure you have the right to use any pictures and logos you upload.</p>

      <h2>Allergens</h2>
      <p>The allergen information shown on your in-store menus, website menu and menu page, including the “I need to avoid” filter, comes only from what you enter. It’s a convenience for your customers, not a guarantee that an item is safe for anyone. Menu Control doesn’t check it and can’t account for cross-contact in your kitchen. You remain responsible for telling customers about allergens as the law and good practice require, and for your customers’ questions about them.</p>

      <h2>Your account</h2>
      <ul>
        <li>Keep your password and your staff link and PIN private. Anyone with the staff link and PIN can mark items sold out or featured for your shop.</li>
        <li>Anyone who opens a screen’s link can see what that screen shows.</li>
        <li>Tell us at {P.contact} if you think someone else has got into your account.</li>
      </ul>

      <h2>Acceptable use</h2>
      <p>Don’t use Menu Control for anything unlawful, to show content you don’t have the right to show, or in a way that disrupts the service for other businesses (for example, overloading it or trying to reach another business’s data).</p>

      <h2>Fees</h2>
      <ul>
        <li>There are two plans. Free costs nothing. Pro costs $20 a month for your first location and $5 a month for each further location, plus any tax that applies [confirm whether tax is collected].</li>
        <li>A new account gets 14 days of Pro at no charge, without a card. When it ends, the account moves to Free unless you subscribe.</li>
        <li>Pro is billed monthly in advance through Stripe and renews each month until you cancel. Adding or removing a location changes the next bill, prorated for the part of the month left.</li>
        <li>You can cancel any time from the Plan page. Pro then lasts to the end of the month you’ve paid for. [Refunds: state the policy, for example none for part months.]</li>
        <li>If a payment fails, Stripe tries the card again over the following days. If it still can’t be paid, the account moves to Free.</li>
        <li>When an account moves to Free, what it set up with Pro keeps showing, but can’t be changed without Pro.</li>
        <li>We’ll tell you at least [30] days before a price change takes effect.</li>
      </ul>

      <h2>Availability</h2>
      <p>We work to keep Menu Control running, and your in-store screens keep showing the last menu they received if the connection drops, but the service is provided “as is” and we don’t promise it will always be available or free of errors.</p>

      <h2>Ending your account</h2>
      <p>You can download your data and delete your shop at any time from the Account page. We may suspend or close an account that breaks these terms. If we ever shut the service down, we’ll give at least 30 days’ notice so you can download your data.</p>

      <h2>Limits on liability</h2>
      <p>[Limitation of liability, disclaimer of warranties and indemnity, to be written with counsel.]</p>

      <h2>Changes</h2>
      <p>We may update these terms. If a change matters, we’ll tell account owners by email before it takes effect.</p>

      <h2>Governing law</h2>
      <p>These terms are governed by the laws of {P.state}. Questions: {P.contact}.</p>
    </Page>
  );
}

export function Privacy() {
  return (
    <Page title="Privacy policy">
      <p>This explains what Menu Control, run by {P.company}, stores and why. In short: we keep what’s needed to run your menu, we don’t sell it, and we don’t track the customers who look at your menu.</p>

      <h2>What we store about businesses that use it</h2>
      <ul>
        <li>Your email address and a scrambled (hashed) form of your password. We can’t see your password.</li>
        <li>Your shop’s name, menu, look, logo and other pictures you upload. Pictures are re-saved by our server, which removes hidden information such as where a photo was taken.</li>
        <li>For each screen: the name you gave it, its settings, when it last checked in, and the size of its screen and the name of its web browser, which we use to warn you if the menu won’t fit.</li>
        <li>For staff phones: only that a phone unlocked the staff link, and when. We don’t ask staff for names or accounts.</li>
        <li>If you connect Square: an encrypted sign-in, your Square business name, and the items, prices, photos and sold-out marks we read from it. We never change anything in Square.</li>
        <li id="instagram">If you connect Instagram: an encrypted sign-in and the account’s id and username, so we can post the stories you ask us to. A story picture is kept only until Instagram has fetched it, and a record that it was posted for a day. Disconnecting, or removing Menu Control in Instagram’s settings, deletes all of it at once.</li>
      </ul>

      <h2>What we store about your customers</h2>
      <p>Nothing. People looking at your menu in your shop, on your website or on the menu page don’t sign in, and we don’t use cookies, analytics or ads to follow them. Allergen filter choices stay in their own browser.</p>

      <h2>Technical information</h2>
      <p>Like any website, our servers see the internet address of each visit. We use it briefly, in memory, to stop people trying passwords or PINs over and over, and it doesn’t go into our database. Our server’s request logs, which our hosting provider keeps for a short time, may include it.</p>

      <h2>Who else handles it</h2>
      <ul>
        <li>Fly.io hosts the service and its database, in the United States.</li>
        <li>Square and Instagram (Meta), only if you connect them, and only what’s described above.</li>
        <li>[Resend or Postmark] sends password reset emails, once email is switched on.</li>
        <li id="stripe">Stripe handles payments for Pro. Stripe’s own pages take your card; we never see or store card numbers. We keep your Stripe customer and subscription ids and the subscription’s status, to know your plan.</li>
      </ul>
      <p>We don’t sell or rent your information, or share it except as needed to run the service or when the law requires it.</p>

      <h2>How long we keep it</h2>
      <p>For as long as your account is open. When you delete your shop from the Account page, it’s removed straight away; copies in our backups are gone within 14 days.</p>

      <h2>Your choices</h2>
      <p>You can download everything you’ve entered, or delete your shop, from the Account page at any time. For anything else, contact {P.contact}.</p>

      <h2>Changes</h2>
      <p>If we change this policy in a way that matters, we’ll email account owners first.</p>
    </Page>
  );
}
