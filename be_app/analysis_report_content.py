"""Scientific exhibits derived from the same analysis records as the UI."""

import io
from xml.sax.saxutils import escape

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from docx import Document
from reportlab.platypus import KeepTogether, Paragraph, Spacer

from be_app.be_reporting import be_tables
from be_app.nca_reporting import nca_tables
from be_app.publication_charts import publication_figure
from be_app.report_layout import (
    pdf_picture,
    pdf_table,
    standard_template_pdf,
    style_word,
    table_panels,
    word_figure,
    word_table,
)
from be_app.review import criterion_figures, forest_figure, residual_figures, workflow_table

COLORS = {"T": "#1f77b4", "R": "#d62728"}


def concentration_views(records):
    data = pd.DataFrame(records)
    if data.empty:
        return data, data
    data.loc[data.blq_flag.fillna(False).astype(bool), "concentration"] = 0
    mean = (data.groupby(["treatment", "nominal_time_h"]).concentration
            .agg(["mean", "std", "count"]).reset_index())
    return data, mean


def mean_figure(mean, *, vi=True):
    return px.line(
        mean, x="nominal_time_h", y="mean", error_y="std", color="treatment",
        color_discrete_map=COLORS, markers=True, template="plotly_white",
        title="Nồng độ trung bình (TB ± SD)" if vi else "Mean concentration (mean ± SD)",
        labels={"nominal_time_h": "Thời gian danh định (giờ)" if vi else "Nominal time (h)",
                "mean": "Nồng độ (ng/mL)" if vi else "Concentration (ng/mL)",
                "treatment": "Thuốc" if vi else "Treatment"},
    )


def individual_figure(frame, subject, log=False, *, vi=True):
    points = frame.loc[frame.concentration > 0] if log else frame
    return px.line(
        points.sort_values("actual_time_h"), x="actual_time_h", y="concentration", color="treatment",
        color_discrete_map=COLORS, line_group="period", markers=True, log_y=log,
        template="plotly_white",
        title=f"Nồng độ cá thể · {subject}" if vi else f"Individual concentration · {subject}",
        labels={"actual_time_h": "Thời gian (giờ)" if vi else "Time (h)",
                "concentration": "Nồng độ (ng/mL)" if vi else "Concentration (ng/mL)",
                "treatment": "Thuốc" if vi else "Treatment"},
    )


def nca_profile_figure(points, log, *, vi=True):
    plotted = points.loc[points.concentration > 0] if log else points
    figure = go.Figure()
    figure.add_scatter(x=plotted.time, y=plotted.concentration, mode="lines+markers",
                       name="Quan sát" if vi else "Observed")
    terminal = points.loc[points.terminal]
    if not terminal.empty:
        figure.add_scatter(x=terminal.time, y=terminal.predicted, mode="lines+markers",
                           name="Hồi quy λz" if vi else "λz regression")
    figure.update_layout(
        xaxis_title="Thời gian (h)" if vi else "Time (h)",
        yaxis_title="Nồng độ (ng/mL)" if vi else "Concentration (ng/mL)",
        yaxis_type="log" if log else "linear",
    )
    return figure


