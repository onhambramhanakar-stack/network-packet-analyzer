
import { useEffect, useState } from "react";

const apiBase = import.meta.env.VITE_API_BASE_URL || "";
const DASHBOARD_REFRESH_MS = 750;

const numberFormatter = new Intl.NumberFormat("en-US");

function formatBytes(value) {
  if (!value) {
    return "0 B";
  }

  const units = ["B", "KB", "MB", "GB"];
  let size = value;
  let unitIndex = 0;

  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }

  return `${size.toFixed(size >= 10 ? 0 : 1)} ${units[unitIndex]}`;
}

function joinEndpoint(address, port) {
  return port ? `${address}:${port}` : address;
}

function StatCard({ label, value, tone = "default" }) {
  return (
    <article className={`stat-card stat-card-${tone}`}>
      <p>{label}</p>
      <strong>{value}</strong>
    </article>
  );
}

function MiniBarList({ title, items, accent }) {
  const maxCount = items[0]?.count || 1;

  return (
    <section className="panel">
      <div className="panel-heading">
        <h3>{title}</h3>
      </div>
      <div className="bar-list">
        {items.length === 0 ? (
          <p className="empty-state">Waiting for traffic samples...</p>
        ) : (
          items.map((item) => (
            <div className="bar-row" key={`${title}-${item.label}`}>
              <div className="bar-row-copy">
                <span>{item.label}</span>
                <strong>{numberFormatter.format(item.count)}</strong>
              </div>
              <div className="bar-track">
                <div
                  className="bar-fill"
                  style={{
                    width: `${Math.max((item.count / maxCount) * 100, 8)}%`,
                    "--bar-accent": accent,
                  }}
                />
              </div>
            </div>
          ))
        )}
      </div>
    </section>
  );
}

