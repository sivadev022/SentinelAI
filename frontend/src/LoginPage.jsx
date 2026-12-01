import { useState } from "react";
import "./RegistrationPage.css";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8081/api").replace(/\/$/, "");

export default function LoginPage({ initialEmail = "", successMessage = "", onRegister, onLoggedIn }) {
  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");

    if (!email.trim() || !password) {
      setError("Enter your email address and password.");
      return;
    }

    setLoading(true);
    try {
      const response = await fetch(`${API_BASE}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), password }),
      });
      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(data.message || data.error || "Login could not be completed. Please try again.");
      }

      onLoggedIn?.(data);
    } catch (err) {
      setError(
        err instanceof TypeError
          ? "Could not reach the SentinelAI backend. Check that it is running and PostgreSQL is configured for account access."
          : err.message || "Login could not be completed."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="registration-page">
      <div className="registration-card">
        <div className="registration-brand">
          <span className="registration-brand-icon">盾</span>
          <span>Sentinel<span>AI</span></span>
        </div>

        <p className="registration-kicker">ACCOUNT ACCESS</p>
        <h1>Welcome back</h1>
        <p className="registration-subtitle">
          Enter your account details to continue to the fraud intelligence workspace.
        </p>

        {successMessage && <p className="registration-success" role="status">{successMessage}</p>}

        <form onSubmit={handleSubmit} className="registration-form">
          <label>
            Email address
            <input
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@example.com"
              maxLength={254}
              autoComplete="email"
              required
            />
          </label>

          <label>
            Password
            <span className="password-field">
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Enter your password"
                maxLength={72}
                autoComplete="current-password"
                required
              />
              <button
                className="password-toggle"
                type="button"
                onClick={() => setShowPassword((current) => !current)}
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? "Hide" : "Show"}
              </button>
            </span>
          </label>

          {error && <p className="registration-error" role="alert">{error}</p>}

          <button className="registration-submit" type="submit" disabled={loading}>
            {loading ? "Checking account…" : "Login"}
          </button>
        </form>

        <p className="authentication-note">
          Login verifies your credentials before opening this workspace. This academic prototype does not issue a persistent session or token.
        </p>

        <p className="registration-footer">
          Need an account? <button type="button" onClick={onRegister}>Create account</button>
        </p>
      </div>
    </main>
  );
}
