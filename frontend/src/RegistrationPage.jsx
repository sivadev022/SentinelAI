import { useState } from "react";
import "./RegistrationPage.css";
const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8081/api").replace(/\/$/, "");

export default function RegistrationPage({ onLogin, onRegistered }) {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");

    if (fullName.trim().length < 2) {
      setError("Enter your full name.");
      return;
    }

    if (!email.trim()) {
      setError("Enter your email address.");
      return;
    }

    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    if (password.length < 12) {
      setError("Password must contain at least 12 characters.");
      return;
    }

    if (!/[A-Z]/.test(password) || !/[a-z]/.test(password) || !/\d/.test(password)) {
      setError("Password must include uppercase, lowercase, and numeric characters.");
      return;
    }

    setLoading(true);
    try {
      const response = await fetch(`${API_BASE}/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          fullName: fullName.trim(),
          email: email.trim(),
          password,
        }),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        const fieldMessage = Object.values(data.fields || {}).find(Boolean);
        throw new Error(fieldMessage || data.message || data.error || "Registration failed. Please try again.");
      }

      onRegistered?.(data);
    } catch (err) {
      setError(
        err instanceof TypeError
          ? "Could not reach the SentinelAI backend. Check that it is running and PostgreSQL is configured for account access."
          : err.message || "Registration could not be completed."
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

        <p className="registration-kicker">CREATE YOUR ACCOUNT</p>
        <h1>Join SentinelAI</h1>
        <p className="registration-subtitle">
          Create an account to access your fraud intelligence workspace.
        </p>

        <form onSubmit={handleSubmit} className="registration-form">
          <label>
            Full name
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Enter your full name"
              maxLength={120}
              required
            />
          </label>

          <label>
            Email address
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              maxLength={254}
              required
            />
          </label>

          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="12+ characters, upper/lowercase and number"
              maxLength={72}
              minLength={12}
              required
            />
          </label>

          <label>
            Confirm password
            <input
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Re-enter your password"
              required
            />
          </label>

          {error && <p className="registration-error" role="alert">{error}</p>}

          <button className="registration-submit" type="submit" disabled={loading}>
            {loading ? "Creating account…" : "Create account"}
          </button>
        </form>

        <p className="registration-footer">
          Already have an account? <button type="button" onClick={onLogin}>Login</button>
        </p>
      </div>
    </main>
  );
}
