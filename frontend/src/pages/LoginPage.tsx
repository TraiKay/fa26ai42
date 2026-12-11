import { type FormEvent, useState } from "react";
import { Navigate } from "react-router-dom";

import { ApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { useLocale } from "../i18n/LocaleContext";

export const LoginPage = () => {
  const { status, login } = useAuth();
  const { text } = useLocale();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<"missingCredentials" | "invalidCredentials" | "loginFailed" | null>(null);

  if (status === "authenticated") {
    return <Navigate to="/live" replace />;
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!username.trim() || !password) {
      setError("missingCredentials");
      return;
    }
    setError(null);
    try {
      await login(username, password);
    } catch (caught) {
      setError(caught instanceof ApiError && caught.status === 401 ? "invalidCredentials" : "loginFailed");
    }
  };

  return (
    <main className="login-page">
      <section className="login-panel" aria-labelledby="login-title">
        <div className="login-intro">
          <div className="login-heading">
            <p className="eyebrow">FA26AI42</p>
            <LanguageSwitch />
          </div>
          <h1 id="login-title">{text.loginTitle}</h1>
          <p>{text.loginDescription}</p>
        </div>
        <form className="login-form" onSubmit={handleSubmit} noValidate>
          <label htmlFor="username">{text.username}</label>
          <input
            id="username"
            name="username"
            autoComplete="username"
            required
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />

          <label htmlFor="password">{text.password}</label>
          <input
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />

          {error && <p role="alert">{text[error]}</p>}
          <button className="primary-button" type="submit" disabled={status === "loading"}>
            {status === "loading" ? text.signingIn : text.signIn}
          </button>
        </form>
      </section>
    </main>
  );
};
