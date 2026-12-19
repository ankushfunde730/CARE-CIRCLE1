import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Download, FileBarChart2, Printer } from "lucide-react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiRequest, getToken } from "@/lib/api";
import { useToast } from "@/context/ToastContext";
import type { DailyReport } from "@/types";

export function ReportsPage() {
  const { t } = useTranslation();
  const { showToast } = useToast();
  const [report, setReport] = useState<DailyReport | null>(null);

  useEffect(() => {
    apiRequest<DailyReport>("/api/reports/daily")
      .then(setReport)
      .catch((e) => showToast(e.message, "error"));
  }, [showToast]);

  const handleExportCsv = async () => {
    try {
      const token = getToken();
      const res = await fetch("/api/reports/daily/export", {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      const text = await res.text();
      const blob = new Blob([text], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "care-circle-daily-report.csv";
      a.click();
      URL.revokeObjectURL(url);
      showToast("Daily report CSV exported.", "success");
    } catch (e: any) {
      showToast(e.message, "error");
    }
  };

  if (!report) {
    return <div className="p-8 text-sm text-[#74817C]">{t("common.loading")}</div>;
  }

  const barData = [
    { name: "Assigned", count: report.tasks.assigned },
    { name: "Accepted", count: report.tasks.accepted },
    { name: "Verified", count: report.tasks.verified_completed },
    { name: "Awaiting OTP", count: report.tasks.pending_verification },
    { name: "Overdue", count: report.tasks.overdue },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-[#202B29] flex items-center gap-2">
            <FileBarChart2 className="w-6 h-6 text-[#174C43]" />
            {t("nav.reports")} — {report.elderly_name}
          </h1>
          <p className="text-xs text-[#74817C] mt-1">
            Generated {new Date(report.generated_at).toLocaleString()} · {report.city}
          </p>
        </div>
        <div className="flex gap-2 print:hidden">
          <button
            onClick={handleExportCsv}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#174C43] px-4 py-2 text-sm font-semibold text-white hover:bg-[#103730]"
          >
            <Download className="w-4 h-4" />
            {t("common.exportCsv")}
          </button>
          <button
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#D4DCD7] bg-white px-4 py-2 text-sm font-semibold text-[#202B29]"
          >
            <Printer className="w-4 h-4" />
            {t("common.printReport")}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="surface-card p-4">
          <div className="text-xs text-[#74817C]">Check-ins Completed</div>
          <div className="text-3xl font-extrabold text-[#174C43] mt-1">
            {report.check_ins.completed}/{report.check_ins.total}
          </div>
          <div className="text-xs text-[#B54708] mt-1">Missed: {report.check_ins.missed}</div>
        </div>
        <div className="surface-card p-4">
          <div className="text-xs text-[#74817C]">Verified Completed Tasks</div>
          <div className="text-3xl font-extrabold text-[#135A35] mt-1">
            {report.tasks.verified_completed}
          </div>
          <div className="text-xs text-[#52605B] mt-1">Of {report.tasks.assigned} assigned</div>
        </div>
        <div className="surface-card p-4">
          <div className="text-xs text-[#74817C]">Pending OTP Verification</div>
          <div className="text-3xl font-extrabold text-[#B54708] mt-1">
            {report.tasks.pending_verification}
          </div>
          <div className="text-xs text-[#B42318] mt-1">Overdue: {report.tasks.overdue}</div>
        </div>
        <div className="surface-card p-4">
          <div className="text-xs text-[#74817C]">Open Alerts</div>
          <div className="text-3xl font-extrabold text-[#202B29] mt-1">{report.alerts.open}</div>
          <div className="text-xs text-[#74817C] mt-1">
            Emergency Events: {report.alerts.emergency_events_logged}
          </div>
        </div>
      </div>

      <div className="surface-card p-6">
        <h2 className="font-bold text-base text-[#202B29] mb-4">Task Lifecycle Summary</h2>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={barData}>
              <XAxis dataKey="name" tick={{ fontSize: 12 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="count" fill="#397C70" radius={[8, 8, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="surface-card p-6 space-y-3">
        <h2 className="font-bold text-base text-[#202B29]">Recommended Follow-up Actions</h2>
        <ul className="space-y-2 text-sm text-[#52605B] list-disc pl-5">
          {report.recommended_actions.map((rec, i) => (
            <li key={i}>{rec}</li>
          ))}
        </ul>
      </div>
    </div>
  );
}
