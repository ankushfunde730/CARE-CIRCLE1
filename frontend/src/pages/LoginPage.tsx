import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  ArrowRight,
  HeartHandshake,
  Home,
  Shield,
  Stethoscope,
  UserCheck,
  Users,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import type { UserRole } from "@/types";
import { BrandLogo } from "@/components/shared/BrandLogo";
import { LanguageToggle } from "@/components/shared/LanguageToggle";

const DEMO_ROLES: Array<{
  role: UserRole;
  name: string;
  sub: string;
  subHi: string;
  email: string;
  icon: any;
}> = [
  {
    role: "family",
    name: "Mrs Anjali Rao",
    sub: "Daughter · Family Coordinator",
    subHi: "बेटी · परिवार समन्वयक",
    email: "anjali@carecircle.demo",
    icon: Users,
  },
  {
    role: "elderly",
    name: "Mr Rajesh Rao",
    sub: "Elderly Resident · Simple UI & OTP Inbox",
    subHi: "वरिष्ठ सदस्य · आसान स्क्रीन व ओटीपी इनबॉक्स",
    email: "rajesh@carecircle.demo",
    icon: Home,
  },
  {
    role: "neighbour",
    name: "Mr Amit Sharma",
    sub: "Neighbour · Request OTP Only",
    subHi: "पड़ोसी · सिर्फ पुष्टि अनुरोध",
    email: "amit@carecircle.demo",
    icon: HeartHandshake,
  },
  {
    role: "caregiver",
    name: "Mrs Sunita Patil",
    sub: "Support Neighbour · Assigned Visits",
    subHi: "पड़ोसी सहायता · सौंपे गए कार्य",
    email: "sunita@carecircle.demo",
    icon: UserCheck,
  },
  {
    role: "doctor",
    name: "Dr. Meera Deshmukh",
    sub: "Family Doctor · Appointments",
    subHi: "पारिवारिक डॉक्टर · अपॉइंटमेंट",
    email: "meera@carecircle.demo",
    icon: Stethoscope,
  },
  {
    role: "admin",
    name: "Care Circle Admin",
    sub: "Audit, Privacy & Platform Oversight",
    subHi: "गोपनीयता और सिस्टम व्यवस्थापक",
    email: "admin@carecircle.demo",
    icon: Shield,
  },
];

