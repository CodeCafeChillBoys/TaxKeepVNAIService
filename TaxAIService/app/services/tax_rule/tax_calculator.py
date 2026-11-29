from typing import Dict, Any, List, Optional


class TaxCalculator:
    """
    Công cụ tính toán thuế Thu nhập cá nhân (TNCN) chuẩn xác theo quy định pháp luật Việt Nam.
    Hỗ trợ cả quy định hiện hành và Luật Thuế TNCN mới (kỳ áp dụng từ năm 2026).
    """

    # Mức lương cơ sở hiện hành để tính trần bảo hiểm (từ 01/07/2024 là 2.340.000 VND)
    BASE_SALARY = 2_340_000.0
    INSURANCE_CEILING_BASE_MULTIPLE = 20  # Tối đa 20 lần lương cơ sở

    @classmethod
    def calculate_insurance(cls, salary: float) -> float:
        """
        Tính số tiền bảo hiểm bắt buộc người lao động đóng (10.5%: BHXH 8%, BHYT 1.5%, BHTN 1%).
        Có áp dụng mức trần đóng bảo hiểm theo luật.
        """
        ceiling = cls.BASE_SALARY * cls.INSURANCE_CEILING_BASE_MULTIPLE
        salary_for_insurance = min(salary, ceiling)
        return round(salary_for_insurance * 0.105, 0)

    @classmethod
    def calculate_pit(
        cls,
        monthly_salary: float,
        dependents_count: int = 0,
        insurance_amount: Optional[float] = None,
        tax_year: int = 2026,
        ot_salary: float = 0.0,
        ot_exempt_amount: float = 0.0,
        other_deductions: float = 0.0
    ) -> Dict[str, Any]:
        """
        Tính chi tiết thuế TNCN hàng tháng và tiền thực nhận.
        """
        monthly_salary = max(0.0, float(monthly_salary))
        dependents_count = max(0, int(dependents_count))
        tax_year = int(tax_year) if tax_year else 2026
        ot_salary = max(0.0, float(ot_salary))
        ot_exempt_amount = max(0.0, float(ot_exempt_amount))
        other_deductions = max(0.0, float(other_deductions))

        # 1. Tính bảo hiểm
        if insurance_amount is not None:
            actual_insurance = max(0.0, float(insurance_amount))
        else:
            actual_insurance = cls.calculate_insurance(monthly_salary)

        # 2. Xác định mức giảm trừ theo năm áp dụng
        if tax_year >= 2026:
            personal_deduction = 15_500_000.0
            dependent_deduction_per_person = 6_200_000.0
            # Biểu thuế 5 bậc năm 2026
            brackets = [
                {"bracket": 1, "max_limit": 10_000_000.0, "rate": 0.05, "desc": "Đến 10 triệu"},
                {"bracket": 2, "max_limit": 30_000_000.0, "rate": 0.10, "desc": "Trên 10 đến 30 triệu"},
                {"bracket": 3, "max_limit": 50_000_000.0, "rate": 0.20, "desc": "Trên 30 đến 50 triệu"},
                {"bracket": 4, "max_limit": 80_000_000.0, "rate": 0.30, "desc": "Trên 50 đến 80 triệu"},
                {"bracket": 5, "max_limit": float("inf"), "rate": 0.35, "desc": "Trên 80 triệu"},
            ]
        else:
            personal_deduction = 11_000_000.0
            dependent_deduction_per_person = 4_400_000.0
            # Biểu thuế 7 bậc hiện hành
            brackets = [
                {"bracket": 1, "max_limit": 5_000_000.0, "rate": 0.05, "desc": "Đến 5 triệu"},
                {"bracket": 2, "max_limit": 10_000_000.0, "rate": 0.10, "desc": "Trên 5 đến 10 triệu"},
                {"bracket": 3, "max_limit": 18_000_000.0, "rate": 0.15, "desc": "Trên 10 đến 18 triệu"},
                {"bracket": 4, "max_limit": 32_000_000.0, "rate": 0.20, "desc": "Trên 18 đến 32 triệu"},
                {"bracket": 5, "max_limit": 52_000_000.0, "rate": 0.25, "desc": "Trên 32 đến 52 triệu"},
                {"bracket": 6, "max_limit": 80_000_000.0, "rate": 0.30, "desc": "Trên 52 đến 80 triệu"},
                {"bracket": 7, "max_limit": float("inf"), "rate": 0.35, "desc": "Trên 80 triệu"},
            ]

        total_dependents_deduction = dependents_count * dependent_deduction_per_person
        total_deductions = personal_deduction + total_dependents_deduction + actual_insurance + other_deductions

        # 3. Thu nhập chịu thuế = Lương chính + OT - OT miễn thuế
        taxable_gross = monthly_salary + max(0.0, ot_salary - ot_exempt_amount)

        # 4. Thu nhập tính thuế (TNTT)
        assessable_income = max(0.0, taxable_gross - total_deductions)

        # 5. Tính chi tiết từng bậc thuế
        bracket_details = []
        total_tax = 0.0
        remaining_income = assessable_income
        prev_limit = 0.0

        for b in brackets:
            if remaining_income <= 0:
                break

            current_limit = b["max_limit"]
            bracket_span = current_limit - prev_limit

            amount_in_bracket = min(remaining_income, bracket_span)
            tax_in_bracket = amount_in_bracket * b["rate"]

            total_tax += tax_in_bracket
            remaining_income -= amount_in_bracket
            prev_limit = current_limit

            bracket_details.append({
                "bracket": b["bracket"],
                "range_desc": b["desc"],
                "taxable_amount": round(amount_in_bracket, 0),
                "tax_rate_percent": int(b["rate"] * 100),
                "tax_amount": round(tax_in_bracket, 0)
            })

        total_tax = round(total_tax, 0)
        total_income = monthly_salary + ot_salary
        net_income = round(total_income - actual_insurance - total_tax, 0)

        return {
            "tax_year": tax_year,
            "monthly_salary": monthly_salary,
            "ot_salary": ot_salary,
            "ot_exempt_amount": ot_exempt_amount,
            "total_income": total_income,
            "insurance_deduction": actual_insurance,
            "personal_deduction": personal_deduction,
            "dependents_count": dependents_count,
            "dependents_deduction": total_dependents_deduction,
            "other_deductions": other_deductions,
            "total_deductions": total_deductions,
            "assessable_income": round(assessable_income, 0),
            "bracket_details": bracket_details,
            "total_tax": total_tax,
            "net_income": net_income
        }

    @classmethod
    def parse_and_calculate_from_text(
        cls,
        text: str,
        default_year: int = 2026
    ) -> Optional[Dict[str, Any]]:
        """
        Tự động phân tích câu hỏi người dùng để trích xuất lương, người phụ thuộc, năm tính thuế,
        và trả về kết quả tính toán chi tiết nếu nhận diện được bài toán tính lương.
        """
        import re

        clean_text = text.lower()

        # 1. Nhận diện năm tính thuế (2024, 2025, 2026...)
        m_year = re.search(r"\b(202[0-9])\b", clean_text)
        tax_year = int(m_year.group(1)) if m_year else default_year

        # 2. Nhận diện lương / thu nhập
        salary = None

        # Mẫu 1: Số + triệu / tr / trieu (ví dụ: 80 triệu, 25.5tr, 30 trieu)
        m_mil = re.search(
            r"(?:lương|thu nhập|gross)?\s*(?:cơ bản|tháng)?\s*(?:là|khoảng|:)?\s*(\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|tr\b)",
            clean_text
        )
        if m_mil:
            num = float(m_mil.group(1).replace(",", "."))
            salary = num * 1_000_000

        # Mẫu 2: Số đầy đủ dạng 80.000.000 hoặc 80,000,000 hoặc 80000000
        if not salary:
            m_full = re.search(
                r"(?:lương|thu nhập|gross)\s*(?:cơ bản|tháng)?\s*(?:là|khoảng|:)?\s*(\d{1,3}(?:[.,]\d{3}){2,3}|\d{7,9})",
                clean_text
            )
            if m_full:
                raw_num = m_full.group(1).replace(".", "").replace(",", "")
                salary = float(raw_num)

        if not salary or salary <= 0:
            return None

        # 3. Nhận diện số người phụ thuộc
        dependents_count = 0
        if "chưa có người phụ thuộc" in clean_text or "không có người phụ thuộc" in clean_text or "độc thân" in clean_text:
            dependents_count = 0
        else:
            m_dep = re.search(r"(\d+)\s*(?:người phụ thuộc|nguoi phu thuoc|con nhỏ|con\b)", clean_text)
            if m_dep:
                dependents_count = int(m_dep.group(1))

        # 4. Nhận diện tiền làm thêm giờ (OT) nếu có
        ot_salary = 0.0
        ot_exempt = 0.0
        m_ot = re.search(r"(?:ot|làm thêm(?: giờ)?|lam them)\s*(?:là|khoảng|:)?\s*(\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|tr\b)", clean_text)
        if m_ot:
            ot_salary = float(m_ot.group(1).replace(",", ".")) * 1_000_000

        # Nhận diện phần OT cao hơn ban đêm được miễn
        m_ot_ex = re.search(r"(?:ban đêm|cao hơn|miễn thuế|mien thue)\s*(?:là|khoảng|:)?\s*(\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|tr\b)", clean_text)
        if m_ot_ex:
            ot_exempt = float(m_ot_ex.group(1).replace(",", ".")) * 1_000_000

        # 5. Nhận diện tiền bảo hiểm chỉ định cụ thể nếu có
        insurance_amount = None
        m_ins = re.search(r"(?:bảo hiểm|bhxh)\s*(?:là|khoảng|:)?\s*(\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|tr\b)", clean_text)
        if m_ins:
            insurance_amount = float(m_ins.group(1).replace(",", ".")) * 1_000_000

        return cls.calculate_pit(
            monthly_salary=salary,
            dependents_count=dependents_count,
            insurance_amount=insurance_amount,
            tax_year=tax_year,
            ot_salary=ot_salary,
            ot_exempt_amount=ot_exempt
        )

    @classmethod
    def format_calculation_for_prompt(cls, calc_result: Dict[str, Any]) -> str:
        """
        Định dạng kết quả tính toán thành chỉ dẫn bắt buộc nạp vào System Prompt cho AI.
        """
        lines = [
            "\n════════════════════════════════════════════════════════════════════════════════",
            "KẾT QUẢ TÍNH TOÁN CHUẨN XÁC TỪ CÔNG CỤ TÍNH THUẾ HỆ THỐNG TAXKEEP:",
            f"- Năm tính thuế áp dụng: {calc_result['tax_year']}",
            f"- Mức lương gross hàng tháng: {calc_result['monthly_salary']:,.0f} VND",
        ]
        if calc_result.get("ot_salary"):
            lines.append(f"- Tiền làm thêm giờ (OT): {calc_result['ot_salary']:,.0f} VND (Phần miễn thuế: {calc_result['ot_exempt_amount']:,.0f} VND)")
        lines.extend([
            f"- Tiền đóng bảo hiểm bắt buộc: {calc_result['insurance_deduction']:,.0f} VND",
            f"- Mức giảm trừ bản thân: {calc_result['personal_deduction']:,.0f} VND/tháng",
            f"- Số người phụ thuộc: {calc_result['dependents_count']} người (Giảm trừ: {calc_result['dependents_deduction']:,.0f} VND/tháng)",
            f"- Tổng các khoản giảm trừ: {calc_result['total_deductions']:,.0f} VND",
            f"- Thu nhập tính thuế (TNTT): {calc_result['assessable_income']:,.0f} VND",
            "- Chi tiết từng bậc thuế:"
        ])
        for b in calc_result["bracket_details"]:
            lines.append(f"  + Bậc {b['bracket']} ({b['range_desc']}): {b['taxable_amount']:,.0f} VND x {b['tax_rate_percent']}% = {b['tax_amount']:,.0f} VND")
        lines.extend([
            f"- TỔNG THUẾ TNCN PHẢI NỘP: {calc_result['total_tax']:,.0f} VND",
            f"- SỐ TIỀN THỰC NHẬN (NET): {calc_result['net_income']:,.0f} VND",
            "════════════════════════════════════════════════════════════════════════════════",
            "YÊU CẦU BẮT BUỘC DÀNH CHO AI:",
            "Bạn PHẢI sử dụng chính xác tuyệt đối các con số đã được tính toán ở trên để trình bày và giải thích chi tiết từng bước cho người dùng. TUYỆT ĐỐI KHÔNG tự ý tính lại hoặc đưa ra con số khác với kết quả chuẩn này!"
        ])
        return "\n".join(lines)
