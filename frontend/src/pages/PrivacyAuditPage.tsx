import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useToast } from "@/context/ToastContext";
import { formatDateTime } from "@/lib/utils";
import type { AuditLog } from "@/types";

export function PrivacyAuditPage() {
  const { showToast } = useToast();
  const [logs, setLogs] = useState<AuditLog[]>([]);

  useEffect(() => {
    apiRequest<AuditLog[]>("/api/audit/logs")
      .then(setLogs)
      .catch((e) => showToast(e.message, "error"));
  }, [showToast]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#202B29] flex items-center gap-2">
          <ShieldCheck className="w-6 h-6 text-[#174C43]" />
          Privacy & Audit Log
        </h1>
        <p className="text-sm text-[#52605B] mt-1">
          Immutable trail of OTP issuance, verification attempts, blocked bypasses, medical profile reads, emergency actions, and consent changes.
        </p>
      </div>

      <div className="surface-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F7F8F6] border-b border-[#E1E6E2] text-[#52605B] uppercase tracking-wider">
              <tr>
                <th className="px-4 py-3">Time</th>
                <th className="px-4 py-3">Actor</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E1E6E2]">
              {logs.map((l) => (
                <tr key={l.id} className="hover:bg-[#F7F8F6]/60">
                  <td className="px-4 py-3 whitespace-nowrap text-[#74817C]">
                    {formatDateTime(l.created_at)}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap font-semibold text-[#202B29]">
                    {l.actor_name}{" "}
                    <span className="font-normal text-[#74817C]">({l.actor_role})</span>
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    <span
                      className={`rounded-full px-2.5 py-0.5 font-mono text-[10px] font-bold ${
                        l.action.includes("BLOCKED") || l.action.includes("UNAUTHORIZED") || l.action.includes("INVALID")
                          ? "bg-[#FEF3F2] text-[#B42318]"
                          : l.action.includes("VERIFIED")
                          ? "bg-[#E6F4EA] text-[#135A35]"
                          : "bg-[#E8F0EB] text-[#174C43]"
                      }`}
                    >
                      {l.action}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-[#52605B]">{l.details}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
