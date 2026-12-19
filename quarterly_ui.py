"""Quarterly statement viewer with explicit, evidence-backed period confirmation."""
import json

import pandas as pd
import streamlit as st

from quarterly import fetch_quarterly,quarter_periods,quarter_metrics,quarter_report,quarterly_metadata
from explanations import number


def render_quarterly(symbol,fetcher=fetch_quarterly):
    st.caption('Ba báo cáo gắn kỳ quý, tách khỏi dữ liệu năm. Số tiền hiển thị tỷ đồng; bảng/CSV gốc giữ đồng. '
               'Chưa suy quý riêng/lũy kế chỉ từ nhãn Q1/Q2/Q3/Q4.')
    if st.button('Tải báo cáo quý',disabled=not symbol,type='primary'):
        try:
            with st.status('Đang lấy các báo cáo quý…',expanded=True) as status:
                snapshot=fetcher(symbol,progress=st.write)
                if snapshot.symbol!=symbol: raise ValueError('Symbol mismatch')
                st.session_state['quarterly_snapshot']=snapshot
                status.update(label='Đã kết thúc tải báo cáo quý',state='complete',expanded=False)
            st.session_state.pop('quarterly_refresh_error',None)
        except Exception:
            st.session_state['quarterly_refresh_error']='Chưa tải được bản quý mới. Bản trước nếu có vẫn giữ nguyên mã/ngày tải.'
    if st.session_state.get('quarterly_refresh_error'): st.warning(st.session_state['quarterly_refresh_error'])
    snapshot=st.session_state.get('quarterly_snapshot')
    if snapshot is None:
        st.info('Bấm Tải báo cáo quý để xem '+symbol+'.' if symbol else 'Chọn doanh nghiệp rồi bấm Tải báo cáo quý. Phần này không cần nhập thêm key.')
        return
    st.caption(snapshot.symbol+' · FHSC / Finhay qua Vnstock · lấy về '+snapshot.fetched_at)
    if symbol and symbol!=snapshot.symbol:
        st.warning('Bản quý đang lưu thuộc '+snapshot.symbol+'. Bấm Tải báo cáo quý để xem '+symbol+'. Chưa hiển thị số của mã khác.')
        return
    for error in snapshot.errors.values(): st.warning(error)
    periods=quarter_periods(snapshot)
    if not periods:
        st.info('Chưa có kỳ quý đã kết thúc hợp lệ để hiển thị.')
        return
    period=st.selectbox('Kỳ quý',periods,key='quarterly_period')
    st.caption('Chọn mặc định kỳ mới nhất có trong các bảng; từng bảng có thể thiếu kỳ. Không dùng số của quý cũ để điền cho quý đang chọn.')
    for name,label in [('income','Kết quả kinh doanh'),('balance','Cân đối kế toán'),('cash_flow','Dòng tiền')]:
        frame=getattr(snapshot,name)
        latest=max(frame.report_period) if frame is not None and not frame.empty else 'chưa có'
        st.caption(label+' · kỳ gần nhất nguồn trả: '+latest)
    confirmations={}
    with st.expander('Xác nhận quý riêng/lũy kế sau khi đối chiếu báo cáo gốc'):
        st.write('Nguồn hiện chưa ghi nhãn cơ sở kỳ rõ ràng. Nếu chưa đối chiếu, giữ “Chưa xác minh”: '
                 'vẫn xem số nguồn nhưng chưa tính %. Chỉ chọn xác nhận sau khi kiểm tra các cột kỳ và cùng phạm vi hợp nhất/riêng trong báo cáo gốc.')
        q=pd.Period(period,freq='Q-DEC')
        required=[f'{year}-Q{n}' for year in (q.year-1,q.year) for n in range(1,q.quarter+1)]
        st.caption('Xác nhận dưới đây áp dụng cho các kỳ cần để cộng/trừ và so cùng kỳ: '+', '.join(required)+'. '
                   'Thiếu một kỳ vẫn giữ trống; một ghi chú xác nhận không bổ sung được số thiếu.')
        for name,title in [('income','Kết quả kinh doanh'),('cash_flow','Dòng tiền')]:
            key='quarter_confirm_'+snapshot.symbol+'_'+period+'_'+snapshot.fetched_at+'_'+name
            choice=st.selectbox(title+' — cách ghi số',['Chưa xác minh','Quý riêng','Lũy kế từ đầu năm'],key=key+'_basis')
            if choice!='Chưa xác minh':
                evidence=st.text_input(title+' — link hoặc ghi chú đối chiếu',key=key+'_evidence',max_chars=500)
                checked=st.checkbox('Tôi đã đối chiếu cơ sở kỳ và cùng phạm vi báo cáo cho '+title.lower()+' ở các kỳ nêu trên',key=key+'_checked')
                if checked and evidence.strip():
                    confirmations[name]={'basis':'quarter' if choice=='Quý riêng' else 'ytd',
                                         'evidence':evidence.strip(),'same_scope':True,'periods':required,'origin':'user_confirmation'}
                else:
                    st.info('Chưa áp dụng xác nhận: cần ghi nguồn/ghi chú và đánh dấu đã đối chiếu. Không nhập key hoặc thông tin tài khoản vào ghi chú.')
    mode=st.radio('Cách xem số phát sinh',['Số nguồn theo kỳ','Quy đổi quý riêng','Quy đổi lũy kế'],horizontal=True,key='quarterly_view')
    mode_key={'Số nguồn theo kỳ':'source','Quy đổi quý riêng':'quarter','Quy đổi lũy kế':'ytd'}[mode]
    try:
        metrics=quarter_metrics(snapshot,period,confirmations,mode_key)
        raw=quarter_metrics(snapshot,period)
    except ValueError as exc:
        st.error(str(exc))
        return
    basis_labels={'unknown':'Chưa xác minh quý riêng/lũy kế','quarter':'Quý riêng — theo xác nhận của bạn',
                  'ytd':'Lũy kế từ đầu năm — theo xác nhận của bạn'}
    st.subheader('Kết quả kinh doanh · '+period)
    st.info(basis_labels[metrics['income_basis']]+'. So cùng kỳ '+metrics['comparison_period']+'; chưa tự điều chỉnh thay đổi phạm vi hợp nhất.')
    for col,key,label in zip(st.columns(2),['revenue','profit'],[metrics['revenue_label'],'LNST toàn doanh nghiệp']):
        value=metrics[key]; growth=metrics[key+'_growth_pct']
        col.metric(label,'Chưa đủ cơ sở / dữ liệu' if value is None else number(value/1e9)+' tỷ đ',
                   number(growth,signed=True)+'% so '+metrics['comparison_period'] if growth is not None else None)
    if metrics['income_issues']: st.warning('Kỳ kết quả kinh doanh có cảnh báo kế toán; chưa tính tăng trưởng.')
    comparison=[]
    for key,label in [('revenue',metrics['revenue_label']),('profit','LNST toàn doanh nghiệp')]:
        display=lambda value:'Thiếu dữ liệu / cơ sở kỳ' if value is None else number(value/1e9)+' tỷ đồng'
        comparison.append({'Chỉ tiêu':label,period:display(metrics[key]),
                           metrics['comparison_period']:display(metrics['previous_'+key]),
                           'Thay đổi cùng kỳ':number(metrics[key+'_growth_pct'],signed=True)+'%' if metrics[key+'_growth_pct'] is not None else 'Chưa tính — cần đủ cơ sở kỳ và số liệu'})
    st.dataframe(pd.DataFrame(comparison),hide_index=True,width='stretch')
    if metrics['parent_profit'] is not None:
        st.caption('LNST thuộc cổ đông công ty mẹ: '+number(metrics['parent_profit']/1e9)+' tỷ đồng. Đây là phần riêng, không thay cho LNST toàn doanh nghiệp.')
    if metrics['company_type']=='bank': st.write('Ngân hàng dùng tổng thu nhập hoạt động, không dùng doanh thu bán hàng. Chưa chấm điểm nợ xấu/CAR hoặc chất lượng lợi nhuận từ các số tổng hợp.')
    st.subheader('Tài sản và nợ tại cuối '+period)
    for col,key,label in zip(st.columns(3),['assets','liabilities','equity'],['Tổng tài sản','Nợ phải trả','Vốn chủ']):
        col.metric(label,'Chưa có dữ liệu' if metrics[key] is None else number(metrics[key]/1e9)+' tỷ đ')
    st.caption('Số dư tại cuối kỳ, không phải số phát sinh hay lũy kế. Nợ phải trả không đồng nghĩa toàn bộ là nợ vay có lãi.')
    if metrics['balance_issues']: st.warning('Bảng cân đối kỳ này có cảnh báo đối chiếu; cần xem dòng gốc.')
    st.subheader('Dòng tiền gắn kỳ · '+period)
    st.info(basis_labels[metrics['cash_basis']]+'. Dương là thu ròng, âm là chi ròng; không so với lợi nhuận nếu hai phần chưa chắc cùng phạm vi kỳ.')
    for col,key,label in zip(st.columns(3),['operating','investing','financing'],['Kinh doanh thuần','Đầu tư thuần','Tài chính thuần']):
        value=metrics['cash'][key]
        col.metric(label,'Chưa đủ cơ sở / dữ liệu' if value is None else number(value/1e9)+' tỷ đ')
    if metrics['cash_issues']: st.warning('Dòng tiền nguồn có cảnh báo đối chiếu; không dùng để kết luận xu hướng.')
    with st.expander('Quý riêng và lũy kế khác nhau thế nào?'):
        st.write('**Ví dụ giả định:** doanh thu quý I là 100, quý II là 120, quý III là 130 thì riêng quý III là 130, '
                 'còn lũy kế 9 tháng là 350. Nếu báo cáo ghi lũy kế 9 tháng 350 và 6 tháng 220, quý III = 350 − 220 = 130. '
                 'Chỉ cộng/trừ khi đúng cơ sở kỳ, cùng phạm vi và đủ các quý cần thiết.')
        st.write('Bảng cân đối giống ảnh chụp ở cuối quý nên không cộng tài sản ba quý. Dòng tiền có thể khác cách ghi số của lợi nhuận; '
                 'cần xác minh từng bảng. Không lấy một quý nhân 4 để gọi là kết quả cả năm.')
    st.subheader('Tóm tắt quý dễ hiểu')
    text=quarter_report(snapshot.symbol,metrics)
    st.markdown(text)
    with st.expander('Đối chiếu các dòng và mốc nguồn quý'):
        st.write('Kiểm tra số nguồn dòng tiền: ba hoạt động = tiền thuần trong kỳ → '+str(raw['source_flow_ok'])+
                 '; đầu kỳ + tiền thuần + tỷ giá = cuối kỳ → '+str(raw['source_cash_ok'])+'. True = khớp trong sai số; None = thiếu số, không phải đã kiểm chứng.')
        for name,label in [('income','Kết quả kinh doanh'),('balance','Cân đối kế toán'),('cash_flow','Dòng tiền')]:
            frame=getattr(snapshot,name)
            if frame is not None:
                st.write('**'+label+' — số gốc theo đơn vị từng dòng**')
                st.dataframe(frame.loc[frame.report_period.isin([period,metrics['comparison_period']])],hide_index=True,width='stretch')
                st.download_button('Tải CSV quý '+label,frame.to_csv(index=False).encode('utf-8-sig'),
                                   file_name=f'{snapshot.symbol}-{name}-quy.csv',mime='text/csv',key='quarter_csv_'+name)
        st.json(quarterly_metadata(snapshot))
        st.markdown('[Quy ước kỳ và đơn vị Vnstock](https://www.vnstocks.com/docs/vnstock/v6/bao-cao-tai-chinh-fundamental)')
    st.download_button('Tải tóm tắt quý',text,file_name=snapshot.symbol+'-'+period+'-tom-tat.txt',mime='text/plain')
    st.download_button('Tải số liệu quý và căn cứ xác nhận',json.dumps(metrics,ensure_ascii=False,indent=2,allow_nan=False),
                       file_name=snapshot.symbol+'-'+period+'-so-lieu.json',mime='application/json')
