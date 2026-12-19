import React, { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  AlertTriangle,
  Bell,
  CalendarDays,
  CheckSquare,
  FileBarChart2,
  LayoutDashboard,
  LogOut,
  Menu,
  Mic,
  PhoneCall,
  RefreshCw,
  Settings,
  ShieldCheck,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { apiRequest } from "@/lib/api";
import { cn } from "@/lib/utils";
import { BrandLogo } from "../shared/BrandLogo";
import { LanguageToggle } from "../shared/LanguageToggle";
import { VoiceAssistantModal } from "../shared/VoiceAssistantModal";
import { EmergencyModal } from "../emergency/EmergencyModal";

export function AppShell({ children }: { children: React.ReactNode }) {
  const { t } = useTranslation();
  const { user, logout, unreadCount, triggerRefresh } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [emergencyOpen, setEmergencyOpen] = useState(false);

  const role = user?.role || "family";

  const navItems = [
    {
      to: "/app",
      icon: LayoutDashboard,
      label: t("nav.overview"),
      roles: ["family", "neighbour", "caregiver", "doctor", "admin"],
      end: true,
    },
    {
      to: "/app/tasks",
      icon: CheckSquare,
      label: t("nav.tasks"),
      roles: ["family", "neighbour", "caregiver", "admin"],
    },
    {
      to: "/app/alerts",
      icon: AlertTriangle,
      label: t("nav.alerts"),
      roles: ["family", "caregiver", "admin"],
    },
    {
      to: "/app/intelligence",
      icon: Sparkles,
      label: t("nav.intelligence"),
      roles: ["family", "doctor", "admin"],
    },
    {
      to: "/app/appointments",
      icon: CalendarDays,
      label: t("nav.appointments"),
      roles: ["family", "doctor", "admin"],
    },
    {
      to: "/app/emergency",
      icon: PhoneCall,
      label: t("nav.emergency"),
      roles: ["family", "caregiver", "doctor", "admin"],
    },
    {
      to: "/app/members",
      icon: Users,
      label: t("nav.members"),
      roles: ["family", "admin"],
    },
    {
      to: "/app/reports",
      icon: FileBarChart2,
      label: t("nav.reports"),
      roles: ["family", "doctor", "admin"],
    },
    {
      to: "/app/privacy",
      icon: ShieldCheck,
      label: t("nav.privacy"),
      roles: ["family", "admin"],
    },
    {
      to: "/app/settings",
      icon: Settings,
      label: t("nav.settings"),
      roles: ["family", "neighbour", "caregiver", "doctor", "admin"],
    },
  ].filter((item) => item.roles.includes(role));

  const handleResetDemo = async () => {
    setResetting(true);
    try {
      await apiRequest("/api/demo/reset", { method: "POST" });
      showToast("Demo data reset to initial Nagpur scenario.", "success");
      // Re-login to preserve valid user id after DB reset
      logout();
      navigate("/login");
    } catch (e: any) {
      showToast(e.message, "error");
    } finally {
      setResetting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F7F8F6] flex">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/30 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 w-64 bg-white border-r border-[#E1E6E2] flex flex-col transition-transform lg:translate-x-0 lg:static",
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex items-center justify-between px-5 h-16 border-b border-[#E1E6E2]">
          <div className="flex items-center gap-2.5">
            <BrandLogo size={32} />
            <div className="leading-tight">
              <div className="font-bold text-sm text-[#174C43]">{t("brand")}</div>
              <div className="text-[10px] font-medium text-[#74817C] uppercase tracking-wider">
                {t(`roles.${role}`)}
              </div>
            </div>
          </div>
          <button
            className="lg:hidden p-1 text-[#52605B]"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-[#E8F0EB] text-[#174C43] font-semibold"
                      : "text-[#52605B] hover:bg-[#F7F8F6] hover:text-[#202B29]"
                  )
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3 border-t border-[#E1E6E2] space-y-2">
          <div className="rounded-xl bg-[#F7F8F6] border border-[#E1E6E2] px-3 py-2.5">
            <div className="text-xs font-semibold text-[#202B29] truncate">{user?.full_name}</div>
            <div className="text-[11px] text-[#74817C] truncate">{user?.email}</div>
          </div>
          <button
            type="button"
            onClick={handleResetDemo}
            disabled={resetting}
            className="w-full flex items-center justify-center gap-2 rounded-xl border border-[#D4DCD7] bg-white px-3 py-2 text-xs font-semibold text-[#52605B] hover:bg-[#F7F8F6]"
          >
            <RefreshCw className={cn("w-3.5 h-3.5", resetting && "animate-spin")} />
            {t("nav.resetDemo")}
          </button>
          <button
            type="button"
            onClick={() => {
              logout();
              navigate("/login");
            }}
            className="w-full flex items-center justify-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold text-[#B42318] hover:bg-[#FEF3F2]"
          >
            <LogOut className="w-3.5 h-3.5" />
            {t("nav.logout")}
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 h-16 bg-white/95 backdrop-blur border-b border-[#E1E6E2] px-4 lg:px-8 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              className="lg:hidden p-2 rounded-xl border border-[#E1E6E2] text-[#202B29]"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <span className="hidden sm:inline-flex items-center rounded-full bg-[#E8F0EB] border border-[#C5D8CD] px-3 py-1 text-[11px] font-semibold text-[#174C43]">
              {t("common.demoLabel")} · Nagpur
            </span>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setAssistantOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#174C43] px-3.5 py-2 text-xs font-bold text-white hover:bg-[#103730]"
              title="Open Care Assistant"
            >
              <Mic className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">{t("voice.title")}</span>
            </button>
            <LanguageToggle />
            <button
              type="button"
              onClick={() => triggerRefresh()}
              className="relative inline-flex items-center justify-center w-9 h-9 rounded-xl border border-[#E1E6E2] bg-white text-[#52605B] hover:bg-[#F7F8F6]"
              title="Refresh data"
            >
              <Bell className="w-4 h-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#B42318] px-1 text-[10px] font-bold text-white">
                  {unreadCount}
                </span>
              )}
            </button>
            <button
              type="button"
              onClick={() => navigate("/login")}
              className="hidden md:inline-flex items-center rounded-xl border border-[#D4DCD7] px-3 py-1.5 text-xs font-semibold text-[#174C43] hover:bg-[#E8F0EB]"
            >
              {t("nav.switchRole", { defaultValue: "Switch Role" })}
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8 max-w-7xl w-full mx-auto">{children}</main>
      </div>

      <VoiceAssistantModal
        open={assistantOpen}
        onClose={() => setAssistantOpen(false)}
        onAction={(action) => {
          if (action === "open_emergency_modal") {
            setAssistantOpen(false);
            setEmergencyOpen(true);
          } else if (action === "navigate_appointments") {
            setAssistantOpen(false);
            navigate("/app/appointments");
          } else if (action === "navigate_tasks") {
            setAssistantOpen(false);
            navigate("/app/tasks");
          }
        }}
      />
      <EmergencyModal open={emergencyOpen} onClose={() => setEmergencyOpen(false)} />
    </div>
  );
}
