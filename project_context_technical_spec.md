# TÀI LIỆU ĐẶC TẢ DỰ ÁN (PROJECT CONTEXT & TECHNICAL SPEC)

**Dự án:** ClauseProof — Neuro-Symbolic Residential Tenancy Verifier  
**Mục đích:** Ngữ cảnh chuẩn & Đặc tả kỹ thuật để triển khai mã nguồn (cho AI Coding Agent / Antigravity)

---

## 1. Bối cảnh & Mục tiêu Sản phẩm (Context & Goals)

* **Tên dự án:** **ClauseProof** *(Neuro-Symbolic Residential Tenancy Verifier)*
* **Bối cảnh thi đấu:** Dự án cá nhân tham gia **Hong Kong AI Agents Challenge ("Agents in Actions")** tại bảng **Open Track – Student Group** (hạn nộp Vòng 1: **03/01/2027**, mục tiêu đóng băng mã nguồn và nộp sớm: **01/01/2027**).
* **Tuyên ngôn giá trị cốt lõi:** Xây dựng một AI Agent kiểm chứng hợp đồng thuê nhà cá nhân (*Residential Tenancy Agreement*) kết hợp mô hình ngôn ngữ lớn (**LLM**) với bộ giải chứng minh toán học (**Z3 SMT Solver**). Khác với các công cụ AI hiện có chỉ tóm tắt văn bản thụ động và dễ bị ảo giác khi tính toán nhiều điều khoản chồng chéo, hệ thống tách bạch khâu *đọc hiểu ngôn ngữ* khỏi khâu *suy luận logic* để chứng minh mâu thuẫn điều khoản với **0% ảo giác toán học**, đồng thời bảo vệ tuyệt đối quyền riêng tư dữ liệu bằng lớp che ẩn thông tin cá nhân ngay tại máy người dùng.
* **Ánh xạ yêu cầu sản phẩm theo Thang chấm 100 điểm của Ban Giám khảo:**
  * **Đổi mới Công nghệ & An toàn (30 điểm):** Lõi kiến trúc *Neuro-Symbolic* (LLM dịch sang cấu trúc trung gian $\rightarrow$ Python biên dịch sang Z3 tìm `UNSAT Core` và sinh phản ví dụ) vượt xa giải pháp bọc framework có sẵn; tích hợp lớp lọc PII cục bộ kèm khung soi dữ liệu gửi lên đám mây (*Cloud Payload Inspector*).
  * **Tính năng & Trải nghiệm Người dùng (25 điểm):** Giao diện web trực quan (Streamlit), chạy trọn vẹn luồng đầu–cuối chỉ bằng 1 lần tải file PDF (hoặc 1 cú bấm chọn hợp đồng mẫu), có thanh trượt mô phỏng thiệt hại tức thì (*What-If*), xử lý lỗi êm và không lệ thuộc API bên thứ ba dễ sập.
  * **Độ phù hợp Kịch bản (25 điểm):** Khóa phạm vi chặt vào hợp đồng thuê nhà tiếng Anh (nỗi đau phổ biến của sinh viên, người đi làm tại các đô thị như Hồng Kông và quốc tế); mọi kết luận đều gắn trích dẫn chính xác số điều, số trang và câu gốc.
  * **Giá trị Thương mại & Tác động Xã hội (20 điểm):** Mô hình Freemium B2C / tích hợp B2B2C cho nền tảng thuê nhà, tối ưu chi phí Token (dùng mô hình nhỏ/nhanh cho khâu trích xuất JSON và 0 Token cho khâu tính toán Z3), có bộ kiểm chứng đối chứng định lượng chứng minh hiệu quả vượt trội so với LLM thuần.

---

## 2. Phạm vi Bài toán & 5 Nhóm Bẫy Mục tiêu (Domain Scope)

Hệ thống tập trung 100% vào **Hợp đồng thuê nhà tiếng Anh (*Residential Tenancy Agreement*)** ở định dạng PDF hoặc văn bản thuần, giải quyết 5 nhóm ràng buộc số học – thời gian hay xảy ra mâu thuẫn nhất:

