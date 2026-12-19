"""Apply destination selection before any destination widget is constructed."""

MAIN_SECTIONS=['Tổng quan','Tìm cổ phiếu','Danh mục của tôi','Trợ giúp']
STOCK_VIEWS=['Tóm tắt','Giá','Doanh nghiệp','Tin tức','Báo cáo đầy đủ']
VIEW_FOR_SECTION={'Phân tích cổ phiếu':'Giá','Phân tích doanh nghiệp':'Doanh nghiệp',
                  'Tin tức và sự kiện':'Tin tức','Báo cáo tổng hợp':'Báo cáo đầy đủ','Tìm cổ phiếu':'Tóm tắt'}


def main_for(section):
    if section in VIEW_FOR_SECTION:return 'Tìm cổ phiếu'
    if section=='Danh mục của tôi':return section
    if section in ('Trợ giúp','Trạng thái dữ liệu'):return 'Trợ giúp'
    return 'Tổng quan'


def main_changed():
    import streamlit as st
    st.session_state['app_section']=st.session_state['main_section']
    st.session_state.pop('overview_detail',None)
    st.session_state['batch_mode']=False

def navigate(section,symbol=None,frequency=None):
    import streamlit as st
    st.session_state['app_section']=section
    st.session_state['main_section']=main_for(section)
    st.session_state['batch_mode']=False
    if section in VIEW_FOR_SECTION:st.session_state['stock_view']=VIEW_FOR_SECTION[section]
    st.session_state['pending_stock_navigation']={'section':section,'symbol':symbol,'frequency':frequency}


def apply_pending_navigation(state):
    pending=state.pop('pending_stock_navigation',None)
    if not pending or not pending.get('symbol'): return
    from portfolio import symbol_code
    symbol=symbol_code(pending['symbol'])
    section=pending['section']
    state['stock_symbol']=symbol
    if section=='Phân tích doanh nghiệp':
        state['business_search']=symbol
        state['business_symbol']=symbol
        state['business_manual']=symbol
        state['business_frequency']=pending.get('frequency') or 'Báo cáo năm'
    elif section=='Báo cáo tổng hợp':
        state['report_mode']='Tìm mã bất kỳ'
        state['report_search']=symbol
        state['report_manual']=symbol
        state['report_symbols']=[symbol]
        cached=state.get('stock_reports',{}).get(symbol)
        if cached: state['report_days']=cached['days']
    elif section=='Tin tức và sự kiện':
        state['updates_mode']='Tìm mã bất kỳ'
        state['updates_search']=symbol
        state['updates_manual']=symbol
        state['updates_symbols']=[symbol]
    elif section=='Phân tích cổ phiếu':
        state['symbols_input']=symbol
        state['manual_symbols']=symbol
        state['company_symbols']=[symbol]
