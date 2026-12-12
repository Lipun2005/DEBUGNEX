import { useEffect, useState } from "react";
import { apiUrl } from "./api";
import AuthScreen from "./AuthScreen";
import App from "./App";

interface User {
  id: number;
  name: string;
  email: string;
}

export default function AuthGate() {
  const [initialToken] = useState<string | null>(() =>
    localStorage.getItem("debugnex_token"),
  );
  const [token, setToken] = useState<string | null>(initialToken);
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(() => Boolean(initialToken));

  useEffect(() => {
    if (!initialToken) return;

    let active = true;

    fetch(apiUrl("/api/auth/me"), {
      headers: {
        Authorization: `Bearer ${initialToken}`,
      },
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Session expired");
        return response.json() as Promise<User>;
      })
      .then((account) => {
        if (!active) return;
        setToken(initialToken);
        setUser(account);
      })
      .catch(() => {
        if (!active) return;
        localStorage.removeItem("debugnex_token");
        setToken(null);
        setUser(null);
      })
      .finally(() => {
        if (active) setChecking(false);
      });

    return () => {
      active = false;
    };
  }, [initialToken]);

  const handleAuthenticated = (newToken: string, account: User) => {
    localStorage.setItem("debugnex_token", newToken);
    setToken(newToken);
    setUser(account);
  };

  if (checking) {
    return (
      <div
        style={{
          minHeight: "100vh",
          display: "grid",
          placeItems: "center",
          background: "#F1EBDD",
          color: "#242922",
          fontFamily: "DM Mono, monospace",
          fontSize: "12px",
        }}
      >
        VERIFYING DEBUGNEX SESSION...
      </div>
    );
  }

  if (!token || !user) {
    return <AuthScreen onAuthenticated={handleAuthenticated} />;
  }

  return <App authToken={token} currentUser={user} />;
}
