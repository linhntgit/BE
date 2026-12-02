# BE Analysis Workbench — Phân tích dược động học và tương đương sinh học

**BE Analysis Workbench** (phiên bản `0.3.2`) là ứng dụng phân tích dược động học (PK/NCA) và đánh giá tương đương sinh học (BE) viết bằng Python và Streamlit, vận hành **độc lập và ngoại tuyến (offline)** sau khi cài đặt môi trường. Phần mềm được thiết kế theo hướng tách biệt engine tính toán khoa học (`be_app/`) khỏi giao diện, hỗ trợ quy trình từ nhập liệu nồng độ/thông số PK, kiểm soát chất lượng (QC), khóa dữ liệu (Data Freeze), tính toán thống kê theo khung hướng dẫn EMA/ICH M13A và FDA, đến xuất báo cáo Excel, Word (`.docx`) và PDF (`.pdf`).

> [!IMPORTANT]
> **Phạm vi sử dụng và giới hạn pháp quy:** Phần mềm phục vụ nghiên cứu nội bộ, phân tích kỹ thuật, đối chiếu phương pháp và giảng dạy. Các kết quả và báo cáo xuất ra mang trạng thái **DỰ THẢO (`DRAFT / REVIEW`)**, chưa thay thế quy trình thẩm định phần mềm (CSV/IQ/OQ/PQ), chưa đạt chứng nhận GxP hoặc 21 CFR Part 11, và không thay thế quyết định chuyên môn của chuyên gia PK/thống kê/QA hoặc cơ quan quản lý.

---

## Mục lục

