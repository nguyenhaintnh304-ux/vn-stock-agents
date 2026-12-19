"""Private personal screens, independent from historical comparisons and AI context."""
from datetime import datetime
from decimal import Decimal
import sqlite3
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from catalog import load_catalog, search_companies
from explanations import number
from portfolio import PortfolioStore, fetch_valuation_quote, valuation, validate_quote, QuoteValidationError

VN=ZoneInfo('Asia/Ho_Chi_Minh')


def choose_symbol(companies, key):
    if not companies:
        return st.text_input('Mã cổ phiếu (3 chữ)',max_chars=3,key=key+'_manual').strip().upper()
    query=st.text_input('Tìm công ty hoặc mã',key=key+'_search',placeholder='Ví dụ: quân đội, MBB')
    return st.selectbox('Cổ phiếu',search_companies(companies,query),index=None,
                        placeholder='Chọn một công ty',format_func=lambda s:f'{s} — {companies[s]}',key=key+'_symbol')


def update_prices(symbols, fetcher, key):
    if st.button('Cập nhật giá cho danh sách này',key=key,disabled=not symbols,type='primary'):
        quotes=st.session_state.setdefault('personal_quotes',{})
        errors=st.session_state.setdefault('personal_quote_errors',{})
        with st.status('Đang lấy bảng giá FHSC…',expanded=True) as status:
            for symbol in symbols:
                try:
                    quote=fetcher(symbol)  # Never send the holding, price paid or quantity.
                    validate_quote(quote)
                    if quote['symbol'] != symbol:
                        raise ValueError('Mã giá không khớp.')
                    quotes[symbol]=quote
                    errors.pop(symbol,None)
                    st.write(f'{symbol}: đã lấy giá và mốc thời gian.')
                except Exception as exc:
                    errors[symbol]=(str(exc) if isinstance(exc,QuoteValidationError) else
                                    'Chưa cập nhật được. Kiểm tra kết nối/key/quyền nguồn; giá lưu trước đó (nếu có) vẫn được ghi rõ ngày.')
                    st.write(f'{symbol}: chưa lấy được giá mới.')
            status.update(label='Đã kết thúc cập nhật giá',state='complete',expanded=False)
    st.caption('Giá chỉ cập nhật khi bấm nút. Mỗi dòng ghi thời điểm giá từ nguồn và thời điểm lấy về; '
               'không dùng khoảng ngày phân tích lịch sử để định giá danh mục.')
    errors=st.session_state.get('personal_quote_errors',{})
    for symbol in symbols:
        if symbol in errors:
            st.warning(f'{symbol}: {errors[symbol]}')


def remove_control(store,section,symbols,key):
    if not symbols:
        return
    with st.expander('Bỏ một mã khỏi danh sách này'):
        selected=st.selectbox('Mã muốn bỏ',symbols,key=key+'_remove_symbol')
        confirmed=st.checkbox('Tôi muốn bỏ mã này khỏi danh sách đang xem',key=key+'_confirm')
        if st.button('Bỏ mã đã chọn',disabled=not confirmed,key=key+'_remove'):
            store.remove(section,selected)
            st.session_state['personal_notice']='Đã bỏ mã khỏi danh sách đang xem. Danh sách còn lại không bị thay đổi.'
            st.rerun()


