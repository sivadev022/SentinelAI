
import { useEffect, useState } from "react";
import {
  ShieldCheck, LayoutDashboard, ScanSearch, Link2,
  Image, Mic, Video, Activity, History,
  Search, ShieldAlert, ArrowUpRight,
  FileText, AlertTriangle, CheckCircle2,
  Clock3, ChevronRight, Menu, X, Zap, LockKeyhole, LogOut
} from "lucide-react";
import LoginPage from "./LoginPage";
import RegistrationPage from "./RegistrationPage";
import "./App.css";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8081/api").replace(/\/$/, "");
const HISTORY_STORAGE_KEY = "sentinelai-analysis-history-v1";
const MAX_UPLOAD_BYTES = {
  image: 8 * 1024 * 1024,
  audio: 20 * 1024 * 1024,
  video: 100 * 1024 * 1024,
};

const uploadRules = {
  image: {
    extensions: [".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"],
    types: ["image/jpeg", "image/png", "image/webp", "image/bmp", "image/tiff"],
    label: "JPG, PNG, WEBP, BMP, or TIFF",
  },
  audio: {
    extensions: [".wav", ".mp3", ".m4a", ".mp4", ".webm", ".ogg", ".flac"],
    types: ["audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp3", "audio/mp4", "audio/x-m4a", "audio/m4a", "audio/webm", "audio/ogg", "audio/flac", "audio/x-flac"],
    label: "WAV, MP3, M4A, WEBM, OGG, or FLAC",
  },
  video: {
    extensions: [".mp4", ".mov", ".mkv", ".webm", ".avi"],
    types: ["video/mp4", "video/quicktime", "video/x-matroska", "video/webm", "video/x-msvideo", "video/avi"],
    label: "MP4, MOV, MKV, WEBM, or AVI",
  },
};

const menu = [
  { name: "Overview", icon: LayoutDashboard },
  { name: "Text Analysis", icon: ScanSearch },
  { name: "URL Scanner", icon: Link2 },
  { name: "Multimodal Analysis", icon: ShieldAlert },
  { name: "Image Analysis", icon: Image },
  { name: "Audio Analysis", icon: Mic },
  { name: "Video Analysis", icon: Video },
  { name: "Deepfake Detection", icon: ShieldAlert },
  { name: "Behavior Analysis", icon: Activity },
  { name: "Analysis History", icon: History },
];

function loadHistory() {
  try {
    const stored = window.localStorage.getItem(HISTORY_STORAGE_KEY);
    const parsed = stored ? JSON.parse(stored) : [];
    return Array.isArray(parsed) ? parsed.slice(0, 100) : [];
  } catch {
    return [];
  }
}

function selectedFileError(kind, file) {
  if (!file) return "";
  const rule = uploadRules[kind];
  const filename = file.name.toLowerCase();
  const hasAllowedExtension = rule.extensions.some(extension => filename.endsWith(extension));
  const hasAllowedType = !file.type || rule.types.includes(file.type);
  if (!hasAllowedExtension || !hasAllowedType) {
    return `Unsupported ${kind} format. Choose ${rule.label}.`;
  }
  if (!file.size) return `The selected ${kind} file is empty.`;
  if (file.size > MAX_UPLOAD_BYTES[kind]) {
    return `${kind.charAt(0).toUpperCase() + kind.slice(1)} is too large. Maximum supported size is ${MAX_UPLOAD_BYTES[kind] / (1024 * 1024)} MB.`;
  }
  return "";
}

function apiErrorMessage(data) {
  if (typeof data?.detail === "string") return data.detail;
  if (typeof data?.detail?.message === "string") return data.detail.message;
  if (typeof data?.message === "string") return data.message;
  if (Array.isArray(data?.detail)) {
    return data.detail.map(item => item?.msg).filter(Boolean).join(" ") || "The submitted input is invalid.";
  }
  return "The AI service could not analyze this input.";
}

function boundedScore(value) {
  const score = Number(value);
  return Number.isFinite(score) ? Math.min(100, Math.max(0, score)) : 0;
}

function profileInitials(fullName, email) {
  const nameParts = String(fullName || "").trim().split(/\s+/).filter(Boolean);
  if (nameParts.length) {
    return nameParts.slice(0, 2).map(part => part[0]).join("").toUpperCase();
  }

  return String(email || "SA").slice(0, 2).toUpperCase();
}

