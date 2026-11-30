import React from "react";
import { rm, pct } from "../format.js";

const STATUS = {
  on_track: { label: "On track", tone: "ok" },
  achieved: { label: "Target hit", tone: "ok" },
  at_risk: { label: "At risk", tone: "risk" },
  missed: { label: "Target missed", tone: "risk" },
};

const NOTE = {
  current: "Forecast = month-to-date ÷ days elapsed × days in month (today counts as elapsed).",
  past: "Month is over — projected equals the actual month total.",
  future: "Month hasn't started yet — nothing to project.",
};

const signedRm = (n) => (n == null ? "—" : (n >= 0 ? "+" : "−") + rm(Math.abs(n)));

// The whole-month pace for the selected month. Every value can be null
// (future month, no target) and is shown as "—" / "N/A" rather than NaN.
export default function PacePanel({ pace }) {
  if (!pace) {
    return (
      <div className="panel">
        <h2>Pace to Target</h2>
        <p className="muted">Select a month to see its pace to target.</p>
      </div>
    );
  }

  const status = STATUS[pace.status];
  const projected = pace.projected_revenue;
  // Scale the bar to whichever is larger so neither marker overflows.
  const scale = Math.max(pace.target || 0, projected || 0, pace.mtd_revenue, 1);
  const w = (n) => `${Math.min(100, ((n || 0) / scale) * 100)}%`;

  const stats = [
    { label: "Month-to-date", value: rm(pace.mtd_revenue) },
    { label: "Days elapsed", value: `${pace.days_elapsed} / ${pace.days_in_month}` },
    { label: "Projected month-end", value: projected == null ? "N/A" : rm(projected) },
    { label: "Target", value: pace.target == null ? "Not set" : rm(pace.target) },
    {
      label: "Pace vs target",
      value: pace.gap == null ? "N/A" : signedRm(pace.gap),
      sub: pace.pace_pct == null ? null : `${pct(pace.pace_pct)} of target`,
    },
  ];

  return (
    <div className="panel pace">
      <div className="pace-head">
        <h2>Pace to Target · {pace.month}</h2>
        {status && <span className={`pace-status ${status.tone}`}>{status.label}</span>}
      </div>

      <div className="pace-stats">
        {stats.map((s) => (
          <div key={s.label}>
            <div className="pace-value">{s.value}</div>
            {s.sub && <div className="pace-sub">{s.sub}</div>}
            <div className="kpi-label">{s.label}</div>
          </div>
        ))}
      </div>

      {projected != null && (
        <div className="pace-track" aria-hidden="true">
          <div className="pace-projected" style={{ width: w(projected) }} />
          <div className="pace-actual" style={{ width: w(pace.mtd_revenue) }} />
          {pace.target ? <div className="pace-target" style={{ left: w(pace.target) }} /> : null}
        </div>
      )}

      <p className="muted pace-note">
        {NOTE[pace.phase]} All categories &amp; channels · today is {pace.today} (MYT).
      </p>
    </div>
  );
}