1. [Tổng quan ba luồng phân tích](#1-tổng-quan-ba-luồng-phân-tích)
2. [Phạm vi phương pháp và bộ quy tắc hỗ trợ](#2-phạm-vi-phương-pháp-và-bộ-quy-tắc-hỗ-trợ)
3. [Cài đặt và khởi chạy](#3-cài-đặt-và-khởi-chạy)
4. [Quy trình BE đầy đủ (6 chặng / 10 màn hình)](#4-quy-trình-be-đầy-đủ-6-chặng--10-màn-hình)
5. [Phân hệ học thử và dữ liệu tổng hợp](#5-phân-hệ-học-thử-và-dữ-liệu-tổng-hợp)
6. [Quản trị dữ liệu, lưu trữ và phục hồi](#6-quản-trị-dữ-liệu-lưu-trữ-và-phục-hồi)
7. [Xuất báo cáo và đề cương nghiên cứu](#7-xuất-báo-cáo-và-đề-cương-nghiên-cứu)
8. [Cấu trúc thư mục mã nguồn](#8-cấu-trục-thư-mục-mã-nguồn)
9. [Kiểm thử và đảm bảo chất lượng mã nguồn](#9-kiểm-thử-và-đảm-bảo-chất-lượng-mã-nguồn)
10. [Giới hạn hiện tại và tài liệu kỹ thuật](#10-giới-hạn-hiện-tại-và-tài-liệu-kỹ-thuật)
11. [Tác giả và ghi nhận phát triển](#11-tác-giả-và-ghi-nhận-phát-triển)

---

## 1. Tổng quan ba luồng phân tích

Trên thanh điều hướng bên trái, người dùng chọn một trong ba luồng làm việc độc lập tùy theo mục tiêu:

| Luồng phân tích | Mục đích chính | Đầu vào hỗ trợ | Kiểm soát & lưu trữ | Đầu ra chính |
| :--- | :--- | :--- | :--- | :--- |
| **Phân tích PK độc lập** | Phân tích NCA và khớp mô hình ngăn không cần tạo dự án BE | CSV/XLSX hoặc nhập tay bảng nồng độ (`long`/`wide`); đường uống, IV bolus, IV infusion; đơn liều, đa liều cách đều, steady-state | Lưu lịch sử bất biến tại `data/pk_analysis.sqlite` (kèm SHA-256), đóng gói `.pk.zip` | Bảng NCA, tham số mô hình 1–2 ngăn, đồ thị tuyến tính/bán log/phần dư, Excel, Word, PDF, JSON |
| **BE nhanh — phân tích độc lập** | Đánh giá BE nhanh trên một trang, không cần lập dự án hay Data Freeze | Dán/tải CSV/XLSX bảng `Cplasma` (kèm `Time`) hoặc bảng thông số PK (`Cmax`, `AUClast`, `AUCinf` thang raw/ln/log10) | Snapshot theo cấu hình và hàm băm SHA-256, đóng gói `.be.zip` | GMR, 90% CI, CV, tiêu chí từng endpoint, đồ thị, Excel, Word, PDF (`DRAFT`) |
| **BE đầy đủ** | Quy trình nghiên cứu BE khép kín theo chuẩn kiểm soát dữ liệu | Tạo dự án, protocol/SAP, ngẫu nhiên hóa, dữ liệu nồng độ 16 cột chuẩn hoặc bảng PK | Raw bất biến, nhật ký sửa đổi có bằng chứng, Data Freeze, SQLite append-only (`data/projects.sqlite`), `.bewf.zip` | Bộ kết quả NCA/BE theo snapshot đã khóa, đồ thị chẩn đoán, đề cương và báo cáo Word/PDF |

---

## 2. Phạm vi phương pháp và bộ quy tắc hỗ trợ

### 2.1. Dược động học (NCA và mô hình ngăn)

- **NCA đơn liều (`be_app/nca.py`):** Tính toán theo thời gian lấy mẫu thực tế (`actual_time_h`), quy tắc hình thang `linear` hoặc `linear_up_log_down`, xử lý `BLQ = 0` và kết thúc `AUClast` tại mẫu cuối định lượng. Hồi quy pha thải trừ $\lambda_z$ yêu cầu tối thiểu 3 điểm sau $T_{\max}$ và thỏa ngưỡng QC cấu hình; hỗ trợ chọn điểm pha terminal thủ công theo từng profile (`TerminalOverride`) có kiểm tra mã băm dữ liệu nguồn. Truyền tĩnh mạch (`IV infusion`) chỉ ước lượng $\lambda_z$ khi có đủ tối thiểu 3 mẫu sau khi kết thúc truyền.
- **PK độc lập (`be_app/pk_analysis.py`, `be_app/pk_models.py`, `be_app/pk_multiple.py`):** Hỗ trợ phân tích NCA và khớp mô hình 1–2 ngăn cho đường uống, tiêm tĩnh mạch nhanh (`IV bolus`) và truyền tĩnh mạch (`IV infusion`). Hỗ trợ chế độ đa liều cách đều (`AUCτ`, `Cmax,τ`, `Tmax,τ`, `Cmin,τ`, `Cavg,τ`, phần trăm dao động) và tính thông số ở trạng thái ổn định khi có xác nhận bên ngoài. Chi tiết xem [PK_STANDALONE_VI.md](docs/PK_STANDALONE_VI.md).

### 2.2. Thống kê tương đương sinh học (`be_app/regulations.py`, `be_app/statistics.py`, `be_app/replicate.py`)

- **Phạm vi nghiên cứu BE:** Thuốc giải phóng tức thời (IR) đường uống, liều đơn, thiết kế đủ kỳ (`2x2`, song song `parallel`, partial replicate 3 kỳ `TRR`/`RTR`/`RRT`, full replicate 4 kỳ `TRTR`/`RTRT`).
- **Tính cỡ mẫu và lực thống kê (`be_app/design.py`, `be_app/replicate_planning.py`):** Sử dụng tích phân số chính xác cho joint TOST power (2×2 và song song) và mô phỏng có seed cho các thiết kế replicate/ABEL/RSABE/NTI.
- **Các bộ quy tắc trong registry (`RULES`):**

| Mã quy tắc | Cơ quan | Thiết kế áp dụng | Phương pháp đánh giá |
| :--- | :--- | :--- | :--- |
| `EMA_IR_NONREPLICATE_M13A` | EMA | `2x2`, `parallel` | ABE (ICH M13A) |
| `FDA_ABE_2026` | FDA | `2x2`, `parallel` | ABE (ICH M13A / FDA Statistical Approaches 2026) |
| `EMA_REPLICATE_STANDARD` | EMA | `partial3`, `full4` | Replicate ABE (EMA Method A) |
| `FDA_REPLICATE_STANDARD` | FDA | `partial3`, `full4` | Replicate ABE |
| `EMA_HVDP_ABEL` | EMA | `partial3`, `full4` | ABEL (thuốc biến thiên cao) |
| `FDA_HVD_RSABE_2026` | FDA | `partial3`, `full4` | RSABE (Howe UCB / nhánh quy chiếu) |
| `EMA_NTI` | EMA | `2x2`, `parallel`, `partial3`, `full4` | NTI thu hẹp biên (AUC `0,90–1,1111`, $C_{\max}$ khi chỉ định) |
| `FDA_NTI` | FDA | `full4` | NTI full replicate (Howe UCB, ABE 90% CI, tỷ số phương sai) |

> [!NOTE]
> Tham khảo công thức và giả định thuật toán tại [ALGORITHM_SPEC.md](docs/ALGORITHM_SPEC.md) và bảng năng lực tổng hợp tại [CAPABILITY_MATRIX.md](docs/CAPABILITY_MATRIX.md) (khi cập nhật mã nguồn, chạy `python scripts/generate_capability_matrix.py` để đồng bộ lại tài liệu ma trận từ registry phiên bản `0.3.2`).

---

## 3. Cài đặt và khởi chạy

### Yêu cầu môi trường

- **Python:** `3.11` – `3.13` (khuyến nghị `3.12`, khai báo tại `.python-version` và `pyproject.toml`).
- **Streamlit:** Khóa chính xác phiên bản `1.66.1` (kiểm tra tự động tại `be_app/runtime.py` trước khi nạp UI).
- **Trình quản lý gói khuyến nghị:** [uv](https://docs.astral.sh/uv/) để đồng bộ đúng các phụ thuộc đã khóa trong `uv.lock`.

### Khởi chạy ứng dụng

**Cách 1 — Sử dụng `uv` (khuyến nghị):**

```powershell
uv sync --locked --extra dev
uv run --frozen streamlit run app.py
```

**Cách 2 — Chạy nhanh trên Windows bằng script đi kèm:**

```powershell
.\run_app.cmd
```

Script `run_app.cmd` gọi trực tiếp `.venv\Scripts\python.exe` để tránh xung đột với các phiên bản Python khác cài sẵn trên hệ thống.

**Cách 3 — Sử dụng `venv` và `pip` (khi không có `uv`):**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

### Truy cập và lưu ý vận hành

- Ứng dụng mở tại địa chỉ cục bộ `http://localhost:8501` và cấu hình mặc định chỉ phục vụ trên máy cục bộ (`127.0.0.1`). Không triển khai qua mạng nhiều người dùng khi chưa bổ sung lớp xác thực (authentication/RBAC) và kiểm soát truy cập hệ thống.
- Sau khi cài đặt môi trường hoàn tất, phần mềm không cần kết nối internet để thực hiện tính toán hay xuất báo cáo.
- **Phông chữ xuất tài liệu:** Báo cáo PDF tiếng Việt ưu tiên dùng Arial của hệ thống hoặc DejaVu Sans đi kèm trong `be_app/fonts/`; báo cáo Word sử dụng Arial.

---

## 4. Quy trình BE đầy đủ (6 chặng / 10 màn hình)

Luồng **BE đầy đủ** tổ chức 10 màn hình nghiệp vụ thành 6 chặng tuần tự kèm thanh tiến trình trực quan (`be_app/workflow_status.py`):

| Chặng | Màn hình chi tiết | Nội dung thao tác và kiểm soát |
| :--- | :--- | :--- |
| **1. Xác định nghiên cứu** | `Tổng quan / Quản lý nghiên cứu` | Tạo/mở dự án, khai báo hoạt chất, thuốc thử/đối chứng, điều kiện đói/no, mục đích dữ liệu (`regulated_study`, `training_qa`...), phiếu phạm vi thị trường (FDA/EMA) và phiên bản protocol/SAP. |
| **2. Thiết kế và kế hoạch phân tích** | `Thiết kế và cỡ mẫu BE`<br>`Ngẫu nhiên hóa và lịch lấy mẫu` | Tính cỡ mẫu và power chính xác theo CV/GMR từng endpoint; sinh danh sách ngẫu nhiên hóa theo block cân bằng (lưu seed) và lịch lấy mẫu dự kiến (Excel). |
| **3. Nhập và kiểm tra dữ liệu** | `Nhập dữ liệu nồng độ`<br>`Kiểm soát chất lượng (QC)` | Nhập CSV UTF-8/XLSX dạng long (16 cột chuẩn), ánh xạ cột, xác nhận chuyển đơn vị, kiểm tra timestamps có múi giờ offset. Sửa đổi sau nhập không ghi đè dữ liệu gốc (`raw`) mà lưu kèm lý do, người rà soát và bằng chứng trước khi **Data Freeze**. |
| **4. Duyệt thông số PK** | `Phân tích NCA` | Chạy NCA trên snapshot đã khóa, rà soát thông số PK, đường cong nồng độ–thời gian, cảnh báo BLQ/thời điểm lấy mẫu và hiệu chỉnh điểm pha $\lambda_z$ nếu cần. |
| **5. Đánh giá BE** | `Thống kê BE — EMA / FDA`<br>`Đồ thị và chẩn đoán` | Đánh giá endpoint theo bộ quy tắc đã chốt; xem bảng reviewer/population, GMR, 90% CI, khoảng tin cậy theo thang tỷ lệ, đồ thị forest, phần dư, Q-Q và hộp phân bố. |
| **6. Rà soát và xuất** | `Báo cáo CTD / Xuất dữ liệu`<br>`Nhật ký kiểm toán / Quản trị` | Ghi nhận kết quả rà soát độc lập, xuất đề cương/báo cáo Word & PDF song ngữ, gói dữ liệu/Excel/audit và kiểm tra toàn vẹn nhật ký thay đổi. |

**Tiện ích hỗ trợ trên giao diện:**
- **Chế độ học tập:** Bật ở thanh bên để xem trước hoặc di chuyển tự do giữa 10 bước mà không bị khóa bởi bước trước; các cổng kiểm tra hợp lệ trước khi chạy NCA/BE và phát hành kết luận vẫn được duy trì.
- **Trợ giúp bên phải:** Công tắc bật/tắt khung hướng dẫn ngữ cảnh cho từng màn hình (thao tác, công thức, căn cứ pháp lý, câu hỏi tự kiểm tra và tìm hiểu profile).
- **Thông tin giảng dạy:** Cho phép khai báo thông tin trường, khoa, giảng viên, học viên, lớp, khóa phục vụ thực hành giảng dạy (mặc định: Trường Đại học Dược Hà Nội, Khoa Bào chế và Công nghệ dược phẩm, TS. Nguyễn Trần Linh).

---

## 5. Phân hệ học thử và dữ liệu tổng hợp

Phần mềm cung cấp dữ liệu mẫu tích hợp tại 5 điểm: **Tổng quan**, **Nhập dữ liệu nồng độ**, **BE nhanh**, **Thống kê BE → bảng PK độc lập** và **Phân tích PK độc lập**.

- Dữ liệu mẫu chỉ điền vào bảng/biểu mẫu nhập liệu, không tự động lưu hay tự chạy phân tích.
- Dữ liệu giả lập / `training_qa` bị chặn nạp vào dự án nghiên cứu thật (`regulated_study`) và luôn gắn cảnh báo không dùng để kết luận cấp nghiên cứu.
- Hướng dẫn bài tập thực hành theo tình huống xem tại [DEMO_LEARNING_GUIDE_VI.md](docs/DEMO_LEARNING_GUIDE_VI.md).

---

## 6. Quản trị dữ liệu, lưu trữ và phục hồi

- **Cơ sở dữ liệu SQLite cục bộ:**
  - `data/projects.sqlite` (có thể cấu hình qua biến môi trường `BE_PROJECT_DATABASE`): Lưu dự án BE đầy đủ theo cơ chế snapshot append-only kèm checksum SHA-256, trigger chặn `UPDATE`/`DELETE` qua ứng dụng, replay journal theo transaction và phát hiện xung đột phiên làm việc đồng thời (optimistic conflict).
  - `data/pk_analysis.sqlite` (có thể cấu hình qua `PK_ANALYSIS_DATABASE`): Lưu lịch sử phiên phân tích PK độc lập kèm mã băm kiểm tra toàn vẹn.
  - *Lưu ý bảo mật dữ liệu:* Không nhập thông tin định danh cá nhân (họ tên thật, ngày sinh, số định danh cá nhân) của người tình nguyện vào dữ liệu nồng độ. Trigger SQLite bảo vệ ở mức ứng dụng, không thay thế kiểm soát truy cập hệ điều hành nếu tệp DB bị chỉnh sửa trực tiếp.
- **Trạng thái kết quả (`CURRENT` / `STALE` / `LEGACY`):** Mọi thay đổi ở bản nháp, cấu hình hoặc dữ liệu đầu vào ảnh hưởng đến phép tính sẽ tự động gắn nhãn `STALE` và khóa xuất báo cáo kết luận hiện hành cho đến khi được áp dụng và tính lại trên snapshot mới. Các kết quả từ phiên bản engine cũ hơn được đánh dấu `LEGACY` mà không tự ý ghi đè.
- **Sao lưu và khôi phục di động:**
  - Mỗi luồng xuất tệp nén ZIP đặc thù: `.pk.zip` (PK độc lập), `.be.zip` (BE nhanh) và `.bewf.zip` (BE đầy đủ).
  - Quá trình import kiểm tra chữ ký định dạng tên file, schema, checksum, giới hạn tỷ lệ nén, chống path traversal và không giải tuần tự hóa (deserialize) `pickle`. Phục hồi archive trùng mã dự án sẽ tạo bản sao dự án mới, bảo toàn bản hiện hành và bản nháp đang mở.
  - API `ProjectStore.backup(path)` hỗ trợ sao lưu nóng thông qua SQLite Backup API.

---

## 7. Xuất báo cáo và đề cương nghiên cứu

- **Đề cương nghiên cứu BE (`be_app/protocol.py`, `be_app/protocol_vknt_template.py`):** Hỗ trợ xuất Word (`.docx`) và PDF (`.pdf`) từ thông tin dự án ngay cả trước khi nhập số liệu nồng độ. Tự động điền thiết kế, sản phẩm thử/đối chứng, lịch nghiên cứu và cỡ mẫu (khi giả định còn hiệu lực); các mục chưa có dữ liệu được đánh dấu chuẩn hóa để người dùng bổ sung.
- **Dự thảo báo cáo kết quả BE (`be_app/reporting.py`, `be_app/report_vknt_template.py`, `be_app/be_reporting.py`):** Hỗ trợ tải mẫu Word cấu trúc đầy đủ (Việt/Anh) hoặc xuất báo cáo gắn trực tiếp kết quả NCA, bảng reviewer/population, 90% CI, đồ thị và truy xuất snapshot theo cùng phiên bản tính toán.
- **Báo cáo PK độc lập (`be_app/pk_records.py`, `be_app/pk_report_design.py`):** Xuất Excel nhiều sheet, JSON, Word (Heading 1/2 kèm trường mục lục TOC — mở trong Microsoft Word nhấn `Ctrl+A`, `F9` để cập nhật số trang) và PDF có mục lục dàn trang tự động, bảng NCA, thông số mô hình ngăn, đồ thị thực và thông tin BLQ.

---

## 8. Cấu trúc thư mục mã nguồn

```text
BE_app/
├── app.py                  # Điểm khởi chạy Streamlit (kiểm tra runtime trước khi nạp UI)
├── run_app.cmd             # Script khởi chạy nhanh trên Windows qua .venv
├── pyproject.toml          # Khai báo dự án, phụ thuộc và cấu hình pytest/ruff/mypy
├── uv.lock                 # Tệp khóa phiên bản toàn bộ thư viện phụ thuộc
├── be_app/                 # Gói mã nguồn chính (engine khoa học tách biệt với UI)
│   ├── nca.py              # Tính toán NCA đơn liều và kiểm tra pha thải trừ
│   ├── pk_analysis.py      # Engine PK độc lập, nhập liệu và chuẩn hóa đơn vị
│   ├── pk_models.py        # Khớp mô hình 1–2 ngăn (uống, IV bolus, IV infusion)
│   ├── pk_multiple.py      # Phân tích đa liều và trạng thái ổn định
│   ├── design.py           # Tính cỡ mẫu, power TOST chính xác và ngẫu nhiên hóa
│   ├── statistics.py       # Phân tích ABE cho thiết kế 2×2 và song song
│   ├── replicate.py        # EMA Method A, ABEL, FDA RSABE và NTI cho thiết kế replicate
│   ├── mixed.py            # Tính toán OLS/contrasts và chẩn đoán mô hình
│   ├── regulations.py      # Registry quy tắc và năng lực hỗ trợ (EMA/FDA/ICH M13A)
│   ├── persistence.py      # SQLite append-only, journal, checksum và đóng gói archive
│   ├── state.py            # Quản lý state nháp, Data Freeze và trạng thái STALE/LEGACY
│   ├── reporting.py        # Tạo báo cáo Word/PDF và biểu diễn kết quả BE
│   ├── ui.py               # Giao diện chính 6 chặng / 10 màn hình (BE đầy đủ)
│   ├── quick_be_ui.py      # Giao diện phân hệ BE nhanh
│   ├── pk_ui.py            # Giao diện phân hệ Phân tích PK độc lập
│   └── fonts/              # Phông chữ DejaVu Sans nhúng sẵn phục vụ xuất PDF tiếng Việt
├── docs/                   # Đặc tả thuật toán, ma trận quy định, hướng dẫn và nhật ký QA
├── scripts/                # Công cụ benchmark, audit hiệu năng, kiểm thử browser và sinh ma trận
├── tests/                  # Bộ kiểm thử đơn vị, hồi quy, UI AppTest và dữ liệu đối chiếu
└── data/                   # Thư mục lưu trữ cơ sở dữ liệu SQLite cục bộ (tạo khi chạy)
```

---

## 9. Kiểm thử và đảm bảo chất lượng mã nguồn

Các bộ dữ liệu đối chiếu (`tests/fixtures/` và `tests/legacy_benchmarks/`) được đóng gói tự chứa trong repository, không yêu cầu kết nối mạng hay cài đặt R khi chạy `pytest`. Lưu ý không sử dụng `BE_NCAResult4BE.csv` làm dữ liệu nghiên cứu thực tế (đây là bộ fixture đối chiếu công khai).

Các lệnh kiểm tra chuẩn trong môi trường phát triển:

```powershell
# Chạy toàn bộ bộ kiểm thử (bao gồm Streamlit AppTest)
uv run --frozen pytest -q

# Kiểm tra lint và chất lượng mã bằng Ruff
uv run --frozen ruff check be_app tests scripts

# Kiểm tra kiểu tĩnh bằng Mypy
uv run --frozen mypy be_app

# Chạy benchmark thuật toán đối chiếu offline
uv run --frozen python scripts/benchmark.py

# Đồng bộ lại ma trận capability từ registry mã nguồn
uv run --frozen python scripts/generate_capability_matrix.py

# Kiểm tra lỗ hổng bảo mật các gói phụ thuộc theo lockfile
uv run --frozen pip-audit -r requirements.lock --require-hashes
```

Kiểm thử hiệu năng tổng hợp trên Python (tạo báo cáo và đo thời gian/bộ nhớ cục bộ):

```powershell
uv run --frozen python scripts/performance_audit.py --sizes 12,60,240 --report-sizes 12,60 --output output/performance_audit.json
```

---

## 10. Giới hạn hiện tại và tài liệu kỹ thuật

### Giới hạn phạm vi kỹ thuật

- **Phân hệ BE:** Chưa hỗ trợ dạng bào chế giải phóng biến đổi (MR), BE ở trạng thái ổn định/đa liều, `partial AUC` hoặc thiết kế replicate có dữ liệu thiếu kỳ chưa khớp cấu trúc kỳ chuẩn.
- **Triển khai và tuân thủ:** Chưa có hệ thống đăng nhập, phân quyền RBAC, cơ chế làm mù (blinding) hoặc ký số điện tử; không tuyên bố tuân thủ GxP, 21 CFR Part 11 hoặc đủ điều kiện nộp hồ sơ eCTD chính thức.
- **Báo cáo xuất ra:** Bản nháp Word cần được rà soát trực quan trong Microsoft Word (phân trang, cập nhật TOC) trước khi sử dụng cho mục đích đào tạo hoặc biên soạn hồ sơ.

### Danh mục tài liệu nội bộ

- Hướng dẫn PK độc lập: [docs/PK_STANDALONE_VI.md](docs/PK_STANDALONE_VI.md)
- Đặc tả thuật toán NCA/BE: [docs/ALGORITHM_SPEC.md](docs/ALGORITHM_SPEC.md)
- Ma trận quy định pháp lý: [docs/REGULATORY_MATRIX.md](docs/REGULATORY_MATRIX.md)
- Ma trận năng lực từ registry: [docs/CAPABILITY_MATRIX.md](docs/CAPABILITY_MATRIX.md)
- Hướng dẫn học thử theo tình huống: [docs/DEMO_LEARNING_GUIDE_VI.md](docs/DEMO_LEARNING_GUIDE_VI.md)
- Kế hoạch thiết kế luồng BE đầy đủ 6 chặng: [docs/KE_HOACH_LUONG_BE_DAY_DU_VI.md](docs/KE_HOACH_LUONG_BE_DAY_DU_VI.md)
- Kế hoạch kiểm chứng và tồn đọng: [docs/VALIDATION_PLAN.md](docs/VALIDATION_PLAN.md), [docs/BACKLOG.md](docs/BACKLOG.md)
- Báo cáo tiến độ và audit: [docs/IMPLEMENTATION_PROGRESS_20261105_VI.md](docs/IMPLEMENTATION_PROGRESS_20261105_VI.md)

---

## 11. Tác giả và ghi nhận phát triển

- **Phát triển bởi:** **TS. Nguyễn Trần Linh** — Khoa Bào chế và Công nghệ dược phẩm, Trường Đại học Dược Hà Nội.
- **Bản quyền:** © 2026 Nguyễn Trần Linh (`be_app/branding.py`).
