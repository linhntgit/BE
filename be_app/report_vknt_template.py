"""Mẫu dự thảo báo cáo nghiên cứu tương đương sinh học.

Provides full, high-fidelity Word (.docx) and PDF (.pdf) generation. Automatically binds
available study data, PK parameters, ANOVA tables, 90% confidence intervals, and calculates
`Power_TOST` (explicitly omitting `Power_80_20`). Unprovided or manual sections are
conspicuously marked with standardized user-input requirements [YÊU CẦU NGƯỜI DÙNG BỔ SUNG: ... ]
highlighted in red for an independent author/reviewer to complete.
"""

from __future__ import annotations

import io
import math
from datetime import datetime

import numpy as np
import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from scipy.stats import gmean, nct, t

from be_app.analysis_report_content import analysis_exhibits, concentration_views, mean_figure, word_exhibits
from be_app.branding import DEVELOPER, software_attribution
from be_app.document_standards import (
    LEGACY_MISSING_VI,
    REQ_USER_INPUT_PREFIX_VI,
    req_user_input,
)
from be_app.persistence import Project
from be_app.publication_charts import publication_figure
from be_app.report_layout import format_word_table, standard_template_pdf, style_word, word_figure

STATUS_VI = "BÁO CÁO KẾT QUẢ NGHIÊN CỨU TƯƠNG ĐƯƠNG SINH HỌC"
CONTROLLED_LABEL = "ĐƯỢC KIỂM SOÁT / Controlled Copy"
CONFIDENTIAL_LABEL = "CONFIDENTIAL / BẢO MẬT"

# Standard Abbreviations table matching the VKNT HCMC template
VKNT_REPORT_ABBREVIATIONS = [
    ("ADR", "Adverse Drug Reactions", "Phản ứng có hại của thuốc / Phản ứng bất lợi"),
    ("ALT (SGPT)", "Alanine aminotransferase", "Men gan Alanin aminotransferase"),
    ("ANOVA", "Analysis of Variance", "Phân tích phương sai"),
    ("AST (SGOT)", "Aspartate aminotransferase", "Men gan Aspartat aminotransferase"),
    ("AUC0-t", "Area under the concentration-time curve to time t", "Diện tích dưới đường cong từ 0 đến thời điểm t định lượng cuối"),
    ("AUC0-inf", "Area under the concentration-time curve to infinity", "Diện tích dưới đường cong ngoại suy đến vô cùng"),
    ("BMI", "Body Mass Index", "Chỉ số khối cơ thể (kg/m²)"),
    ("BUN", "Blood Urea Nitrogen", "Chỉ số nitơ ure huyết"),
    ("Cmax", "Maximal plasma concentration", "Nồng độ đỉnh của thuốc trong huyết tương"),
    ("CI", "Confidence Interval", "Khoảng tin cậy (90% CI cho nghiên cứu BE)"),
    ("CV", "Coefficient of Variation", "Hệ số biến thiên / Độ phân tán (%)"),
    ("EMA", "European Medicines Agency", "Cơ quan Quản lý Dược phẩm Châu Âu"),
    ("FDA", "Food and Drug Administration", "Cục Quản lý Thực phẩm và Dược phẩm Hoa Kỳ"),
    ("GCP", "Good Clinical Practice", "Thực hành tốt thử thuốc trên lâm sàng"),
    ("GGT", "Gamma-glutamyl transferase", "Men gan Gamma-glutamyl transferase"),
    ("GLP", "Good Laboratory Practice", "Thực hành tốt phòng kiểm nghiệm / thử nghiệm"),
    ("HBsAg", "Hepatitis B surface Antigen", "Kháng nguyên bề mặt virus viêm gan B"),
    ("HCV", "Hepatitis C Virus", "Virus viêm gan C"),
    ("HIV/AIDS", "Human Immunodeficiency Virus", "Virus / Hội chứng suy giảm miễn dịch mắc phải"),
    ("Kel", "Elimination rate constant", "Hằng số tốc độ thải trừ"),
    ("NTN", "Volunteer / Subject", "Người tình nguyện tham gia nghiên cứu"),
    ("Power_TOST", "Statistical Power of Two One-Sided Tests", "Lực kiểm định thống kê tương đương sinh học (thay thế Power_80_20)"),
    ("SD", "Standard Deviation", "Độ lệch chuẩn"),
    ("SOP", "Standard Operating Procedure", "Quy trình thao tác chuẩn"),
    ("TB", "Mean", "Giá trị trung bình"),
    ("t1/2", "Elimination half-life", "Thời gian bán thải"),
    ("Tmax", "Time to peak concentration", "Thời gian đạt nồng độ đỉnh trong huyết tương"),
]

# Schedule of events (Bảng 1)
VKNT_REPORT_SCHEDULE = [
    ("Ký 'Phiếu cung cấp thông tin và Giấy chấp thuận tình nguyện tham gia nghiên cứu'", "+", "-", "-", "-", "-"),
    ("Hỏi tiền sử bệnh tật, tiền sử dị ứng, tiền sử dùng thuốc", "+", "-", "-", "-", "-"),
    ("Khám sức khỏe tổng quát", "+", "-", "-", "-", "+"),
    ("Xét nghiệm viêm gan siêu vi B, C và HIV", "+", "-", "-", "-", "-"),
    ("Xét nghiệm huyết học, sinh hóa máu, tổng phân tích nước tiểu", "+", "-", "-", "-", "+"),
    ("Kiểm tra dấu hiệu sinh tồn (Huyết áp, Mạch, Nhiệt độ)", "+", "+", "-", "+", "+"),
    ("Ngẫu nhiên hóa phân nhóm / chuỗi điều trị", "+", "-", "-", "-", "-"),
    ("Tập trung người tình nguyện trước nghiên cứu", "-", "+", "-", "+", "-"),
    ("Uống thuốc nghiên cứu (Thuốc Thử / Đối chứng)", "-", "+", "-", "+", "-"),
    ("Lấy mẫu máu định lượng nồng độ thuốc", "-", "+", "-", "+", "-"),
    ("Kiểm tra tình trạng bệnh tật, thuốc uống trước và trong nghiên cứu", "+", "+", "+", "+", "+"),
    ("Theo dõi và xử trí phản ứng bất lợi (AE / ADR)", "+", "+", "+", "+", "+"),
]

# Summary of bioanalytical validation (Bảng 2)
VKNT_REPORT_BIOANALYTICAL_SUMMARY = [
    ("Hệ thống thiết bị phân tích", "Hệ thống sắc ký lỏng khối phổ (LC-MS/MS) hoặc HPLC đầu dò PDA/UV"),
    ("Chất chuẩn / Chất chuẩn nội", "Hoạt chất nghiên cứu chuẩn đối chiếu và Chất chuẩn nội phù hợp"),
    ("Tính đặc hiệu (Selectivity)", "Trên sắc ký đồ của mẫu chuẩn, đỉnh hoạt chất và chất chuẩn nội tách rõ, không bị nhiễu bởi huyết tương trắng"),
    ("Giới hạn định lượng dưới (LLOQ)", "Đạt độ nhạy cần thiết (≤ 5% Cmax dự kiến), S/N ≥ 10"),
    ("Khoảng tuyến tính và hệ số tương quan", "Khoảng nồng độ bao phủ toàn bộ nồng độ dự kiến trong mẫu máu, R² ≥ 0.99"),
    ("Độ đúng và độ chính xác trong ngày (Intra-day)", "Độ đúng: 85.0% - 115.0% (LLOQ: 80.0% - 120.0%); Độ chính xác (CV): ≤ 15.0% (LLOQ ≤ 20.0%)"),
    ("Độ đúng và độ chính xác giữa các ngày (Inter-day)", "Độ đúng: 85.0% - 115.0%; Độ chính xác (CV): ≤ 15.0%"),
    ("Hiệu suất chiết (Recovery)", "Nhất quán và có thể lặp lại trên các mức nồng độ QC thấp, vừa, cao"),
    ("Độ ổn định dung dịch chuẩn gốc", "Ổn định ở nhiệt độ phòng ≥ 6 giờ; ổn định ở 2 - 8°C ≥ 30 - 90 ngày"),
    ("Độ ổn định trong dịch sinh học", "Rã đông qua 3 chu kỳ; ngắn hạn ở nhiệt độ phòng ≥ 6h; dài hạn ở ≤ -20°C ≥ 90 ngày; khay tiêm mẫu ≥ 24h"),
]

# Summary of vital signs (Bảng 3)
VKNT_REPORT_VITAL_SIGNS_DEFAULT = [
    "Huyết áp tâm thu (mmHg)",
    "Huyết áp tâm trương (mmHg)",
    "Mạch (lần/phút)",
    "Nhiệt độ (°C)",
]

# List of Appendices (Phụ lục 10.1 - 10.7)
VKNT_REPORT_APPENDICES = [
    ("Phụ lục 10.1", "Các thông tin về nghiên cứu", [
        ("10.1.1", "Đề cương nghiên cứu"),
        ("10.1.2", "Mẫu 'Phiếu cung cấp thông tin và Giấy chấp thuận tình nguyện tham gia nghiên cứu'"),
        ("10.1.3", "Quyết định thành lập Hội đồng Đạo đức và danh sách thành viên Hội đồng"),
        ("10.1.4", "Văn bản chấp thuận của Hội đồng Đạo đức cho phép tiến hành nghiên cứu"),
        ("10.1.5", "Giấy chứng chỉ, chứng nhận GCP, GLP, ISO và lý lịch nghiên cứu viên"),
    ]),
    ("Phụ lục 10.2", "Báo cáo kết quả định lượng thuốc nghiên cứu", [
        ("10.2.1", "Phiếu kiểm nghiệm thuốc thử nghiệm và thuốc đối chứng"),
        ("10.2.2", "Quy trình thử nghiệm và kết quả kiểm tra chất lượng thuốc"),
    ]),
    ("Phụ lục 10.3", "Dữ liệu nghiên cứu lâm sàng", [
        ("10.3.1", "Báo cáo chi tiết dữ liệu lâm sàng"),
        ("10.3.2", "Hồ sơ người tình nguyện (CRF tóm tắt) và kết quả xét nghiệm"),
    ]),
    ("Phụ lục 10.4", "Báo cáo thẩm định phương pháp phân tích", [
        ("10.4.1", "Báo cáo thẩm định đầy đủ phương pháp phân tích"),
        ("10.4.2", "Báo cáo thẩm định một phần phương pháp phân tích (nếu có)"),
        ("10.4.3", "Báo cáo tái thẩm định phương pháp phân tích"),
        ("10.4.4", "Sắc ký đồ thẩm định phương pháp (tối thiểu 20% sắc ký đồ)"),
    ]),
    ("Phụ lục 10.5", "Báo cáo quá trình phân tích mẫu người tình nguyện", [
        ("10.5.1", "Báo cáo chi tiết các đợt phân tích mẫu NTN"),
        ("10.5.2", "Một số sắc ký đồ phân tích mẫu NTN (20% đại diện)"),
        ("10.5.3", "Kết quả tái phân tích mẫu (ISR - Incurred Sample Reanalysis)"),
    ]),
    ("Phụ lục 10.6", "Báo cáo phân tích thống kê chi tiết", [
        ("10.6.1", "Chương trình phân tích và nhật ký tính toán (SAS/WinNonlin/BE_app)"),
        ("10.6.2", "Bảng dữ liệu nồng độ và thông số PK đầy đủ của từng cá thể"),
    ]),
    ("Phụ lục 10.7", "Tài liệu tham khảo — Danh mục SOP — Hồ sơ liên quan", [
        ("10.7.1", "Danh mục tài liệu tham khảo khoa học"),
        ("10.7.2", "Danh mục quy trình thao tác chuẩn (SOP) áp dụng"),
    ]),
]


