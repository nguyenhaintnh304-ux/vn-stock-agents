"""Approved overview and stock details, using real watchlists and saved public reports."""
from datetime import datetime
from html import escape
import sqlite3

import streamlit as st

from company_updates import VN
from catalog import search_companies
from explanations import number
from navigation import navigate
from overview import local_company_names,overview_items,attention_text,update_overview
from portfolio import PortfolioStore
from report_history import ReportHistory
from stock_report import fetch_report
from display_text import readable_time,plain_words
from report_downloads import report_downloads
from ui_theme import hero


def open_detail(symbol):
    if 'main_section' in st.session_state:
        navigate('Tìm cổ phiếu',symbol)
        return
    st.session_state['overview_detail']=symbol


def back_to_overview():
    st.session_state.pop('overview_detail',None)


def open_saved_report(symbol,saved):
    if saved:
        st.session_state.setdefault('stock_reports',{})[symbol]={'days':saved['days'],'report':saved['report']}
        st.session_state['history_open_notice_'+symbol]=saved['id']
    navigate('Báo cáo tổng hợp',symbol)


def run_refresh(symbols,history,fetcher):
    with st.status('Đang cập nhật theo từng mã và nguồn…',expanded=True) as status:
        results=update_overview(symbols,history,fetcher,progress=st.write)
        for symbol,result in results.items():
            st.session_state.setdefault('overview_refresh',{})[symbol]={
                'error':result['error'],'attempted_at':datetime.now(VN).isoformat(timespec='seconds')}
            if result.get('report'):
                st.session_state.setdefault('stock_reports',{})[symbol]={'days':180,'report':result['report']}
                st.session_state.pop('history_open_notice_'+symbol,None)
                if result['id'] is None:
                    st.session_state.setdefault('overview_unsaved',{})[symbol]=result['report']
                else:
                    st.session_state.setdefault('overview_unsaved',{}).pop(symbol,None)
                st.write(symbol+': đã tạo bản mới; xem ngày từng nguồn và phần còn thiếu trong báo cáo.')
            else: st.write(symbol+': chưa có bản mới hợp lệ; giữ bản cũ.')
        status.update(label='Đã kết thúc lượt cập nhật',state='complete',expanded=False)


def render_source_status(ai_status,has_key,items):
    st.subheader('Tình trạng nguồn')
    st.caption('Có key khác với kết nối đã thử; có bản lưu không chứng minh nguồn đang hoạt động. '
               'Chỉ nút cập nhật mới thử lấy dữ liệu công khai theo mã.')
    with st.container(border=True):
        st.write('**FHSC / Finhay · giá, tài chính, dòng tiền, sự kiện**')
        st.write('Key: '+('đã cấu hình trên máy' if has_key else 'chưa xác nhận có key trên máy')+'. Chưa kiểm tra kết nối mới chỉ bằng trạng thái key.')
        st.write('**Google News RSS · tin khớp từ khóa**')
        st.write('Không cần key mới. Kết quả có thể thiếu hoặc tải lỗi; tin khớp mã chưa chắc đúng pháp nhân.')
        st.write('**Hai agent local**')
        if ai_status.get('ready'): st.success('Dịch vụ local có model đã cấu hình. Báo cáo vẫn chỉ chạy khi bạn bấm nút.')
        else: st.info(ai_status.get('message','Phần AI chưa sẵn sàng')+'. Vẫn mở và tải được báo cáo đã lưu.')
    for item in items:
        saved=item['saved']
        with st.expander('Nguồn đã lưu · '+item['symbol']):
            if item['error']: st.warning(item['error'])
            if not saved:
                st.write('Chưa có bản báo cáo lưu để ghi nhận ngày nguồn.')
            else:
                report=saved['report']
                st.caption('Báo cáo tạo '+report['fetched_at']+' · không phải lần kiểm tra kết nối hiện tại.')
                for source in report['sources']:
                    st.text(source['section']+' · '+source['source'])
                    st.caption(source['period']+' · lấy về '+source['fetched_at'])
                for missing in report['missing']: st.warning(missing)
            attempt=st.session_state.get('overview_refresh',{}).get(item['symbol'])
            if attempt:
                st.caption('Lượt thử trong phiên: '+attempt['attempted_at'])
                if attempt['error']: st.warning(attempt['error'])
                else: st.write('Đã tạo bản mới trong lượt thử; vẫn đọc phần thiếu và ngày từng nguồn.')