1. **Mâu thuẫn Thời hạn Khóa cứng & Điều khoản Phá vỡ hợp đồng (*Lock-in vs. Break Clause*):** Điều khoản cho phép chấm dứt sớm ở tháng $m$ nhưng điều khoản khác lại cấm mọi hình thức chấm dứt trước tháng $k$ (với $m < k$).
2. **Mâu thuẫn Phí phạt Hủy sớm & Tịch thu Tiền cọc (*Early Exit Penalty vs. Deposit Forfeiture*):** Một điều khoản quy định đóng phạt $X$ tháng tiền nhà sẽ được hoàn tiền cọc, trong khi điều khoản/phụ lục khác quy định hủy trước hạn mất trắng 100% tiền cọc (gây mâu thuẫn giá trị hoàn trả hoặc cộng dồn phạt bất hợp lý).
3. **Mâu thuẫn Thời hạn Báo trước (*Notice Period Conflict*):** Điều khoản chính yêu cầu báo trước 30 ngày, nhưng phụ lục hoặc điều khoản gia hạn yêu cầu báo trước 60–90 ngày cho cùng sự kiện.
4. **Bẫy Tự động Gia hạn & Trần Tăng giá (*Auto-Renewal & Rent Escalation Trap*):** Điều khoản tự động gia hạn hợp đồng với mức tăng giá vượt ngưỡng cam kết hoặc có cửa sổ thông báo hủy gia hạn hẹp/bất khả thi.
5. **Phí phạt Chậm trả & Rủi ro Giới hạn Phí (*Late Payment & Fee Accumulation*):** Phí phạt theo ngày/phần trăm vượt quá mức trần cho phép hoặc cộng dồn vô hạn khi chậm thanh toán $d$ ngày.

---

## 3. Kiến trúc Hệ thống 4 Tầng Khép kín (4-Layer Architecture)

```text
[PDF / Text Hợp đồng gốc]
          │
          ▼
┌───────────────────────────────────────────────────────────────────┐
│ TẦNG 1: LOCAL PII SHIELD (100% Cục bộ - Python Regex / Rule NER)  │
│ • Trích xuất text theo từng trang (PyMuPDF)                       │
│ • Ẩn danh Tên, CCCD/Passport, SĐT, Email, STK, Địa chỉ cụ thể     │
│ • Lưu bảng ánh xạ vào bộ nhớ cục bộ (Session Vault / SQLite)      │
│ • Xuất bản "Masked Text" + Log dữ liệu cho Cloud Payload Inspector│
└───────────────────────────────┬───────────────────────────────────┘
                                │ (Chỉ gửi văn bản ĐÃ ẨN DANH)
                                ▼
┌───────────────────────────────────────────────────────────────────┐
│ TẦNG 2: FORMALIZER AGENT (LLM Structured Outputs + Pydantic)      │
│ • Phân tích Masked Text -> Trích xuất ra JSON IR cố định          │
│ • Bắt buộc điền clause_id, page_number, verbatim_quote            │
│ • Vòng tự kiểm tra (Validation Loop): Tự thử lại nếu sai Schema   │
│ • QUY TẮC CỨNG: LLM KHÔNG BAO GIỜ viết mã Python/Z3 trực tiếp     │
└───────────────────────────────┬───────────────────────────────────┘
                                │ (Validated TenancyContractIR JSON)
                                ▼
┌───────────────────────────────────────────────────────────────────┐
│ TẦNG 3: DETERMINISTIC Z3 ENGINE (100% Toán học - z3-solver)       │
│ • Bộ biên dịch Python tất định: Dịch JSON IR -> Biểu thức Z3      │
│ • Mode A (z3.Solver + UNSAT Core): Bắt mâu thuẫn tuyệt đối        │
│ • Mode B (z3.Optimize - Worst-Case): Tìm kịch bản thiệt hại max   │
│ • Mode C (What-If Engine): Tính phạt/hoàn cọc theo biến đầu vào   │
└───────────────────────────────┬───────────────────────────────────┘
                                │ (Proof Object + Structured Metrics)
                                ▼
┌───────────────────────────────────────────────────────────────────┐
│ TẦNG 4: PLAIN EXPLAINER & REDLINE DRAFTER                         │
│ • Dịch chứng minh Z3 -> Thẻ rủi ro (Đỏ / Vàng / Xanh) + Trích dẫn │
│ • Soạn sẵn Email & câu chữ đề nghị sửa điều khoản gửi chủ nhà     │
│ • Hoàn nguyên cục bộ (Local Re-hydration) nếu người dùng yêu cầu  │
└───────────────────────────────────────────────────────────────────┘
```

---

## 4. Đặc tả Cấu trúc Dữ liệu Trung gian (Input IR Schemas - `src/schemas.py`)

Đây là hợp đồng dữ liệu cốt lõi nối giữa **Tầng 2 (LLM)** và **Tầng 3 (Z3 Engine)**. Mọi trường không xuất hiện trong hợp đồng bắt buộc để `None` (tuyệt đối không tự bịa giá trị mặc định).

