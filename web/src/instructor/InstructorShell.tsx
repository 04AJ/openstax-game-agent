import { Link, NavLink, Outlet } from "react-router-dom";

const NAV = [
  { to: "/instructor", label: "Library", end: true },
  { to: "/instructor/generate", label: "Generate" },
  { to: "/instructor/settings", label: "Settings" },
  { to: "/instructor/pair", label: "Pair" },
];

/** Layout for /instructor/*: navigation plus the current instructor page. */
export default function InstructorShell() {
  return (
    <main className="page instructor">
      <header className="page-head">
        <div>
          <h1>Instructor</h1>
          <p className="muted">Build games from textbook sections and manage the library.</p>
        </div>
        <Link className="page-head-link" to="/">
          Student view
        </Link>
      </header>
      <nav className="tabs" aria-label="Instructor">
        {NAV.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => `tab${isActive ? " on" : ""}`}>
            {item.label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </main>
  );
}

/** Placeholder for instructor pages that later steps build. */
export function ComingSoon({ title, step }: { title: string; step: string }) {
  return (
    <section className="panel">
      <h2>{title}</h2>
      <p className="muted">This page arrives in {step} of the development plan.</p>
    </section>
  );
}