def price_cards(item,simple=False,compact=False):
    report=item['saved']['report'] if item['saved'] else None
    price=report.get('price') if report else None
    if not price and item['fallback_price']:
        price=item['fallback_price']['price']
        st.warning('Bản mới thiếu giá; đang hiển thị RIÊNG giá từ bản cũ tạo '+item['fallback_price']['report_at']+'. Số này không được ghép vào báo cáo mới.')
    cols=[st.container(),*st.columns(2)] if compact else st.columns(3)
    if price:
        cols[0].metric('Đóng cửa phiên '+price['end'],number(price['last_close_vnd'])+' đ/cp')
        cols[1].metric('Thay đổi giá cả khoảng',number(price['price_return_pct'],signed=True)+'%')
        cols[2].metric('Giảm sâu nhất từ đỉnh trong khoảng',number(price['max_drawdown_pct'])+'%')
        st.caption(price['start']+' → '+price['end']+' · giá đóng cửa từng phiên, không phải giá trực tiếp.')
        if simple:
            if 'Chưa xác nhận' in price['basis']:
                st.caption('Chưa xác nhận cơ sở điều chỉnh giá. Cần đối chiếu khi có chia tách hoặc cổ tức.')
            with st.expander('Cách đọc giá và mức giảm'):
                st.write('Thay đổi giá so phiên đầu với phiên cuối của khoảng trên. Mức giảm từ đỉnh là nhịp giảm sâu nhất trong khoảng, không phải mức lỗ tối đa trong tương lai.')
                st.write(price['basis'])
        else:st.caption(price['basis'])
    else:
        cols[0].metric('Giá đóng cửa','Chưa có dữ liệu')
        cols[1].metric('Thay đổi cả khoảng','Chưa tính')
        cols[2].metric('Giảm sâu nhất','Chưa tính')


def render_detail(item,history,fetcher,simple=False):
    symbol=item['symbol']; saved=item['saved']
    if not simple:
        st.button('← Danh sách quan tâm',on_click=back_to_overview)
        st.title(symbol+' — '+item['name'])
    report=saved['report'] if saved else None
    st.caption('Báo cáo lưu lúc '+readable_time(report['fetched_at']) if report else 'Chưa có báo cáo đã lưu cho mã này.')
    if st.button('Cập nhật '+symbol,type='primary'):
        run_refresh([symbol],history,fetcher)
        st.rerun()
    attempt=st.session_state.get('overview_refresh',{}).get(symbol)
    if attempt and attempt['error']: st.warning(attempt['error'])
    if item['error']: st.warning(item['error'])
    price_cards(item,simple=simple)
    attention=attention_text(item)
    if attention: st.warning('Điều cần xem lại · '+attention)
    if simple and report:
        st.subheader('Điểm đáng chú ý')
        for text in report['highlights'][:3]:st.write('• '+plain_words(text))
        if report['risks']:
            st.write('**Rủi ro cần xem kỹ**')
            st.write(plain_words(report['risks'][0]))
        if report['missing']:st.warning('Báo cáo còn thiếu dữ liệu. Xem các phần thiếu ở mục chi tiết bên dưới.')
    f=report.get('financial') if report else None
    if f:
        with st.container(border=True):
            st.subheader('Doanh nghiệp đang ra sao? · năm '+f['year'])
            for col,key,label in zip(st.columns(2),['revenue','profit'],[f['revenue_label'],'Lợi nhuận sau thuế toàn doanh nghiệp']):
                value=f[key]
                col.metric(label,'Chưa có số liệu' if value is None else number(value/1e9)+' tỷ đ')
            cash=f['cash_flow']['operating']
            st.metric('Tiền kinh doanh thuần · năm '+f['year'],'Chưa có số liệu' if cash is None else number(cash/1e9)+' tỷ đ')
            if f['company_type']!='regular':
                st.info('Doanh nghiệp tài chính: đọc theo mẫu riêng. Với ngân hàng, tiền gửi khách hàng thuộc nợ phải trả; không áp ngưỡng nợ hoặc tỷ lệ dòng tiền/lợi nhuận của doanh nghiệp sản xuất. Chưa đủ chỉ tiêu nợ xấu/CAR/thanh khoản.')
            else: st.caption('Lợi nhuận khác dòng tiền. Không tự kết luận rẻ/đắt từ giá giảm hoặc P/E thấp.')
    if not simple:
        actions=st.columns(3)
        actions[0].button('Báo cáo & lịch sử '+symbol,on_click=open_saved_report,args=(symbol,saved),width='stretch')
        actions[1].button('Tài chính & quý '+symbol,on_click=navigate,args=('Phân tích doanh nghiệp',symbol,'Báo cáo quý'),width='stretch')
        actions[2].button('Tin & sự kiện '+symbol,on_click=navigate,args=('Tin tức và sự kiện',symbol),width='stretch')
    if report:
        with st.expander('Xem đầy đủ nhận xét, rủi ro và phần thiếu',expanded=not simple):
            for text in report['highlights']: st.write('• '+text)
            st.write('**Rủi ro và tín hiệu cần xem kỹ**')
            for text in report['risks']: st.write('• '+text)
            for missing in report['missing']: st.warning(missing)
            if report.get('quarterly'):
                st.caption('Có số nguồn gắn kỳ '+report['quarterly']['period']+'; vẫn giữ nhãn chưa xác minh quý riêng/lũy kế nếu nguồn chưa rõ.')
        if not simple:
            report_downloads(report,'Tải bản báo cáo đang xem '+symbol,symbol+'-bao-cao-da-luu','detail_report_'+symbol)


