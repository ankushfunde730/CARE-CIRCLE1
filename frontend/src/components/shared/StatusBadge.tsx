import { useTranslation } from "react-i18next";
import { cn } from "@/lib/utils";

const STATUS_STYLES: Record<string, string> = {
  Pending: "bg-[#F4F5F3] text-[#52605B] border-[#DCE1DD]",
  pending: "bg-[#F4F5F3] text-[#52605B] border-[#DCE1DD]",
  Accepted: "bg-[#E8F0EB] text-[#174C43] border-[#C5D8CD]",
  "In Progress": "bg-[#E6F4F1] text-[#0F5B4F] border-[#B2DAD2]",
  "Awaiting Verification": "bg-[#FFFAEB] text-[#B54708] border-[#FEDF89]",
  "Verified Completed": "bg-[#E6F4EA] text-[#135A35] border-[#B7DFC2]",
  completed: "bg-[#E6F4EA] text-[#135A35] border-[#B7DFC2]",
  Confirmed: "bg-[#E6F4EA] text-[#135A35] border-[#B7DFC2]",
  resolved: "bg-[#E6F4EA] text-[#135A35] border-[#B7DFC2]",
  Overdue: "bg-[#FEF3F2] text-[#B42318] border-[#FECDCA]",
  "Verification Failed": "bg-[#FEF3F2] text-[#B42318] border-[#FECDCA]",
  missed: "bg-[#FEF3F2] text-[#B42318] border-[#FECDCA]",
  Cancelled: "bg-[#F4F5F3] text-[#74817C] border-[#DCE1DD]",
  open: "bg-[#FEF3F2] text-[#B42318] border-[#FECDCA]",
  acknowledged: "bg-[#FFFAEB] text-[#B54708] border-[#FEDF89]",
  in_followup: "bg-[#E8F0EB] text-[#174C43] border-[#C5D8CD]",
  emergency: "bg-[#B42318] text-white border-[#B42318]",
  urgent: "bg-[#FEF3F2] text-[#B42318] border-[#FECDCA]",
  warning: "bg-[#FFFAEB] text-[#B54708] border-[#FEDF89]",
  reminder: "bg-[#E8F0EB] text-[#174C43] border-[#C5D8CD]",
  information: "bg-[#F4F6F4] text-[#45544F] border-[#DFE4E0]",
};

export function StatusBadge({ status, className = "" }: { status: string; className?: string }) {
  const { t } = useTranslation();
  const label = t(`status.${status}`, { defaultValue: status });
  const style = STATUS_STYLES[status] || "bg-[#F4F5F3] text-[#52605B] border-[#DCE1DD]";
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap",
        style,
        className
      )}
    >
      {label}
    </span>
  );
}
