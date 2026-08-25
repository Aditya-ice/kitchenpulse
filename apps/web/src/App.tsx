import { useCallback, useEffect, useState } from "react";
import type { Alert, FloorState } from "./types";

const TYPE_LABELS: Record<string, string> = {
  seating: "Seating",
  dish_suggestion: "Dish suggestion",
  course_timing: "Course pacing",
  shortage: "Kitchen shortage",
  allergen_flag: "Allergen flag",
  ticket_note: "Ticket note",
  unclassified: "Unclassified",
};

const SAMPLES = [
  ["Table for 4, no dietary restrictions, celebrating an anniversary.", "Seating"],
  ["Table 5 wants something light and gluten free.", "Dish suggestion"],
  ["Table 9 has been waiting 25 minutes on their mains.", "Pacing check"],
  ["Table 9 mains just came out.", "Course served"],
  ["We are completely out of salmon, none left in the walk-in.", "Kitchen shortage"],
] as const;

function wsUrl() {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}/ws`;
}

function AlertCard({ alert, onResolve }: { alert: Alert; onResolve: (id: string) => void }) {
  const d = alert.details;
  return (
    <div className={`card ${alert.severity}${alert.status === "resolved" ? " resolved" : ""}`}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
        <span className="section-title">{TYPE_LABELS[alert.type] || alert.type}</span>
        <div>
          <span className={`badge ${alert.severity}`}>{alert.severity}</span>
          <span className="meta" style={{ marginLeft: 8 }}>
            {new Date(alert.created_at).toLocaleTimeString()}
          </span>
        </div>
      </div>
      <div style={{ fontWeight: 600, fontSize: 15, marginTop: 2 }}>{alert.title}</div>
      <div className="transcript">&quot;{alert.transcript}&quot;</div>
      {alert.type === "seating" && (
        <div>
          {d.assigned_table ? (
            <div>
              Assigned <strong>{String((d.assigned_table as { table_id: string }).table_id)}</strong>
            </div>
          ) : (
            <div style={{ color: "var(--crit)" }}>No table available</div>
          )}
        </div>
      )}
      {alert.type === "shortage" && (
        <div>
          <div className="section-title">Affected dishes</div>
          <div>{((d.affected_dishes as { name: string }[]) || []).map((x) => x.name).join(", ") || "none"}</div>
        </div>
      )}
      {alert.suggestions?.map((s, i) => (
        <div key={i} className="suggestion">
          <strong>{s.label}</strong>
          {s.detail ? ` — ${s.detail}` : ""} <span className="meta">({s.source})</span>
        </div>
      ))}
      {alert.nearby_options && (
        <div className="nearby">
          <div className="section-title">Guest fallback ({alert.nearby_options.source})</div>
          {alert.nearby_options.options.map((o, i) => (
            <div key={i}>
              <strong>{o.name}</strong> ({o.distance}) — {o.note}
            </div>
          ))}
        </div>
      )}
      {alert.status === "open" ? (
        <button className="sample-btn" style={{ marginTop: 10 }} onClick={() => onResolve(alert.id)}>
          Mark resolved
        </button>
      ) : (
        <span className="meta">Resolved{alert.resolution ? `: ${alert.resolution}` : ""}</span>
      )}
    </div>
  );
}

function FloorMap({ floor }: { floor: FloorState | null }) {
  if (!floor) return <div className="empty">Loading floor…</div>;
  return (
    <div>
      {floor.tables.map((t) => (
        <div
          key={t.table_id}
          className={`floor-table ${t.status}${t.pacing_alert ? " pacing" : ""}`}
        >
          <div>
            <span className={`status-dot ${t.status}`} />
            <strong>{t.table_id}</strong> · {t.section} · seats {t.capacity}
          </div>
          {t.status === "occupied" && (
            <div className="meta">
              {t.guest_name || "Guest"} · {t.current_course || "—"} · {t.elapsed_minutes ?? 0} min
              {t.pacing_alert ? " · PACING ALERT" : ""}
            </div>
          )}
        </div>
      ))}
      {floor.unavailable_dish_ids.length > 0 && (
        <div className="section-title">86&apos;d dishes</div>
      )}
      {floor.unavailable_dish_ids.map((id) => (
        <span key={id} className="pill">
          {id}
        </span>
      ))}
    </div>
  );
}

export default function App() {
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [floor, setFloor] = useState<FloorState | null>(null);
  const [memo, setMemo] = useState("");
  const [clock, setClock] = useState(new Date().toLocaleTimeString());
  const [wsConnected, setWsConnected] = useState(false);

  useEffect(() => {
    const id = setInterval(() => setClock(new Date().toLocaleTimeString()), 1000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    let ws: WebSocket;
    let alive = true;
    const connect = () => {
      ws = new WebSocket(wsUrl());
      ws.onopen = () => alive && setWsConnected(true);
      ws.onclose = () => {
        setWsConnected(false);
        if (alive) setTimeout(connect, 2000);
      };
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.type === "snapshot") {
          setAlerts(msg.alerts || []);
          setFloor(msg.floor || null);
        } else if (msg.type === "alert") {
          setAlerts((prev) => [msg.alert, ...prev.filter((a) => a.id !== msg.alert.id)]);
          setFloor(msg.floor || null);
        } else if (msg.type === "resolved") {
          setAlerts((prev) => prev.map((a) => (a.id === msg.alert.id ? msg.alert : a)));
          setFloor(msg.floor || null);
        }
      };
    };
    connect();
    return () => {
      alive = false;
      ws?.close();
    };
  }, []);

  const submitMemo = useCallback(async (text: string) => {
    const transcript = text.trim();
    if (!transcript) return;
    await fetch("/voice-memo", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript, channels: ["dashboard"] }),
    });
    setMemo("");
  }, []);

  const resolveAlert = useCallback(async (id: string) => {
    await fetch(`/alerts/${id}/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ resolution: "Acknowledged from dashboard" }),
    });
  }, []);

  return (
    <>
      <header>
        <div>
          <h1>KitchenPulse</h1>
          <div className="sub">Live ops dashboard — hotel restaurant, front &amp; back of house</div>
        </div>
        <div className="sub">
          <span className="ws-status">{wsConnected ? "● live" : "○ reconnecting"}</span> · {clock}
        </div>
      </header>
      <main>
        <div className="composer">
          <div className="section-title">Simulate a kiosk voice memo</div>
          <textarea
            value={memo}
            onChange={(e) => setMemo(e.target.value)}
            placeholder="e.g. table for 4, celebrating an anniversary"
          />
          <div className="row">
            <button onClick={() => submitMemo(memo)}>Send memo</button>
          </div>
          <div className="samples">
            {SAMPLES.map(([text, label]) => (
              <button key={text} className="sample-btn" onClick={() => submitMemo(text)}>
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className="grid">
          <div>
            <div className="section-title">Alerts</div>
            <div className="cards">
              {alerts.length ? (
                alerts.map((a) => <AlertCard key={a.id} alert={a} onResolve={resolveAlert} />)
              ) : (
                <div className="empty">No alerts yet.</div>
              )}
            </div>
          </div>
          <div className="panel">
            <div className="section-title">Floor map</div>
            <FloorMap floor={floor} />
          </div>
        </div>
      </main>
    </>
  );
}
