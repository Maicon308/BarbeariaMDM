import type { ReactElement } from "react";
import { Navigate, useLocation } from "react-router-dom";

export default function ProtectedRoute({ children }: { children: ReactElement }) {
  const location = useLocation();
  return localStorage.getItem("access_token") ? (
    children
  ) : (
    <Navigate to="/painel/login" replace state={{ from: location.pathname }} />
  );
}
