import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { apiClient } from "./api/client";
import { AuthProvider } from "./auth/AuthContext";
import { AdminRoute, ProtectedRoute } from "./auth/RouteGuards";
import { LocaleProvider } from "./i18n/LocaleContext";
import { AppShell } from "./layout/AppShell";
import { SettingsLayout } from "./layout/SettingsLayout";
import { LoginPage } from "./pages/LoginPage";
import { LivePage } from "./pages/LivePage";
import { StreamWallPage } from "./pages/StreamWallPage";
import { EventsPage } from "./pages/EventsPage";
import { RoiAdminPage } from "./pages/RoiAdminPage";
import { ConfigAdminPage } from "./pages/ConfigAdminPage";
import { StorageAdminPage } from "./pages/StorageAdminPage";
import { ForbiddenPage, NotFoundPage } from "./pages/Pages";

export const AppRoutes = () => (
  <LocaleProvider>
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute />}>
        <Route path="stream" element={<StreamWallPage />} />
        <Route element={<AppShell />}>
          <Route index element={<Navigate to="/live" replace />} />
          <Route path="live" element={<LivePage />} />
          <Route path="events" element={<EventsPage />} />
          <Route path="forbidden" element={<ForbiddenPage />} />
          <Route element={<AdminRoute />}>
            <Route path="admin/users" element={<Navigate to="/live" replace />} />
            <Route path="admin/cameras" element={<Navigate to="/live?manage=cameras" replace />} />
            <Route element={<SettingsLayout />}>
              <Route path="admin/rois" element={<RoiAdminPage />} />
              <Route path="admin/config" element={<ConfigAdminPage />} />
              <Route path="admin/storage" element={<StorageAdminPage />} />
            </Route>
          </Route>
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  </LocaleProvider>
);

export const App = () => (
  <AuthProvider api={apiClient}>
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  </AuthProvider>
);
