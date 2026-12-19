"""Beginner-facing public company reports; no access to private portfolio data."""
import json
import math

import pandas as pd
import plotly.express as px
import streamlit as st

from business import fetch_business, report_years, year_metrics, year_growth, pe_scenarios, statement_metadata, business_facts, business_plain_report
from catalog import load_catalog,search_companies
from explanations import number


def money_metric(value):
    return 'Chưa có dữ liệu' if value is None else number(value/1_000_000_000)+' tỷ đ'


def multiple(value):
    return 'Chưa có chỉ số dương' if value is None or pd.isna(value) or value<=0 else number(value)+' lần'


def render_business_page(fetcher=fetch_business,ai_ready=False,symbol=None):
    fixed_symbol=symbol
    st.header('Phân tích doanh nghiệp')
    st.write('Xem doanh nghiệp tạo ra bao nhiêu thu nhập, giữ lại bao nhiêu lợi nhuận, '
             'có những nghĩa vụ nợ nào và thị trường đang định giá ra sao.')
    if symbol is None:
        try:
            if 'company_catalog' not in st.session_state:
                st.session_state['company_catalog']=load_catalog()
            companies=st.session_state['company_catalog'].companies
        except ValueError:
            companies={}
        if companies:
            search=st.text_input('Tìm tên doanh nghiệp hoặc mã',key='business_search',placeholder='Ví dụ: FPT, quân đội')
            symbol=st.selectbox('Doanh nghiệp',search_companies(companies,search),index=None,
                                format_func=lambda s:f'{s} — {companies[s]}',placeholder='Chọn một công ty',key='business_symbol')
        else:
            symbol=st.text_input('Mã doanh nghiệp (3 chữ)',max_chars=3,key='business_manual').strip().upper()
    frequency=st.radio('Loại kỳ báo cáo',['Báo cáo năm','Báo cáo quý'],horizontal=True,key='business_frequency')
    if frequency=='Báo cáo quý':
        from quarterly_ui import render_quarterly
        render_quarterly(symbol)
        return
    st.caption('Bản này xem báo cáo năm. Báo cáo tài chính, bảng định giá và bảng giá có thể có các mốc thời gian khác nhau.')
    if st.button('Tải báo cáo doanh nghiệp',disabled=not symbol,type='primary'):
        st.session_state.pop('business_snapshot',None)
        st.session_state.pop('business_agent_report',None)
        with st.status('Đang lấy dữ liệu doanh nghiệp từ FHSC…',expanded=True) as status:
            snapshot=fetcher(symbol,progress=st.write)
            st.session_state['business_snapshot']=snapshot
            status.update(label='Đã kết thúc tải dữ liệu doanh nghiệp',state='complete',expanded=False)
    snapshot=st.session_state.get('business_snapshot')
    if snapshot is None:
        st.info(('Bấm Tải báo cáo doanh nghiệp để xem số liệu của '+fixed_symbol+'.') if fixed_symbol else
                'Chọn doanh nghiệp rồi bấm tải báo cáo. Phần này dùng dữ liệu công khai, không đọc danh mục cá nhân.')
        return
    if fixed_symbol and snapshot.symbol!=fixed_symbol:
        st.info('Chưa có báo cáo năm của '+fixed_symbol+' trong phiên. Bấm Tải báo cáo doanh nghiệp để xem đúng mã.')
        return
    st.caption(f'Đang xem {snapshot.symbol} · nguồn FHSC / Finhay qua Vnstock · lấy về {snapshot.fetched_at}')
    if symbol and symbol!=snapshot.symbol:
        st.info('Bạn đã đổi doanh nghiệp. Bấm tải báo cáo để áp dụng; các số bên dưới vẫn thuộc '+snapshot.symbol+'.')
    for message in snapshot.errors.values():
        st.warning(message)
    years=report_years(snapshot)
    selected=None
    report_lines=[f'Phân tích dữ liệu nguồn: {snapshot.symbol}',f'Tải về: {snapshot.fetched_at}; nguồn FHSC / Finhay.']
    if years:
        year=st.selectbox('Năm báo cáo',years,key='business_year')
        try:
            selected=year_metrics(snapshot,year)
            previous=year_metrics(snapshot,str(int(year)-1))
        except ValueError as exc:
            st.error(str(exc))
            return
        kind=selected['company_type']
        kinds={'regular':'Doanh nghiệp phi tài chính','bank':'Ngân hàng','securities':'Công ty chứng khoán','insurance':'Doanh nghiệp bảo hiểm'}
        st.caption(f"Mẫu biểu nguồn: {kinds.get(kind,'Chưa xác nhận')}. Các giá trị tiền trên màn hình quy đổi sang tỷ đồng; "
                   'bảng gốc/CSV vẫn là đồng. Phạm vi riêng/hợp nhất và ngày kiểm toán chưa được xác minh độc lập.')
        if selected['issues']:
            st.warning('Nguồn có số liệu không khớp kiểm tra kế toán ở kỳ đã chọn. Giữ số gốc để đối chiếu; '
                       'tạm không tính tăng trưởng và các tỷ lệ suy ra từ kỳ này.')
        st.subheader('1. Doanh nghiệp kiếm được bao nhiêu?')
        cols=st.columns(2)
        for col,field,label in [(cols[0],'revenue',selected['revenue_label']),(cols[1],'profit','Lợi nhuận sau thuế — toàn doanh nghiệp')]:
            growth,note=year_growth(selected[field],previous[field])
            if selected['issues'] or previous['issues']:
                growth=None
                note='Chưa tính tăng trưởng do có cảnh báo đối chiếu kế toán.'
            col.metric(label+' · '+year,money_metric(selected[field]),number(growth,signed=True)+'% so với '+str(int(year)-1) if growth is not None else None)
            col.caption(note)
        if kind=='bank':
            st.write('**Ngân hàng:** dùng tổng thu nhập hoạt động thay cho doanh thu bán hàng. '
                     'Đây là tổng các nguồn thu nhập hoạt động theo mẫu ngân hàng, không phải tổng tiền khách hàng gửi vào.')
        elif kind!='regular':
            st.info('Chỉ tiêu doanh thu cho mẫu chứng khoán/bảo hiểm chưa được ánh xạ trong bản đầu; không tự thay bằng một dòng thu nhập khác.')
        else:
            st.write('**Doanh thu thuần** là số bán hàng/dịch vụ sau các khoản giảm trừ. '
                     '**Lợi nhuận sau thuế** là phần còn lại sau chi phí và thuế; doanh thu tăng chưa chắc lợi nhuận tăng. '
                     'Lợi nhuận kế toán không đồng nghĩa dòng tiền thực thu.')
        if selected['parent_profit'] is not None:
            st.caption('Trong LNST trên, phần thuộc cổ đông công ty mẹ: '+money_metric(selected['parent_profit'])+'. '
                       'Không đồng nhất lợi nhuận toàn doanh nghiệp với phần thuộc cổ đông công ty mẹ.')
        if selected['net_margin_pct'] is not None:
            st.write(f"LNST/doanh thu thuần: **{number(selected['net_margin_pct'])}%** — cứ 100 đồng doanh thu thuần, "
                     f"số LNST tương ứng là {number(selected['net_margin_pct'])} đồng trong kỳ này. Đây là tỷ lệ của báo cáo, không phải lợi suất cổ phiếu.")
        trend=[]
        for past in reversed([y for y in years if int(y)<=int(year)][:5]):
            row=year_metrics(snapshot,past)
            trend.append({'Năm':past,selected['revenue_label']:row['revenue']/1e9 if row['revenue'] is not None else None,
                          'Lợi nhuận sau thuế':row['profit']/1e9 if row['profit'] is not None else None})
        if trend:
            st.plotly_chart(px.bar(pd.DataFrame(trend),x='Năm',y=[selected['revenue_label'],'Lợi nhuận sau thuế'],
                                   barmode='group',labels={'value':'Tỷ đồng','variable':'Chỉ tiêu'}),width='stretch')
        st.subheader('2. Tài sản và nghĩa vụ nợ tại kỳ báo cáo')
        for col,key,label in zip(st.columns(3),['assets','liabilities','equity'],['Tổng tài sản','Tổng nợ phải trả','Vốn chủ sở hữu']):
            col.metric(label+' · '+year,money_metric(selected[key]))
        st.write('Nợ phải trả gồm nhiều nghĩa vụ như phải trả nhà cung cấp, thuế, khoản vay… '
                 '**Không đồng nghĩa toàn bộ là nợ vay có lãi.** Tài sản/nợ/vốn chủ là số tại thời điểm lập bảng cân đối, '
                 'còn doanh thu/lợi nhuận là số phát sinh trong cả kỳ.')
        if selected['liabilities_assets_pct'] is not None:
            st.write(f"Nợ phải trả / tài sản: **{number(selected['liabilities_assets_pct'])}%**, tính từ hai dòng cùng năm. "
                     'Tỷ lệ này mô tả cơ cấu nguồn vốn; không tự kết luận doanh nghiệp an toàn hay nguy hiểm.')
        if kind=='bank':
            st.write('**Với ngân hàng**, tiền gửi khách hàng là một phần quan trọng của nợ phải trả. '
                     'Không áp ngưỡng nợ của doanh nghiệp sản xuất để chấm điểm ngân hàng.')
            st.metric('Tiền gửi khách hàng · '+year,money_metric(selected['deposits']))
            st.caption('Chưa có công cụ đánh giá nợ xấu, dự phòng, CAR hoặc thanh khoản ngân hàng trong bản này.')
        else:
            st.caption('Chưa tách riêng nợ vay ngắn/dài hạn nếu bộ chỉ tiêu nguồn không có dòng chi tiết; không lấy tổng nợ phải trả thay cho nợ vay.')
        for label,key in [(selected['revenue_label'],'revenue'),('LNST toàn doanh nghiệp','profit'),('Tổng tài sản','assets'),('Tổng nợ phải trả','liabilities'),('Vốn chủ sở hữu','equity')]:
            report_lines.append(f'{year} | {label}: {money_metric(selected[key])}')
        from cash_flow_ui import render_cash_flow
        render_cash_flow(snapshot,year,money_metric)
    else:
        st.warning('Chưa có báo cáo năm hợp lệ để phân tích doanh thu/lợi nhuận/nợ. Bảng định giá (nếu có) vẫn hiển thị riêng.')

    st.subheader('4. Định giá cổ phiếu — chỉ số do nguồn cung cấp')
    if snapshot.summary is not None:
        row=snapshot.summary.iloc[0]
        basis=snapshot.summary.attrs.get('column_basis',{})
        pe,pb=row['pe'],row['pb']
        pe_col,pb_col=st.columns(2)
        pe_col.metric('P/E theo bảng tổng quan',multiple(pe))
        pb_col.metric('P/B theo bảng tổng quan',multiple(pb))
        st.write('**P/E** so giá cổ phiếu với lợi nhuận trên mỗi cổ phiếu; không phải số năm chắc chắn thu hồi vốn. '
                 '**P/B** so giá với giá trị sổ sách trên mỗi cổ phiếu; giá trị sổ sách không phải tiền mặt có thể nhận ngay.')
        st.caption('Cơ sở P/E: '+('giá hiện tại / EPS trượt 12 tháng (TTM) theo nhãn nguồn' if basis.get('pe')=='current_price_trailing_12m' else 'nguồn chưa ghi rõ')+'. '
                   'Cơ sở P/B: '+('giá hiện tại / sổ sách gần nhất theo nhãn nguồn' if basis.get('pb')=='current_price_latest_book' else 'nguồn chưa ghi rõ')+'.')
        st.info('Các P/E/P/B trên là ảnh chụp bảng tổng quan lúc tải, không phải định giá lịch sử của năm báo cáo đã chọn. '
                'Nguồn chưa ghi rõ thời điểm giá dùng trong từng tỷ số. Không nhân P/E TTM với EPS báo cáo năm để suy ngược giá.')
        st.caption('P/E/P/B thấp không tự chứng minh cổ phiếu rẻ. Chỉ số không dương hoặc thiếu được ghi rõ, không gán bằng 0 để diễn giải.')
        report_lines.extend(['P/E nguồn: '+multiple(pe),'P/B nguồn: '+multiple(pb),
                             'P/E/P/B không gắn với năm báo cáo đang chọn; cơ sở kỳ theo nhãn nguồn: '+str(basis)])
    else:
        st.info('Chưa có bảng P/E/P/B đã kiểm chứng; không tự ước tính từ dữ liệu thiếu.')
    if snapshot.quote:
        st.caption(f"Giá bảng giá lấy riêng: {number(float(snapshot.quote['price_vnd']))} đồng/cổ phiếu · "
                   f"thời điểm nguồn {snapshot.quote['observed_at']}. Không khẳng định đây là đúng giá nguồn dùng tính P/E/P/B.")

    with st.expander('Thử công thức EPS năm × P/E giả định'):
        if selected is None or selected['eps'] is None or selected['eps']<=0 or selected['issues']:
            st.info('Chưa có EPS cơ bản năm dương đã qua kiểm tra cho năm này. Không tạo giá tham chiếu P/E.')
        else:
            st.write(f"EPS cơ bản năm {selected['year']} từ báo cáo: **{number(selected['eps'])} đồng/cổ phiếu**. "
                     'Đây là EPS của năm đã chọn, không phải dự báo EPS hay EPS TTM của bảng tổng quan.')
            multiples=[]
            for i,col in enumerate(st.columns(3),1):
                p=col.number_input(f'P/E giả định {i} (lần)',min_value=.1,max_value=200.0,value=None,step=.5,key=f'business_pe_{i}')
                if p is not None:
                    multiples.append(p)
            if multiples:
                st.dataframe(pd.DataFrame(pe_scenarios(selected['eps'],multiples)),hide_index=True,width='stretch')
            st.caption('Các P/E do bạn tự nhập, không phải mức đề xuất. Kết quả chỉ minh họa EPS × bội số; '
                       'không phải giá mục tiêu, cam kết tăng giá hay khuyến nghị mua/bán. Chưa xác minh EPS lịch sử '
                       'và giá hiện tại có cùng cơ sở số cổ phiếu sau chia tách; không tính phần trăm tăng giá tiềm năng.')
    with st.expander('Đối chiếu dòng báo cáo và nguồn dữ liệu'):
        for name,label,frame in [('income','Kết quả kinh doanh',snapshot.income),('balance','Cân đối kế toán',snapshot.balance),('cash_flow','Lưu chuyển tiền tệ',snapshot.cash_flow)]:
            if frame is not None:
                st.write('**'+label+' — số gốc theo đơn vị từng dòng**')
                shown=frame.loc[frame.report_period.eq(selected['year'])] if selected else frame
                st.dataframe(shown,hide_index=True,width='stretch')
                st.json(statement_metadata(frame))
                st.download_button('Tải CSV '+label,frame.to_csv(index=False).encode('utf-8-sig'),
                                   file_name=f'{snapshot.symbol}-{name}-don-vi-tung-dong.csv',mime='text/csv',key='business_csv_'+name)
        if snapshot.summary is not None:
            st.write('**Bảng tổng quan nguyên bản — các chỉ tiêu có thể dùng các kỳ khác nhau**')
            st.dataframe(snapshot.summary,hide_index=True,width='stretch')
        st.markdown('[Quy ước báo cáo Vnstock](https://www.vnstocks.com/docs/vnstock/v6/bao-cao-tai-chinh-fundamental) · '
                    '[Giải thích báo cáo tài chính — SEC](https://www.sec.gov/about/reports-publications/beginners-guide-financial-statements)')
        st.caption('Chưa xác minh độc lập toàn bộ số liệu, phạm vi hợp nhất/riêng, kiểm toán và ngày công bố. '
                   'Năm báo cáo không phải ngày thị trường biết thông tin; không dùng trực tiếp để backtest.')
    report_lines.append('Số liệu nguồn, chưa đối chiếu độc lập toàn bộ báo cáo. Nợ phải trả khác nợ vay. Không phải khuyến nghị mua/bán.')
    if selected:
        facts=business_facts(snapshot,selected)
        approved_text=business_plain_report(facts)
        st.subheader('Tóm tắt dễ hiểu')
        st.markdown(approved_text)
        signature=(snapshot.symbol,selected['year'],snapshot.fetched_at)
        if st.button('Nhờ AI giải thích báo cáo doanh nghiệp',disabled=not ai_ready):
            st.session_state.pop('business_agent_report',None)
            try:
                from agents import build_crew
                with st.spinner('Hai agent đang đọc số liệu công khai qua tool trên máy…'):
                    result=build_crew([facts],'Giải thích số liệu doanh nghiệp đã tải',approved_text).kickoff()
                    if json.loads(result.tasks_output[0].raw)!=[facts] or result.raw.strip()!=approved_text.strip():
                        raise ValueError('Agent output mismatch')
                    st.session_state['business_agent_report']={'signature':signature,'text':approved_text}
            except Exception:
                st.error('Chưa xác nhận được bản trả lời của hai agent. Bản tóm tắt tính bằng Python bên trên vẫn dùng được.')
        report=st.session_state.get('business_agent_report')
        if report and report['signature']==signature:
            st.success('Hai agent đã trả đúng bản giải thích được tạo từ số liệu đang xem.')
        st.caption('Agent đọc các số công khai qua tool; câu trả lời cuối phải khớp bản đã tính. Đây không phải kiểm toán độc lập. '
                   'Không đọc hay gửi danh mục cá nhân vào phần này.')
        report_text=approved_text
    else:
        report_text='\n'.join(report_lines)
    st.download_button('Tải tóm tắt doanh nghiệp',report_text,file_name=f'{snapshot.symbol}-tom-tat-doanh-nghiep.txt',mime='text/plain')
