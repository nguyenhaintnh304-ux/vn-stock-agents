from streamlit.testing.v1 import AppTest

from report_downloads import html_report
from stock_report import build_report
from test_stock_report import report_input,NOW


def test_html_report_preserves_facts_but_cannot_execute_source_html():
    report=build_report(report_input(),NOW)
    report['highlights'].append('<script>alert("injected")</script> [bad](javascript:alert(1))')
    result=html_report(report)
    assert '<h1>FPT' in result
    assert 'Điểm đáng chú ý</h2>' in result
    assert '<script>' not in result
    assert 'href="javascript:' not in result
    assert '&lt;script&gt;' in result
    assert 'Content-Security-Policy' in result
    assert report['fetched_at'] in result


def key_form(fails=False):
    return AppTest.from_string(f'''
from types import SimpleNamespace
from unittest.mock import patch
import streamlit as st
from key_setup_ui import render_key_setup
def saver(value,issued):
    st.session_state['saved_test_value']=value
    if {fails!r}: raise RuntimeError('DO_NOT_ECHO_TEST_CREDENTIAL')
with patch('streamlit.context',SimpleNamespace(url='http://127.0.0.1:8501')):
    render_key_setup(saver=saver)
''',default_timeout=30).run()


def test_key_form_is_explicit_masked_and_errors_do_not_echo_credentials():
    ui=key_form(True)
    assert 'saved_test_value' not in ui.session_state
    field=next(t for t in ui.text_input if t.key=='fhsc_new_key')
    assert field.proto.type==field.proto.PASSWORD
    field.set_value('DO_NOT_ECHO_TEST_CREDENTIAL')
    next(b for b in ui.button if b.label=='Lưu khóa trên máy').click().run()
    assert not ui.exception,ui.exception
    assert ui.error
    assert not any('DO_NOT_ECHO_TEST_CREDENTIAL' in e.value for e in ui.error)
    assert ui.session_state['fhsc_new_key']==''


def test_suggestion_only_fills_form_without_loading_market_data():
    ui=AppTest.from_string('''
from unittest.mock import patch
from price_ui import render_price_page
def forbidden(*a,**k):raise AssertionError('Suggestions must not fetch data')
with patch('price_ui.fetch_prices',side_effect=forbidden):
    render_price_page('FPT')
''',default_timeout=30).run()
    next(b for b in ui.button if b.label=='So sánh FPT và MBB · 6 tháng').click().run()
    assert not ui.exception,ui.exception
    assert next(t for t in ui.text_input if t.key=='quick_request').value=='So sánh FPT và MBB trong 6 tháng gần nhất'
    assert 'analysis' not in ui.session_state


def test_sample_submission_routes_to_comparison_and_loads_only_after_confirmation():
    ui=AppTest.from_string('''
from unittest.mock import patch
import pandas as pd
import streamlit as st
from catalog import CompanyCatalog
from market_data import PriceData
from price_ui import render_price_page
from stock_hub_ui import render_stock_hub
st.session_state.setdefault('stock_symbol','FPT')
st.session_state.setdefault('stock_view','Giá')
st.session_state['company_catalog']=CompanyCatalog({'FPT':'FPT','MBB':'MBB'},'2026-12-13')
def fetch(symbol,start,end):
    st.session_state.setdefault('fixture_calls',[]).append(symbol)
    frame=pd.DataFrame({'date':pd.date_range(start,periods=3),'open':[10.,11.,12.],
        'high':[12.,13.,14.],'low':[9.,10.,11.],'close':[11.,12.,13.],'volume':[100,200,300]})
    frame.attrs.update(price_unit='thousand_vnd',volume_unit='shares')
    return PriceData(symbol,frame,'2026-12-13T10:00:00+07:00')
with patch('price_ui.fetch_prices',side_effect=fetch):
    code=render_stock_hub(history=object(),store=object())
    if code:render_price_page(None if code=='__MULTI__' else code)
''',default_timeout=30).run()
    next(b for b in ui.button if b.label=='So sánh FPT và MBB · 6 tháng').click().run()
    assert 'fixture_calls' not in ui.session_state
    next(b for b in ui.button if b.label=='Đọc yêu cầu và tải dữ liệu').click().run()
    assert not ui.exception,ui.exception
    assert ui.session_state['fixture_calls']==['FPT','MBB']
    assert ui.session_state['batch_mode'] is True
    assert ui.title[0].value=='Phân tích nhiều cổ phiếu'
    assert set(ui.session_state['analysis']['data'])=={'FPT','MBB'}


def test_key_success_clears_password_without_real_keyring_write():
    ui=key_form(False)
    next(t for t in ui.text_input if t.key=='fhsc_new_key').set_value('TEST_ONLY_NOT_A_REAL_KEY')
    next(b for b in ui.button if b.label=='Lưu khóa trên máy').click().run()
    assert not ui.exception,ui.exception
    assert ui.success
    assert ui.session_state['fhsc_new_key']==''