def _field(value: object, field_name: str, guidance: str = "") -> str:
    """Helper returning clean string or prominent user input request placeholder."""
    text = str(value).strip() if value is not None else ""
    if text and text not in ("None", "[]", "{}"):
        return text
    return req_user_input(
        field_name,
        guidance or f"Nhập thông tin {field_name} theo hồ sơ báo cáo nghiên cứu",
        language="vi",
        context="report",
    )


def _fmt_date(date_str: str) -> str:
    """Format YYYY-MM-DD to DD/MM/YYYY."""
    text = str(date_str).strip() if date_str else ""
    if not text:
        return ""
    try:
        parts = text.split("-")
        if len(parts) == 3:
            return f"{parts[2]}/{parts[1]}/{parts[0]}"
    except Exception:
        pass
    return text


def _calculate_power_tost(se: float, estimate: float, df: int, lower: float = 0.8, upper: float = 1.25) -> float:
    """Calculate exact TOST power using non-central t distribution (Schuirmann 1987)."""
    try:
        if se <= 0 or df <= 0:
            return 0.0
        critical = float(t.ppf(0.95, df))
        t1 = (estimate - math.log(lower)) / se
        t2 = (estimate - math.log(upper)) / se
        pow_val = float(nct.cdf(-critical, df, t2) - nct.cdf(critical, df, t1))
        return max(0.0, min(1.0, pow_val))
    except Exception:
        return 0.0


