import { useEffect, type ReactNode } from "react";
import { MotionConfig } from "framer-motion";
import { ArrowLeft, Code2, Mail, ShieldCheck } from "lucide-react";
import { BrowserRouter, Route, Routes, useLocation } from "react-router-dom";
import { Container } from "../components/layout/Container";
import { Footer } from "../components/layout/Footer";
import { Navbar } from "../components/navigation/Navbar";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { AuthProvider } from "../context/AuthContext";
import { LoginPage } from "../pages/LoginPage";
import { OnboardingPage } from "../pages/OnboardingPage";
import { WorkspaceDetailPage } from "../pages/WorkspaceDetailPage";
import { FormsLibraryPage } from "../pages/FormsLibraryPage";
import { PublicKhataPage } from "../pages/PublicKhataPage";
import { WorkspacePage } from "../pages/WorkspacePage";
import { HomeHero } from "../sections/home/HomeHero";
import {
  HomeCTA,
  HomeFeatures,
  HomeLanguages,
  HomeSteps,
  HomeTrust,
} from "../sections/home/HomeSections";

function ScrollHandler() {
  const { pathname, hash } = useLocation();

  useEffect(() => {
    if (hash) {
      const target = document.querySelector(hash);
      if (target) {
        target.scrollIntoView({ behavior: "smooth" });
        return;
      }
    }
    window.scrollTo({ top: 0 });
  }, [pathname, hash]);

  return null;
}

function LandingPage() {
  return (
    <main>
      <HomeHero />
      <HomeFeatures />
      <HomeSteps />
      <HomeLanguages />
      <HomeTrust />
      <HomeCTA />
    </main>
  );
}

function DocsPlaceholderPage() {
  return (
    <main className="py-16 sm:py-24">
      <Container className="max-w-3xl">
        <Badge tone="indigo" className="mb-4">
          Developer Integration Guide (Preview)
        </Badge>
        <h1 className="text-3xl font-bold text-earth-900 sm:text-4xl">
          Vakyam Developer Integration
        </h1>
        <p className="mt-4 text-base leading-relaxed text-earth-500">
          Applications currently integrate speech processing via the synchronous Voice Engine REST
          endpoint <code className="font-mono text-brand-900">POST /api/v1/transcriptions</code>{" "}
          accepting <code className="font-mono">wav</code>, <code className="font-mono">mp3</code>,{" "}
          <code className="font-mono">m4a</code>, and <code className="font-mono">flac</code> audio
          clips up to 5 minutes long (longer clips are split at pauses automatically).
        </p>

        <div className="mt-8 space-y-4 rounded-2xl border border-earth-200 bg-white p-6">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-2 text-sm font-semibold text-earth-900">
              <Code2 className="h-4 w-4 text-brand-600" />
              Current &amp; Upcoming Capabilities
            </span>
            <Badge tone="planned">SDKs planned</Badge>
          </div>
          <ul className="space-y-2 text-sm text-earth-500">
            <li>
              <strong className="text-earth-900">Available:</strong> Multipart audio transcription,
              language hints, output mode selection, phrase-level segments, and API-key
              authentication.
            </li>
            <li>
              <strong className="text-earth-900">Planned:</strong> Configurable form-field mapping,
              application context profiles, custom workflow triggers, and language SDKs.
            </li>
          </ul>
        </div>

        <div className="mt-8">
          <Button to="/" variant="secondary">
            <ArrowLeft className="h-4 w-4" />
            Back to Vakyam Home
          </Button>
        </div>
      </Container>
    </main>
  );
}

function InfoPlaceholderPage({
  title,
  badge,
  body,
}: {
  title: string;
  badge: string;
  body: string;
}) {
  const Icon = title === "Contact Vakyam" ? Mail : ShieldCheck;
  return (
    <main className="py-16 sm:py-24">
      <Container className="max-w-2xl">
        <Badge tone="neutral" className="mb-4">
          {badge}
        </Badge>
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-earth-200 bg-white text-brand-600">
            <Icon className="h-5 w-5" />
          </span>
          <h1 className="text-3xl font-bold text-earth-900">{title}</h1>
        </div>
        <p className="mt-5 text-base leading-relaxed text-earth-500">{body}</p>
        <div className="mt-8">
          <Button to="/" variant="secondary">
            <ArrowLeft className="h-4 w-4" />
            Back to Vakyam Home
          </Button>
        </div>
      </Container>
    </main>
  );
}

/** Customer acknowledgement links (/k/...) show only the account: no app menus or footer. */
function HideOnPublicLink({ children }: { children: ReactNode }) {
  const location = useLocation();
  return location.pathname.startsWith("/k/") ? null : <>{children}</>;
}

export function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AuthProvider>
        <BrowserRouter>
          <ScrollHandler />
          <div className="flex min-h-screen flex-col bg-earth-50 text-earth-900">
            <HideOnPublicLink>
              <Navbar />
              <div aria-hidden="true" className="kolam-border-soft" />
            </HideOnPublicLink>
            <div className="flex-1">
              <Routes>
                <Route path="/" element={<LandingPage />} />
                <Route path="/login" element={<LoginPage />} />
                <Route path="/onboarding" element={<OnboardingPage />} />
                <Route path="/workspace" element={<WorkspacePage />} />
                <Route path="/workspace/:workspaceId" element={<WorkspaceDetailPage />} />
                <Route path="/forms" element={<FormsLibraryPage />} />
                <Route path="/k/:token" element={<PublicKhataPage />} />
                <Route path="/docs" element={<DocsPlaceholderPage />} />
                <Route
                  path="/contact"
                  element={
                    <InfoPlaceholderPage
                      title="Contact Vakyam"
                      badge="Information Placeholder"
                      body="Vakyam is currently in active product development. Contact channels and developer onboarding requests will be published here once public access opens."
                    />
                  }
                />
                <Route
                  path="/privacy"
                  element={
                    <InfoPlaceholderPage
                      title="Privacy Policy"
                      badge="Policy Placeholder"
                      body="Vakyam processes temporary audio streams strictly for handling requests without selling user voice data or logging spoken transcripts in production telemetry. Full legal privacy terms will be published prior to public launch."
                    />
                  }
                />
                <Route
                  path="/terms"
                  element={
                    <InfoPlaceholderPage
                      title="Terms of Use"
                      badge="Policy Placeholder"
                      body="Illustrative demonstrations and planned capabilities on this landing page represent Vakyam's product roadmap. Service-level terms will be finalized before general availability."
                    />
                  }
                />
                <Route path="*" element={<LandingPage />} />
              </Routes>
            </div>
            <HideOnPublicLink>
              <div aria-hidden="true" className="kolam-border" />
              <Footer />
            </HideOnPublicLink>
          </div>
        </BrowserRouter>
      </AuthProvider>
    </MotionConfig>
  );
}

export default App;
