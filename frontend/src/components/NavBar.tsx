import { NavLink } from "react-router-dom";
import { Activity, FileSearch, HeartPulse, ShieldCheck, Stethoscope, Workflow } from "lucide-react";

const links = [
  { href: "/", label: "Workbench", icon: FileSearch },
  { href: "/technical", label: "Technical", icon: Workflow },
  { href: "/safety", label: "Safety", icon: HeartPulse },
  { href: "/privacy", label: "Privacy", icon: ShieldCheck },
  { href: "/debug", label: "Debug", icon: Activity }
];

export function NavBar() {
  return (
    <header className="top-nav">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-3 sm:px-6 lg:flex-row lg:items-center lg:justify-between lg:px-8">
        <NavLink to="/" className="flex items-center gap-3 font-semibold">
          <span className="brand-mark">
            <Stethoscope className="h-5 w-5" aria-hidden="true" />
          </span>
          <span className="grid">
            <span>Public Drug Adverse Event RAG</span>
            <span className="text-xs font-medium text-muted-foreground">No-PHI public safety intelligence</span>
          </span>
        </NavLink>
        <nav className="flex flex-wrap gap-2">
          {links.map(({ href, label, icon: Icon }) => (
            <NavLink
              key={href}
              to={href}
              className={({ isActive }) =>
                cnNav("nav-pill inline-flex h-9 items-center gap-2 rounded-md px-3 text-sm font-medium", isActive)
              }
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>
      </div>
    </header>
  );
}

function cnNav(base: string, isActive: boolean) {
  return `${base} ${isActive ? "is-active text-foreground" : "text-muted-foreground hover:text-foreground"}`;
}
