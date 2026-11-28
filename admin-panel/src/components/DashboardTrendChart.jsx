const WIDTH = 640;
const HEIGHT = 230;
const PADDING = { top: 16, right: 18, bottom: 34, left: 78 };

export default function DashboardTrendChart({
  title,
  description,
  data,
  valueKey,
  formatValue,
  formatAxisValue = formatValue,
  color = '#b85f35',
}) {
  const values = data.map((item) => Number(item[valueKey] || 0));
  const maxValue = Math.max(0, ...values);

  if (!data.length || maxValue === 0) {
    return (
      <section className="card min-w-0 p-5">
        <h2 className="text-xl">{title}</h2>
        <p className="mt-1 text-xs text-muted">{description}</p>
        <p className="grid min-h-44 place-items-center text-center text-sm text-muted">
          No recorded activity in this period.
        </p>
      </section>
    );
  }

  const plotWidth = WIDTH - PADDING.left - PADDING.right;
  const plotHeight = HEIGHT - PADDING.top - PADDING.bottom;
  const points = values.map((value, index) => ({
    x: PADDING.left + (data.length === 1 ? plotWidth / 2 : (index / (data.length - 1)) * plotWidth),
    y: PADDING.top + plotHeight - (value / maxValue) * plotHeight,
    value,
    period: data[index].period,
  }));
  const line = points.map((point) => `${point.x},${point.y}`).join(' ');
  const middleY = PADDING.top + plotHeight / 2;
  const firstLabel = data[0].period;
  const lastLabel = data[data.length - 1].period;

  return (
    <section className="card min-w-0 p-5">
      <h2 className="text-xl">{title}</h2>
      <p className="mt-1 text-xs text-muted">{description}</p>
      <div className="mt-4 min-w-0">
        <svg
          className="h-auto w-full"
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
          aria-label={`${title}. Vertical scale from zero to ${formatValue(maxValue)}.`}
        >
          <line x1={PADDING.left} x2={WIDTH - PADDING.right} y1={PADDING.top} y2={PADDING.top} stroke="#e8e1d8" />
          <line x1={PADDING.left} x2={WIDTH - PADDING.right} y1={middleY} y2={middleY} stroke="#e8e1d8" />
          <line x1={PADDING.left} x2={WIDTH - PADDING.right} y1={HEIGHT - PADDING.bottom} y2={HEIGHT - PADDING.bottom} stroke="#cfc5b9" />
          <text x="0" y={PADDING.top + 4} className="fill-muted text-[11px]">{formatAxisValue(maxValue)}</text>
          <text x="0" y={HEIGHT - PADDING.bottom + 4} className="fill-muted text-[11px]">{formatAxisValue(0)}</text>
          {points.length > 1 && (
            <polyline
              points={line}
              fill="none"
              stroke={color}
              strokeWidth="3"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )}
          {points.map((point) => (
            <circle
              key={point.period}
              cx={point.x}
              cy={point.y}
              r="4"
              fill={color}
              stroke="white"
              strokeWidth="2"
            >
              <title>{`${point.period}: ${formatValue(point.value)}`}</title>
            </circle>
          ))}
          <text x={PADDING.left} y={HEIGHT - 8} className="fill-muted text-[11px]">{firstLabel}</text>
          <text x={WIDTH - PADDING.right} y={HEIGHT - 8} textAnchor="end" className="fill-muted text-[11px]">{lastLabel}</text>
        </svg>
      </div>
    </section>
  );
}
