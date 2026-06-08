import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { NavBar } from "@/components/NavBar";
import { ApiStatusPanel } from "@/components/ApiStatusPanel";
import { PrivacyPage } from "@/components/PrivacyPage";
import { SafetyPage } from "@/components/SafetyPage";
import { TechnicalPage } from "@/components/TechnicalPage";
import { Workbench, type WorkbenchTab } from "@/components/Workbench";

const legacyTabs: Record<string, WorkbenchTab> = {
  "/results": "results",
  "/label": "labels",
  "/literature": "literature",
  "/brief": "brief"
};

export default function App() {
  return (
    <div className="app-shell">
      <NavBar />
      <main className="mx-auto flex w-full max-w-[1440px] flex-col gap-5 px-4 py-5 sm:px-6 lg:px-8">
        <Routes>
          <Route path="/" element={<Workbench />} />
          <Route path="/privacy" element={<PrivacyPage />} />
          <Route path="/safety" element={<SafetyPage />} />
          <Route path="/technical" element={<TechnicalPage />} />
          <Route path="/debug" element={<ApiStatusPanel />} />
          <Route path="/results" element={<LegacyWorkbenchRedirect />} />
          <Route path="/label" element={<LegacyWorkbenchRedirect />} />
          <Route path="/literature" element={<LegacyWorkbenchRedirect />} />
          <Route path="/brief" element={<LegacyWorkbenchRedirect />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}

function LegacyWorkbenchRedirect() {
  const location = useLocation();
  const params = new URLSearchParams(location.search);
  params.set("tab", legacyTabs[location.pathname] ?? "results");
  return <Navigate to={`/?${params.toString()}`} replace />;
}
