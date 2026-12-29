// The dashboard's one door to the API. The session token lives in
// localStorage; a 401 anywhere means it has ended, so it's cleared and the
// app goes back to sign-in.
const TOKEN_KEY = 'mb_token';

export const session = {
  get: () => { try { return localStorage.getItem(TOKEN_KEY); } catch { return null; } },
  set: (t) => { try { localStorage.setItem(TOKEN_KEY, t); } catch { /* private mode */ } },
  clear: () => { try { localStorage.removeItem(TOKEN_KEY); } catch { /* private mode */ } },
};

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

function messageFrom(body, status) {
  const d = body?.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d) && d.length) return (d[0].msg || 'Check the form.').replace(/^Value error, /, '');
  return status === 429 ? 'Too many tries. Wait a few minutes.' : 'Something went wrong. Try again.';
}

export async function request(method, path, body) {
  const headers = { Accept: 'application/json' };
  const token = session.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const res = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  let data = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) {
    if (res.status === 401 && token) {
      session.clear();
      if (!window.location.pathname.startsWith('/login')) window.location.assign('/login?ended=1');
    }
    throw new ApiError(res.status, messageFrom(data, res.status));
  }
  return data;
}

export const api = {
  templates: () => request('GET', '/api/templates'),
  siteInfo: () => request('GET', '/api/site-info'),
  signup: (b) => request('POST', '/api/signup', b),
  login: (b) => request('POST', '/api/login', b),
  logout: () => request('POST', '/api/logout'),
  me: () => request('GET', '/api/me'),
  team: () => request('GET', '/api/team'),
  locations: () => request('GET', '/api/locations'),
  addLocation: (name) => request('POST', '/api/locations', { name }),
  renameLocation: (id, name) => request('PATCH', `/api/locations/${id}`, { name }),
  removeLocation: (id) => request('DELETE', `/api/locations/${id}`),
  locationItems: (id) => request('GET', `/api/locations/${id}/items`),
  setItemAt: (locationId, itemId, b) => request('PUT', `/api/locations/${locationId}/items/${itemId}`, b),
  createInvite: () => request('POST', '/api/team/invites'),
  cancelInvite: (id) => request('DELETE', `/api/team/invites/${id}`),
  removeMember: (id) => request('DELETE', `/api/team/members/${id}`),
  joinInfo: (token) => request('GET', `/api/join/${encodeURIComponent(token)}`),
  join: (token, b) => request('POST', `/api/join/${encodeURIComponent(token)}`, b),
  emailAvailable: () => request('GET', '/api/password/email-available'),
  forgotPassword: (email) => request('POST', '/api/password/forgot', { email }),
  resetPassword: (token, password) => request('POST', '/api/password/reset', { token, password }),
  exportAccount: () => request('GET', '/api/account/export'),
  deleteAccount: (password, storeName) => request('DELETE', '/api/account', { password, store_name: storeName }),
  menu: () => request('GET', '/api/menu'),
  updateStore: (b) => request('PATCH', '/api/store', b),
  createSection: (b) => request('POST', '/api/sections', b),
  updateSection: (id, b) => request('PATCH', `/api/sections/${id}`, b),
  deleteSection: (id) => request('DELETE', `/api/sections/${id}`),
  orderSections: (ids) => request('POST', '/api/sections/order', { ids }),
  orderItems: (sectionId, ids) => request('POST', `/api/sections/${sectionId}/items/order`, { ids }),
  createItem: (b) => request('POST', '/api/items', b),
  updateItem: (id, b) => request('PATCH', `/api/items/${id}`, b),
  moveItem: (id, sectionId) => request('POST', `/api/items/${id}/move`, { section_id: sectionId }),
  deleteItem: (id) => request('DELETE', `/api/items/${id}`),
  screens: () => request('GET', '/api/screens'),
  pairScreen: (code, name) => request('POST', '/api/screens/pair', { code, name }),
  updateScreen: (id, b) => request('PATCH', `/api/screens/${id}`, b),
  deleteScreen: (id) => request('DELETE', `/api/screens/${id}`),
  newScreenLink: (id) => request('POST', `/api/screens/${id}/new-link`),
  setScreenDisplay: (id, b) => request('PUT', `/api/screens/${id}/display`, b),
  clearScreenDisplay: (id) => request('DELETE', `/api/screens/${id}/display`),
  startScreenTest: (id) => request('POST', `/api/screens/${id}/test`),
  stopScreenTest: (id) => request('DELETE', `/api/screens/${id}/test`),
  screenPreview: (id) => request('GET', `/api/screens/${id}/preview`),
  slides: (screenId) => request('GET', `/api/screens/${screenId}/slides`),
  createSlide: (screenId, b) => request('POST', `/api/screens/${screenId}/slides`, b),
  updateSlide: (id, b) => request('PATCH', `/api/slides/${id}`, b),
  deleteSlide: (id) => request('DELETE', `/api/slides/${id}`),
  orderSlides: (screenId, ids) => request('POST', `/api/screens/${screenId}/slides/order`, { ids }),
  staffLink: () => request('GET', '/api/staff-link'),
  setStaffLink: (pin) => request('POST', '/api/staff-link', { pin }),
  deleteStaffLink: () => request('DELETE', '/api/staff-link'),
  setStaffUnlock: (unlock) => request('PUT', '/api/staff-link/unlock', { unlock }),
  setStaffAdding: (canAdd) => request('PUT', '/api/staff-link/adding', { can_add: canAdd }),
  importMenu: (b) => request('POST', '/api/menu/import', b),
  saveTheme: (theme) => request('PUT', '/api/store/theme', theme),
  publicMenu: (publicId) => request('GET', `/api/public/menu/${publicId}`),
  squareStatus: () => request('GET', '/api/square'),
  squareConnect: () => request('POST', '/api/square/connect'),
  squareLocations: () => request('GET', '/api/square/locations'),
  squarePickLocation: (locationId, mode) => request('POST', '/api/square/location', { location_id: locationId, mode }),
  squareSync: () => request('POST', '/api/square/sync'),
  squareDisconnect: () => request('DELETE', '/api/square'),
  billing: () => request('GET', '/api/billing'),
  billingCheckout: () => request('POST', '/api/billing/checkout'),
  billingCheckoutDone: (sessionId) => request('POST', '/api/billing/checkout-done', { session_id: sessionId }),
  billingPortal: () => request('POST', '/api/billing/portal'),
  instagramStatus: () => request('GET', '/api/instagram'),
  instagramConnect: () => request('POST', '/api/instagram/connect'),
  instagramDisconnect: () => request('DELETE', '/api/instagram'),
  instagramPostStatus: (id) => request('GET', `/api/instagram/stories/${id}`),
  instagramPostStory: async (blob) => {
    const form = new FormData();
    form.append('file', blob, 'story.jpg');
    const res = await fetch('/api/instagram/stories', { method: 'POST', body: form, headers: { Authorization: `Bearer ${session.get()}` } });
    let data = null;
    try { data = await res.json(); } catch { /* empty */ }
    if (!res.ok) throw new ApiError(res.status, messageFrom(data, res.status));
    return data;
  },
  uploadVideo: async (file, width, height) => {
    const form = new FormData();
    form.append('file', file);
    const res = await fetch(`/api/uploads/video?width=${width || 0}&height=${height || 0}`, { method: 'POST', body: form, headers: { Authorization: `Bearer ${session.get()}` } });
    let data = null;
    try { data = await res.json(); } catch { /* empty */ }
    if (!res.ok) throw new ApiError(res.status, messageFrom(data, res.status));
    return data;
  },
  upload: async (file) => {
    const form = new FormData();
    form.append('file', file);
    const res = await fetch('/api/uploads', { method: 'POST', body: form, headers: { Authorization: `Bearer ${session.get()}` } });
    let data = null;
    try { data = await res.json(); } catch { /* empty */ }
    if (!res.ok) throw new ApiError(res.status, messageFrom(data, res.status));
    return data;
  },
};

export const ALLERGENS = {
  milk: 'Milk', eggs: 'Eggs', peanuts: 'Peanuts', tree_nuts: 'Tree nuts', wheat: 'Wheat',
  gluten: 'Gluten', soy: 'Soy', sesame: 'Sesame', fish: 'Fish', shellfish: 'Shellfish', coconut: 'Coconut',
  red_40: 'Red 40', yellow_5_6: 'Yellow 5 & 6', blue_1: 'Blue 1',
};

export function formatPrice(amount) {
  return Number.isInteger(amount) ? `$${amount}` : `$${amount.toFixed(2)}`;
}
