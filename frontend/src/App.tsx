import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./lib/auth";
import { Shell } from "./components/Shell";
import { Login } from "./pages/Login";
import { Landing } from "./pages/Landing";
import { Inbox } from "./pages/Inbox";
import { WorkPage } from "./pages/Work";
import { TracePage } from "./pages/Trace";
import { ChangeDetail } from "./pages/ChangeDetail";
import { ReviewPage } from "./pages/Review";
import { ReleasePage } from "./pages/Release";
import { RulesPage } from "./pages/Rules";
import { AuditPage } from "./pages/Audit";
import { Skeleton } from "./components/ui";

function Protected() {
  const { me, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <div className="page"><Skeleton h={24} w={200} /></div>;
  if (!me) return loc.pathname === "/" ? <Navigate to="/welcome" replace /> : <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />;   // a first visit to the front door lands on the explanation, deep links still go to sign-in
  return <Shell />;
}

export function App() {
  return (
    <Routes>
      <Route path="/welcome" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route element={<Protected />}>
        <Route index element={<WorkPage />} />
        <Route path="changes" element={<Inbox />} />
        <Route path="changes/:id" element={<ChangeDetail />} />
        <Route path="reviews/:id" element={<ReviewPage />} />
        <Route path="releases/:id" element={<ReleasePage />} />
        <Route path="versions/:id/trace" element={<TracePage />} />
        <Route path="rules" element={<RulesPage />} />
        <Route path="audit" element={<AuditPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
