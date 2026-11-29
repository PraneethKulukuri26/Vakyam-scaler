import { useState } from "react";
import {
  ClipboardList,
  FolderOpen,
  Globe2,
  Home,
  LogOut,
  Menu,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { getLanguageDisplay } from "../../data/onboardingQuestions";
import { useAuth } from "../../hooks/useAuth";
import { VakyamLogo } from "../illustrations/VakyamLogo";
import { Container } from "../layout/Container";
import { Button } from "../ui/Button";

const PUBLIC_NAV_LINKS = [
  { label: "What you can do", hash: "#features" },
  { label: "How it works", hash: "#how-it-works" },
  { label: "Languages", hash: "#languages" },
  { label: "Why trust it", hash: "#trust" },
];

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "V";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
}

export function Navbar() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { user, signOut } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const handleAnchorClick = (hash: string) => {
    setMobileOpen(false);
    if (location.pathname !== "/") {
      navigate(`/${hash}`);
      return;
    }
    const target = document.querySelector(hash);
    if (target) {
      target.scrollIntoView({ behavior: "smooth" });
    }
  };

  const handleSignOut = async () => {
    setMobileOpen(false);
    await signOut();
    navigate("/", { replace: true });
  };

  if (user) {
    const homeRoute = user.onboarding_completed ? "/workspace" : "/onboarding";
    const userNavItems = [
      ...(user.onboarding_completed
        ? [
            { label: "Workspaces", to: "/workspace", icon: FolderOpen },
            { label: "Forms", to: "/forms", icon: ClipboardList },
          ]
        : []),
      {
        label: user.onboarding_completed ? "Settings" : "Finish Setup",
        to: "/onboarding",
        icon: SlidersHorizontal,
      },
      { label: "Overview", to: "/", icon: Home },
    ];

    return (
      <header className="sticky top-0 z-50 border-b border-earth-200/90 bg-white ">
        <Container>
          <div className="flex h-16 items-center justify-between gap-3">
            <div className="flex shrink-0 items-center gap-3">
              <Link
                to={homeRoute}
                onClick={() => setMobileOpen(false)}
                className="shrink-0 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
                aria-label="Vakyam User Workspace"
              >
                <VakyamLogo />
              </Link>
            </div>

            <nav className="hidden items-center gap-1 lg:flex" aria-label="User navigation">
              {userNavItems.map((item) => {
                const Icon = item.icon;
                const isActive =
                  item.to === "/workspace"
                    ? location.pathname === "/workspace" || location.pathname.startsWith("/workspace/")
                    : location.pathname === item.to;
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 ${
 isActive
                        ? "bg-brand-50 text-brand-900"
                        : "text-earth-500 hover:bg-earth-100/80 hover:text-earth-900"
                    }`}
                  >
                    <Icon className={`h-4 w-4 ${isActive ? "text-brand-600" : ""}`} />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>

            <div className="hidden min-w-0 items-center gap-2.5 lg:flex">
              <div
                className="flex min-w-0 items-center gap-2 rounded-full border border-earth-200 bg-earth-50 p-1 xl:pr-3"
                title={user.display_name}
              >
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-600 text-xs font-bold text-white">
                  {getInitials(user.display_name)}
                </span>
                <div className="hidden min-w-0 items-center gap-2 text-xs xl:flex">
                  <span className="max-w-32 truncate whitespace-nowrap font-semibold text-earth-900">
                    {user.display_name}
                  </span>
                  {user.dictionary && (
                    <span className="indic-script hidden shrink-0 items-center gap-1 whitespace-nowrap rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-900 2xl:inline-flex">
                      <Globe2 className="h-3 w-3 shrink-0 text-brand-600" />
                      {getLanguageDisplay(user.dictionary.primary_language)}
                    </span>
                  )}
                </div>
              </div>

              <Button
                size="sm"
                variant="secondary"
                onClick={handleSignOut}
                className="shrink-0 whitespace-nowrap"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </Button>
            </div>

            <button
              type="button"
              className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-earth-200 bg-white text-earth-900 lg:hidden focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
              onClick={() => setMobileOpen((prev) => !prev)}
              aria-expanded={mobileOpen}
              aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </Container>

        {mobileOpen && (
          <div className="border-t border-earth-200 bg-white px-4 py-4 lg:hidden">
            <div className="mb-3 flex items-center gap-3 rounded-xl border border-earth-200 bg-earth-50 p-3">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-600 text-xs font-bold text-white">
                {getInitials(user.display_name)}
              </span>
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-earth-900">
                  {user.display_name}
                </p>
                <p className="truncate text-xs text-earth-500">{user.identifier}</p>
              </div>
            </div>

            <nav className="flex flex-col gap-1" aria-label="User mobile navigation">
              {userNavItems.map((item) => {
                const Icon = item.icon;
                const isActive =
                  item.to === "/workspace"
                    ? location.pathname === "/workspace" || location.pathname.startsWith("/workspace/")
                    : location.pathname === item.to;
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    onClick={() => setMobileOpen(false)}
                    className={`flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium ${
 isActive
                        ? "bg-brand-50 text-brand-900"
                        : "text-earth-900 hover:bg-earth-50"
                    }`}
                  >
                    <Icon className="h-4 w-4 text-brand-600" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}

              <div className="mt-3 border-t border-earth-200 pt-3">
                <Button variant="secondary" className="w-full" onClick={handleSignOut}>
                  <LogOut className="h-4 w-4" />
                  Sign out
                </Button>
              </div>
            </nav>
          </div>
        )}
      </header>
    );
  }

  return (
    <header className="sticky top-0 z-50 border-b border-earth-200/80 bg-earth-50 ">
      <Container>
        <div className="flex h-16 items-center justify-between gap-4">
          <Link
            to="/"
            onClick={() => {
              setMobileOpen(false);
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
            className="rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
            aria-label="Vakyam Home"
          >
            <VakyamLogo />
          </Link>

          <nav className="hidden items-center gap-1 lg:flex" aria-label="Main navigation">
            {PUBLIC_NAV_LINKS.map((item) => (
              <a
                key={item.hash}
                href={`/${item.hash}`}
                onClick={(e) => {
                  e.preventDefault();
                  handleAnchorClick(item.hash);
                }}
                className="whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium text-earth-500 transition-colors hover:bg-earth-100/80 hover:text-earth-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
              >
                {item.label}
              </a>
            ))}
          </nav>

          <div className="hidden items-center gap-2.5 lg:flex">
            <Button size="sm" variant="secondary" to="/login" className="whitespace-nowrap">
              Sign in
            </Button>
            <Button
              size="sm"
              className="whitespace-nowrap"
              href="/#platform"
              onClick={(e) => {
                e.preventDefault();
                handleAnchorClick("#platform");
              }}
            >
              Explore Vakyam
            </Button>
          </div>

          <button
            type="button"
            className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-earth-200 bg-white text-earth-900 lg:hidden focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-expanded={mobileOpen}
            aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </Container>

      {mobileOpen && (
        <div className="border-t border-earth-200 bg-white px-4 py-4 lg:hidden">
          <nav className="flex flex-col gap-1" aria-label="Mobile navigation">
            {PUBLIC_NAV_LINKS.map((item) => (
              <a
                key={item.hash}
                href={`/${item.hash}`}
                onClick={(e) => {
                  e.preventDefault();
                  handleAnchorClick(item.hash);
                }}
                className="rounded-lg px-3 py-2.5 text-sm font-medium text-earth-900 hover:bg-earth-50"
              >
                {item.label}
              </a>
            ))}
            <div className="mt-3 flex flex-col gap-2 border-t border-earth-200 pt-3">
              <Button
                variant="secondary"
                className="w-full"
                to="/login"
                onClick={() => setMobileOpen(false)}
              >
                Sign in
              </Button>
              <Button
                className="w-full"
                href="/#platform"
                onClick={(e) => {
                  e.preventDefault();
                  handleAnchorClick("#platform");
                }}
              >
                Explore Vakyam
              </Button>
            </div>
          </nav>
        </div>
      )}
    </header>
  );
}
