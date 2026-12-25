import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthView } from "./pages/AuthView";
import { HomePage } from "./pages/HomePage";
import { LandingPage } from "./pages/LandingPage";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<AuthView mode="login" />} />
      <Route path="/register" element={<AuthView mode="register" />} />
      <Route path="/app" element={<HomePage />} />
      <Route path="/app/:section" element={<HomePage />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}

export default App;
