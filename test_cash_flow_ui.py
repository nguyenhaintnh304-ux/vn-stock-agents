from streamlit.testing.v1 import AppTest


def cash_app(kind='regular',missing=False):
    return AppTest.from_string(f'''
import streamlit as st
from test_cash_flow import sample_cash_snapshot
from cash_flow_ui import render_cash_flow
from business_ui import money_metric
st.caption('KIỂM THỬ DÒNG TIỀN GIẢ LẬP')
snapshot=sample_cash_snapshot({kind!r})
if {missing!r}:
    snapshot.cash_flow=None
render_cash_flow(snapshot,'2025',money_metric)
''',default_timeout=30).run()


def test_cash_ui_shows_signed_values_example_and_reconciliation():
    app=cash_app()
    assert not app.exception,app.exception
    assert any(m.label=='Tiền kinh doanh thuần · 2025' and m.value=='15,00 tỷ đ' for m in app.metric)
    assert any(m.label=='Tiền đầu tư thuần · 2025' and m.value=='-8,00 tỷ đ' for m in app.metric)
    text=' '.join(e.value for e in app.markdown)
    assert 'Ví dụ giả định' in text and 'Khớp trong sai số kiểm tra' in text
    assert '1,25 lần' in text and 'Chưa tách chi đầu tư' in ' '.join(c.value for c in app.caption)


def test_missing_and_bank_do_not_receive_generic_conversion():
    app=cash_app(missing=True)
    assert not app.exception,app.exception
    assert all(m.value=='Chưa có dữ liệu' for m in app.metric)
    assert any('Không thay bằng năm khác' in e.value for e in app.info)
    app=cash_app(kind='bank')
    assert not app.exception,app.exception
    text=' '.join(e.value for e in app.markdown)
    assert 'nghiệp vụ tài chính' in text and '1,25 lần' not in text