def build_vknt_report_data(project: Project, run_index: int = -1) -> dict:
    """Extract and compute all study, clinical, bioanalytical, PK, and statistical data."""
    study = project.study
    design_description = {
        "2x2": "chéo đôi ngẫu nhiên 2 kỳ, 2 trình tự (2×2)",
        "parallel": "song song, hai nhánh T/R",
        "partial3": "chéo lặp 3 kỳ (partial replicate)",
        "full4": "chéo lặp 4 kỳ (full replicate)",
    }.get(study.design, str(study.design))
    today_str = datetime.now().strftime("%d/%m/%Y")
    current_year = datetime.now().strftime("%Y")

    has_run = bool(
        project.runs
        and (
            run_index < len(project.runs)
            if run_index >= 0
            else abs(run_index) <= len(project.runs)
        )
    )
    run = project.runs[run_index] if has_run else {}
    p_details = getattr(study, "protocol_details", {}) or {}

    # Basic metadata
    substance = _field(getattr(study, "active_ingredient", None), "Tên hoạt chất", "Ví dụ: Cefixim, Paracetamol...")
    dose = _field(getattr(study, "dose", None), "Hàm lượng", "Ví dụ: 100 mg, 60 mg...")
    dose_unit = getattr(study, "dose_unit", "mg") or "mg"
    dosage_form = _field(getattr(study, "test_dosage_form", None) or getattr(study, "formulation", None), "Dạng bào chế", "Ví dụ: Bột pha hỗn dịch uống, Viên nén bao phim...")

    test_product = _field(getattr(study, "test_product", None), "Tên thuốc thử nghiệm", "Tên thương mại của thuốc thử")
    ref_product = _field(getattr(study, "reference_product", None), "Tên thuốc đối chứng", "Tên biệt dược gốc / thuốc đối chứng")
    sponsor = _field(getattr(study, "sponsor", None) or getattr(study, "test_manufacturer", None), "Đơn vị yêu cầu / Nhà sản xuất thuốc thử", "Tên cơ sở tài trợ / nhà sản xuất")
    cro = _field(getattr(study, "study_site", None) or getattr(study, "cro", None), "Đơn vị nghiên cứu", "Tên cơ sở thử nghiệm tương đương sinh học")
    cro_address = _field(p_details.get("study_site_address"), "Địa chỉ đơn vị nghiên cứu", "Địa chỉ cơ sở nghiên cứu")
    governing_body = p_details.get("governing_body") or "BỘ Y TẾ"
    lab_accreditation = p_details.get("lab_accreditation") or "ISO/IEC 17025 / GLP / GCP"
    location = p_details.get("study_location") or "TP. HỒ CHÍ MINH"
    pi = _field(getattr(study, "principal_investigator", None), "Chủ nhiệm đề tài", "Họ tên và chức danh Chủ nhiệm đề tài (PI)")

    study_id = getattr(study, "study_id", "BE-REPORT-01") or "BE-REPORT-01"
    study_title = getattr(study, "title", None) or f"Đánh giá tương đương sinh học của {dosage_form} {test_product} ({substance} {dose}) do {sponsor} sản xuất so với {ref_product}"

    # Clinical & analytical dates
    clin_p1 = _field(p_details.get("clinical_period_1") or _fmt_date(getattr(study, "clinical_start_date", "")), "Thời gian lâm sàng Giai đoạn 1", "Ngày/tháng/năm thực hiện Giai đoạn 1")
    clin_p2 = _field(p_details.get("clinical_period_2") or _fmt_date(getattr(study, "clinical_end_date", "")), "Thời gian lâm sàng Giai đoạn 2", "Ngày/tháng/năm thực hiện Giai đoạn 2")
    analytical_dates = _field(p_details.get("bioanalytical_period") or _fmt_date(getattr(study, "bioanalytical_start_date", "")), "Thời gian phân tích mẫu sinh học", "Ví dụ: Từ 04/07/2026 đến 28/07/2026")

    # Personnel details
    clin_physician = _field(p_details.get("clinical_physician"), "Bác sĩ lâm sàng", "Họ tên, đơn vị công tác của Bác sĩ lâm sàng (Bệnh viện)")
    clin_head = _field(p_details.get("clinical_head"), "Phụ trách lâm sàng", "Họ tên cán bộ phụ trách lâm sàng")
    bio_head = _field(p_details.get("analytical_head"), "Phụ trách phân tích mẫu sinh học", "Họ tên cán bộ phụ trách phân tích mẫu sinh học")
    stat_head = _field(p_details.get("statistical_head"), "Phụ trách thống kê & quản lý dữ liệu", "Họ tên cán bộ phụ trách quản lý dữ liệu, phân tích thống kê")
    qa_head = _field(p_details.get("qa_head"), "Phụ trách đảm bảo chất lượng", "Họ tên cán bộ phụ trách QA/QC")

    # Product descriptions
    test_batch = _field(getattr(study, "test_batch", None), "Số lô thuốc thử", "Số lô sản xuất của thuốc thử nghiệm")
    test_mfg = _field(p_details.get("test_mfg_date"), "Ngày sản xuất thuốc thử", "Ngày/tháng/năm")
    test_exp = _field(getattr(study, "test_expiry_date", None) or p_details.get("test_expiry_date"), "Hạn dùng thuốc thử", "Ngày/tháng/năm")
    test_size = _field(p_details.get("test_batch_size"), "Cỡ lô sản xuất thuốc thử", "Ví dụ: 100.000 gói")
    test_reg = _field(p_details.get("test_reg_number"), "Số đăng ký / Số giấy phép thuốc thử", "Ví dụ: VD-16000-11")

    ref_batch = _field(getattr(study, "reference_batch", None), "Số lô thuốc đối chứng", "Số lô sản xuất thuốc đối chứng")
    ref_mfg = _field(p_details.get("ref_mfg_date"), "Ngày sản xuất thuốc đối chứng", "Tháng/năm")
    ref_exp = _field(getattr(study, "reference_expiry_date", None) or p_details.get("ref_expiry_date"), "Hạn dùng thuốc đối chứng", "Tháng/năm")
    ref_mfr = _field(getattr(study, "reference_manufacturer", None) or p_details.get("ref_manufacturer"), "Nhà sản xuất thuốc đối chứng", "Tên và địa chỉ nhà sản xuất thuốc đối chứng")

    # Sample size and subjects count
    synthetic_allocation = {row["subject_id"] for row in project.allocation if row.get("subject_id")}
    n_enrolled = (len(synthetic_allocation) if study.is_demo and synthetic_allocation
                  else _field(p_details.get("n_enrolled"), "Số người thực tế đã tuyển"))
    n_analyzed = "—"
    withdraw_text = "[CẦN BỔ SUNG DỮ LIỆU] Cần đối chiếu số người rút và lý do từ hồ sơ nghiên cứu."

    # Process NCA data if available
    nca_rows = run.get("nca", [])
    pk_subject_table = []
    pk_ln_table = []
    pk_summary_s1 = []
    pk_replicate_note = ""
    auc_ratio_t = auc_ratio_r = None
    tmax_wilcoxon_table = []
    tmax_result = run.get("tmax_comparison") or {}
    saved_wilcoxon = (tmax_result.get("status") == "EVALUABLE"
                       and "wilcoxon" in (tmax_result.get("method") or "").lower())
    wilcoxon_p = tmax_result.get("p_value") if saved_wilcoxon else None
    wilcoxon_stat = tmax_result.get("statistic") if saved_wilcoxon else None

    if nca_rows:
        df_nca = pd.DataFrame(nca_rows)
        # Unique subjects
        subjects = sorted(df_nca["subject_id"].unique(), key=lambda s: str(s))
        n_analyzed = len(subjects)

        # Replicate designs have more than one NCA profile for a subject/treatment.
        # Aggregate only the descriptive subject tables; BE statistics use the
        # original per-period profiles saved in the analysis run.
        is_replicate = df_nca.duplicated(["subject_id", "treatment"]).any()
        if is_replicate:
            pk_replicate_note = (
                "Thiết kế replicate: trong Bảng 6 và 7, mỗi giá trị T/R của từng NTN "
                "là trung bình cộng các kỳ dùng cùng thuốc; giá trị ln là ln của "
                "trung bình đó. Đây là thống kê mô tả, không dùng thay cho phân tích "
                "BE theo từng kỳ. Bảng 13 so sánh Tmax trung bình từng NTN chỉ có "
                "tính chất thăm dò."
            )

        def subject_treatment_table(parameter: str) -> pd.DataFrame:
            return df_nca.pivot_table(
                index="subject_id", columns="treatment", values=parameter, aggfunc="mean"
            )

        piv_cmax = subject_treatment_table("cmax")
        piv_tmax = subject_treatment_table("tmax")
        piv_auct = subject_treatment_table("auc_last")
        auc_inf_column = "auc_inf"
        if "auc_inf" not in df_nca or df_nca["auc_inf"].isna().all():
            auc_inf_column = "auc_inf_pred"
        piv_aucinf = subject_treatment_table(auc_inf_column)
        piv_thalf = subject_treatment_table("half_life")
        piv_kel = subject_treatment_table("lambda_z")

        for idx, sid in enumerate(subjects, 1):
            t_cmax = piv_cmax.loc[sid, "T"] if "T" in piv_cmax.columns and sid in piv_cmax.index else np.nan
            r_cmax = piv_cmax.loc[sid, "R"] if "R" in piv_cmax.columns and sid in piv_cmax.index else np.nan
            t_tmax = piv_tmax.loc[sid, "T"] if "T" in piv_tmax.columns and sid in piv_tmax.index else np.nan
            r_tmax = piv_tmax.loc[sid, "R"] if "R" in piv_tmax.columns and sid in piv_tmax.index else np.nan
            t_auct = piv_auct.loc[sid, "T"] if "T" in piv_auct.columns and sid in piv_auct.index else np.nan
            r_auct = piv_auct.loc[sid, "R"] if "R" in piv_auct.columns and sid in piv_auct.index else np.nan
            t_aucinf = piv_aucinf.loc[sid, "T"] if "T" in piv_aucinf.columns and sid in piv_aucinf.index else np.nan
            r_aucinf = piv_aucinf.loc[sid, "R"] if "R" in piv_aucinf.columns and sid in piv_aucinf.index else np.nan
            t_thalf = piv_thalf.loc[sid, "T"] if "T" in piv_thalf.columns and sid in piv_thalf.index else np.nan
            r_thalf = piv_thalf.loc[sid, "R"] if "R" in piv_thalf.columns and sid in piv_thalf.index else np.nan
            t_kel = piv_kel.loc[sid, "T"] if "T" in piv_kel.columns and sid in piv_kel.index else np.nan
            r_kel = piv_kel.loc[sid, "R"] if "R" in piv_kel.columns and sid in piv_kel.index else np.nan

            pk_subject_table.append({
                "stt": str(idx),
                "subject_id": str(sid),
                "t_cmax": f"{t_cmax:.3f}" if pd.notna(t_cmax) else "—",
                "r_cmax": f"{r_cmax:.3f}" if pd.notna(r_cmax) else "—",
                "t_tmax": f"{t_tmax:.2f}" if pd.notna(t_tmax) else "—",
                "r_tmax": f"{r_tmax:.2f}" if pd.notna(r_tmax) else "—",
                "t_auct": f"{t_auct:.2f}" if pd.notna(t_auct) else "—",
                "r_auct": f"{r_auct:.2f}" if pd.notna(r_auct) else "—",
                "t_aucinf": f"{t_aucinf:.2f}" if pd.notna(t_aucinf) else "—",
                "r_aucinf": f"{r_aucinf:.2f}" if pd.notna(r_aucinf) else "—",
                "t_thalf": f"{t_thalf:.2f}" if pd.notna(t_thalf) else "—",
                "r_thalf": f"{r_thalf:.2f}" if pd.notna(r_thalf) else "—",
                "t_kel": f"{t_kel:.4f}" if pd.notna(t_kel) else "—",
                "r_kel": f"{r_kel:.4f}" if pd.notna(r_kel) else "—",
            })

            # Ln-transformed Table 7
            ln_t_cmax = math.log(t_cmax) if pd.notna(t_cmax) and t_cmax > 0 else np.nan
            ln_r_cmax = math.log(r_cmax) if pd.notna(r_cmax) and r_cmax > 0 else np.nan
            ln_diff_cmax = (ln_t_cmax - ln_r_cmax) if pd.notna(ln_t_cmax) and pd.notna(ln_r_cmax) else np.nan

            ln_t_auct = math.log(t_auct) if pd.notna(t_auct) and t_auct > 0 else np.nan
            ln_r_auct = math.log(r_auct) if pd.notna(r_auct) and r_auct > 0 else np.nan
            ln_diff_auct = (ln_t_auct - ln_r_auct) if pd.notna(ln_t_auct) and pd.notna(ln_r_auct) else np.nan

            ln_t_aucinf = math.log(t_aucinf) if pd.notna(t_aucinf) and t_aucinf > 0 else np.nan
            ln_r_aucinf = math.log(r_aucinf) if pd.notna(r_aucinf) and r_aucinf > 0 else np.nan
            ln_diff_aucinf = (ln_t_aucinf - ln_r_aucinf) if pd.notna(ln_t_aucinf) and pd.notna(ln_r_aucinf) else np.nan

            pk_ln_table.append({
                "stt": str(idx),
                "subject_id": str(sid),
                "ln_t_cmax": f"{ln_t_cmax:.3f}" if pd.notna(ln_t_cmax) else "—",
                "ln_r_cmax": f"{ln_r_cmax:.3f}" if pd.notna(ln_r_cmax) else "—",
                "ln_diff_cmax": f"{ln_diff_cmax:.3f}" if pd.notna(ln_diff_cmax) else "—",
                "ln_t_auct": f"{ln_t_auct:.3f}" if pd.notna(ln_t_auct) else "—",
                "ln_r_auct": f"{ln_r_auct:.3f}" if pd.notna(ln_r_auct) else "—",
                "ln_diff_auct": f"{ln_diff_auct:.3f}" if pd.notna(ln_diff_auct) else "—",
                "ln_t_aucinf": f"{ln_t_aucinf:.3f}" if pd.notna(ln_t_aucinf) else "—",
                "ln_r_aucinf": f"{ln_r_aucinf:.3f}" if pd.notna(ln_r_aucinf) else "—",
                "ln_diff_aucinf": f"{ln_diff_aucinf:.3f}" if pd.notna(ln_diff_aucinf) else "—",
            })

        # Summary statistics for Table S1 & Table 8
        param_defs = [
            ("AUC0-t (µg·h/mL)", "auc_last", 2),
            ("AUC0-inf (µg·h/mL)", "auc_inf" if "auc_inf" in df_nca.columns else "auc_inf_pred", 2),
            ("Cmax (µg/mL)", "cmax", 3),
            ("Tmax (h)", "tmax", 2),
            ("t1/2 (h)", "half_life", 2),
            ("Kel (1/h)", "lambda_z", 4),
        ]

        mean_auct_t, mean_aucinf_t = 0.0, 0.0
        mean_auct_r, mean_aucinf_r = 0.0, 0.0

        for p_label, p_col, decimals in param_defs:
            for trt in ["T", "R"]:
                sub = df_nca[df_nca["treatment"] == trt][p_col].dropna()
                if not sub.empty:
                    m = float(sub.mean())
                    pos = sub[sub > 0]
                    gm = float(gmean(pos)) if not pos.empty else m
                    sd = float(sub.std()) if len(sub) > 1 else 0.0
                    cv = (sd / m * 100.0) if m != 0 else 0.0
                    mi, ma = float(sub.min()), float(sub.max())

                    if p_col in ("auc_last",) and trt == "T":
                        mean_auct_t = m
                    elif p_col in ("auc_last",) and trt == "R":
                        mean_auct_r = m
                    elif p_col in ("auc_inf", "auc_inf_pred") and trt == "T":
                        mean_aucinf_t = m
                    elif p_col in ("auc_inf", "auc_inf_pred") and trt == "R":
                        mean_aucinf_r = m

                    pk_summary_s1.append({
                        "param": p_label,
                        "treatment": "Thuốc thử (T)" if trt == "T" else "Thuốc đối chứng (R)",
                        "mean": f"{m:.{decimals}f}",
                        "geomean": f"{gm:.{decimals}f}",
                        "sd": f"{sd:.{decimals}f}",
                        "cv": f"{cv:.2f}%",
                        "range": f"{mi:.{decimals}f} – {ma:.{decimals}f}",
                    })

        if mean_aucinf_t > 0:
            auc_ratio_t = (mean_auct_t / mean_aucinf_t) * 100.0
        if mean_aucinf_r > 0:
            auc_ratio_r = (mean_auct_r / mean_aucinf_r) * 100.0

        # Wilcoxon test for Tmax (Table 13)
        if saved_wilcoxon and {"T", "R"} <= set(piv_tmax.columns):
            common = piv_tmax.dropna().index
            if len(common) >= 3:
                t_vals = piv_tmax.loc[common, "T"]
                r_vals = piv_tmax.loc[common, "R"]
                diffs = t_vals - r_vals

                non_zero = diffs[diffs != 0]
                ranks = non_zero.abs().rank(method="average")

                for idx, sid in enumerate(common, 1):
                    val_t = t_vals.loc[sid]
                    val_r = r_vals.loc[sid]
                    d = val_t - val_r
                    rank_str = "—"
                    pos_str = "—"
                    neg_str = "—"
                    if d != 0 and sid in ranks.index:
                        rk = ranks.loc[sid]
                        rank_str = f"{rk:.1f}"
                        if d > 0:
                            pos_str = f"{rk:.1f}"
                        else:
                            neg_str = f"{rk:.1f}"
                    tmax_wilcoxon_table.append({
                        "stt": str(idx),
                        "subject_id": str(sid),
                        "t_val": f"{val_t:.2f}",
                        "r_val": f"{val_r:.2f}",
                        "diff": f"{d:+.2f}" if d != 0 else "0.00",
                        "rank": rank_str,
                        "pos_rank": pos_str,
                        "neg_rank": neg_str,
                    })

    # BE confidence intervals and ANOVA
    be_results = run.get("be", [])
    be_summary_table = []
    be_power_table = []
    anova_table = []

    for b in be_results:
        ep = b.get("endpoint", "")
        ep_label = "AUC0-t" if ep == "auc_last" else ("Cmax" if ep == "cmax" else ("AUC0-inf" if "inf" in ep else ep))
        gmr = b.get("gmr")
        ci_l = b.get("ci_lower")
        ci_u = b.get("ci_upper")
        decision = {"PASS": "Đạt", "FAIL": "Không đạt"}.get(b.get("decision"), "Không thể kết luận")
        criterion = next((x for x in b.get("criteria", []) if "CI 90% within acceptance" in x["criterion"]), None)
        lower, upper = b.get("lower_limit"), b.get("upper_limit")

        be_summary_table.append({
            "param": ep_label,
            "gmr": f"{gmr:.2%}" if gmr is not None else "—",
            "ci": f"{ci_l:.2%} – {ci_u:.2%}" if ci_l is not None and ci_u is not None else "—",
            "criteria": f"{lower:.2%} – {upper:.2%}" if criterion and lower is not None and upper is not None
                        else "Xem bảng tiêu chí BE",
            "decision": decision,
        })

        # Calculate Power_TOST (CRITICAL: DO NOT USE Power_80_20)
        diag = b.get("diagnostics", {})
        anc = diag.get("ancillary", {})
        pow_val = anc.get("Power_TOST")

        if pow_val is None:
            diff = diag.get("difference", {})
            se, est, df = (diff.get(key) for key in ("se", "estimate", "df"))
            if se and est is not None and df:
                pow_val = _calculate_power_tost(se, est, df)
        status = "Chưa ước tính"
        if pow_val is not None:
            status = "Đạt lực kiểm định (≥ 80%)" if pow_val >= .80 else "Dưới ngưỡng 80% (tham khảo)"
        be_power_table.append({
            "param": ep_label,
            "power_tost": f"{pow_val:.2%}" if pow_val is not None else "—",
            "criteria": "≥ 80.00%",
            "status": status,
        })

        # ANOVA Table 10
        part_ss = diag.get("partial_ss", [])
        if part_ss:
            for row in part_ss:
                hyp = row.get("Hypothesis", "")
                hyp_vi = {
                    "Sequence": "Trình tự (Sequence)",
                    "Sequence*Subject": "Cá thể trong trình tự [Subject(Sequence)]",
                    "Treatment": "Thuốc nghiên cứu (Treatment)",
                    "Period": "Giai đoạn (Period)",
                    "Error": "Sai số ngẫu nhiên (Error / Residual)",
                }.get(hyp, hyp)
                df_val = row.get("DF", "")
                ss_val = row.get("SS")
                ms_val = row.get("MS")
                f_val = row.get("F_stat")
                p_val = row.get("P_value")

                anova_table.append({
                    "param": ep_label,
                    "source": hyp_vi,
                    "df": str(df_val),
                    "ss": f"{ss_val:.4f}" if ss_val is not None else "—",
                    "ms": f"{ms_val:.4f}" if ms_val is not None else "—",
                    "f_stat": f"{f_val:.4f}" if f_val is not None else "—",
                    "p_val": f"{p_val:.4f}" if p_val is not None else "—",
                })

    return dict(
        study=study,
        is_demo=bool(getattr(study, "is_demo", False)),
        design_description=design_description,
        run=run,
        has_run=has_run,
        today_str=today_str,
        current_year=current_year,
        substance=substance,
        dose=dose,
        dose_unit=dose_unit,
        dosage_form=dosage_form,
        test_product=test_product,
        ref_product=ref_product,
        sponsor=sponsor,
        cro=cro,
        pi=pi,
        study_id=study_id,
        study_title=study_title,
        clin_p1=clin_p1,
        clin_p2=clin_p2,
        analytical_dates=analytical_dates,
        clin_physician=clin_physician,
        clin_head=clin_head,
        bio_head=bio_head,
        stat_head=stat_head,
        qa_head=qa_head,
        test_batch=test_batch,
        test_mfg=test_mfg,
        test_exp=test_exp,
        test_size=test_size,
        test_reg=test_reg,
        ref_batch=ref_batch,
        ref_mfg=ref_mfg,
        ref_exp=ref_exp,
        ref_mfr=ref_mfr,
        n_enrolled=n_enrolled,
        n_analyzed=n_analyzed,
        withdraw_text=withdraw_text,
        pk_subject_table=pk_subject_table,
        pk_ln_table=pk_ln_table,
        pk_summary_s1=pk_summary_s1,
        pk_replicate_note=pk_replicate_note,
        auc_ratio_t=auc_ratio_t,
        auc_ratio_r=auc_ratio_r,
        tmax_wilcoxon_table=tmax_wilcoxon_table,
        wilcoxon_p=wilcoxon_p,
        wilcoxon_stat=wilcoxon_stat,
        be_summary_table=be_summary_table,
        be_power_table=be_power_table,
        anova_table=anova_table,
        cro_address=cro_address,
        governing_body=governing_body,
        lab_accreditation=lab_accreditation,
        location=location,
        p_details=p_details,
        study_decision=run.get("study_decision", "NOT EVALUABLE"),
    )