export function LoginPage() {
  const { t, i18n } = useTranslation();
  const { login, demoLogin, register } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const isHi = i18n.language === "hi";

  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("anjali@carecircle.demo");
  const [password, setPassword] = useState("CareCircle@123");
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [role, setRole] = useState<UserRole>("family");
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register({
          full_name: fullName,
          email,
          phone,
          password,
          role,
          preferred_language: isHi ? "hi" : "en",
        });
      }
      navigate("/app");
    } catch (err: any) {
      showToast(err.message || "Authentication failed", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleDemo = async (r: UserRole) => {
    setBusy(true);
    try {
      await demoLogin(r);
      navigate("/app");
    } catch (err: any) {
      showToast(err.message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F7F8F6] flex flex-col">
      <header className="px-4 sm:px-8 h-16 flex items-center justify-between max-w-6xl w-full mx-auto">
        <button onClick={() => navigate("/")} className="flex items-center gap-2.5">
          <BrandLogo size={32} />
          <span className="font-bold text-lg text-[#174C43]">{t("brand")}</span>
        </button>
        <LanguageToggle />
      </header>

      <div className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-8 py-8 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        {/* Demo Role Switcher */}
        <div className="lg:col-span-7 space-y-5">
          <div>
            <span className="inline-flex items-center rounded-full bg-[#E8F0EB] border border-[#C5D8CD] px-3 py-1 text-xs font-semibold text-[#174C43]">
              {isHi ? "हैकथॉन डेमो — काल्पनिक नागपुर डेटा" : "Hackathon Demo · Fictional Nagpur Data"}
            </span>
            <h1 className="text-3xl font-extrabold tracking-tight text-[#202B29] mt-3">
              {isHi ? "एक भूमिका चुनकर तुरंत प्रवेश करें" : "Choose a Care Circle role"}
            </h1>
            <p className="text-sm text-[#52605B] mt-1.5">
              {isHi
                ? "हर भूमिका का अलग डैशबोर्ड और अलग गोपनीयता नियम है।"
                : "Experience real role-based access control: neighbours cannot see medical notes or OTPs, while Mr Rajesh gets an ultra-simple elderly dashboard."}
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            {DEMO_ROLES.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.role}
                  type="button"
                  disabled={busy}
                  onClick={() => handleDemo(item.role)}
                  className="group flex items-start gap-3.5 rounded-2xl border border-[#E1E6E2] bg-white p-4 text-left shadow-sm hover:border-[#174C43] hover:bg-[#E8F0EB]/40 transition-all"
                >
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#E8F0EB] text-[#174C43] group-hover:bg-[#174C43] group-hover:text-white transition-colors">
                    <Icon className="w-5 h-5" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="font-bold text-sm text-[#202B29] flex items-center justify-between gap-2">
                      <span className="truncate">{item.name}</span>
                      <ArrowRight className="w-3.5 h-3.5 text-[#74817C] group-hover:text-[#174C43] shrink-0" />
                    </div>
                    <div className="text-xs text-[#52605B] mt-0.5">
                      {isHi ? item.subHi : item.sub}
                    </div>
                    <div className="text-[11px] font-mono text-[#74817C] mt-1 truncate">
                      {item.email}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
          <p className="text-xs text-[#74817C]">
            Demo password for all seeded accounts: <code className="font-mono bg-white border border-[#E1E6E2] px-1.5 py-0.5 rounded">CareCircle@123</code>
          </p>
        </div>

        {/* Standard Email/Password Auth Form */}
        <div className="lg:col-span-5 surface-card p-6 space-y-5">
          <div className="flex rounded-xl bg-[#F7F8F6] p-1 border border-[#E1E6E2]">
            <button
              type="button"
              onClick={() => setMode("login")}
              className={`flex-1 rounded-lg py-2 text-sm font-semibold transition-colors ${
                mode === "login" ? "bg-white text-[#174C43] shadow-sm" : "text-[#74817C]"
              }`}
            >
              {t("nav.login")}
            </button>
            <button
              type="button"
              onClick={() => setMode("register")}
              className={`flex-1 rounded-lg py-2 text-sm font-semibold transition-colors ${
                mode === "register" ? "bg-white text-[#174C43] shadow-sm" : "text-[#74817C]"
              }`}
            >
              {isHi ? "नया खाता बनाएँ" : "Create Account"}
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <>
                <div>
                  <label className="block text-xs font-semibold text-[#52605B] mb-1">
                    Full Name
                  </label>
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2.5 text-sm"
                    placeholder="e.g., Priya Deshpande"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-[#52605B] mb-1">
                      Phone
                    </label>
                    <input
                      required
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2.5 text-sm"
                      placeholder="+91-98..."
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[#52605B] mb-1">
                      Role
                    </label>
                    <select
                      value={role}
                      onChange={(e) => setRole(e.target.value as UserRole)}
                      className="w-full rounded-xl border border-[#D4DCD7] px-3 py-2.5 text-sm bg-white"
                    >
                      <option value="family">Family Member</option>
                      <option value="elderly">Elderly Resident</option>
                      <option value="neighbour">Neighbour</option>
                      <option value="caregiver">Neighbour (Support)</option>
                      <option value="doctor">Doctor</option>
                    </select>
                  </div>
                </div>
              </>
            )}

            <div>
              <label className="block text-xs font-semibold text-[#52605B] mb-1">
                Email Address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2.5 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#52605B] mb-1">
                Password
              </label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2.5 text-sm"
              />
            </div>

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-[#174C43] py-3 text-sm font-semibold text-white hover:bg-[#103730] disabled:opacity-60"
            >
              {busy
                ? t("common.loading")
                : mode === "login"
                ? t("nav.login")
                : isHi
                ? "खाता बनाएँ"
                : "Create Account"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