```python
from typing import List, Dict, Optional, Literal
from pydantic import BaseModel, Field

class ClauseRef(BaseModel):
    clause_id: str = Field(..., description="Mã điều khoản, ví dụ: 'Clause 4.2' hoặc 'Addendum B'")
    page_number: int = Field(..., description="Số trang trong file PDF")
    quote: str = Field(..., description="Trích dẫn nguyên văn ngắn từ văn bản đã ẩn danh")

class TermClause(BaseModel):
    ref: ClauseRef
    lease_duration_months: Optional[int] = None
    monthly_rent: Optional[float] = None
    currency: Optional[str] = "HKD"
    security_deposit_months: Optional[float] = None

class ExitRuleClause(BaseModel):
    ref: ClauseRef
    rule_type: Literal["lock_in", "break_clause", "deposit_forfeiture", "early_exit_penalty"]
    applies_before_month: Optional[int] = None      # Ví dụ: áp dụng nếu rời trước tháng 12
    applies_from_month: Optional[int] = None        # Ví dụ: cho phép hủy từ tháng 6
    allow_termination: Optional[bool] = None        # False nếu là lock-in cứng
    required_notice_days: Optional[int] = None
    penalty_in_rent_months: Optional[float] = None  # Phạt X tháng tiền nhà
    forfeit_deposit_ratio: Optional[float] = None   # 0.0 đến 1.0 (1.0 = mất 100% cọc)
    deposit_refundable_if_conditions_met: Optional[bool] = None

class RenewalClause(BaseModel):
    ref: ClauseRef
    auto_renew: Optional[bool] = None
    opt_out_notice_days: Optional[int] = None
    rent_increase_percent: Optional[float] = None
    max_legal_or_agreed_increase_percent: Optional[float] = None

class LatePaymentClause(BaseModel):
    ref: ClauseRef
    grace_period_days: Optional[int] = None
    daily_late_fee_amount: Optional[float] = None
    daily_late_fee_percent: Optional[float] = None
    max_late_fee_cap: Optional[float] = None

class TenancyContractIR(BaseModel):
    contract_title: str
    terms: List[TermClause] = []
    exit_rules: List[ExitRuleClause] = []
    renewal_rules: List[RenewalClause] = []
    late_payment_rules: List[LatePaymentClause] = []
    unverified_ambiguous_clauses: List[ClauseRef] = Field(
        default_factory=list,
        description="Các điều khoản mơ hồ không thể lượng hóa bằng số học"
    )
```

---

## 5. Hợp đồng Dữ liệu Đầu ra (Output Schemas - `src/schemas.py`)

Bổ sung các model sau vào `src/schemas.py` để đồng bộ tuyệt đối giữa `pii_shield.py`, `z3_engine.py`, `explainer.py`, `tools.py` và `app.py`:

```python
class PIIEntity(BaseModel):
    placeholder: str          # Ví dụ: "[PERSON_1]", "[HKID_1]", "[BANK_ACCT_1]"
    entity_type: Literal["PERSON", "ID_NUMBER", "PHONE", "EMAIL", "BANK_ACCOUNT", "ADDRESS"]
    original_value: str
    page_number: int

class PIIResult(BaseModel):
    original_text: str
    masked_text: str
    entities_masked: List[PIIEntity] = []
    entity_counts: Dict[str, int] = {}

class ConflictFinding(BaseModel):
    conflict_id: str
    conflict_type: Literal[
        "LOCK_IN_VS_BREAK_CLAUSE",
        "DEPOSIT_REFUND_VS_FORFEITURE",
        "NOTICE_PERIOD_CONFLICT",
        "RENT_ESCALATION_CAP_VIOLATION",
        "LATE_FEE_CAP_VIOLATION"
    ]
    severity: Literal["CRITICAL", "WARNING"]
    witness_scenario: str     # Ví dụ: "Exiting at Month 6 with 30 days' notice"
    unsat_core_labels: List[str]
    involved_clauses: List[ClauseRef]
    z3_formal_proof: str      # Chuỗi biểu thức Z3 sinh ra mâu thuẫn để hiển thị minh bạch

class TrapFinding(BaseModel):
    trap_id: str
    title: str
    worst_case_month: Optional[int] = None
    worst_case_late_days: Optional[int] = None
    calculated_loss: float
    currency: str = "HKD"
    explanation_formula: str  # Công thức số học tường minh
    involved_clauses: List[ClauseRef]

class WhatIfResult(BaseModel):
    exit_month: int
    notice_days: int
    late_days: int
    can_terminate_legally: bool
    has_conflicting_rules: bool
    initial_deposit: float
    early_exit_penalty: float
    forfeited_deposit: float
    late_fee: float
    net_deposit_refund: float
    total_financial_loss: float
    triggered_clauses: List[ClauseRef]

class VerificationReport(BaseModel):
    status: Literal["CRITICAL_CONFLICT", "FINANCIAL_TRAP_WARNING", "VERIFIED_CLEAN"]
    conflicts: List[ConflictFinding] = []
    worst_case_traps: List[TrapFinding] = []
    ambiguous_clauses: List[ClauseRef] = []
    z3_solve_time_ms: float
    llm_input_tokens: int = 0
    llm_output_tokens: int = 0
    llm_latency_ms: float = 0.0
```

