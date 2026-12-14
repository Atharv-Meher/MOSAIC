"use client";

import { useEffect, useState } from "react";
import { Play, RefreshCw } from "lucide-react";
import { getLatestBenchmark, triggerBenchmark } from "@/lib/api";
import { StatusBadge } from "./StatusBadge";

interface WorkflowSummary {
  pass_count: number;
  total: number;
  pass_rate: number;
  wilson_95_ci: [number, number];
  avg_tool_calls: number;
  avg_wall_time_seconds: number;
}

interface CaseRow {
  case_id: string;
  track: string;
  final_status: string;
  result_status: string;
  expected_ok: boolean;
  checks_passed: number;
  checks_failed: number;
  tool_calls: number;
  wall_time_seconds: number;
}

export function ModelLabTab() {
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadReport() {
    setLoading(true);
    setError(null);
    try {
      const data = await getLatestBenchmark();
      setReport(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load benchmark");
    } finally {
      setLoading(false);
    }
  }

  async function runFresh() {
    setLoading(true);
    setError(null);
    try {
      const data = await triggerBenchmark();
      setReport(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to run benchmark");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadReport();
  }, []);

  const workflows = (report?.workflows || {}) as Record<string, WorkflowSummary>;
  const retrieval = (report?.retrieval_track_c || {}) as Record<string, unknown>;
  const cases = (report?.cases || {}) as Record<string, CaseRow[]>;
  const limitations = (report?.limitations || []) as string[];

  return (
    <div className="stack">
      <div className="card">
        <div className="card-title">
          <span>Model Lab — MOSAIC-Bench (Baseline vs Adaptive Heuristic)</span>
          <div className="row">
            <button className="btn btn-sm" onClick={() => void loadReport()} disabled={loading}>
              <RefreshCw size={14} /> Refresh
            </button>
            <button className="btn btn-primary btn-sm" onClick={() => void runFresh()} disabled={loading}>
              <Play size={14} /> {loading ? "Running..." : "Run MOSAIC-Bench"}
            </button>
          </div>
        </div>
        {error && <div className="alert alert-error">{error}</div>}
        {report && (
          <div className="stack">
            <div className="grid-4">
              {Object.entries(workflows).map(([name, w]) => (
                <div key={name} className="card" style={{ background: "var(--surface-alt)" }}>
                  <div className="field-label">{name.toUpperCase()} WORKFLOW</div>
                  <div style={{ fontSize: "1.35rem", fontWeight: 700 }}>
                    {(w.pass_rate * 100).toFixed(1)}% ({w.pass_count}/{w.total})
                  </div>
                  <div className="mono" style={{ color: "var(--muted)" }}>
                    95% Wilson CI: [{w.wilson_95_ci[0]}, {w.wilson_95_ci[1]}]
                  </div>
                  <div className="mono">
                    Avg tools: {w.avg_tool_calls} · Avg time: {w.avg_wall_time_seconds}s
                  </div>
                </div>
              ))}
              <div className="card" style={{ background: "var(--surface-alt)" }}>
                <div className="field-label">TRACK C — RETRIEVALOS</div>
                <div style={{ fontSize: "1.1rem", fontWeight: 700 }}>
                  Recall@3: {String(retrieval.recall_at_3 ?? "—")} · MRR: {String(retrieval.mrr ?? "—")}
                </div>
                <div className="mono">nDCG@3: {String(retrieval.ndcg_at_3 ?? "—")}</div>
                <div className="mono">
                  Quarantined injections: {String(retrieval.quarantined_injection_count ?? 0)}
                </div>
              </div>
            </div>

            <div className="grid-2">
              {(["baseline", "adaptive"] as const).map((mode) => (
                <div key={mode}>
                  <h4 style={{ margin: "0.25rem 0 0.5rem" }}>{mode.toUpperCase()} Cases</h4>
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Case</th>
                        <th>Track</th>
                        <th>Status</th>
                        <th>Checks</th>
                        <th>Tools</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(cases[mode] || []).map((c) => (
                        <tr key={c.case_id}>
                          <td className="mono">{c.case_id}</td>
                          <td>{c.track}</td>
                          <td>
                            <StatusBadge status={c.final_status} />
                          </td>
                          <td className="mono">
                            {c.checks_passed} pass / {c.checks_failed} fail
                          </td>
                          <td className="mono">{c.tool_calls}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>

            {limitations.length > 0 && (
              <div className="alert alert-info">
                <strong>Benchmark Limitations:</strong>
                <ul style={{ margin: "0.35rem 0 0 1.2rem", padding: 0 }}>
                  {limitations.map((lim, i) => (
                    <li key={i}>{lim}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
