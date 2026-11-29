import { NavLink, Outlet } from "react-router-dom";

import { useLocale } from "../i18n/LocaleContext";

export const settingsSections = [
  { path: "/admin/rois", label: "zones" },
  { path: "/admin/config", label: "configuration" },
  { path: "/admin/alerts", label: "alertChannels" }
] as const;

export function SettingsLayout() {
  const { text } = useLocale();

  return (
    <>
      <nav className="settings-tabs" aria-label={text.settingsNavigation}>
        {settingsSections.map(({ path, label }) => (
          <NavLink key={path} className="nav-link" to={path}>{text[label]}</NavLink>
        ))}
      </nav>
      <Outlet />
    </>
  );
}