---

## 6. Quy tắc Toán học & An toàn Runtime cho `src/z3_engine.py`

AI Coding Agent **bắt buộc** triển khai bộ kiểm chứng Z3 theo 2 nguyên tắc an toàn và 6 quy tắc toán học dưới đây:

### Nguyên tắc An toàn Runtime (Bắt buộc)
* **Tách biệt hoàn toàn 2 chế độ giải (Anti-Crash Rule):**
  * **Mode A (`z3.Solver` với `unsat_core=True`):** Dùng riêng cho việc phát hiện mâu thuẫn giữa các cặp/nhóm điều khoản đối nghịch (Mục 6.1 đến 6.5).
  * **Mode B (`z3.Optimize` & `What-If`):** **TUYỆT ĐỐI KHÔNG** nạp trực tiếp các đẳng thức mâu thuẫn nhau (như `refund == 1.0` và `refund == 0.0`) vào cùng một `Optimize()` vì sẽ trả về `unsat` và văng lỗi khi gọi `opt.model()`. Thay vào đó, biểu diễn hàm mục tiêu bằng biểu thức lấy ngưỡng bất lợi nhất cho người thuê (`If(...)` / `max` của các mức phạt và tỷ lệ mất cọc đang kích hoạt tại tháng `m` và số ngày trễ `late_d`) để `opt.check()` **luôn luôn là `sat`**.
* **Hàm ép kiểu `RatNumRef` bắt buộc:** Giá trị biến `Real` lấy từ `model.eval(expr, model_completion=True)` trong `z3-solver` là kiểu phân số hữu tỷ (`RatNumRef`), gọi thẳng `float(val)` sẽ văng `TypeError`. Bắt buộc viết hàm helper:
  ```python
  def z3_real_to_float(val) -> float:
      if hasattr(val, "numerator_as_long") and hasattr(val, "denominator_as_long"):
          return float(val.numerator_as_long()) / float(val.denominator_as_long())
      return float(str(val).rstrip("?"))
  ```

### 6 Quy tắc Kiểm chứng Toán học (Scoped Scenario Verification)

1. **Mâu thuẫn Khóa cứng vs. Phá vỡ Hợp đồng (`LOCK_IN_VS_BREAK_CLAUSE`):**
   * Với mỗi `break_clause` có `allow_termination == True` (áp dụng từ `m_start = applies_from_month`) và mỗi `lock_in` có `allow_termination == False` (áp dụng trước `m_lock = applies_before_month`):
   * Tạo `z3.Solver()` độc lập, bật `s.set(unsat_core=True)`, khai báo `exit_month = Int('exit_month')`, `can_terminate = Bool('can_terminate')`.
   * Nếu tồn tại miền giao nhau $m_{\text{start}} < m_{\text{lock}}$, cố định nhân chứng `s.add(exit_month == m_start)`.
   * Dùng `s.assert_and_track(Implies(exit_month >= m_start, can_terminate == True), break_label)` và `s.assert_and_track(Implies(exit_month < m_lock, can_terminate == False), lock_label)`.
   * Nếu `s.check() == unsat` $\rightarrow$ trích xuất `s.unsat_core()` và tạo `ConflictFinding` với `witness_scenario = f"Attempting early exit at Month {m_start}"`.

