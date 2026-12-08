import { Navigate, Route, Routes, BrowserRouter } from "react-router-dom";
import { Toaster } from "react-hot-toast";
import BookingPage from "./BookingPage";
import LoginPage from "./pages/LoginPage";
import StaffDashboard from "./pages/StaffDashboard";
import { CustomerDashboard, CustomerLoginPage } from "./pages/CustomerPortal";
import PlatformDashboard from "./pages/PlatformDashboard";
import SubscriptionPage from "./pages/SubscriptionPage";
import ProtectedRoute from "./routes/ProtectedRoute";
import "./staff.css";
import "./premium.css";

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
      <Routes>
        <Route path="/" element={<BookingPage />} />
        <Route path="/barbearia/:slug" element={<BookingPage />} />
        <Route path="/painel/login" element={<LoginPage />} />
        <Route path="/cliente/login" element={<CustomerLoginPage />} />
        <Route path="/cliente/:slug" element={<CustomerDashboard />} />
        <Route path="/assinatura" element={<SubscriptionPage />} />
        <Route path="/plataforma" element={<ProtectedRoute><PlatformDashboard /></ProtectedRoute>} />
        <Route
          path="/painel/:slug"
          element={
            <ProtectedRoute>
              <StaffDashboard />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
