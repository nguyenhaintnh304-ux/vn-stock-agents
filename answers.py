"""Bounded stock questions answered from validated frames, never invented by an LLM."""
from dataclasses import dataclass
import re
import unicodedata

import pandas as pd
from data_quality import price_label
from market_data import price_basis_text
from explanations import plain_report


@dataclass(frozen=True)
class VerifiedAnswer:
    text: str
    supported: bool = True


def comparison_answer(records: list[dict]) -> str:
    return plain_report(records)


def answer_question(data: dict, records: list[dict], question: str) -> VerifiedAnswer:
    normalized = unicodedata.normalize("NFD", question.lower().replace("đ", "d"))
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    mentioned = set(re.findall(r"\b[A-Z]{3}\b", question))
    # Explicit ticker input remains explicit even if the user types it in lower case.
    mentioned.update(code.upper() for code in re.findall(r"\bma\s+([a-z]{3})\b", normalized))
    missing = mentioned - set(data)
    if missing:
        return VerifiedAnswer("Chưa tải dữ liệu cho mã " + ", ".join(sorted(missing)) +
                              ". Hãy chọn mã và tải dữ liệu trước.", False)
    selected = [symbol for symbol in data if re.search(rf"\b{symbol}\b", question, re.I)]
    selected = selected or list(data)
    if (re.search(r"\b(?:19|20)\d{2}\b|\b\d{4}[-/]\d{1,2}\b|\b\d{1,2}[/.-]\d{1,2}(?!\d)", normalized)
            or re.search(r"\b(?:q[1-4]|quy\s*[1-4])\b", normalized)
            or re.search(r"\b(hom nay|hien tai|lich su|tu truoc|moi thoi dai|tuan|thang|nam|du bao|se tang|nen mua)\b", normalized)):
        return VerifiedAnswer(
            "Bản hiện tại trả lời trong đúng khoảng dữ liệu đã tải, chưa lọc mốc thời gian "
            "riêng trong câu hỏi hoặc dự báo. Hãy chọn khoảng ngày ở phần chọn dữ liệu, tải lại và hỏi lại "
            "giá cao nhất/thấp nhất trong kỳ đã chọn.", False)
    highest = "cao nhat" in normalized
    lowest = "thap nhat" in normalized
    if 'khoi luong' in normalized or 'volume' in normalized:
        lines = ['Khối lượng do Python tính trên các phiên đã tải của từng mã:']
        for symbol in selected:
            frame = data[symbol].frame
            peak = frame.volume.max()
            days = ', '.join(pd.to_datetime(frame.loc[frame.volume.eq(peak), 'date']).dt.strftime('%Y-%m-%d'))
            lines.append(f"- **{symbol}** ({pd.Timestamp(frame.date.min()).date()} → "
                         f"{pd.Timestamp(frame.date.max()).date()}, {len(frame)} phiên): "
                         f"tổng **{frame.volume.sum():.10g}**; trung bình/phiên **{frame.volume.mean():.10g}**; "
                         f"cao nhất/phiên **{peak:.10g}**, ngày **{days}**; đơn vị: "
                         f"{'cổ phiếu' if frame.attrs.get('volume_unit') == 'shares' else 'khối lượng nguồn chưa xác minh'}.")
        if any(data[s].frame.attrs.get('volume_unit') != 'shares' for s in selected):
            lines.append('Chưa xác nhận đơn vị khối lượng; không tự quy đổi thành cổ phiếu/lô.')
        return VerifiedAnswer('\n\n'.join(lines))
    if highest or lowest:
        closing = "dong cua" in normalized
        lines = ["Kết quả do Python tính trực tiếp từ dữ liệu FHSC đã tải; chỉ áp dụng trong khoảng dưới đây."]
        for symbol in selected:
            item = data[symbol]
            frame = item.frame
            for is_high in ([True, False] if highest and lowest else [highest]):
                column = "close" if closing else ("high" if is_high else "low")
                value = frame[column].max() if is_high else frame[column].min()
                dates = frame.loc[frame[column].eq(value), "date"]
                days = ", ".join(pd.to_datetime(dates).dt.strftime("%Y-%m-%d"))
                label = ("Giá đóng cửa" if closing else "Giá trong phiên") + (" cao nhất" if is_high else " thấp nhất")
                lines.append(
                    f"- **{symbol}** — {label} (cột `{column}`): **{price_label(value, frame)}**; "
                    f"phiên đạt mức này: **{days}**. "
                    f"Phạm vi: {pd.Timestamp(frame.date.min()).date()} → "
                    f"{pd.Timestamp(frame.date.max()).date()}, {len(frame)} phiên được trả về."
                )
            lines.append(f"Cơ sở giá {symbol}: {price_basis_text(frame.attrs)}")
        if any(data[s].frame.attrs.get('price_unit') != 'thousand_vnd' for s in selected):
            lines.append('Chưa xác nhận hệ số đơn vị giá; chưa quy đổi thành đồng/cổ phiếu.')
        lines.append('Đây là cực trị của chuỗi giá nguồn trong kỳ đã tải, '
                     'không phải đỉnh/đáy toàn bộ lịch sử hay giá gốc thực tế của phiên nếu chuỗi đã điều chỉnh.')
        return VerifiedAnswer("\n\n".join(lines))
    if (any(term in normalized for term in ("so sanh", "bien dong", "dao dong", "sut giam", "drawdown", "thay doi gia"))
            or ('giai thich' in normalized and 'chi so' in normalized)):
        return VerifiedAnswer(comparison_answer([row for row in records if row['symbol'] in selected]))
    return VerifiedAnswer(
        "Chưa hỗ trợ câu hỏi này. Hiện có thể hỏi giá cao nhất/thấp nhất (hoặc giá đóng cửa "
        "cao nhất/thấp nhất), so sánh thay đổi giá, biến động và sụt giảm tối đa trong kỳ đã tải. "
        "Không tạo số liệu thay thế.", False)
