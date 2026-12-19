import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

function parseApiDate(iso: string): Date {
  // SQLite returns naive UTC timestamps without 'Z' or offset; append 'Z' so browser converts to local time accurately.
  const hasTz = /(?:Z|[+-]\d{2}:\d{2})$/i.test(iso);
  const normalized = hasTz ? iso : `${iso.replace(" ", "T")}Z`;
  return new Date(normalized);
}

export function formatTime(iso: string | null | undefined, lang: string = "en") {
  if (!iso) return "—";
  const d = parseApiDate(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString(lang === "hi" ? "hi-IN" : "en-IN", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDateTime(iso: string | null | undefined, lang: string = "en") {
  if (!iso) return "—";
  const d = parseApiDate(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(lang === "hi" ? "hi-IN" : "en-IN", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatTelHref(phone: string) {
  return `tel:${phone.replace(/[^\d+]/g, "")}`;
}

export function pickText(en: string, hi: string | undefined, lang: string) {
  if (lang === "hi" && hi && hi.trim()) return hi;
  return en;
}

export function extractOtpFromSms(body: string): string | null {
  const match = body.match(/:\s*(\d{6})/);
  return match ? match[1] : null;
}
