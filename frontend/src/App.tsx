import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, BrowserRouter } from "react-router-dom";
import { Toaster } from "react-hot-toast";
import ProtectedRoute from "./routes/ProtectedRoute";
import "./staff.css";
import "./premium.css";

const BookingPage = lazy(() => import("./BookingPage"));
const HomePage = lazy(() => import("./pages/HomePage"));
const MarketingPage = lazy(() => import("./pages/MarketingPage"));
const LoginPage = lazy(() => import("./pages/LoginPage"));
const StaffDashboard = lazy(() => import("./pages/StaffDashboard"));
const CustomerDashboard = lazy(() => import("./pages/CustomerPortal").then((module) => ({ default: module.CustomerDashboard })));
const CustomerLoginPage = lazy(() => import("./pages/CustomerPortal").then((module) => ({ default: module.CustomerLoginPage })));
const PlatformDashboard = lazy(() => import("./pages/PlatformDashboard"));
const SubscriptionPage = lazy(() => import("./pages/SubscriptionPage"));
const ShopRegistrationPage = lazy(() => import("./pages/ShopRegistrationPage"));
const BarberMarketplacePage = lazy(() => import("./pages/BarberMarketplace"));
const AccessPage = lazy(() => import("./pages/AccessPage"));

export default function App() {
  return (
    <BrowserRouter>
      <Toaster
        position="top-right"
        toastOptions={{
          style: { background: "#191916", color: "#f3f0e9", border: "1px solid #33322e" },
          success: { iconTheme: { primary: "#c69b5a", secondary: "#11110f" } },
        }}
      />
      <Suspense fallback={<div role="status" style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#11110f", color: "#d8b350" }}>Carregando...</div>}>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/funcionalidades" element={<MarketingPage />} />
          <Route path="/planos" element={<MarketingPage />} />
          <Route path="/cadastrar-barbearia" element={<ShopRegistrationPage />} />
          <Route path="/acessar" element={<AccessPage />} />
          <Route path="/barbeiros" element={<BarberMarketplacePage />} />
          <Route path="/espaco-do-barbeiro" element={<BarberMarketplacePage />} />
          <Route path="/barbearia/:slug" element={<BookingPage />} />
          <Route path="/painel/login" element={<LoginPage />} />
          <Route path="/cliente" element={<CustomerLoginPage />} />
          <Route path="/cliente/login" element={<CustomerLoginPage />} />
          <Route path="/cliente/:slug" element={<CustomerDashboard />} />
          <Route path="/assinatura" element={<SubscriptionPage />} />
          <Route path="/plataforma" element={<ProtectedRoute><PlatformDashboard /></ProtectedRoute>} />
          <Route path="/painel/:slug" element={<ProtectedRoute><StaffDashboard /></ProtectedRoute>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}