function App() {
  const [status, setStatus] = useState(null);
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function loadDashboard() {
    try {
      const response = await fetch(`${apiBase}/api/dashboard`, {
        cache: "no-store",
      });

      if (!response.ok) {
        throw new Error("Dashboard API did not respond successfully.");
      }

      const payload = await response.json();

      setStatus(payload.status);
      setOverview(payload.overview);
      setError("");
      setLoading(false);
    } catch (requestError) {
      setError(requestError.message);
      setLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function refreshDashboard() {
      try {
        const response = await fetch(`${apiBase}/api/dashboard`, {
          cache: "no-store",
        });

        if (!response.ok) {
          throw new Error("Dashboard API did not respond successfully.");
        }

        const payload = await response.json();

        if (!cancelled) {
          setStatus(payload.status);
          setOverview(payload.overview);
          setError("");
          setLoading(false);
        }
      } catch (requestError) {
        if (!cancelled) {
          setError(requestError.message);
          setLoading(false);
        }
      }
    }

    refreshDashboard();
    const timer = window.setInterval(refreshDashboard, DASHBOARD_REFRESH_MS);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  async function setCaptureState(action) {
    setBusy(true);

    try {
      const response = await fetch(`${apiBase}/api/capture/${action}`, {
        method: "POST",
      });

      if (!response.ok) {
        throw new Error(`Could not ${action} capture.`);
      }

      await response.json();
      await loadDashboard();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function setCaptureMode(mode) {
    setBusy(true);

    try {
      const response = await fetch(`${apiBase}/api/capture/mode/${mode}`, {
        method: "POST",
      });

      if (!response.ok) {
        throw new Error(`Could not switch capture mode to ${mode}.`);
      }

      await response.json();
      await loadDashboard();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  const protocolBreakdown = overview?.protocol_breakdown || [];
  const directionBreakdown = overview?.direction_breakdown || [];
  const topTalkers = overview?.top_talkers || [];
  const recentPackets = overview?.recent_packets || [];
  const summary = overview?.summary || {};
  const leadingProtocol = protocolBreakdown[0]?.label || "No traffic yet";
  const modeLabel = status?.capture_mode === "scapy" ? "Live capture" : "Demo stream";
  const statusLabel = status?.running ? "Monitoring" : "Paused";
  const requestedMode = status?.requested_mode || "demo";

  return (
    <main className="shell">
      <div className="backdrop-grid" />
      <section className="hero">
        <div className="eyebrow">Authorized Network Visibility</div>
        <div className="hero-copy">
          <div>
            <h1>Network Packets Analyser</h1>
            <p>
              A React and Python dashboard for monitoring inbound and outbound packet metadata on
              systems and networks you own or are explicitly allowed to assess.
            </p>
          </div>
          <div className="hero-actions">
            <button
              className="button-primary"
              disabled={busy || status?.running}
              onClick={() => setCaptureState("start")}
            >
              Start Capture
            </button>
            <button
              className="button-secondary"
              disabled={busy || !status?.running}
              onClick={() => setCaptureState("stop")}
            >
              Pause Capture
            </button>
            <button
              className="button-secondary"
              disabled={busy || requestedMode === "demo"}
              onClick={() => setCaptureMode("demo")}
            >
              Use Demo Traffic
            </button>
            <button
              className="button-secondary"
              disabled={busy || requestedMode === "live"}
              onClick={() => setCaptureMode("live")}
            >
              Try Live Capture
            </button>
          </div>
        </div>

        <div className="hero-status">
          <div className={`status-pill ${status?.running ? "online" : "paused"}`}>
            <span className="status-dot" />
            {statusLabel}
          </div>
          <div className="mode-pill">{modeLabel}</div>
          <div className="mode-pill">Requested: {requestedMode}</div>
          {status?.notices?.map((notice) => (
            <div className="notice-pill" key={notice}>
              {notice}
            </div>
          ))}
        </div>
      </section>

      {error ? (
        <section className="panel error-panel">
          <h3>Backend connection issue</h3>
          <p>{error}</p>
          <p>Start the Python API on port 8000 before opening the React dashboard.</p>
        </section>
      ) : null}

      <section className="stats-grid">
        <StatCard
          label="Total Packets"
          value={loading ? "..." : numberFormatter.format(summary.total_packets || 0)}
          tone="signal"
        />
        <StatCard
          label="Traffic Volume"
          value={loading ? "..." : formatBytes(summary.total_bytes || 0)}
          tone="memory"
        />
        <StatCard
          label="Packets / Min"
          value={loading ? "..." : numberFormatter.format(summary.packets_last_minute || 0)}
          tone="velocity"
        />
        <StatCard label="Lead Protocol" value={loading ? "..." : leadingProtocol} tone="accent" />
      </section>

      {!status?.running ? (
        <section className="panel">
          <h3>Capture paused</h3>
          <p className="empty-state">
            Press Start Capture to begin collecting packets. Existing rows stay visible until new
            traffic arrives or you refresh the page.
          </p>
        </section>
      ) : null}

      <section className="dashboard-grid">
        <MiniBarList title="Protocol Mix" items={protocolBreakdown} accent="#3dd9b4" />
        <MiniBarList title="Traffic Direction" items={directionBreakdown} accent="#ffb347" />
        <MiniBarList title="Top Talkers" items={topTalkers} accent="#6dc8ff" />

        <section className="panel spotlight-panel">
          <div className="panel-heading">
            <h3>Capture Context</h3>
          </div>
          <dl className="spotlight-list">
            <div>
              <dt>Capture mode</dt>
              <dd>{modeLabel}</dd>
            </div>
            <div>
              <dt>Local addresses</dt>
              <dd>{status?.local_addresses?.slice(0, 4).join(", ") || "Detecting..."}</dd>
            </div>
            <div>
              <dt>Started</dt>
              <dd>{status?.started_at ? new Date(status.started_at).toLocaleString() : "..."}</dd>
            </div>
            <div>
              <dt>Scope</dt>
              <dd>Headers and packet metadata only. No payload extraction.</dd>
            </div>
          </dl>
        </section>
      </section>

      <section className="panel table-panel">
        <div className="panel-heading">
          <h3>Recent Packets</h3>
          <span>{numberFormatter.format(recentPackets.length)} rows, scroll to view all</span>
        </div>

        {recentPackets.length === 0 ? (
          <p className="empty-state">
            No packets captured yet. Start the backend, generate some traffic, or switch to demo
            traffic to populate the dashboard immediately.
          </p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Direction</th>
                  <th>Protocol</th>
                  <th>Source</th>
                  <th>Destination</th>
                  <th>Size</th>
                </tr>
              </thead>
              <tbody>
                {recentPackets.map((packet, index) => (
                  <tr key={`${packet.timestamp}-${packet.source}-${index}`}>
                    <td>{new Date(packet.timestamp).toLocaleTimeString()}</td>
                    <td>
                      <span className={`direction-tag direction-${packet.direction}`}>
                        {packet.direction}
                      </span>
                    </td>
                    <td>{packet.protocol}</td>
                    <td>{joinEndpoint(packet.source, packet.source_port)}</td>
                    <td>{joinEndpoint(packet.destination, packet.destination_port)}</td>
                    <td>{formatBytes(packet.size)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="footer-note">
        Use this only for systems, labs, and networks you own or have written permission to test.
      </section>
    </main>
  );
}

export default App;
