"""Beginner transaction entry, private file import, and ledger-only valuation."""
from decimal import Decimal
import sqlite3

import pandas as pd
import streamlit as st

from explanations import number
from transaction_ledger import TransactionStore,calculate_ledger,value_positions,validate_trade
from portfolio_import_ui import render_import


def choose_portfolio_mode(mode):
    st.session_state['portfolio_mode']=mode


def open_portfolio(mode):
    from navigation import navigate
    choose_portfolio_mode(mode)
    navigate('Danh mục của tôi')


def empty_portfolio():
    for index,(col,label,note) in enumerate(zip(st.columns(3),['Vốn ở số cổ phiếu đang giữ','Lãi/lỗ số đang giữ','Lãi/lỗ từ các lần đã bán'],
                              ['Xuất hiện sau khi có giao dịch','Cần số đang giữ và giá hợp lệ','Dựa trên lịch sử bạn nhập'])):
        with col.container(key='panel_stat_'+str(index)):st.metric(label,'—');st.caption(note)
    with st.container(key='panel_portfolio_welcome'):
        st.subheader('Bắt đầu bằng cách thuận tiện cho bạn')
        st.write('Không cần tự tính giá bình quân. Bạn ghi đúng từng lần mua/bán; ứng dụng tổng hợp phần còn lại.')
        for col,title,text,mode in zip(st.columns(2),['Ghi một lần mua hoặc bán','Tôi đã có file danh mục'],
                ['Ngày nào, giá bao nhiêu, số lượng và phí thực tế. Mỗi lần được giữ thành một dòng riêng.',
                 'Nhập Excel hoặc CSV. Agent giúp ghép cột; bạn kiểm tra lại trước khi lưu.'],['Nhập giao dịch','Nhập file']):
            with col.container(key='panel_start_entry' if mode=='Nhập giao dịch' else 'panel_start_upload'):
                st.subheader(title);st.write(text)
                st.button(mode+' →',type='primary' if mode=='Nhập giao dịch' else 'secondary',
                          on_click=choose_portfolio_mode,args=(mode,),width='stretch')


