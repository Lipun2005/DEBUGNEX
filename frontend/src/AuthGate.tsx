import { apiUrl } from "./api";

import { useEffect, useState } from "react";
import AuthScreen from "./AuthScreen";
import App from "./App";



interface User {
  id: number;
  name: string;
  email: string;
}

export default function AuthGate() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    const savedToken = localStorage.getItem("debugnex_token");

    if (!savedToken) {
      setChecking(false);
      return;
    }

    fetch(apiUrl("/api/auth/me"), {
      headers: {
        Authorization: `Bearer ${savedToken}`
      }
    })
      .then(async response => {
        if (!response.ok) {
          throw new Error("Session expired");
        }
        return response.json();
      })
      .then(account => {
        setToken(savedToken);
        setUser(account);
      })
      .catch(() => {
        localStorage.removeItem("debugnex_token");
      })
      .finally(() => {
        setChecking(false);
      });
  }, []);

  const handleAuthenticated = (newToken: string, account: User) => {
    localStorage.setItem("debugnex_token", newToken);
    setToken(newToken);
    setUser(account);
  };

  if (checking) {
    return (
      <div style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        background: "#F1EBDD",
        color: "#242922",
        fontFamily: "DM Mono, monospace",
        fontSize: "12px"
      }}>
        VERIFYING DEBUGNEX SESSION...
      </div>
    );
  }

  if (!token || !user) {
    return <AuthScreen onAuthenticated={handleAuthenticated} />;
  }

  return <App authToken={token} currentUser={user} />;
}
