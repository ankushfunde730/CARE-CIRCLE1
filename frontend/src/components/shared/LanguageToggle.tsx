import React from "react";
import { useTranslation } from "react-i18next";
import { Globe } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";

export function LanguageToggle({ large = false, className = "" }: { large?: boolean; className?: string }) {
  const { i18n } = useTranslation();
  const { user, updateLanguage } = useAuth();
  const rawLang = i18n.resolvedLanguage || i18n.language || user?.preferred_language || "en";
  const current = rawLang.startsWith("hi") ? "hi" : "en";

  return (
    <div
      className={cn(
        "inline-flex items-center rounded-xl border border-[#D4DCD7] bg-white p-1 shadow-sm",
        className
      )}
      role="group"
      aria-label="Language selection"
    >
      <Globe className={cn("text-[#397C70] mx-1.5", large ? "w-5 h-5" : "w-4 h-4")} />
      <button
        type="button"
        onClick={() => updateLanguage("en")}
        className={cn(
          "rounded-lg font-semibold transition-colors",
          large ? "px-4 py-2 text-base" : "px-2.5 py-1 text-xs",
          current === "en"
            ? "bg-[#174C43] text-white"
            : "text-[#202B29] hover:bg-[#E8F0EB]"
        )}
      >
        English
      </button>
      <button
        type="button"
        onClick={() => updateLanguage("hi")}
        className={cn(
          "rounded-lg font-semibold transition-colors",
          large ? "px-4 py-2 text-base" : "px-2.5 py-1 text-xs",
          current === "hi"
            ? "bg-[#174C43] text-white"
            : "text-[#202B29] hover:bg-[#E8F0EB]"
        )}
      >
        हिंदी
      </button>
    </div>
  );
}
