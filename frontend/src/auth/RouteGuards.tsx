import { Navigate, Outlet } from "react-router-dom";

import { useLocale } from "../i18n/LocaleContext";
import { useAuth } from "./AuthContext";

export const ProtectedRoute = () => {
  const { status } = useAuth();
  const { text } = useLocale();
  if (status === "loading") {
    return <p className="route-status" role="status">{text.checkingSession}</p>;
  }
  if (status === "anonymous") {
    return <Navigate to="/login" replace />;
  }
  return <Outlet />;
};

export const AdminRoute = () => {
  const { user } = useAuth();
  return user?.role === "admin" ? <Outlet /> : <Navigate to="/forbidden" replace />;
};
