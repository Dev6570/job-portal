import { barLayout, fillClass } from "../utils/analytics.js";

// Horizontal bar chart drawn as plain inline SVG (no chart library).
// rows: [{ key, label, value, tone, valueText }]. `max` is the value that fills
// a whole bar (pass 100 for percentages); by default the largest value does.
// A screen-reader table repeats the numbers, because SVG text is awkward to read aloud.
export default function BarChart({ rows, max, ariaLabel }) {
  const layout = barLayout(rows, { max });
  return (
    <div>
      <svg
        viewBox={"0 0 " + layout.width + " " + layout.height}
        className="h-auto w-full"
        role="img"
        aria-label={ariaLabel}
      >
        <title>{ariaLabel}</title>
        {layout.rows.map((row) => (
          <g key={row.key}>
            <text x={row.labelX} y={row.labelY} textAnchor="end" className="fill-slate-700 text-[13px]">
              {row.labelText}
            </text>
            <rect x={row.trackX} y={row.barY} width={layout.trackWidth} height={layout.barHeight} rx="4" className="fill-slate-100" />
            {row.barWidth > 0 && (
              <rect x={row.trackX} y={row.barY} width={row.barWidth} height={layout.barHeight} rx="4" className={fillClass(row.tone)} />
            )}
            <text x={row.valueX} y={row.labelY} className="fill-slate-900 text-[13px] font-medium">
              {row.valueText}
            </text>
          </g>
        ))}
      </svg>
      <table className="sr-only">
        <caption>{ariaLabel}</caption>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}>
              <th scope="row">{row.label}</th>
              <td>{row.valueText}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