def render_trade_entry(store,today):
    pending=st.session_state.get('ledger_pending_trade')
    if pending:
        st.subheader('Kiểm tra lại trước khi lưu')
        st.dataframe(pd.DataFrame([{'Ngày':pending['date'],'Mã':pending['symbol'],
            'Loại':{'BUY':'Mua','SELL':'Bán','OPENING':'Số dư đầu kỳ'}[pending['kind']],
            'Số cổ phiếu':pending['quantity'],'Giá mỗi cổ phiếu (đồng)':pending['price'],
            'Phí cả giao dịch (đồng)':pending['fee'],'Thuế cả giao dịch (đồng)':pending['tax']}]),hide_index=True)
        st.caption('Chỉ nút Xác nhận lưu bên dưới mới ghi vào lịch sử trên máy. Không đặt lệnh giao dịch.')
        left,right=st.columns(2)
        def edit():
            st.session_state['trade_draft']=st.session_state.pop('ledger_pending_trade')
        left.button('← Sửa lại',on_click=edit)
        if right.button('Xác nhận lưu giao dịch',type='primary'):
            try:
                store.save([pending],allow_duplicates=st.session_state.get('ledger_pending_duplicate',False))
                st.session_state.pop('ledger_pending_trade',None)
                st.session_state['ledger_notice']='Đã lưu giao dịch. Các con số được tính từ lịch sử thực tế bạn nhập.'
                st.session_state['portfolio_after_save']='Tổng quan & lịch sử'
                st.rerun()
            except (ValueError,OSError,sqlite3.Error) as exc:st.error(str(exc) if isinstance(exc,ValueError) else 'Chưa lưu được; dữ liệu cũ được giữ nguyên.')
        return
    draft=st.session_state.pop('trade_draft',None)
    if draft:
        from datetime import date
        for field,value in draft.items():
            key={'date':'trade_date','symbol':'trade_symbol','kind':'trade_kind','quantity':'trade_quantity',
                 'price':'trade_price','fee':'trade_fee','tax':'trade_tax','reference':'trade_reference'}[field]
            st.session_state[key]=date.fromisoformat(value) if field=='date' else float(value) if field in ('price','fee','tax') else value
    main,guide=st.columns([1.7,1])
    with guide.container(key='panel_trade_guide'):
        st.html('<p class="hub-kicker">BẠN CHỈ CẦN NHẬP SỐ THẬT</p>')
        st.subheader('Mỗi lần mua là một dòng')
        st.write('Mua ở hai mức giá khác nhau? Ghi hai lần, đúng ngày và đúng giá. Ứng dụng giữ nguyên cả hai.')
        st.caption('Vốn trung bình chỉ do ứng dụng tự tính để tổng hợp, không phải số bạn phải biết trước.')
        with st.expander('Tôi đã giữ cổ phiếu từ trước?'):
            st.write('Nhập đủ lịch sử hoặc chọn Số dư đầu kỳ với ngày chốt và giá vốn có sẵn. Không ghi số dư đó thêm một lần mua mới.')
    with main:
        st.subheader('Ghi lại một lần mua hoặc bán')
        st.caption('Giá là giá của chính lần khớp này. Các lần cùng ngày được giữ theo thứ tự bạn nhập.')
        with st.form('transaction_entry'):
            a,b=st.columns(2)
            day=a.date_input('Ngày giao dịch',value=today,max_value=today,key='trade_date')
            symbol=b.text_input('Mã cổ phiếu',max_chars=3,key='trade_symbol',placeholder='FPT')
            kind=st.selectbox('Bạn đã mua hay bán?',['BUY','SELL','OPENING'],format_func=lambda k:{'BUY':'Mua','SELL':'Bán','OPENING':'Số dư đầu kỳ (không phải giao dịch mua)'}[k],key='trade_kind')
            a,b=st.columns(2)
            quantity=a.number_input('Số cổ phiếu của lần này',min_value=1,max_value=1_000_000_000,value=None,step=1,key='trade_quantity')
            price=b.number_input('Giá mua/bán mỗi cổ phiếu (đồng)',min_value=0.01,max_value=1_000_000_000.0,value=None,format='%.2f',key='trade_price')
            a,b=st.columns(2)
            fee=a.number_input('Phí của cả giao dịch (đồng)',min_value=0.0,max_value=1_000_000_000.0,value=0.0,format='%.2f',key='trade_fee')
            tax=b.number_input('Thuế của cả giao dịch (đồng)',min_value=0.0,max_value=1_000_000_000.0,value=0.0,format='%.2f',key='trade_tax')
            with st.expander('Tham chiếu và lần khớp giống nhau (nếu cần)'):
                reference=st.text_input('Mã giao dịch tham chiếu (nếu có)',max_chars=100,key='trade_reference')
                duplicate=st.checkbox('Nếu trùng với dòng đã nhập, tôi xác nhận đây là một lần khớp khác thật sự.',key='trade_duplicate')
            st.caption('Phí/thuế là tiền đồng của cả giao dịch, không phải %. Kiểm tra số 0 trước khi lưu. Số dư đầu kỳ dùng giá vốn sẵn có và phí/thuế bằng 0.')
            submitted=st.form_submit_button('Kiểm tra trước khi lưu',type='primary',width='stretch')
        if submitted:
            try:
                trade=validate_trade(dict(date=day,symbol=symbol,kind=kind,quantity=quantity,price=price,fee=fee,tax=tax,reference=reference))
                store.preview([trade])
                st.session_state['ledger_pending_trade']=trade
                st.session_state['ledger_pending_duplicate']=duplicate
                st.rerun()
            except (ValueError,OSError,sqlite3.Error) as exc:st.error(str(exc) if isinstance(exc,ValueError) else 'Chưa kiểm tra được; dữ liệu cũ được giữ nguyên.')


