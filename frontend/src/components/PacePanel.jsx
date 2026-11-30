import React from "react";
import { rm, pct } from "../format.js";
import PaceChart from "./PaceChart.jsx";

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
export default function PacePanel({ pace, daily }) {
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

      <PaceChart pace={pace} daily={daily} />

      <p className="muted pace-note">
        {NOTE[pace.phase]} All categories &amp; channels · today is {pace.today} (MYT).
      </p>
    </div>
  );
}
