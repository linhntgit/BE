"""Print renderer for the scatter, line, error-bar and box charts used by the app."""

import io
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

from be_app.report_figures import INK, ReportFigure, _font

PALETTE = ("#19638A", "#A83F2B", "#43692E", "#724880", "#85631D")


@lru_cache(maxsize=8)
def _type(size):
    return _font(size)


def _axis(values, layout):
    categories = list(dict.fromkeys(v for v in values if isinstance(v, str)))
    if categories:
        index = {name: n for n, name in enumerate(categories)}
        return index.get, (-.55, len(index) - .45), list(zip(index.values(), categories, strict=True))
    logarithmic = layout.type == "log"

    def convert(value):
        if value is None or not math.isfinite(value) or (logarithmic and value <= 0):
            return None
        return math.log10(value) if logarithmic else float(value)

    valid = [converted for value in values if (converted := convert(value)) is not None]
    low, high = (min(valid), max(valid)) if valid else (0, 1)
    padding = (high - low) * .06 or max(abs(low) * .05, .001)
    bounds = layout.range or (low - padding, high + padding)
    if layout.tickvals is not None and layout.ticktext is not None:
        ticks = list(zip(layout.tickvals, layout.ticktext, strict=False))
    else:
        raw_step = (bounds[1] - bounds[0]) / 5
        magnitude = 10 ** math.floor(math.log10(raw_step))
        step = next(factor * magnitude for factor in (1, 2, 2.5, 5, 10) if factor * magnitude >= raw_step)
        count = range(math.ceil(bounds[0] / step), math.floor(bounds[1] / step) + 1)
        ticks = [(n * step, f"{10**(n * step):.3g}" if logarithmic else f"{n * step:.4g}")
                 for n in count]
    return convert, bounds, ticks


