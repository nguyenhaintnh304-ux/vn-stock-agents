from pathlib import Path

from streamlit.testing.v1 import AppTest

from portfolio import PortfolioStore


def ui(tmp_path, section, partial=False):
    # Isolated fixture DB: never open or edit the user's real private database.
    path=tmp_path/'fixture-portfolio.sqlite3'
    script=f'''
from datetime import date
import streamlit as st
from portfolio import PortfolioStore
from portfolio_ui import render_personal_page
from catalog import CompanyCatalog
st.caption('KIỂM THỬ DỮ LIỆU GIẢ LẬP - không phải danh mục thật')
st.session_state['company_catalog']=CompanyCatalog({{'MBB':'Ngân hàng Quân Đội','BID':'Ngân hàng BIDV'}},'2026-12-10T10:00:00+07:00')
def fetcher(symbol):
    if ({partial!r} or st.session_state.get('fail_refresh',False)) and symbol=='BID':
        raise RuntimeError('private error details must not be shown')
    st.session_state.setdefault('requested_symbols',[]).append(symbol)
    return {{'symbol':symbol,'price_vnd':'22000','unit':'vnd_per_share','source':'FHSC / Finhay',
             'observed_at':'2026-12-09T15:00:00+07:00','fetched_at':'2026-12-10T10:00:00+07:00'}}
render_personal_page({section!r},date(2026,12,10),store=PortfolioStore({str(path)!r}),fetcher=fetcher,legacy=True)
'''
    return AppTest.from_string(script,default_timeout=30),PortfolioStore(path)


def test_save_and_edit_form_persists_inputs_without_automatic_market_fetch(tmp_path):
    app,store=ui(tmp_path,'Danh mục của tôi')
    app.run()
    next(s for s in app.selectbox if s.label=='Cổ phiếu').set_value('MBB').run()
    next(n for n in app.number_input if n.label=='Giá mua bình quân (đồng/cổ phiếu)').set_value(20000.0)
    next(n for n in app.number_input if n.label=='Số cổ phiếu đang nắm giữ').set_value(100)
    next(b for b in app.button if b.label=='Lưu khoản nắm giữ').click().run()
    assert not app.exception,app.exception
    assert store.holdings()[0]['quantity']==100
    assert 'requested_symbols' not in app.session_state
    next(b for b in app.button if b.label=='Cập nhật giá cho danh sách này').click().run()
    assert not app.exception,app.exception
    assert app.session_state['requested_symbols']==['MBB']
    assert any(m.value=='+200.000 đ' for m in app.metric)
    next(s for s in app.selectbox if s.label=='Thêm mới hoặc sửa khoản đang nắm giữ').set_value('MBB').run()
    next(n for n in app.number_input if n.label=='Số cổ phiếu đang nắm giữ').set_value(50)
    next(b for b in app.button if b.label=='Lưu khoản nắm giữ').click().run()
    assert not app.exception,app.exception
    assert store.holdings()[0]['quantity']==50


def test_missing_quote_blocks_total_but_keeps_priced_row(tmp_path):
    app,store=ui(tmp_path,'Danh mục của tôi',partial=True)
    store.save_holding('MBB',20000,100,'2026-12-01')
    store.save_holding('BID',30000,100)
    app.run()
    next(b for b in app.button if b.label=='Cập nhật giá cho danh sách này').click().run()
    assert not app.exception,app.exception
    assert sum(m.value=='Chưa đủ giá' for m in app.metric)==2
    assert any('BID' in w.value and 'Chưa cập nhật được' in w.value for w in app.warning)
    assert all('private error' not in w.value for w in app.warning)
    next(s for s in app.selectbox if s.label=='Thêm mới hoặc sửa khoản đang nắm giữ').set_value('MBB').run()
    assert not app.exception,app.exception
    assert str(app.date_input[0].value)=='2026-12-01'


def test_watchlist_is_independent_and_reopens(tmp_path):
    app,store=ui(tmp_path,'Cổ phiếu quan tâm')
    app.run()
    next(s for s in app.selectbox if s.label=='Cổ phiếu').set_value('MBB').run()
    next(b for b in app.button if b.label=='Thêm vào danh sách quan tâm').click().run()
    assert not app.exception,app.exception
    assert store.watchlist()==['MBB'] and store.holdings()==[]
    next(b for b in app.button if b.label=='Cập nhật giá cho danh sách này').click().run()
    assert not app.exception,app.exception
    assert app.session_state['requested_symbols']==['MBB']


def test_failed_refresh_discloses_cached_price_instead_of_zeroing_it(tmp_path):
    app,store=ui(tmp_path,'Danh mục của tôi')
    store.save_holding('MBB',20000,100)
    store.save_holding('BID',20000,100)
    app.run()
    next(b for b in app.button if b.label=='Cập nhật giá cho danh sách này').click().run()
    app.session_state['fail_refresh']=True
    next(b for b in app.button if b.label=='Cập nhật giá cho danh sách này').click().run()
    assert not app.exception,app.exception
    assert any(m.value=='+400.000 đ' for m in app.metric)
    table=app.dataframe[0].value
    assert 'đang dùng giá lưu' in table.loc[table['Mã'].eq('BID'),'Trạng thái'].iloc[0]
