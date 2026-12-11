import { Link, NavLink, Outlet, useLocation } from "react-router-dom";

import { BellIcon, CameraIcon, SettingsIcon } from "../components/Icons";
import { useAuth } from "../auth/AuthContext";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { useLocale } from "../i18n/LocaleContext";
import { settingsSections } from "./SettingsLayout";

const commonNavigation = [
  { to: "/live", label: "live" },
  { to: "/events", label: "events" }
] as const;

export const AppShell = () => {
  const { user, logout } = useAuth();
  const { text } = useLocale();
  const { pathname } = useLocation();
  const isAdmin = user?.role === "admin";
  const currentPath = pathname.replace(/\/+$/, "");
  const inSettings = settingsSections.some(({ path }) => path === currentPath);

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-brand">
          <p className="eyebrow">FA26AI42</p>
          <p className="product-name">{text.product}</p>
        </div>
        <nav className="app-nav" aria-label={text.mainNavigation}>
          {commonNavigation.map(({ to, label }) => (
            <NavLink
              className="nav-link"
              key={to}
              to={to}
              end
              aria-label={text[label]}
              data-tooltip={text[label]}
              data-tooltip-align="start"
            >
              {label === "live" ? <CameraIcon /> : <BellIcon />}
              <span>{text[label]}</span>
            </NavLink>
          ))}
          {isAdmin && (
            <Link
              className="nav-link"
              to={settingsSections[0].path}
              aria-current={inSettings ? "page" : undefined}
              aria-label={text.settings}
              data-tooltip={text.settings}
            >
              <SettingsIcon />
              <span>{text.settings}</span>
            </Link>
          )}
        </nav>
        <div className="app-header-actions">
          <LanguageSwitch />
          <details className="session-menu">
            <summary aria-label={`${text.sessionMenu} · ${user?.username}`}><strong>{user?.username}</strong></summary>
            <div className="session-menu-panel">
              <small>{isAdmin ? text.administrator : text.guard}</small>
              <button className="secondary-button" type="button" onClick={logout}>{text.signOut}</button>
            </div>
          </details>
        </div>
      </header>

      <main className="page-content" id="main-content">
        <Outlet />
      </main>
    </div>
  );
};
