import React from "react";
import { rm } from "../format.js";

const WIDTH = 640;
const HEIGHT = 170;
const LEFT = 12;
const RIGHT = 628;
const TOP = 12;
const BOTTOM = 148;

export default function PaceChart({ pace, daily }) {
  if (!daily || daily.length === 0) {
    return null;
  }

  const days = pace.days_in_month;
  const lastPoint = daily[daily.length - 1];
  const highest = Math.max(pace.target || 0, pace.projected_revenue || 0, lastPoint.cumulative, 1);

  // Turn a day number and an amount into a position on the chart.
  function x(day) {
    return LEFT + (day / days) * (RIGHT - LEFT);
  }
  function y(amount) {
    return BOTTOM - (amount / highest) * (BOTTOM - TOP);
  }

  let actualLine = `M ${x(0)} ${y(0)}`;
  daily.forEach((point, index) => {
    actualLine += ` L ${x(index + 1)} ${y(point.cumulative)}`;
  });

  const hasTarget = pace.target > 0;
  const showProjection = pace.phase === "current" && pace.projected_revenue !== null;
  const projectionLine = `M ${x(daily.length)} ${y(lastPoint.cumulative)} L ${x(days)} ${y(pace.projected_revenue)}`;
  const targetLine = `M ${x(0)} ${y(0)} L ${x(days)} ${y(pace.target)}`;

  return (
    <figure className="pace-chart">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label="Cumulative revenue versus target">
        <line className="axis" x1={LEFT} x2={RIGHT} y1={BOTTOM} y2={BOTTOM} />

        {hasTarget && (
          <>
            <path className="target-pace" d={targetLine} />
            <line className="target-line" x1={LEFT} x2={RIGHT} y1={y(pace.target)} y2={y(pace.target)} />
            <text className="tick" x={LEFT} y={y(pace.target) + 14}>Target {rm(pace.target)}</text>
          </>
        )}

        {showProjection && <path className="projection" d={projectionLine} />}
        <path className="actual" d={actualLine} />

        {daily.map((point, index) => (
          <circle key={point.date} className="dot" cx={x(index + 1)} cy={y(point.cumulative)} r="6">
            <title>{`${point.date}: ${rm(point.revenue)} that day · ${rm(point.cumulative)} month-to-date`}</title>
          </circle>
        ))}

        <text className="tick" x={LEFT} y={HEIGHT - 6}>Day 1</text>
        <text className="tick" x={RIGHT} y={HEIGHT - 6} textAnchor="end">Day {days}</text>
      </svg>

      <figcaption className="pace-legend">
        <span className="key actual">Actual to date</span>
        {showProjection && <span className="key projection">Projected</span>}
        {hasTarget && <span className="key target">Pace needed for target</span>}
      </figcaption>
    </figure>
  );
}