2. **Mâu thuẫn Hoàn cọc vs. Tịch thu cọc (`DEPOSIT_REFUND_VS_FORFEITURE`):**
   * Khai báo `refund_ratio = Real('refund_ratio')` ($0.0 \le \text{refund\_ratio} \le 1.0$).
   * Tại mốc `exit_month == m_start` của `break_clause`: nếu một điều khoản ghi `deposit_refundable_if_conditions_met == True` (`refund_ratio == 1.0`) trong khi một `deposit_forfeiture` có `forfeit_deposit_ratio > 0` áp dụng cho `exit_month < m_forfeit` (`refund_ratio == 1.0 - forfeit_deposit_ratio`) $\rightarrow$ dùng `assert_and_track` cho cả hai. Nếu `unsat` $\rightarrow$ ghi nhận `ConflictFinding`.

3. **Mâu thuẫn Thời hạn Báo trước (`NOTICE_PERIOD_CONFLICT`):**
   * Nếu có $\ge 2$ điều khoản cùng áp dụng cho một sự kiện chấm dứt hợp đồng tại `exit_month` (hoặc gia hạn) với `required_notice_days` khác nhau ($d_1 < d_2$): kiểm tra tính thỏa mãn của kịch bản người thuê tuân thủ điều khoản chính (`notice_days == d1`) trước ràng buộc phụ lục (`notice_days >= d2`) bằng `assert_and_track`. Nếu `unsat` $\rightarrow$ ghi nhận `ConflictFinding`.

4. **Vi phạm Trần Tăng giá (`RENT_ESCALATION_CAP_VIOLATION`):**
   * Khai báo `inc = Real('rent_increase_percent')`. Với các `renewal_rules` có cả `rent_increase_percent` và `max_legal_or_agreed_increase_percent` (cùng điều khoản hoặc giữa 2 điều khoản khác nhau), dùng `assert_and_track(inc == r_inc, label_a)` và `assert_and_track(inc <= r_cap, label_b)`. Nếu `unsat` $\rightarrow$ ghi nhận `ConflictFinding`.

5. **Vi phạm Trần Phí phạt Chậm trả (`LATE_FEE_CAP_VIOLATION`):**
   * Khai báo `late_d = Int('late_days')`, `accrued_fee = Real('accrued_fee')`.
   * Xét cửa sổ chậm trả chuẩn 30 ngày (`grace_period < late_d <= 30`): tính phí cộng dồn theo ngày `daily_rate * (late_d - grace_period)` (trong đó `daily_rate = daily_late_fee_amount` hoặc `monthly_rent * daily_late_fee_percent / 100.0`).
   * Nếu tồn tại đồng thời điều khoản tính phí cộng dồn theo ngày (`accrued_fee == daily_rate * (late_d - grace_period)`) và điều khoản áp trần cứng (`accrued_fee <= max_late_fee_cap`), cố định nhân chứng tại `late_d == 30` (hoặc ngày vượt trần đầu tiên) và dùng `assert_and_track` cho cả hai. Nếu `unsat` $\rightarrow$ ghi nhận `ConflictFinding` loại `LATE_FEE_CAP_VIOLATION`.

6. **Tối ưu hóa tìm Phản ví dụ Thiệt hại Cực đại (`z3.Optimize()`):**
   * Khai báo `opt = Optimize()`, các biến `m = Int('exit_month')` ($1 \le m \le \text{lease\_duration}$), `late_d = Int('late_days')` ($0 \le \text{late\_d} \le 30$).
   * Xây dựng biểu thức tất định không mâu thuẫn: `total_loss = max_active_penalty(m) + max_active_forfeit(m) + max_active_late_fee(late_d)`.
   * Gọi `opt.maximize(total_loss)`. Kiểm tra `if opt.check() == sat:`, lấy `model = opt.model()`, chuyển đổi kết quả qua `z3_real_to_float()` để điền vào `TrapFinding`. Toàn bộ tính toán này tốn **0 LLM Token**.

---

## 7. Quy tắc Bảo toàn Dữ liệu (Allowlist) cho `src/pii_shield.py`

Để Tầng 1 bảo vệ tuyệt đối quyền riêng tư mà **không phá hỏng dữ liệu số học** của Tầng 2 và Tầng 3:

* **CHỈ che (Mask) đúng 6 loại thực thể sau:**
  1. **Tên riêng gắn nhãn vai trò:** Chuỗi đứng ngay sau các nhãn như `Landlord:`, `Tenant:`, `Lessor:`, `Lessee:`, `Guarantor:`, `Mr./Ms./Mrs. [Full Name]`.
  2. **Số giấy tờ tùy thân:** Định dạng HKID (ví dụ `[A-Z]{1,2}\d{6}\([0-9A]\)`), Passport, CCCD/ID có tiền tố `ID No.`, `HKID`, `Passport No.`.
  3. **Số tài khoản ngân hàng:** Chuỗi số sau nhãn `Account No.`, `Bank Account`, `IBAN`, `SWIFT`.
  4. **Email & Số điện thoại:** Regex chuẩn quốc tế/Hồng Kông (`+852`, `+84`, email `@`).
  5. **Địa chỉ chi tiết:** Dòng sau nhãn `Premises:`, `Property Address:`, `Flat/Room/Floor` (chỉ che số căn hộ/tên tòa nhà cụ thể, giữ nguyên tên thành phố/khu vực nếu cần cho ngữ cảnh pháp lý).
