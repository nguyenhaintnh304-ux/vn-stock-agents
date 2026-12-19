"""Watchlist reports: explicit refresh, independent source periods, local AI optional."""
import json
import sqlite3

import streamlit as st

from catalog import load_catalog,search_companies
from company_updates import event_status,EVENT_LABELS,VN,google_link
from datetime import datetime
from explanations import number
from portfolio import PortfolioStore
from stock_report import fetch_report,build_report,report_text,agent_facts
from report_downloads import report_downloads
from report_history import ReportHistory
from report_history_ui import render_history


def render_stock_reports(store=None,fetcher=fetch_report,ai_ready=False,history=None,symbol=None):
    history=history or ReportHistory()
    st.header('Báo cáo tổng hợp cổ phiếu')
    st.write('Đọc nhanh giá, kết quả kinh doanh, dòng tiền, tin và lịch quyền của từng mã. '
             'Các điểm đáng chú ý và rủi ro được viết từ số liệu đã tính, có mốc thời gian và phần còn thiếu.')
    from overview import local_company_names
    companies=local_company_names(st.session_state.get("company_catalog"))
    symbols=[symbol]
    if symbol is None:
        mode=st.radio('Chọn cổ phiếu cho báo cáo',['Từ danh sách quan tâm','Tìm mã bất kỳ'],horizontal=True,key='report_mode')
        try:
            if 'company_catalog' not in st.session_state:
                st.session_state['company_catalog']=load_catalog()
            companies=st.session_state['company_catalog'].companies
        except ValueError:
            companies={}
        if mode=='Từ danh sách quan tâm':
            try:
                options=(store or PortfolioStore()).watchlist()
            except (OSError,sqlite3.Error,ValueError):
                st.error('Chưa mở được danh sách quan tâm. Bạn vẫn có thể chọn Tìm mã bất kỳ.')
                return
            if not options:
                st.info('Chưa có mã quan tâm. Thêm ở Cổ phiếu quan tâm hoặc chuyển sang Tìm mã bất kỳ.')
                return
        elif companies:
            query=st.text_input('Tìm công ty hoặc mã cho báo cáo',placeholder='Ví dụ: FPT, quân đội',key='report_search')
            options=search_companies(companies,query)
        else:
            manual=st.text_input('Mã báo cáo (3 chữ)',max_chars=3,key='report_manual').strip().upper()
            options=[manual] if manual else []
        symbols=st.multiselect('Chọn tối đa 3 mã để tạo báo cáo',options,max_selections=3,
                               format_func=lambda s:f'{s} — {companies.get(s,s)}',key='report_symbols')
    days=st.selectbox('Khoảng giá lịch sử (ngày lịch)',[90,180,365],index=1,key='report_days')
    st.caption('Tài chính/dòng tiền: năm đã kết thúc và số nguồn quý gần nhất, tách riêng cơ sở kỳ; tin: 30 ngày; sự kiện: 180 ngày trước đến 90 ngày tới. '
               'Chỉ cập nhật khi bấm nút; không đọc giá vốn, số lượng hay gửi danh sách cá nhân vào agent.')
    if st.button('Tạo / cập nhật báo cáo tổng hợp',disabled=not symbols,type='primary'):
        cache=st.session_state.setdefault('stock_reports',{})
        failures=st.session_state.setdefault('stock_report_failures',{})
        with st.status('Đang tổng hợp từng nguồn dữ liệu…',expanded=True) as status:
            for symbol in symbols:
                try:
                    raw=fetcher(symbol,days=days,progress=st.write)
                    if raw.symbol!=symbol: raise ValueError('Symbol mismatch')
                    report=build_report(raw)
                    # Save each new report with its own gaps, never silently fill from an older source.
                    cache[symbol]={'days':days,'report':report}
                    st.session_state.pop('history_open_notice_'+symbol,None)
                    try:
                        history.save(report,days)
                        st.session_state.pop('history_save_error_'+symbol,None)
                    except (OSError,sqlite3.Error,ValueError,TypeError):
                        st.session_state['history_save_error_'+symbol]='Báo cáo đã tạo nhưng chưa lưu được lịch sử trên máy. Bạn vẫn có thể tải tệp hoặc thử lưu lại.'
                    failures.pop(symbol,None)
                    st.session_state.pop('report_agent_'+symbol,None)
                    st.write(symbol+': đã tạo bản tổng hợp; xem nguồn và phần còn thiếu trong báo cáo.')
                except Exception:
                    failures[symbol]='Chưa tạo được báo cáo mới. Bản trước (nếu có) giữ nguyên ngày tạo; không coi là vừa cập nhật.'
            status.update(label='Đã kết thúc tạo báo cáo',state='complete',expanded=False)
    for symbol in symbols:
        st.subheader(symbol+' — '+companies.get(symbol,symbol))
        render_history(history,symbol)
        if st.session_state.get('history_save_error_'+symbol):
            st.warning(st.session_state['history_save_error_'+symbol])
        if st.session_state.get('history_open_notice_'+symbol):
            st.info('Đang mở bản lịch sử #'+str(st.session_state['history_open_notice_'+symbol])+'. Đây là dữ liệu tại lần tạo cũ; không phải dữ liệu vừa cập nhật.')
        failure=st.session_state.get('stock_report_failures',{}).get(symbol)
        if failure: st.warning(failure)
        cached=st.session_state.get('stock_reports',{}).get(symbol)
        if not cached:
            st.info('Chưa có báo cáo cho mã này. Bấm tạo báo cáo ở trên.')
            continue
        report=cached['report']
        if st.button('Lưu bản đang xem vào lịch sử '+symbol,key='history_save_'+symbol):
            try:
                snapshot_id=history.save(report,cached['days'])
                st.session_state.pop('history_save_error_'+symbol,None)
                st.success('Đã lưu bản #'+str(snapshot_id)+'. Lưu lại cùng nội dung không tạo bản trùng; mở mục lịch sử ở lượt thao tác tiếp theo để xem.')
            except (OSError,sqlite3.Error,ValueError,TypeError):
                st.warning('Chưa lưu được bản này. Báo cáo đang xem và các bản cũ được giữ nguyên.')
        if cached['days']!=days:
            st.warning('Khoảng giá đã đổi nhưng chưa tải lại. Báo cáo bên dưới vẫn theo '+str(cached['days'])+' ngày lịch đã yêu cầu trước đó.')
        st.caption('Tạo lúc '+report['fetched_at']+' · '+report['status']+'. Không chấm điểm mua/bán hoặc dự báo giá.')
        p=report['price']
        if p:
            a,b,c=st.columns(3)
            a.metric('Đóng cửa lịch sử gần nhất · '+p['end'],number(p['last_close_vnd'])+' đ/cp')
            b.metric('Thay đổi giá · '+p['start']+' → '+p['end'],number(p['price_return_pct'],signed=True)+'%')
            c.metric('Giảm sâu nhất từ đỉnh trong khoảng',number(p['max_drawdown_pct'])+'%')
            st.caption('Giá từ nến ngày đã qua kiểm tra; không phải giá khớp lệnh trực tiếp. '+p['basis'])
        core=report_text(report)
        # Hide duplicated generated title/creation line; retain the self-contained version in downloads.
        st.markdown(core[core.index('## Điểm đáng chú ý'):])
        with st.expander('Tin và sự kiện để đọc tiếp — chưa xác minh toàn văn'):
            st.write('**Tin khớp từ khóa:** có thể lẫn công ty cùng tên/cùng nhóm. Chưa dùng tiêu đề làm nguyên nhân giải thích giá.')
            if report['news'] is None:
                st.info('Chưa có nguồn tin hợp lệ trong bản tổng hợp này.')
            elif not report['news']:
                st.info('Không có tin vượt qua bộ lọc; không đồng nghĩa doanh nghiệp không có tin tức.')
            for item in (report['news'] or [])[:5]:
                st.text(item['title'])
                st.caption(item['publisher']+' · '+item['published_at']+' · '+item['topic'])
                url=google_link(item['url'])
                if url: st.link_button('Đọc qua Google News',url)
            st.caption('Hiển thị tối đa 5 tin trong báo cáo; xem thêm tại Tin tức và sự kiện.')
            st.write('**Các mốc sự kiện theo nguồn:**')
            if report['events'] is None:
                st.info('Chưa có lịch hợp lệ; không kết luận không có sự kiện.')
            elif not report['events']:
                st.info('Nguồn chưa trả sự kiện trong khoảng truy vấn.')
            for event in report['events'] or []:
                status,stamp=event_status(event,datetime.now(VN).date())
                st.text(event['title'])
                st.caption(status+' · '+str(stamp or 'chưa có ngày')+' · '+EVENT_LABELS.get(event['event_type'],'Sự kiện khác'))
                st.write('Không hưởng quyền: '+str(event['ex_right_date'] or 'chưa ghi')+
                         ' · Đăng ký cuối cùng: '+str(event['record_date'] or 'chưa ghi')+
                         ' · Thanh toán theo nguồn: '+str(event['payment_date'] or 'chưa ghi'))
                if event.get('cash_title_conflict'):
                    st.warning('Tiêu đề và số cổ tức chuẩn hóa khác nhau; chưa xác minh số tiền thực trả.')
            st.caption('Lịch có thể đổi, không phải ngày công bố. Chưa có link công bố gốc từ FHSC; cần đối chiếu website doanh nghiệp/sở giao dịch.')
        if st.button('Nhờ AI giải thích báo cáo '+symbol,disabled=not ai_ready,key='report_run_'+symbol):
            try:
                from agents import build_crew
                facts=agent_facts(report)
                with st.spinner('Hai agent local đang đọc bản tổng hợp đã tính…'):
                    result=build_crew([facts],'Đọc báo cáo tổng hợp và các giới hạn dữ liệu',core).kickoff()
                if json.loads(result.tasks_output[0].raw)!=[facts] or result.raw.strip()!=core.strip():
                    raise ValueError('Agent mismatch')
                st.session_state['report_agent_'+symbol]=report['fetched_at']
            except Exception:
                st.error('Chưa xác nhận được đầu ra hai agent. Báo cáo do Python tổng hợp bên trên vẫn xem được.')
        if st.session_state.get('report_agent_'+symbol)==report['fetched_at']:
            st.success('Hai agent đã trả đúng bản tổng hợp được tạo từ số liệu đang xem.')
        st.caption('Hai agent local dùng số công khai và bản viết đã kiểm tra; không tự kiểm toán hay đọc toàn văn tin. '
                   'Tiêu đề bài báo, dữ liệu danh mục và ghi chú cá nhân không đưa vào agent.')
        report_downloads(report,'Tải báo cáo dễ đọc '+symbol,symbol+'-bao-cao-tong-hop','report_'+symbol)
        st.download_button('Tải số liệu và nguồn '+symbol,json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),
                           file_name=symbol+'-so-lieu-tong-hop.json',mime='application/json',key='report_json_'+symbol)
    if not symbols:
        st.info('Chọn mã rồi bấm tạo báo cáo. Mỗi mã có bản tổng hợp và tệp tải riêng; không cần key mới.')
