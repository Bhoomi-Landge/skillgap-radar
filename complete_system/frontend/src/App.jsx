import { useEffect, useMemo, useState } from "react";
import Plot from "react-plotly.js";

const EMPTY_CONFIG = {
  file_1: "",
  file_2: "",
  middle_file: "",
  start_z: 200.785,
  end_z: 505.285,
  interval: 2.0,
};

function PlanPlot({ plan }) {
  if (!plan) return null;

  const traces = [
    {
      x: plan.line1.x,
      y: plan.line1.y,
      mode: "lines",
      name: "Line 1",
      line: { color: "#0f5c4c", width: 2 },
    },
    {
      x: plan.line2.x,
      y: plan.line2.y,
      mode: "lines",
      name: "Line 2",
      line: { color: "#b45309", width: 2 },
    },
    {
      x: plan.middle.x,
      y: plan.middle.y,
      mode: "lines",
      name: "Middle",
      line: { color: "#1d4ed8", width: 2 },
    },
    {
      x: plan.center_points.x,
      y: plan.center_points.y,
      mode: "markers",
      name: "2 m points",
      marker: { size: 4, color: "#111827" },
    },
  ];

  plan.perpendiculars.forEach((seg, i) => {
    traces.push({
      x: seg.x,
      y: seg.y,
      mode: "lines",
      name: i === 0 ? "Perpendiculars" : undefined,
      showlegend: i === 0,
      hoverinfo: "skip",
      line: { color: "rgba(28,25,21,0.28)", width: 0.8 },
    });
  });

  return (
    <Plot
      data={traces}
      layout={{
        autosize: true,
        height: 460,
        margin: { l: 50, r: 20, t: 20, b: 40 },
        paper_bgcolor: "transparent",
        plot_bgcolor: "#fffdf8",
        legend: { orientation: "h", y: 1.12 },
        xaxis: { title: "X", scaleanchor: "y", scaleratio: 1, gridcolor: "#eee6d8" },
        yaxis: { title: "Y", gridcolor: "#eee6d8" },
        font: { family: "DM Sans, sans-serif", color: "#1c1915" },
      }}
      config={{ displayModeBar: false, responsive: true }}
      style={{ width: "100%" }}
      useResizeHandler
    />
  );
}

function ProfilePlot({ profile, title }) {
  if (!profile) return null;
  return (
    <Plot
      data={[
        {
          x: profile.x,
          y: profile.z,
          mode: "lines+markers",
          name: title,
          marker: { size: 4 },
          line: { color: "#0f5c4c", width: 2 },
        },
        {
          x: profile.x,
          y: profile.trend,
          mode: "lines",
          name: `Fit (${profile.slope.toFixed(6)})`,
          line: { color: "#b45309", width: 1.5, dash: "dash" },
        },
      ]}
      layout={{
        autosize: true,
        height: 360,
        margin: { l: 50, r: 16, t: 16, b: 40 },
        paper_bgcolor: "transparent",
        plot_bgcolor: "#fffdf8",
        legend: { orientation: "h", y: 1.15 },
        xaxis: { title: "Point", gridcolor: "#eee6d8" },
        yaxis: { title: "Z", gridcolor: "#eee6d8" },
        font: { family: "DM Sans, sans-serif", color: "#1c1915" },
      }}
      config={{ displayModeBar: false, responsive: true }}
      style={{ width: "100%" }}
      useResizeHandler
    />
  );
}

function ZTable({ rows, label }) {
  return (
    <div className="table-box">
      <div className="table-head">{label}</div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Sr</th>
              <th>Z</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.sr}>
                <td>{row.sr}</td>
                <td>{row.z.toFixed(3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function App() {
  const [config, setConfig] = useState(EMPTY_CONFIG);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch("/api/defaults")
      .then((r) => r.json())
      .then((data) => setConfig((c) => ({ ...c, ...data })))
      .catch(() => setError("Could not load defaults from API"));
  }, []);

  function updateField(key, value) {
    setConfig((prev) => ({ ...prev, [key]: value }));
  }

  async function onRun() {
    setLoading(true);
    setError("");
    try {
      const res = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...config,
          start_z: Number(config.start_z),
          end_z: Number(config.end_z),
          interval: Number(config.interval),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Run failed");
      setResult(data);
    } catch (err) {
      setResult(null);
      setError(err.message || String(err));
    } finally {
      setLoading(false);
    }
  }

  const summary = useMemo(() => result?.plan?.summary, [result]);

  return (
    <div className="app">
      <div className="brand">
        <h1>DTM Chainage</h1>
        <p>Plan perpendiculars · before / after Z</p>
      </div>

      <section className="panel">
        <h2>Configuration</h2>
        <div className="config-grid">
          <div className="field full">
            <label>Line 1 (also Z source)</label>
            <input
              value={config.file_1}
              onChange={(e) => updateField("file_1", e.target.value)}
            />
          </div>
          <div className="field full">
            <label>Line 2</label>
            <input
              value={config.file_2}
              onChange={(e) => updateField("file_2", e.target.value)}
            />
          </div>
          <div className="field full">
            <label>Middle line</label>
            <input
              value={config.middle_file}
              onChange={(e) => updateField("middle_file", e.target.value)}
            />
          </div>
          <div className="field">
            <label>Start Z</label>
            <input
              type="number"
              step="any"
              value={config.start_z}
              onChange={(e) => updateField("start_z", e.target.value)}
            />
          </div>
          <div className="field">
            <label>End Z</label>
            <input
              type="number"
              step="any"
              value={config.end_z}
              onChange={(e) => updateField("end_z", e.target.value)}
            />
          </div>
          <div className="field">
            <label>Interval (m)</label>
            <input
              type="number"
              step="any"
              value={config.interval}
              onChange={(e) => updateField("interval", e.target.value)}
            />
          </div>
        </div>

        <div className="actions">
          <button className="run-btn" onClick={onRun} disabled={loading}>
            {loading ? "Running…" : "Run"}
          </button>
          {error ? <span className="status error">{error}</span> : null}
          {!error && loading ? <span className="status">Computing…</span> : null}
        </div>

        {summary ? (
          <div className="summary">
            <span className="chip">Length {summary.middle_length.toFixed(2)} m</span>
            <span className="chip">Points {summary.centerline_points}</span>
            <span className="chip">Perps {summary.perpendiculars}</span>
            <span className="chip">Failed {summary.failed}</span>
          </div>
        ) : null}
      </section>

      {!result ? (
        <div className="panel empty">Set paths · press Run</div>
      ) : (
        <>
          <h3 className="section-title">Plan view</h3>
          <div className="chart-box">
            <PlanPlot plan={result.plan} />
          </div>

          <h3 className="section-title">Before</h3>
          <div className="split">
            <div className="chart-box">
              <ProfilePlot profile={result.profiles.before} title="Before Z" />
            </div>
            <ZTable rows={result.profiles.before.table} label="Before Z" />
          </div>

          <h3 className="section-title">After</h3>
          <div className="split">
            <div className="chart-box">
              <ProfilePlot profile={result.profiles.after} title="After Z" />
            </div>
            <ZTable rows={result.profiles.after.table} label="After Z" />
          </div>
        </>
      )}
    </div>
  );
}
