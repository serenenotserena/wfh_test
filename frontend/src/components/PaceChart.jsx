import React from "react";
import { rm } from "../format.js";

const W = 640;
const H = 170;
const PAD = { top: 12, right: 12, bottom: 22, left: 12 };

// Cumulative revenue vs target for one month (a "burn-up" chart):
//   solid   — actual running total, day by day, up to today
//   dashed  — run-rate projection from today to month end (current month only)
//   red     — straight-line pace needed to hit the target exactly on the last day
// Being above the red line means ahead of target pace; below means behind.
export default function PaceChart({ pace, daily }) {
  if (!daily || daily.length === 0) return null;

  const days = pace.days_in_month;
  const last = daily[daily.length - 1];
  const top = Math.max(pace.target || 0, pace.projected_revenue || 0, last.cumulative, 1);

  const x = (day) => PAD.left + (day / days) * (W - PAD.left - PAD.right);
  const y = (v) => H - PAD.bottom - (v / top) * (H - PAD.top - PAD.bottom);
  const path = (pts) => pts.map(([d, v], i) => `${i ? "L" : "M"}${x(d)},${y(v)}`).join(" ");

  // Day 0 = start of the 1st at RM 0; point n = end of day n.
  const actual = [[0, 0], ...daily.map((p, i) => [i + 1, p.cumulative])];
  const showProjection = pace.phase === "current" && pace.projected_revenue != null;

  return (
    <figure className="pace-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Cumulative revenue versus target">
        <line className="axis" x1={x(0)} x2={x(days)} y1={y(0)} y2={y(0)} />
        {pace.target ? (
          <>
            <path className="target-pace" d={path([[0, 0], [days, pace.target]])} />
            <line className="target-line" x1={x(0)} x2={x(days)} y1={y(pace.target)} y2={y(pace.target)} />
            <text className="tick" x={x(0)} y={y(pace.target) + 14}>Target {rm(pace.target)}</text>
          </>
        ) : null}
        {showProjection && (
          <path className="projection" d={path([[daily.length, last.cumulative], [days, pace.projected_revenue]])} />
        )}
        <path className="actual" d={path(actual)} />
        {daily.map((p, i) => (
          <circle key={p.date} className="dot" cx={x(i + 1)} cy={y(p.cumulative)} r="6">
            <title>{`${p.date}: ${rm(p.revenue)} that day · ${rm(p.cumulative)} month-to-date`}</title>
          </circle>
        ))}
        <text className="tick" x={x(0)} y={H - 6}>Day 1</text>
        <text className="tick" x={x(days)} y={H - 6} textAnchor="end">Day {days}</text>
      </svg>
      <figcaption className="pace-legend">
        <span className="key actual">Actual to date</span>
        {showProjection && <span className="key projection">Projected</span>}
        {pace.target ? <span className="key target">Pace needed for target</span> : null}
      </figcaption>
    </figure>
  );
}
