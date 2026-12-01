import {
  Activity,
  ArrowRight,
  AudioLines,
  BrainCircuit,
  FileText,
  History,
  Image,
  Link2,
  ScanSearch,
  ShieldCheck,
  ShieldAlert,
  Video,
} from "lucide-react";
import "./LandingPage.css";

const featureCards = [
  {
    icon: ShieldCheck,
    title: "Multimodal fraud detection",
    description: "Bring suspicious messages and URLs together for a unified risk assessment.",
  },
  {
    icon: BrainCircuit,
    title: "AI-powered risk assessment",
    description: "Review model-derived risk scores, classifications, and supporting indicators.",
  },
  {
    icon: Link2,
    title: "Suspicious URL analysis",
    description: "Submit a website address for an assessment of potentially suspicious signals.",
  },
  {
    icon: ShieldAlert,
    title: "Media authenticity analysis",
    description: "Screen submitted face media for experimental deepfake indicators.",
  },
  {
    icon: Activity,
    title: "Behavioral signal analysis",
    description: "Assess supplied login, device, account, and transaction activity signals.",
  },
  {
    icon: History,
    title: "Analysis history",
    description: "Review saved browser records and persistent history when it is available.",
  },
];

const capabilities = [
  { icon: FileText, title: "Text analysis", description: "Assess suspicious SMS, email, and chat messages." },
  { icon: Link2, title: "URL analysis", description: "Review a submitted website address or domain." },
  { icon: Image, title: "Image analysis", description: "Extract visible text and inspect image evidence." },
  { icon: AudioLines, title: "Audio analysis", description: "Transcribe recordings and assess their content." },
  { icon: Video, title: "Video analysis", description: "Inspect sampled frames and available audio evidence." },
  { icon: ShieldAlert, title: "Deepfake detection", description: "Run experimental screening on image or video face media." },
  { icon: Activity, title: "Behavior analysis", description: "Review supplied account and transaction signals." },
];

const workflow = [
  {
    number: "01",
    title: "Submit suspicious content",
    description: "Choose the analysis module that matches the message, link, media, or activity you need to review.",
  },
  {
    number: "02",
    title: "Analyze available signals",
    description: "SentinelAI sends the selected evidence through the appropriate local analysis workflow.",
  },
  {
    number: "03",
    title: "Review the assessment",
    description: "Use the returned risk score, classification, and indicators to inform your next step.",
  },
];

