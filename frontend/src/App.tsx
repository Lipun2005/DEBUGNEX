import { apiUrl } from "./api";

import { useEffect, useRef, useState } from "react";import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Activity, ArrowRight, Bot, Bug, CheckCircle2,
  ChevronRight, CircleHelp, Clock3, Code2, FileCode2, FileText,
  FolderOpen, Gauge, History, LayoutDashboard, Menu, MessageSquare,
    Plus, Search, Settings, ShieldCheck, Sparkles, Upload, Copy,
  X, Zap, Volume2, VolumeX, Mic
} from "lucide-react";
import "./App.css";
import DashboardRobot from "./DashboardRobot";
import prettier from "prettier/standalone";
import babelParser from "prettier/plugins/babel";
import typescriptParser from "prettier/plugins/typescript";
import estreePlugin from "prettier/plugins/estree";
const sampleError = `Traceback (most recent call last):
  File "app.py", line 18, in <module>
    result = calculate_total(items)
  File "app.py", line 12, in calculate_total
    total += item["price"]
TypeError: unsupported operand type(s) for +=: 'int' and 'str'`;

interface AppProps {
  authToken: string;
  currentUser: {
    id: number;
    name: string;
    email: string;
  };
}

async function formatCorrectedCode(
    source: string | null | undefined,
    language: string
): Promise<string | null> {
    if (!source?.trim()) return source ?? null;

    const normalizedLanguage = language.toLowerCase();
    const isTypeScript = ["typescript", "ts"].includes(normalizedLanguage);
    const isJavaScript = ["javascript", "js"].includes(normalizedLanguage);

    // Prettier's Babel parser is only used for JavaScript and TypeScript.
    if (!isJavaScript && !isTypeScript) return source;

    // Remove HTML-encoded spaces that can break JavaScript parsing.
    const cleanSource = source
        .replace(/&#x20;|&nbsp;/gi, " ")
        .trim();

    try {
        return await prettier.format(cleanSource, {
            parser: isTypeScript ? "typescript" : "babel",
            plugins: [babelParser, typescriptParser, estreePlugin],
            semi: true,
            singleQuote: true,
            tabWidth: 4,
        });
    } catch (error) {
        console.warn("Code formatting skipped:", error);
        return cleanSource;
    }
}

function App({ authToken, currentUser }: AppProps) {
  const authHeaders = {
  Authorization: `Bearer ${authToken}`
};
const handleLogout = () => {
  localStorage.removeItem("debugnex_token");
  window.location.reload();
};
  const [activePage, setActivePage] = useState("Debug Workspace");
const [code, setCode] = useState(sampleError);
const [selectedLanguage, setSelectedLanguage] = useState("auto");
const [analysis, setAnalysis] = useState<any>(null);
const [isAnalyzing, setIsAnalyzing] = useState(false);
const [analysisError, setAnalysisError] = useState("");
const [copiedFix, setCopiedFix] = useState(false);
const [generatedTests, setGeneratedTests] = useState<any>(null);
const [copiedTests, setCopiedTests] = useState(false);
const [testGenerationError, setTestGenerationError] = useState("");
const [historyItems, setHistoryItems] = useState<any[]>([]);
const [historyLoading, setHistoryLoading] = useState(false);
const [historyError, setHistoryError] = useState("");
const [historySearch, setHistorySearch] = useState("");
const [historyFilter, setHistoryFilter] = useState("all");
const [verification, setVerification] = useState<any>(null);
const [isVerifying, setIsVerifying] = useState(false);
const [verificationError, setVerificationError] = useState("");

const [chatMessages, setChatMessages] = useState<
  { role: "user" | "assistant"; content: string }[]
>([]);
const [conversationId, setConversationId] = useState<number | null>(null);
const [savedConversations, setSavedConversations] = useState<any[]>([]);
const [chatInput, setChatInput] = useState("");
const [chatLoading, setChatLoading] = useState(false);
const [chatError, setChatError] = useState("");
const robotStatus = analysisError || verificationError || chatError
  ? "error"
  : isAnalyzing
    ? "scanning"
    : isVerifying
      ? "verifying"
      : chatLoading
        ? "thinking"
        : "idle";
const [isListening, setIsListening] = useState(false);
const [speakingMessage, setSpeakingMessage] = useState<number | null>(null);

const recognitionRef = useRef<any>(null);



const originalFixLine =
  code.trim() || "Original source unavailable";

  const [showMobileMenu, setShowMobileMenu] = useState(false);
  useEffect(() => {
  if (activePage !== "History" && activePage !== "Dashboard") return;

  const loadHistory = async () => {
    setHistoryLoading(true);
    setHistoryError("");

    try {
      const response = await fetch(
  apiUrl("/api/history"),
  {
    headers: authHeaders
  }
);

      if (!response.ok) {
        throw new Error(`History loading failed: HTTP ${response.status}`);
      }

      const result = await response.json();
      setHistoryItems(result.items ?? []);
    } catch (error) {
      setHistoryError(
        error instanceof Error
          ? error.message
          : "Unable to load analysis history."
      );
    } finally {
      setHistoryLoading(false);
    }
  };

  loadHistory();
}, [activePage]);

const filteredHistoryItems = historyItems.filter((item) => {
  const search = historySearch.toLowerCase();

  const matchesSearch =
    item.error_type?.toLowerCase().includes(search) ||
    item.root_cause?.toLowerCase().includes(search) ||
    item.project_name?.toLowerCase().includes(search);

  const matchesFilter =
    historyFilter === "all" ||
    item.error_type?.toLowerCase() === historyFilter;

  return matchesSearch && matchesFilter;
});

useEffect(() => {
  fetch(apiUrl("/api/conversations"), {
    headers: authHeaders
  })
    .then(response => {
      if (!response.ok) throw new Error("Unable to load conversations.");
      return response.json();
    })
    .then(data => setSavedConversations(data))
    .catch(error => console.error("Conversation loading failed:", error));
}, []);
const sendChatMessage = async () => {
  const message = chatInput.trim();

  if (!message || chatLoading) return;

  const userMessage = {
    role: "user" as const,
    content: message
  };

  const updatedMessages = [...chatMessages, userMessage];

  setChatMessages([
    ...updatedMessages,
    { role: "assistant", content: "" }
  ]);

  setChatInput("");
  setChatError("");
  setChatLoading(true);

  try {
    const response = await fetch(apiUrl("/api/chat/stream"), {
      method: "POST",
      headers: {
  "Content-Type": "application/json",
  ...authHeaders
},
      body: JSON.stringify({
        message,
        conversation: chatMessages.slice(-10),
        conversation_id: conversationId,
        analysis_context: analysis
  ? {
      error_type: analysis.error_type,
      root_cause: analysis.root_cause,
      explanation: analysis.explanation,
      language: analysis.language,
      suggested_fix: analysis.suggested_fix,
      corrected_code: analysis.corrected_code,
      file_path: analysis.file_path,
      error_line: analysis.error_line,
      source_context: analysis.source_context,
      location_confidence: analysis.location_confidence
    }
  : null
      })
    });

    if (!response.ok || !response.body) {
      throw new Error("Unable to start the Gemini streaming response.");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    const processEvent = (event: string) => {
      const dataLine = event
        .split("\n")
        .find(line => line.startsWith("data:"));

      if (!dataLine) return;

      const data = JSON.parse(dataLine.slice(5).trim());
      if (data.conversation_id) {
  setConversationId(data.conversation_id);
}

      if (data.text) {
        setChatMessages(current => {
          const next = [...current];
          const lastIndex = next.length - 1;
          const lastMessage = next[lastIndex];

          if (lastMessage?.role === "assistant") {
            next[lastIndex] = {
              ...lastMessage,
              content: lastMessage.content + data.text
            };
          }

          return next;
        });
      }

      if (data.error) {
        throw new Error(data.error);
      }
    };

    while (true) {
      const { value, done } = await reader.read();

      if (done) break;

      buffer += decoder.decode(value, { stream: true });

      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";

      for (const event of events) {
        processEvent(event);
      }
    }

    buffer += decoder.decode();

    if (buffer.trim()) {
      processEvent(buffer);
    }

  } catch (error) {
    setChatError(
      error instanceof Error
        ? error.message
        : "Something went wrong while contacting Gemini."
    );

    setChatMessages(current => {
      const next = [...current];
      const lastIndex = next.length - 1;

      if (
        next[lastIndex]?.role === "assistant" &&
        !next[lastIndex].content
      ) {
        next.pop();
      }

      return next;
    });
  } finally {
  setChatLoading(false);

  fetch(apiUrl("/api/conversations"), {
  headers: authHeaders
})
    .then(response => response.json())
    .then(data => setSavedConversations(data))
    .catch(error => console.error("Conversation refresh failed:", error));
}
};

const openConversation = async (id: number) => {
  try {
    const response = await fetch(
  apiUrl(`/api/conversations/${id}/messages`),
  {
    headers: authHeaders
  }
);

    if (!response.ok) throw new Error("Unable to open conversation.");

    const messages = await response.json();

    setConversationId(id);
    setChatMessages(
      messages.map((item: any) => ({
        role: item.role,
        content: item.content
      }))
    );
    setChatError("");
  } catch (error) {
    setChatError(
      error instanceof Error ? error.message : "Unable to open conversation."
    );
  }
};

const speakMessage = (index: number, content: string) => {
  if (!("speechSynthesis" in window)) {
    setChatError("Speech playback is not supported in this browser.");
    return;
  }

  window.speechSynthesis.cancel();

  const plainText = content
    .replace(/```[\s\S]*?```/g, "Code block omitted from audio.")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/[#>*_~]/g, "")
    .replace(/\s+/g, " ")
    .trim();

  const utterance = new SpeechSynthesisUtterance(plainText);
  utterance.lang = "en-US";

  utterance.onend = () => setSpeakingMessage(null);
  utterance.onerror = () => setSpeakingMessage(null);

  setSpeakingMessage(index);
  window.speechSynthesis.speak(utterance);
};

const stopSpeaking = () => {
  window.speechSynthesis.cancel();
  setSpeakingMessage(null);
};

const startVoiceInput = () => {
  if (isListening) {
    recognitionRef.current?.stop();
    setIsListening(false);
    return;
  }

  const SpeechRecognitionAPI =
    (window as any).SpeechRecognition ||
    (window as any).webkitSpeechRecognition;

  if (!SpeechRecognitionAPI) {
    setChatError("Voice input is not supported in this browser. Try Chrome.");
    return;
  }

  setChatError("");

  const recognition = new SpeechRecognitionAPI();
  recognition.lang = "en-US";
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  recognition.onresult = (event: any) => {
    const transcript = event.results[0][0].transcript;
    setChatInput(transcript);
  };

  recognition.onerror = () => {
    setChatError("Could not recognize your voice. Please try again.");
    setIsListening(false);
  };

  recognition.onend = () => {
    setIsListening(false);
    recognitionRef.current = null;
  };

  recognitionRef.current = recognition;
  setIsListening(true);
  recognition.start();
};


const totalAnalyses = historyItems.length;

const typeErrorCount = historyItems.filter(
  (item) => item.error_type?.toLowerCase() === "typeerror"
).length;

const unknownErrorCount = historyItems.filter(
  (item) => item.error_type?.toLowerCase() === "unknown error"
).length;

const averageConfidence =
  totalAnalyses > 0
    ? Math.round(
        historyItems.reduce(
          (sum, item) => sum + (Number(item.confidence) || 0),
          0
        ) / totalAnalyses
      )
    : 0;


  const navigation = [
    { section: "WORKSPACE", items: [
      { name: "Dashboard", icon: LayoutDashboard },
      { name: "Debug Workspace", icon: Bug },
      { name: "Project Analyzer", icon: FolderOpen },
      { name: "AI Assistant", icon: Bot },
    ]},
    { section: "INSIGHTS", items: [
      { name: "History", icon: History },
      { name: "Analytics", icon: Activity },
      { name: "Reports", icon: FileText },
    ]},
    { section: "DEVELOPMENT", items: [
      { name: "VS Code Extension", icon: Code2 },
      { name: "Settings", icon: Settings },
    ]},
  ];

  const handleAnalyze = async () => {
  if (!code.trim()) {
    setAnalysisError("Please paste an error or code before analysis.");
    return;
  }

 setIsAnalyzing(true);
setAnalysisError("");
setAnalysis(null);
setCopiedFix(false);

setGeneratedTests(null);
setCopiedTests(false);
setTestGenerationError("");
setVerification(null);
setIsVerifying(false);
setVerificationError("");

  try {
    const response = await fetch(apiUrl("/api/analyze"), {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...authHeaders
      },
      body: JSON.stringify({
  content: code,
  language: selectedLanguage,
  project_name: "DEBUGNEX Demo",
  input_type: "log",
}),
    });

    if (!response.ok) {
      throw new Error(`Analysis failed: HTTP ${response.status}`);
    }

    const result = await response.json();

result.corrected_code = await formatCorrectedCode(
  result.corrected_code,
  result.language || selectedLanguage
);

setVerification(null);
setVerificationError("");
setGeneratedTests(null);
setTestGenerationError("");
setAnalysis(result);

// Generate regression tests for the detected error.
try {
  const testResponse = await fetch(
    apiUrl("/api/tests/generate"),
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...authHeaders
      },
      body: JSON.stringify({
  language: result.language,
  error_type: result.error_type,
  original_code: code,
  corrected_code: result.corrected_code ?? null,
}),
    }
  );

  if (!testResponse.ok) {
    throw new Error(`Test generation failed: HTTP ${testResponse.status}`);
  }

  const testResult = await testResponse.json();
  setGeneratedTests(testResult);

} catch (error) {
  setTestGenerationError(
    error instanceof Error
      ? error.message
      : "Unable to generate regression tests."
  );
}

// Verify the proposed fix using restricted checks.
if (result.corrected_code) {
  setIsVerifying(true);
  setVerificationError("");

  try {
    const verifyResponse = await fetch(
      apiUrl("/api/verify"),
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...authHeaders
        },
        body: JSON.stringify({
  language: result.language,
  error_type: result.error_type,
  original_code: code,
  corrected_code: result.corrected_code ?? null,
}),
      }
    );

    if (!verifyResponse.ok) {
      throw new Error(
        `Verification failed: HTTP ${verifyResponse.status}`
      );
    }

    const verifyResult = await verifyResponse.json();
    setVerification(verifyResult);

  } catch (error) {
    setVerificationError(
      error instanceof Error
        ? error.message
        : "Unable to verify the proposed fix."
    );
  } finally {
    setIsVerifying(false);
  }
}


  } catch (error) {
    setAnalysisError(
      error instanceof Error
        ? error.message
        : "Unable to connect to the DEBUGNEX backend."
    );
  } finally {
    setIsAnalyzing(false);
  }
};

  return (
    <div className="app-shell">
      {showMobileMenu && <div className="mobile-overlay" onClick={() => setShowMobileMenu(false)} />}
      <aside className={`sidebar ${showMobileMenu ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><Bug size={22} /></div>
          <div><strong>DEBUGNEX</strong><span>INTELLIGENT DEBUGGING</span></div>
          <button className="mobile-close" onClick={() => setShowMobileMenu(false)}><X /></button>
        </div>

        <button className="new-analysis" onClick={() => { setCode(""); setActivePage("Debug Workspace"); }}>
          <Plus size={17} /> New analysis <span>⌘ K</span>
        </button>

        {navigation.map(group => (
          <div className="nav-group" key={group.section}>
            <p className="nav-heading">{group.section}</p>
            {group.items.map(item => {
              const Icon = item.icon;
              return (
                <button key={item.name}
                  className={`nav-item ${activePage === item.name ? "active" : ""}`}
                  onClick={() => { setActivePage(item.name); setShowMobileMenu(false); }}>
                  <Icon size={17} strokeWidth={1.8} />
                  {item.name}
                  {item.name === "AI Assistant" && <span className="nav-dot" />}
                </button>
              );
            })}
          </div>
        ))}

        <div className="sidebar-bottom">
          <div className="security-note">
            <ShieldCheck size={19} />
            <div><strong>Secure workspace</strong><span>Your code stays yours.</span></div>
          </div>
          <div className="profile">
  <div className="avatar">
    {currentUser.name.charAt(0).toUpperCase()}
  </div>
  <div>
    <strong>{currentUser.name}</strong>
    <span>{currentUser.email}</span>
  </div>
  <button
    type="button"
    className="text-button"
    onClick={handleLogout}
    title="Sign out"
  >
    Sign out
  </button>
</div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <button className="mobile-menu" onClick={() => setShowMobileMenu(true)}><Menu /></button>
          <div className="breadcrumbs"><span>Workspace</span><ChevronRight size={14} /><strong>{activePage}</strong></div>
          <div className="topbar-right">
            <div className="system-status"><span /> SYSTEM READY</div>
            <button className="icon-button" title="Help"><CircleHelp size={18} /></button>
            <button className="icon-button" title="Settings" onClick={() => setActivePage("Settings")}><Settings size={18} /></button>
          </div>
        </header>

        <div className="page-content">


{activePage === "Dashboard" ? (
  <div className="history-page">
    <div className="welcome-row">
      <div>
        <div className="eyebrow">
          <span className="eyebrow-line" />
          DEBUGNEX OVERVIEW
        </div>
        <h1>Your dashboard.</h1>
        <p className="page-subtitle">
          Your debugging activity and analysis performance.
        </p>
      </div>
    </div>

    <div className="metric-grid">
      <div className="metric-card">
        <span>Total analyses</span>
        <strong>{totalAnalyses}</strong>
        <small>Saved debugging sessions</small>
      </div>

      <div className="metric-card">
        <span>TypeErrors</span>
        <strong>{typeErrorCount}</strong>
        <small>Identified TypeErrors</small>
      </div>

      <div className="metric-card">
        <span>Unknown errors</span>
        <strong>{unknownErrorCount}</strong>
        <small>Require further investigation</small>
      </div>

      <div className="metric-card">
        <span>Average confidence</span>
        <strong>{averageConfidence}%</strong>
        <small>Combined analysis confidence</small>
      </div>
    </div>

    <section className="panel history-panel">
      <div className="panel-heading">
        <div className="panel-title">
          <Activity size={18} />
          <strong>Recent activity</strong>
        </div>
        <span className="panel-meta">LATEST 5</span>
      </div>

      {historyItems.length === 0 ? (
        <p>No analysis activity yet.</p>
      ) : (
        <div className="history-list">
          {historyItems.slice(0, 5).map((item) => (
            <div className="history-item" key={item.id}>
              <div className="history-item-main">
                <div className="history-item-title">
                  <strong>{item.error_type}</strong>
                  <span className={`severity-tag ${item.severity}`}>
                    {item.severity}
                  </span>
                </div>
                <p>{item.root_cause}</p>
                <div className="history-meta">
                  <span>{item.project_name}</span>
                  <span>{item.language}</span>
                  <span>{item.created_at}</span>
                </div>
              </div>
              <div className="history-confidence">
                <strong>{item.confidence}%</strong>
                <span>Confidence</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  </div>
) : activePage === "History" ? (

  <div className="history-page">
    <div className="welcome-row">
      <div>
        <div className="eyebrow">
          <span className="eyebrow-line" />
          DEBUGGING MEMORY
        </div>
        <h1>Analysis history.</h1>
        <p className="page-subtitle">
          Revisit previous errors, diagnoses and suggested fixes.
        </p>
      </div>
      <div className="date-label">
        <History size={15} /> {historyItems.length} saved analyses
      </div>
    </div>

    <section className="panel history-panel">
      <div className="panel-heading">
        <div className="panel-title">
          <History size={18} />
          <strong>Previous analyses</strong>
        </div>
        <span className="panel-meta">LATEST FIRST</span>
      </div>

      {historyLoading ? (
        <p>Loading your debugging history...</p>
      ) : historyError ? (
        <p>{historyError}</p>
      ) : historyItems.length === 0 ? (
        <p>No saved analyses yet.</p>
            ) : (
        <>
          <div className="history-controls">
            <input
              type="text"
              placeholder="Search errors or projects..."
              value={historySearch}
              onChange={(e) => setHistorySearch(e.target.value)}
            />

            <select
              value={historyFilter}
              onChange={(e) => setHistoryFilter(e.target.value)}
            >
              <option value="all">All error types</option>
              <option value="typeerror">TypeError</option>
              <option value="unknown error">Unknown error</option>
            </select>
          </div>

          <div className="history-list">
          {filteredHistoryItems.map((item) => (
            <div className="history-item" key={item.id}>
              <div className="history-item-main">
                <div className="history-item-title">
                  <strong>{item.error_type}</strong>
                  <span className={`severity-tag ${item.severity}`}>
                    {item.severity}
                  </span>
                </div>

                <p>{item.root_cause}</p>

                <div className="history-meta">
                  <span>{item.project_name}</span>
                  <span>{item.language}</span>
                  <span>{item.created_at}</span>
                </div>
              </div>

              <div className="history-confidence">
                <strong>{item.confidence}%</strong>
                <span>Confidence</span>
              </div>
            </div>
                    ))}
          </div>
        </>
      )}
    </section>
  
  </div>
) : activePage === "AI Assistant" ? (
  <div className="chat-page">
    <div className="welcome-row">
      <div>
        <div className="eyebrow">
          <span className="eyebrow-line" /> DEBUGNEX COPILOT
        </div>
        <h1>Your debugging partner.</h1>
        <p className="page-subtitle">
          Ask questions, investigate errors and understand your code.
        </p>
      </div>
      <div className="date-label">
        <Bot size={16} /> GEMINI POWERED
      </div>
    </div>

    <section className="panel chat-panel">
      <div className="panel-heading">
        <div className="panel-title">
          <Bot size={18} />
          <strong>DEBUGNEX Assistant</strong>
        </div>
        <span className="panel-meta">GEMINI · FREE TIER</span>
      </div>

            <div className="conversation-history">
        <button
          className="new-chat-button"
          onClick={() => {
            setConversationId(null);
            setChatMessages([]);
            setChatInput("");
            setChatError("");
          }}
        >
          + New Chat
        </button>

        <div className="saved-conversations">
  {savedConversations.map((conversation: any) => (
    <div className="conversation-row" key={conversation.id}>
      <button
        className={`conversation-item ${
          conversationId === conversation.id ? "active" : ""
        }`}
        onClick={() => openConversation(conversation.id)}
      >
        {conversation.title}
      </button>

      <button
  className="rename-conversation-button"
  onClick={async () => {
    const newTitle = window.prompt(
      "Enter a new conversation name:",
      conversation.title
    );

    if (!newTitle?.trim()) return;

    try {
      const response = await fetch(
        apiUrl(`/api/conversations/${conversation.id}`),
        {
          method: "PUT",
          headers: {
  "Content-Type": "application/json",
  ...authHeaders
},
          body: JSON.stringify({ title: newTitle.trim() })
        }
      );

      if (!response.ok) throw new Error("Rename failed.");

      setSavedConversations(current =>
        current.map(item =>
          item.id === conversation.id
            ? { ...item, title: newTitle.trim() }
            : item
        )
      );
    } catch {
      setChatError("Unable to rename this conversation.");
    }
  }}
>
  Rename
</button>
      <button
        className="delete-conversation-button"
        onClick={async () => {
          if (!window.confirm("Delete this conversation permanently?")) return;

          try {
            const response = await fetch(
              apiUrl(`/api/conversations/${conversation.id}`),
              {
  method: "DELETE",
  headers: authHeaders
}
            );

            if (!response.ok) throw new Error("Deletion failed.");

            setSavedConversations(current =>
              current.filter(item => item.id !== conversation.id)
            );

            if (conversationId === conversation.id) {
              setConversationId(null);
              setChatMessages([]);
            }
          } catch {
            setChatError("Unable to delete this conversation.");
          }
        }}
        title="Delete conversation"
      >
        <X size={15} />
      </button>
    </div>
  ))}
</div>
      </div>
      <div className="chat-messages">
        {chatMessages.length === 0 && (
          <div className="chat-welcome">
            <Bot size={34} />
            <h2>How can I help you debug?</h2>
            <p>
              Ask about errors, code fixes, programming concepts
              or your current analysis.
            </p>
            <div className="chat-suggestions">
              <button onClick={() => setChatInput("Explain Python TypeError with an example.")}>
                Explain a TypeError
              </button>
              <button onClick={() => setChatInput("How can I debug a JavaScript ReferenceError?")}>
                Debug JavaScript
              </button>
              <button onClick={() => setChatInput("How do I write effective unit tests?")}>
                Generate testing ideas
              </button>
            </div>
          </div>
        )}

        {chatMessages.map((message, index) => (
          <div
            key={index}
            className={`chat-message ${message.role}`}
          >
            <div className="chat-avatar">
              {message.role === "assistant" ? <Bot size={17} /> : <span>You</span>}
            </div>
            <div className="chat-bubble">
              <strong>
                {message.role === "assistant" ? "DEBUGNEX" : "You"}
              </strong>
              {message.role === "assistant" && message.content && (
  <div className="chat-message-actions">
    <button
      type="button"
      onClick={() => speakMessage(index, message.content)}
    >
      <Volume2 size={15} />
      Listen
    </button>

    {speakingMessage === index && (
      <button type="button" onClick={stopSpeaking}>
        <VolumeX size={15} />
        Stop
      </button>
    )}
  </div>
)}
              
             
<div className="markdown-content">
  <ReactMarkdown
    remarkPlugins={[remarkGfm]}
    components={{
      pre({ children }) {
        const codeText = String(
          (children as any)?.props?.children ?? ""
        );

        return (
          <div className="markdown-code-block">
            <button
              className="markdown-copy-button"
              onClick={() => {
                navigator.clipboard.writeText(codeText);
              }}
            >
              <Copy size={14} />
              Copy code
            </button>
            <pre>{children}</pre>
          </div>
        );
      }
    }}
  >
    {message.content}
  </ReactMarkdown>
</div>

            </div>
          </div>
        ))}

        {chatLoading && (
          <div className="chat-loading">
            <Bot size={18} />
            DEBUGNEX is thinking...
          </div>
        )}

        {chatError && (
          <div className="chat-error">
            {chatError}
          </div>
        )}
      </div>

      <div className="chat-composer">
        <textarea
          value={chatInput}
          onChange={(event) => setChatInput(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              void sendChatMessage();
            }
          }}
          placeholder="Ask DEBUGNEX anything about your code..."
          rows={3}
          disabled={chatLoading}
        />
        <button
  type="button"
  className={`chat-mic-button ${isListening ? "listening" : ""}`}
  onClick={startVoiceInput}
  disabled={chatLoading}
>
  <Mic size={18} />
  {isListening ? "Listening..." : "Speak"}
</button>
        <button
          onClick={() => void sendChatMessage()}
          disabled={chatLoading || !chatInput.trim()}
        >
          <ArrowRight size={18} />
          Send
        </button>
      </div>

      <div className="chat-disclaimer">
        AI-generated suggestions may be incorrect. Verify fixes before using them.
      </div>
    </section>
  </div>
) : (
  <>


          <div className="welcome-row">
            <div>
              <div className="eyebrow"><span className="eyebrow-line" /> THE DEBUGGING WORKBENCH</div>
              <h1>{activePage === "Debug Workspace" ? "Find the signal in the noise." : activePage}</h1>
              <p className="page-subtitle">
                {activePage === "Debug Workspace"
                  ? "Bring your errors. Understand the cause. Engineer the fix."
                  : "Your intelligent software debugging workspace."}
              </p>
            </div>
            <div className="date-label"><Clock3 size={15} /> {new Date().toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" })}</div>
          </div>

          <div className="metric-grid">
            <div className="metric-card"><div className="metric-top"><span>ANALYSES</span><Activity size={17} /></div><strong>—</strong><small>Awaiting first analysis</small></div>
            <div className="metric-card"><div className="metric-top"><span>ISSUES DETECTED</span><Bug size={17} /></div><strong>—</strong><small>Across your projects</small></div>
            <div className="metric-card"><div className="metric-top"><span>FIXES VERIFIED</span><CheckCircle2 size={17} /></div><strong>—</strong><small>Verified test results</small></div>
            <div className="metric-card"><div className="metric-top"><span>AI ENGINE</span><Zap size={17} /></div><strong className="engine-status">STANDBY</strong><small>Ready for connection</small></div>
          </div>

          <div className="workspace-heading">
            <div><h2>Debug workspace <span className="live-tag">CORE MODULE</span></h2><p>Submit a code snippet, console error, or stack trace.</p></div>
            <button className="text-button" onClick={() => setCode(sampleError)}><Plus size={15} /> Load sample error</button>
          </div>

          <div className="debug-layout">
            <section className="panel input-panel">
              <div className="panel-heading">
                <div className="panel-title"><FileCode2 size={18} /><strong>Input terminal</strong></div>
                <span className="panel-meta">PYTHON / LOGS</span>
              </div>
              <div className="language-toolbar">
  <label htmlFor="language-select">Programming language</label>
  <select
    id="language-select"
    value={selectedLanguage}
    onChange={e => setSelectedLanguage(e.target.value)}
  >
    <option value="auto">Auto Detect</option>
    <option value="python">Python</option>
    <option value="javascript">JavaScript</option>
    <option value="typescript">TypeScript</option>
    <option value="java">Java</option>
    <option value="c">C</option>
    <option value="cpp">C++</option>
    <option value="csharp">C#</option>
    <option value="php">PHP</option>
    <option value="go">Go</option>
    <option value="rust">Rust</option>
    <option value="ruby">Ruby</option>
    <option value="kotlin">Kotlin</option>
    <option value="swift">Swift</option>
    <option value="sql">SQL</option>
  </select>
</div>
              <div className="input-toolbar">
                <span className="file-tab"><FileCode2 size={14} /> error.log</span>
                <span className="line-count">{code.split("\n").length} lines</span>
              </div>
              <textarea
                className="code-input"
                value={code}
                onChange={e => setCode(e.target.value)}
                placeholder="Paste your code, stack trace, or console error here..."
                spellCheck={false}
              />
              <div className="input-footer">
                <span><ShieldCheck size={14} /> Input validation will be applied by the backend</span>
                <button className="upload-button" onClick={() => alert("File upload will be connected in the next integration step.")}><Upload size={15} /> Upload file</button>
              </div>
              <button className="analyze-button" onClick={handleAnalyze}><Sparkles size={17} /> Analyze with DEBUGNEX <ArrowRight size={17} /></button>
              <p className="consent-note">Analysis will be performed by the connected AI engine. No code is executed by this preview.</p>
            </section>

            <section className="panel intelligence-panel">
              <div className="panel-heading">
                <div className="panel-title"><Gauge size={18} /><strong>Intelligence report</strong></div>
                <span className="waiting-tag">
  {isAnalyzing
    ? "ANALYZING"
    : analysisError
    ? "ANALYSIS FAILED"
    : analysis
    ? "ANALYSIS COMPLETE"
    : "AWAITING INPUT"}
</span>
              </div>
              {isAnalyzing ? (
  <div className="empty-report">
    <div className="scan-art">
      <div className="scan-ring ring-one" />
      <div className="scan-ring ring-two" />
      <div className="scan-core"><Activity size={27} /></div>
    </div>
    <h3>Analyzing your error...</h3>
    <p>DEBUGNEX is examining the input and identifying the root cause.</p>
  </div>
) : analysisError ? (
  <div className="empty-report">
    <h3>Analysis could not be completed</h3>
    <p>{analysisError}</p>
    <button className="text-button" onClick={handleAnalyze}>
      Try again
    </button>
  </div>
) : analysis ? (
  <div className="analysis-result">
    <div className="report-download">
  <button
    className="text-button"
    onClick={async () => {
  if (!analysis?.id) {
    window.alert("Analysis ID is missing. Please analyze again.");
    return;
  }

  try {
    const response = await fetch(
      apiUrl(`/api/analyses/${analysis.id}/report`),
      {
        headers: authHeaders
      }
    );

    if (!response.ok) {
      throw new Error("PDF download failed.");
    }

    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = `DEBUGNEX-Report-${analysis.id}.pdf`;
    document.body.appendChild(link);
    link.click();
    link.remove();

    URL.revokeObjectURL(url);
  } catch (error) {
    window.alert(
      error instanceof Error ? error.message : "Unable to download report."
    );
  }
}}
  >
    <FileText size={16} />
    Download PDF Report
  </button>
</div>
    <div className="report-checklist">
      <div>
        <span>01</span>
        <strong>Root cause</strong>
      </div>
      <p>{analysis.root_cause}</p>

      <div>
        <span>02</span>
        <strong>Explanation</strong>
      </div>
      <p>{analysis.explanation}</p>

      <div>
        <span>03</span>
        <strong>Suggested fix</strong>
      </div>
      <p>{analysis.suggested_fix}</p>

            <div>
        <span>04</span>
        <strong>Diagnostic Location</strong>
      </div>

      <div className="diagnostic-location">
        <p>
          <strong>File:</strong>{" "}
          {analysis.file_path || "Not identified"}
        </p>
        <p>
          <strong>Error Line:</strong>{" "}
          {analysis.error_line ?? "Not identified"}
        </p>
        <p>
          <strong>Location Confidence:</strong>{" "}
          {analysis.location_confidence ?? 0}%
        </p>
      </div>
      {analysis.source_context && (
  <div className="diagnostic-source">
    <strong>Source context</strong>
    <pre className="code-block">
      {analysis.source_context}
    </pre>
  </div>
)}
      <div>
        <span>05</span>
        <strong>Analysis details</strong>
      </div>
      <p>
        Error: {analysis.error_type} <br />
        Language: {analysis.language} <br />
        Severity: {analysis.severity} <br />
        Confidence: {analysis.confidence ?? 0}% <br />
Rule-based confidence: {analysis.static_confidence ?? analysis.confidence ?? 0}%
      </p>

      
{analysis.corrected_code && (
  <>
    <div>
      <span>06</span>
      <strong>Corrected code</strong>
    </div>

    <div className="fix-code-block">
      <pre
  className="code-block"
  style={{
    whiteSpace: "pre-wrap",
    overflowWrap: "anywhere",
    tabSize: 4,
  }}
>
  {analysis.corrected_code}
</pre>

      <button
        className="text-button"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(
              analysis.corrected_code
            );
            setCopiedFix(true);
          } catch {
            window.alert("Could not copy code. Please copy it manually.");
          }
        }}
      >
        <Copy size={15} />
        {copiedFix ? "Copied!" : "Copy code"}
      </button>
    </div>

    <div>
      <span>07</span>
      <strong>Before / After comparison</strong>
    </div>

    <div className="diff-grid">
      <div className="diff-column diff-before">
        <span>BEFORE · ORIGINAL</span>
        <pre
  className="code-block"
  style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}
>{originalFixLine}</pre>
      </div>

      <div className="diff-column diff-after">
        <span>AFTER · PROPOSED FIX</span>
        <pre
  className="code-block"
  style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}
>{analysis.corrected_code}</pre>
      </div>
    </div>
  </>
)}


      {analysis.prevention_tips?.length > 0 && (
        <>
          <div>
  <span>08</span>
  <strong>Prevention tips</strong>
</div>
          <ul>
            {analysis.prevention_tips.map((tip: string, index: number) => (
              <li key={index}>{tip}</li>
            ))}
          </ul>
        </>
      )}
      
{/* Generated regression tests */}
<div>
  <span>09</span>
  <strong>Generated regression tests</strong>
</div>

{testGenerationError ? (
  <p>{testGenerationError}</p>
) : generatedTests ? (
  <>
    <div className="test-status">
      <CheckCircle2 size={14} />
      GENERATED · NOT EXECUTED
    </div>

    <ul className="test-case-list">
      {generatedTests.test_cases?.map(
        (test: any, index: number) => (
          <li className="test-case-card" key={index}>
            <strong>{test.name}</strong>
            <p>{test.purpose}</p>
            <p>
              <b>Input:</b> {test.input}
            </p>
            <p>
              <b>Expected:</b> {test.expected}
            </p>
          </li>
        )
      )}
    </ul>

    {generatedTests.test_code && (
      
<div className="test-code-panel">
  <div className="test-code-content">
    <pre>{generatedTests.test_code}</pre>
  </div>

  <div className="test-code-footer">
    <button
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(
            generatedTests.test_code
          );
          setCopiedTests(true);
        } catch {
          setCopiedTests(false);
        }
      }}
    >
      {copiedTests ? (
        <CheckCircle2 size={15} />
      ) : (
        <Copy size={15} />
      )}
      {copiedTests ? "Copied" : "Copy code"}
    </button>
  </div>
</div>

    )}
  </>
) : (
  <p>Generating regression tests...</p>
)}


{/* Fix verification results */}
<div>
  <span>10</span>
  <strong>Fix verification</strong>
</div>

{isVerifying ? (
  <div className="test-status">
    <Activity size={14} />
    RUNNING RESTRICTED CHECKS...
  </div>
) : verificationError ? (
  <p>{verificationError}</p>
) : verification ? (
  <>
    <div className="test-status">
      {verification.status === "passed" ? (
        <CheckCircle2 size={14} />
      ) : (
        <Bug size={14} />
      )}
      {verification.status === "passed"
        ? "RESTRICTED CHECKS PASSED"
        : "CHECKS FAILED"}
    </div>

    <p>
      Passed: {verification.passed} /{" "}
      {verification.passed + verification.failed}
      <br />
      Failed: {verification.failed}
    </p>

    <p>{verification.message}</p>

    <ul className="test-case-list">
      {verification.checks?.map(
        (check: any, index: number) => (
          <li className="test-case-card" key={index}>
            <strong>{check.name}</strong>
            <p>
              Status: {check.status.toUpperCase()}
            </p>
            {check.message && <p>{check.message}</p>}
          </li>
        )
      )}
    </ul>

    <p>
      <b>Verification scope:</b>{" "}
      Restricted rule-based checks. This does not
      verify the complete project.
    </p>
  </>
) : (
  <p>No verification result available.</p>
)}


    </div>
  </div>
) : (
  <div className="empty-report">
    <div className="scan-art">
      <div className="scan-ring ring-one" />
      <div className="scan-ring ring-two" />
      <div className="scan-core"><Bug size={27} /></div>
      <span className="scan-cross cross-a">+</span>
      <span className="scan-cross cross-b">+</span>
    </div>
    <h3>Your diagnosis starts here.</h3>
    <p>Submit an error to reveal its root cause, affected code, and a practical path to resolution.</p>
    <div className="report-checklist">
      <div><span>01</span> Root cause analysis <ChevronRight size={15} /></div>
      <div><span>02</span> AI-generated code fix <ChevronRight size={15} /></div>
      <div><span>03</span> Test generation & verification <ChevronRight size={15} /></div>
    </div>
  </div>
)}
            </section>
          </div>

          <div className="bottom-grid">
            <section className="panel quick-panel">
              <div className="panel-heading"><div className="panel-title"><Zap size={17} /><strong>Quick actions</strong></div></div>
              <div className="quick-actions">
                <button onClick={() => setActivePage("Project Analyzer")}><FolderOpen size={18} /><span><strong>Analyze project</strong><small>Inspect a project ZIP</small></span><ArrowRight size={16} /></button>
                <button onClick={() => setActivePage("AI Assistant")}><MessageSquare size={18} /><span><strong>Ask Copilot</strong><small>Debug with context</small></span><ArrowRight size={16} /></button>
                <button onClick={() => setActivePage("History")}><History size={18} /><span><strong>Past analyses</strong><small>Review your history</small></span><ArrowRight size={16} /></button>
              </div>
            </section>
            <section className="panel activity-panel">
              <div className="panel-heading"><div className="panel-title"><Clock3 size={17} /><strong>Recent activity</strong></div><button className="text-button" onClick={() => setActivePage("History")}>View all <ArrowRight size={14} /></button></div>
              <div className="activity-empty"><Search size={19} /><span>Your analysis history will appear here.</span></div>
            </section>
          </div>

          <footer className="footer"><span>DEBUGNEX <b>·</b> ENGINEERED FOR CLARITY</span><span>AI-POWERED DEBUGGING PLATFORM <b>·</b> V 1.0</span></footer>
            </>
)}
        </div>
      </main>

      {activePage !== "AI Assistant" && (
  <DashboardRobot
    status={robotStatus}
    onClick={() => setActivePage("AI Assistant")}
  />
)}
    </div>
  );
}

export default App;