def analysis_exhibits(run, language="vi"):
    vi = language == "vi"
    results = run.get("be", [])
    nca = run.get("nca", [])
    data, mean = concentration_views(run.get("validated_data", []))
    pk = run.get("endpoint_data", nca)
    statistics = be_tables(results, data=pk, design=run.get("study", {}).get("design"))
    listings = [
        ("Nồng độ đã kiểm tra (ng/mL)" if vi else "Validated concentrations (ng/mL)",
         pd.DataFrame(run.get("validated_data", [])),
         ("subject_id", "period", "treatment", "analyte", "actual_time_h")),
        ("Cờ kiểm tra chất lượng" if vi else "Quality control flags",
         pd.DataFrame(run.get("qc_flags", [])), ()),
    ]
    if run.get("analysis_run_id"):
        listings.insert(0, ("Luồng phân tích" if vi else "Analysis workflow", workflow_table(run), ("Step",)))
    if tmax := run.get("tmax_comparison"):
        listings.append(("So sánh hỗ trợ Tmax (giờ)" if vi else "Supportive Tmax comparison (h)",
                         pd.DataFrame([tmax]), ("status", "method")))
    if "endpoint_data" in run:
        listings.append(("Thông số PK đầu vào" if vi else "Input PK parameters",
                         pd.DataFrame(pk), ("subject_id", "period", "treatment", "sequence")))
    listings.extend((f"NCA · {name}", frame, ("Subject", "Treatment", "Period", "Analyte"))
                    for name, frame in nca_tables(nca).items() if nca)
    candidates = pd.DataFrame([
        {**{key: row[key] for key in ("subject_id", "period", "treatment", "analyte") if key in row},
         **candidate}
        for row in nca for candidate in row.get("terminal_candidates", [])
    ])
    listings.append(("Các khoảng hồi quy λz" if vi else "λz candidate intervals", candidates,
                     ("subject_id", "period", "treatment", "analyte")))
    listings.extend((f"BE · {name}", frame, ("Dependent", "Endpoint", "Model", "Subject", "subject_id"))
                    for name, frame in statistics.items())
    if not mean.empty:
        listings.append(("Nồng độ theo thời gian · TB, SD và n" if vi else "Concentration over time · mean, SD and n",
                         mean.rename(columns={"mean": "Mean (ng/mL)", "std": "SD (ng/mL)"}), ()))
    return listings, _analysis_figures(run, data, mean, statistics, vi)


def _analysis_figures(run, data, mean, statistics, vi):
    if not mean.empty:
        yield publication_figure(
            mean_figure(mean, vi=vi),
            note=("Trung bình số học ± SD theo thuốc và thời gian danh định. BLQ được biểu diễn bằng 0."
                  if vi else "Arithmetic mean ± SD by treatment and nominal time. BLQ plotted as zero."),
        )
        for subject, frame in data.groupby("subject_id", sort=True):
            for log in (False, True):
                scale = ("bán log" if log else "tuyến tính") if vi else ("semilog" if log else "linear")
                figure = individual_figure(frame, subject, log, vi=vi)
                yield publication_figure(figure, f"{figure.layout.title.text} · {scale}",
                                         "Nguồn: dữ liệu nồng độ QC." if vi else "Source: validated concentrations.")
    if run.get("be"):
        yield publication_figure(
            forest_figure(run["be"]),
            "GMR và CI90 theo từng chỉ số PK" if vi else "GMR and 90% CI by endpoint",
            ("CI90: màu xám biểu thị khoảng tham khảo; vùng xanh là giới hạn dùng cho tiêu chí CI90."
             if vi else "Grey marks contextual CI90 limits. Blue marks the CI90 decision interval."),
        )
        for figure in criterion_figures(run["be"]):
            yield publication_figure(figure, note="Đường đứt nét: ngưỡng tiêu chí." if vi
                                     else "Dashed line: criterion threshold.")
    for profile in run.get("nca", []):
        points = pd.DataFrame(profile.get("profile_points", []))
        if points.empty:
            continue
        identifier = " / ".join(str(profile.get(k, "")) for k in ("subject_id", "period", "treatment", "analyte"))
        for log in (False, True):
            scale = ("bán log" if log else "tuyến tính") if vi else ("semilog" if log else "linear")
            yield publication_figure(nca_profile_figure(points, log, vi=vi), f"NCA · {identifier} · {scale}",
                                     "Nguồn: kết quả NCA." if vi else "Source: NCA results.")
    diagnostic = statistics["Residual Diagnostics"]
    if diagnostic.empty:
        diagnostic = statistics["Residuals"].assign(Model="Stored model residuals")
    if not diagnostic.empty:
        for (endpoint, model), frame in diagnostic.groupby(["Dependent", "Model"], sort=False):
            for figure in residual_figures(frame):
                yield publication_figure(figure, f"{endpoint} · {model} · {figure.layout.title.text}",
                                         "Chẩn đoán mô tả phần dư." if vi else "Descriptive residual diagnostics.")


