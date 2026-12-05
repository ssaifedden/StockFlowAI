import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "./AuthContext";
import { useLanguage } from "../../lib/i18n";

export default function ProtectedRoute() {
  const { status } = useAuth();
  const { t } = useLanguage();
  if (status === "checking") {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">{t("auth.checking")}</div>
    );
  }
  return status === "authenticated" ? <Outlet /> : <Navigate to="/login" replace />;
}