* **TUYỆT ĐỐI KHÔNG CHE (Strict Preservation Allowlist):**
  * Mọi con số đi kèm đơn vị tiền tệ (`HKD`, `HK$`, `USD`, `$`, `VND`), dấu `%`, đơn vị thời gian (`day(s)`, `month(s)`, `year(s)`).
  * Số thứ tự điều khoản và số trang (`Clause 4.2`, `Section 9`, `Addendum A`, `Page 3`).
  * Các ngày hiệu lực hợp đồng cần cho tính toán thời hạn thuê (chỉ che ngày sinh `DOB` nếu xuất hiện).

---

## 8. Đặc tả Giao diện Demo & Trải nghiệm Người dùng (Streamlit UI)

Giao diện tập trung vào **độ trực quan cho người dùng phổ thông** và **hiệu ứng thị giác cao khi quay Video Demo**:

1. **Thanh bên (Sidebar – Input & Controls):**
   * Khung tải lên file PDF hợp đồng thuê nhà.
   * **3 nút nạp 1 chạm hợp đồng mẫu** (để giám khảo tự kiểm chứng ngay không cần tìm file):
     * *Sample 1 (Conflicting Break Clause & Deposit Trap):* Có mâu thuẫn UNSAT rõ ràng giữa Điều 4 và Phụ lục A.
     * *Sample 2 (Hidden Auto-Renewal & Late Fee Trap):* Không mâu thuẫn cứng nhưng có bẫy tài chính biên do Z3 tìm ra.
     * *Sample 3 (Clean Fair Contract):* Hợp đồng chuẩn sạch để chứng minh hệ thống không báo lỗi ảo (0% False Positive).
   * Tùy chọn hiển thị chế độ *So sánh với Pure LLM* (tùy chọn bổ trợ cho demo).
2. **Tab 1 – Cloud Payload Inspector (Điểm nhấn Bảo mật 30%):**
   * Hiển thị chia đôi màn hình: Bên trái là đoạn trích gốc cục bộ (có tô màu các thực thể PII vừa bị phát hiện); bên phải là **Payload thực tế gửi ra Cloud API** (100% đã bị thay bằng `[PERSON_1]`, `[ID_NUM_1]`, `[BANK_ACCT_1]`, `[ADDR_1]`) kèm bảng đếm số thực thể đã bảo vệ.
3. **Tab 2 – Formal Verification Report (Kết quả Chứng minh Z3):**
   * Bản đồ nhiệt rủi ro tổng quan (**Đỏ:** Mâu thuẫn toán học `UNSAT` / **Vàng:** Bẫy tài chính cực đại hoặc điều khoản mơ hồ / **Xanh:** Đã kiểm chứng an toàn).
   * Mỗi thẻ cảnh báo hiển thị: Tên lỗi $\rightarrow$ Giải thích ngôn ngữ đời thường $\rightarrow$ **Bằng chứng Toán học** (danh sách `UNSAT Core` hoặc biến phản ví dụ từ Z3) $\rightarrow$ Trích dẫn nguyên văn kèm số điều và số trang.
4. **Tab 3 – Interactive "What-If" Financial Simulator:**
   * Các thanh trượt trực quan: *Tháng dự định chấm dứt hợp đồng*, *Số ngày báo trước*, *Số ngày đóng tiền trễ*.
   * Tính toán lại tức thì (<50ms bằng Z3/Python, tốn **0 Token**) và vẽ biểu đồ cột so sánh: *Tiền cọc ban đầu*, *Phí phạt hủy sớm*, *Tiền cọc bị mất*, và *Số tiền thực nhận lại*.
5. **Tab 4 – Negotiation & Redline Assistant:**
   * Nút bấm sinh tự động **Email thương lượng lịch sự** gửi chủ nhà, liệt kê chính xác các điều khoản mâu thuẫn cần sửa kèm đề xuất câu chữ thay thế cụ thể.

---

## 9. Công nghệ Sử dụng & Cấu trúc Thư mục (Tech Stack & Codebase Layout)