def render_overview(ai_status,has_key,store=None,history=None,fetcher=fetch_report,sources_only=False):
    store=store or PortfolioStore(); history=history or ReportHistory()
    try: watches=store.watchlist()
    except (OSError,sqlite3.Error,ValueError):
        st.error('Chưa mở được danh sách quan tâm. Không tự đặt lại hoặc ghi đè dữ liệu.')
        return
    companies=local_company_names(st.session_state.get('company_catalog'))
    items=overview_items(watches,history,companies)
    # A failed history write leaves a visible, explicitly unsaved session copy.
    for item in items:
        unsaved=st.session_state.get('overview_unsaved',{}).get(item['symbol'])
        if unsaved:
            item['saved']={'report':unsaved,'days':180,'id':None}
            item['error']='Bản mới chỉ lưu trong phiên, chưa ghi được lịch sử.'
    if sources_only:
        st.subheader('Dữ liệu & kết nối')
        render_source_status(ai_status,has_key,items)
        return
    detail=st.session_state.get('overview_detail')
    if detail:
        item=next((i for i in items if i['symbol']==detail),None)
        if item is None:
            # Explicitly selected public saved reports can also be opened without adding a watch.
            item=overview_items([detail],history,companies)[0]
            unsaved=st.session_state.get('overview_unsaved',{}).get(detail)
            if unsaved:
                item['saved']={'report':unsaved,'days':180,'id':None}
                item['error']='Bản mới chỉ lưu trong phiên, chưa ghi được lịch sử.'
        render_detail(item,history,fetcher)
        return
    st.html('<p class="hub-kicker">DANH SÁCH QUAN TÂM</p>')
    st.title('Cổ phiếu bạn đang theo dõi')
    st.write('Xem lại báo cáo, nhận ra điều cần kiểm tra và đi sâu khi cần.')
    with st.container(key='home_hero'):
        hero('Bạn đang muốn hiểu cổ phiếu nào?','Tìm theo tên công ty hoặc mã. Phần tóm tắt giúp bạn đọc trước những điểm quan trọng.')
        st.button('Tìm một cổ phiếu →',on_click=navigate,args=('Tìm cổ phiếu',))
    count=sum(i['saved'] is not None for i in items)
    st.caption(f'{len(watches)} mã đang quan tâm · {count} mã có báo cáo lưu · mở lại không tải nguồn mới')
    if not watches:
        with st.container(border=True):
            st.subheader('Bắt đầu với một doanh nghiệp bạn muốn hiểu.')
            st.write('Thêm mã quan tâm để xem giá, báo cáo và lịch sự kiện ở một nơi. Danh sách này không cần giá mua hay số lượng.')
            st.button('Tìm và thêm cổ phiếu',type='primary',on_click=navigate,args=('Cổ phiếu quan tâm',))
    else:
        st.subheader('Cổ phiếu đang theo dõi')
        controls=st.columns([3,2,2],vertical_alignment='bottom')
        query=controls[0].text_input('Tìm mã / công ty trong danh sách',key='overview_search')
        filtering=controls[1].selectbox('Hiển thị',['Tất cả','Có điều cần xem lại','Chưa có báo cáo lưu'],key='overview_filter')
        controls[2].button('+ Thêm mã',on_click=navigate,args=('Cổ phiếu quan tâm',))
        found=set(search_companies({i['symbol']:i['name'] for i in items},query))
        visible=[i for i in items if i['symbol'] in found and (filtering=='Tất cả' or
                    filtering=='Có điều cần xem lại' and attention_text(i) or filtering=='Chưa có báo cáo lưu' and i['saved'] is None)]
        panels=st.columns(min(2,len(visible))) if visible else []
        for index,item in enumerate(visible):
            symbol=item['symbol']; saved=item['saved']
            with panels[index%len(panels)].container(key='panel_stock_'+symbol):
                st.html('<div><span class="hub-symbol">'+escape(symbol)+'</span> <strong>'+escape(item['name'])+'</strong></div>')
                if saved: st.caption('Báo cáo lưu lúc '+readable_time(saved['report']['fetched_at']))
                price_cards(item,compact=True)
                attention=attention_text(item)
                if attention:st.warning(attention)
                if item['error']: st.warning(item['error'])
                attempt=st.session_state.get('overview_refresh',{}).get(symbol)
                if attempt and attempt['error']: st.warning(attempt['error'])
                if not saved: st.info('Chưa có báo cáo lưu; mở phần Cập nhật và quản lý bên dưới để tải.')
                st.button('Mở chi tiết '+symbol,on_click=open_detail,args=(symbol,),key='overview_detail_'+symbol,width='stretch',type='primary')
                with st.expander('Báo cáo và tin tức · '+symbol):
                    st.button('Báo cáo '+symbol,on_click=open_saved_report,args=(symbol,saved),key='overview_report_'+symbol,width='stretch')
                    st.button('Tin & sự kiện '+symbol,on_click=navigate,args=('Tin tức và sự kiện',symbol),key='overview_news_'+symbol,width='stretch')
                    if attention:st.button('Xem căn cứ '+symbol,on_click=open_detail,args=(symbol,))
        if not visible: st.info('Không có mã khớp bộ lọc trong danh sách đang lưu.')
    with st.expander('Cập nhật và quản lý danh sách'):
        if 'main_section' in st.session_state:
            st.button('Quản lý danh sách quan tâm',on_click=navigate,args=('Cổ phiếu quan tâm',))
        selected=st.multiselect('Mã muốn cập nhật (tối đa 3)',watches,max_selections=3,key='overview_update_symbols')
        if st.button('Cập nhật mã đã chọn',disabled=not selected,type='primary'):
            run_refresh(selected,history,fetcher)
            st.rerun()
        if not selected:st.caption('Chọn ít nhất một mã ở ô phía trên để mở nút cập nhật.')
        st.caption('Cập nhật theo mã tạo báo cáo giá 180 ngày và lưu lịch sử. Chỉ bấm nút mới tải nguồn; có tiến độ và lỗi riêng.')
    with st.expander('Mở báo cáo đã lưu ngoài danh sách quan tâm'):
        try:
            saved_symbols=history.symbols()
            if saved_symbols:
                symbol=st.selectbox('Mã có lịch sử trên máy',saved_symbols,key='overview_archived_symbol')
                st.button('Xem bản lưu '+symbol,on_click=open_detail,args=(symbol,))
                st.caption('Chỉ mở dữ liệu lưu; không tự thêm mã vào danh sách quan tâm.')
            else: st.write('Chưa có báo cáo lưu trên máy.')
        except (OSError,sqlite3.Error,ValueError): st.warning('Chưa đọc được lịch sử báo cáo.')
    with st.expander('Ngày dữ liệu và thông tin nguồn'):
        render_source_status(ai_status,has_key,items)
