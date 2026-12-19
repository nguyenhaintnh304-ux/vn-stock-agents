"""Plain Vietnamese explanations generated only from verified historical metrics."""
import math

import pandas as pd

from analysis import clean_prices


def number(value: float, decimals: int = 2, signed: bool = False) -> str:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('Chỉ số không hữu hạn; chưa thể giải thích.')
    if round(value, decimals) == 0:
        value = 0.0
    formatted = format(value, f'{"+" if signed else ""},.{decimals}f')
    return formatted.replace(',', '_').replace('.', ',').replace('_', '.')


def explain_metrics(row: dict) -> dict[str, str]:
    change, volatility, drawdown = [float(row[key]) for key in (
        'price_return_pct', 'daily_volatility_pct', 'max_drawdown_pct')]
    if not all(math.isfinite(value) for value in (change, volatility, drawdown)):
        raise ValueError('Chưa có đủ chỉ số hợp lệ để giải thích.')
    if change <= -100 or volatility < 0 or not -100 < drawdown <= 0:
        raise ValueError('Chỉ số nằm ngoài miền hợp lệ của chuỗi giá dương.')
    if abs(change) < 1e-12:
        movement = 'Giá đóng cửa cuối kỳ bằng giá đóng cửa đầu kỳ.'
    elif abs(change) < .005:
        movement = 'Giá đóng cửa đầu và cuối kỳ gần như không đổi (chênh lệch nhỏ hơn 0,01%).'
    else:
        movement = f"Giá đóng cửa cuối kỳ {'cao' if change > 0 else 'thấp'} hơn đầu kỳ {number(abs(change))}%."
    change_text = (movement + f" Nếu lấy giá đầu kỳ làm mốc 100 điểm, cuối kỳ còn {number(100 + change)} điểm. "
                   'Con số này so đầu kỳ với cuối kỳ, không nói giá đã đi lên hay đi xuống đều trong suốt kỳ.')
    if volatility < .005:
        volatility_text = ('Các tỷ lệ thay đổi giá giữa hai phiên liên tiếp trong bảng gần như bằng nhau. '
                           'Giá vẫn có thể tăng đều hoặc giảm đều; chỉ số gần 0 không có nghĩa giá đứng yên.')
    else:
        volatility_text = (f"Mức dao động giữa các phiên là {number(volatility)}%. "
                           'Nó đo mức độ khác nhau giữa các tỷ lệ tăng/giảm qua các phiên trong bảng. '
                           'Khi so cùng khoảng ngày và cùng tập phiên, số lớn hơn thể hiện các mức tăng/giảm phân tán hơn.')
    volatility_text += (' Đây không phải mức lãi mỗi phiên, không phải giới hạn giá có thể tăng/giảm '
                        'và không dự báo phiên tiếp theo.')
    if abs(drawdown) < 1e-12:
        drawdown_text = ('Không ghi nhận giá đóng cửa giảm xuống dưới đỉnh trước đó trong các phiên đang so sánh. '
                         'Điều này không có nghĩa cổ phiếu sẽ không giảm trong tương lai.')
    else:
        drawdown_text = (f"Trong kỳ, chuỗi giá đóng cửa đã có một nhịp giảm sâu nhất {number(abs(drawdown))}% "
                         'tính từ một đỉnh đã xuất hiện trước đó đến một đáy sau nó. '
                         f"Nếu đỉnh ấy là 100 điểm, đáy tương ứng là {number(100 + drawdown)} điểm. "
                         'Đỉnh này không nhất thiết là giá đầu kỳ; không phải mức lỗ từ lúc bạn mua.')
    return {'change': change_text, 'volatility': volatility_text, 'drawdown': drawdown_text}


def money_example(row: dict, amount: float) -> dict:
    amount = float(amount)
    if not math.isfinite(amount) or amount <= 0:
        raise ValueError('Mốc tiền minh họa phải dương và hữu hạn.')
    explain_metrics(row)  # Validate the same domain as the visible explanations.
    end = amount * (1 + float(row['price_return_pct']) / 100)
    trough = amount * (1 + float(row['max_drawdown_pct']) / 100)
    return {'amount': amount, 'end_amount': end, 'change_amount': end - amount, 'trough_amount': trough}


def drawdown_episode(frame: pd.DataFrame, common_dates) -> dict:
    close = clean_prices(frame)['close'].reindex(common_dates)
    if close.isna().any() or len(close) < 3:
        raise ValueError('Chưa đủ phiên chung để xác định nhịp giảm.')
    drawdowns = close / close.cummax() - 1
    trough_date = drawdowns.idxmin()
    peak_date = close.loc[:trough_date].idxmax()
    return {'peak_date':str(pd.Timestamp(peak_date).date()),
            'trough_date':str(pd.Timestamp(trough_date).date()),
            'drop_pct':float(drawdowns.loc[trough_date] * 100)}


def plain_report(records: list[dict]) -> str:
    lines = ['**Đọc kết quả bằng ngôn ngữ đơn giản**',
             'Các chỉ số dùng giá đóng cửa trên những phiên có dữ liệu chung giữa các mã.']
    for row in records:
        explanations = explain_metrics(row)
        lines.append(f"### {row['symbol']} · {row['start']} → {row['end']} · {row['sessions']} phiên")
        lines.extend([
            f"- **Tăng/giảm cả kỳ: {number(row['price_return_pct'], signed=True)}%.** {explanations['change']}",
            f"- **Mức dao động giữa các phiên: {number(row['daily_volatility_pct'])}%.** {explanations['volatility']}",
            f"- **Nhịp giảm sâu nhất từ đỉnh: {number(row['max_drawdown_pct'])}%.** {explanations['drawdown']}",
        ])
    lines.append('Giá lịch sử có thể đã được điều chỉnh. Các tỷ lệ mô tả chuỗi giá nguồn trong kỳ; '
                 'không phải tổng lợi nhuận gồm cổ tức hoặc lãi/lỗ thực tế của tài khoản. '
                 'Mức dao động dùng độ lệch chuẩn mẫu, chưa quy đổi theo năm; '
                 'nếu bảng thiếu phiên thì khoảng giữa hai dòng không nhất thiết là một ngày giao dịch.')
    return '\n\n'.join(lines)
