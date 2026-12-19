import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  AlertOctagon,
  AlertTriangle,
  CalendarDays,
  CheckCircle2,
  Clock,
  ExternalLink,
  Globe,
  KeyRound,
  Mic,
  Plus,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { formatDateTime, pickText } from "@/lib/utils";
import type {
  Appointment,
  CareAlert,
  CareAssistantActivityItem,
  CareMember,
  CareTask,
  CheckIn,
  ElderlyProfile,
  EmergencyEventItem,
  OlostepResearchLogItem,
} from "@/types";
import { StatusBadge } from "@/components/shared/StatusBadge";

const CHART_COLORS = ["#174C43", "#397C70", "#B54708", "#B42318", "#94A39D"];

export function FamilyDashboard() {
  const { t, i18n } = useTranslation();
  const { notifications, markAllNotificationsRead, lastEventTick } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const lang = i18n.language;

  const [profile, setProfile] = useState<ElderlyProfile | null>(null);
  const [checkins, setCheckins] = useState<CheckIn[]>([]);
  const [tasks, setTasks] = useState<CareTask[]>([]);
  const [alerts, setAlerts] = useState<CareAlert[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [members, setMembers] = useState<CareMember[]>([]);
  const [assistantHistory, setAssistantHistory] = useState<CareAssistantActivityItem[]>([]);
  const [emergencyEvents, setEmergencyEvents] = useState<EmergencyEventItem[]>([]);
  const [researchHistory, setResearchHistory] = useState<OlostepResearchLogItem[]>([]);
  const [runningAi, setRunningAi] = useState(false);
  const [assignOpen, setAssignOpen] = useState(false);

  const [newTask, setNewTask] = useState({
    title: "",
    title_hi: "",
    description: "",
    category: "visit",
    assigned_to_id: 0,
    care_instructions: "",
    scheduled_at: new Date(Date.now() + 60 * 60 * 1000).toISOString().slice(0, 16),
    due_at: new Date(Date.now() + 4 * 60 * 60 * 1000).toISOString().slice(0, 16),
  });

  const loadAll = useCallback(async () => {
    try {
      const [p, c, tk, al, ap, mem, vHist, emEvents, resHist] = await Promise.all([
        apiRequest<ElderlyProfile>("/api/care-circle/profile"),
        apiRequest<CheckIn[]>("/api/checkins"),
        apiRequest<CareTask[]>("/api/tasks"),
        apiRequest<CareAlert[]>("/api/alerts"),
        apiRequest<Appointment[]>("/api/appointments"),
        apiRequest<CareMember[]>("/api/care-circle/members"),
        apiRequest<CareAssistantActivityItem[]>("/api/voice/history?limit=15").catch(() => []),
        apiRequest<EmergencyEventItem[]>("/api/emergency/events?limit=10").catch(() => []),
        apiRequest<OlostepResearchLogItem[]>("/api/research/history?limit=15").catch(() => []),
      ]);
      setProfile(p);
      setCheckins(c);
      setTasks(tk);
      setAlerts(al);
      setAppointments(ap);
      setMembers(mem);
      setAssistantHistory(vHist);
      setEmergencyEvents(emEvents);
      setResearchHistory(resHist);
      const helpers = mem.filter((m) => m.role === "neighbour" || m.role === "caregiver");
      if (helpers.length > 0) {
        setNewTask((prev) =>
          prev.assigned_to_id ? prev : { ...prev, assigned_to_id: helpers[0].id }
        );
      }
    } catch (e: any) {
      showToast(e.message, "error");
    }
  }, [showToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll, lastEventTick]);

  const handleRunAi = async () => {
    setRunningAi(true);
    try {
      const res = await apiRequest<{ summary: string; alerts_created: any[] }>("/api/agents/run", {
        method: "POST",
        body: JSON.stringify({ trigger_event: "family_dashboard_analysis" }),
      });
      showToast(res.summary || "Care Intelligence analysis completed.", "success");
      loadAll();
    } catch (e: any) {
      showToast(e.message, "error");
    } finally {
      setRunningAi(false);
    }
  };

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/api/tasks", {
        method: "POST",
        body: JSON.stringify({
          ...newTask,
          assigned_to_id: Number(newTask.assigned_to_id),
          scheduled_at: new Date(newTask.scheduled_at).toISOString(),
          due_at: new Date(newTask.due_at).toISOString(),
        }),
      });
      showToast("Task created and OTP verification enforced.", "success");
      setAssignOpen(false);
      setNewTask((prev) => ({
        ...prev,
        title: "",
        title_hi: "",
        description: "",
        care_instructions: "",
      }));
      loadAll();
    } catch (err: any) {
      showToast(err.message, "error");
    }
  };

  const missedCheckins = checkins.filter((c) => c.status === "missed").length;
  const verifiedTasks = tasks.filter((tk) => tk.status === "Verified Completed").length;
  const awaitingTasks = tasks.filter(
    (tk) => tk.status === "Awaiting Verification" || tk.status === "Verification Failed"
  ).length;
  const overdueTasks = tasks.filter((tk) => tk.status === "Overdue").length;
  const openAlerts = alerts.filter((a) => a.status !== "resolved").length;

  const taskChartData = [
    { name: "Verified", value: verifiedTasks },
    {
      name: "Active",
      value: tasks.filter((tk) => ["Pending", "Accepted", "In Progress"].includes(tk.status)).length,
    },
    { name: "Awaiting OTP", value: awaitingTasks },
    { name: "Overdue", value: overdueTasks },
  ];

  const checkinChartData = [
    { name: "Done", count: checkins.filter((c) => c.status === "completed").length },
    { name: "Pending", count: checkins.filter((c) => c.status === "pending").length },
    { name: "Missed", count: missedCheckins },
  ];

  const helpers = members.filter((m) => m.role === "neighbour" || m.role === "caregiver");

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-[#202B29]">
            {t("family.overviewTitle")}
          </h1>
          <p className="text-sm text-[#52605B] mt-1">{t("family.overviewSub")}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleRunAi}
            disabled={runningAi}
            className="inline-flex items-center gap-2 rounded-xl border border-[#174C43] bg-[#E8F0EB] px-4 py-2.5 text-sm font-semibold text-[#174C43] hover:bg-[#DCE7E0] disabled:opacity-60"
          >
            <Sparkles className="w-4 h-4" />
            {runningAi ? t("agents.running") : t("family.runAiAnalysis")}
          </button>
          <button
            type="button"
            onClick={() => setAssignOpen(true)}
            className="inline-flex items-center gap-2 rounded-xl bg-[#174C43] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#103730]"
          >
            <Plus className="w-4 h-4" />
            {t("family.createTask")}
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        {[
          {
            label: t("family.missedCheckins"),
            value: missedCheckins,
            icon: Clock,
            color: missedCheckins > 0 ? "text-[#B54708] bg-[#FFFAEB] border-[#FEDF89]" : "text-[#174C43] bg-white border-[#E1E6E2]",
          },
          {
            label: t("family.verifiedTasks"),
            value: verifiedTasks,
            icon: CheckCircle2,
            color: "text-[#135A35] bg-[#E6F4EA] border-[#B7DFC2]",
          },
          {
            label: t("family.awaitingOtp"),
            value: awaitingTasks,
            icon: KeyRound,
            color: awaitingTasks > 0 ? "text-[#B54708] bg-[#FFFAEB] border-[#FEDF89]" : "text-[#174C43] bg-white border-[#E1E6E2]",
          },
          {
            label: t("family.overdueTasks"),
            value: overdueTasks,
            icon: AlertTriangle,
            color: overdueTasks > 0 ? "text-[#B42318] bg-[#FEF3F2] border-[#FECDCA]" : "text-[#174C43] bg-white border-[#E1E6E2]",
          },
          {
            label: t("family.openAlerts"),
            value: openAlerts,
            icon: Users,
            color: openAlerts > 0 ? "text-[#174C43] bg-[#E8F0EB] border-[#C5D8CD]" : "text-[#174C43] bg-white border-[#E1E6E2]",
          },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className={`rounded-2xl border p-4 shadow-card ${card.color}`}>
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold opacity-80">{card.label}</span>
                <Icon className="w-4 h-4 opacity-80" />
              </div>
              <div className="text-3xl font-extrabold mt-2">{card.value}</div>
            </div>
          );
        })}
      </div>

      {/* Charts + Quick Alert Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="surface-card p-5">
          <h2 className="font-bold text-sm text-[#202B29] mb-4">{t("family.taskBreakdown", { defaultValue: "Task Verification Breakdown" })}</h2>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={taskChartData} dataKey="value" nameKey="name" innerRadius={48} outerRadius={78} paddingAngle={3}>
                  {taskChartData.map((entry, idx) => (
                    <Cell key={entry.name} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="flex flex-wrap gap-3 justify-center text-xs text-[#52605B]">
            {taskChartData.map((d, i) => (
              <span key={d.name} className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full" style={{ background: CHART_COLORS[i] }} />
                {d.name}: {d.value}
              </span>
            ))}
          </div>
        </div>

        <div className="surface-card p-5">
          <h2 className="font-bold text-sm text-[#202B29] mb-4">{t("family.checkinChart", { defaultValue: "Check-in Status" })}</h2>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={checkinChartData}>
                <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#174C43" radius={[8, 8, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="surface-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-sm text-[#202B29]">{t("family.recentNotifications")}</h2>
            <button
              onClick={markAllNotificationsRead}
              className="text-xs font-semibold text-[#397C70] hover:underline"
            >
              {t("common.markAllRead")}
            </button>
          </div>
          <div className="space-y-2.5 max-h-56 overflow-y-auto pr-1">
            {notifications.slice(0, 6).map((n) => (
              <div
                key={n.id}
                className={`rounded-xl border p-3 text-xs ${
                  n.is_read ? "bg-[#F7F8F6] border-[#E1E6E2]" : "bg-[#E8F0EB]/60 border-[#C5D8CD]"
                }`}
              >
                <div className="font-semibold text-[#202B29]">
                  {pickText(n.title, n.title_hi, lang)}
                </div>
                <div className="text-[#52605B] mt-0.5 leading-snug">
                  {pickText(n.message, n.message_hi, lang)}
                </div>
                <div className="text-[10px] text-[#74817C] mt-1">
                  {formatDateTime(n.created_at, lang)}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Tasks & Check-ins Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 surface-card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-base text-[#202B29]">{t("nav.tasks")}</h2>
            <button
              onClick={() => navigate("/app/tasks")}
              className="text-xs font-semibold text-[#174C43] hover:underline"
            >
              {t("family.viewAll", { defaultValue: "View All →" })}
            </button>
          </div>
          <div className="divide-y divide-[#E1E6E2]">
            {tasks.slice(0, 5).map((tk) => (
              <div key={tk.id} className="py-3.5 flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="font-semibold text-sm text-[#202B29]">
                    {pickText(tk.title, tk.title_hi, lang)}
                  </div>
                  <div className="text-xs text-[#74817C] mt-0.5">
                    {tk.assigned_to_name} ({tk.assigned_to_role}) · Due {formatDateTime(tk.due_at, lang)}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={tk.status} />
                  {tk.verification_method === "otp_verified" && (
                    <span className="text-[10px] font-semibold text-[#135A35]">OTP</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-5">
          {/* Emergency Contacts Card */}
          <div className="surface-card p-5 space-y-2.5 text-sm">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-[#202B29]">{t("family.emergencyContactsTitle", { defaultValue: "Emergency Contacts" })}</h2>
              <button
                onClick={() => navigate("/app/emergency")}
                className="text-xs font-semibold text-[#174C43] hover:underline"
              >
                {t("family.configure", { defaultValue: "Configure" })}
              </button>
            </div>
            <div className="text-xs text-[#52605B]">
              <strong>Primary:</strong> {profile?.primary_contact_name} ({profile?.primary_contact_phone})
            </div>
            <div className="text-xs text-[#52605B]">
              <strong>Doctor:</strong> {profile?.family_doctor?.full_name} ({profile?.family_doctor?.phone})
            </div>
            <div className="text-xs text-[#52605B]">
              <strong>Hospital:</strong> {profile?.preferred_hospital}
            </div>
          </div>

          {/* Upcoming Appointments */}
          <div className="surface-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-sm text-[#202B29] flex items-center gap-1.5">
                <CalendarDays className="w-4 h-4 text-[#174C43]" />
                {t("nav.appointments")}
              </h2>
              <button
                onClick={() => navigate("/app/appointments")}
                className="text-xs font-semibold text-[#174C43] hover:underline"
              >
                {t("family.manage", { defaultValue: "Manage" })}
              </button>
            </div>
            {appointments.slice(0, 2).map((a) => (
              <div key={a.id} className="rounded-xl bg-[#F7F8F6] border border-[#E1E6E2] p-3 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-[#202B29]">{a.doctor_name}</span>
                  <StatusBadge status={a.status} />
                </div>
                <div className="text-[#52605B]">
                  {a.scheduled_date} at {a.scheduled_time}
                </div>
                <div className="text-[#74817C]">{a.reason}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Care Assistant Activity, Emergency Requests & Olostep Research History */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Care Assistant Voice/Chat Activity */}
        <div className="surface-card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-base text-[#202B29] flex items-center gap-2">
              <Mic className="w-4 h-4 text-[#174C43]" />
              {lang === "hi" ? "केयर असिस्टेंट गतिविधि इतिहास" : "Care Assistant Activity History"}
            </h2>
            <span className="text-xs font-semibold text-[#74817C]">
              {assistantHistory.length} {lang === "hi" ? "रिकॉर्ड" : "entries"}
            </span>
          </div>
          {assistantHistory.length === 0 ? (
            <p className="text-xs text-[#74817C]">
              {lang === "hi"
                ? "अभी कोई वॉइस या चैट गतिविधि दर्ज नहीं है।"
                : "No Care Assistant voice or chat commands recorded yet."}
            </p>
          ) : (
            <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
              {assistantHistory.map((item) => (
                <div
                  key={item.id}
                  className="rounded-xl border border-[#E1E6E2] bg-[#F7F8F6] p-3 text-xs space-y-1"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-[#174C43]">
                      {item.intent} · {item.language.toUpperCase()}
                    </span>
                    <span className="text-[10px] text-[#74817C]">
                      {formatDateTime(item.created_at, lang)}
                    </span>
                  </div>
                  <div className="text-[#202B29] font-medium">“{item.transcript}”</div>
                  <div className="text-[#52605B] leading-snug">{item.response_text}</div>
                  <div className="flex flex-wrap gap-2 text-[10px] text-[#74817C]">
                    <span>Agent: {item.agent_used}</span>
                    <span>Status: {item.status}</span>
                    {item.confirmed && (
                      <span className="font-bold text-[#135A35]">Confirmed by user</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Emergency Requests Log */}
        <div className="surface-card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-base text-[#202B29] flex items-center gap-2">
              <AlertOctagon className="w-4 h-4 text-[#B42318]" />
              {lang === "hi" ? "आपातकालीन अनुरोध इतिहास" : "Emergency Requests"}
            </h2>
            <button
              onClick={() => navigate("/app/emergency")}
              className="text-xs font-semibold text-[#174C43] hover:underline"
            >
              {lang === "hi" ? "खोलें" : "Open"}
            </button>
          </div>
          {emergencyEvents.length === 0 ? (
            <p className="text-xs text-[#74817C]">
              {lang === "hi"
                ? "अभी कोई आपातकालीन अनुरोध दर्ज नहीं है।"
                : "No emergency requests logged yet."}
            </p>
          ) : (
            <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
              {emergencyEvents.map((ev) => (
                <div
                  key={ev.id}
                  className={`rounded-xl border p-3 text-xs space-y-1 ${
                    ev.action_type === "ambulance_108"
                      ? "bg-[#FEF3F2] border-[#FECDCA]"
                      : "bg-[#FFFAEB] border-[#FEDF89]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-[#B42318]">
                      {ev.target_name || ev.action_type} ({ev.target_phone || "—"})
                    </span>
                    <span className="text-[10px] text-[#74817C]">
                      {formatDateTime(ev.created_at, lang)}
                    </span>
                  </div>
                  <div className="text-[#202B29]">
                    Triggered by <strong>{ev.triggered_by_name}</strong> ·{" "}
                    <span className="font-semibold">Dialer opened (completion not confirmed)</span>
                  </div>
                  {ev.notes && <div className="text-[11px] text-[#52605B]">{ev.notes}</div>}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Olostep External Research & Discovery History */}
      <div className="surface-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-bold text-base text-[#202B29] flex items-center gap-2">
              <Globe className="w-4 h-4 text-[#174C43]" />
              {lang === "hi"
                ? "Olostep खोज और स्रोत इतिहास"
                : "Olostep Research, Hospital & Doctor Discovery History"}
            </h2>
            <p className="text-xs text-[#74817C]">
              External web research performed by authorised agents, including source links and retrieval timestamps.
            </p>
          </div>
          <button
            onClick={() => navigate("/app/intelligence")}
            className="rounded-xl border border-[#174C43] bg-[#E8F0EB] px-3.5 py-1.5 text-xs font-bold text-[#174C43] hover:bg-[#DCE7E0]"
          >
            {lang === "hi" ? "नई खोज करें →" : "Run Olostep Research →"}
          </button>
        </div>

        {researchHistory.length === 0 ? (
          <p className="text-xs text-[#74817C]">
            No Olostep hospital, doctor, care service, or guideline lookups recorded yet.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-h-80 overflow-y-auto pr-1">
            {researchHistory.map((r) => (
              <div
                key={r.id}
                className="rounded-xl border border-[#E1E6E2] bg-[#F7F8F6] p-3.5 text-xs space-y-1.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-[#174C43] uppercase text-[10px]">
                    {r.research_type} · {r.location}
                  </span>
                  <span className="rounded-full bg-white border border-[#D7E0DA] px-2 py-0.5 text-[10px] font-semibold text-[#52605B]">
                    {r.status}
                  </span>
                </div>
                <div className="font-semibold text-[#202B29]">{r.agent_name}</div>
                <div className="text-[#52605B]">{r.summary}</div>
                <div className="text-[10px] text-[#74817C]">
                  Retrieved {formatDateTime(r.retrieved_at, lang)} · {r.source_count} source(s)
                </div>
                {r.sources && r.sources.length > 0 && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {r.sources.slice(0, 3).map((s, idx) => (
                      <a
                        key={`${s.url}-${idx}`}
                        href={s.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#397C70] hover:underline"
                      >
                        <ExternalLink className="w-3 h-3" />
                        {(s.title || s.url).slice(0, 32)}
                      </a>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Assign New Task Modal */}
      {assignOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white shadow-2xl border border-[#E1E6E2] overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-[#E1E6E2]">
              <h3 className="font-bold text-lg text-[#202B29]">{t("family.quickAssignTitle")}</h3>
              <button onClick={() => setAssignOpen(false)} className="text-[#74817C]">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleCreateTask} className="p-6 space-y-4">
              <div>
                <label className="block text-xs font-semibold text-[#52605B] mb-1">
                  {t("family.taskTitle")}
                </label>
                <input
                  required
                  value={newTask.title}
                  onChange={(e) => setNewTask((p) => ({ ...p, title: e.target.value }))}
                  className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2 text-sm"
                  placeholder="e.g., Evening Tea & Medication Check"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-[#52605B] mb-1">
                    {t("family.assignTo")}
                  </label>
                  <select
                    value={newTask.assigned_to_id}
                    onChange={(e) =>
                      setNewTask((p) => ({ ...p, assigned_to_id: Number(e.target.value) }))
                    }
                    className="w-full rounded-xl border border-[#D4DCD7] px-3 py-2 text-sm bg-white"
                  >
                    {helpers.map((h) => (
                      <option key={h.id} value={h.id}>
                        {h.full_name} ({h.role})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[#52605B] mb-1">
                    {t("family.category")}
                  </label>
                  <select
                    value={newTask.category}
                    onChange={(e) => setNewTask((p) => ({ ...p, category: e.target.value }))}
                    className="w-full rounded-xl border border-[#D4DCD7] px-3 py-2 text-sm bg-white"
                  >
                    <option value="visit">Visit</option>
                    <option value="medication">Medication</option>
                    <option value="grocery">Grocery</option>
                    <option value="wellness">Wellness</option>
                    <option value="companionship">Companionship</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#52605B] mb-1">
                  {t("family.description")}
                </label>
                <textarea
                  rows={2}
                  value={newTask.description}
                  onChange={(e) => setNewTask((p) => ({ ...p, description: e.target.value }))}
                  className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2 text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-[#52605B] mb-1">
                    {t("family.scheduledFor")}
                  </label>
                  <input
                    type="datetime-local"
                    required
                    value={newTask.scheduled_at}
                    onChange={(e) => setNewTask((p) => ({ ...p, scheduled_at: e.target.value }))}
                    className="w-full rounded-xl border border-[#D4DCD7] px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[#52605B] mb-1">
                    {t("family.dueBy")}
                  </label>
                  <input
                    type="datetime-local"
                    required
                    value={newTask.due_at}
                    onChange={(e) => setNewTask((p) => ({ ...p, due_at: e.target.value }))}
                    className="w-full rounded-xl border border-[#D4DCD7] px-3 py-2 text-xs"
                  />
                </div>
              </div>
              <div className="rounded-xl bg-[#E8F0EB] border border-[#C5D8CD] px-3 py-2 text-xs text-[#174C43]">
                OTP verification is automatically enforced on every task assigned to an Assigned Neighbour.
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setAssignOpen(false)}
                  className="rounded-xl border border-[#D4DCD7] px-4 py-2 text-sm font-semibold text-[#52605B]"
                >
                  {t("common.cancel")}
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-[#174C43] px-5 py-2 text-sm font-semibold text-white hover:bg-[#103730]"
                >
                  {t("family.submitTask")}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
