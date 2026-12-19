import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  CheckCircle2,
  ExternalLink,
  Globe,
  Play,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useToast } from "@/context/ToastContext";
import { formatDateTime, pickText } from "@/lib/utils";
import type { AgentCatalogItem, AgentLog, OlostepResearchLogItem } from "@/types";

export function CareIntelligencePage() {
  const { t, i18n } = useTranslation();
  const { showToast } = useToast();
  const lang = i18n.language === "hi" ? "hi" : "en";

  const [catalog, setCatalog] = useState<{
    orchestrator: string;
    llm_configured: boolean;
    olostep_configured?: boolean;
    execution_mode: string;
    agents: AgentCatalogItem[];
  } | null>(null);
  const [olostepStatus, setOlostepStatus] = useState<{
    sdk_installed: boolean;
    api_key_configured: boolean;
    ready: boolean;
    cache_ttl_hours: number;
  } | null>(null);
  const [logs, setLogs] = useState<AgentLog[]>([]);
  const [researchHistory, setResearchHistory] = useState<OlostepResearchLogItem[]>([]);
  const [lastSummary, setLastSummary] = useState<string>("");
  const [running, setRunning] = useState(false);

  // Interactive Olostep Research Panel state
  const [resType, setResType] = useState<"hospitals" | "doctors" | "care-services" | "guidelines">("hospitals");
  const [city, setCity] = useState("Nagpur");
  const [queryTerm, setQueryTerm] = useState("");
  const [researching, setResearching] = useState(false);
  const [latestResearch, setLatestResearch] = useState<any>(null);

  const load = useCallback(async () => {
    try {
      const [cat, lg, oStatus, rHist] = await Promise.all([
        apiRequest<any>("/api/agents/catalog"),
        apiRequest<AgentLog[]>("/api/agents/logs"),
        apiRequest<any>("/api/research/status"),
        apiRequest<OlostepResearchLogItem[]>("/api/research/history?limit=25").catch(() => []),
      ]);
      setCatalog(cat);
      setLogs(lg);
      setOlostepStatus(oStatus);
      setResearchHistory(rHist);
    } catch (e: any) {
      showToast(e.message, "error");
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleRun = async () => {
    setRunning(true);
    try {
      const res = await apiRequest<{
        run_id: string;
        execution_mode: string;
        summary: string;
        logs: AgentLog[];
      }>("/api/agents/run", {
        method: "POST",
        body: JSON.stringify({ trigger_event: "care_intelligence_manual_run" }),
      });
      setLastSummary(res.summary);
      showToast("LangGraph Care Intelligence workflow completed.", "success");
      load();
    } catch (e: any) {
      showToast(e.message, "error");
    } finally {
      setRunning(false);
    }
  };

  const handleRunOlostep = async (e: React.FormEvent) => {
    e.preventDefault();
    setResearching(true);
    try {
      let endpoint = "/api/research/hospitals";
      let body: Record<string, any> = { city };
      if (resType === "hospitals") {
        endpoint = "/api/research/hospitals";
        body = { city, query_extra: queryTerm };
      } else if (resType === "doctors") {
        endpoint = "/api/research/doctors";
        body = { city, specialty: queryTerm || "geriatric medicine physician" };
      } else if (resType === "care-services") {
        endpoint = "/api/research/care-services";
        body = { city, service_type: queryTerm || "physiotherapy centre home care" };
      } else {
        endpoint = "/api/research/guidelines";
        body = {
          topic: queryTerm || "India senior citizen helpline Elderline 14567 welfare schemes",
        };
      }
      const res = await apiRequest<any>(endpoint, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setLatestResearch(res);
      showToast(
        res.status === "success" || res.status === "cached"
          ? `Olostep research completed (${res.status}).`
          : `Olostep fallback used (${res.status}).`,
        res.status === "success" || res.status === "cached" ? "success" : "info"
      );
      load();
    } catch (err: any) {
      showToast(err.message, "error");
    } finally {
      setResearching(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-[#202B29] flex items-center gap-2.5">
            <Sparkles className="w-7 h-7 text-[#174C43]" />
            {t("agents.title")}
          </h1>
          <p className="text-sm text-[#52605B] mt-1">{t("agents.subtitle")}</p>
        </div>
        <button
          onClick={handleRun}
          disabled={running}
          className="inline-flex items-center gap-2 rounded-xl bg-[#174C43] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#103730] disabled:opacity-60"
        >
          <Play className="w-4 h-4" />
          {running ? t("agents.running") : t("agents.runButton")}
        </button>
      </div>

      {/* Mode & Olostep Status Badges */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {catalog && (
          <div className="rounded-2xl bg-[#E8F0EB] border border-[#C5D8CD] px-4 py-3 text-xs font-semibold text-[#174C43] flex flex-wrap items-center justify-between gap-2">
            <span>{catalog.llm_configured ? t("agents.modeLlm") : t("agents.modeRule")}</span>
            <span className="font-mono">Orchestrator: {catalog.orchestrator}</span>
          </div>
        )}
        {olostepStatus && (
          <div
            className={`rounded-2xl border px-4 py-3 text-xs font-semibold flex flex-wrap items-center justify-between gap-2 ${
              olostepStatus.ready
                ? "bg-[#E6F4EA] border-[#B7DFC2] text-[#135A35]"
                : "bg-[#FFFAEB] border-[#FEDF89] text-[#7A3205]"
            }`}
          >
            <span className="inline-flex items-center gap-1.5">
              <Globe className="w-4 h-4" />
              {olostepStatus.ready
                ? "Olostep API: Configured & Ready (backend-only key)"
                : "Olostep API: Not configured (set OLOSTEP_API_KEY in backend/.env) — safe fallback active"}
            </span>
            <span className="font-mono">Cache TTL: {olostepStatus.cache_ttl_hours}h</span>
          </div>
        )}
      </div>

      {/* Interactive Olostep Web Research Panel */}
      <div className="surface-card p-6 space-y-4">
        <div>
          <h2 className="font-bold text-lg text-[#202B29] flex items-center gap-2">
            <Search className="w-5 h-5 text-[#174C43]" />
            Olostep Live Web Research (Family / Doctor / Admin)
          </h2>
          <p className="text-xs text-[#52605B] mt-0.5">
            Queries are sanitized to remove personal medical details before calling Olostep. Results prefer official websites and always display source links and timestamps.
          </p>
        </div>

        <form onSubmit={handleRunOlostep} className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <select
            value={resType}
            onChange={(e) => setResType(e.target.value as any)}
            className="md:col-span-3 rounded-xl border border-[#D4DCD7] bg-white px-3 py-2.5 text-sm font-medium"
          >
            <option value="hospitals">Hospitals (Emergency Agent)</option>
            <option value="doctors">Doctors by Specialty</option>
            <option value="care-services">Care / Physiotherapy Services</option>
            <option value="guidelines">Govt Guidelines & Helplines</option>
          </select>
          <input
            type="text"
            value={city}
            onChange={(e) => setCity(e.target.value)}
            placeholder="City (e.g. Nagpur)"
            disabled={resType === "guidelines"}
            className="md:col-span-2 rounded-xl border border-[#D4DCD7] px-3 py-2.5 text-sm disabled:bg-[#F7F8F6]"
          />
          <input
            type="text"
            value={queryTerm}
            onChange={(e) => setQueryTerm(e.target.value)}
            placeholder={
              resType === "hospitals"
                ? "Optional filter (e.g. cardiac)"
                : resType === "doctors"
                ? "Specialty (e.g. cardiologist)"
                : resType === "care-services"
                ? "e.g. physiotherapy centre"
                : "Topic (e.g. senior citizen helpline)"
            }
            className="md:col-span-5 rounded-xl border border-[#D4DCD7] px-3.5 py-2.5 text-sm"
          />
          <button
            type="submit"
            disabled={researching}
            className="md:col-span-2 rounded-xl bg-[#174C43] px-4 py-2.5 text-sm font-bold text-white hover:bg-[#103730] disabled:opacity-60"
          >
            {researching ? "Searching..." : "Search"}
          </button>
        </form>

        {latestResearch && (
          <div className="rounded-2xl border border-[#C5D8CD] bg-[#F7F8F6] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-bold text-[#174C43]">
                {latestResearch.agent_name} · Mode: {latestResearch.source_mode}
              </span>
              <span className="text-[#52605B]">
                Status: <strong>{latestResearch.status}</strong> · Retrieved{" "}
                {formatDateTime(latestResearch.retrieved_at, lang)}
              </span>
            </div>
            {(latestResearch.answer || latestResearch.note) && (
              <p className="text-sm text-[#202B29]">
                {latestResearch.answer || latestResearch.note}
              </p>
            )}
            {Array.isArray(latestResearch.sources) && latestResearch.sources.length > 0 && (
              <div className="space-y-1">
                <div className="text-xs font-bold text-[#52605B]">Sources:</div>
                {latestResearch.sources.map((s: any, idx: number) => (
                  <a
                    key={`${s.url}-${idx}`}
                    href={s.url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1.5 text-xs font-semibold text-[#397C70] hover:underline"
                  >
                    <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                    <span>{s.title || s.url}</span>
                    {s.is_official && (
                      <span className="rounded bg-[#E8F0EB] px-1.5 py-0.5 text-[10px] text-[#174C43]">
                        Official
                      </span>
                    )}
                  </a>
                ))}
              </div>
            )}
            {latestResearch.disclaimer && (
              <div className="flex items-start gap-2 rounded-xl bg-[#FFFAEB] border border-[#FEDF89] px-3 py-2 text-xs text-[#7A3205]">
                <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5" />
                <span>{latestResearch.disclaimer}</span>
              </div>
            )}
          </div>
        )}
      </div>

      {lastSummary && (
        <div className="rounded-2xl bg-white border-2 border-[#174C43]/30 p-5 space-y-1">
          <div className="text-xs font-bold uppercase tracking-wider text-[#397C70]">
            Latest Real Workflow Summary
          </div>
          <p className="text-sm text-[#202B29] leading-relaxed">{lastSummary}</p>
        </div>
      )}

      {/* LangGraph Agents Pipeline Cards */}
      {catalog && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {catalog.agents.map((ag, idx) => (
            <div key={ag.key} className="surface-card p-5 space-y-2 relative">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-bold uppercase tracking-wider text-[#397C70]">
                  Agent {idx + 1}
                </span>
                {ag.olostep_connected ? (
                  <span className="rounded-full bg-[#E8F0EB] border border-[#C5D8CD] px-2 py-0.5 text-[10px] font-bold text-[#174C43]">
                    Olostep
                  </span>
                ) : (
                  <CheckCircle2 className="w-4 h-4 text-[#174C43]" />
                )}
              </div>
              <h2 className="font-bold text-base text-[#202B29]">
                {pickText(ag.name, ag.name_hi, lang)}
              </h2>
              <p className="text-xs text-[#52605B] leading-relaxed">{ag.description}</p>
            </div>
          ))}
        </div>
      )}

      {/* Olostep Research History */}
      {researchHistory.length > 0 && (
        <div className="surface-card p-6 space-y-4">
          <h2 className="font-bold text-base text-[#202B29]">Olostep Research History</h2>
          <div className="space-y-2.5">
            {researchHistory.map((r) => (
              <div
                key={r.id}
                className="rounded-xl border border-[#E1E6E2] bg-[#F7F8F6] p-3.5 text-xs space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-[#174C43]">
                    {r.agent_name} · {r.research_type} ({r.location})
                  </span>
                  <span className="text-[#74817C]">
                    {r.status} · {formatDateTime(r.retrieved_at, lang)}
                  </span>
                </div>
                <div className="text-[#202B29]">{r.summary}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Agent Execution History */}
      <div className="surface-card p-6 space-y-4">
        <h2 className="font-bold text-base text-[#202B29]">{t("agents.historyTitle")}</h2>
        <div className="space-y-3">
          {logs.map((log) => (
            <div
              key={log.id}
              className="rounded-xl border border-[#E1E6E2] bg-[#F7F8F6]/70 p-4 space-y-1.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="rounded-md bg-[#174C43] px-2 py-0.5 text-[10px] font-bold text-white">
                    Step {log.step_order}
                  </span>
                  <span className="font-bold text-sm text-[#202B29]">{log.agent_name}</span>
                  <span className="font-mono text-[10px] text-[#74817C]">{log.run_id}</span>
                </div>
                <div className="text-[11px] text-[#74817C]">
                  {log.execution_mode} · {formatDateTime(log.created_at, lang)}
                </div>
              </div>
              <div className="text-xs text-[#202B29]">
                <strong>{t("agents.decision")}:</strong> {log.decision}
              </div>
              <div className="text-xs text-[#52605B]">
                <strong>{t("agents.action")}:</strong> {log.action_taken}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
