import React, { createContext, useContext, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  AlertOctagon,
  CalendarDays,
  CheckSquare,
  HelpCircle,
  Home,
  LogOut,
  Mic,
  Users,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";
import { BrandLogo } from "../shared/BrandLogo";
import { LanguageToggle } from "../shared/LanguageToggle";
import { EmergencyModal } from "../emergency/EmergencyModal";
import { VoiceAssistantModal } from "../shared/VoiceAssistantModal";

interface ElderlyUIContextValue {
  openAssistant: (prompt?: string) => void;
  openEmergency: () => void;
}

const ElderlyUIContext = createContext<ElderlyUIContextValue>({
  openAssistant: () => {},
  openEmergency: () => {},
});

export function useElderlyUI() {
  return useContext(ElderlyUIContext);
}

export function ElderlyShell({ children }: { children: React.ReactNode }) {
  const { t, i18n } = useTranslation();
  const { logout } = useAuth();
  const navigate = useNavigate();
  const lang = i18n.language === "hi" ? "hi" : "en";

  const [assistantOpen, setAssistantOpen] = useState(false);
  const [assistantPrompt, setAssistantPrompt] = useState<string | undefined>(undefined);
  const [emergencyOpen, setEmergencyOpen] = useState(false);

  const openAssistant = (prompt?: string) => {
    setAssistantPrompt(prompt);
    setAssistantOpen(true);
  };

  const openEmergency = () => setEmergencyOpen(true);

  const handleVoiceAction = (action: string) => {
    if (action === "open_emergency_modal") {
      setAssistantOpen(false);
      setEmergencyOpen(true);
    } else if (action === "navigate_appointments") {
      setAssistantOpen(false);
      navigate("/app/appointments");
    } else if (action === "navigate_tasks") {
      setAssistantOpen(false);
      navigate("/app/tasks");
    } else if (action === "scroll_otp_section") {
      setAssistantOpen(false);
      navigate("/app#otp-inbox");
    }
  };

  // Exactly 5 calm, simple primary navigation items for elderly users
  const navItems = [
    { to: "/app", icon: Home, label: t("elderlyNav.home", { defaultValue: lang === "hi" ? "होम" : "Home" }), end: true },
    { to: "/app/tasks", icon: CheckSquare, label: t("elderlyNav.tasks", { defaultValue: lang === "hi" ? "मेरे काम" : "My Tasks" }) },
    { to: "/app/family", icon: Users, label: t("elderlyNav.family", { defaultValue: lang === "hi" ? "परिवार" : "Family" }) },
    { to: "/app/appointments", icon: CalendarDays, label: t("elderlyNav.doctor", { defaultValue: lang === "hi" ? "डॉक्टर" : "Doctor" }) },
    { to: "/app/help", icon: HelpCircle, label: t("elderlyNav.help", { defaultValue: lang === "hi" ? "मदद" : "Help" }) },
  ];

  return (
    <ElderlyUIContext.Provider value={{ openAssistant, openEmergency }}>
      <div className="min-h-screen bg-[#F7F8F6] text-[#202B29] pb-24 md:pb-8">
        {/* Clean High-Contrast Top Header */}
        <header className="sticky top-0 z-20 bg-white border-b-2 border-[#D7E0DA]">
          <div className="max-w-5xl mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => navigate("/app")}
              className="flex items-center gap-3 text-left"
            >
              <BrandLogo size={42} />
              <div>
                <div className="text-xl font-extrabold text-[#174C43] leading-tight">
                  {t("brand")}
                </div>
                <div className="text-xs font-semibold text-[#52605B]">
                  {lang === "hi" ? "सरल देखभाल साथी" : "Simple Care Companion"}
                </div>
              </div>
            </button>

            <div className="flex flex-wrap items-center gap-2.5">
              <LanguageToggle large />
              <button
                type="button"
                onClick={() => openAssistant()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#174C43] px-3.5 py-2.5 text-sm font-extrabold text-white hover:bg-[#103730]"
                aria-label={lang === "hi" ? "केयर असिस्टेंट से बात करें" : "Talk to Care Assistant"}
              >
                <Mic className="w-4 h-4" />
                <span>{lang === "hi" ? "सहायक" : "Assistant"}</span>
              </button>
              <button
                type="button"
                onClick={openEmergency}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#B42318] px-3.5 py-2.5 text-sm font-extrabold text-white hover:bg-[#912018]"
              >
                <AlertOctagon className="w-4 h-4" />
                <span>{lang === "hi" ? "मदद 108" : "Help 108"}</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  logout();
                  navigate("/login");
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border-2 border-[#D7E0DA] bg-white px-3 py-2 text-sm font-bold text-[#52605B] hover:bg-[#F7F8F6]"
              >
                <LogOut className="w-4 h-4" />
                <span className="hidden sm:inline">{t("nav.logout")}</span>
              </button>
            </div>
          </div>

          {/* Primary 5-Item Desktop Navigation */}
          <nav
            aria-label="Primary navigation"
            className="hidden md:block border-t border-[#E8F0EB] bg-[#F7F8F6]"
          >
            <div className="max-w-5xl mx-auto px-6 py-2 grid grid-cols-5 gap-2.5">
              {navItems.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.end}
                    className={({ isActive }) =>
                      cn(
                        "flex items-center justify-center gap-2 rounded-2xl border-2 px-4 py-3 text-base font-bold transition-colors",
                        isActive
                          ? "bg-[#174C43] border-[#174C43] text-white"
                          : "bg-white border-[#D7E0DA] text-[#202B29] hover:border-[#174C43] hover:bg-[#E8F0EB]"
                      )
                    }
                  >
                    <Icon className="w-5 h-5 shrink-0" />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          </nav>
        </header>

        {/* Main Content */}
        <main className="max-w-5xl mx-auto px-4 sm:px-6 py-6 sm:py-8">{children}</main>

        {/* Persistent Care Assistant Access Bar (Mobile + Always reachable without blocking view) */}
        <div className="hidden md:flex justify-center max-w-5xl mx-auto px-6 pb-4">
          <button
            type="button"
            onClick={() => openAssistant()}
            className="inline-flex items-center gap-3 rounded-2xl border-2 border-[#174C43] bg-[#E8F0EB] px-6 py-3 text-base font-extrabold text-[#174C43] hover:bg-[#DCE7E0]"
          >
            <Mic className="w-5 h-5" />
            {lang === "hi" ? "केयर असिस्टेंट से बात करें" : "Talk to Care Assistant"}
          </button>
        </div>

        {/* Mobile Bottom 5-Item Nav */}
        <nav
          aria-label="Mobile navigation"
          className="md:hidden fixed bottom-0 inset-x-0 z-20 bg-white border-t-2 border-[#D7E0DA] grid grid-cols-5 px-1 py-1.5"
        >
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    "flex flex-col items-center justify-center rounded-xl py-1.5 text-[11px] font-bold gap-0.5",
                    isActive ? "bg-[#E8F0EB] text-[#174C43]" : "text-[#52605B]"
                  )
                }
              >
                <Icon className="w-5 h-5" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <EmergencyModal open={emergencyOpen} onClose={() => setEmergencyOpen(false)} />
        <VoiceAssistantModal
          open={assistantOpen}
          initialPrompt={assistantPrompt}
          onClose={() => {
            setAssistantOpen(false);
            setAssistantPrompt(undefined);
          }}
          onAction={handleVoiceAction}
        />
      </div>
    </ElderlyUIContext.Provider>
  );
}
