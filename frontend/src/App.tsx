import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { ToastProvider } from "@/context/ToastContext";
import { AppShell } from "@/components/layout/AppShell";
import { ElderlyShell } from "@/components/layout/ElderlyShell";
import { LandingPage } from "@/pages/LandingPage";
import { LoginPage } from "@/pages/LoginPage";
import { ElderlyDashboard } from "@/pages/ElderlyDashboard";
import { ElderlyFamilyPage } from "@/pages/ElderlyFamilyPage";
import { ElderlyHelpPage } from "@/pages/ElderlyHelpPage";
import { FamilyDashboard } from "@/pages/FamilyDashboard";
import { CaregiverDashboard } from "@/pages/CaregiverDashboard";
import { DoctorDashboard } from "@/pages/DoctorDashboard";
import { TasksPage } from "@/pages/TasksPage";
import { AlertsPage } from "@/pages/AlertsPage";
import { CareIntelligencePage } from "@/pages/CareIntelligencePage";
import { EmergencyPage } from "@/pages/EmergencyPage";
import { AppointmentsPage } from "@/pages/AppointmentsPage";
import { MembersPage } from "@/pages/MembersPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { PrivacyAuditPage } from "@/pages/PrivacyAuditPage";
import { SettingsPage } from "@/pages/SettingsPage";

function RoleHome() {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (user.role === "elderly") return <ElderlyDashboard />;
  if (user.role === "neighbour" || user.role === "caregiver") return <CaregiverDashboard />;
  if (user.role === "doctor") return <DoctorDashboard />;
  return <FamilyDashboard />;
}

function ProtectedLayout({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F8F6] text-[#174C43] font-semibold">
        Loading The Care Circle...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (user.role === "elderly") {
    return <ElderlyShell>{children}</ElderlyShell>;
  }
  return <AppShell>{children}</AppShell>;
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/app"
              element={
                <ProtectedLayout>
                  <RoleHome />
                </ProtectedLayout>
              }
            />
            <Route
              path="/app/tasks"
              element={
                <ProtectedLayout>
                  <TasksPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/app/alerts"
              element={
                <ProtectedLayout>
                  <AlertsPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/app/intelligence"
              element={
                <ProtectedLayout>
                  <CareIntelligencePage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/app/emergency"
              element={
                <ProtectedLayout>
                  <EmergencyPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/app/appointments"
              element={
                <ProtectedLayout>
                  <AppointmentsPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/app/family"
              element={
                <ProtectedLayout>
                  <ElderlyFamilyPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/app/help"
              element={
                <ProtectedLayout>
                  <ElderlyHelpPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/app/members"
              element={
                <ProtectedLayout>
                  <MembersPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/app/reports"
              element={
                <ProtectedLayout>
                  <ReportsPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/app/privacy"
              element={
                <ProtectedLayout>
                  <PrivacyAuditPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/app/settings"
              element={
                <ProtectedLayout>
                  <SettingsPage />
                </ProtectedLayout>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  );
}