* **Môi trường:** Python 3.12 (tương thích hoàn toàn Windows, chạy mượt trên laptop 16GB RAM không cần GPU rời).
* **Thư viện lõi:** `streamlit`, `pydantic>=2.0`, `z3-solver`, `pymupdf` (`fitz`), `google-genai` (bọc qua lớp `llm_client.py` hỗ trợ đổi nhanh qua `.env`), `pandas`, `plotly`, `pytest`.

```text
clauseproof-z3/
├── PROJECT_SPEC.md               # Tài liệu đặc tả ngữ cảnh này
├── README.md                     # Hướng dẫn cài đặt, chạy app & công khai tài nguyên
├── requirements.txt
├── .env.example                  # LLM_PROVIDER, API_KEY, MODEL_NAME
├── app.py                        # Giao diện chính Streamlit (4 Tabs)
├── src/
│   ├── __init__.py
│   ├── config.py                 # Đọc biến môi trường & tham số hệ thống
│   ├── schemas.py                # Toàn bộ Pydantic Input/Output Models
│   ├── pdf_parser.py             # Đọc PDF theo từng trang bằng PyMuPDF
│   ├── pii_shield.py             # Tầng 1: Che PII cục bộ + Session Vault + Re-hydration
│   ├── llm_client.py             # Lớp trừu tượng gọi LLM Structured Output + đếm Token/Latency
│   ├── formalizer.py             # Tầng 2: Prompt chuẩn + vòng tự kiểm tra Pydantic Schema
│   ├── z3_engine.py              # Tầng 3: Biên dịch JSON IR -> Z3 (UNSAT Core, Optimize, What-If)
│   ├── explainer.py              # Tầng 4: Chuyển Proof thành báo cáo & Email thương lượng
│   └── tools.py                  # Đóng gói 5 hàm cốt lõi thành Agent Skills/Tools độc lập
├── data/
│   ├── samples/                  # 3 hợp đồng mẫu nạp 1 chạm trên UI (PDF + Text)
│   └── benchmark_set/            # 15–20 hợp đồng kiểm thử + file ground_truth.json
├── eval/
│   └── run_benchmark.py          # Script chạy đối chứng Pure LLM vs. ClauseProof (Z3)
└── tests/
    ├── test_pii_shield.py        # Unit test kiểm tra không lọt PII & giữ nguyên số liệu
    └── test_z3_engine.py         # Unit test độc lập cho Z3 UNSAT Core, Optimize & What-If
```

---

## 10. Chuẩn Giao tiếp LLM & Đóng gói Tool (Agent Skills)

* **Lớp `src/llm_client.py` (Ưu tiên `google-genai` mặc định):**
  * Sử dụng `google-genai` SDK với model nhanh và tiết kiệm chi phí (mặc định `gemini-2.5-flash`, cấu hình linh hoạt qua `.env`).
  * Ép kiểu đầu ra JSON bằng Structured Outputs (`response_mime_type="application/json"`, `response_schema=TenancyContractIR`) kết hợp vòng `pydantic.model_validate_json()`. Nếu lỗi schema, thực hiện **Self-Correction Retry tối đa 2 lần** bằng cách gửi kèm thông báo lỗi `ValidationError` cho LLM tự sửa.
  * Mọi cuộc gọi phải trả về `usage_metadata` (`prompt_token_count`, `candidates_token_count`) và thời gian thực thi (ms) để ghi vào `VerificationReport`.
* **Đóng gói Kiến trúc Mô-đun (`src/tools.py`):**
  * Thiết kế 5 hàm cốt lõi (`run_pii_shield`, `extract_contract_ir`, `run_z3_verification`, `simulate_what_if`, `draft_redline_email`) như các công cụ độc lập có docstring, type hints và schema rõ ràng (dễ dàng đóng gói tiếp thành MCP Server ở Vòng Bán kết).

---

## 11. Kế hoạch Kiểm thử & Đối chứng Định lượng (Evaluation Benchmark)

Xây dựng module `eval/run_benchmark.py` chạy tự động trên tập dữ liệu **15–20 hợp đồng thuê nhà tiếng Anh** (12–15 hợp đồng có gài bẫy mâu thuẫn chéo nhiều trang và 3–5 hợp đồng sạch đối chứng âm):

