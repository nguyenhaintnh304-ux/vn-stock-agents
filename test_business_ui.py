from streamlit.testing.v1 import AppTest


def app_for(kind='regular',partial=False):
    symbol='MBB' if kind=='bank' else 'FPT'
    return AppTest.from_string(f'''
import streamlit as st
from catalog import CompanyCatalog
from test_business import sample_snapshot
from business_ui import render_business_page
st.caption('KIỂM THỬ DỮ LIỆU DOANH NGHIỆP GIẢ LẬP')
st.session_state['company_catalog']=CompanyCatalog({{'FPT':'FPT','MBB':'Ngân hàng Quân Đội'}},'2026-12-10T10:00:00+07:00')
def fetcher(symbol,progress=None):
    snapshot=sample_snapshot(symbol,{kind!r})
    if {partial!r}:
        snapshot.balance=None
        snapshot.summary=None
        snapshot.errors={{'balance':'Chưa lấy được bảng cân đối kế toán.'}}
    return snapshot
render_business_page(fetcher=fetcher)
''',default_timeout=30),symbol


def test_load_annual_business_and_change_pe_assumption():
    app,symbol=app_for()
    app.run()
    next(s for s in app.selectbox if s.label=='Doanh nghiệp').set_value(symbol).run()
    next(b for b in app.button if b.label=='Tải báo cáo doanh nghiệp').click().run()
    assert not app.exception,app.exception
    assert any(m.label=='Doanh thu thuần · 2025' and m.value=='120,00 tỷ đ' for m in app.metric)
    next(n for n in app.number_input if n.label=='P/E giả định 1 (lần)').set_value(10.0).run()
    assert not app.exception,app.exception
    table=next(d.value for d in app.dataframe if 'Giá theo giả định (đồng/cp)' in d.value.columns)
    assert table.iloc[0]['Giá theo giả định (đồng/cp)']==50000


def test_bank_labels_and_partial_fetch_do_not_fabricate_debt_or_valuation():
    app,symbol=app_for('bank',partial=True)
    app.run()
    next(s for s in app.selectbox if s.label=='Doanh nghiệp').set_value(symbol).run()
    next(b for b in app.button if b.label=='Tải báo cáo doanh nghiệp').click().run()
    assert not app.exception,app.exception
    assert any(m.label=='Tổng thu nhập hoạt động · 2025' for m in app.metric)
    assert any(m.label=='Tổng nợ phải trả · 2025' and m.value=='Chưa có dữ liệu' for m in app.metric)
    assert any('Chưa có bảng P/E/P/B' in i.value for i in app.info)
