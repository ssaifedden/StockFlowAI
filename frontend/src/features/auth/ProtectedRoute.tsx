import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "./AuthContext";

export default function ProtectedRoute() {
  const { status } = useAuth();
  if (status === "checking") {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">Checking your session…</div>
    );
  }
  return status === "authenticated" ? <Outlet /> : <Navigate to="/login" replace />;
}
