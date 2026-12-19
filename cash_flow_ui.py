"""Plain explanations alongside annual cash flow facts."""
import pandas as pd
import plotly.express as px
import streamlit as st

from cash_flow import cash_flow_metrics, cash_flow_observations


def render_cash_flow(snapshot, year, money_metric):
    m = cash_flow_metrics(snapshot, year)
    st.subheader('3. Dòng tiền — tiền thực sự đi đâu?')
    st.caption('Báo cáo năm '+str(year)+' · cùng năm đang chọn · đơn vị hiển thị: tỷ đồng. '
               'Dương là thu ròng, âm là chi ròng; đây là số thu trừ chi, không phải tổng doanh số hay số dư tài khoản.')
    if all(m[k] is None for k in ('operating','investing','financing')):
        st.info('Chưa có ba dòng tiền chính cho năm này. Không thay bằng năm khác hoặc coi ô thiếu là 0.')
    for col, key, label in zip(st.columns(3), ['operating','investing','financing'],
                               ['Tiền kinh doanh thuần','Tiền đầu tư thuần','Tiền tài chính thuần']):
        col.metric(label+' · '+str(year), money_metric(m[key]))
    st.write('**Kinh doanh:** tiền thu/chi gắn với hoạt động thường ngày, như thu tiền khách hàng, '
             'trả nhà cung cấp và nhân viên. **Đầu tư:** mua/bán tài sản dài hạn hoặc các khoản đầu tư. '
             '**Tài chính:** huy động vốn, vay/trả nợ gốc và trả tiền cho chủ sở hữu, như cổ tức.')
    st.write('Tiền đầu tư âm có thể do mua máy móc hoặc đầu tư thêm, cần đọc chi tiết. '
             'Tiền tài chính dương có thể do vay hoặc phát hành vốn, không phải lợi nhuận mới tạo ra. '
             'Bảng rút gọn chưa cho biết nguyên nhân cụ thể của các số đang xem.')
    if m['issues']:
        st.warning('Dòng tiền không qua kiểm tra đối chiếu ở kỳ đã chọn. Chưa dùng để tính tỷ lệ hoặc kết luận xu hướng.')
    for text in cash_flow_observations(m):
        st.write(text)
    if m['company_type']=='regular':
        st.caption('So với LNST toàn doanh nghiệp cùng năm, không dùng riêng LNST cổ đông công ty mẹ. '
                   'Phạm vi hợp nhất/riêng chưa được xác minh độc lập; tỷ lệ chỉ là đối chiếu sơ bộ từ nguồn.')
    trend = []
    for y in range(int(year)-4, int(year)+1):
        past = cash_flow_metrics(snapshot, str(y))
        trend.append({'Năm':str(y), **{label:past[key]/1e9 if past[key] is not None else None
                     for key,label in [('operating','Kinh doanh'),('investing','Đầu tư'),('financing','Tài chính')]}})
    if any(row[label] is not None for row in trend for label in ('Kinh doanh','Đầu tư','Tài chính')):
        st.plotly_chart(px.bar(pd.DataFrame(trend), x='Năm', y=['Kinh doanh','Đầu tư','Tài chính'],
                              barmode='group', labels={'value':'Tỷ đồng','variable':'Dòng tiền'}), width='stretch')
        st.caption('Tối đa 5 năm đến năm đã chọn; khoảng trống là thiếu dữ liệu, không phải dòng tiền bằng 0. '
                   'Các cột là số nguồn; xem cảnh báo từng năm trong bảng đối chiếu bên dưới.')
    with st.expander('Vì sao có lãi mà chưa có tiền? — ví dụ cho người mới'):
        st.write('**Ví dụ giả định, không phải số liệu công ty đang xem:** cửa hàng bán hàng 100 triệu, '
                 'chi phí 80 triệu và đã trả bằng tiền, nhưng khách mới trả 60 triệu. '
                 'Nếu bỏ qua thuế và các khoản khác, lợi nhuận là 20 triệu, còn tiền kinh doanh là 60 − 80 = −20 triệu. '
                 '40 triệu chưa thu nằm ở khoản phải thu. Vì vậy báo lãi chưa chắc tiền mặt tăng ngay.')
        st.write('Chi phí khấu hao cũng làm lợi nhuận và tiền khác nhau: đó là cách phân bổ chi phí tài sản '
                 'qua nhiều kỳ, không nhất thiết là khoản tiền chi ngay trong năm. Ví dụ này chỉ minh họa, '
                 'không xác định nguyên nhân của doanh nghiệp đang chọn.')
    with st.expander('Đối chiếu tiền đầu kỳ, cuối kỳ và công thức'):
        labels={'opening':'Tiền và tương đương tiền đầu kỳ','operating':'Tiền kinh doanh thuần',
                'investing':'Tiền đầu tư thuần','financing':'Tiền tài chính thuần','net':'Lưu chuyển tiền thuần trong kỳ',
                'fx':'Ảnh hưởng tỷ giá','closing':'Tiền và tương đương tiền cuối kỳ'}
        st.dataframe(pd.DataFrame([{'Chỉ tiêu':label,'Giá trị (tỷ đồng)':m[k]/1e9 if m[k] is not None else None}
                                   for k,label in labels.items()]), hide_index=True,width='stretch')
        for label,key in [('Kinh doanh + đầu tư + tài chính = tiền thuần trong kỳ','flow_reconciles'),
                          ('Đầu kỳ + tiền thuần trong kỳ + tỷ giá = cuối kỳ','cash_reconciles')]:
            status={True:'Khớp trong sai số kiểm tra',False:'Không khớp',None:'Thiếu số để đối chiếu'}[m[key]]
            st.write(label+' → **'+status+'**.')
        st.caption('Sai số tối đa: 1 phần triệu của trị tuyệt đối lớn nhất trong phép tính, tối thiểu 1 đồng. '
                   'Thiếu ảnh hưởng tỷ giá thì không giả định bằng 0. Tiền và tương đương tiền không phải toàn bộ tài sản hay tiền sẵn để chia cổ tức.')
        if m['issues']:
            st.write('Chi tiết kiểm tra:')
            st.json(m['issues'])
        checks=[]
        for row in trend:
            past=cash_flow_metrics(snapshot,row['Năm'])
            checks.append({'Năm':row['Năm'],'Có cảnh báo đối chiếu':bool(past['issues']),
                           'Đủ 3 dòng tiền':all(past[k] is not None for k in ('operating','investing','financing'))})
        st.dataframe(pd.DataFrame(checks),hide_index=True,width='stretch')
    st.caption('Chưa tách chi đầu tư tài sản cố định (CAPEX), nên chưa tính dòng tiền tự do. '
               'Không lấy tiền kinh doanh + toàn bộ tiền đầu tư làm dòng tiền tự do; chưa dùng dòng tiền để đưa giá mục tiêu.')
    return m
