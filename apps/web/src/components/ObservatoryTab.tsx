"use client";

import type { Run, RunEvent } from "@mosaic/contracts";
import { StatusBadge } from "./StatusBadge";

interface ObservatoryTabProps {
  run: (Run & { tool_calls?: Array<Record<string, unknown>> }) | null;
  events: RunEvent[];
}

export function ObservatoryTab({ run, events }: ObservatoryTabProps) {
  if (!run) {
    return (
      <div className="card">
        <div className="alert alert-info">
          Select or execute a run in the Reasoning Studio to inspect tool traces, latencies, and budget telemetry.
        </div>
      </div>
    );
  }

  const toolCalls = run.tool_calls || [];
  const usage = run.budget_usage || {};

  return (
    <div className="stack">
      <div className="card">
        <div className="card-title">
          <span>Observatory — Run Telemetry &amp; Budget Usage</span>
          <StatusBadge status={run.status} />
        </div>
        <div className="grid-4">
          <div className="card" style={{ background: "var(--surface-alt)" }}>
            <div className="field-label">RUN / TRACE ID</div>
            <div className="mono" style={{ wordBreak: "break-all" }}>
              Run: {run.id}
            </div>
            <div className="mono" style={{ wordBreak: "break-all", color: "var(--muted)" }}>
              Trace: {run.trace_id}
            </div>
          </div>
          <div className="card" style={{ background: "var(--surface-alt)" }}>
            <div className="field-label">WALL TIME</div>
            <div style={{ fontSize: "1.25rem", fontWeight: 700 }}>
              {String(usage.wall_time_seconds ?? "—")} s
            </div>
          </div>
          <div className="card" style={{ background: "var(--surface-alt)" }}>
            <div className="field-label">TOOL / MODEL CALLS</div>
            <div style={{ fontSize: "1.25rem", fontWeight: 700 }}>
              {String(usage.tool_calls ?? toolCalls.length)} tools · {String(usage.model_calls ?? 0)} model
            </div>
          </div>
          <div className="card" style={{ background: "var(--surface-alt)" }}>
            <div className="field-label">RETRIEVAL / RETRIES</div>
            <div style={{ fontSize: "1.25rem", fontWeight: 700 }}>
              {String(usage.retrieval_iterations ?? 0)} retrieval · {String(usage.retries ?? 0)} retries
            </div>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-title">Tool Executions ({toolCalls.length})</div>
        {toolCalls.length === 0 ? (
          <div className="mono" style={{ color: "var(--muted)" }}>
            No tool call records persisted yet.
          </div>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Tool</th>
                <th>Version</th>
                <th>Status</th>
                <th>Duration</th>
                <th>Summary</th>
              </tr>
            </thead>
            <tbody>
              {toolCalls.map((tc, i) => (
                <tr key={String(tc.id || i)}>
                  <td className="mono">{String(tc.tool_name)}</td>
                  <td className="mono">{String(tc.tool_version)}</td>
                  <td>
                    <StatusBadge status={String(tc.status)} />
                  </td>
                  <td className="mono">{String(tc.duration_ms)} ms</td>
                  <td className="mono" style={{ maxWidth: 420, wordBreak: "break-word" }}>
                    {JSON.stringify(tc.output_summary)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="card">
        <div className="card-title">Ordered RunEvent Stream ({events.length})</div>
        <table className="table">
          <thead>
            <tr>
              <th>#</th>
              <th>Event Type</th>
              <th>Occurred At</th>
              <th>Payload</th>
            </tr>
          </thead>
          <tbody>
            {events.map((ev) => (
              <tr key={ev.event_id}>
                <td className="mono">{ev.sequence}</td>
                <td className="mono">{ev.type}</td>
                <td className="mono">{new Date(ev.occurred_at).toLocaleTimeString()}</td>
                <td className="mono" style={{ maxWidth: 520, wordBreak: "break-word" }}>
                  {JSON.stringify(ev.payload)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
