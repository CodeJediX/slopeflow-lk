import math
from typing import List, Tuple, Dict

def create_bar_chart_svg(
    categories: List[str],
    series: Dict[str, List[float]],
    title: str,
    width: int = 700,
    height: int = 400
) -> str:
    """Generates an SVG bar chart for Pass/Fail comparisons and category distributions."""
    padding = 60
    chart_w = width - 2 * padding
    chart_h = height - 2 * padding

    # Find max value
    max_val = 0
    for vals in series.values():
        for v in vals:
            if v > max_val: max_val = v
    max_val = max(max_val * 1.15, 1.0)

    colors = ["#38bdf8", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6"]
    n_cats = len(categories)
    n_series = len(series)
    group_width = chart_w / max(n_cats, 1)
    bar_width = (group_width * 0.7) / max(n_series, 1)

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" style="background:#0f172a; border-radius:10px; font-family:sans-serif;">']
    svg.append(f'<text x="{width/2}" y="32" fill="#f8fafc" font-size="16" font-weight="700" text-anchor="middle">{title}</text>')

    # Gridlines & Y-axis labels
    for i in range(5):
        y_val = (max_val / 4) * i
        y_pos = height - padding - (y_val / max_val) * chart_h
        svg.append(f'<line x1="{padding}" y1="{y_pos}" x2="{width-padding}" y2="{y_pos}" stroke="#334155" stroke-dasharray="4" />')
        svg.append(f'<text x="{padding-10}" y="{y_pos+4}" fill="#94a3b8" font-size="11" text-anchor="end">{int(y_val)}</text>')

    # Bars
    s_idx = 0
    legend_items = []
    for s_name, s_vals in series.items():
        color = colors[s_idx % len(colors)]
        legend_items.append((s_name, color))
        for c_idx, val in enumerate(s_vals):
            bar_h = (val / max_val) * chart_h
            bx = padding + c_idx * group_width + (group_width * 0.15) + s_idx * bar_width
            by = height - padding - bar_h
            svg.append(f'<rect x="{bx}" y="{by}" width="{bar_width*0.9}" height="{bar_h}" fill="{color}" rx="3" />')
            if bar_h > 15:
                svg.append(f'<text x="{bx + bar_width*0.45}" y="{by - 5}" fill="#ffffff" font-size="10" font-weight="600" text-anchor="middle">{int(val)}</text>')
        s_idx += 1

    # X-axis Category labels
    for c_idx, cat in enumerate(categories):
        cx = padding + c_idx * group_width + (group_width / 2)
        svg.append(f'<text x="{cx}" y="{height - padding + 20}" fill="#cbd5e1" font-size="11" text-anchor="middle">{cat}</text>')

    # Legend
    leg_x = width - padding - (len(legend_items) * 110)
    for idx, (name, col) in enumerate(legend_items):
        lx = leg_x + idx * 110
        svg.append(f'<rect x="{lx}" y="15" width="12" height="12" fill="{col}" rx="2" />')
        svg.append(f'<text x="{lx+18}" y="25" fill="#f8fafc" font-size="11">{name}</text>')

    svg.append('</svg>')
    return '\n'.join(svg)


def create_histogram_svg(
    data: List[float],
    title: str,
    x_label: str = "Latency (ms)",
    bins: int = 15,
    width: int = 700,
    height: int = 400
) -> str:
    """Generates an SVG histogram for latency distribution."""
    if not data:
        data = [0.0]
    min_val = min(data)
    max_val = max(data)
    if min_val == max_val:
        max_val += 1.0

    bin_width = (max_val - min_val) / bins
    counts = [0] * bins
    for v in data:
        b_idx = min(int((v - min_val) / bin_width), bins - 1)
        counts[b_idx] += 1

    padding = 60
    chart_w = width - 2 * padding
    chart_h = height - 2 * padding
    max_count = max(max(counts), 1) * 1.15

    bar_w = chart_w / bins

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" style="background:#0f172a; border-radius:10px; font-family:sans-serif;">']
    svg.append(f'<text x="{width/2}" y="32" fill="#f8fafc" font-size="16" font-weight="700" text-anchor="middle">{title}</text>')

    # Gridlines
    for i in range(5):
        y_val = (max_count / 4) * i
        y_pos = height - padding - (y_val / max_count) * chart_h
        svg.append(f'<line x1="{padding}" y1="{y_pos}" x2="{width-padding}" y2="{y_pos}" stroke="#334155" stroke-dasharray="4" />')
        svg.append(f'<text x="{padding-10}" y="{y_pos+4}" fill="#94a3b8" font-size="11" text-anchor="end">{int(y_val)}</text>')

    # Histogram Bars
    for i, count in enumerate(counts):
        bar_h = (count / max_count) * chart_h
        bx = padding + i * bar_w
        by = height - padding - bar_h
        svg.append(f'<rect x="{bx+2}" y="{by}" width="{bar_w-4}" height="{bar_h}" fill="#38bdf8" rx="2" opacity="0.85" />')

    # X-axis min/max
    svg.append(f'<text x="{padding}" y="{height-padding+22}" fill="#94a3b8" font-size="11" text-anchor="start">{min_val:.2f}ms</text>')
    svg.append(f'<text x="{width/2}" y="{height-padding+22}" fill="#cbd5e1" font-size="12" font-weight="600" text-anchor="middle">{x_label}</text>')
    svg.append(f'<text x="{width-padding}" y="{height-padding+22}" fill="#94a3b8" font-size="11" text-anchor="end">{max_val:.2f}ms</text>')

    svg.append('</svg>')
    return '\n'.join(svg)
