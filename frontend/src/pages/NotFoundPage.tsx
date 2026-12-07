import { Link } from "react-router";

export function NotFoundPage() {
  return (
    <div className="grid place-items-center py-24 text-center">
      <p className="font-display text-6xl font-bold text-gradient">404</p>
      <p className="mt-2 text-muted">Bunday sahifa topilmadi.</p>
      <Link to="/" className="mt-6 font-semibold text-brand-400 hover:underline">Bosh sahifaga qaytish</Link>
    </div>
  );
}
