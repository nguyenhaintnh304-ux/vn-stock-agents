"""Annual public cash flows: preserve signs, periods and missing values."""
from business import item_value, period_identity_failures

ITEMS = {
    'operating': 'CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES',
    'investing': 'CF_NET_CASH_FLOWS_FROM_INVESTING_ACTIVITIES',
    'financing': 'CF_NET_CASH_FLOWS_FROM_FINANCING_ACTIVITIES',
    'net': 'CF_NET_CASH_FLOWS_DURING_THE_PERIOD',
    'opening': 'CF_CASH_AND_CASH_EQUIVALENTS_AT_BEGINNING_OF_PERIOD',
    'fx': 'CF_EFFECT_OF_FOREIGN_EXCHANGE_DIFFERENCES',
    'closing': 'CF_CASH_AND_CASH_EQUIVALENTS_AT_END_OF_PERIOD',
}


def reconciles(parts, total):
    if total is None or any(v is None for v in parts):
        return None
    tolerance = max(1., max(abs(v) for v in [*parts, total]) * 1e-6)
    return abs(sum(parts) - total) <= tolerance


def cash_flow_metrics(snapshot, year):
    year = str(year)
    frame = snapshot.cash_flow
    frames = [f for f in (snapshot.income, snapshot.balance, frame) if f is not None]
    kinds = {f.attrs.get('company_type') for f in frames}
    if len(kinds) > 1:
        raise ValueError('Các báo cáo dùng mẫu biểu khác nhau; chưa ghép dòng tiền.')
    kind = next(iter(kinds), 'unknown')
    result = {'year': year, 'company_type': kind,
              **{key: item_value(frame, year, code) for key, code in ITEMS.items()}}
    issues = list(period_identity_failures(frame, year))
    flow_ok = reconciles([result[k] for k in ('operating', 'investing', 'financing')], result['net'])
    cash_ok = reconciles([result[k] for k in ('opening', 'net', 'fx')], result['closing'])
    if flow_ok is False:
        issues.append('Ba dòng tiền không khớp lưu chuyển tiền thuần trong kỳ.')
    if cash_ok is False:
        issues.append('Tiền đầu kỳ + tiền thuần + ảnh hưởng tỷ giá không khớp tiền cuối kỳ.')
    profit = item_value(snapshot.income, year, 'IS_NET_PROFIT_AFTER_TAX')
    income_issues = period_identity_failures(snapshot.income, year)
    # Explicit scope conflicts block comparison. Absent scope remains unverified in the UI.
    income_scope = None if snapshot.income is None else snapshot.income.attrs.get('scope')
    cash_scope = None if frame is None else frame.attrs.get('scope')
    scope_conflict = bool(income_scope and cash_scope and income_scope != cash_scope)
    comparable = not issues and not income_issues and not scope_conflict
    ratio = None
    if kind == 'regular' and comparable and profit is not None and profit > 0 and result['operating'] is not None:
        ratio = result['operating'] / profit
    negative_years = []
    if kind == 'regular':
        for y in range(int(year), int(year) - 3, -1):
            value = item_value(frame, str(y), ITEMS['operating'])
            if value is None or value >= 0 or period_identity_failures(frame, str(y)):
                break
            # Also exclude periods failing our own reconciliation.
            checks = {k: item_value(frame, str(y), code) for k, code in ITEMS.items()}
            if reconciles([checks[k] for k in ('operating','investing','financing')], checks['net']) is False:
                break
            if reconciles([checks[k] for k in ('opening','net','fx')], checks['closing']) is False:
                break
            negative_years.append(str(y))
    result.update(profit=profit, issues=issues, flow_reconciles=flow_ok, cash_reconciles=cash_ok,
                  profit_comparable=comparable, scope_conflict=scope_conflict,
                  operating_profit_ratio=ratio, negative_operating_years=negative_years)
    return result


def cash_flow_observations(metrics):
    m = metrics
    if m['issues']:
        return ['Dòng tiền kỳ này có cảnh báo đối chiếu. Giữ số nguồn để kiểm tra, chưa suy luận từ dấu hoặc tỷ lệ.']
    if m['company_type'] != 'regular':
        return ['Với ngân hàng, chứng khoán hoặc bảo hiểm, nghiệp vụ tài chính làm cấu trúc dòng tiền khác doanh nghiệp sản xuất. '
                'Không dùng tỷ lệ tiền kinh doanh/lợi nhuận hoặc dấu âm/dương để chấm chất lượng lợi nhuận theo ngưỡng chung.']
    observations = []
    operating, profit = m['operating'], m['profit']
    if m['scope_conflict']:
        observations.append('Phạm vi báo cáo lợi nhuận và dòng tiền khác nhau; chưa so sánh hai số.')
    elif operating is not None and profit is not None and m['profit_comparable']:
        if profit > 0 and operating < 0:
            observations.append('Doanh nghiệp báo lãi nhưng hoạt động kinh doanh chi tiền ròng trong năm. '
                                'Cần xem khoản phải thu, hàng tồn kho và phải trả trong báo cáo chi tiết; chưa xác định nguyên nhân từ bảng rút gọn.')
        elif profit > 0 and operating >= 0:
            observations.append('Doanh nghiệp có lãi và hoạt động kinh doanh không chi tiền ròng trong năm. '
                                'Hai số khác nhau do thời điểm thu/chi và các khoản kế toán; không phải toàn bộ tiền này có thể chia cổ tức.')
        elif profit <= 0:
            observations.append('Lợi nhuận không dương: không tính tiền kinh doanh/lợi nhuận để tránh tỷ lệ gây hiểu nhầm. '
                                'Đọc riêng mức lãi/lỗ và dòng tiền; tiền kinh doanh dương cũng chưa chứng minh doanh nghiệp đã có lãi.')
    if m['operating_profit_ratio'] is not None:
        from explanations import number
        observations.append('Tiền kinh doanh thuần / LNST cùng năm = '+number(m['operating_profit_ratio'])+
                            ' lần. Đây là phép so hai tổng số, không phải phần lợi nhuận đã thu được bằng tiền và không phải điểm tốt/xấu.')
    if len(m['negative_operating_years']) >= 2:
        observations.append('Tiền kinh doanh thuần âm liên tiếp trong các năm có đủ số: '+
                            ', '.join(reversed(m['negative_operating_years']))+
                            '. Nên đọc thêm báo cáo chi tiết; không tự kết luận mất khả năng thanh toán.')
    return observations


def cash_flow_plain_report(metrics):
    from explanations import number
    amount = lambda value: 'chưa có số liệu' if value is None else number(value / 1e9) + ' tỷ đồng'
    lines = [f"**Dòng tiền năm {metrics['year']}** (dấu dương: thu ròng; âm: chi ròng):",
             '- Kinh doanh: **'+amount(metrics['operating'])+'**; đầu tư: **'+amount(metrics['investing'])+
             '**; tài chính: **'+amount(metrics['financing'])+'**.',
             '- Tiền và tương đương tiền đầu kỳ: **'+amount(metrics['opening'])+
             '**; cuối kỳ: **'+amount(metrics['closing'])+'**.']
    lines.extend(cash_flow_observations(metrics))
    lines.append('Lợi nhuận khác dòng tiền. Tiền đầu tư âm chưa chắc xấu, tiền tài chính dương chưa chắc tốt. '
                 'Chưa tách CAPEX nên không tính dòng tiền tự do từ tổng tiền đầu tư. '
                 'Phạm vi hợp nhất/riêng và kiểm toán chưa được xác minh độc lập.')
    return '\n\n'.join(lines)