def word_exhibits(doc, listings, figures, *, level=2, vi=True):
    for index, (title, frame, keys) in enumerate((s for s in listings if not s[1].empty), 1):
        for panel, (headers, rows) in enumerate(table_panels(frame, keys=keys), 1):
            doc.add_heading(f"{'Bảng' if vi else 'Table'} A{index}.{panel} · {title}", level)
            word_table(doc, headers, rows)
    for index, figure in enumerate((f for f in figures if f is not None), 1):
        label = f"{'Hình' if vi else 'Figure'} A{index}. {figure.title}"
        doc.add_heading(label, level)
        word_figure(doc, figure.png, figure.note or label)


def pdf_exhibits(story, listings, figures, width, font, styles, *, level=2, vi=True):
    heading = styles[f"Heading{level}"]
    for index, (title, frame, keys) in enumerate((s for s in listings if not s[1].empty), 1):
        for panel, (headers, rows) in enumerate(table_panels(frame, keys=keys), 1):
            story.extend([
                Paragraph(escape(f"{'Bảng' if vi else 'Table'} A{index}.{panel} · {title}"), heading),
                pdf_table(headers, rows, width, font), Spacer(1, 5),
            ])
    for index, figure in enumerate((f for f in figures if f is not None), 1):
        label = f"{'Hình' if vi else 'Figure'} A{index}. {figure.title}"
        story.append(KeepTogether([
            Paragraph(escape(label), heading), pdf_picture(figure.png, width),
            Paragraph(escape(figure.note or label), styles["Normal"]), Spacer(1, 6),
        ]))


def quick_reports(result, design, concentration_figure=None):
    """Export the current quick analysis without persisting a study or claiming approval."""
    run = {"be": result.results, "nca": result.nca.to_dict("records"),
           "endpoint_data": result.endpoints.to_dict("records"), "study": {"design": design}}
    listings, generated = analysis_exhibits(run)
    tmax = vars(result.tmax)
    listings[:0] = [
        ("Đánh giá tổng thể", pd.DataFrame([{"Kết quả": result.overall_status, "Thiết kế": design}]), ()),
        ("So sánh Tmax (giờ)", pd.DataFrame([tmax]), ("status", "method")),
        ("Cảnh báo phân tích", pd.DataFrame({"Cảnh báo": result.warnings}), ()),
    ]
    if result.concentrations is not None:
        listings.insert(3, ("Nồng độ đầu vào NCA (ng/mL)", result.concentrations,
                            ("subject_id", "period", "treatment", "actual_time_h")))
    figures = [publication_figure(concentration_figure, "Nồng độ theo thời gian · từng hồ sơ",
                                  "Nguồn: dữ liệu phân tích nhanh.") if concentration_figure is not None else None,
               *generated]
    return standalone_reports("Báo cáo phân tích tương đương sinh học nhanh", result.provenance, listings, figures)


def standalone_reports(title, provenance, listings, figures=()):
    doc = Document()
    style_word(doc)
    doc.add_paragraph(title, "Title")
    doc.add_paragraph("Bản dự thảo phục vụ rà soát.")
    doc.add_heading("Nguồn và cấu hình phân tích", 1)
    for key, value in provenance.items():
        doc.add_paragraph(f"{key} = {value}")
    doc.add_heading("Bảng và hình phân tích", 1)
    word_exhibits(doc, listings, figures)
    word = io.BytesIO()
    doc.save(word)
    payload = word.getvalue()
    return payload, standard_template_pdf(payload, title)


def planning_exhibits(plan):
    if not plan:
        return [], []
    listings = [("Kết quả tính cỡ mẫu theo chỉ số PK", pd.DataFrame(plan.get("results", [])), ("endpoint",))]
    curve = pd.DataFrame(plan.get("curve", []))
    figures = []
    if not curve.empty:
        listings.append(("Lực kiểm định theo cỡ mẫu", curve, ("n",)))
        figures.append(publication_figure(
            power_figure(curve), note=f"Chỉ số PK chi phối: {plan.get('curve_endpoint', '—')}.",
        ))
    return listings, figures


def power_figure(curve):
    return px.line(curve, x="n", y="Power", markers=True, template="plotly_white",
                   color_discrete_sequence=[COLORS["T"]],
                   title="Lực kiểm định theo cỡ mẫu",
                   labels={"n": "Cỡ mẫu đánh giá", "Power": "Lực kiểm định (tỷ lệ)"})