# ---------------------------------------------------------------------------
# DOCX FORMATTING HELPERS
# ---------------------------------------------------------------------------

def _set_cell_margins(cell, top=100, bottom=100, left=140, right=140):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m_name, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m_name}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_cell_shading(cell, color_hex="F2F4F7"):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color_hex)
    tcPr.append(shd)


def _set_table_borders(table, color="D3D3D3"):
    tblPr = table._tbl.tblPr
    tblBorders = OxmlElement("w:tblBorders")
    for border_name in ("top", "left", "bottom", "right", "insideH"):
        border = OxmlElement(f"w:{border_name}")
        border.set(qn("w:val"), "single")
        border.set(qn("w:sz"), "4")
        border.set(qn("w:space"), "0")
        border.set(qn("w:color"), color)
        tblBorders.append(border)
    v_border = OxmlElement("w:insideV")
    v_border.set(qn("w:val"), "single")
    v_border.set(qn("w:sz"), "4")
    v_border.set(qn("w:space"), "0")
    v_border.set(qn("w:color"), color)
    tblBorders.append(v_border)
    tblPr.append(tblBorders)


def _add_p(
    doc: Document,
    text: str,
    bold: bool = False,
    italic: bool = False,
    align=WD_ALIGN_PARAGRAPH.LEFT,
    font_size: Pt = Pt(10),
    space_after: Pt = Pt(3),
    space_before: Pt = Pt(0),
    color: RGBColor | None = None,
    style: str | None = None,
) -> None:
    p = doc.add_paragraph(style=style)
    p.alignment = align
    p.paragraph_format.space_before = space_before
    p.paragraph_format.space_after = space_after
    p.paragraph_format.line_spacing = 1.15
    if style == "Caption":
        p.paragraph_format.keep_with_next = True

    if REQ_USER_INPUT_PREFIX_VI in text or LEGACY_MISSING_VI in text:
        parts = text.split("[")
        if parts[0]:
            r = p.add_run(parts[0])
            r.font.size = font_size
            r.font.bold = bold
            r.font.italic = italic
            if color:
                r.font.color.rgb = color
        for part in parts[1:]:
            if "]" in part:
                b_text, rest = part.split("]", 1)
                r_tag = p.add_run(f"[{b_text}]")
                r_tag.font.size = font_size
                r_tag.font.bold = True
                r_tag.font.color.rgb = RGBColor(192, 0, 0)
                if rest:
                    r_rest = p.add_run(rest)
                    r_rest.font.size = font_size
                    r_rest.font.bold = bold
                    r_rest.font.italic = italic
                    if color:
                        r_rest.font.color.rgb = color
            else:
                r_tail = p.add_run(f"[{part}")
                r_tail.font.size = font_size
                r_tail.font.bold = bold
                r_tail.font.italic = italic
                if color:
                    r_tail.font.color.rgb = color
    else:
        r = p.add_run(text)
        r.font.size = font_size
        r.font.bold = bold
        r.font.italic = italic
        if color:
            r.font.color.rgb = color


def _add_cell_text(cell, text: str, bold: bool = False, italic: bool = False, align=WD_ALIGN_PARAGRAPH.LEFT, font_size: Pt = Pt(9)):
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.line_spacing = 1.05

    if REQ_USER_INPUT_PREFIX_VI in text or LEGACY_MISSING_VI in text:
        parts = text.split("[")
        if parts[0]:
            r = p.add_run(parts[0])
            r.font.size = font_size
            r.font.bold = bold
        for part in parts[1:]:
            if "]" in part:
                b_text, rest = part.split("]", 1)
                r_tag = p.add_run(f"[{b_text}]")
                r_tag.font.size = font_size
                r_tag.font.bold = True
                r_tag.font.color.rgb = RGBColor(192, 0, 0)
                if rest:
                    r_rest = p.add_run(rest)
                    r_rest.font.size = font_size
                    r_rest.font.bold = bold
            else:
                r_tail = p.add_run(f"[{part}")
                r_tail.font.size = font_size
                r_tail.font.bold = bold
    else:
        run = p.add_run(text)
        run.font.size = font_size
        run.font.bold = bold
        run.font.italic = italic


# ---------------------------------------------------------------------------
# WORD (.DOCX) GENERATOR
# ---------------------------------------------------------------------------

