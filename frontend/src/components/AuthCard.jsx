import { Link } from 'react-router-dom';

export default function AuthCard({ title, children, footer }) {
  return (
    <div className="min-h-dvh flex flex-col items-center px-4 py-8">
      <Link to="/" className="font-bold text-lg mb-6">Menu Control</Link>
      <div className="w-full max-w-md bg-white border border-line rounded-card p-5 sm:p-7 shadow-sm">
        <h1 className="text-2xl font-bold mb-5">{title}</h1>
        {children}
      </div>
      {footer && <p className="text-sm text-ink-soft mt-5">{footer}</p>}
    </div>
  );
}