def publication_figure(figure, title=None, note="") -> ReportFigure | None:
    """Use the UI figure's data, units, bounds and reference markers."""
    layout = figure.layout
    title = title or layout.title.text or "Đồ thị"
    data = []
    domain = [[], []]
    for trace in figure.data:
        y = list(trace.y) if trace.y is not None else []
        x = list(trace.x) if trace.x is not None else [trace.name or ""] * len(y)
        if not y or not x:
            continue
        data.append((trace, x, y))
        for axis, values, errors in ((0, x, getattr(trace, "error_x", None)),
                                     (1, y, getattr(trace, "error_y", None))):
            domain[axis].extend(values)
            if errors is not None and errors.array is not None:
                lower = errors.arrayminus if errors.arrayminus is not None else errors.array
                for value, minus, plus in zip(values, lower, errors.array, strict=False):
                    if value is not None and minus is not None and plus is not None:
                        domain[axis].extend((value - minus, value + plus))
    if not data:
        return None
    for shape in layout.shapes:
        for axis, ref, name in ((0, shape.xref, "x"), (1, shape.yref, "y")):
            if ref in (None, name):
                domain[axis].extend((getattr(shape, name + "0"), getattr(shape, name + "1")))
    x, (x0, x1), xticks = _axis(domain[0], layout.xaxis)
    y, (y0, y1), yticks = _axis(domain[1], layout.yaxis)
    labels = {label for trace, _, _ in data if (label := trace.name) and trace.showlegend is not False}
    width = 2100
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    left = max(190, min(570, max((measure.textlength(str(t), font=_type(36))
                                  for _, t in yticks), default=0) + 44))
    top, right, bottom = 115, width - 110, 725
    legend_positions = {}
    current_x, current_y = int(left), bottom + 139
    for label in dict.fromkeys(trace.name for trace, _, _ in data if trace.name in labels):
        label_width = measure.textlength(label, font=_type(35)) + 90
        if current_x + label_width > right and current_x > left:
            current_x, current_y = int(left), current_y + 45
        legend_positions[label] = (current_x, current_y)
        current_x += label_width
    img = Image.new("RGB", (width, max(950, current_y + 52)), "white")
    draw = ImageDraw.Draw(img)

    def xp(value):
        return left + (value - x0) * (right - left) / (x1 - x0)

    def yp(value):
        return bottom - (value - y0) * (bottom - top) / (y1 - y0)

    for shape in layout.shapes:
        a, b = (left, right) if shape.xref == "x domain" else (xp(x(shape.x0)), xp(x(shape.x1)))
        c, d = (bottom, top) if shape.yref == "y domain" else (yp(y(shape.y0)), yp(y(shape.y1)))
        if shape.type == "rect":
            draw.rectangle((min(a, b), min(c, d), max(a, b), max(c, d)),
                           fill=shape.fillcolor or "#EDF1F4")
    for val, label in yticks:
        if y0 <= val <= y1:
            ordinate = yp(val)
            draw.line((left, ordinate, right, ordinate), fill="#DCE5EA", width=2)
            draw.text((left - 18, ordinate), str(label), font=_type(36), fill=INK, anchor="rm")
    for val, label in xticks:
        if x0 <= val <= x1:
            draw.text((xp(val), bottom + 26), str(label), font=_type(36), fill=INK, anchor="mt")
    draw.line((left, top, left, bottom, right, bottom), fill=INK, width=4)
    for shape in layout.shapes:
        if shape.type != "line":
            continue
        if shape.yref == "y domain":
            xx = xp(x(shape.x0))
            for pos in range(top, bottom, 24):
                draw.line((xx, pos, xx, min(pos + 13, bottom)), fill="#626C76", width=4)
        elif shape.xref == "x domain":
            yy = yp(y(shape.y0))
            for pos in range(int(left), right, 24):
                draw.line((pos, yy, min(pos + 13, right), yy), fill="#626C76", width=4)
    legends = {}
    for index, (trace, xs, ys) in enumerate(data):
        color = PALETTE[index % len(PALETTE)]
        if trace.type == "box":
            values = np.asarray(ys, dtype=float)
            q1, med, q3 = np.quantile(values, [.25, .5, .75])
            inliers = values[(values >= q1 - 1.5 * (q3 - q1)) & (values <= q3 + 1.5 * (q3 - q1))]
            center = xp(0)
            draw.line((center, yp(inliers.min()), center, yp(inliers.max())), fill=color, width=4)
            draw.rectangle((center - 85, yp(q3), center + 85, yp(q1)), fill="white", outline=color, width=4)
            draw.line((center - 85, yp(med), center + 85, yp(med)), fill=color, width=5)
            for n, value in enumerate(values):
                offset = (n % 11 - 5) * 9
                ordinate = yp(value)
                draw.ellipse((center + 140 + offset - 4, ordinate - 4,
                              center + 140 + offset + 4, ordinate + 4), fill=color)
            continue
        color = trace.line.color or trace.marker.color or color
        if not isinstance(color, str):
            color = PALETTE[index % len(PALETTE)]
        if trace.name in labels:
            legends[trace.name] = color
        mode = trace.mode or "lines"
        previous = None
        for i, (x_value, y_value) in enumerate(zip(xs, ys, strict=False)):
            tx, ty = x(x_value), y(y_value)
            if tx is None or ty is None:
                previous = None
                continue
            xx, yy = xp(tx), yp(ty)
            for err, value, convert, project, horizontal in (
                (trace.error_x, x_value, x, xp, True), (trace.error_y, y_value, y, yp, False),
            ):
                if err.array is None or i >= len(err.array):
                    continue
                minus = err.arrayminus if err.arrayminus is not None else err.array
                if minus[i] is None or err.array[i] is None:
                    continue
                lo, hi = convert(value - minus[i]), convert(value + err.array[i])
                if lo is None or hi is None:
                    continue
                a, b = project(lo), project(hi)
                if horizontal:
                    segments = [(a, yy, b, yy), (a, yy - 12, a, yy + 12), (b, yy - 12, b, yy + 12)]
                else:
                    segments = [(xx, a, xx, b), (xx - 12, a, xx + 12, a), (xx - 12, b, xx + 12, b)]
                for segment in segments:
                    draw.line(segment, fill=color, width=4)
            if previous and "lines" in mode:
                draw.line((*previous, xx, yy), fill=color, width=5)
            if "markers" in mode:
                if trace.marker.symbol == "line-ns":
                    draw.line((xx, yy - 21, xx, yy + 21), fill=color, width=5)
                elif index % 2:
                    draw.rectangle((xx - 8, yy - 8, xx + 8, yy + 8), fill="white", outline=color, width=4)
                else:
                    draw.ellipse((xx - 8, yy - 8, xx + 8, yy + 8), fill="white", outline=color, width=4)
            previous = (xx, yy)

    draw.text((left, top - 26), layout.yaxis.title.text or "", font=_type(38), fill=INK, anchor="ls")
    draw.text(((left + right) / 2, bottom + 80), layout.xaxis.title.text or "",
              font=_type(38), fill=INK, anchor="mt")
    for label, color in legends.items():
        current_x, current_y = legend_positions[label]
        draw.line((current_x, current_y, current_x + 36, current_y), fill=color, width=6)
        draw.text((current_x + 48, current_y), label, font=_type(35), fill=INK, anchor="lm")
    output = io.BytesIO()
    img.save(output, format="PNG", compress_level=2, dpi=(300, 300))
    return ReportFigure(title, note, output.getvalue())