function LandingPage({ onEnterWorkspace, onLogin, onRegister }) {

  const scrollToSection = (sectionId) => {
    document.getElementById(sectionId)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className="landing-page" id="home">
      <header className="landing-nav">
        <a className="landing-brand" href="#home" aria-label="SentinelAI home">
          <span className="landing-brand-icon"><ShieldCheck size={21} /></span>
          <span>Sentinel<span>AI</span></span>
        </a>

        <nav className="landing-nav-links" aria-label="Landing page navigation">
          <a href="#home">Home</a>
          <a href="#features">Features</a>
          <a href="#capabilities">Capabilities</a>
          <a href="#how-it-works">How it works</a>
        </nav>

        <div className="landing-nav-actions">
          <button className="landing-login" type="button" onClick={onLogin}>Login</button>
          <button className="landing-button landing-button-primary landing-nav-cta" type="button" onClick={onRegister}>
            Get started <ArrowRight size={15} />
          </button>
        </div>
      </header>

      <main>
        <section className="landing-hero landing-section" aria-labelledby="hero-title">
          <div className="landing-hero-copy">
            <p className="landing-kicker"><ShieldCheck size={14} /> MULTIMODAL FRAUD INTELLIGENCE</p>
            <h1 id="hero-title">Detect fraud before it becomes a threat.</h1>
            <p className="landing-lead">
              SentinelAI helps you assess suspicious messages, URLs, images, audio, video, and behavioral signals through focused AI-powered analysis.
            </p>
            <div className="landing-hero-actions">
              <button className="landing-button landing-button-primary" type="button" onClick={onEnterWorkspace}>
                Get started <ArrowRight size={16} />
              </button>
              <button className="landing-button landing-button-secondary" type="button" onClick={() => scrollToSection("capabilities")}>
                Explore capabilities
              </button>
            </div>
          </div>

          <div className="analysis-visual" aria-label="Illustration of SentinelAI multimodal evidence assessment">
            <div className="analysis-visual-heading">
              <span className="analysis-visual-icon"><ScanSearch size={18} /></span>
              <div>
                <strong>Multimodal assessment</strong>
                <small>Review evidence across available inputs</small>
              </div>
            </div>
            <div className="analysis-input-grid">
              <div><FileText size={17} /><span>Messages</span></div>
              <div><Link2 size={17} /><span>URLs</span></div>
              <div><Image size={17} /><span>Media</span></div>
              <div><Activity size={17} /><span>Signals</span></div>
            </div>
            <div className="analysis-review-path">
              <span>Evidence review</span>
              <ArrowRight size={16} />
              <span>Risk assessment</span>
            </div>
          </div>
        </section>

        <section className="landing-section landing-intro" id="features" aria-labelledby="features-title">
          <div className="landing-section-heading">
            <p className="landing-kicker">WHY SENTINELAI</p>
            <h2 id="features-title">Focused tools for investigating digital fraud signals.</h2>
            <p>Each module is designed to help you review submitted evidence without overstating the result.</p>
          </div>

          <div className="feature-grid">
            {featureCards.map(({ icon: Icon, title, description }) => (
              <article className="feature-card" key={title}>
                <span className="feature-icon"><Icon size={20} /></span>
                <h3>{title}</h3>
                <p>{description}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="landing-section capabilities-section" id="capabilities" aria-labelledby="capabilities-title">
          <div className="landing-section-heading landing-section-heading-row">
            <div>
              <p className="landing-kicker">ANALYSIS CAPABILITIES</p>
              <h2 id="capabilities-title">One workspace, multiple evidence types.</h2>
            </div>
            <p>Choose the analysis method that matches the content you have available.</p>
          </div>

          <div className="capability-grid">
            {capabilities.map(({ icon: Icon, title, description }) => (
              <article className="capability-card" key={title}>
                <Icon size={19} />
                <div>
                  <h3>{title}</h3>
                  <p>{description}</p>
                </div>
              </article>
            ))}
          </div>
        </section>

        <section className="landing-section workflow-section" id="how-it-works" aria-labelledby="workflow-title">
          <div className="landing-section-heading">
            <p className="landing-kicker">HOW IT WORKS</p>
            <h2 id="workflow-title">A clear path from evidence to assessment.</h2>
          </div>

          <div className="workflow-grid">
            {workflow.map(({ number, title, description }) => (
              <article className="workflow-step" key={number}>
                <span>{number}</span>
                <h3>{title}</h3>
                <p>{description}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="landing-section landing-final-cta" aria-labelledby="cta-title">
          <div>
            <p className="landing-kicker">READY TO REVIEW EVIDENCE</p>
            <h2 id="cta-title">Start analyzing suspicious content.</h2>
            <p>Open the SentinelAI workspace and select the analysis module that fits your evidence.</p>
          </div>
          <button className="landing-button landing-button-primary" type="button" onClick={onEnterWorkspace}>
            Open workspace <ArrowRight size={16} />
          </button>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-footer-brand">
          <a className="landing-brand" href="#home">
            <span className="landing-brand-icon"><ShieldCheck size={19} /></span>
            <span>Sentinel<span>AI</span></span>
          </a>
          <p>AI-powered multimodal fraud detection and risk assessment for academic demonstration and local development.</p>
        </div>
        <div className="landing-footer-links">
          <div>
            <strong>Navigate</strong>
            <a href="#home">Home</a>
            <a href="#how-it-works">How it works</a>
            <button type="button" onClick={onEnterWorkspace}>Open workspace</button>
          </div>
          <div>
            <strong>Explore</strong>
            <a href="#features">Features</a>
            <a href="#capabilities">Capabilities</a>
            <a href="#capabilities">Analysis modules</a>
          </div>
        </div>
        <p className="landing-copyright">© {new Date().getFullYear()} SentinelAI. Academic project.</p>
      </footer>
    </div>
  );
}

export default LandingPage;
