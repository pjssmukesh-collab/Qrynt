import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BrandLogo } from "../components/ui/BrandLogo";
import { SectionHeader } from "../components/ui/SectionHeader";
import { getStoredToken } from "../services/apiClient";
import { fetchCurrentUser } from "../services/authService";

type ShowcaseTab = "analyst" | "schema" | "etl";

const TECH_STACK = [
  { name: "Python", detail: "Pandas & Pydantic" },
  { name: "FastAPI", detail: "Async REST API" },
  { name: "React", detail: "TypeScript & Vite" },
  { name: "PostgreSQL", detail: "Read-Only Isolation" },
  { name: "Google Gemini", detail: "Tool-Calling AI" },
];

const FEATURES = [
  {
    title: "AI Data Analyst",
    description:
      "Ask questions in plain English. Qrynt plans tool calls, discovers relevant tables, executes validated SQL, and explains results clearly.",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M12 2a4 4 0 0 0-4 4v2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8a2 2 0 0 0-2-2h-2V6a4 4 0 0 0-4-4Z" />
        <circle cx="9" cy="13" r="1" />
        <circle cx="15" cy="13" r="1" />
        <path d="M9 17h6" />
      </svg>
    ),
  },
  {
    title: "Text-to-SQL",
    description:
      "Convert natural-language prompts into PostgreSQL SELECT queries with review-before-execute inspection and strict read-only validation.",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <polyline points="16 18 22 12 16 6" />
        <polyline points="8 6 2 12 8 18" />
      </svg>
    ),
  },
  {
    title: "Dataset Management",
    description:
      "Upload CSV and Excel workbooks with sheet inspection, automatic table creation in PostgreSQL, instant previews, and role-scoped ownership.",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <ellipse cx="12" cy="5" rx="9" ry="3" />
        <path d="M3 5v14a9 3 0 0 0 18 0V5" />
        <path d="M3 12a9 3 0 0 0 18 0" />
      </svg>
    ),
  },
  {
    title: "Schema Explorer",
    description:
      "Automatically profile tables, column types, null counts, unique values, primary/foreign keys, and cross-table join relationships.",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="3" y="3" width="7" height="7" rx="1" />
        <rect x="14" y="3" width="7" height="7" rx="1" />
        <rect x="14" y="14" width="7" height="7" rx="1" />
        <path d="M10 6.5h4M17.5 10v4" />
      </svg>
    ),
  },
  {
    title: "ETL Pipeline",
    description:
      "Profile data quality, standardize column names, handle missing values, and deduplicate records into a separate processed schema.",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M22 3H2l8 9.46V19l4 2v-8.54L22 3z" />
      </svg>
    ),
  },
  {
    title: "Query History",
    description:
      "Maintain an auditable record of natural-language questions, generated SQL, execution status, timings, and multi-turn analyst sessions.",
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <polyline points="12 7 12 12 15 15" />
      </svg>
    ),
  },
];

const HOW_IT_WORKS = [
  {
    step: "01",
    title: "Connect a Database or Upload Files",
    description:
      "Import CSV or Excel files directly, or connect securely to PostgreSQL, MySQL, and SQLite with encrypted credential storage.",
  },
  {
    step: "02",
    title: "Clean Data & Discover Schema",
    description:
      "Run non-destructive ETL rules into a separate processed schema and inspect automatically detected columns, keys, and relationships.",
  },
  {
    step: "03",
    title: "Ask Questions & Verify Results",
    description:
      "Use Text-to-SQL or the AI Data Analyst to generate, validate, and execute read-only SQL queries with structured tables and summaries.",
  },
];

const WHY_QRYNT = [
  {
    title: "Natural-Language Analytics",
    description:
      "Empower analysts and viewers to explore relational datasets in plain English with context-aware follow-up questions.",
  },
  {
    title: "Strict Read-Only SQL & RBAC",
    description:
      "Every generated or edited query is validated against DML/DDL, stacked statements, and internal metadata tables, backed by role-based access control.",
  },
  {
    title: "Automated Schema Intelligence",
    description:
      "Relevant schema retrieval narrows context to only the tables and joins needed for each question, improving SQL accuracy.",
  },
  {
    title: "Non-Destructive Lineage",
    description:
      "Original ingested tables stay untouched while cleaned datasets live in a dedicated processed schema with clear parent lineage.",
  },
];

