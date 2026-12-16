import { apiUrl } from "./api";

import { useEffect, useRef, useState } from "react";
import { Activity, ArrowRight, LockKeyhole, Mail, User, ShieldCheck, Eye, EyeOff } from "lucide-react";
import "./AuthScreen.css";



interface AuthScreenProps {
  onAuthenticated: (token: string, user: {
    id: number;
    name: string;
    email: string;
  }) => void;
}

export default function AuthScreen({ onAuthenticated }: AuthScreenProps) {
  const [mode, setMode] = useState<"login" | "register" | "forgot" | "reset">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [celebrating, setCelebrating] = useState<"login" | "register" | null>(null);
    const robotRef = useRef<HTMLDivElement>(null);
  const robotPosition = useRef({ x: 0, y: 0 });
  const pointerPosition = useRef({ x: 0, y: 0 });
  const robotHidden = useRef(false);

  useEffect(() => {
    let frame = 0;
    let previousTime = 0;
    let lastX = window.innerWidth / 2;
    let lastY = window.innerHeight / 2;
    let startledUntil = 0;

    const movePointer = (event: MouseEvent) => {
      const dx = event.clientX - lastX;
      const dy = event.clientY - lastY;
      const speed = Math.hypot(dx, dy);

      if (speed > 45) startledUntil = performance.now() + 1100;

      lastX = event.clientX;
      lastY = event.clientY;
      pointerPosition.current = { x: event.clientX, y: event.clientY };
    };

    let passwordIdleTimer: number | undefined;

const handleFocusIn = (event: FocusEvent) => {
  const target = event.target;

  if (target instanceof HTMLInputElement && target.type === "password") {
    robotHidden.current = true;
    if (passwordIdleTimer) window.clearTimeout(passwordIdleTimer);
  }
};

const handleFocusOut = (event: FocusEvent) => {
  const target = event.target;

  if (target instanceof HTMLInputElement && target.type === "password") {
    if (passwordIdleTimer) window.clearTimeout(passwordIdleTimer);
    robotHidden.current = false;
  }
};

const handlePasswordInput = (event: Event) => {
  const target = event.target;

  if (target instanceof HTMLInputElement && target.type === "password") {
    robotHidden.current = true;

    if (passwordIdleTimer) window.clearTimeout(passwordIdleTimer);

    passwordIdleTimer = window.setTimeout(() => {
      robotHidden.current = false;
    }, 1500);
  }
};

    const animate = (time: number) => {
      const robot = robotRef.current;

      if (robot) {
        const pointer = pointerPosition.current;
        const position = robotPosition.current;
        const startled = time < startledUntil;

        const offsetX = startled ? 115 : 65;
        const offsetY = startled ? -105 : -55;

        const targetX = pointer.x + offsetX;
        const targetY = pointer.y + offsetY;

        const elapsed = previousTime ? Math.min(time - previousTime, 32) : 16;
        previousTime = time;

        const speed = startled ? 0.035 : 0.012;
        const factor = 1 - Math.pow(1 - speed, elapsed / 16);

        if (!robotHidden.current) {
          position.x += (targetX - position.x) * factor;
          position.y += (targetY - position.y) * factor;

          robot.style.transform =
            `translate3d(${position.x - 24}px, ${position.y - 24}px, 0)`;
          robot.style.opacity = "1";
        } else {
          robot.style.opacity = "0";
        }

        robot.classList.toggle("robot-startled", startled);
      }

      frame = requestAnimationFrame(animate);
    };

    pointerPosition.current = {
      x: window.innerWidth / 2,
      y: window.innerHeight / 2
    };

    robotPosition.current = {
      x: window.innerWidth / 2 + 65,
      y: window.innerHeight / 2 - 55
    };

    window.addEventListener("mousemove", movePointer);
    document.addEventListener("focusin", handleFocusIn);
document.addEventListener("focusout", handleFocusOut);
document.addEventListener("input", handlePasswordInput);

    frame = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("mousemove", movePointer);
      document.removeEventListener("focusin", handleFocusIn);
document.removeEventListener("focusout", handleFocusOut);
document.removeEventListener("input", handlePasswordInput);

if (passwordIdleTimer) window.clearTimeout(passwordIdleTimer);
    };
  }, []);
  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setNotice("");
    setLoading(true);

    try {
      const endpoint =
        mode === "forgot"
          ? "/api/auth/forgot-password"
          : mode === "reset"
            ? "/api/auth/reset-password"
            : mode === "login"
              ? "/api/auth/login"
              : "/api/auth/register";

      const body =
        mode === "forgot"
          ? { email }
          : mode === "reset"
            ? { email, otp, new_password: newPassword }
            : mode === "login"
              ? { email, password }
              : { name, email, password };

      const response = await fetch(apiUrl(endpoint), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Request failed.");

      if (mode === "forgot") {
        setNotice(data.message || "If an account exists, a reset code will be sent.");
        setMode("reset");
      } else if (mode === "reset") {
        setNotice(data.message || "Password updated. Sign in with your new password.");
        setMode("login");
        setOtp("");
        setNewPassword("");
        setPassword("");
      } else {
        setCelebrating(mode);
        window.setTimeout(() => onAuthenticated(data.access_token, data.user), mode === "login" ? 1500 : 1800);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to connect to DEBUGNEX.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className={`auth-screen ${mode === "register" ? "register-screen" : "login-screen"}`}>
      <div className="auth-blueprint" />
      <div
  ref={robotRef}
  className={`cursor-robot ${
  celebrating === "login"
    ? "robot-celebrating robot-login-blast"
    : celebrating === "register"
      ? "robot-celebrating robot-register-party"
      : ""
}`}
  aria-hidden="true"
>
  <div className="robot-burst">
    <span>âœ¦</span>
    <span>âœ§</span>
    <span>â˜…</span>
    <span>âœ¦</span>
    <span>âœ§</span>
    <span>â˜…</span>
  </div>
  <div className="robot-glow" />
  <div className="robot-body">
    <div className="robot-copter">
  <span className="copter-blade blade-left" />
  <span className="copter-blade blade-right" />
  <span className="copter-hub" />
</div>
    <div className="robot-face">
  <span className="robot-eye left-eye" />
  <span className="robot-eye right-eye" />
  <span className="robot-cheek left-cheek" />
  <span className="robot-cheek right-cheek" />
  <span className="robot-mouth" />
</div>
    <div className="robot-eye-light" />
  </div>
  <span className="robot-label">NEXUS</span>
</div>

      <section className={`auth-card ${mode === "register" ? "register-mode" : "login-mode"}`}>
        <div className="auth-brand">
          <div className="auth-brand-mark"><Activity size={25} /></div>
          <div>
            <strong>DEBUGNEX</strong>
            <span>INTELLIGENT DEBUGGING SYSTEM</span>
          </div>
        </div>

        <div className={`auth-orbit ${mode === "register" ? "register-orbit" : "login-orbit"}`}>
          <div className="auth-orbit-ring orbit-a" />
          <div className="auth-orbit-ring orbit-b" />
          <div className="auth-orbit-core">
            <Activity size={31} />
          </div>
          <span className="orbit-point point-a" />
          <span className="orbit-point point-b" />
          <span className="orbit-point point-c" />
        </div>

        <div className="auth-heading">
          <span className="auth-eyebrow">SIGNAL FORGE / SECURE ACCESS</span>
          <h1>{mode === "login" ? "Welcome back." : mode === "register" ? "Create your account." : mode === "forgot" ? "Reset your password." : "Verify your email."}</h1>
          <p>
            {mode === "login"
              ? "Your debugging workspace is ready."
              : mode === "register"
                ? "Start building a clearer path through every error."
                : mode === "forgot"
                  ? "We’ll help you get back into your workspace."
                  : "Enter the code from your email and choose a new password."}
          </p>
        </div>

        {(mode === "login" || mode === "register") ? (
          <div className="auth-tabs">
            <button type="button" className={mode === "login" ? "selected" : ""} onClick={() => { setMode("login"); setError(""); setNotice(""); }}>Sign in</button>
            <button type="button" className={mode === "register" ? "selected" : ""} onClick={() => { setMode("register"); setError(""); setNotice(""); }}>Create account</button>
          </div>
        ) : (
          <button type="button" className="auth-back" onClick={() => { setMode("login"); setError(""); setNotice(""); }}>← Back to sign in</button>
        )}

        <form className="auth-form" onSubmit={submit}>
          {mode === "register" && (
            <label>
              FULL NAME
              <span className="auth-input">
                <User size={16} />
                <input value={name} onChange={e => setName(e.target.value)} placeholder="Your name" minLength={2} maxLength={80} required />
              </span>
            </label>
          )}

          <label>
            EMAIL ADDRESS
            <span className="auth-input">
              <Mail size={16} />
              <input type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@example.com" autoComplete="email" disabled={mode === "reset"} required />
            </span>
          </label>

          {(mode === "login" || mode === "register") && (
            <label>
              PASSWORD
              <span className="auth-input">
                <LockKeyhole size={16} />
                <input type={showPassword ? "text" : "password"} value={password} onChange={e => setPassword(e.target.value)} placeholder="8+ characters, upper/lowercase and number" minLength={8} maxLength={128} pattern="(?=.*[a-z])(?=.*[A-Z])(?=.*[0-9]).{8,}" title="Use at least 8 characters with uppercase, lowercase, and a number." autoComplete={mode === "login" ? "current-password" : "new-password"} required />
                <button type="button" className="auth-password-toggle" aria-label={showPassword ? "Hide password" : "Show password"} onClick={() => setShowPassword(value => !value)}>
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </span>
            </label>
          )}

          {mode === "forgot" && (
            <p className="auth-help">Enter the email address linked to your account. We will send a six-digit code that expires after 10 minutes.</p>
          )}

          {mode === "reset" && (
            <>
              <label>
                EMAIL VERIFICATION CODE
                <span className="auth-input">
                  <ShieldCheck size={16} />
                  <input inputMode="numeric" autoComplete="one-time-code" value={otp} onChange={e => setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))} placeholder="Enter 6-digit code" pattern="[0-9]{6}" maxLength={6} required />
                </span>
              </label>
              <label>
                NEW PASSWORD
                <span className="auth-input">
                  <LockKeyhole size={16} />
                  <input type={showPassword ? "text" : "password"} value={newPassword} onChange={e => setNewPassword(e.target.value)} placeholder="8+ characters, upper/lowercase and number" minLength={8} maxLength={128} pattern="(?=.*[a-z])(?=.*[A-Z])(?=.*[0-9]).{8,}" title="Use at least 8 characters with uppercase, lowercase, and a number." autoComplete="new-password" required />
                  <button type="button" className="auth-password-toggle" aria-label={showPassword ? "Hide password" : "Show password"} onClick={() => setShowPassword(value => !value)}>
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </span>
              </label>
            </>
          )}

          {mode === "login" && (
            <button type="button" className="auth-forgot" onClick={() => { setMode("forgot"); setError(""); setNotice(""); }}>
              Forgot password?
            </button>
          )}

          {notice && <div className="auth-notice" role="status">{notice}</div>}
          {error && <div className="auth-error" role="alert">{error}</div>}

          <button className="auth-submit" type="submit" disabled={loading}>
            {loading ? "PLEASE WAIT..." : mode === "login" ? "ENTER WORKSPACE" : mode === "register" ? "CREATE ACCOUNT" : mode === "forgot" ? "SEND RESET CODE" : "RESET PASSWORD"}
            {!loading && <ArrowRight size={17} />}
          </button>
        </form>

        <div className="auth-security">
          <ShieldCheck size={16} />
          <span>Your account is protected by DEBUGNEX authentication.</span>
        </div>

        <footer className="auth-footer">
          DEBUGNEX <span>Â·</span> ENGINEERED FOR CLARITY
        </footer>
      </section>
    </main>
  );
}
