import type { ReactNode } from "react";
import { Lock } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../features/auth/AuthContext";

/** Shows a clear "no access" screen instead of a page full of 403 errors. */
export default function RequirePermission({ permission, children }: { permission?: string; children: ReactNode }) {
  const { can } = useAuth();
  if (can(permission)) return <>{children}</>;
  return (
    <section className="card mx-auto flex max-w-lg flex-col items-center p-10 text-center">
      <div className="rounded-2xl bg-slate-100 p-4 text-slate-500">
        <Lock size={26} />
      </div>
      <h1 className="mt-4 text-lg font-semibold text-slate-900">You do not have access to this page</h1>
      <p className="mt-2 text-sm text-slate-500">
        It requires the <strong>{permission}</strong> permission. Ask your administrator if you need it.
      </p>
      <Link to="/" className="btn-primary mt-6">
        Back to overview
      </Link>
    </section>
  );
}
