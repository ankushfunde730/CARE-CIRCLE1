import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Download, Globe, RefreshCw, Volume2 } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { apiRequest } from "@/lib/api";
import { LanguageToggle } from "@/components/shared/LanguageToggle";

export function SettingsPage() {
  const { t } = useTranslation();
  const { user, updateVoiceRate, logout } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [rate, setRate] = useState(Number(user?.voice_rate || 0.92));
  const [resetting, setResetting] = useState(false);

  const handleReset = async () => {
    setResetting(true);
    try {
      await apiRequest("/api/demo/reset", { method: "POST" });
      showToast("Demo data reset successfully.", "success");
      logout();
      navigate("/login");
    } catch (e: any) {
      showToast(e.message, "error");
    } finally {
      setResetting(false);
    }
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <h1 className="text-2xl font-extrabold text-[#202B29]">{t("nav.settings")}</h1>

      <div className="surface-card p-6 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Globe className="w-5 h-5 text-[#174C43]" />
          <div>
            <div className="font-bold text-sm text-[#202B29]">{t("lang.switchLabel")}</div>
            <div className="text-xs text-[#74817C]">Saved automatically to your profile.</div>
          </div>
        </div>
        <LanguageToggle large />
      </div>

      <div className="surface-card p-6 space-y-3">
        <div className="flex items-center gap-3">
          <Volume2 className="w-5 h-5 text-[#174C43]" />
          <div>
            <div className="font-bold text-sm text-[#202B29]">
              {t("voice.speed")}: {rate.toFixed(2)}x
            </div>
            <div className="text-xs text-[#74817C]">Adjust how fast the AI Voice Assistant speaks.</div>
          </div>
        </div>
        <input
          type="range"
          min="0.7"
          max="1.25"
          step="0.05"
          value={rate}
          onChange={(e) => {
            setRate(Number(e.target.value));
            updateVoiceRate(e.target.value);
          }}
          className="w-full max-w-xs accent-[#174C43]"
        />
      </div>

      <div className="surface-card p-6 space-y-2.5">
        <div className="flex items-center gap-2 font-bold text-sm text-[#174C43]">
          <Download className="w-5 h-5" />
          Install Desktop Shortcut (PWA)
        </div>
        <ol className="list-decimal pl-5 text-sm text-[#52605B] space-y-1">
          <li>Open The Care Circle in Google Chrome or Microsoft Edge.</li>
          <li>Select <strong>Install App</strong> from the browser menu (or address bar icon).</li>
          <li>Allow the desktop shortcut to be created.</li>
          <li>Launch directly into The Care Circle in its own dedicated window.</li>
        </ol>
      </div>

      <div className="surface-card p-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="font-bold text-sm text-[#202B29]">{t("nav.resetDemo")}</div>
          <div className="text-xs text-[#74817C]">
            Restore initial fictional Nagpur data (missed morning check-in, neighbour visit, overdue task).
          </div>
        </div>
        <button
          onClick={handleReset}
          disabled={resetting}
          className="inline-flex items-center gap-2 rounded-xl border border-[#D4DCD7] bg-white px-4 py-2 text-sm font-semibold text-[#202B29] hover:bg-[#F7F8F6]"
        >
          <RefreshCw className={`w-4 h-4 ${resetting ? "animate-spin" : ""}`} />
          {t("nav.resetDemo")}
        </button>
      </div>
    </div>
  );
}
