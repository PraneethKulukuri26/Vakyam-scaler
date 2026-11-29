import { useEffect, useState, type FormEvent } from "react";
import {
  AlertCircle,
  ArrowRight,
  FolderPlus,
  Layers,
  Loader2,
  LogOut,
  Plus,
  SlidersHorizontal,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { VoiceBars } from "../components/illustrations/VoiceBars";
import { Container } from "../components/layout/Container";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { getLanguageDisplay, getWorkDomainLabel } from "../data/onboardingQuestions";
import { useAuth } from "../hooks/useAuth";
import { ApiError } from "../services/authApi";
import type { WorkspaceItem } from "../types/auth";

const WORKSPACE_VISUAL_GALLERY = [
  {
    src: "/images/indian-market-bright.jpg",
    alt: "Bright Indian vegetable and flower stall decorated with saffron, white, and green flags",
    title: "Shop & Market",
    caption: "Counter & billings",
    imgPos: "object-center",
  },
  {
    src: "/images/indian-tailor-real.jpg",
    alt: "Indian artisan working hands-busy at a tailoring machine in a local workshop",
    title: "Workshop & Craft",
    caption: "Job notes & repairs",
    imgPos: "object-top",
  },
  {
    src: "/images/indian-warli-art.jpg",
    alt: "Traditional Warli tribal artwork depicting Indian community life around concentric music rings",
    title: "Indian Folk Heritage",
    caption: "Every community voice",
    imgPos: "object-center",
  },
];

const QUICK_WORKSPACE_IDEAS = ["Main Shop", "Workshop Bay", "Daily Notes", "Clinic Desk"];

function formatShortDate(iso: string): string {
  try {
    return new Date(iso).toLocaleDateString("en-IN", {
      day: "numeric",
      month: "short",
      year: "numeric",
    });
  } catch {
    return "";
  }
}

export function WorkspacePage() {
  const { user, isRestoring, fetchWorkspaces, createWorkspace, signOut } = useAuth();
  const navigate = useNavigate();

  const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
  const [loadingWorkspaces, setLoadingWorkspaces] = useState(true);
  const [loadError, setLoadError] = useState("");

  const [workspaceName, setWorkspaceName] = useState("");
  const [createError, setCreateError] = useState("");
  const [isCreating, setIsCreating] = useState(false);

  useEffect(() => {
    if (isRestoring) return;
    if (!user) {
      navigate("/login", { replace: true });
      return;
    }
    if (!user.onboarding_completed || !user.dictionary) {
      navigate("/onboarding", { replace: true });
      return;
    }

    let active = true;
    setLoadingWorkspaces(true);
    fetchWorkspaces()
      .then((list) => {
        if (active) {
          setWorkspaces(list);
          setLoadError("");
        }
      })
      .catch((err) => {
        if (active) {
          setLoadError(
            err instanceof ApiError ? err.message : "Could not load your workspaces.",
          );
        }
      })
      .finally(() => {
        if (active) setLoadingWorkspaces(false);
      });

    return () => {
      active = false;
    };
  }, [user, isRestoring, fetchWorkspaces, navigate]);

  if (isRestoring || !user || !user.dictionary) return null;

  const dict = user.dictionary;

  const handleCreateWorkspace = async (e: FormEvent) => {
    e.preventDefault();
    setCreateError("");
    const cleaned = workspaceName.trim();
    if (!cleaned) {
      setCreateError("Please give your workspace a short name.");
      return;
    }
    if (cleaned.length < 2) {
      setCreateError("Workspace name should be at least 2 characters.");
      return;
    }

    setIsCreating(true);
    try {
      const created = await createWorkspace(cleaned);
      setWorkspaces((prev) => [created, ...prev]);
      setWorkspaceName("");
      navigate(`/workspace/${created.id}`);
    } catch (err) {
      setCreateError(
        err instanceof ApiError ? err.message : "Could not create workspace right now.",
      );
    } finally {
      setIsCreating(false);
    }
  };

  const handleSignOut = async () => {
    await signOut();
    navigate("/", { replace: true });
  };

  return (
    <main className="bg-earth-50 py-8 sm:py-12">
      <Container>
        <div className="flex flex-col justify-between gap-4 rounded-2xl border border-earth-200 bg-white px-6 py-5 sm:flex-row sm:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="indigo">{getWorkDomainLabel(dict.work_domain)}</Badge>
              <span className="indic-script text-xs font-medium text-earth-500">
                {getLanguageDisplay(dict.primary_language)}
              </span>
            </div>
            <h1 className="mt-1.5 text-2xl font-bold text-earth-900 sm:text-3xl">
              Welcome, {user.display_name}
            </h1>
          </div>

          {/* The top bar already has these on large screens; keep them here for phones. */}
          <div className="flex flex-wrap items-center gap-2.5 lg:hidden">
            <Button variant="secondary" size="sm" to="/onboarding">
              <SlidersHorizontal className="h-3.5 w-3.5 text-brand-600" />
              Settings
            </Button>
            <Button variant="ghost" size="sm" onClick={handleSignOut}>
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </Button>
          </div>
        </div>

        <section className="mt-8">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl border border-earth-200 bg-white text-brand-600">
                <Layers className="h-4.5 w-4.5" />
              </span>
              <h2 className="text-xl font-bold text-earth-900">Your Workspaces</h2>
            </div>
            <Badge tone="neutral">
              {loadingWorkspaces
                ? "Loading..."
                : `${workspaces.length} ${workspaces.length === 1 ? "workspace" : "workspaces"}`}
            </Badge>
          </div>

          {loadError && (
            <div
              role="alert"
              className="mt-4 flex items-start gap-2 rounded-xl border border-sindoor-200 bg-sindoor-50 px-4 py-3 text-xs font-medium text-sindoor-700"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{loadError}</span>
            </div>
          )}

          {loadingWorkspaces ? (
            <div className="mt-5 flex items-center gap-2 rounded-2xl border border-earth-200 bg-white p-8 text-sm text-earth-500">
              <Loader2 className="h-4 w-4 animate-spin text-brand-600" />
              <span>Loading your workspaces...</span>
            </div>
          ) : workspaces.length > 0 ? (
            <div className="mt-5 space-y-5">
              {/* Quick, lightweight one-line creation bar when workspaces exist */}
              <form
                onSubmit={handleCreateWorkspace}
                className="rounded-2xl border border-earth-200 bg-white p-4 sm:p-5"
              >
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                  <div className="relative flex-1">
                    <label htmlFor="ws-quick-name" className="sr-only">
                      New workspace name
                    </label>
                    <input
                      id="ws-quick-name"
                      type="text"
                      value={workspaceName}
                      onChange={(e) => {
                        setWorkspaceName(e.target.value);
                        if (createError) setCreateError("");
                      }}
                      placeholder="Create another workspace — type a name (e.g. Madhapur Counter)"
                      maxLength={60}
                      className="h-10 w-full rounded-xl border border-earth-200 bg-earth-50 px-3.5 text-sm text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-brand-100"
                    />
                  </div>
                  <Button type="submit" size="md" disabled={isCreating} className="shrink-0">
                    {isCreating ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Plus className="h-4 w-4" />
                    )}
                    <span>{isCreating ? "Creating..." : "Create Workspace"}</span>
                  </Button>
                </div>
                {createError && (
                  <p role="alert" className="mt-2 text-xs font-medium text-sindoor-600">
                    {createError}
                  </p>
                )}
              </form>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {workspaces.map((ws) => (
                  <button
                    key={ws.id}
                    type="button"
                    onClick={() => navigate(`/workspace/${ws.id}`)}
                    className="group flex flex-col justify-between rounded-2xl border border-earth-200 bg-white p-5 text-left transition-all hover:-translate-y-0.5 hover:border-brand-600 hover: focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                          <Layers className="h-4.5 w-4.5" />
                        </span>
                        <Badge tone="neutral">
                          {ws.purpose ? ws.purpose : "Ready to open"}
                        </Badge>
                      </div>
                      <h3 className="mt-4 text-lg font-bold text-earth-900 group-hover:text-brand-900">
                        {ws.name}
                      </h3>
                      <p className="mt-1 text-xs text-earth-500">
                        Created {formatShortDate(ws.created_at)}
                      </p>
                    </div>

                    <div className="mt-5 flex items-center justify-between border-t border-earth-100 pt-3 text-xs font-semibold text-brand-600">
                      <span>Open workspace</span>
                      <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                    </div>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="mt-5 space-y-6">
              <div className="grid grid-cols-1 items-center gap-6 rounded-2xl border border-earth-200 bg-white p-6 md:grid-cols-12 sm:p-8">
                <div className="md:col-span-7">
                  <Badge tone="indigo" className="mb-3">
                    <FolderPlus className="h-3 w-3" />
                    Start here
                  </Badge>
                  <h3 className="text-2xl font-bold text-earth-900">No workspaces yet</h3>
                  <p className="mt-1.5 text-sm text-earth-500">
                    Name your first workspace to begin — we&apos;ll customize it later.
                  </p>

                  <form onSubmit={handleCreateWorkspace} className="mt-5 space-y-3">
                    <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center">
                      <label htmlFor="ws-first-name" className="sr-only">
                        Workspace name
                      </label>
                      <input
                        id="ws-first-name"
                        type="text"
                        value={workspaceName}
                        onChange={(e) => {
                          setWorkspaceName(e.target.value);
                          if (createError) setCreateError("");
                        }}
                        placeholder="Enter workspace name (e.g. Kalyan Store)"
                        maxLength={60}
                        className="h-11 flex-1 rounded-xl border border-earth-200 bg-earth-50 px-3.5 text-sm text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-brand-100"
                      />
                      <Button type="submit" size="md" disabled={isCreating} className="h-11 shrink-0">
                        {isCreating ? (
                          <Loader2 className="h-4 w-4 animate-spin" />
                        ) : (
                          <Plus className="h-4 w-4" />
                        )}
                        <span>{isCreating ? "Creating..." : "Create Workspace"}</span>
                      </Button>
                    </div>

                    {createError && (
                      <p role="alert" className="text-xs font-medium text-sindoor-600">
                        {createError}
                      </p>
                    )}

                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                      <span className="text-[11px] font-medium text-earth-500">Quick picks:</span>
                      {QUICK_WORKSPACE_IDEAS.map((idea) => (
                        <button
                          key={idea}
                          type="button"
                          onClick={() => {
                            setWorkspaceName(idea);
                            setCreateError("");
                          }}
                          className="rounded-full border border-earth-200 bg-earth-50 px-2.5 py-1 text-[11px] font-medium text-brand-900 transition-colors hover:border-brand-300 hover:bg-brand-50"
                        >
                          {idea}
                        </button>
                      ))}
                    </div>
                  </form>
                </div>

                <div className="flex justify-center md:col-span-5 md:justify-end">
                  <div className="overflow-hidden rounded-2xl border border-brand-100 bg-brand-50 p-2 shadow-xs">
                    <VoiceBars size="lg" className="w-56 px-4" />
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
                {WORKSPACE_VISUAL_GALLERY.map((item) => (
                  <figure
                    key={item.title}
                    className="group overflow-hidden rounded-2xl border border-earth-200 bg-white transition-all hover:-translate-y-0.5 hover:border-brand-200"
                  >
                    <div className="aspect-video w-full overflow-hidden bg-brand-50">
                      <img
                        src={item.src}
                        alt={item.alt}
                        className={`h-full w-full object-cover ${item.imgPos} transition-transform duration-500 group-hover:scale-[1.03]`}
                      />
                    </div>
                    <figcaption className="flex items-center justify-between gap-2 px-4 py-3">
                      <span className="text-sm font-bold text-earth-900">{item.title}</span>
                      <span className="text-xs text-earth-500">{item.caption}</span>
                    </figcaption>
                  </figure>
                ))}
              </div>
            </div>
          )}
        </section>
      </Container>
    </main>
  );
}
