import React from "react";
import { rm, pct } from "../format.js";
import PaceChart from "./PaceChart.jsx";

const STATUS_LABELS = {
  on_track: "On track",
  at_risk: "At risk",
  achieved: "Target hit",
  missed: "Target missed",
};

const PHASE_NOTES = {
  current: "Forecast = month-to-date ÷ days elapsed × days in month (today counts as elapsed).",
  past: "Month is over — projected equals the actual month total.",
  future: "Month hasn't started yet — nothing to project.",
};

function Stat({ label, value, sub }) {
  return (
    <div>
      <div className="pace-value">{value}</div>
      {sub && <div className="pace-sub">{sub}</div>}
      <div className="kpi-label">{label}</div>
    </div>
  );
}

export default function PacePanel({ pace, daily }) {
  if (!pace) {
    return (
      <div className="panel">
        <h2>Pace to Target</h2>
        <p className="muted">Select a month to see its pace to target.</p>
      </div>
    );
  }

  let projected = "N/A";
  if (pace.projected_revenue !== null) {
    projected = rm(pace.projected_revenue);
  }

  let target = "Not set";
  if (pace.target !== null) {
    target = rm(pace.target);
  }

  let gap = "N/A";
  let gapPercent = null;
  if (pace.gap !== null) {
    const sign = pace.gap >= 0 ? "+" : "−";
    gap = sign + rm(Math.abs(pace.gap));
    gapPercent = pct(pace.pace_pct) + " of target";
  }

  const isGood = pace.status === "on_track" || pace.status === "achieved";

  return (
    <div className="panel pace">
      <div className="pace-head">
        <h2>Pace to Target · {pace.month}</h2>
        {pace.status && (
          <span className={isGood ? "pace-status ok" : "pace-status risk"}>
            {STATUS_LABELS[pace.status]}
          </span>
        )}
      </div>

      <div className="pace-stats">
        <Stat label="Month-to-date" value={rm(pace.mtd_revenue)} />
        <Stat label="Days elapsed" value={`${pace.days_elapsed} / ${pace.days_in_month}`} />
        <Stat label="Projected month-end" value={projected} />
        <Stat label="Target" value={target} />
        <Stat label="Pace vs target" value={gap} sub={gapPercent} />
      </div>

      <PaceChart pace={pace} daily={daily} />

      <p className="muted pace-note">
        {PHASE_NOTES[pace.phase]} All categories &amp; channels · today is {pace.today} (MYT).
      </p>
    </div>
  );
}
