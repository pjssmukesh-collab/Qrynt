interface SectionHeaderProps {
  eyebrow: string;
  title: string;
  description: string;
  align?: "center" | "left";
  tone?: "light" | "navy";
}

export function SectionHeader({
  eyebrow,
  title,
  description,
  align = "center",
  tone = "light",
}: SectionHeaderProps) {
  return (
    <div
      className={`q-section-header ${align === "left" ? "q-section-header-left" : ""} ${
        tone === "navy" ? "q-section-header-navy" : ""
      }`}
    >
      <span className="q-eyebrow">{eyebrow}</span>
      <h2>{title}</h2>
      <p>{description}</p>
    </div>
  );
}