* **Hai cấu hình so sánh:**
  * **Baseline:** Gửi trực tiếp cùng văn bản hợp đồng cho cùng một model LLM với prompt kiểm tra hợp đồng tiêu chuẩn (không có Z3).
  * **Proposed System (ClauseProof):** Chạy đầy đủ pipeline 4 tầng (PII Shield $\rightarrow$ Formalizer $\rightarrow$ Z3 Engine).
* **4 chỉ số ghi nhận ra file CSV/JSON:**
  1. **Contradiction & Trap Detection Rate (Recall/F1):** Tỷ lệ bắt đúng các mâu thuẫn/bẫy đã cài sẵn.
  2. **Hallucination / False Positive Rate:** Tỷ lệ báo sai mâu thuẫn trên hợp đồng sạch hoặc tính sai số tiền thiệt hại.
  3. **Average Token Usage & Cost:** Tổng số Input/Output Token trung bình cho mỗi hợp đồng (và 0 Token cho các lượt mô phỏng *What-If*).
  4. **End-to-End Latency:** Thời gian xử lý trung bình (tách riêng thời gian LLM và thời gian giải Z3 tính bằng mili-giây).
* **Cấu trúc chuẩn cho `data/benchmark_set/ground_truth.json`:**
  ```json
  [
    {
      "file_name": "contract_01_conflict_break_deposit.txt",
      "expected_status": "CRITICAL_CONFLICT",
      "expected_conflict_types": ["LOCK_IN_VS_BREAK_CLAUSE", "DEPOSIT_REFUND_VS_FORFEITURE"],
      "expected_involved_clauses": ["Clause 4.2", "Clause 9.1"],
      "test_what_if": {
        "exit_month": 6,
        "notice_days": 30,
        "late_days": 0,
        "expected_max_loss_hkd": 45000.0
      }
    }
  ]
  ```

---

## 12. Quy tắc Kỹ thuật Bắt buộc cho AI Coding Agent (Guardrails)

Khi triển khai mã nguồn dựa trên tài liệu này, AI Agent lập trình **bắt buộc tuân thủ 5 nguyên tắc sau**:

1. **CẤM sinh mã Z3 tự do từ LLM:** Không bao giờ yêu cầu LLM viết mã Python/Z3 hoặc dùng `exec()`/`eval()` để chạy mã do LLM sinh ra. Mọi ràng buộc Z3 phải được xây dựng bằng hàm Python tất định đọc từ `TenancyContractIR` trong `src/z3_engine.py`.
2. **Bảo mật dữ liệu tuyệt đối (Zero PII Leakage):** Hàm gọi LLM trong `src/formalizer.py` chỉ được phép nhận đầu ra đã qua xử lý từ `src/pii_shield.py`. Ghi log lại cả văn bản trước và sau khi che để hiển thị minh bạch trên Tab *Cloud Payload Inspector*.
3. **Truy vết nguồn bắt buộc (Citation-First & No Guessing):** Mọi mục trong `TenancyContractIR` phải đi kèm `ClauseRef` (`clause_id`, `page_number`, `quote`). Nếu điều khoản mơ hồ hoặc thiếu số liệu, đẩy vào `unverified_ambiguous_clauses` thay vì tự điền số giả định.
4. **Chống sập khi Demo (Graceful Degradation):** Bắt toàn bộ ngoại lệ khi đọc PDF hỏng, LLM trả về sai JSON (tự động thử lại tối đa 2 lần kèm thông báo lỗi Pydantic), hoặc lỗi mạng API — hiển thị cảnh báo thân thiện trên UI thay vì hiện màn hình traceback.
5. **Thứ tự triển khai theo từng chặng (Strict Build Order — không code dồn một lần):**
   * **Chặng 1:** Dựng `src/schemas.py`, `src/pii_shield.py` và `src/z3_engine.py` trước $\rightarrow$ viết và chạy pass 100% `pytest` cho `tests/test_pii_shield.py` và `tests/test_z3_engine.py` bằng dữ liệu JSON giả lập (chưa cần gọi API LLM).
   * **Chặng 2:** Dựng `src/pdf_parser.py`, `src/llm_client.py`, `src/formalizer.py`, `src/explainer.py` và `src/tools.py` $\rightarrow$ kiểm thử trích xuất trên 3 hợp đồng mẫu trong `data/samples/`.
   * **Chặng 3:** Dựng giao diện hoàn chỉnh `app.py` (4 Tabs) và kiểm tra mượt mà toàn bộ tương tác *What-If*.
   * **Chặng 4:** Xây tập dữ liệu 15–20 hợp đồng trong `data/benchmark_set/` và chạy `eval/run_benchmark.py` để xuất số liệu cho bản Proposal PPT.