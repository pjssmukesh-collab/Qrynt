interface BrandLogoProps {
  size?: "sm" | "md" | "lg";
  tone?: "light" | "dark";
  showTagline?: boolean;
}

const SIZES = {
  sm: 26,
  md: 32,
  lg: 38,
};

export function BrandLogo({
  size = "md",
  tone = "dark",
  showTagline = false,
}: BrandLogoProps) {
  const px = SIZES[size];
  const textColor = tone === "light" ? "#f8fafc" : "#0f172a";
  const subColor = tone === "light" ? "#94a3b8" : "#64748b";

  return (
    <span
      className="q-brand-logo"
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: "0.625rem",
        textDecoration: "none",
      }}
    >
      <svg
        width={px}
        height={px}
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <defs>
          <linearGradient
            id="qrynt-logo-grad"
            x1="0"
            y1="0"
            x2="36"
            y2="36"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="#4f46e5" />
            <stop offset="100%" stopColor="#7c3aed" />
          </linearGradient>
        </defs>
        <rect width="36" height="36" rx="10" fill="url(#qrynt-logo-grad)" />
        <circle
          cx="16.5"
          cy="16.5"
          r="7"
          stroke="#ffffff"
          strokeWidth="2.5"
        />
        <path
          d="M21.5 21.5L26.5 26.5"
          stroke="#ffffff"
          strokeWidth="2.75"
          strokeLinecap="round"
        />
        <circle cx="16.5" cy="16.5" r="2.2" fill="#a5b4fc" />
      </svg>
      <span style={{ display: "flex", flexDirection: "column", lineHeight: 1.1 }}>
        <span
          style={{
            fontWeight: 800,
            fontSize: size === "lg" ? "1.3rem" : size === "sm" ? "1rem" : "1.15rem",
            letterSpacing: "-0.025em",
            color: textColor,
          }}
        >
          Qrynt
        </span>
        {showTagline && (
          <span
            style={{
              fontSize: "0.68rem",
              fontWeight: 600,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
              color: subColor,
              marginTop: "2px",
            }}
          >
            AI Data Analytics
          </span>
        )}
      </span>
    </span>
  );
}
