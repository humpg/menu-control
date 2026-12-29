import { Suspense, lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { session } from './lib/api';
import PrivateGate from './components/PrivateGate';

// Every page is its own download, so a customer looking at a shop's menu
// on its website (or a TV) never loads the dashboard's code.
const Landing = lazy(() => import('./pages/Landing'));
const ForSquare = lazy(() => import('./pages/ForSquare'));
const SignUp = lazy(() => import('./pages/SignUp'));
const SignIn = lazy(() => import('./pages/SignIn'));
const AppShell = lazy(() => import('./components/AppShell'));
const MenuEditor = lazy(() => import('./pages/MenuEditor'));
const Screens = lazy(() => import('./pages/Screens'));
const ScreenDetail = lazy(() => import('./pages/ScreenDetail'));
const Website = lazy(() => import('./pages/Website'));
const Account = lazy(() => import('./pages/Account'));
const SquareSetup = lazy(() => import('./pages/SquareSetup'));
const InstagramSetup = lazy(() => import('./pages/InstagramSetup'));
const Plan = lazy(() => import('./pages/Plan'));
const ForgotPassword = lazy(() => import('./pages/PasswordPages').then((m) => ({ default: m.ForgotPassword })));
const ResetPassword = lazy(() => import('./pages/PasswordPages').then((m) => ({ default: m.ResetPassword })));
const Terms = lazy(() => import('./pages/Legal').then((m) => ({ default: m.Terms })));
const Privacy = lazy(() => import('./pages/Legal').then((m) => ({ default: m.Privacy })));
const Look = lazy(() => import('./pages/Look'));
const StaffSetup = lazy(() => import('./pages/StaffSetup'));
const StaffPhone = lazy(() => import('./pages/StaffPhone'));
const Tv = lazy(() => import('./pages/Tv'));
const Join = lazy(() => import('./pages/Join'));
const EmbedMenu = lazy(() => import('./pages/Embed').then((m) => ({ default: m.EmbedMenu })));
const MenuPage = lazy(() => import('./pages/Embed').then((m) => ({ default: m.MenuPage })));

// The pages that describe the product. While the site is private they ask
// for the access code first (PrivateGate, backend app/access.py).
const gated = (page) => <PrivateGate>{page}</PrivateGate>;

function RequireSession({ children }) {
  return session.get() ? children : <Navigate to="/login" replace />;
}

export default function App() {
  return (
    <Suspense fallback={null}>
      <Routes>
        <Route path="/" element={gated(<Landing />)} />
        <Route path="/square" element={gated(<ForSquare />)} />
        <Route path="/signup" element={<SignUp />} />
        <Route path="/login" element={<SignIn />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/terms" element={gated(<Terms />)} />
        <Route path="/privacy" element={gated(<Privacy />)} />
        <Route path="/tv" element={<Tv />} />
        <Route path="/tv/s/:token" element={<Tv />} />
        <Route path="/embed/menu/:publicId" element={<EmbedMenu />} />
        <Route path="/m/:publicId" element={<MenuPage />} />
        <Route path="/staff/:link" element={<StaffPhone />} />
        <Route path="/join/:token" element={<Join />} />
        <Route path="/app" element={<RequireSession><AppShell /></RequireSession>}>
          <Route index element={<MenuEditor />} />
          <Route path="screens" element={<Screens />} />
          <Route path="screens/:id" element={<ScreenDetail />} />
          <Route path="website" element={<Website />} />
          <Route path="look" element={<Look />} />
          <Route path="staff" element={<StaffSetup />} />
          <Route path="account" element={<Account />} />
          <Route path="square" element={<SquareSetup />} />
          <Route path="instagram" element={<InstagramSetup />} />
          <Route path="plan" element={<Plan />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