def docx_report_vknt(project: Project, run_index: int = -1, language: str = "vi") -> bytes:
    """Generate Word (.docx) Clinical Study Report matching MOH / VKNT TP.HCM format."""
    c = build_vknt_report_data(project, run_index)
    p_details = c.get("p_details", {})
    doc = Document()

    style_word(doc)
    for sec in doc.sections:
        # Header
        hdr = sec.header.paragraphs[0]
        hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hdr_run = hdr.add_run(f"BÁO CÁO KẾT QUẢ NGHIÊN CỨU TƯƠNG ĐƯƠNG SINH HỌC | Mã số: {c['study_id']}")
        hdr_run.font.size = Pt(8)
        hdr_run.font.italic = True
        hdr_run.font.color.rgb = RGBColor(128, 128, 128)

        # Footer
        ftr = sec.footer.paragraphs[0]
        ftr.alignment = WD_ALIGN_PARAGRAPH.LEFT
        ftr_run = ftr.add_run(f"{CONFIDENTIAL_LABEL} · {software_attribution(language)} · {DEVELOPER}")
        ftr_run.font.size = Pt(8)
        ftr_run.font.color.rgb = RGBColor(128, 128, 128)

    # 1. TRANG BÌA NGOÀI
    _add_p(doc, c["governing_body"].upper(), bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(13), space_after=Pt(1))
    _add_p(doc, c["cro"].upper(), bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(13), space_after=Pt(4))
    _add_p(doc, c["lab_accreditation"], bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(11), space_after=Pt(36))

    _add_p(doc, STATUS_VI, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(16), space_after=Pt(28), style="Title")
    if c["is_demo"]:
        _add_p(doc, "DỮ LIỆU GIẢ LẬP HỌC THỬ — CHỈ DÙNG ĐÀO TẠO, KHÔNG CÓ KẾT LUẬN NGHIÊN CỨU THỰC", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(10))

    _add_p(doc, "Đề tài:", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(12), space_after=Pt(6))
    _add_p(doc, c["study_title"].upper(), bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(13), space_after=Pt(40), color=RGBColor(16, 42, 77))

    _add_p(doc, f"Mã số đề tài: {c['study_id']}", bold=True, font_size=Pt(11), space_after=Pt(6))
    _add_p(doc, f"Đơn vị yêu cầu: {c['sponsor']}", font_size=Pt(11), space_after=Pt(6))
    _add_p(doc, f"Đơn vị nghiên cứu: {c['cro']}", font_size=Pt(11), space_after=Pt(6))
    _add_p(doc, f"Địa chỉ: {c['cro_address']}", font_size=Pt(10), space_after=Pt(40))

    _add_p(doc, f"{c['location']} — {c['current_year']}", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(11))
    doc.add_page_break()

    # 2. TRANG BÌA TRONG
    _add_p(doc, c["governing_body"].upper(), bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(13), space_after=Pt(1))
    _add_p(doc, c["cro"].upper(), bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(13), space_after=Pt(28))

    _add_p(doc, "BÁO CÁO KẾT QUẢ NGHIÊN CỨU", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(17), space_after=Pt(24), color=RGBColor(26, 54, 93))
    _add_p(doc, c["study_title"].upper(), bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(12), space_after=Pt(36))

    _add_p(doc, f"Mã số đề tài: {c['study_id']}", bold=True, font_size=Pt(11), space_after=Pt(6))
    _add_p(doc, f"Đơn vị yêu cầu: {c['sponsor']}", font_size=Pt(11), space_after=Pt(6))
    _add_p(doc, f"Đơn vị nghiên cứu: {c['cro']}", font_size=Pt(11), space_after=Pt(6))
    _add_p(doc, f"Địa chỉ: {c['cro_address']}", font_size=Pt(10), space_after=Pt(36))
    _add_p(doc, f"{c['location']} — {c['current_year']}", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(11))
    doc.add_page_break()

    # 3. THÔNG TIN NGHIÊN CỨU VÀ NHÂN SỰ CHỦ CHỐT
    _add_p(doc, "THÔNG TIN NGHIÊN CỨU VÀ NHÂN SỰ CHỦ CHỐT", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(13), space_after=Pt(12), color=RGBColor(26, 54, 93))

    tbl_info = doc.add_table(rows=11, cols=2)
    tbl_info.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl_info)
    info_rows = [
        ("Tên đề tài", c["study_title"]),
        ("Mã số đề tài", c["study_id"]),
        ("Thuốc thử nghiệm", f"{c['test_product']} ({c['substance']} {c['dose']}) — Lô: {c['test_batch']}"),
        ("Thuốc đối chứng", f"{c['ref_product']} ({c['substance']} {c['dose']}) — Lô: {c['ref_batch']}"),
        ("Đơn vị yêu cầu", c["sponsor"]),
        ("Đơn vị nghiên cứu", c["cro"]),
        ("Chủ nhiệm đề tài (PI)", c["pi"]),
        ("Bác sĩ phụ trách lâm sàng", c["clin_physician"]),
        ("Phụ trách phân tích mẫu sinh học", c["bio_head"]),
        ("Phụ trách quản lý dữ liệu, xử lý thống kê", c["stat_head"]),
        ("Phụ trách chất lượng (QA/QC)", c["qa_head"]),
    ]
    for idx, (label, val) in enumerate(info_rows):
        row = tbl_info.rows[idx]
        _set_cell_shading(row.cells[0], "F2F4F7")
        _set_cell_margins(row.cells[0], 80, 80, 100, 100)
        _set_cell_margins(row.cells[1], 80, 80, 100, 100)
        row.cells[0].width = Cm(5.0)
        row.cells[1].width = Cm(11.8)
        _add_cell_text(row.cells[0], label, bold=True, font_size=Pt(9.5))
        _add_cell_text(row.cells[1], val, font_size=Pt(9.5))

    _add_p(doc, "", space_after=Pt(10))
    _add_p(doc, f"Thời gian thử lâm sàng: Giai đoạn 1: {c['clin_p1']}; Giai đoạn 2: {c['clin_p2']}", italic=True, font_size=Pt(9.5))
    _add_p(doc, f"Thời gian phân tích mẫu sinh học: {c['analytical_dates']}", italic=True, font_size=Pt(9.5))
    doc.add_page_break()

    # 4. TRANG CHỮ KÝ
    _add_p(doc, "TRANG CHỮ KÝ", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(14), space_after=Pt(12), color=RGBColor(26, 54, 93))
    _add_p(
        doc,
        "[CHƯA ĐƯỢC XÁC MINH] Chưa có đủ thông tin để xác minh việc thực hiện theo đề cương, "
        "SOP và các yêu cầu GCP, GLP hoặc tiêu chuẩn được áp dụng.",
        space_after=Pt(10),
    )
    _add_p(doc, "Người có thẩm quyền xác nhận báo cáo sau khi đối chiếu dữ liệu và hồ sơ nguồn.", space_after=Pt(14))

    tbl_sign = doc.add_table(rows=7, cols=3)
    tbl_sign.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl_sign)
    sign_headers = ["Vị trí trách nhiệm", "Họ và tên", "Chữ ký và Ngày ký"]
    for j, h in enumerate(sign_headers):
        c_cell = tbl_sign.rows[0].cells[j]
        _set_cell_shading(c_cell, "EAECEE")
        _set_cell_margins(c_cell, 80, 80, 100, 100)
        _add_cell_text(c_cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(9.5))

    sign_roles = [
        ("Bác sĩ lâm sàng", c["clin_physician"]),
        ("Phụ trách lâm sàng", c["clin_head"]),
        ("Phụ trách phân tích mẫu sinh học", c["bio_head"]),
        ("Phụ trách thống kê & quản lý số liệu", c["stat_head"]),
        ("Phụ trách đảm bảo chất lượng (QA)", c["qa_head"]),
        ("Chủ nhiệm đề tài (PI)", c["pi"]),
    ]
    for idx, (role, name) in enumerate(sign_roles, 1):
        row = tbl_sign.rows[idx]
        _set_cell_margins(row.cells[0], 120, 120, 100, 100)
        _set_cell_margins(row.cells[1], 120, 120, 100, 100)
        _set_cell_margins(row.cells[2], 120, 120, 100, 100)
        row.cells[0].width = Cm(5.5)
        row.cells[1].width = Cm(6.5)
        row.cells[2].width = Cm(4.8)
        _add_cell_text(row.cells[0], role, bold=True, font_size=Pt(9))
        _add_cell_text(row.cells[1], name, font_size=Pt(9))
        _add_cell_text(row.cells[2], "[Ký và ghi rõ ngày]", italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))

    _add_p(doc, "", space_after=Pt(16))
    _add_p(doc, f"TP. Hồ Chí Minh, ngày ... tháng ... năm {c['current_year']}", italic=True, align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(10))
    _add_p(doc, "THỦ TRƯỞNG ĐƠN VỊ NGHIÊN CỨU / VIỆN TRƯỞNG", bold=True, align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(11), space_after=Pt(40))
    _add_p(doc, "(Ký tên, đóng dấu và ghi rõ họ tên)", italic=True, align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(9))
    doc.add_page_break()

    # 5. TÓM TẮT KẾT QUẢ NGHIÊN CỨU (SYNOPSIS)
    _add_p(doc, "TÓM TẮT KẾT QUẢ NGHIÊN CỨU", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(14), space_after=Pt(10), color=RGBColor(26, 54, 93), style="Heading 1")

    # Bảng tóm tắt thông tin thuốc
    tbl_syn = doc.add_table(rows=3, cols=2)
    tbl_syn.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl_syn)
    syn_rows = [
        (f"Đơn vị yêu cầu: {c['sponsor']}", f"Đơn vị nghiên cứu: {c['cro']}"),
        (f"Thuốc thử: {c['test_product']}", f"Tên hoạt chất, hàm lượng: {c['substance']} {c['dose']}"),
        (f"Thuốc đối chứng: {c['ref_product']}", f"Tên hoạt chất, hàm lượng: {c['substance']} {c['dose']}"),
    ]
    for i, (l_val, r_val) in enumerate(syn_rows):
        row = tbl_syn.rows[i]
        _set_cell_margins(row.cells[0], 60, 60, 80, 80)
        _set_cell_margins(row.cells[1], 60, 60, 80, 80)
        row.cells[0].width = Cm(8.4)
        row.cells[1].width = Cm(8.4)
        _add_cell_text(row.cells[0], l_val, font_size=Pt(9))
        _add_cell_text(row.cells[1], r_val, font_size=Pt(9))

    _add_p(doc, "Mục tiêu nghiên cứu:", bold=True, font_size=Pt(10), space_before=Pt(8), space_after=Pt(2))
    _add_p(doc, f"Đánh giá tương đương sinh học của {c['dosage_form']} {c['test_product']} do {c['sponsor']} sản xuất so với {c['ref_product']} do {c['ref_mfr']} sản xuất.", space_after=Pt(6))

    _add_p(doc, "Thuốc nghiên cứu:", bold=True, font_size=Pt(10), space_before=Pt(4), space_after=Pt(2))
    _add_p(doc, f"• Thuốc thử: {c['test_product']} ({c['substance']} {c['dose']}), số lô: {c['test_batch']}, NSX: {c['test_mfg']}, HD: {c['test_exp']}, cỡ lô: {c['test_size']}, SĐK: {c['test_reg']}.", space_after=Pt(2))
    _add_p(doc, f"• Thuốc đối chứng: {c['ref_product']} ({c['substance']} {c['dose']}), số lô: {c['ref_batch']}, NSX: {c['ref_mfg']}, HD: {c['ref_exp']} do {c['ref_mfr']} sản xuất.", space_after=Pt(6))

    _add_p(doc, "Phương pháp nghiên cứu:", bold=True, font_size=Pt(10), space_before=Pt(4), space_after=Pt(2))
    _add_p(doc, f"Thiết kế {c['design_description']}, đơn liều. Cỡ mẫu khai báo là {c['n_enrolled']} người.", space_after=Pt(6))

    _add_p(doc, "Kết quả:", bold=True, font_size=Pt(10), space_before=Pt(4), space_after=Pt(2))
    _add_p(doc, f"Số mã đối tượng có bản ghi NCA trong snapshot là {c['n_analyzed']}. "
                "Các bảng S1–S3 trình bày thông số dược động học và khoảng tin cậy khi có số liệu.", space_after=Pt(6))

    # Bảng S1
    _add_p(doc, "Bảng S1. Các thông số dược động học trung bình của thuốc thử và thuốc đối chứng", bold=True, font_size=Pt(9.5), space_before=Pt(4), space_after=Pt(2), style="Caption")
    if c["pk_summary_s1"]:
        tbl_s1 = doc.add_table(rows=len(c["pk_summary_s1"]) + 1, cols=7)
        tbl_s1.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl_s1)
        s1_hdrs = ["Thông số", "Thuốc", "TB cộng", "TB nhân", "SD", "CV (%)", "Khoảng (min – max)"]
        for j, h in enumerate(s1_hdrs):
            cell = tbl_s1.rows[0].cells[j]
            _set_cell_shading(cell, "EAECEE")
            _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
        for i, row_data in enumerate(c["pk_summary_s1"], 1):
            r = tbl_s1.rows[i]
            _add_cell_text(r.cells[0], row_data["param"], font_size=Pt(8))
            _add_cell_text(r.cells[1], row_data["treatment"], font_size=Pt(8))
            _add_cell_text(r.cells[2], row_data["mean"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
            _add_cell_text(r.cells[3], row_data["geomean"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
            _add_cell_text(r.cells[4], row_data["sd"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
            _add_cell_text(r.cells[5], row_data["cv"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
            _add_cell_text(r.cells[6], row_data["range"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8))
    else:
        _add_p(doc, "[YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Dữ liệu Bảng S1 sẽ tự động điền khi chạy phân tích NCA trong ứng dụng]", bold=True)

    # Bảng S2
    _add_p(doc, "", space_after=Pt(4))
    ratio_t, ratio_r = (f"{c[key]:.2f}%" if c[key] is not None else "—" for key in ("auc_ratio_t", "auc_ratio_r"))
    auc_note = f"Tỷ số trung bình AUC0-t / trung bình AUC0-inf. Thuốc thử {ratio_t}, thuốc đối chứng {ratio_r}."
    _add_p(doc, f"Bảng S2. {auc_note}", italic=True, font_size=Pt(9))

    # Bảng S3
    _add_p(doc, "Bảng S3. Kết quả xác định khoảng tin cậy 90%", bold=True, font_size=Pt(9.5), space_before=Pt(6), space_after=Pt(2), style="Caption")
    if c["be_summary_table"]:
        tbl_s3 = doc.add_table(rows=len(c["be_summary_table"]) + 1, cols=4)
        tbl_s3.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl_s3)
        s3_hdrs = ["Thông số", "Tỉ số GMR (%) (Thử/Chứng)", "Khoảng tin cậy 90%", "Tiêu chuẩn chấp nhận"]
        for j, h in enumerate(s3_hdrs):
            cell = tbl_s3.rows[0].cells[j]
            _set_cell_shading(cell, "EAECEE")
            _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
        for i, row_data in enumerate(c["be_summary_table"], 1):
            r = tbl_s3.rows[i]
            _add_cell_text(r.cells[0], row_data["param"], bold=True, font_size=Pt(8.5))
            _add_cell_text(r.cells[1], row_data["gmr"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8.5))
            _add_cell_text(r.cells[2], row_data["ci"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
            _add_cell_text(r.cells[3], row_data["criteria"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
    else:
        _add_p(doc, "[YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Dữ liệu Bảng S3 sẽ tự động điền khi chạy phân tích BE trong ứng dụng]", bold=True)

    _add_p(doc, "Kết luận tóm tắt:", bold=True, font_size=Pt(10), space_before=Pt(8), space_after=Pt(2))
    if not c["has_run"]:
        summary_concl = (
            f"Hai chế phẩm {c['dosage_form']} {c['test_product']} do {c['sponsor']} sản xuất và {c['ref_product']} "
            f"do {c['ref_mfr']} sản xuất: [YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Kết luận sẽ được trích xuất tự động theo kết quả phân tích số liệu thực tế]."
        )
    else:
        summary_concl = f"Quyết định cấp nghiên cứu trong snapshot phân tích: {c['study_decision']}."
    _add_p(doc, summary_concl, space_after=Pt(8))
    doc.add_page_break()

    # 6. MỤC LỤC & BẢNG CHỮ VIẾT TẮT
    _add_p(doc, "MỤC LỤC VÀ DANH MỤC VIẾT TẮT", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(14), space_after=Pt(10), color=RGBColor(26, 54, 93))

    _add_p(doc, "DANH MỤC CÁC BẢNG", bold=True, font_size=Pt(11), space_before=Pt(6), space_after=Pt(2), style="Heading 1")
    table_list = [
        "Bảng 1. Kế hoạch thực hiện",
        "Bảng 2. Kết quả tóm tắt thẩm định phương pháp phân tích",
        "Bảng 3. Tóm tắt kết quả kiểm tra dấu hiệu sinh tồn (TB ± SD)",
        "Bảng 4. Nồng độ hoạt chất của từng cá thể sau khi uống thuốc thử",
        "Bảng 5. Nồng độ hoạt chất của từng cá thể sau khi uống thuốc đối chứng",
        "Bảng 6. Các thông số dược động học của từng cá thể",
        "Bảng 7. Các thông số dược động học Cmax, AUC chuyển dạng ln của từng cá thể",
        "Bảng 8. Các thông số dược động học trung bình của thuốc thử và thuốc đối chứng",
        "Bảng 9. Tỉ số AUC0-t / AUC0-inf",
        "Bảng 10. Phân tích phương sai các thông số AUC0-t, AUC0-inf, Cmax (đã chuyển ln)",
        "Bảng 11. Kết quả xác định khoảng tin cậy 90%",
        "Bảng 12. Kết quả giá trị Power (Power_TOST)",
        "Bảng 13. So sánh giá trị Tmax theo phương pháp thống kê phi tham số",
    ]
    for t_item in table_list:
        _add_p(doc, f"• {t_item}", font_size=Pt(9.5), space_after=Pt(1))

    _add_p(doc, "DANH MỤC CÁC HÌNH", bold=True, font_size=Pt(11), space_before=Pt(6), space_after=Pt(2), style="Heading 1")
    _add_p(doc, "• Hình 1. Đồ thị biểu diễn nồng độ thuốc trung bình theo thời gian của thuốc thử và thuốc đối chứng", font_size=Pt(9.5), space_after=Pt(4))

    _add_p(doc, "BẢNG CHỮ VIẾT TẮT", bold=True, font_size=Pt(11), space_before=Pt(6), space_after=Pt(2), style="Heading 1")
    tbl_abbr = doc.add_table(rows=len(VKNT_REPORT_ABBREVIATIONS) + 1, cols=3)
    tbl_abbr.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl_abbr)
    abbr_hdrs = ["Chữ viết tắt", "Từ nguyên tiếng Anh", "Ý nghĩa tiếng Việt"]
    for j, h in enumerate(abbr_hdrs):
        cell = tbl_abbr.rows[0].cells[j]
        _set_cell_shading(cell, "EAECEE")
        _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
    for i, (a_short, a_en, a_vi) in enumerate(VKNT_REPORT_ABBREVIATIONS, 1):
        row = tbl_abbr.rows[i]
        _add_cell_text(row.cells[0], a_short, bold=True, font_size=Pt(8))
        _add_cell_text(row.cells[1], a_en, font_size=Pt(8))
        _add_cell_text(row.cells[2], a_vi, font_size=Pt(8))

    doc.add_page_break()

    # 7. NỘI DUNG CHÍNH (SECTIONS 1 TO 9)
    # Section 1
    _add_p(doc, "1. Đạo đức trong nghiên cứu y sinh học", bold=True, font_size=Pt(12), space_before=Pt(8), space_after=Pt(4), color=RGBColor(26, 54, 93), style="Heading 1")
    _add_p(doc, "1.1. Hội đồng Đạo đức trong nghiên cứu y sinh học", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        f"Hội đồng Đạo đức trong nghiên cứu y sinh học cấp cơ sở hoạt động theo các quy định của Bộ Y tế "
        f"(Thông tư 29/2018/TT-BYT, Quyết định số 111/QĐ-BYT). Nghiên cứu được Hội đồng Đạo đức phê duyệt đề cương "
        f"và chấp thuận cho phép tiến hành trên người tình nguyện trước khi thực hiện. Số văn bản chấp thuận: "
        f"{_field(p_details.get('irb_approval_no'), 'Số văn bản chấp thuận IRB', 'Ví dụ: 23/QĐ-HĐĐĐ ngày 09/06/2016')}. "
        f"Thông tin chi tiết về danh sách Hội đồng và biên bản họp được trình bày tại Phụ lục 10.1.3 và 10.1.4.",
        space_after=Pt(4),
    )
    _add_p(doc, "1.2. Tuân thủ đạo đức trong nghiên cứu", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        "Nghiên cứu này được tiến hành dựa trên tinh thần của Tuyên ngôn Helsinki, tuân thủ nghiêm ngặt Hướng dẫn "
        "Thực hành lâm sàng tốt (GCP) của Bộ Y tế và ICH E6(R2), đảm bảo quyền lợi, sự an toàn và bí mật thông tin của người tình nguyện.",
        space_after=Pt(4),
    )
    _add_p(doc, "1.3. Thông tin cho người tình nguyện và Giấy chấp thuận tham gia nghiên cứu", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        "Tất cả các đối tượng tham gia nghiên cứu đều được giải thích cặn kẽ về mục đích, quy trình, các nguy cơ và quyền lợi, "
        "và đã tự nguyện ký 'Phiếu cung cấp thông tin và Giấy chấp thuận tình nguyện tham gia nghiên cứu' (ICF) trước khi tiến hành bất kỳ thủ thuật nào.",
        space_after=Pt(6),
    )

    # Section 2
    _add_p(doc, "2. Quản lý nghiên cứu", bold=True, font_size=Pt(12), space_before=Pt(8), space_after=Pt(4), color=RGBColor(26, 54, 93), style="Heading 1")
    _add_p(
        doc,
        f"Nghiên cứu được tổ chức và điều hành bởi {c['cro']}, phối hợp với cơ sở lâm sàng đạt chuẩn GCP. "
        f"Chủ nhiệm đề tài: {c['pi']}. Bác sĩ lâm sàng phụ trách: {c['clin_physician']}. "
        f"Phụ trách phân tích mẫu sinh học: {c['bio_head']}. Phụ trách thống kê & xử lý số liệu: {c['stat_head']}. "
        f"Bộ phận Đảm bảo chất lượng (QA): {c['qa_head']} thực hiện giám sát độc lập toàn bộ các khâu lâm sàng, phân tích và quản lý dữ liệu.",
        space_after=Pt(6),
    )

    # Section 3
    _add_p(doc, "3. Tổng quan về hoạt chất nghiên cứu", bold=True, font_size=Pt(12), space_before=Pt(8), space_after=Pt(4), color=RGBColor(26, 54, 93), style="Heading 1")
    _add_p(doc, "3.1. Dược lý và cơ chế tác dụng", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        _field(p_details.get("pharmacology"), "Dược lý và cơ chế tác dụng", f"Cơ chế tác dụng dược lý của {c['substance']}"),
        space_after=Pt(4),
    )
    _add_p(doc, "3.2. Dược động học", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        _field(p_details.get("pharmacokinetics"), "Dược động học y văn", f"Thông số hấp thu, phân bố, chuyển hóa, thải trừ (Cmax, Tmax, t1/2) của {c['substance']}"),
        space_after=Pt(4),
    )
    _add_p(doc, "3.3. Liều lượng, cách dùng và tác dụng ngoại ý (ADR)", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        _field(p_details.get("dosage_and_adrs"), "Liều dùng và ADR", f"Liều dùng khuyến cáo, cách dùng và các phản ứng bất lợi thường gặp của {c['substance']}"),
        space_after=Pt(6),
    )

    # Section 4
    _add_p(doc, "4. Mục tiêu nghiên cứu", bold=True, font_size=Pt(12), space_before=Pt(8), space_after=Pt(4), color=RGBColor(26, 54, 93), style="Heading 1")
    _add_p(
        doc,
        f"Mục tiêu chính: Đánh giá tương đương sinh học in vivo giữa {c['dosage_form']} {c['test_product']} ({c['substance']} {c['dose']}) "
        f"do {c['sponsor']} sản xuất so với {c['ref_product']} do {c['ref_mfr']} sản xuất sau khi uống liều đơn trên người tình nguyện khỏe mạnh.\n"
        f"Mục tiêu phụ: Theo dõi và đánh giá tính an toàn, khả năng dung nạp của hai chế phẩm trên đối tượng nghiên cứu.",
        space_after=Pt(6),
    )

    # Section 5
    _add_p(doc, "5. Kế hoạch thực hiện và phương pháp nghiên cứu", bold=True, font_size=Pt(12), space_before=Pt(8), space_after=Pt(4), color=RGBColor(26, 54, 93), style="Heading 1")
    _add_p(doc, "5.1. Thiết kế nghiên cứu", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        f"Nghiên cứu được thiết kế {c['design_description']}, đơn liều, nhịn đói, mở, có đối chứng. "
        f"Thời gian rửa giải áp dụng theo thiết kế và đề cương nghiên cứu đã khai báo.",
        space_after=Pt(4),
    )

    # Bảng 1
    _add_p(doc, "Bảng 1. Kế hoạch thực hiện nghiên cứu", bold=True, font_size=Pt(9.5), space_before=Pt(4), space_after=Pt(2), style="Caption")
    tbl_b1 = doc.add_table(rows=len(VKNT_REPORT_SCHEDULE) + 1, cols=6)
    tbl_b1.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl_b1)
    b1_hdrs = ["Nội dung hoạt động", "Tuyển chọn", "GĐ 1", "Washout", "GĐ 2", "Kết thúc"]
    for j, h in enumerate(b1_hdrs):
        cell = tbl_b1.rows[0].cells[j]
        _set_cell_shading(cell, "EAECEE")
        _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
    for i, (act, sc, p1, wo, p2, ed) in enumerate(VKNT_REPORT_SCHEDULE, 1):
        row = tbl_b1.rows[i]
        _add_cell_text(row.cells[0], act, font_size=Pt(8))
        _add_cell_text(row.cells[1], sc, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8))
        _add_cell_text(row.cells[2], p1, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8))
        _add_cell_text(row.cells[3], wo, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8))
        _add_cell_text(row.cells[4], p2, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8))
        _add_cell_text(row.cells[5], ed, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8))

    _add_p(doc, "5.2. Tuyển chọn và tiêu chuẩn người tình nguyện", bold=True, font_size=Pt(10.5), space_before=Pt(6), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        "Tuyển chọn người tình nguyện khỏe mạnh trong độ tuổi 18 – 50, BMI từ 18 – 27 kg/m², không có tiền sử bệnh tim mạch, gan, thận, tiêu hóa; "
        "xét nghiệm âm tính với HIV, HBsAg, HCV; kết quả cận lâm sàng bình thường; phụ nữ không mang thai (test thai nhanh âm tính).",
        space_after=Pt(4),
    )
    _add_p(doc, "5.3. Rút khỏi nghiên cứu", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(doc, c["withdraw_text"], space_after=Pt(4))

    _add_p(doc, "5.4. Uống thuốc nghiên cứu", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        f"Người tình nguyện uống 1 liều đơn thuốc thử ({c['test_product']}) hoặc thuốc đối chứng ({c['ref_product']}) kèm 240 mL nước đun sôi để nguội "
        f"sau khi nhịn ăn qua đêm ít nhất 10 giờ. Việc uống thuốc được giám sát trực tiếp và kiểm tra khoang miệng.",
        space_after=Pt(4),
    )

    _add_p(doc, "5.5. Lấy mẫu máu và phương pháp phân tích mẫu sinh học", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        "[CẦN BỔ SUNG DỮ LIỆU] Cần đối chiếu quy trình lấy mẫu, điều kiện bảo quản và báo cáo "
        "thẩm định phương pháp định lượng dùng cho nghiên cứu.",
        space_after=Pt(4),
    )

    # Bảng 2
    _add_p(doc, "Bảng 2. Kết quả tóm tắt thẩm định phương pháp phân tích", bold=True, font_size=Pt(9.5), space_before=Pt(4), space_after=Pt(2), style="Caption")
    tbl_b2 = doc.add_table(rows=len(VKNT_REPORT_BIOANALYTICAL_SUMMARY) + 1, cols=2)
    tbl_b2.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl_b2)
    tbl_b2.rows[0].cells[0].width = Cm(5.5)
    tbl_b2.rows[0].cells[1].width = Cm(11.3)
    _set_cell_shading(tbl_b2.rows[0].cells[0], "EAECEE")
    _set_cell_shading(tbl_b2.rows[0].cells[1], "EAECEE")
    _add_cell_text(tbl_b2.rows[0].cells[0], "Thông số thẩm định", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
    _add_cell_text(tbl_b2.rows[0].cells[1], "Kết quả từ hồ sơ thẩm định", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
    for i, (param, _) in enumerate(VKNT_REPORT_BIOANALYTICAL_SUMMARY, 1):
        row = tbl_b2.rows[i]
        _add_cell_text(row.cells[0], param, bold=True, font_size=Pt(8))
        _add_cell_text(row.cells[1], "—", font_size=Pt(8))

    _add_p(doc, "5.6. Ghi chép và nhập số liệu", bold=True, font_size=Pt(10.5), space_before=Pt(6), space_after=Pt(2), style="Heading 2")
    _add_p(doc, "Toàn bộ dữ liệu nghiên cứu được ghi chép kịp thời vào Hồ sơ nghiên cứu (CRF), kiểm tra chéo độc lập và nhập liệu với quy trình audit trail đầy đủ.", space_after=Pt(4))

    _add_p(doc, "5.7. Phân tích dược động học và phương pháp thống kê", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        "• Phân tích dược động học phi ngăn (NCA): Xác định Cmax, Tmax, AUC0-t, AUC0-inf, t1/2, Kel bằng phần mềm chuẩn thức.\n"
        "• Phân tích phương sai ANOVA: Áp dụng trên số liệu Cmax, AUC0-t, AUC0-inf đã chuyển dạng logarit tự nhiên (ln), "
        "xem xét các nguồn biến thiên: Trình tự, Cá thể trong trình tự, Giai đoạn, Thuốc.\n"
        "• Đánh giá khoảng tin cậy 90%: Hai chế phẩm được kết luận tương đương sinh học khi khoảng tin cậy 90% của tỷ số trung bình nhân "
        "(GMR = Thử/Chứng) của Cmax, AUC0-t, AUC0-inf nằm hoàn toàn trong khoảng 80.00% – 125.00%.\n"
        "• Kiểm định phi tham số cho Tmax: Sử dụng kiểm định Wilcoxon signed-rank hai phía ở mức ý nghĩa alpha = 0.05.\n"
        "• Lực kiểm định thống kê (Power_TOST): Tính toán bằng phương pháp Two One-Sided Tests (Power_TOST) dựa trên phân phối t không trung tâm "
        "(non-central t distribution) theo đúng chuẩn mực khoa học hiện hành (Schuirmann 1987, Diletti et al. 1991). "
        "Báo cáo không sử dụng chỉ số Power_80_20.",
        space_after=Pt(6),
    )

    # Section 6
    _add_p(doc, "6. Người tình nguyện", bold=True, font_size=Pt(12), space_before=Pt(8), space_after=Pt(4), color=RGBColor(26, 54, 93), style="Heading 1")
    _add_p(
        doc,
        f"Số người đã tuyển theo khai báo: {c['n_enrolled']}. "
        f"Số mã đối tượng có bản ghi NCA: {c['n_analyzed']}. "
        f"Độ tuổi trung bình: {_field(p_details.get('mean_age'), 'Độ tuổi trung bình', 'Ví dụ: 23.5 ± 3.2')}; "
        f"BMI trung bình: {_field(p_details.get('mean_bmi'), 'BMI trung bình', 'Ví dụ: 21.2 ± 1.8 kg/m²')}. "
        "[CẦN BỔ SUNG DỮ LIỆU] Cần đối chiếu danh sách sai lệch đề cương.",
        space_after=Pt(6),
    )

    # Section 7
    _add_p(doc, "7. Đánh giá mức độ an toàn", bold=True, font_size=Pt(12), space_before=Pt(8), space_after=Pt(4), color=RGBColor(26, 54, 93), style="Heading 1")
    _add_p(
        doc,
        "[CẦN BỔ SUNG DỮ LIỆU] Cần bổ sung bảng ADR/SAE, kết quả xét nghiệm và dấu hiệu sinh tồn "
        "từ hồ sơ an toàn của nghiên cứu.",
        space_after=Pt(4),
    )

    # Bảng 3
    _add_p(doc, "Bảng 3. Tóm tắt kết quả kiểm tra dấu hiệu sinh tồn (TB ± SD)", bold=True, font_size=Pt(9.5), space_before=Pt(4), space_after=Pt(2), style="Caption")
    tbl_b3 = doc.add_table(rows=len(VKNT_REPORT_VITAL_SIGNS_DEFAULT) + 1, cols=4)
    tbl_b3.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl_b3)
    b3_hdrs = ["Thông số", "Ban đầu", "Kết thúc", "Thay đổi so với ban đầu"]
    for j, h in enumerate(b3_hdrs):
        cell = tbl_b3.rows[0].cells[j]
        _set_cell_shading(cell, "EAECEE")
        _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
    for i, param in enumerate(VKNT_REPORT_VITAL_SIGNS_DEFAULT, 1):
        row = tbl_b3.rows[i]
        _add_cell_text(row.cells[0], param, bold=True, font_size=Pt(8))
        for cell in row.cells[1:]:
            _add_cell_text(cell, "—", align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8))

    # Section 8
    _add_p(doc, "8. Đánh giá các thông số dược động học và tương đương sinh học", bold=True, font_size=Pt(12), space_before=Pt(8), space_after=Pt(4), color=RGBColor(26, 54, 93), style="Heading 1")
    _add_p(doc, "8.1. Kết quả định lượng thuốc trong huyết tương", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    _add_p(
        doc,
        f"Nồng độ {c['substance']} trong huyết tương người tình nguyện sau khi uống thuốc thử nghiệm và thuốc đối chứng "
        f"được trình bày chi tiết tại Bảng 4 (Thuốc Thử) và Bảng 5 (Thuốc Đối chứng) thuộc Phụ lục 10.2 và 10.6.",
        space_after=Pt(4),
    )

    _add_p(doc, "8.2. Đồ thị biểu diễn nồng độ thuốc trung bình theo thời gian", bold=True, font_size=Pt(10.5), space_before=Pt(4), space_after=Pt(2), style="Heading 2")
    if c["has_run"]:
        _, mean = concentration_views(c["run"].get("validated_data", []))
        if not mean.empty:
            figure = publication_figure(mean_figure(mean))
            word_figure(doc, figure.png, "Hình 1. Trung bình số học ± SD theo thời gian danh định.")
        else:
            _add_p(doc, "[CẦN BỔ SUNG DỮ LIỆU] Cần dữ liệu nồng độ theo thời gian để lập đồ thị.")
    else:
        _add_p(doc, "[CẦN BỔ SUNG DỮ LIỆU] Cần dữ liệu nồng độ theo thời gian để lập đồ thị.")

    _add_p(doc, "8.3. Thống kê thông số dược động học", bold=True, font_size=Pt(10.5), space_before=Pt(6), space_after=Pt(2), style="Heading 2")

    # Bảng 6
    _add_p(doc, "Bảng 6. Các thông số dược động học của từng cá thể", bold=True, font_size=Pt(9.5), space_before=Pt(4), space_after=Pt(2), style="Caption")
    if c["pk_replicate_note"]:
        _add_p(doc, c["pk_replicate_note"], italic=True, font_size=Pt(8.5))
    if c["pk_subject_table"]:
        tbl_b6 = doc.add_table(rows=len(c["pk_subject_table"]) + 1, cols=12)
        tbl_b6.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl_b6)
        b6_hdrs = ["STT", "NTN", "Cmax (T)", "Cmax (R)", "Tmax (T)", "Tmax (R)", "AUC0-t (T)", "AUC0-t (R)", "AUC0-inf (T)", "AUC0-inf (R)", "t1/2 (T)", "t1/2 (R)"]
        for j, h in enumerate(b6_hdrs):
            cell = tbl_b6.rows[0].cells[j]
            _set_cell_shading(cell, "EAECEE")
            _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(7.5))
        for i, row_data in enumerate(c["pk_subject_table"], 1):
            r = tbl_b6.rows[i]
            _add_cell_text(r.cells[0], row_data["stt"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(7))
            _add_cell_text(r.cells[1], row_data["subject_id"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(7))
            _add_cell_text(r.cells[2], row_data["t_cmax"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[3], row_data["r_cmax"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[4], row_data["t_tmax"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[5], row_data["r_tmax"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[6], row_data["t_auct"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[7], row_data["r_auct"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[8], row_data["t_aucinf"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[9], row_data["r_aucinf"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[10], row_data["t_thalf"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[11], row_data["r_thalf"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
    else:
        _add_p(doc, "[YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Dữ liệu Bảng 6 sẽ tự động điền khi chạy phân tích NCA trong ứng dụng]", bold=True)

    # Bảng 7
    _add_p(doc, "Bảng 7. Các thông số dược động học Cmax, AUC chuyển dạng ln của từng cá thể", bold=True, font_size=Pt(9.5), space_before=Pt(6), space_after=Pt(2), style="Caption")
    if c["pk_ln_table"]:
        tbl_b7 = doc.add_table(rows=len(c["pk_ln_table"]) + 1, cols=11)
        tbl_b7.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl_b7)
        b7_hdrs = ["STT", "NTN", "Ln Cmax(T)", "Ln Cmax(R)", "ΔLn Cmax", "Ln AUCt(T)", "Ln AUCt(R)", "ΔLn AUCt", "Ln AUCinf(T)", "Ln AUCinf(R)", "ΔLn AUCinf"]
        for j, h in enumerate(b7_hdrs):
            cell = tbl_b7.rows[0].cells[j]
            _set_cell_shading(cell, "EAECEE")
            _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(7.5))
        for i, row_data in enumerate(c["pk_ln_table"], 1):
            r = tbl_b7.rows[i]
            _add_cell_text(r.cells[0], row_data["stt"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(7))
            _add_cell_text(r.cells[1], row_data["subject_id"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(7))
            _add_cell_text(r.cells[2], row_data["ln_t_cmax"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[3], row_data["ln_r_cmax"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[4], row_data["ln_diff_cmax"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[5], row_data["ln_t_auct"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[6], row_data["ln_r_auct"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[7], row_data["ln_diff_auct"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[8], row_data["ln_t_aucinf"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[9], row_data["ln_r_aucinf"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
            _add_cell_text(r.cells[10], row_data["ln_diff_aucinf"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7))
    else:
        _add_p(doc, "[YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Dữ liệu Bảng 7 sẽ tự động điền khi chạy phân tích NCA trong ứng dụng]", bold=True)

    _add_p(doc, "Bảng 8. Các thông số dược động học trung bình của thuốc thử và thuốc đối chứng", bold=True, font_size=Pt(9.5), space_before=Pt(4), space_after=Pt(2), style="Caption")
    if c["pk_summary_s1"]:
        tbl_b8 = doc.add_table(rows=len(c["pk_summary_s1"]) + 1, cols=7)
        tbl_b8.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl_b8)
        for j, h in enumerate(["Thông số", "Thuốc", "TB cộng", "TB nhân", "SD", "CV (%)", "Khoảng (min – max)"]):
            cell = tbl_b8.rows[0].cells[j]
            _set_cell_shading(cell, "EAECEE")
            _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
        for i, row_data in enumerate(c["pk_summary_s1"], 1):
            r = tbl_b8.rows[i]
            _add_cell_text(r.cells[0], row_data["param"], font_size=Pt(8))
            _add_cell_text(r.cells[1], row_data["treatment"], font_size=Pt(8))
            _add_cell_text(r.cells[2], row_data["mean"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
            _add_cell_text(r.cells[3], row_data["geomean"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
            _add_cell_text(r.cells[4], row_data["sd"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
            _add_cell_text(r.cells[5], row_data["cv"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
            _add_cell_text(r.cells[6], row_data["range"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8))
    else:
        _add_p(doc, "[YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Dữ liệu Bảng 8 sẽ tự động điền khi chạy phân tích NCA trong ứng dụng]", bold=True)

    _add_p(doc, "", space_after=Pt(4))
    _add_p(doc, f"Bảng 9. {auc_note}", italic=True, font_size=Pt(9))

    _add_p(doc, "8.4. Đánh giá thống kê tương đương sinh học", bold=True, font_size=Pt(10.5), space_before=Pt(6), space_after=Pt(2), style="Heading 2")

    # Bảng 10 (ANOVA)
    _add_p(doc, "Bảng 10. Phân tích phương sai các thông số AUC0-t, AUC0-inf, Cmax (đã chuyển dạng ln)", bold=True, font_size=Pt(9.5), space_before=Pt(4), space_after=Pt(2), style="Caption")
    if c["anova_table"]:
        tbl_b10 = doc.add_table(rows=len(c["anova_table"]) + 1, cols=7)
        tbl_b10.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl_b10)
        b10_hdrs = ["Thông số", "Nguồn biến thiên", "Bậc tự do", "Tổng bình phương (SS)", "Bình phương TB (MS)", "F", "p"]
        for j, h in enumerate(b10_hdrs):
            cell = tbl_b10.rows[0].cells[j]
            _set_cell_shading(cell, "EAECEE")
            _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
        for i, row_data in enumerate(c["anova_table"], 1):
            r = tbl_b10.rows[i]
            _add_cell_text(r.cells[0], row_data["param"], bold=True, font_size=Pt(8))
            _add_cell_text(r.cells[1], row_data["source"], font_size=Pt(8))
            _add_cell_text(r.cells[2], row_data["df"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8))
            _add_cell_text(r.cells[3], row_data["ss"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
            _add_cell_text(r.cells[4], row_data["ms"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
            _add_cell_text(r.cells[5], row_data["f_stat"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
            _add_cell_text(r.cells[6], row_data["p_val"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8))
    else:
        _add_p(doc, "[YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Dữ liệu Bảng 10 sẽ tự động điền khi chạy phân tích BE ANOVA trong ứng dụng]", bold=True)

    # Bảng 11 (90% CI)
    _add_p(doc, "Bảng 11. Kết quả xác định khoảng tin cậy 90%", bold=True, font_size=Pt(9.5), space_before=Pt(6), space_after=Pt(2), style="Caption")
    if c["be_summary_table"]:
        tbl_b11 = doc.add_table(rows=len(c["be_summary_table"]) + 1, cols=5)
        tbl_b11.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl_b11)
        b11_hdrs = ["Thông số", "Tỉ số GMR (%) (Thử/Chứng)", "Khoảng tin cậy 90%", "Tiêu chuẩn chấp nhận", "Kết luận"]
        for j, h in enumerate(b11_hdrs):
            cell = tbl_b11.rows[0].cells[j]
            _set_cell_shading(cell, "EAECEE")
            _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
        for i, row_data in enumerate(c["be_summary_table"], 1):
            r = tbl_b11.rows[i]
            _add_cell_text(r.cells[0], row_data["param"], bold=True, font_size=Pt(8.5))
            _add_cell_text(r.cells[1], row_data["gmr"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8.5))
            _add_cell_text(r.cells[2], row_data["ci"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
            _add_cell_text(r.cells[3], row_data["criteria"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
            _add_cell_text(r.cells[4], row_data["decision"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
    else:
        _add_p(doc, "[YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Dữ liệu Bảng 11 sẽ tự động điền khi chạy phân tích BE trong ứng dụng]", bold=True)

    # Bảng 12 (Power_TOST)
    _add_p(doc, "Bảng 12. Kết quả giá trị Power (Power_TOST)", bold=True, font_size=Pt(9.5), space_before=Pt(6), space_after=Pt(2), style="Caption")
    if c["be_power_table"]:
        tbl_b12 = doc.add_table(rows=len(c["be_power_table"]) + 1, cols=4)
        tbl_b12.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl_b12)
        b12_hdrs = ["Thông số", "Power_TOST (%)", "Tiêu chuẩn quy định", "Đánh giá"]
        for j, h in enumerate(b12_hdrs):
            cell = tbl_b12.rows[0].cells[j]
            _set_cell_shading(cell, "EAECEE")
            _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
        for i, row_data in enumerate(c["be_power_table"], 1):
            r = tbl_b12.rows[i]
            _add_cell_text(r.cells[0], row_data["param"], bold=True, font_size=Pt(8.5))
            _add_cell_text(r.cells[1], row_data["power_tost"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(8.5))
            _add_cell_text(r.cells[2], row_data["criteria"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
            _add_cell_text(r.cells[3], row_data["status"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8.5))
    else:
        _add_p(doc, "[YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Dữ liệu Bảng 12 sẽ tự động điền khi tính toán Power_TOST trong ứng dụng]", bold=True)

    _add_p(
        doc,
        "Ghi chú: Lực kiểm định được tính bằng phương pháp Two One-Sided Tests (Power_TOST) sử dụng phân phối t không trung tâm "
        "(non-central t distribution). Báo cáo tuyệt đối không sử dụng chỉ số Power_80_20 theo đúng khuyến cáo khoa học của US-FDA, EMA, ICH M13A và yêu cầu quy chuẩn.",
        italic=True,
        font_size=Pt(8.5),
        space_after=Pt(6),
    )

    # Bảng 13 (Tmax Wilcoxon)
    _add_p(doc, "Bảng 13. So sánh giá trị Tmax theo phương pháp thống kê phi tham số (Wilcoxon Signed Rank Test)", bold=True, font_size=Pt(9.5), space_before=Pt(6), space_after=Pt(2), style="Caption")
    if c["tmax_wilcoxon_table"] and c["wilcoxon_p"] is not None and c["wilcoxon_stat"] is not None:
        tbl_b13 = doc.add_table(rows=len(c["tmax_wilcoxon_table"]) + 1, cols=7)
        tbl_b13.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl_b13)
        b13_hdrs = ["NTN", f"Tmax {c['test_product']}", f"Tmax {c['ref_product']}", "Chênh lệch", "Xếp hạng", "Hạng (+)", "Hạng (-)"]
        for j, h in enumerate(b13_hdrs):
            cell = tbl_b13.rows[0].cells[j]
            _set_cell_shading(cell, "EAECEE")
            _add_cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(8))
        for i, row_data in enumerate(c["tmax_wilcoxon_table"], 1):
            r = tbl_b13.rows[i]
            _add_cell_text(r.cells[0], row_data["subject_id"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(7.5))
            _add_cell_text(r.cells[1], row_data["t_val"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7.5))
            _add_cell_text(r.cells[2], row_data["r_val"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7.5))
            _add_cell_text(r.cells[3], row_data["diff"], align=WD_ALIGN_PARAGRAPH.RIGHT, font_size=Pt(7.5))
            _add_cell_text(r.cells[4], row_data["rank"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(7.5))
            _add_cell_text(r.cells[5], row_data["pos_rank"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(7.5))
            _add_cell_text(r.cells[6], row_data["neg_rank"], align=WD_ALIGN_PARAGRAPH.CENTER, font_size=Pt(7.5))

        tmax_interpretation = (
            "Chưa ghi nhận khác biệt có ý nghĩa thống kê ở mức 0,05."
            if c["wilcoxon_p"] > 0.05
            else "Có khác biệt có ý nghĩa thống kê ở mức 0,05."
        )
        if c["pk_replicate_note"]:
            tmax_interpretation += " Phép so sánh trung bình Tmax theo NTN mang tính thăm dò."
        _add_p(doc, f"Kết quả kiểm định Wilcoxon: W = {c['wilcoxon_stat']:.1f}, p-value = {c['wilcoxon_p']:.4f}. {tmax_interpretation}", italic=True, font_size=Pt(9), space_before=Pt(2), space_after=Pt(6))
    else:
        _add_p(doc, "[YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Dữ liệu Bảng 13 sẽ tự động điền khi chạy so sánh Tmax Wilcoxon trong ứng dụng]", bold=True)

    _add_p(doc, "8.5. Bàn luận", bold=True, font_size=Pt(10.5), space_before=Pt(6), space_after=Pt(2), style="Heading 2")
    if c["is_demo"]:
        _add_p(doc, "Các thông số PK, khoảng tin cậy và quyết định trong báo cáo được tính từ dữ liệu giả lập. Chỉ sử dụng để thực hành đọc kết quả, kiểm tra giả định và giới hạn của phương pháp.", space_after=Pt(6))
    else:
        _add_p(doc, "[YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Bàn luận kết quả PK/BE đối chiếu tài liệu khoa học, sai lệch đề cương và dữ liệu an toàn thực tế]", space_after=Pt(6))

    # Section 9
    _add_p(doc, "9. Kết luận", bold=True, font_size=Pt(12), space_before=Pt(8), space_after=Pt(4), color=RGBColor(26, 54, 93), style="Heading 1")
    if c["is_demo"]:
        _add_p(doc, "KẾT LUẬN BÀI THỰC HÀNH: Kết quả phân tích trong các bảng là kết quả mô phỏng dùng để học các bước QC, NCA và BE. Không được dùng làm bằng chứng về tương đương sinh học hoặc an toàn của một sản phẩm thực tế.", space_after=Pt(12))
    elif not c["has_run"]:
        _add_p(
            doc,
            f"Thử nghiệm đánh giá tương đương sinh học in vivo của {c['dosage_form']} {c['test_product']} ({c['substance']} {c['dose']}) do {c['sponsor']} sản xuất:\n"
            f"[YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Kết luận chi tiết sẽ được tự động trích xuất theo số liệu phân tích BE thực tế].\n\n"
            f"KẾT LUẬN CHUNG: [YÊU CẦU NGƯỜI DÙNG BỔ SUNG: Đánh giá tương đương sinh học in vivo theo quy định hiện hành của Bộ Y tế Việt Nam và hướng dẫn của ASEAN].",
            space_after=Pt(12),
        )
    else:
        concl_bullets = [
            f"Thử nghiệm đánh giá tương đương sinh học in vivo của {c['dosage_form']} {c['test_product']} ({c['substance']} {c['dose']}) do {c['sponsor']} sản xuất cho thấy:"
        ]
        if c["be_summary_table"]:
            for idx, row in enumerate(c["be_summary_table"], 1):
                concl_bullets.append(
                    f"{idx}. Khoảng tin cậy 90% của tỷ số trung bình nhân (GMR) đối với {row['param']} là {row['ci']}, "
                    f"tiêu chuẩn chấp nhận {row['criteria']} ({row['decision'].lower()})."
                )
        else:
            concl_bullets.append("[CẦN BỔ SUNG DỮ LIỆU] Chưa có kết quả BE theo chỉ số PK.")
        concl_bullets.append(f"Quyết định cấp nghiên cứu trong snapshot phân tích: {c['study_decision']}.")
        for item in concl_bullets:
            _add_p(doc, item, space_after=Pt(6))

    # Section 10: Appendices
    _add_p(doc, "10. Danh mục các phụ lục", bold=True, font_size=Pt(12), space_before=Pt(8), space_after=Pt(4), color=RGBColor(26, 54, 93), style="Heading 1")
    for app_no, app_title, sub_items in VKNT_REPORT_APPENDICES:
        _add_p(doc, f"{app_no}. {app_title}", bold=True, font_size=Pt(10), space_before=Pt(3), space_after=Pt(1))
        for s_no, s_title in sub_items:
            _add_p(doc, f"    {s_no}. {s_title}", font_size=Pt(9), space_after=Pt(1))

    for table in doc.tables:
        format_word_table(table, header=table._tbl not in (tbl_info._tbl, tbl_sign._tbl, tbl_syn._tbl))
    if c["has_run"]:
        doc.add_heading("11. Bảng và hình phân tích chi tiết", 1)
        doc.add_paragraph(f"Nguồn: snapshot phân tích {c['run']['snapshot_hash']}.")
        word_exhibits(doc, *analysis_exhibits(c["run"]))

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# REPORTLAB PDF GENERATOR
# ---------------------------------------------------------------------------

def pdf_report_vknt(project: Project, run_index: int = -1, language: str = "vi") -> bytes:
    """Render the complete standard report in PDF with a hierarchical outline."""
    return standard_template_pdf(
        docx_report_vknt(project, run_index=run_index, language=language),
        STATUS_VI,
        footer=software_attribution(language),
    )


def blank_report_vknt(language: str = "vi") -> bytes:
    """Return a blank study report template matching MOH / VKNT TP.HCM format."""
    from be_app.domain import Study
    empty_proj = Project(study=Study(
        study_id="BLANK-REPORT-STANDARD",
        title="BÁO CÁO KẾT QUẢ NGHIÊN CỨU TƯƠNG ĐƯƠNG SINH HỌC",
        active_ingredient="",
        dose=100.0,
        dose_unit="mg",
    ))
    return docx_report_vknt(empty_proj, language=language)
