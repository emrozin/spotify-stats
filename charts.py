"""Small SVG charts, drawn on the server so the pages need no JavaScript."""

from html import escape


def fmt_minutes(m: float) -> str:
    return f"{m / 60:,.0f} h" if m >= 600 else f"{m:,.0f} min"


def bar_chart(items: list[dict], label: str = "label", value: str = "minutes", height: int = 180, max_labels: int = 14) -> str:
    """Vertical bars, one per item, with a label under every few bars and a tooltip on each."""
    if not items:
        return ""
    n = len(items)
    width, pad_bottom, pad_top = 720, 22, 16
    slot = width / n
    bar = max(slot * 0.72, 1)
    top = max(i[value] for i in items) or 1
    every = max(1, -(-n // max_labels))
    parts = [f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" aria-label="Minutes listened, by period">']
    usable = height - pad_bottom - pad_top
    for k, item in enumerate(items):
        h = usable * item[value] / top
        x = k * slot + (slot - bar) / 2
        y = pad_top + usable - h
        parts.append(f'<rect class="bar" x="{x:.1f}" y="{y:.1f}" width="{bar:.1f}" height="{max(h, 0):.1f}" rx="2">'
                     f'<title>{escape(str(item[label]))}: {fmt_minutes(item[value])}</title></rect>')
        if k % every == 0:
            tx = min(max(x + bar / 2, 22), width - 22)       # keep edge labels inside the chart
            parts.append(f'<text class="axis" x="{tx:.1f}" y="{height - 6}" text-anchor="middle">{escape(str(item[label]))}</text>')
    peak = max(range(n), key=lambda k: items[k][value])
    px = peak * slot + slot / 2
    parts.append(f'<text class="peak" x="{min(max(px, 30), width - 30):.1f}" y="11" text-anchor="middle">{fmt_minutes(items[peak][value])}</text>')
    parts.append("</svg>")
    return "".join(parts)
