// What Free and Pro include, for the Plan page and the front page. The
// rules themselves are in backend app/billing.py; keep these in step.
//
// `square` is whether Square can be connected here (square_available in
// /api/site-info). The Square connection is part of Free, but it is only
// listed where it can actually be used, so the list never offers something
// that isn't switched on.
export const freeFeatures = (square) => [
  'The whole menu editor: sizes, allergens, calories, tags',
  'Sold out, coming soon, hidden and featured',
  'One location and up to two screens',
  'The website menu with its allergen filter, the menu page and QR codes',
  'Staff phones: a link and a PIN, no accounts',
  'Look: colors, fonts, text size, your logo',
  'Text and picture slides',
  ...(square ? ['The Square connection: items, prices, sold-out marks, photos and allergens'] : []),
  'Today’s menu as an Instagram story picture, to share or download',
];

export const PRO_FEATURES = [
  'Every screen you want',
  'More locations, each with its own sold-out marks and prices',
  'Managers, invited by a link',
  'Item photos, video slides and every slide style',
  'Menus by time of day: breakfast, lunch, late night',
  'A second menu language',
  'Alerts when a screen goes offline',
  'Posting straight to your Instagram story',
];

export const PRICE = { first: 20, more: 5, trialDays: 14 };

export const priceLine = (p = PRICE) => `$${p.first} a month for your first location, $${p.more} for each one after it`;
