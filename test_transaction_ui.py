from streamlit.testing.v1 import AppTest
from transaction_ledger import TransactionStore


def test_manual_entry_uses_actual_trade_price_no_fetch_and_preserves_old_holdings(tmp_path):
    path=tmp_path/'private-fixture.db'
    ui=AppTest.from_string('''
from datetime import date
import streamlit as st
from portfolio import PortfolioStore
from portfolio_ui import render_personal_page
def forbidden(*a,**k):raise AssertionError('Saving a trade must not fetch prices')
render_personal_page('Danh mục của tôi',date(2026,12,13),store=PortfolioStore(st.session_state['path']),fetcher=forbidden)
''',default_timeout=30)
    ui.session_state['path']=str(path)
    ui.run()
    assert not ui.exception,ui.exception
    next(b for b in ui.button if b.label=='Nhập giao dịch →').click().run()
    assert not ui.exception,ui.exception
    next(t for t in ui.text_input if t.key=='trade_symbol').set_value('FPT')
    next(n for n in ui.number_input if n.key=='trade_quantity').set_value(100)
    next(n for n in ui.number_input if n.key=='trade_price').set_value(20000.0)
    next(n for n in ui.number_input if n.key=='trade_fee').set_value(10000.0)
    next(b for b in ui.button if b.label=='Kiểm tra trước khi lưu').click().run()
    assert not ui.exception,ui.exception
    assert not TransactionStore(path).rows() # Preview must not write anything.
    next(b for b in ui.button if b.label=='← Sửa lại').click().run()
    assert not ui.exception,ui.exception
    assert next(n for n in ui.number_input if n.key=='trade_price').value==20000
    next(b for b in ui.button if b.label=='Kiểm tra trước khi lưu').click().run()
    next(b for b in ui.button if b.label=='Xác nhận lưu giao dịch').click().run()
    assert not ui.exception,ui.exception
    rows=TransactionStore(path).rows()
    assert len(rows)==1 and rows[0]['price']=='20000.0' and rows[0]['fee']=='10000.0'
    assert any(m.label=='Lãi/lỗ đã chốt từ các lần bán đã nhập' for m in ui.metric)


def test_import_requires_units_and_confirmation_and_is_idempotent(tmp_path):
    ui=AppTest.from_string('''
from datetime import date
import streamlit as st
from transaction_ledger import TransactionStore
from portfolio_import_ui import render_import
def agent(*a):raise AssertionError('AI only runs after explicit button')
render_import(TransactionStore(st.session_state['path']),date(2026,12,13),agent_reader=agent)
''',default_timeout=30)
    path=tmp_path/'fixture.db';ui.session_state['path']=str(path)
    ui.run()
    ui.file_uploader[0].set_value(('trades.csv',b'date,symbol,kind,quantity,price,fee,tax\n2026-01-02,FPT,BUY,100,20000,10000,0\n','text/csv')).run()
    assert not ui.exception,ui.exception
    assert not TransactionStore(path).rows()
    next(s for s in ui.selectbox if s.label=='Dấu phân cách số trong file').set_value('plain').run()
    next(s for s in ui.selectbox if s.label=='Đơn vị cột giá').set_value(1).run()
    assert not ui.exception,ui.exception
    save=next(b for b in ui.button if b.label=='Xác nhận nhập 1 dòng')
    assert save.disabled
    next(c for c in ui.checkbox if c.label.startswith('Tôi đã kiểm tra ngày')).check().run()
    next(b for b in ui.button if b.label=='Xác nhận nhập 1 dòng').click().run()
    assert not ui.exception,ui.exception
    assert len(TransactionStore(path).rows())==1
    next(b for b in ui.button if b.label=='Xác nhận nhập 1 dòng').click().run()
    assert any('đã được nhập' in e.value for e in ui.error)
    assert len(TransactionStore(path).rows())==1
    next(s for s in ui.selectbox if s.label=='Đơn vị cột giá').set_value(1000).run()
    assert next(b for b in ui.button if b.label=='Xác nhận nhập 1 dòng').disabled
