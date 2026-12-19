"""Beginner-friendly shell; detailed analysis stays available on demand."""
import os
os.environ.setdefault('CREWAI_TELEMETRY_DISABLED','true')
os.environ.setdefault('CREWAI_TRACING_ENABLED','false')
os.environ.setdefault('OTEL_SDK_DISABLED','true')
import streamlit as st
from connection_status import local_ai_status,source_key_status
from market_data import today_vn
from navigation import apply_pending_navigation,MAIN_SECTIONS,main_changed,main_for,navigate
from ui_theme import apply_theme,sidebar_brand,mobile_navigation

st.set_page_config(page_title='Sổ theo dõi cổ phiếu',page_icon='📈',layout='wide',initial_sidebar_state='expanded')
apply_theme()
apply_pending_navigation(st.session_state)
if 'main_section' not in st.session_state:
    st.session_state['main_section']=main_for(st.session_state.get('app_section','Tổng quan'))
    st.session_state.pop('overview_detail',None)

@st.cache_data(ttl=10,show_spinner=False)
def readiness():return local_ai_status(),source_key_status()
ai_status,has_key=readiness()
with st.sidebar:
    sidebar_brand()
    st.caption('Bạn muốn xem gì?')
    # Navigation must also work when returning from a child of the current section.
    for section in MAIN_SECTIONS:
        st.button(section,key='nav_'+section,width='stretch',
                  type='primary' if st.session_state['main_section']==section else 'secondary',
                  on_click=navigate,args=(section,))
    st.caption('Bắt đầu bằng tên công ty hoặc mã cổ phiếu. Thông tin kết nối nằm trong Trợ giúp.')
main=st.session_state['main_section']
mobile_navigation(main)
st.caption('Không gian cá nhân / '+main)
if main=='Tổng quan':
    if st.session_state.get('app_section')=='Cổ phiếu quan tâm':
        st.button('← Tổng quan',on_click=navigate,args=('Tổng quan',))
        from portfolio_ui import render_personal_page
        render_personal_page('Cổ phiếu quan tâm',today_vn())
    else:
        from overview_ui import render_overview
        render_overview(ai_status,has_key)
elif main=='Tìm cổ phiếu':
    from stock_hub_ui import render_stock_hub
    symbol=render_stock_hub(ai_ready=ai_status['ready'])
    if symbol:
        from price_ui import render_price_page
        render_price_page(None if symbol=='__MULTI__' else symbol,ai_status,has_key)
elif main=='Danh mục của tôi':
    from portfolio_ui import render_personal_page
    render_personal_page('Danh mục của tôi',today_vn())
else:
    st.title('Trợ giúp')
    st.write('Bạn cần giúp việc gì? Chọn việc bạn đang muốn làm để bắt đầu.')
    from transaction_ui import open_portfolio
    for col,title,text,target in zip(st.columns(3),['Đọc một cổ phiếu','Ghi một lần mua/bán','Tôi đã có file danh mục'],
          ['Tìm công ty rồi đọc tóm tắt, rủi ro và ngày nguồn.','Nhập đúng ngày, giá và phí của lần giao dịch.','Agent gợi ý các cột; bạn kiểm tra trước khi lưu.'],['stocks','entry','upload']):
        with col.container(key='panel_help_'+target):
            st.subheader(title);st.write(text)
            if target=='stocks':st.button('Mở Tìm cổ phiếu',on_click=navigate,args=('Tìm cổ phiếu',),width='stretch')
            else:st.button('Mở '+('Nhập giao dịch' if target=='entry' else 'Nhập file'),on_click=open_portfolio,args=('Nhập giao dịch' if target=='entry' else 'Nhập file',),width='stretch')
    st.write('1. Vào **Tìm cổ phiếu**, tìm công ty và bấm **Mở cổ phiếu**.')
    st.write('2. Đọc **Tóm tắt** trước. Chọn **Giá**, **Doanh nghiệp** hoặc **Tin tức** khi cần xem sâu hơn.')
    st.write('3. Bấm **Theo dõi** để đưa mã về Tổng quan. Vào **Danh mục của tôi** để nhập từng lần mua/bán hoặc tải file, rồi xem lãi/lỗ tham khảo.')
    st.info('Giá đóng cửa đã lưu có thể khác giá hiện tại. Luôn xem ngày phiên và kỳ báo cáo. Ứng dụng không đặt lệnh mua bán.')
    with st.expander('Giải thích một số từ thường gặp'):
        st.write('**Lợi nhuận sau thuế:** phần còn lại sau chi phí và thuế. **Dòng tiền kinh doanh:** tiền thu trừ tiền chi từ hoạt động kinh doanh.')
        st.write('**P/E, P/B:** các cách so giá cổ phiếu với lợi nhuận hoặc vốn chủ. Chỉ số thấp chưa đủ kết luận cổ phiếu rẻ.')
        st.write('**Giảm từ đỉnh:** mức giảm tính từ một đỉnh giá trước đó trong khoảng đang xem, không phải dự báo mức lỗ tương lai.')
    with st.expander('Dữ liệu và kết nối'):
        from overview_ui import render_overview
        render_overview(ai_status,has_key,sources_only=True)
        if st.session_state.get('read_only_demo'):
            st.info('Bản demo dùng báo cáo đã lưu của FPT và MBB. Không cần nhập khóa hoặc cài phần mềm. Cập nhật dữ liệu, AI và danh mục cá nhân được tắt trong bản chia sẻ.')
        else:
            from key_setup_ui import render_key_setup
            render_key_setup(on_saved=readiness.clear)
            st.caption('Nếu AI chưa sẵn sàng, bạn vẫn có thể đọc số liệu và báo cáo đã lưu. '
                       'Khi mở lại ứng dụng bằng lối tắt khởi động trên máy, dịch vụ AI sẽ được khởi động cùng nếu đã cài.')
            if st.button('Kiểm tra lại trạng thái'):
                readiness.clear();st.rerun()