def render_personal_page(section,today,store=None,fetcher=fetch_valuation_quote,legacy=False):
    store=store or PortfolioStore()
    if section=='Danh mục của tôi' and not legacy:
        st.title('Danh mục của tôi')
        from transaction_ui import render_transactions
        render_transactions(store.path,today,fetcher)
        with st.expander('Thông tin nắm giữ đã nhập theo cách cũ'):
            st.info('Phần này được giữ riêng và không cộng vào tổng lịch sử giao dịch mới. '
                    'Muốn theo dõi tiếp từ số đang giữ, tự nhập một Số dư đầu kỳ với ngày chốt và giá vốn tương ứng; '
                    'hoặc nhập đủ lịch sử mua/bán. Không nhập cả hai cho cùng số cổ phiếu.')
            try:
                old=store.holdings()
                if old:
                    frame=pd.DataFrame([{'Mã':r['symbol'],'Số lượng':r['quantity'],'Giá vốn':r['average_price']} for r in old])
                    st.dataframe(frame,hide_index=True)
                    st.download_button('Tải số đang giữ cũ để nhập số dư đầu kỳ',frame.to_csv(index=False).encode('utf-8-sig'),
                                       file_name='so-du-cu.csv',mime='text/csv')
                else:st.caption('Không có thông tin nắm giữ theo cách nhập cũ.')
            except (ValueError,OSError,sqlite3.Error):st.warning('Chưa đọc được thông tin cũ; dữ liệu không bị ghi đè.')
        return
    st.header(section)
    st.caption('Giá mua và số lượng chỉ lưu trên máy này; không gửi cho AI hay nguồn giá. '
               'Danh mục được giữ lại khi đóng/mở ứng dụng.')
    if 'personal_notice' in st.session_state:
        st.success(st.session_state.pop('personal_notice'))
    try:
        holdings=store.holdings() if section=='Danh mục của tôi' else []
        watches=store.watchlist()
    except (sqlite3.Error,OSError,ValueError):
        st.error('Chưa mở được tệp danh mục trên máy. Không tự đặt lại hoặc ghi đè dữ liệu; kiểm tra quyền truy cập thư mục data.')
        return
    companies={}
    try:
        if 'company_catalog' not in st.session_state:
            st.session_state['company_catalog']=load_catalog()
        companies=st.session_state['company_catalog'].companies
    except ValueError:
        st.info('Chưa có tên công ty; bạn vẫn nhập mã để lưu danh sách.')
    if section=='Cổ phiếu quan tâm':
        symbol=choose_symbol(companies,'watch_add')
        if st.button('Thêm vào danh sách quan tâm',disabled=not symbol):
            try:
                store.add_watch(symbol)
                st.session_state['personal_notice']='Đã lưu mã quan tâm trên máy.'
                st.rerun()
            except (ValueError,sqlite3.Error,OSError) as exc:
                st.error(str(exc) if isinstance(exc,ValueError) else 'Chưa lưu được mã. Dữ liệu cũ được giữ nguyên.')
        if not watches:
            st.info('Danh sách đang trống. Tìm và thêm công ty bạn muốn theo dõi.')
            return
        update_prices(watches,fetcher,'watch_refresh')
        rows=[]
        for symbol in watches:
            row={'Mã':symbol,'Công ty':companies.get(symbol,symbol),'Giá gần nhất (đồng/cp)':None,
                 'Thời điểm giá (VN)':None,'Lấy về lúc':None,'Trạng thái':'Chưa có giá'}
            quote=st.session_state.get('personal_quotes',{}).get(symbol)
            if quote:
                try:
                    price,stamp=validate_quote(quote)
                    row.update({'Giá gần nhất (đồng/cp)':float(price),'Thời điểm giá (VN)':stamp.isoformat(),
                                'Lấy về lúc':quote['fetched_at'],'Trạng thái':'Giá bảng giá FHSC; kiểm tra mốc thời gian'})
                    if quote.get('stale_source'):
                        row['Trạng thái']='Nguồn đánh dấu giá có thể cũ; kiểm tra lại'
                    elif stamp > datetime.now(VN):
                        row['Trạng thái']='Đồng hồ nguồn trước máy vài giây (tối đa 60 giây)'
                except (ValueError,KeyError,TypeError):
                    row['Trạng thái']='Giá lưu chưa hợp lệ; cập nhật lại'
            if symbol in st.session_state.get('personal_quote_errors',{}) and row['Giá gần nhất (đồng/cp)'] is not None:
                row['Trạng thái']='Cập nhật thất bại; đang dùng giá lưu theo thời điểm ghi trong bảng'
            rows.append(row)
        st.dataframe(pd.DataFrame(rows),hide_index=True,width='stretch')
        def open_updates():
            st.session_state['app_section']='Tin tức và sự kiện'
            st.session_state['updates_mode']='Từ danh sách quan tâm'
            if 'main_section' in st.session_state:
                st.session_state.update(main_section='Tìm cổ phiếu',batch_mode=True,batch_view='Tin tức')
        st.button('Đọc tin tức và sự kiện các mã quan tâm',on_click=open_updates)
        def open_reports():
            st.session_state['app_section']='Báo cáo tổng hợp'
            st.session_state['report_mode']='Từ danh sách quan tâm'
            if 'main_section' in st.session_state:
                st.session_state.update(main_section='Tìm cổ phiếu',batch_mode=True,batch_view='Báo cáo đầy đủ')
        st.button('Tạo báo cáo tổng hợp các mã quan tâm',on_click=open_reports)
        remove_control(store,'watchlist',watches,'watch')
        return

    st.info('Nhập **giá mua bình quân bằng đồng/cổ phiếu** và **tổng số cổ phiếu hiện còn nắm giữ**. '
            'Ví dụ 20.000 đồng thì nhập 20000, không nhập 20. Đây là sổ theo dõi tự nhập.')
    existing={row['symbol']:row for row in holdings}
    action=st.selectbox('Thêm mới hoặc sửa khoản đang nắm giữ',['Thêm cổ phiếu mới']+list(existing),key='holding_edit')
    current=existing.get(action)
    symbol=current['symbol'] if current else choose_symbol(companies,'holding_add')
    if current:
        st.caption('Đang sửa '+current['symbol']+' — '+companies.get(current['symbol'],current['symbol']))
    key='holding_form_'+(current['symbol'] if current else 'new')
    with st.form(key):
        price=st.number_input('Giá mua bình quân (đồng/cổ phiếu)',min_value=0.0,max_value=1_000_000_000.0,
                              value=float(current['average_price']) if current else None,step=100.0,format='%.2f',key=key+'_price')
        quantity=st.number_input('Số cổ phiếu đang nắm giữ',min_value=1,max_value=1_000_000_000,
                                 value=int(current['quantity']) if current else None,step=1,key=key+'_quantity')
        opened=st.date_input('Ngày bắt đầu nắm giữ (tùy chọn)',value=current['opened_on'] if current and current['opened_on'] else None,
                             max_value=today,key=key+'_opened')
        st.caption('Lưu mã đã có sẽ THAY giá bình quân và tổng số lượng, không cộng thêm một lần mua. '
                   'Khi có chia tách/cổ tức cổ phiếu, hãy cập nhật số lượng và giá vốn theo tài khoản của bạn.')
        saved=st.form_submit_button('Lưu khoản nắm giữ')
    if saved:
        try:
            store.save_holding(symbol,price,quantity,opened)
            st.session_state['personal_notice']='Đã lưu khoản nắm giữ trên máy. Bấm cập nhật giá để xem lãi/lỗ tham khảo.'
            st.rerun()
        except (ValueError,sqlite3.Error,OSError) as exc:
            st.error(str(exc) if isinstance(exc,ValueError) else 'Chưa lưu được danh mục; dữ liệu cũ được giữ nguyên.')
    if not holdings:
        st.info('Chưa có khoản nắm giữ. Ứng dụng không tạo danh mục mẫu thay cho dữ liệu của bạn.')
        return
    update_prices(list(existing),fetcher,'holding_refresh')
    result=valuation(holdings,st.session_state.get('personal_quotes',{}))
    cost_col,value_col,pnl_col=st.columns(3)
    cost_col.metric('Giá vốn đã nhập',number(result['total_cost_vnd'],0)+' đ')
    if result['complete']:
        value_col.metric('Giá trị theo các giá đang hiển thị',number(result['total_value_vnd'],0)+' đ')
        pnl_col.metric('Lãi/lỗ chưa thực hiện, trước phí',number(result['total_pnl_vnd'],0,signed=True)+' đ',
                       number(result['total_pnl_pct'],signed=True)+'%')
    else:
        value_col.metric('Giá trị danh mục','Chưa đủ giá')
        pnl_col.metric('Lãi/lỗ toàn danh mục','Chưa đủ giá')
        st.warning('Chưa tính tổng giá trị và tổng lãi/lỗ vì có mã thiếu giá hợp lệ. Các dòng đủ giá vẫn xem được riêng.')
    rows=[]
    for row in result['rows']:
        status=row['status']
        if row['symbol'] in st.session_state.get('personal_quote_errors',{}) and row['price_vnd'] is not None:
            status='Cập nhật thất bại; đang dùng giá lưu. '+status
        rows.append({'Mã':row['symbol'],'Công ty':companies.get(row['symbol'],row['symbol']),
                     'Giá mua bình quân (đồng/cp)':float(Decimal(row['average_price'])),
                     'Số cổ phiếu':row['quantity'],'Giá vốn (đồng)':float(row['cost_vnd']),
                     'Giá bảng giá (đồng/cp)':float(row['price_vnd']) if row['price_vnd'] is not None else None,
                     'Giá trị (đồng)':float(row['value_vnd']) if row['value_vnd'] is not None else None,
                     'Lãi/lỗ trước phí (đồng)':float(row['pnl_vnd']) if row['pnl_vnd'] is not None else None,
                     'Lãi/lỗ (%)':float(row['pnl_pct']) if row['pnl_pct'] is not None else None,
                     'Thời điểm giá (VN)':row['observed_at'],'Lấy về lúc':row['fetched_at'],'Trạng thái':status})
    st.dataframe(pd.DataFrame(rows),hide_index=True,width='stretch',
                 column_order=['Mã','Số cổ phiếu','Giá mua bình quân (đồng/cp)','Giá bảng giá (đồng/cp)',
                               'Lãi/lỗ trước phí (đồng)','Lãi/lỗ (%)','Thời điểm giá (VN)',
                               'Giá vốn (đồng)','Giá trị (đồng)','Trạng thái','Lấy về lúc','Công ty'],
                 column_config={'Lãi/lỗ (%)':st.column_config.NumberColumn(format='%.2f'),
                                'Giá mua bình quân (đồng/cp)':st.column_config.NumberColumn(format='%.2f'),
                                'Giá bảng giá (đồng/cp)':st.column_config.NumberColumn(format='%.2f'),
                                'Lãi/lỗ trước phí (đồng)':st.column_config.NumberColumn(format='%.2f')})
    st.caption('Lãi/lỗ = (giá bảng giá − giá mua bình quân) × số cổ phiếu. Tỷ lệ = lãi/lỗ ÷ giá vốn × 100. '
               'Tỷ lệ toàn danh mục tính trên tổng vốn, không lấy trung bình các tỷ lệ từng mã.')
    st.warning('Đây là lãi/lỗ chưa thực hiện tham khảo từ thông tin bạn nhập, chưa gồm phí, thuế, cổ tức và các quyền khác. '
               'Các giá có thể thuộc những thời điểm khác nhau; đối chiếu ngày giá từng mã và tài khoản chứng khoán. '
               'Không dùng giá OHLCV lịch sử có thể đã điều chỉnh để định giá phần này.')
    remove_control(store,'holdings',list(existing),'holding')
