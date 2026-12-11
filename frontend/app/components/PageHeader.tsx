import Link from "next/link";

/** Same title block on every inner page: optional back link, eyebrow, title, intro and actions. */
export default function PageHeader({
  back,
  eyebrow,
  title,
  intro,
  actions,
}: {
  back?: { href: string; label: string };
  eyebrow?: string;
  title: string;
  intro?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <header className="page-head">
      {back && (
        <Link href={back.href} className="crumb">
          ← {back.label}
        </Link>
      )}
      <div className="page-head-row">
        <div>
          {eyebrow && <span className="eyebrow" style={{ display: "block", marginTop: back ? 14 : 0 }}>{eyebrow}</span>}
          <h1>{title}</h1>
          {intro && <p>{intro}</p>}
        </div>
        {actions && <div style={{ display: "flex", gap: 12, alignItems: "center" }}>{actions}</div>}
      </div>
    </header>
  );
}
