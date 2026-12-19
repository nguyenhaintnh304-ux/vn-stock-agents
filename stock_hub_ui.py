"""One stock selection, progressively disclosed public analysis. No automatic market fetch."""
import sqlite3
import streamlit as st

from catalog import search_companies
from navigation import STOCK_VIEWS
from overview import local_company_names,overview_items
from overview_ui import render_detail
from portfolio import PortfolioStore,symbol_code
from report_history import ReportHistory
from stock_report import fetch_report
from report_downloads import report_downloads


def select_stock(symbol):
    st.session_state['stock_symbol']=symbol_code(symbol)
    st.session_state['stock_view']='Tóm tắt'


def render_stock_hub(ai_ready=False,history=None,store=None,fetcher=fetch_report):
    history=history or ReportHistory();store=store or PortfolioStore()
    if st.session_state.get('batch_mode'):
        st.title('Phân tích nhiều cổ phiếu')
        def leave_batch():st.session_state['batch_mode']=False
        st.button('← Xem từng cổ phiếu',on_click=leave_batch)
        view=st.radio('Nội dung cần so sánh',['Giá','Báo cáo đầy đủ','Tin tức'],horizontal=True,key='batch_view')
        if view=='Giá':return '__MULTI__'
        if view=='Báo cáo đầy đủ':
            from stock_report_ui import render_stock_reports
            render_stock_reports(ai_ready=ai_ready,history=history,store=store)
        else:
            from company_updates_ui import render_updates_page
            render_updates_page(store=store)
        return None
    companies=local_company_names(st.session_state.get('company_catalog'))
    current=st.session_state.get('stock_symbol')
    st.title('Hiểu một cổ phiếu')
    st.write('Một mã, một góc nhìn rõ ràng. Chi tiết được mở khi bạn cần.')
    with st.expander('Nâng cao: so sánh nhiều cổ phiếu'):
        def enter_batch():st.session_state['batch_mode']=True
        st.button('Mở công cụ so sánh nhiều mã',on_click=enter_batch)
    with st.container(key='panel_stock_search'):
        query=st.text_input('Tên công ty hoặc mã',placeholder='Ví dụ: FPT hoặc quân đội',key='hub_search')
        if companies:
            options=search_companies(companies,query)
            chosen=st.selectbox('Kết quả tìm kiếm',options,index=None,key='hub_choice',
                                format_func=lambda code:code+' — '+companies[code],placeholder='Chọn một công ty')
        else:
            chosen=query.strip().upper()
            st.caption('Chưa có danh sách tên công ty lưu trên máy. Nhập mã gồm 3 chữ, ví dụ FPT.')
        if st.button('Mở cổ phiếu',disabled=not chosen,type='primary'):
            try:select_stock(chosen);st.rerun()
            except ValueError:st.error('Nhập mã cổ phiếu gồm 3 chữ, ví dụ FPT hoặc MBB.')
        if not chosen:st.caption('Chọn một công ty trong kết quả tìm kiếm để mở nút Mở cổ phiếu.')
    if not current:
        st.info('Tìm công ty, chọn kết quả rồi bấm Mở cổ phiếu. Mở trang chỉ xem dữ liệu đã lưu.')
        return None
    st.subheader(current+' — '+companies.get(current,current))
    view=st.radio('Bạn muốn xem gì?',STOCK_VIEWS,horizontal=True,key='stock_view')
    st.caption('Đang xem '+current+'. Dữ liệu mới chỉ được tải khi bạn bấm cập nhật trong từng phần.')
    if view=='Giá':return current
    if view=='Doanh nghiệp':
        from business_ui import render_business_page
        render_business_page(ai_ready=ai_ready,symbol=current)
    elif view=='Tin tức':
        from company_updates_ui import render_updates_page
        render_updates_page(symbol=current)
    elif view=='Báo cáo đầy đủ':
        from stock_report_ui import render_stock_reports
        if current not in st.session_state.get('stock_reports',{}):
            saved=history.latest(current)
            if saved:
                st.session_state.setdefault('stock_reports',{})[current]={'days':saved['days'],'report':saved['report']}
                st.session_state['history_open_notice_'+current]=saved['id']
        render_stock_reports(ai_ready=ai_ready,history=history,symbol=current)
    else:
        item=overview_items([current],history,companies)[0]
        cached=st.session_state.get('overview_unsaved',{}).get(current)
        if cached:
            item['saved']={'report':cached,'days':180,'id':None}
            item['error']='Bản mới chỉ còn trong phiên, chưa ghi được lịch sử.'
        try:
            if current not in store.watchlist() and st.button('Theo dõi '+current):
                store.add_watch(current);st.success('Đã thêm '+current+' vào danh sách quan tâm.');st.rerun()
        except (OSError,ValueError,sqlite3.Error):st.warning('Chưa mở hoặc lưu được danh sách quan tâm. Các báo cáo vẫn được giữ nguyên.')
        render_detail(item,history,fetcher,simple=True)
        if item['saved']:
            from overview_ui import open_saved_report
            with st.expander('Báo cáo, lịch sử và giải thích bằng AI'):
                report_downloads(item['saved']['report'],'Tải bản báo cáo đang xem '+current,
                                 current+'-bao-cao-da-luu','hub_report_'+current)
                st.write('Mở báo cáo đầy đủ để so sánh các bản lưu hoặc nhờ AI giải thích. Phần này chỉ dùng dữ liệu công khai.')
                st.button('Mở báo cáo đầy đủ '+current,on_click=open_saved_report,args=(current,item['saved']))
    return None
