"use client";

import { useEffect, useState } from "react";
import {
  Activity,
  BookOpen,
  Compass,
  FlaskConical,
  FolderKanban,
  LayoutDashboard,
  Play,
  Plus,
  Sigma,
  Square,
  Trash2,
  Upload,
} from "lucide-react";
import type {
  Artifact,
  RequestedDomain,
  ResultEnvelope,
  Run,
  RunEvent,
  WorkflowType,
  Workspace,
} from "@mosaic/contracts";
import {
  cancelRun,
  checkHealth,
  createProblem,
  createRun,
  createWorkspace,
  deleteWorkspace,
  getApiBaseUrl,
  getRun,
  getRunEvents,
  getRunResult,
  listRuns,
  listWorkspaces,
  submitIrCorrection,
  uploadArtifact,
} from "@/lib/api";
import { MathText } from "@/components/MathText";
import { ModelLabTab } from "@/components/ModelLabTab";
import { ObservatoryTab } from "@/components/ObservatoryTab";
import { StatusBadge } from "@/components/StatusBadge";

type TabId = "dashboard" | "studio" | "math_lab" | "research" | "model_lab" | "observatory";
type RightTab = "ir" | "verification" | "evidence" | "timeline";

const EXAMPLE_TASKS: Array<{
  title: string;
  description: string;
  domain: RequestedDomain;
  instruction: string;
  workflow: WorkflowType | "compare";
}> = [
  {
    title: "Journey A — Geometry Right Triangle",
    description: "Cartesian triangle ABC with exact Euclidean angle and side checks.",
    domain: "geometry",
    instruction: "Right triangle ABC with A=(0,0), B=(3,0), C=(0,4). Find angle_BAC and length_BC.",
    workflow: "baseline",
  },
  {
    title: "Symbolic Algebra System",
    description: "Solve linear system via SymPy and verify by independent substitution + SciPy root.",
    domain: "algebra",
    instruction: "Solve for x and y: x + y = 10, x - y = 2",
    workflow: "baseline",
  },
  {
    title: "Symbolic Calculus Derivative",
    description: "Differentiate polynomial and verify with central finite differences.",
    domain: "calculus",
    instruction: "Find the derivative of x^3 + 2*x",
    workflow: "adaptive",
  },
  {
    title: "Journey C — Baseline vs Adaptive",
    description: "Run identical problem under fixed baseline and adaptive utility controller.",
    domain: "algebra",
    instruction: "Solve for x: 2*x + 3 = 11",
    workflow: "compare",
  },
];

const TERMINAL = new Set(["succeeded", "unsupported", "inconclusive", "failed", "cancelled"]);

