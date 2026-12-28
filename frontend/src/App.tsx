import { useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useEffect, useRef } from "react";
import { Navigate, Route, Routes } from "react-router";
import { useSession } from "./api/client";
import { Shell } from "./components/Shell";
import { Loading } from "./components/ui";
import { Adaptability } from "./screens/Adaptability";
import { Concepts } from "./screens/Concepts";
import { Dashboard } from "./screens/Dashboard";
import { DrawingReview } from "./screens/DrawingReview";
import { Drawings } from "./screens/Drawings";
import { ExportCentre } from "./screens/ExportCentre";
import { Geometry } from "./screens/Geometry";
import { Heights } from "./screens/Heights";
import { Login } from "./screens/Login";
import { Orientation } from "./screens/Orientation";
import { Renders } from "./screens/Renders";
import { ProjectSettings } from "./screens/ProjectSettings";

// The 3D screens carry three.js, so they load only when opened.
const ModelScreen = lazy(() => import("./screens/ModelScreen").then((m) => ({ default: m.ModelScreen })));
const Materials = lazy(() => import("./screens/Materials").then((m) => ({ default: m.Materials })));
const Changes = lazy(() => import("./screens/Changes").then((m) => ({ default: m.Changes })));

export function App() {
  const token = useSession((s) => s.token);
  const client = useQueryClient();
  // Signing out drops everything that was loaded for that person.
  const before = useRef(token);
  useEffect(() => { if (before.current && !token) client.clear(); before.current = token; }, [token, client]);
  if (!token) return <Login />;
  return (
    <Suspense fallback={<div className="p-8"><Loading /></div>}>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/projects/:projectId" element={<Shell />}>
          <Route index element={<Navigate to="drawings" replace />} />
          <Route path="drawings" element={<Drawings />} />
          <Route path="review" element={<DrawingReview />} />
          <Route path="geometry" element={<Geometry />} />
          <Route path="orientation" element={<Orientation />} />
          <Route path="heights" element={<Heights />} />
          <Route path="concepts" element={<Concepts />} />
          <Route path="adaptability" element={<Adaptability />} />
          <Route path="model" element={<ModelScreen />} />
          <Route path="materials" element={<Materials />} />
          <Route path="changes" element={<Changes />} />
          <Route path="renders" element={<Renders />} />
          <Route path="export" element={<ExportCentre />} />
          <Route path="settings" element={<ProjectSettings />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