def render_transactions(path,today,fetcher):
    store=TransactionStore(path)
    st.write('Theo dõi điều bạn đã mua, đã bán và số cổ phiếu còn giữ.')
    if 'portfolio_after_save' in st.session_state:choose_portfolio_mode(st.session_state.pop('portfolio_after_save'))
    if 'ledger_notice' in st.session_state:st.success(st.session_state.pop('ledger_notice'))
    try:rows=store.rows();snapshot=calculate_ledger(rows)
    except (ValueError,OSError,sqlite3.Error):st.error('Chưa mở được lịch sử giao dịch; dữ liệu cũ được giữ nguyên.');return
    summary,entry,upload=st.tabs(['Tổng quan & lịch sử','Nhập giao dịch','Nhập file'],key='portfolio_mode',on_change='rerun')
    with entry:
        if entry.open:render_trade_entry(store,today)
    with upload:
        if upload.open:render_import(store,today)
    if not summary.open:return
    with summary:
        if not rows:empty_portfolio();return
        st.metric('Lãi/lỗ đã chốt từ các lần bán đã nhập',number(snapshot['realized'],0,signed=True)+' đ')
        st.caption('Đã trừ phí/thuế bán và phân bổ giá vốn gồm chi phí mua. Không bao gồm lãi/lỗ trước số dư đầu kỳ, cổ tức, quyền hoặc dữ liệu chưa nhập.')
        positions=[p for p in snapshot['positions'] if p['quantity']]
        from portfolio_ui import update_prices
        update_prices([p['symbol'] for p in positions],fetcher,'ledger_refresh')
        result=value_positions(snapshot,st.session_state.get('personal_quotes',{}))
        a,b,c=st.columns(3)
        a.metric('Vốn còn ở số cổ phiếu đang giữ',number(result['cost'],0)+' đ')
        b.metric('Giá trị theo giá đang hiển thị',number(result['value'],0)+' đ' if result['complete'] else 'Chưa đủ giá')
        c.metric('Lãi/lỗ số đang giữ',number(result['unrealized'],0,signed=True)+' đ' if result['complete'] else 'Chưa đủ giá')
        if positions:
            display=[]
            for p in result['rows']:
                display.append({'Mã':p['symbol'],'Số đang giữ':p['quantity'],'Vốn trung bình mỗi cổ phiếu (đồng)':float(p['average_price']),
                                'Vốn còn lại (đồng)':float(p['cost']),'Giá nguồn (đồng)':float(p['price']) if p['price'] is not None else None,
                                'Lãi/lỗ đang giữ (đồng)':float(p['unrealized']) if p['unrealized'] is not None else None,
                                'Ngày giá':p['observed_at'],'Trạng thái':p['status']})
            st.dataframe(pd.DataFrame(display),hide_index=True,width='stretch')
        st.caption('Vốn trung bình do ứng dụng tự tính sau mỗi lần mua; bạn không phải nhập con số này. '
                   'Phí/thuế mua cộng vào vốn; khi bán, phân bổ vốn theo số lượng bán và trừ phí/thuế bán. '
                   'Lãi/lỗ số đang giữ chưa trừ phí/thuế của lần bán trong tương lai. Đây là cách theo dõi, cần đối chiếu sao kê công ty chứng khoán.')
        labels={'BUY':'Mua','SELL':'Bán','OPENING':'Số dư đầu kỳ'}
        history=pd.DataFrame([{'Ngày':r['date'],'Mã':r['symbol'],'Loại':labels[r['kind']],'Số cổ phiếu':r['quantity'],
                               'Giá mỗi cổ phiếu (đồng)':r['price'],'Phí (đồng)':r['fee'],'Thuế (đồng)':r['tax'],'Tham chiếu':r['reference']} for r in rows])
        st.subheader('Các giao dịch đã lưu')
        st.dataframe(history,hide_index=True,width='stretch')
        exported=[{k:r[k] for k in ('date','symbol','kind','quantity','price','fee','tax','reference')} for r in rows]
        for r in exported:
            if r['reference'].lstrip().startswith(('=','+','-','@')):r['reference']="'"+r['reference']
        st.download_button('Tải lịch sử giao dịch CSV',pd.DataFrame(exported).to_csv(index=False).encode('utf-8-sig'),
                           file_name='lich-su-giao-dich.csv',mime='text/csv')