function App() {
  const [authView, setAuthView] = useState("login");
  const [authenticatedUser, setAuthenticatedUser] = useState(null);
  const [registeredEmail, setRegisteredEmail] = useState("");
  const [loginNotice, setLoginNotice] = useState("");
  const [active, setActive] = useState("Overview");
  const [profileMenu, setProfileMenu] = useState(null);
  const [mobileMenu, setMobileMenu] = useState(false);
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [imageFile, setImageFile] = useState(null);
  const [audioFile, setAudioFile] = useState(null);
  const [videoFile, setVideoFile] = useState(null);
  const [deepfakeImageFile, setDeepfakeImageFile] = useState(null);
  const [deepfakeVideoFile, setDeepfakeVideoFile] = useState(null);
  const [deepfakeMediaType, setDeepfakeMediaType] = useState("image");
  const [behaviorSignals, setBehaviorSignals] = useState({
    failed_login_attempts: "",
    transactions_last_hour: "",
    transaction_amount: "",
    average_transaction_amount: "",
    new_device: false,
    new_location: false,
    impossible_travel: false,
    password_reset_recent: false,
    account_age_days: "",
  });
  const [imagePreview, setImagePreview] = useState("");
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState(loadHistory);
  const [historySource, setHistorySource] = useState("browser");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    try {
      window.localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(history.slice(0, 100)));
    } catch {
      // Storage can be unavailable or full; analysis itself should still work.
    }
  }, [history]);

  useEffect(() => () => {
    if (imagePreview.startsWith("blob:")) URL.revokeObjectURL(imagePreview);
  }, [imagePreview]);

  useEffect(() => {
    if (!authenticatedUser || active !== "Analysis History") return undefined;

    let cancelled = false;
    const loadPersistentHistory = async () => {
      try {
        const response = await fetch(`${API_BASE}/history`);
        if (!response.ok) return;
        const records = await response.json();
        if (!Array.isArray(records) || cancelled) return;
        setHistory(records.map(record => ({
          type: String(record.outcome || "Unknown").replaceAll("_", " "),
          source: `${String(record.module || "analysis").replaceAll("_", " ")} · PostgreSQL summary`,
          risk: String(record.riskLevel || "MEDIUM").toLowerCase().replace(/^./, value => value.toUpperCase()),
          score: boundedScore(record.riskScore),
          time: record.createdAt
            ? new Date(record.createdAt).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })
            : "Time unavailable",
        })));
        setHistorySource("PostgreSQL");
      } catch {
        // The default local setup intentionally has no database history route.
      }
    };

    loadPersistentHistory();
    return () => {
      cancelled = true;
    };
  }, [active, authenticatedUser]);

  const addHistory = (entry) => {
    setHistorySource("browser");
    setHistory(previous => [entry, ...previous].slice(0, 100));
  };

  const chooseFile = (kind, selected) => {
    const error = selectedFileError(kind, selected);
    if (error) {
      if (kind === "image") {
        setImageFile(null);
        setImagePreview("");
      } else if (kind === "audio") {
        setAudioFile(null);
      } else {
        setVideoFile(null);
      }
      setResult({ error });
      return;
    }
    if (kind === "image") {
      setImageFile(selected);
      setImagePreview(selected ? URL.createObjectURL(selected) : "");
    } else if (kind === "audio") {
      setAudioFile(selected);
    } else {
      setVideoFile(selected);
    }
    setResult(null);
  };

  const startAnalysis = async (type) => {
    const isText = type === "Text Analysis";
    const isMultimodal = type === "Multimodal Analysis";
    const isImage = type === "Image Analysis";
    const isAudio = type === "Audio Analysis";
    const isVideo = type === "Video Analysis";
    const isDeepfake = type === "Deepfake Detection";
    const isBehavior = type === "Behavior Analysis";

    const cleanText = text.trim();
    const cleanUrl = url.trim();

    if (loading) return;

    if (isImage && !imageFile) {
      setResult({ error: "Choose an image file before starting analysis." });
      return;
    }
    if (isAudio && !audioFile) {
      setResult({ error: "Choose an audio file before starting analysis." });
      return;
    }
    if (isVideo && !videoFile) {
      setResult({ error: "Choose a video file before starting analysis." });
      return;
    }
    if (isDeepfake && !(deepfakeMediaType === "image" ? deepfakeImageFile : deepfakeVideoFile)) {
      setResult({ error: `Choose a ${deepfakeMediaType} file before starting deepfake analysis.` });
      return;
    }
    if (isDeepfake) {
      const selected = deepfakeMediaType === "image" ? deepfakeImageFile : deepfakeVideoFile;
      const validation = selectedFileError(deepfakeMediaType, selected);
      if (validation) { setResult({ error: validation }); return; }
    }

    if (isMultimodal && !cleanText && !cleanUrl) {
      setResult({ error: "Enter a message, a URL, or both before starting analysis." });
      return;
    }

    if (!isMultimodal && !isImage && !isAudio && !isVideo && !isDeepfake && !isBehavior && !(isText ? cleanText : cleanUrl)) {
      setResult({
        error: isText
          ? "Enter a message before starting text analysis."
          : "Enter a website URL before starting URL analysis.",
      });
      return;
    }

    const behaviorBody = {};
    for (const key of ["failed_login_attempts", "transactions_last_hour", "transaction_amount",
      "average_transaction_amount", "account_age_days"]) {
      const value = behaviorSignals[key];
      if (value !== "") {
        const numericValue = Number(value);
        if (!Number.isFinite(numericValue) || numericValue < 0) {
          setResult({ error: "Enter valid non-negative values for behavioral signals." });
          return;
        }
        behaviorBody[key] = numericValue;
      }
    }
    ["new_device", "new_location", "impossible_travel", "password_reset_recent"].forEach((key) => {
      if (behaviorSignals[key]) behaviorBody[key] = true;
    });
    if (isBehavior && Object.keys(behaviorBody).length === 0) {
      setResult({ error: "Enter at least one behavioral signal before starting analysis." });
      return;
    }

    setLoading(true);
    setResult(null);

    try {
      const endpoint = isDeepfake
        ? `${API_BASE}/analyze/deepfake/${deepfakeMediaType}`
        : isImage
        ? `${API_BASE}/analyze/image`
        : isAudio
          ? `${API_BASE}/analyze/audio`
          : isVideo
            ? `${API_BASE}/analyze/video`
          : isBehavior
          ? `${API_BASE}/analyze/behavior`
          : isMultimodal
          ? `${API_BASE}/analyze/multimodal`
          : isText
            ? `${API_BASE}/analyze/text`
            : `${API_BASE}/analyze/url`;

      let response;
      if (isImage || isAudio || isVideo || isDeepfake) {
        const formData = new FormData();
        const upload = isDeepfake
          ? (deepfakeMediaType === "image" ? deepfakeImageFile : deepfakeVideoFile)
          : isImage ? imageFile : isAudio ? audioFile : videoFile;
        formData.append("file", upload);
        response = await fetch(endpoint, { method: "POST", body: formData });
      } else {
        const body = isBehavior
          ? behaviorBody
          : isMultimodal
          ? { text: cleanText || null, url: cleanUrl || null }
          : isText ? { text: cleanText } : { url: cleanUrl };
        response = await fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
      }

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        setResult({ error: apiErrorMessage(data) });
        return;
      }

      if (isDeepfake) {
        const normalized = {
          deepfake: true,
          mediaType: deepfakeMediaType,
          filename: data.filename || (deepfakeMediaType === "image" ? deepfakeImageFile?.name : deepfakeVideoFile?.name),
          assessment: data.assessment || "INCONCLUSIVE",
          predictedLabel: data.predicted_label || "",
          confidence: boundedScore(data.confidence),
          fakeScore: boundedScore(deepfakeMediaType === "image" ? data.fake_score : data.average_fake_score),
          realScore: boundedScore(data.real_score),
          framesAnalysed: Number(data.frames_analysed || 0),
          suspiciousFrames: Number(data.suspicious_frames || 0),
          inconclusiveFrames: Number(data.inconclusive_frames || 0),
          frameResults: Array.isArray(data.frame_results) ? data.frame_results : [],
          model: data.model || "Experimental face image classifier",
          notice: data.notice || "This experimental model does not establish authenticity or detect every type of deepfake.",
        };
        setResult(normalized);
        addHistory({
          type: "Deepfake detection",
          source: `${deepfakeMediaType === "image" ? "Image" : "Video"} deepfake analysis`,
          risk: normalized.assessment === "POTENTIALLY_AI_GENERATED" ? "High" : normalized.assessment === "LIKELY_AUTHENTIC" ? "Low" : "Medium",
          score: normalized.fakeScore,
          time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        });
      } else if (isBehavior) {
        const normalized = {
          behavior: true,
          score: boundedScore(data.risk_score),
          risk: String(data.risk_level || "LOW").toLowerCase().replace(/^./, c => c.toUpperCase()),
          category: data.classification || "BEHAVIOR ASSESSMENT",
          reasons: Array.isArray(data.indicators) ? data.indicators : [],
          signalsReceived: Array.isArray(data.signals_received) ? data.signals_received : [],
          recommendation: data.recommendation || "",
          notice: data.notice || "",
        };
        setResult(normalized);
        addHistory({
          type: normalized.category,
          source: "Behavioral risk assessment",
          risk: normalized.risk,
          score: normalized.score,
          time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        });
      } else if (isImage) {
        const normalized = {
          image: true,
          score: boundedScore(data.risk_score),
          risk: String(data.risk_level || "LOW").toLowerCase().replace(/^./, c => c.toUpperCase()),
          category: data.classification || "IMAGE ASSESSMENT",
          filename: data.filename || imageFile.name,
          extractedText: data.extracted_text || "",
          reasons: Array.isArray(data.indicators) ? data.indicators : [],
          model: data.model || "AI text classifier",
          probability: data.spam_probability ?? null,
          ocrEngine: data.ocr_engine || "OCR",
          notice: data.notice || "",
        };
        setResult(normalized);
        addHistory({
          type: normalized.category,
          source: "Image OCR analysis",
          risk: normalized.risk,
          score: normalized.score,
          time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        });
      } else if (isVideo) {
        const normalized = {
          video: true,
          score: boundedScore(data.risk_score),
          risk: String(data.risk_level || "LOW").toLowerCase().replace(/^./, c => c.toUpperCase()),
          category: data.classification || "VIDEO ASSESSMENT",
          filename: data.filename || videoFile.name,
          transcript: data.transcript || "",
          extractedText: data.extracted_text || "",
          sampledFrameCount: Number(data.sampled_frame_count ?? 0),
          coverage: Array.isArray(data.analysis_coverage) ? data.analysis_coverage : [],
          unavailable: Array.isArray(data.unavailable_modalities)
            ? data.unavailable_modalities
            : [],
          modalityScores: data.modality_risk_scores || {},
          reasons: Array.isArray(data.indicators) ? data.indicators : [],
          model: data.model || "AI text classifier",
          speechModel: data.speech_model || "",
          recommendation: data.recommendation || "",
          notice: data.notice || "",
        };
        setResult(normalized);
        addHistory({
          type: normalized.category,
          source: "Video audio and visual-text analysis",
          risk: normalized.risk,
          score: normalized.score,
          time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        });
      } else if (isAudio) {
        const normalized = {
          audio: true,
          score: boundedScore(data.risk_score),
          risk: String(data.risk_level || "LOW").toLowerCase().replace(/^./, c => c.toUpperCase()),
          category: data.classification || "AUDIO ASSESSMENT",
          filename: data.filename || audioFile.name,
          transcript: data.transcript || "",
          reasons: Array.isArray(data.indicators) ? data.indicators : [],
          model: data.model || "AI text classifier",
          speechModel: data.speech_model || "Speech recognition",
          modelClassification: data.model_classification || "",
          modelRiskScore: data.model_risk_score,
          ruleRiskScore: data.audio_rule_risk_score,
          recommendation: data.recommendation || "",
          notice: data.notice || "",
        };
        setResult(normalized);
        addHistory({
          type: normalized.category,
          source: "Audio transcription and analysis",
          risk: normalized.risk,
          score: normalized.score,
          time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        });
      } else if (isMultimodal) {
        const score = boundedScore(data.combined_risk_score);
        const level = String(data.combined_risk_level || "LOW");

        const normalized = {
          multimodal: true,
          score,
          risk: level.charAt(0).toUpperCase() + level.slice(1).toLowerCase(),
          recommendation: data.recommendation || "",
          analyses: data.analyses || {},
          reasons: Array.isArray(data.indicators) ? data.indicators : [],
          unavailable: Array.isArray(data.unavailable_modalities)
            ? data.unavailable_modalities
            : [],
          coverage: Array.isArray(data.analysis_coverage)
            ? data.analysis_coverage
            : [],
          notice: data.notice || "",
        };

        setResult(normalized);

        addHistory({
          type: "Multimodal assessment",
          source: "Text + URL analysis",
          risk: normalized.risk,
          score: normalized.score,
          time: new Date().toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          }),
        });

      } else {
        const risk = String(data.risk_level || "LOW").toLowerCase();

        const normalized = {
          score: boundedScore(data.risk_score),
          risk: risk.charAt(0).toUpperCase() + risk.slice(1),
          reasons: Array.isArray(data.indicators) ? data.indicators : [],
          category: data.classification || (isText ? "TEXT ASSESSMENT" : "URL ASSESSMENT"),
          model: data.model || "AI model",
          notice: data.notice || "",
          probability: data.spam_probability ?? data.phishing_probability ?? data.suspicious_probability ?? null,
          input: isText ? cleanText : cleanUrl,
          type,
        };

        setResult(normalized);

        addHistory({
            type: normalized.category,
            source: isText ? "AI text analysis" : "AI URL analysis",
            risk: normalized.risk,
            score: normalized.score,
            time: new Date().toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
            }),
        });
      }

    } catch (error) {
      setResult({
        error: error instanceof TypeError
          ? `Could not reach the SentinelAI backend. Check that Spring Boot is running at ${API_BASE}.`
          : "The analysis request could not be completed. Please try again.",
      });
    } finally {
      setLoading(false);
    }
  };

  const isAnalysisPage = [
    "Text Analysis",
    "URL Scanner",
    "Multimodal Analysis",
    "Image Analysis",
    "Audio Analysis",
    "Video Analysis",
    "Deepfake Detection",
    "Behavior Analysis",
  ].includes(active);

  const isImagePage = active === "Image Analysis";
  const isAudioPage = active === "Audio Analysis";
  const isVideoPage = active === "Video Analysis";
  const isDeepfakePage = active === "Deepfake Detection";
  const isBehaviorPage = active === "Behavior Analysis";
  const isMultimodalPage = active === "Multimodal Analysis";

  const riskClass = (risk) => {
    const value = String(risk || "low").toLowerCase();
    return value === "critical" ? "high" : value;
  };

  const showLogin = ({ email = "", message = "" } = {}) => {
    setRegisteredEmail(email);
    setLoginNotice(message);
    setAuthView("login");
  };

  const handleLoggedIn = (account) => {
    setAuthenticatedUser(account);
    setLoginNotice("");
    setAuthView("workspace");
  };

  const handleRegistered = (account) => {
    showLogin({
      email: typeof account?.email === "string" ? account.email : "",
      message: "Account created. Sign in with your new credentials to open the workspace.",
    });
  };

  const handleLogout = () => {
    // The backend is stateless and does not issue a token or session cookie.
    // Clearing the verified profile removes access to the workspace in this browser runtime.
    setAuthenticatedUser(null);
    setProfileMenu(null);
    setMobileMenu(false);
    setResult(null);
    setActive("Overview");
    showLogin();
  };

  if (!authenticatedUser) {
    if (authView === "register") {
      return (
        <RegistrationPage
          onLogin={() => showLogin()}
          onRegistered={handleRegistered}
        />
      );
    }

    return (
      <LoginPage
        initialEmail={registeredEmail}
        successMessage={loginNotice}
        onRegister={() => {
          setLoginNotice("");
          setAuthView("register");
        }}
        onLoggedIn={handleLoggedIn}
      />
    );
  }

  const userName = authenticatedUser.fullName || authenticatedUser.email;
  const userEmail = authenticatedUser.email;
  const userInitials = profileInitials(userName, userEmail);

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileMenu ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-icon"><ShieldCheck size={25} /></div>
          <div>
            <strong>Sentinel<span>AI</span></strong>
            <small>INTELLIGENCE PLATFORM</small>
          </div>
          <button className="mobile-close" onClick={() => setMobileMenu(false)}>
            <X />
          </button>
        </div>

        <div className="workspace-label">WORKSPACE</div>

        <nav>
          {menu.map(item => {
            const Icon = item.icon;

            return (
              <button
                key={item.name}
                className={`nav-item ${active === item.name ? "active" : ""}`}
                onClick={() => {
                  setActive(item.name);
                  setResult(null);
                  setMobileMenu(false);
                  setProfileMenu(null);
                }}
              >
                <Icon size={18} />
                <span>{item.name}</span>
                {item.name === "Overview" && <span className="nav-dot" />}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-bottom">
          <div className="protection-card">
            <div className="protection-icon"><LockKeyhole size={18} /></div>
            <strong>Analysis workspace</strong>
            <p>Use the available modules to inspect suspicious content.</p>
          </div>

          <div className="profile-wrap">
            <button
              type="button"
              className="profile profile-button"
              aria-expanded={profileMenu === "sidebar"}
              aria-haspopup="true"
              onClick={() => setProfileMenu(menuOpen => menuOpen === "sidebar" ? null : "sidebar")}
            >
              <span className="avatar">{userInitials}</span>
              <span className="profile-copy">
                <strong>{userName}</strong>
                <small>{userEmail}</small>
              </span>
              <ChevronRight className={profileMenu === "sidebar" ? "profile-chevron open" : "profile-chevron"} size={16} />
            </button>
            {profileMenu === "sidebar" && (
              <div className="profile-menu sidebar-profile-menu" role="menu">
                <div className="profile-menu-heading">Workspace profile</div>
                <div className="profile-menu-user">
                  <span className="avatar">{userInitials}</span>
                  <div><strong>{userName}</strong><small>{userEmail}</small></div>
                </div>
                <div className="profile-menu-detail"><span>Account type</span><strong>Verified account</strong></div>
                <div className="profile-menu-detail"><span>Workspace</span><strong>SentinelAI Fraud Intelligence</strong></div>
                <button type="button" className="profile-menu-close" role="menuitem" onClick={() => setProfileMenu(null)}>Close menu</button>
                <button type="button" className="profile-menu-logout" role="menuitem" onClick={handleLogout}>
                  <LogOut size={14} /> Logout
                </button>
              </div>
            )}
          </div>
        </div>
      </aside>

      {mobileMenu && (
        <div className="overlay" onClick={() => setMobileMenu(false)} />
      )}

      <main className="main-area">
        <header className="topbar">
          <button className="mobile-menu" onClick={() => setMobileMenu(true)}>
            <Menu />
          </button>

          <div className="breadcrumb">
            Workspace <span>/</span> <strong>{active}</strong>
          </div>

          <div className="top-actions">
            <div className="top-profile-wrap">
              <button
                type="button"
                className="top-avatar top-avatar-button"
                aria-label="Open workspace profile"
                aria-expanded={profileMenu === "top"}
                aria-haspopup="true"
                onClick={() => setProfileMenu(menuOpen => menuOpen === "top" ? null : "top")}
              >{userInitials}</button>
              {profileMenu === "top" && (
                <div className="profile-menu top-profile-menu" role="menu">
                  <div className="profile-menu-heading">Workspace profile</div>
                  <div className="profile-menu-user">
                    <span className="avatar">{userInitials}</span>
                    <div><strong>{userName}</strong><small>{userEmail}</small></div>
                  </div>
                  <div className="profile-menu-detail"><span>Account type</span><strong>Verified account</strong></div>
                  <div className="profile-menu-detail"><span>Workspace</span><strong>SentinelAI Fraud Intelligence</strong></div>
                  <button type="button" className="profile-menu-close" role="menuitem" onClick={() => setProfileMenu(null)}>Close menu</button>
                  <button type="button" className="profile-menu-logout" role="menuitem" onClick={handleLogout}>
                    <LogOut size={14} /> Logout
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <div className="page-content">

          {/* OVERVIEW */}
          {active === "Overview" ? (
            <>
              <div className="welcome-row">
                <div>
                  <div className="eyebrow">
                    <Zap size={13} /> FRAUD INTELLIGENCE CENTER
                  </div>
                  <h1>Security <span>Overview</span></h1>
                  <p className="subtitle">
                    Monitor suspicious activity and assess digital fraud risks.
                  </p>
                </div>
                <div className="date-chip">
                  <Clock3 size={15} /> Local workspace
                </div>
              </div>

              <section className="hero-banner">
                <div className="hero-content">
                  <div className="hero-label">
                    <ShieldCheck size={15} /> FRAUD DETECTION WORKSPACE
                  </div>
                  <h2>Detect suspicious activity<br />with confidence.</h2>
                  <p>
                    Analyze messages, URLs and digital media to identify
                    potential fraud and assess risk.
                  </p>
                  <button
                    className="hero-button"
                    onClick={() => setActive("Multimodal Analysis")}
                  >
                    Start an analysis <ArrowUpRight size={16} />
                  </button>
                </div>
              </section>

              <div className="section-heading">
                <div>
                  <h3>Analysis summary</h3>
                  <p>Based on records saved in this workspace</p>
                </div>
              </div>

              <section className="stats-grid">
                <div className="stat-card">
                  <div className="stat-top">
                    <span>Total analyses</span>
                    <div className="stat-icon blue"><ScanSearch /></div>
                  </div>
                  <strong>{history.length}</strong>
                  <div className="stat-foot neutral">Saved records</div>
                </div>

                <div className="stat-card">
                  <div className="stat-top">
                    <span>High-risk cases</span>
                    <div className="stat-icon red"><ShieldAlert /></div>
                  </div>
                  <strong>{history.filter(item => String(item.risk).toLowerCase() === "high" || String(item.risk).toLowerCase() === "critical").length}</strong>
                  <div className="stat-foot negative">High or critical risk</div>
                </div>

                <div className="stat-card">
                  <div className="stat-top">
                    <span>Medium-risk cases</span>
                    <div className="stat-icon amber"><Activity /></div>
                  </div>
                  <strong>{history.filter(item => String(item.risk).toLowerCase() === "medium").length}</strong>
                  <div className="stat-foot neutral">Medium risk</div>
                </div>

                <div className="stat-card">
                  <div className="stat-top">
                    <span>Low-risk cases</span>
                    <div className="stat-icon green"><CheckCircle2 /></div>
                  </div>
                  <strong>{history.filter(item => String(item.risk).toLowerCase() === "low").length}</strong>
                  <div className="stat-foot positive">Low risk</div>
                </div>
              </section>

              <div className="content-grid">
                <section className="panel quick-panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Quick analysis</h3>
                      <p>Choose the type of evidence to inspect.</p>
                    </div>
                    <Zap size={19} />
                  </div>

                  <div className="quick-grid">
                    {[
                      ["Text Analysis", FileText, "SMS, emails and messages", "blue"],
                      ["URL Scanner", Link2, "Check suspicious links", "purple"],
                      ["Multimodal Analysis", ShieldAlert, "Analyze text and URLs together", "cyan"],
                      ["Image Analysis", Image, "Inspect image evidence", "green"],
                      ["Audio Analysis", Mic, "Analyze audio recordings", "amber"],
                      ["Video Analysis", Video, "Inspect video evidence", "pink"],
                      ["Deepfake Detection", ShieldAlert, "Check AI-generated face media", "purple"],
                      ["Behavior Analysis", Activity, "Review activity patterns", "cyan"],
                    ].map(([name, Icon, desc, color]) => (
                      <button
                        className="quick-item"
                        key={name}
                        onClick={() => {
                          setActive(name);
                          setResult(null);
                        }}
                      >
                        <div className={`quick-icon ${color}`}>
                          <Icon size={20} />
                        </div>
                        <div>
                          <strong>{name}</strong>
                          <small>{desc}</small>
                        </div>
                        <ChevronRight size={16} />
                      </button>
                    ))}
                  </div>
                </section>

                <section className="panel activity-panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Recent activity</h3>
                      <p>Latest analysis records</p>
                    </div>
                    <button
                      className="text-link"
                      onClick={() => setActive("Analysis History")}
                    >
                      View all <ArrowUpRight size={14} />
                    </button>
                  </div>

                  <div className="activity-list">
                    {history.length === 0 ? (
                      <div className="empty-history">No analyses have been saved yet.</div>
                    ) : history.slice(0, 4).map((item, i) => (
                      <div className="activity-row" key={i}>
                        <div className={`activity-symbol ${riskClass(item.risk)}`}>
                          <ShieldAlert size={17} />
                        </div>
                        <div className="activity-info">
                          <strong>{item.type}</strong>
                          <small>{item.source} · {item.time}</small>
                        </div>
                        <span className={`risk-pill ${riskClass(item.risk)}`}>
                          {item.risk}
                        </span>
                      </div>
                    ))}
                  </div>
                </section>
              </div>
            </>

          ) : isAnalysisPage ? (

            /* ANALYSIS MODULES */
            <>
              <div className="welcome-row">
                <div>
                  <div className="eyebrow">
                    <ScanSearch size={13} /> THREAT ANALYSIS
                  </div>
                  <h1>
                    {isImagePage
                      ? <>Image <span>Analysis</span></>
                      : isAudioPage
                        ? <>Audio <span>Analysis</span></>
                      : isVideoPage
                        ? <>Video <span>Analysis</span></>
                      : isDeepfakePage
                        ? <>Deepfake <span>Detection</span></>
                      : isBehaviorPage
                        ? <>Behavior <span>Analysis</span></>
                      : isMultimodalPage
                        ? <>Multimodal <span>Risk Assessment</span></>
                        : active === "Text Analysis"
                        ? <>Text <span>Analysis</span></>
                        : <>URL <span>Analysis</span></>
                    }
                  </h1>
                  <p className="subtitle">
                    {isImagePage
                      ? "Upload a screenshot and inspect its extracted text for suspicious messages."
                      : isAudioPage
                        ? "Upload an audio recording to transcribe speech and assess scam indicators."
                      : isVideoPage
                        ? "Upload a video to inspect sampled frames and, when present, transcribed audio for fraud indicators."
                      : isDeepfakePage
                        ? "Screen an image or video using an experimental AI-generated face image classifier."
                      : isBehaviorPage
                        ? "Evaluate login, transaction, device and account activity for suspicious behavioral patterns."
                      : isMultimodalPage
                        ? "Analyze a suspicious message and website together using both AI models."
                        : "Inspect digital evidence for suspicious indicators."
                    }
                  </p>
                </div>

                <div className="date-chip">
                  <ShieldCheck size={15} /> Analysis workspace
                </div>
              </div>

              <div className="analysis-layout">
                <section className="panel input-panel">
                  <div className="panel-heading">
                    <div>
                      <h3>
                        {isImagePage
                          ? "Screenshot inspection"
                          : isAudioPage
                            ? "Audio recording inspection"
                          : isVideoPage
                            ? "Video evidence inspection"
                          : isDeepfakePage
                            ? "Deepfake screening"
                          : isBehaviorPage
                            ? "Account behavior inspection"
                          : isMultimodalPage
                            ? "Combined evidence inspection"
                          : active === "Text Analysis"
                            ? "Message inspection"
                            : "Website inspection"
                        }
                      </h3>
                      <p>
                        {isImagePage
                          ? "Choose a JPG, PNG, WEBP, BMP or TIFF image."
                          : isAudioPage
                            ? "Choose an MP3, WAV, M4A, WEBM, OGG or FLAC recording."
                          : isVideoPage
                            ? "Choose an MP4, MOV, MKV, WEBM or AVI video (maximum 100 MB and 3 minutes)."
                          : isDeepfakePage
                            ? "Choose an image or video. Video analysis samples selected frames."
                          : isBehaviorPage
                            ? "Enter the available account and transaction signals. Leave unknown values blank."
                          : isMultimodalPage
                            ? "Provide a message, a URL, or both for a unified assessment."
                          : active === "Text Analysis"
                            ? "Paste the suspicious SMS, email or message below."
                            : "Enter the full website address or domain."
                        }
                      </p>
                    </div>
                    <ScanSearch />
                  </div>

                  {isDeepfakePage && (
                    <>
                      <label className="field-label">MEDIA TYPE</label>
                      <div style={{ display: "flex", gap: 10, marginBottom: 16 }}>
                        <button type="button" className={deepfakeMediaType === "image" ? "primary-button" : "secondary-button"} onClick={() => { setDeepfakeMediaType("image"); setResult(null); }}>Image</button>
                        <button type="button" className={deepfakeMediaType === "video" ? "primary-button" : "secondary-button"} onClick={() => { setDeepfakeMediaType("video"); setResult(null); }}>Video</button>
                      </div>
                      <label className="field-label">UPLOAD {deepfakeMediaType.toUpperCase()} FOR DEEPFAKE SCREENING</label>
                      <input
                        type="file"
                        accept={deepfakeMediaType === "image" ? "image/png,image/jpeg,image/webp,image/bmp,image/tiff" : "video/mp4,video/quicktime,video/x-matroska,video/webm,video/x-msvideo,.mp4,.mov,.mkv,.webm,.avi"}
                        onChange={e => {
                          const selected = e.target.files?.[0] || null;
                          const validation = selectedFileError(deepfakeMediaType, selected);
                          if (validation) { setResult({ error: validation }); return; }
                          if (deepfakeMediaType === "image") setDeepfakeImageFile(selected);
                          else setDeepfakeVideoFile(selected);
                          setResult(null);
                        }}
                      />
                      <div className="input-meta">
                        <span>{(deepfakeMediaType === "image" ? deepfakeImageFile : deepfakeVideoFile)?.name || `No ${deepfakeMediaType} selected`}</span>
                        <span>{deepfakeMediaType === "image" ? "JPG · PNG · WEBP · BMP · TIFF · 8 MB max" : "MP4 · MOV · MKV · WEBM · AVI · 100 MB max · 3 min max"}</span>
                      </div>
                      <p className="result-explanation">This is an experimental screening tool, not proof that media is genuine or manipulated. Video results are based on sampled frames.</p>
                    </>
                  )}

                  {isBehaviorPage && (
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: 14 }}>
                      {[
                        ["failed_login_attempts", "Failed login attempts", 100],
                        ["transactions_last_hour", "Transactions in last hour", 1000],
                        ["transaction_amount", "Current transaction amount", undefined],
                        ["average_transaction_amount", "Average transaction amount", undefined],
                        ["account_age_days", "Account age (days)", 36500],
                      ].map(([key, label, max]) => (
                        <label className="field-label" key={key}>
                          {label}
                          <input
                            type="number"
                            min="0"
                            max={max}
                            value={behaviorSignals[key]}
                            onChange={e => {
                              setBehaviorSignals(prev => ({ ...prev, [key]: e.target.value }));
                              setResult(null);
                            }}
                            placeholder="Leave blank if unknown"
                            style={{ display: "block", width: "100%", marginTop: 8 }}
                          />
                        </label>
                      ))}
                      {[
                        ["new_device", "New device"],
                        ["new_location", "New location"],
                        ["impossible_travel", "Impossible travel detected"],
                        ["password_reset_recent", "Recent password reset"],
                      ].map(([key, label]) => (
                        <label key={key} style={{ display: "flex", alignItems: "center", gap: 9, padding: "10px 0", fontSize: 13 }}>
                          <input
                            type="checkbox"
                            checked={behaviorSignals[key]}
                            onChange={e => {
                              setBehaviorSignals(prev => ({ ...prev, [key]: e.target.checked }));
                              setResult(null);
                            }}
                          />
                          {label}
                        </label>
                      ))}
                    </div>
                  )}

                  {isVideoPage && (
                    <>
                      <label className="field-label">UPLOAD VIDEO EVIDENCE</label>
                      <input
                        type="file"
                        accept="video/mp4,video/quicktime,video/x-matroska,video/webm,video/x-msvideo,.mp4,.mov,.mkv,.webm,.avi"
                        onChange={e => {
                          chooseFile("video", e.target.files?.[0] || null);
                        }}
                      />
                      <div className="input-meta">
                        <span>{videoFile ? videoFile.name : "No video selected"}</span>
                        <span>MP4 · MOV · MKV · WEBM · AVI</span>
                      </div>
                    </>
                  )}

                  {isAudioPage && (
                    <>
                      <label className="field-label">UPLOAD AUDIO RECORDING</label>
                      <input
                        type="file"
                        accept="audio/*,.mp3,.wav,.m4a,.webm,.ogg,.flac"
                        onChange={e => {
                          chooseFile("audio", e.target.files?.[0] || null);
                        }}
                      />
                      <div className="input-meta">
                        <span>{audioFile ? audioFile.name : "No audio selected"}</span>
                        <span>MP3 · WAV · M4A · WEBM · OGG · FLAC</span>
                      </div>
                    </>
                  )}

                  {isImagePage && (
                    <>
                      <label className="field-label">UPLOAD IMAGE</label>
                      <input
                        type="file"
                        accept="image/png,image/jpeg,image/webp,image/bmp,image/tiff"
                        onChange={e => {
                          chooseFile("image", e.target.files?.[0] || null);
                        }}
                      />
                      {imagePreview && (
                        <img
                          src={imagePreview}
                          alt="Selected evidence preview"
                          style={{ display: "block", maxWidth: "100%", maxHeight: 240, objectFit: "contain", marginTop: 14, borderRadius: 10 }}
                        />
                      )}
                      <div className="input-meta">
                        <span>{imageFile ? imageFile.name : "No image selected"}</span>
                        <span>OCR · JPG · PNG · WEBP · BMP · TIFF</span>
                      </div>
                    </>
                  )}

                  {(active === "Text Analysis" || isMultimodalPage) && (
                    <>
                      <label className="field-label">MESSAGE CONTENT</label>
                      <textarea
                        value={text}
                        onChange={e => {
                          setText(e.target.value);
                          setResult(null);
                        }}
                        maxLength={10000}
                        placeholder="Example: Your bank account will be blocked today. Verify your account immediately and share your OTP..."
                      />
                      <div className="input-meta">
                        <span>{text.length} characters</span>
                        <span>Supported: SMS · Email · Chat</span>
                      </div>
                    </>
                  )}

                  {(active === "URL Scanner" || isMultimodalPage) && (
                    <>
                      <label className="field-label">WEBSITE URL</label>
                      <div className="url-input">
                        <Link2 size={18} />
                        <input
                          value={url}
                          onChange={e => {
                            setUrl(e.target.value);
                            setResult(null);
                          }}
                          maxLength={2048}
                          placeholder="https://example.com"
                        />
                      </div>
                      <div className="input-meta">
                        <span>Enter a domain or full URL</span>
                        <span>HTTPS and URL signals inspected</span>
                      </div>
                    </>
                  )}

                  <button
                    className="primary-button"
                    onClick={() => startAnalysis(active)}
                    disabled={loading}
                  >
                    <ScanSearch size={17} />
                    {loading ? "Analyzing..." : isDeepfakePage ? "Screen for deepfake signs" : isImagePage ? "Analyze image" : isAudioPage ? "Analyze audio" : isVideoPage ? "Analyze video" : isBehaviorPage ? "Assess behavior" : "Analyze evidence"}
                    <ArrowUpRight size={16} />
                  </button>

                  <div className="privacy-note">
                    <LockKeyhole size={14} />
                    Requests are sent through the local SentinelAI backend to the AI analysis service.
                    Do not submit real passwords, OTPs or sensitive personal data.
                  </div>
                </section>

                {/* RESULTS PANEL */}
                <section className="panel result-panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Risk assessment</h3>
                      <p>Analysis output and supporting evidence</p>
                    </div>
                    <ShieldCheck />
                  </div>

                  {!result ? (
                    <div className="empty-result">
                      <div><ScanSearch size={35} /></div>
                      <strong>{loading ? "Analyzing evidence..." : "Awaiting analysis"}</strong>
                      <p>
                        {loading
                          ? "The local AI service is processing your submission."
                          : "Submit evidence to view its model-based risk score, classification and detected indicators."
                        }
                      </p>
                    </div>

                  ) : result.error ? (

                    <div className="empty-result">
                      <AlertTriangle size={32} />
                      <strong>Analysis error</strong>
                      <p>{result.error}</p>
                    </div>

                  ) : result.deepfake ? (
                    <div className="result-content">
                      <span className={`risk-pill large ${result.assessment === "POTENTIALLY_AI_GENERATED" ? "high" : result.assessment === "LIKELY_AUTHENTIC" ? "low" : "medium"}`}>
                        {result.assessment.replaceAll("_", " ")}
                      </span>
                      <h4>DEEPFAKE SCREENING RESULT</h4>
                      <p className="result-explanation">File: {result.filename} · Media: {result.mediaType}</p>
                      {result.mediaType === "image" ? (
                        <>
                          <p className="result-explanation">Model label: {result.predictedLabel || "Not supplied"} · Model output score: {result.confidence.toFixed(2)}%</p>
                          <div className="field-label">MODEL SCORES</div>
                          <div className="reason-row">AI-generated / fake score: {result.fakeScore.toFixed(2)}%</div>
                          <div className="reason-row">Real score: {result.realScore.toFixed(2)}%</div>
                        </>
                      ) : (
                        <>
                          <div className="field-label">VIDEO FRAME SUMMARY</div>
                          <div className="reason-row">Frames analysed: {result.framesAnalysed}</div>
                          <div className="reason-row">Average fake score: {result.fakeScore.toFixed(2)}%</div>
                          <div className="reason-row">Potentially AI-generated frames: {result.suspiciousFrames}</div>
                          <div className="reason-row">Inconclusive frames: {result.inconclusiveFrames}</div>
                          {result.frameResults.length > 0 && (
                            <>
                              <div className="field-label">SAMPLED FRAME RESULTS</div>
                              {result.frameResults.map((frame, index) => (
                                <div className="reason-row" key={`${frame.frame ?? index}-${index}`}>
                                  Frame {frame.frame ?? index + 1}: {frame.assessment?.replaceAll("_", " ") || "Unknown"} · Fake score {Number(frame.fake_score || 0).toFixed(2)}%
                                </div>
                              ))}
                            </>
                          )}
                        </>
                      )}
                      <p className="result-explanation">Model: {result.model}</p>
                      {result.notice && <p className="result-explanation">{result.notice}</p>}
                      <button className="secondary-button" onClick={() => setResult(null)}>Clear result</button>
                    </div>

                  ) : result.behavior ? (
                    <div className="result-content">
                      <div className="score-circle" style={{ "--score": `${result.score * 3.6}deg` }}>
                        <div><strong>{result.score}</strong><small>/ 100</small></div>
                      </div>
                      <span className={`risk-pill large ${riskClass(result.risk)}`}>{result.risk} RISK</span>
                      <h4>{result.category}</h4>
                      {result.recommendation && (
                        <div className="reason-row"><ShieldAlert size={15} />{result.recommendation}</div>
                      )}
                      <div className="field-label">DETECTED BEHAVIOR INDICATORS</div>
                      {result.reasons.length ? result.reasons.map((reason, i) => (
                        <div className="reason-row" key={i}><AlertTriangle size={15} />{reason}</div>
                      )) : <div className="reason-row safe"><CheckCircle2 size={15} />No configured warning indicators detected.</div>}
                      <div className="field-label">SIGNALS RECEIVED</div>
                      <div className="reason-row" style={{ display: "block", overflowWrap: "anywhere" }}>
                        {result.signalsReceived.join(" · ") || "No signals reported."}
                      </div>
                      {result.notice && <p className="result-explanation">{result.notice}</p>}
                      <button className="secondary-button" onClick={() => setResult(null)}>Clear result</button>
                    </div>

                  ) : result.image ? (
                    <div className="result-content">
                      <div className="score-circle" style={{ "--score": `${result.score * 3.6}deg` }}>
                        <div><strong>{result.score}</strong><small>/ 100</small></div>
                      </div>
                      <span className={`risk-pill large ${riskClass(result.risk)}`}>{result.risk} RISK</span>
                      <h4>{result.category}</h4>
                      <p className="result-explanation">File: {result.filename} · OCR engine: {result.ocrEngine}</p>
                      {result.probability !== null && result.probability !== undefined && (
                        <p className="result-explanation">Model class probability: {(Number(result.probability) * 100).toFixed(2)}%</p>
                      )}
                      <div className="field-label">EXTRACTED TEXT</div>
                      <div className="reason-row" style={{ whiteSpace: "pre-wrap", display: "block" }}>{result.extractedText || "No readable text was detected in this image."}</div>
                      <div className="field-label">DETECTED INDICATORS</div>
                      {result.reasons.length ? result.reasons.map((reason, i) => (
                        <div className="reason-row" key={i}><AlertTriangle size={15} />{reason}</div>
                      )) : <div className="reason-row safe"><CheckCircle2 size={15} />No configured warning indicators detected.</div>}
                      {result.notice && <p className="result-explanation">{result.notice}</p>}
                      <button className="secondary-button" onClick={() => setResult(null)}>Clear result</button>
                    </div>

                  ) : result.video ? (
                    <div className="result-content">
                      <div className="score-circle" style={{ "--score": `${result.score * 3.6}deg` }}>
                        <div><strong>{result.score}</strong><small>/ 100</small></div>
                      </div>
                      <span className={`risk-pill large ${riskClass(result.risk)}`}>{result.risk} RISK</span>
                      <h4>{result.category}</h4>
                      <p className="result-explanation">
                        File: {result.filename} · Sampled frames: {result.sampledFrameCount}
                      </p>
                      <p className="result-explanation">
                        Analysis coverage: {result.coverage.join(", ") || "None"}
                      </p>
                      {result.unavailable.length > 0 && (
                        <>
                          <div className="field-label">UNAVAILABLE ANALYSES</div>
                          {result.unavailable.map((item, index) => (
                            <div className="reason-row" key={index}>
                              <AlertTriangle size={15} />
                              {item.module}: {item.reason}
                            </div>
                          ))}
                        </>
                      )}
                      {Object.keys(result.modalityScores).length > 0 && (
                        <>
                          <div className="field-label">MODALITY RISK SCORES</div>
                          {Object.entries(result.modalityScores).map(([modality, score]) => (
                            <div className="reason-row" key={modality}>
                              <div style={{ width: "100%" }}>
                                <strong>{modality === "visual_text" ? "Visual text (OCR)" : modality.charAt(0).toUpperCase() + modality.slice(1)}</strong>
                                <p className="result-explanation">Risk score: {score}/100</p>
                              </div>
                            </div>
                          ))}
                        </>
                      )}
                      {result.recommendation && (
                        <div className="reason-row"><ShieldAlert size={15} />{result.recommendation}</div>
                      )}
                      <div className="field-label">TRANSCRIPT</div>
                      <div className="reason-row" style={{ whiteSpace: "pre-wrap", display: "block" }}>
                        {result.transcript || "No speech transcript was available."}
                      </div>
                      <div className="field-label">TEXT EXTRACTED FROM VIDEO FRAMES</div>
                      <div className="reason-row" style={{ whiteSpace: "pre-wrap", display: "block" }}>
                        {result.extractedText || "No readable text was detected in sampled frames."}
                      </div>
                      <div className="field-label">DETECTED INDICATORS</div>
                      {result.reasons.length ? result.reasons.map((reason, i) => (
                        <div className="reason-row" key={i}><AlertTriangle size={15} />{reason}</div>
                      )) : <div className="reason-row safe"><CheckCircle2 size={15} />No configured warning indicators detected.</div>}
                      {result.notice && <p className="result-explanation">{result.notice}</p>}
                      <button className="secondary-button" onClick={() => setResult(null)}>Clear result</button>
                    </div>

                  ) : result.audio ? (
                    <div className="result-content">
                      <div className="score-circle" style={{ "--score": `${result.score * 3.6}deg` }}>
                        <div><strong>{result.score}</strong><small>/ 100</small></div>
                      </div>
                      <span className={`risk-pill large ${riskClass(result.risk)}`}>{result.risk} RISK</span>
                      <h4>{result.category}</h4>
                      <p className="result-explanation">File: {result.filename} · Speech model: {result.speechModel}</p>
                      {result.modelClassification && (
                        <p className="result-explanation">
                          Text model: {result.modelClassification} · Model score: {result.modelRiskScore}/100 · Audio-rule score: {result.ruleRiskScore}/100
                        </p>
                      )}
                      {result.recommendation && (
                        <div className="reason-row"><ShieldAlert size={15} />{result.recommendation}</div>
                      )}
                      <div className="field-label">TRANSCRIPT</div>
                      <div className="reason-row" style={{ whiteSpace: "pre-wrap", display: "block" }}>
                        {result.transcript || "No speech was transcribed."}
                      </div>
                      <div className="field-label">DETECTED INDICATORS</div>
                      {result.reasons.length ? result.reasons.map((reason, i) => (
                        <div className="reason-row" key={i}><AlertTriangle size={15} />{reason}</div>
                      )) : <div className="reason-row safe"><CheckCircle2 size={15} />No configured warning indicators detected.</div>}
                      {result.notice && <p className="result-explanation">{result.notice}</p>}
                      <button className="secondary-button" onClick={() => setResult(null)}>Clear result</button>
                    </div>

                  ) : result.multimodal ? (

                    <div className="result-content">
                      <div
                        className="score-circle"
                        style={{ "--score": `${result.score * 3.6}deg` }}
                      >
                        <div>
                          <strong>{result.score}</strong>
                          <small>/ 100</small>
                        </div>
                      </div>

                      <span className={`risk-pill large ${riskClass(result.risk)}`}>
                        {result.risk} RISK
                      </span>

                      <h4>COMBINED RISK ASSESSMENT</h4>

                      <p className="result-explanation">
                        {result.recommendation}
                      </p>

                      <div className="field-label">INDIVIDUAL MODEL RESULTS</div>

                      {Object.entries(result.analyses).map(([key, analysis]) => (
                        <div className="reason-row" key={key}>
                          <div style={{ width: "100%" }}>
                            <strong>
                              {key === "text_analysis" ? "Text analysis" : "URL analysis"}
                            </strong>
                            <p className="result-explanation">
                              Classification: {analysis.classification}
                            </p>
                            <p className="result-explanation">
                              Risk score: {analysis.risk_score}/100
                            </p>
                            <p className="result-explanation">
                              Model: {analysis.model}
                            </p>
                            {analysis.indicators?.map((indicator, index) => (
                              <p className="result-explanation" key={index}>
                                • {indicator}
                              </p>
                            ))}
                          </div>
                        </div>
                      ))}

                      {result.unavailable.length > 0 && (
                        <>
                          <div className="field-label">UNAVAILABLE ANALYSES</div>
                          {result.unavailable.map((item, index) => (
                            <div className="reason-row" key={index}>
                              <AlertTriangle size={15} />
                              {item.module}: {item.reason}
                            </div>
                          ))}
                        </>
                      )}

                      <div className="field-label">COMBINED INDICATORS</div>

                      {result.reasons.length > 0
                        ? result.reasons.map((reason, index) => (
                            <div className="reason-row" key={index}>
                              <AlertTriangle size={15} />
                              {reason}
                            </div>
                          ))
                        : (
                          <div className="reason-row safe">
                            <CheckCircle2 size={15} />
                            No configured warning indicators detected.
                          </div>
                        )
                      }

                      <p className="result-explanation">
                        Models used: {result.coverage.join(", ") || "None"}
                      </p>

                      {result.notice && (
                        <p className="result-explanation">{result.notice}</p>
                      )}

                      <button
                        className="secondary-button"
                        onClick={() => setResult(null)}
                      >
                        Clear result
                      </button>
                    </div>

                  ) : (

                    <div className="result-content">
                      <div
                        className="score-circle"
                        style={{ "--score": `${result.score * 3.6}deg` }}
                      >
                        <div>
                          <strong>{result.score}</strong>
                          <small>/ 100</small>
                        </div>
                      </div>

                      <span className={`risk-pill large ${riskClass(result.risk)}`}>
                        {result.risk} RISK
                      </span>

                      <h4>{result.category}</h4>

                      <p className="result-explanation">
                        Model: {result.model}. The score is a model-derived
                        risk indicator, not a calibrated probability of fraud.
                      </p>

                      {result.probability !== null &&
                        result.probability !== undefined && (
                          <p className="result-explanation">
                            Model class probability:{" "}
                            {(Number(result.probability) * 100).toFixed(2)}%
                          </p>
                        )
                      }

                      <div className="field-label">DETECTED INDICATORS</div>

                      {result.reasons.length
                        ? result.reasons.map((reason, i) => (
                            <div className="reason-row" key={i}>
                              <AlertTriangle size={15} />
                              {reason}
                            </div>
                          ))
                        : (
                          <div className="reason-row safe">
                            <CheckCircle2 size={15} />
                            No configured warning indicators detected.
                          </div>
                        )
                      }

                      {result.notice && (
                        <p className="result-explanation">{result.notice}</p>
                      )}

                      <button
                        className="secondary-button"
                        onClick={() => setResult(null)}
                      >
                        Clear result
                      </button>
                    </div>
                  )}
                </section>
              </div>
            </>

          ) : active === "Analysis History" ? (

            /* ANALYSIS HISTORY */
            <>
              <div className="welcome-row">
                <div>
                  <div className="eyebrow">
                    <History size={13} /> INVESTIGATION LOG
                  </div>
                  <h1>Analysis <span>History</span></h1>
                  <p className="subtitle">
                    Review the recent evidence assessments in this browser session.
                  </p>
                </div>
              </div>

              <section className="panel history-panel">
                <div className="panel-heading">
                  <div>
                    <h3>Analysis records</h3>
                    <p>{history.length} records from {historySource === "PostgreSQL" ? "the PostgreSQL result history" : "this browser"}</p>
                  </div>
                </div>

                <div className="search-box">
                  <Search size={17} />
                  <input
                    value={search}
                    onChange={e => setSearch(e.target.value)}
                    placeholder="Search analysis records..."
                  />
                </div>

                {history
                  .filter(h =>
                    `${h.type} ${h.source} ${h.risk}`
                      .toLowerCase()
                      .includes(search.toLowerCase())
                  )
                  .map((item, i) => (
                    <div className="activity-row history-row" key={i}>
                      <div className={`activity-symbol ${riskClass(item.risk)}`}>
                        <ShieldAlert size={17} />
                      </div>
                      <div className="activity-info">
                        <strong>{item.type}</strong>
                        <small>{item.source} · {item.time}</small>
                      </div>
                      <strong className="history-score">{item.score}/100</strong>
                      <span className={`risk-pill ${riskClass(item.risk)}`}>
                        {item.risk}
                      </span>
                    </div>
                  ))
                }
                {history.filter(h =>
                  `${h.type} ${h.source} ${h.risk}`.toLowerCase().includes(search.toLowerCase())
                ).length === 0 && (
                  <div className="empty-history">
                    {history.length ? "No records match your search." : "No analyses have been saved yet."}
                  </div>
                )}
              </section>
            </>

          ) : null}

          <footer className="footer">
            <span><ShieldCheck size={14} /> SENTINELAI SECURITY PLATFORM</span>
            <span>Academic prototype · Local development</span>
          </footer>
        </div>
      </main>
    </div>
  );
}

export default App;
