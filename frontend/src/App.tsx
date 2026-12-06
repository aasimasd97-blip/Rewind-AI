import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "./layouts/AppLayout";
import { DashboardPage } from "./pages/DashboardPage";
import { LiveInvestigationPage } from "./pages/LiveInvestigationPage";
import { NewInvestigationPage } from "./pages/NewInvestigationPage";
import { ProjectWorkspacePage } from "./pages/ProjectWorkspacePage";
import { RecoveryApprovalPage } from "./pages/RecoveryApprovalPage";
import { RecoveryHistoryPage } from "./pages/RecoveryHistoryPage";
import { RecoveryLaboratoryPage } from "./pages/RecoveryLaboratoryPage";
import { RecoveryMemoryPage } from "./pages/RecoveryMemoryPage";
import { SettingsPage } from "./pages/SettingsPage";

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/workspace" element={<ProjectWorkspacePage />} />
          <Route path="/investigations/new" element={<NewInvestigationPage />} />
          <Route path="/investigations/live" element={<LiveInvestigationPage />} />
          <Route path="/laboratory" element={<RecoveryLaboratoryPage />} />
          <Route path="/approval" element={<RecoveryApprovalPage />} />
          <Route path="/history" element={<RecoveryHistoryPage />} />
          <Route path="/memory" element={<RecoveryMemoryPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
};

export default App;