export function LandingPage() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<ShowcaseTab>("analyst");
  const [isSignedIn, setIsSignedIn] = useState(false);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setIsSignedIn(false);
      return;
    }
    fetchCurrentUser()
      .then(() => setIsSignedIn(true))
      .catch(() => setIsSignedIn(false));
  }, []);

  return (
    <div className="q-landing" id="home">
      {/* Sticky Navbar */}
      <header className="q-navbar">
        <div className="q-container q-navbar-inner">
          <Link to="/" style={{ textDecoration: "none" }} aria-label="Qrynt Home">
            <BrandLogo size="md" tone="dark" />
          </Link>

          <nav className="q-nav-links" aria-label="Main navigation">
            <a className="q-nav-link" href="#home">
              Home
            </a>
            <a className="q-nav-link" href="#features">
              Features
            </a>
            <a className="q-nav-link" href="#how-it-works">
              How It Works
            </a>
            <a className="q-nav-link" href="#about">
              About
            </a>
            <a className="q-nav-link" href="#contact">
              Contact
            </a>
          </nav>

          <div className="q-nav-actions">
            {isSignedIn ? (
              <Link to="/app" className="q-btn q-btn-primary">
                Open Dashboard
              </Link>
            ) : (
              <>
                <Link to="/login" className="q-btn q-btn-ghost">
                  Login
                </Link>
                <Link to="/register" className="q-btn q-btn-primary">
                  Get Started
                </Link>
              </>
            )}
          </div>

          <button
            type="button"
            className="q-mobile-toggle"
            aria-label="Toggle navigation menu"
            aria-expanded={mobileMenuOpen}
            onClick={() => setMobileMenuOpen((prev) => !prev)}
          >
            {mobileMenuOpen ? "✕" : "☰"}
          </button>
        </div>

        <div className={`q-mobile-drawer ${mobileMenuOpen ? "open" : ""}`}>
          <a className="q-nav-link" href="#home" onClick={() => setMobileMenuOpen(false)}>
            Home
          </a>
          <a className="q-nav-link" href="#features" onClick={() => setMobileMenuOpen(false)}>
            Features
          </a>
          <a className="q-nav-link" href="#how-it-works" onClick={() => setMobileMenuOpen(false)}>
            How It Works
          </a>
          <a className="q-nav-link" href="#about" onClick={() => setMobileMenuOpen(false)}>
            About
          </a>
          <a className="q-nav-link" href="#contact" onClick={() => setMobileMenuOpen(false)}>
            Contact
          </a>
          {isSignedIn ? (
            <Link to="/app" className="q-btn q-btn-primary" onClick={() => setMobileMenuOpen(false)}>
              Open Dashboard
            </Link>
          ) : (
            <>
              <Link to="/login" className="q-btn q-btn-ghost" onClick={() => setMobileMenuOpen(false)}>
                Login
              </Link>
              <Link to="/register" className="q-btn q-btn-primary" onClick={() => setMobileMenuOpen(false)}>
                Get Started
              </Link>
            </>
          )}
        </div>
      </header>

      {/* Hero Section */}
      <section className="q-hero">
        <div className="q-container q-hero-grid">
          <div className="q-hero-copy">
            <span className="q-eyebrow">Qrynt v1.0.0 &middot; AI Data Analytics</span>
            <h1>
              Turn raw datasets into{" "}
              <span className="q-hero-gradient-text">verified SQL answers</span>{" "}
              in seconds.
            </h1>
            <p className="q-hero-subtitle">
              Qrynt is an AI-powered data analytics platform built on FastAPI,
              PostgreSQL, and Gemini. Upload spreadsheets or connect databases,
              clean schemas safely, and ask questions in plain English.
            </p>
            <div className="q-hero-ctas">
              <Link
                to={isSignedIn ? "/app" : "/register"}
                className="q-btn q-btn-primary q-btn-lg"
              >
                {isSignedIn ? "Go to Dashboard" : "Get Started"}
              </Link>
              <a href="#features" className="q-btn q-btn-ghost q-btn-lg">
                Explore Features
              </a>
            </div>
            <div className="q-hero-trust">
              <span>
                <i className="q-trust-dot" aria-hidden="true" />
                Read-Only SQL Validation
              </span>
              <span>
                <i className="q-trust-dot" aria-hidden="true" />
                Role-Based Access Control
              </span>
              <span>
                <i className="q-trust-dot" aria-hidden="true" />
                PostgreSQL Powered
              </span>
            </div>
          </div>

          {/* Realistic Qrynt Dashboard Product Preview */}
          <div className="q-preview-frame" aria-label="Qrynt Workspace Preview">
            <div className="q-preview-chrome">
              <div className="q-chrome-dots" aria-hidden="true">
                <i style={{ background: "#ef4444" }} />
                <i style={{ background: "#f59e0b" }} />
                <i style={{ background: "#10b981" }} />
              </div>
              <span className="q-chrome-url">qrynt.app / ai-analyst</span>
              <span className="q-preview-chip">Read-Only</span>
            </div>
            <div className="q-preview-body">
              <div className="q-preview-sidebar" aria-hidden="true">
                <div className="q-preview-nav-item">Dashboard</div>
                <div className="q-preview-nav-item">Datasets</div>
                <div className="q-preview-nav-item">Schema Explorer</div>
                <div className="q-preview-nav-item active">AI Analyst</div>
                <div className="q-preview-nav-item">Text-to-SQL</div>
                <div className="q-preview-nav-item">ETL Jobs</div>
              </div>
              <div className="q-preview-main">
                <div className="q-preview-prompt">
                  <span>
                    &ldquo;Show top 3 product categories by total order revenue&rdquo;
                  </span>
                  <span className="q-preview-chip">Validated SELECT</span>
                </div>
                <pre className="q-preview-sql" aria-label="Example generated SQL">
                  <code>
                    <span className="kw">SELECT</span> category,{" "}
                    <span className="kw">COUNT</span>(*) <span className="kw">AS</span> orders,{" "}
                    <span className="kw">SUM</span>(total_amount) <span className="kw">AS</span> revenue{"\n"}
                    <span className="kw">FROM</span> processed.orders_clean{"\n"}
                    <span className="kw">GROUP BY</span> category{" "}
                    <span className="kw">ORDER BY</span> revenue <span className="kw">DESC LIMIT</span> 3;
                  </code>
                </pre>
                <table className="q-preview-table" aria-label="Example query output">
                  <thead>
                    <tr>
                      <th>Category</th>
                      <th>Orders</th>
                      <th>Revenue</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>Electronics</td>
                      <td>1,240</td>
                      <td>$184,920</td>
                    </tr>
                    <tr>
                      <td>Home &amp; Office</td>
                      <td>895</td>
                      <td>$112,450</td>
                    </tr>
                    <tr>
                      <td>Accessories</td>
                      <td>1,510</td>
                      <td>$76,310</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Trusted Technology Section */}
      <section className="q-tech-strip" aria-label="Built with modern technologies">
        <div className="q-container q-tech-inner">
          <p className="q-tech-label">Powered by a Proven Modern Stack</p>
          <div className="q-tech-list">
            {TECH_STACK.map((item) => (
              <div key={item.name} className="q-tech-pill">
                <span>{item.name}</span>
                <span style={{ color: "var(--q-text-muted)", fontWeight: 500, fontSize: "0.82rem" }}>
                  &middot; {item.detail}
                </span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Features Section */}
      <section className="q-section" id="features">
        <div className="q-container">
          <SectionHeader
            eyebrow="Platform Capabilities"
            title="Everything needed from raw ingestion to AI insights"
            description="Qrynt brings data ingestion, ETL cleaning, schema discovery, and Gemini-powered querying into a single secure workspace."
          />
          <div className="q-features-grid">
            {FEATURES.map((feature) => (
              <article key={feature.title} className="q-feature-card">
                <div className="q-feature-icon">{feature.icon}</div>
                <h3>{feature.title}</h3>
                <p>{feature.description}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section className="q-section q-section-subtle" id="how-it-works">
        <div className="q-container">
          <SectionHeader
            eyebrow="How It Works"
            title="From raw tables to plain-language answers in three steps"
            description="A transparent workflow designed so analysts and viewers can trust every number."
          />
          <div className="q-steps-grid">
            {HOW_IT_WORKS.map((item) => (
              <article key={item.step} className="q-step-card">
                <div className="q-step-number">{item.step}</div>
                <h3>{item.title}</h3>
                <p>{item.description}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* Interactive Product Preview (Deep Navy Section) */}
      <section className="q-section q-section-navy" aria-label="Product showcase">
        <div className="q-container">
          <SectionHeader
            eyebrow="Product Experience"
            title="Built for transparent, verifiable analytics"
            description="Inspect every tool call, schema relationship, and data quality rule before trusting the output."
            tone="navy"
          />

          <div className="q-showcase-tabs" role="tablist" aria-label="Product modules">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "analyst"}
              className={`q-showcase-tab ${activeTab === "analyst" ? "active" : ""}`}
              onClick={() => setActiveTab("analyst")}
            >
              AI Data Analyst
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "schema"}
              className={`q-showcase-tab ${activeTab === "schema" ? "active" : ""}`}
              onClick={() => setActiveTab("schema")}
            >
              Schema Explorer
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "etl"}
              className={`q-showcase-tab ${activeTab === "etl" ? "active" : ""}`}
              onClick={() => setActiveTab("etl")}
            >
              ETL Studio
            </button>
          </div>

          <div className="q-showcase-card" role="tabpanel">
            {activeTab === "analyst" && (
              <>
                <div className="q-showcase-copy">
                  <h3>Tool-Calling AI Data Analyst</h3>
                  <p>
                    Instead of guessing table names, Qrynt retrieves only relevant
                    schemas, discovers joins, validates read-only SQL, and
                    summarizes results in natural language.
                  </p>
                  <ul className="q-showcase-bullets">
                    <li>Context-aware follow-up questions per session</li>
                    <li>Optional review-before-execute SQL inspection</li>
                    <li>Automatic retry on SQL syntax or column errors</li>
                  </ul>
                </div>
                <div className="q-showcase-visual">
                  <div className="q-preview-prompt" style={{ marginBottom: "0.75rem" }}>
                    <span>Tool Trace: retrieve_relevant_schema &rarr; validate_sql &rarr; execute_sql</span>
                    <span className="q-preview-chip">Safe</span>
                  </div>
                  <div className="q-preview-sql">
                    <code>
                      <span className="kw">WITH</span> monthly <span className="kw">AS</span> ({"\n"}
                      {"  "}<span className="kw">SELECT</span> DATE_TRUNC(&apos;month&apos;, order_date) <span className="kw">AS</span> month,{"\n"}
                      {"         "}<span className="kw">SUM</span>(amount) <span className="kw">AS</span> total_sales{"\n"}
                      {"  "}<span className="kw">FROM</span> ingested.sales <span className="kw">GROUP BY</span> 1{"\n"}
                      ){"\n"}
                      <span className="kw">SELECT</span> * <span className="kw">FROM</span> monthly <span className="kw">ORDER BY</span> month <span className="kw">DESC</span>;
                    </code>
                  </div>
                </div>
              </>
            )}

            {activeTab === "schema" && (
              <>
                <div className="q-showcase-copy">
                  <h3>Automated Schema Intelligence</h3>
                  <p>
                    Profile imported PostgreSQL tables to inspect column data
                    types, null ratios, distinct counts, sample values, and
                    primary/foreign key relationships.
                  </p>
                  <ul className="q-showcase-bullets">
                    <li>Cross-table foreign key relationship detection</li>
                    <li>Column descriptions &amp; nullability metadata</li>
                    <li>Stored directly in PostgreSQL for AI context</li>
                  </ul>
                </div>
                <div className="q-showcase-visual">
                  <table className="q-preview-table">
                    <thead>
                      <tr>
                        <th>Column</th>
                        <th>Type</th>
                        <th>Key</th>
                        <th>Nulls</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td>customer_id</td>
                        <td>integer</td>
                        <td>PK</td>
                        <td>0%</td>
                      </tr>
                      <tr>
                        <td>order_id</td>
                        <td>integer</td>
                        <td>FK &rarr; orders</td>
                        <td>0%</td>
                      </tr>
                      <tr>
                        <td>region</td>
                        <td>text</td>
                        <td>&mdash;</td>
                        <td>1.2%</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </>
            )}

            {activeTab === "etl" && (
              <>
                <div className="q-showcase-copy">
                  <h3>Non-Destructive ETL Pipeline</h3>
                  <p>
                    Inspect data quality with Pandas, preview cleaning rules
                    before saving, and write standardized tables into the
                    dedicated processed schema.
                  </p>
                  <ul className="q-showcase-bullets">
                    <li>Missing value strategies (drop, constant, mean, median, mode)</li>
                    <li>Duplicate removal &amp; whitespace trimming</li>
                    <li>Preserves original ingested tables via parent lineage</li>
                  </ul>
                </div>
                <div className="q-showcase-visual">
                  <table className="q-preview-table">
                    <thead>
                      <tr>
                        <th>Quality Check</th>
                        <th>Before</th>
                        <th>After</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td>Duplicate Rows</td>
                        <td>42</td>
                        <td>0</td>
                      </tr>
                      <tr>
                        <td>Missing Values</td>
                        <td>18</td>
                        <td>0 (filled)</td>
                      </tr>
                      <tr>
                        <td>Column Naming</td>
                        <td>Mixed Case</td>
                        <td>snake_case</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        </div>
      </section>

      {/* Why Choose Qrynt */}
      <section className="q-section" id="about">
        <div className="q-container">
          <SectionHeader
            eyebrow="Why Choose Qrynt"
            title="Designed for accuracy, security, and team isolation"
            description="Every query and dataset operation is governed by strict backend validation and role-based access control."
          />
          <div className="q-why-grid">
            {WHY_QRYNT.map((item) => (
              <article key={item.title} className="q-why-card">
                <div className="q-feature-icon" style={{ flexShrink: 0 }}>
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <polyline points="20 6 9 17 4 12" />
                  </svg>
                </div>
                <div>
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* Final Call to Action */}
      <section className="q-section q-section-subtle">
        <div className="q-container">
          <div className="q-cta-banner">
            <h2>Ready to explore your data with Qrynt?</h2>
            <p>
              Create an Analyst or Viewer account to upload datasets, inspect
              schemas, and run validated natural-language queries against
              PostgreSQL.
            </p>
            <div className="q-cta-actions">
              <Link
                to={isSignedIn ? "/app" : "/register"}
                className="q-btn q-btn-primary q-btn-lg"
              >
                {isSignedIn ? "Open Dashboard" : "Get Started"}
              </Link>
              {!isSignedIn && (
                <Link to="/login" className="q-btn q-btn-navy-outline q-btn-lg">
                  Sign In
                </Link>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="q-footer" id="contact">
        <div className="q-container">
          <div className="q-footer-grid">
            <div>
              <BrandLogo size="md" tone="light" showTagline />
              <p style={{ marginTop: "0.85rem", fontSize: "0.9rem", lineHeight: 1.6, maxWidth: "300px" }}>
                AI-powered data intelligence platform with schema discovery,
                non-destructive ETL, and safe read-only Text-to-SQL.
              </p>
            </div>

            <div>
              <h4>Product</h4>
              <ul className="q-footer-links">
                <li><a href="#features">AI Data Analyst</a></li>
                <li><a href="#features">Text-to-SQL</a></li>
                <li><a href="#features">Schema Explorer</a></li>
                <li><a href="#features">ETL Pipeline</a></li>
              </ul>
            </div>

            <div>
              <h4>Navigation</h4>
              <ul className="q-footer-links">
                <li><a href="#home">Home</a></li>
                <li><a href="#how-it-works">How It Works</a></li>
                <li><Link to="/login">Login</Link></li>
                <li><Link to="/register">Register</Link></li>
              </ul>
            </div>

            <div>
              <h4>Workspace &amp; Docs</h4>
              <ul className="q-footer-links">
                <li><Link to="/app">Dashboard</Link></li>
                <li><a href="/api/v1/health">API Health</a></li>
                <li><a href="https://github.com/pjssmukesh-collab/Qrynt" target="_blank" rel="noreferrer">GitHub Repository</a></li>
              </ul>
            </div>
          </div>

          <div className="q-footer-bottom">
            <span>&copy; {new Date().getFullYear()} Qrynt. All rights reserved.</span>
            <span>v1.0.0</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