export default function MosaicWorkbenchPage() {
  const [activeTab, setActiveTab] = useState<TabId>("studio");
  const [rightTab, setRightTab] = useState<RightTab>("verification");
  const [health, setHealth] = useState<{
    status: string;
    model_provider?: string;
    model_name?: string;
    available_models?: string[];
  } | null>(null);

  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [selectedWorkspaceId, setSelectedWorkspaceId] = useState<string>("");
  const [newWorkspaceName, setNewWorkspaceName] = useState<string>("");

  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [instruction, setInstruction] = useState<string>(EXAMPLE_TASKS[0].instruction);
  const [domain, setDomain] = useState<RequestedDomain>("auto");
  const [workflowChoice, setWorkflowChoice] = useState<WorkflowType | "compare">("baseline");
  const [modelChoice, setModelChoice] = useState<string>("");
  const [maxWallTime, setMaxWallTime] = useState<number>(180);
  const [maxToolCalls, setMaxToolCalls] = useState<number>(20);
  const [maxModelCalls, setMaxModelCalls] = useState<number>(5);

  const [recentRuns, setRecentRuns] = useState<Run[]>([]);
  const [currentRun, setCurrentRun] = useState<(Run & { tool_calls?: Array<Record<string, unknown>> }) | null>(null);
  const [compareRun, setCompareRun] = useState<Run | null>(null);
  const [compareResult, setCompareResult] = useState<ResultEnvelope | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [result, setResult] = useState<ResultEnvelope | null>(null);

  const [irDraft, setIrDraft] = useState<string>("");
  const [busy, setBusy] = useState<boolean>(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  async function refreshMetadata() {
    try {
      const [h, ws, runsRes] = await Promise.all([checkHealth(), listWorkspaces(), listRuns()]);
      setHealth(h);
      setWorkspaces(ws.items);
      if (!selectedWorkspaceId && ws.items.length > 0) {
        setSelectedWorkspaceId(ws.items[0].id);
      }
      setRecentRuns(runsRes.items);
    } catch (e) {
      setErrorBanner(
        e instanceof Error
          ? `Backend API (${getApiBaseUrl()}) unreachable: ${e.message}`
          : "Backend API unreachable"
      );
    }
  }

  useEffect(() => {
    void refreshMetadata();
  }, []);

  // Poll active run until terminal or needs_input
  useEffect(() => {
    if (!currentRun) return;
    if (TERMINAL.has(currentRun.status) || currentRun.status === "needs_input") {
      return;
    }
    const timer = setInterval(async () => {
      try {
        const updated = await getRun(currentRun.id);
        setCurrentRun(updated);
        if (updated.ir) {
          setIrDraft(JSON.stringify(updated.ir, null, 2));
        }
        const evRes = await getRunEvents(currentRun.id, 0);
        setEvents(evRes.items);
        if (TERMINAL.has(updated.status) || updated.status === "needs_input") {
          const resWrap = await getRunResult(currentRun.id);
          if (!resWrap.pending) {
            setResult(resWrap.data as ResultEnvelope);
          }
          const runsRes = await listRuns();
          setRecentRuns(runsRes.items);
        }
      } catch {
        // ignore transient poll error
      }
    }, 600);
    return () => clearInterval(timer);
  }, [currentRun?.id, currentRun?.status]);

  // Poll compareRun if comparing baseline vs adaptive
  useEffect(() => {
    if (!compareRun || TERMINAL.has(compareRun.status)) return;
    const timer = setInterval(async () => {
      try {
        const updated = await getRun(compareRun.id);
        setCompareRun(updated);
        if (TERMINAL.has(updated.status)) {
          const resWrap = await getRunResult(compareRun.id);
          if (!resWrap.pending) setCompareResult(resWrap.data as ResultEnvelope);
        }
      } catch {
        // ignore
      }
    }, 600);
    return () => clearInterval(timer);
  }, [compareRun?.id, compareRun?.status]);

  async function ensureWorkspace(): Promise<string> {
    if (selectedWorkspaceId) return selectedWorkspaceId;
    const ws = await createWorkspace(newWorkspaceName.trim() || "Default Research Workspace");
    setWorkspaces((prev) => [ws, ...prev]);
    setSelectedWorkspaceId(ws.id);
    setNewWorkspaceName("");
    return ws.id;
  }

  async function handleCreateWorkspace() {
    if (!newWorkspaceName.trim()) return;
    setErrorBanner(null);
    try {
      const ws = await createWorkspace(newWorkspaceName.trim());
      setWorkspaces((prev) => [ws, ...prev]);
      setSelectedWorkspaceId(ws.id);
      setNewWorkspaceName("");
    } catch (e) {
      setErrorBanner(e instanceof Error ? e.message : "Failed to create workspace");
    }
  }

  async function handleDeleteWorkspace(id: string) {
    setErrorBanner(null);
    try {
      await deleteWorkspace(id);
      setWorkspaces((prev) => prev.filter((w) => w.id !== id));
      if (selectedWorkspaceId === id) setSelectedWorkspaceId("");
    } catch (e) {
      setErrorBanner(e instanceof Error ? e.message : "Failed to delete workspace");
    }
  }

  async function handleFileUpload(files: FileList | null) {
    if (!files || files.length === 0) return;
    setErrorBanner(null);
    setBusy(true);
    try {
      const uploaded: Artifact[] = [];
      for (const f of Array.from(files)) {
        const purpose = f.name.toLowerCase().endsWith(".csv")
          ? "dataset"
          : f.name.toLowerCase().endsWith(".pdf")
          ? "reference"
          : "problem_input";
        const art = await uploadArtifact(f, purpose);
        uploaded.push(art);
      }
      setArtifacts((prev) => [...prev, ...uploaded]);
    } catch (e) {
      setErrorBanner(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleStartRun() {
    if (!instruction.trim()) {
      setErrorBanner("Please enter a problem instruction.");
      return;
    }
    setErrorBanner(null);
    setBusy(true);
    setResult(null);
    setCompareResult(null);
    setCompareRun(null);
    setEvents([]);

    try {
      const wsId = await ensureWorkspace();
      const prob = await createProblem({
        workspace_id: wsId,
        instruction,
        artifact_ids: artifacts.map((a) => a.id),
        requested_domain: domain,
      });

      const budget = {
        max_wall_time_seconds: maxWallTime,
        max_model_calls: maxModelCalls,
        max_tool_calls: maxToolCalls,
        max_retrieval_iterations: 3,
      };

      if (workflowChoice === "compare") {
        const [rBase, rAdapt] = await Promise.all([
          createRun(prob.id, { workflow: "baseline", budget, modelName: modelChoice || undefined }),
          createRun(prob.id, { workflow: "adaptive", budget, modelName: modelChoice || undefined }),
        ]);
        setCurrentRun(rBase);
        setCompareRun(rAdapt);
      } else {
        const r = await createRun(prob.id, {
          workflow: workflowChoice,
          budget,
          modelName: modelChoice || undefined,
        });
        setCurrentRun(r);
      }
      setActiveTab("studio");
    } catch (e) {
      setErrorBanner(e instanceof Error ? e.message : "Failed to start run");
    } finally {
      setBusy(false);
    }
  }

  async function handleLoadRun(runId: string) {
    setErrorBanner(null);
    try {
      const [r, evs, resWrap] = await Promise.all([
        getRun(runId),
        getRunEvents(runId, 0),
        getRunResult(runId),
      ]);
      setCurrentRun(r);
      setEvents(evs.items);
      if (r.ir) setIrDraft(JSON.stringify(r.ir, null, 2));
      setResult(resWrap.pending ? null : (resWrap.data as ResultEnvelope));
      setActiveTab("studio");
    } catch (e) {
      setErrorBanner(e instanceof Error ? e.message : "Failed to load run");
    }
  }

  async function handleCancelRun() {
    if (!currentRun) return;
    try {
      await cancelRun(currentRun.id);
      const updated = await getRun(currentRun.id);
      setCurrentRun(updated);
    } catch (e) {
      setErrorBanner(e instanceof Error ? e.message : "Failed to cancel run");
    }
  }

  async function handleSubmitIrCorrection() {
    if (!currentRun) return;
    setErrorBanner(null);
    try {
      const parsed = JSON.parse(irDraft) as Record<string, unknown>;
      const updated = await submitIrCorrection(currentRun.id, parsed);
      setCurrentRun(updated);
    } catch (e) {
      setErrorBanner(e instanceof Error ? e.message : "Invalid IR JSON or submission error");
    }
  }

  const activeIr = result?.ir || currentRun?.ir || null;
  const apiBase = getApiBaseUrl();

  return (
    <div>
      <header className="topbar">
        <div className="brand">
          <Compass size={22} aria-hidden="true" />
          <div>
            <div className="brand-title">MOSAIC 2.0</div>
            <div className="brand-sub">
              Multimodal Orchestrated Scientific &amp; Analytical Intelligence
            </div>
          </div>
        </div>

        <nav className="nav-tabs" aria-label="Primary workbench views">
          {(
            [
              ["dashboard", "Dashboard", LayoutDashboard],
              ["studio", "Reasoning Studio", FolderKanban],
              ["math_lab", "Math Lab", Sigma],
              ["research", "Research Explorer", BookOpen],
              ["model_lab", "Model Lab", FlaskConical],
              ["observatory", "Observatory", Activity],
            ] as const
          ).map(([id, label, Icon]) => (
            <button
              key={id}
              className={`nav-tab ${activeTab === id ? "active" : ""}`}
              onClick={() => setActiveTab(id)}
            >
              <Icon size={15} aria-hidden="true" />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="row">
          <span className="mono" style={{ fontSize: "0.75rem", color: "#cbd5e1" }}>
            API: {health ? `${health.status} (${health.model_provider || "mock"} · ${health.model_name || "default"})` : "checking..."}
          </span>
        </div>
      </header>

      <main className="page-wrap">
        {errorBanner && (
          <div className="alert alert-error" role="alert">
            <strong>Actionable error:</strong> {errorBanner}
          </div>
        )}

        {activeTab === "dashboard" && (
          <div className="stack">
            <div className="card">
              <div className="card-title">Example Tasks (MVP Journeys A, B, C)</div>
              <div className="grid-2">
                {EXAMPLE_TASKS.map((ex) => (
                  <div key={ex.title} className="card" style={{ background: "var(--surface-alt)" }}>
                    <div style={{ fontWeight: 700, marginBottom: "0.25rem" }}>{ex.title}</div>
                    <p style={{ margin: "0 0 0.6rem", fontSize: "0.85rem", color: "var(--muted)" }}>
                      {ex.description}
                    </p>
                    <button
                      className="btn btn-primary btn-sm"
                      onClick={() => {
                        setInstruction(ex.instruction);
                        setDomain(ex.domain);
                        setWorkflowChoice(ex.workflow);
                        setActiveTab("studio");
                      }}
                    >
                      Load into Studio
                    </button>
                  </div>
                ))}
              </div>
            </div>

            <div className="grid-2">
              <div className="card">
                <div className="card-title">Workspaces ({workspaces.length})</div>
                <div className="row" style={{ marginBottom: "0.75rem" }}>
                  <input
                    className="input"
                    style={{ flex: 1 }}
                    placeholder="New workspace name..."
                    value={newWorkspaceName}
                    onChange={(e) => setNewWorkspaceName(e.target.value)}
                  />
                  <button className="btn btn-primary btn-sm" onClick={() => void handleCreateWorkspace()}>
                    <Plus size={14} /> Create
                  </button>
                </div>
                <table className="table">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Created</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {workspaces.map((ws) => (
                      <tr key={ws.id}>
                        <td>{ws.name}</td>
                        <td className="mono">{new Date(ws.created_at).toLocaleString()}</td>
                        <td>
                          <div className="row">
                            <button
                              className="btn btn-sm"
                              onClick={() => {
                                setSelectedWorkspaceId(ws.id);
                                setActiveTab("studio");
                              }}
                            >
                              Select
                            </button>
                            <button
                              className="btn btn-sm"
                              aria-label={`Delete workspace ${ws.name}`}
                              onClick={() => void handleDeleteWorkspace(ws.id)}
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="card">
                <div className="card-title">Recent Runs ({recentRuns.length})</div>
                <table className="table">
                  <thead>
                    <tr>
                      <th>Run ID</th>
                      <th>Workflow</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recentRuns.map((r) => (
                      <tr key={r.id}>
                        <td className="mono">{r.id.slice(0, 8)}…</td>
                        <td className="mono">{r.workflow}</td>
                        <td>
                          <StatusBadge status={r.status} />
                        </td>
                        <td>
                          <button className="btn btn-sm" onClick={() => void handleLoadRun(r.id)}>
                            Inspect
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {activeTab === "studio" && (
          <div className="three-panel">
            {/* LEFT PANEL: Sources & Problem Config */}
            <section className="card stack" aria-label="Problem configuration">
              <div className="card-title">1. Sources &amp; Problem</div>

              <div>
                <label className="field-label" htmlFor="ws-select">
                  Workspace
                </label>
                <select
                  id="ws-select"
                  className="select"
                  value={selectedWorkspaceId}
                  onChange={(e) => setSelectedWorkspaceId(e.target.value)}
                >
                  <option value="">Auto-create workspace</option>
                  {workspaces.map((ws) => (
                    <option key={ws.id} value={ws.id}>
                      {ws.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="field-label" htmlFor="file-upload">
                  Upload Attachments (PNG, JPEG, WebP, PDF, CSV · max 20 MB)
                </label>
                <label
                  htmlFor="file-upload"
                  className="btn"
                  style={{ width: "100%", borderStyle: "dashed", padding: "0.75rem" }}
                >
                  <Upload size={15} /> Choose Image / PDF / CSV
                </label>
                <input
                  id="file-upload"
                  type="file"
                  multiple
                  accept=".png,.jpg,.jpeg,.webp,.pdf,.csv"
                  style={{ display: "none" }}
                  onChange={(e) => void handleFileUpload(e.target.files)}
                />
                <div style={{ fontSize: "0.74rem", color: "var(--muted)", marginTop: "0.3rem" }}>
                  Privacy notice: uploaded files are processed locally when MODEL_PROVIDER=mock and stored under immutable SHA-256 keys.
                </div>
              </div>

              {artifacts.length > 0 && (
                <div className="stack" style={{ gap: "0.35rem" }}>
                  {artifacts.map((a) => (
                    <div
                      key={a.id}
                      className="row"
                      style={{
                        justifyContent: "space-between",
                        padding: "0.35rem 0.5rem",
                        background: "var(--surface-alt)",
                        borderRadius: 6,
                        fontSize: "0.8rem",
                      }}
                    >
                      <span className="mono">{a.filename}</span>
                      <button
                        className="btn btn-sm"
                        onClick={() => setArtifacts((prev) => prev.filter((x) => x.id !== a.id))}
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                </div>
              )}

              <div>
                <label className="field-label" htmlFor="instruction-input">
                  Problem Instruction
                </label>
                <textarea
                  id="instruction-input"
                  className="textarea"
                  value={instruction}
                  onChange={(e) => setInstruction(e.target.value)}
                  placeholder="Enter a math, geometry, calculus, or dataset analysis instruction..."
                />
              </div>

              <div className="grid-2" style={{ gap: "0.5rem" }}>
                <div>
                  <label className="field-label" htmlFor="domain-select">
                    Domain
                  </label>
                  <select
                    id="domain-select"
                    className="select"
                    value={domain}
                    onChange={(e) => setDomain(e.target.value as RequestedDomain)}
                  >
                    <option value="auto">Auto-detect</option>
                    <option value="geometry">Geometry</option>
                    <option value="algebra">Algebra</option>
                    <option value="calculus">Calculus</option>
                    <option value="linear_algebra">Linear Algebra</option>
                    <option value="statistics">Statistics (CSV)</option>
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="workflow-select">
                    Workflow Policy
                  </label>
                  <select
                    id="workflow-select"
                    className="select"
                    value={workflowChoice}
                    onChange={(e) => setWorkflowChoice(e.target.value as WorkflowType | "compare")}
                  >
                    <option value="baseline">Baseline (fixed)</option>
                    <option value="adaptive">Adaptive (heuristic)</option>
                    <option value="compare">Compare Both (Journey C)</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="field-label" htmlFor="model-select">
                  Vision / Model
                </label>
                <select
                  id="model-select"
                  className="select"
                  value={modelChoice}
                  onChange={(e) => setModelChoice(e.target.value)}
                >
                  <option value="">
                    Server default ({health?.model_name || "qwen3-vl:2b"})
                  </option>
                  {(health?.available_models || ["qwen3-vl:2b", "qwen3-vl:4b"]).map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid-2" style={{ gap: "0.5rem" }}>
                <div>
                  <label className="field-label" htmlFor="budget-wall">
                    Max Wall (s)
                  </label>
                  <input
                    id="budget-wall"
                    type="number"
                    className="input"
                    min={5}
                    max={900}
                    value={maxWallTime}
                    onChange={(e) => setMaxWallTime(Number(e.target.value))}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="budget-tools">
                    Max Tool Calls
                  </label>
                  <input
                    id="budget-tools"
                    type="number"
                    className="input"
                    min={1}
                    max={100}
                    value={maxToolCalls}
                    onChange={(e) => setMaxToolCalls(Number(e.target.value))}
                  />
                </div>
              </div>

              <div className="row">
                <button
                  className="btn btn-primary"
                  style={{ flex: 1 }}
                  disabled={busy}
                  onClick={() => void handleStartRun()}
                >
                  <Play size={15} /> {busy ? "Submitting..." : "Run Analysis"}
                </button>
                {currentRun && !TERMINAL.has(currentRun.status) && (
                  <button className="btn btn-danger" onClick={() => void handleCancelRun()}>
                    <Square size={14} /> Cancel
                  </button>
                )}
              </div>
            </section>

            {/* CENTER PANEL: Work Area, Outputs, Plots & Report */}
            <section className="card stack" aria-label="Work area and verified results">
              <div className="card-title">
                <span>2. Work Area &amp; Verified Output</span>
                {currentRun && <StatusBadge status={result?.status || currentRun.status} />}
              </div>

              {artifacts.some((a) => a.media_type.startsWith("image/")) && (
                <div>
                  <div className="field-label">Uploaded Diagram Preview</div>
                  <div className="row">
                    {artifacts
                      .filter((a) => a.media_type.startsWith("image/"))
                      .map((a) => (
                        <img
                          key={a.id}
                          src={`${apiBase}${a.download_url}`}
                          alt={a.filename}
                          style={{
                            maxHeight: 220,
                            border: "1px solid var(--border)",
                            borderRadius: 8,
                            background: "#fff",
                          }}
                        />
                      ))}
                  </div>
                </div>
              )}

              {!currentRun && (
                <div className="alert alert-info">
                  Submit a problem or load an example from the Dashboard to inspect the Mathematical IR, deterministic solver outputs, plots, and independent verification checks.
                </div>
              )}

              {currentRun && !result && (
                <div className="alert alert-info">
                  Run <span className="mono">{currentRun.id}</span> is currently{" "}
                  <strong>{currentRun.status}</strong>…
                </div>
              )}

              {result && (
                <div className="stack">
                  <div className="alert alert-info" style={{ marginBottom: 0 }}>
                    <strong>Summary:</strong> {result.summary}
                  </div>

                  <div>
                    <div className="field-label">Computed Outputs &amp; Derivation</div>
                    <pre className="pre-box">{JSON.stringify(result.outputs, null, 2)}</pre>
                  </div>

                  {result.artifacts &&
                    result.artifacts.some((a) => a.kind === "plot") && (
                      <div>
                        <div className="field-label">Generated Diagnostic Plots</div>
                        {result.artifacts
                          .filter((a) => a.kind === "plot")
                          .map((a) => (
                            <img
                              key={String(a.id)}
                              src={`${apiBase}${String(a.download_url)}`}
                              alt="Diagnostic regression and residual plot"
                              style={{
                                width: "100%",
                                borderRadius: 8,
                                border: "1px solid var(--border)",
                              }}
                            />
                          ))}
                      </div>
                    )}

                  {result.artifacts && result.artifacts.length > 0 && (
                    <div>
                      <div className="field-label">Downloadable Artifacts</div>
                      <div className="row">
                        {result.artifacts.map((a) => (
                          <a
                            key={String(a.id)}
                            className="btn btn-sm"
                            href={`${apiBase}${String(a.download_url)}`}
                            target="_blank"
                            rel="noreferrer"
                          >
                            Download {String(a.filename)}
                          </a>
                        ))}
                      </div>
                    </div>
                  )}

                  {result.limitations.length > 0 && (
                    <div className="alert alert-warn" style={{ marginBottom: 0 }}>
                      <strong>Limitations &amp; Uncertainty:</strong>
                      <ul style={{ margin: "0.25rem 0 0 1.2rem", padding: 0 }}>
                        {result.limitations.map((lim, idx) => (
                          <li key={idx}>{lim}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {result.reproducibility && (
                    <div className="mono" style={{ fontSize: "0.76rem", color: "var(--muted)" }}>
                      Reproducibility: {String(result.reproducibility.reproducibility_level)} ·
                      Solver: {String(result.reproducibility.solver || "none")} ·
                      Seed: {String(result.reproducibility.seed ?? "—")} ·
                      Trace: {result.trace_id}
                    </div>
                  )}
                </div>
              )}

              {compareRun && (
                <div className="card" style={{ background: "var(--surface-alt)" }}>
                  <div className="card-title">
                    <span>Baseline vs Adaptive Comparison (Journey C)</span>
                    <StatusBadge status={compareRun.status} />
                  </div>
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Metric</th>
                        <th>Baseline</th>
                        <th>Adaptive Heuristic</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td>Status</td>
                        <td>{result?.status || currentRun?.status}</td>
                        <td>{compareResult?.status || compareRun.status}</td>
                      </tr>
                      <tr>
                        <td>Checks Passed</td>
                        <td className="mono">{String(result?.metrics?.checks_passed ?? "—")}</td>
                        <td className="mono">{String(compareResult?.metrics?.checks_passed ?? "—")}</td>
                      </tr>
                      <tr>
                        <td>Tool Calls</td>
                        <td className="mono">{String(result?.metrics?.tool_calls ?? "—")}</td>
                        <td className="mono">{String(compareResult?.metrics?.tool_calls ?? "—")}</td>
                      </tr>
                      <tr>
                        <td>Wall Time (s)</td>
                        <td className="mono">{String(result?.metrics?.wall_time_seconds ?? "—")}</td>
                        <td className="mono">{String(compareResult?.metrics?.wall_time_seconds ?? "—")}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {/* RIGHT PANEL: IR, Verification, Evidence, Timeline */}
            <section className="card stack" aria-label="Inspection panel">
              <div className="row" style={{ borderBottom: "1px solid var(--border)", paddingBottom: "0.5rem" }}>
                {(
                  [
                    ["verification", "Checks"],
                    ["ir", "Math IR"],
                    ["evidence", "Evidence"],
                    ["timeline", "Events"],
                  ] as const
                ).map(([tid, label]) => (
                  <button
                    key={tid}
                    className={`btn btn-sm ${rightTab === tid ? "btn-primary" : ""}`}
                    onClick={() => setRightTab(tid)}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {rightTab === "verification" && (
                <div className="stack">
                  {(!result || result.verification.length === 0) ? (
                    <div className="mono" style={{ color: "var(--muted)" }}>
                      No independent verification checks recorded yet.
                    </div>
                  ) : (
                    result.verification.map((chk, idx) => (
                      <div
                        key={chk.check_id || idx}
                        className="card"
                        style={{ background: "var(--surface-alt)", padding: "0.7rem" }}
                      >
                        <div className="row" style={{ justifyContent: "space-between", marginBottom: "0.3rem" }}>
                          <strong className="mono">{chk.check_type}</strong>
                          <StatusBadge status={chk.status} />
                        </div>
                        <div className="mono" style={{ color: "var(--muted)", fontSize: "0.75rem" }}>
                          Method: {chk.method}
                          {chk.tolerance != null ? ` · tol=${chk.tolerance}` : ""}
                        </div>
                        <div style={{ fontSize: "0.83rem", marginTop: "0.25rem" }}>
                          {chk.explanation}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}

              {rightTab === "ir" && (
                <div className="stack">
                  {currentRun?.status === "needs_input" && (
                    <div className="alert alert-warn">
                      IR validation requires clarification. Edit the JSON below and submit to resume solving.
                    </div>
                  )}
                  <textarea
                    className="textarea mono"
                    style={{ minHeight: 340 }}
                    value={irDraft || (activeIr ? JSON.stringify(activeIr, null, 2) : "")}
                    onChange={(e) => setIrDraft(e.target.value)}
                    readOnly={currentRun?.status !== "needs_input"}
                    aria-label="Mathematical IR JSON"
                  />
                  {currentRun?.status === "needs_input" && (
                    <button
                      className="btn btn-primary"
                      onClick={() => void handleSubmitIrCorrection()}
                    >
                      Submit IR Correction &amp; Resume
                    </button>
                  )}
                </div>
              )}

              {rightTab === "evidence" && (
                <div className="stack">
                  {(!result || result.evidence.length === 0) ? (
                    <div className="mono" style={{ color: "var(--muted)" }}>
                      No extracted or retrieved evidence items.
                    </div>
                  ) : (
                    result.evidence.map((ev, i) => (
                      <div
                        key={String(ev.evidence_id || i)}
                        className="card"
                        style={{ background: "var(--surface-alt)", padding: "0.65rem" }}
                      >
                        <div className="row" style={{ justifyContent: "space-between" }}>
                          <span className="mono">{String(ev.kind)}</span>
                          {ev.rrf_score != null && (
                            <span className="mono">RRF={String(ev.rrf_score)}</span>
                          )}
                        </div>
                        <div style={{ fontSize: "0.82rem", marginTop: "0.25rem", wordBreak: "break-word" }}>
                          {typeof ev.content === "string"
                            ? ev.content
                            : JSON.stringify(ev.content)}
                        </div>
                        {ev.location != null && (
                          <div className="mono" style={{ color: "var(--muted)", marginTop: "0.2rem" }}>
                            Location: {JSON.stringify(ev.location)}
                          </div>
                        )}
                      </div>
                    ))
                  )}
                </div>
              )}

              {rightTab === "timeline" && (
                <div className="stack">
                  {events.map((ev) => (
                    <div
                      key={ev.event_id}
                      style={{
                        borderLeft: "3px solid var(--accent)",
                        paddingLeft: "0.6rem",
                        fontSize: "0.8rem",
                      }}
                    >
                      <div className="mono">
                        #{ev.sequence} <strong>{ev.type}</strong>
                      </div>
                      <div className="mono" style={{ color: "var(--muted)" }}>
                        {JSON.stringify(ev.payload)}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        )}

        {activeTab === "math_lab" && (
          <div className="card stack">
            <div className="card-title">Math Lab — Typed Mathematical IR Inspector</div>
            {!activeIr ? (
              <div className="alert alert-info">Run a problem in Reasoning Studio to inspect its Mathematical IR.</div>
            ) : (
              <div className="stack">
                <div className="row">
                  <span className="mono">Schema: v{String(activeIr.schema_version)}</span>
                  <span className="mono">Domain: {String(activeIr.domain)}</span>
                  <StatusBadge status={String((activeIr.validation as Record<string, unknown>)?.status || "valid")} />
                </div>
                {Array.isArray(activeIr.expressions) && activeIr.expressions.length > 0 && (
                  <div>
                    <div className="field-label">Rendered Expressions (KaTeX)</div>
                    <div className="stack">
                      {activeIr.expressions.map((e, idx) => (
                        <div key={idx} className="card" style={{ background: "var(--surface-alt)" }}>
                          <MathText latex={String(e.latex || "")} displayMode />
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                <pre className="pre-box">{JSON.stringify(activeIr, null, 2)}</pre>
              </div>
            )}
          </div>
        )}

        {activeTab === "research" && (
          <div className="card stack">
            <div className="card-title">Research Explorer — RetrievalOS Evidence &amp; Provenance</div>
            {!result || result.evidence.length === 0 ? (
              <div className="alert alert-info">
                Upload a PDF or CSV and run an analysis in Reasoning Studio to inspect ranked retrieval evidence and source provenance.
              </div>
            ) : (
              <table className="table">
                <thead>
                  <tr>
                    <th>Kind</th>
                    <th>Content</th>
                    <th>Location</th>
                    <th>RRF Score</th>
                    <th>Applicability</th>
                  </tr>
                </thead>
                <tbody>
                  {result.evidence.map((ev, i) => (
                    <tr key={String(ev.evidence_id || i)}>
                      <td className="mono">{String(ev.kind)}</td>
                      <td style={{ maxWidth: 480, wordBreak: "break-word" }}>
                        {typeof ev.content === "string" ? ev.content : JSON.stringify(ev.content)}
                      </td>
                      <td className="mono">{JSON.stringify(ev.location || {})}</td>
                      <td className="mono">{String(ev.rrf_score ?? "direct")}</td>
                      <td className="mono">
                        {Array.isArray(ev.applicability_notes)
                          ? ev.applicability_notes.join("; ")
                          : "Direct source"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {activeTab === "model_lab" && <ModelLabTab />}
        {activeTab === "observatory" && <ObservatoryTab run={currentRun} events={events} />}
      </main>
    </div>
  );
}
