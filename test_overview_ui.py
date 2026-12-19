from streamlit.testing.v1 import AppTest
from report_history import ReportHistory
from stock_report import build_report
from test_stock_report import report_input, NOW


def make_app(tmp_path,watches):
    history=ReportHistory(tmp_path/'h.db')
    history.save(build_report(report_input(),NOW),180)
    app=AppTest.from_string('''
import streamlit as st
from catalog import CompanyCatalog
from overview_ui import render_overview
from report_history import ReportHistory
st.session_state['company_catalog']=CompanyCatalog({'FPT':'Công ty FPT','MBB':'Ngân hàng quân đội'},'2026-12-11')
class Store:
    def watchlist(self): return st.session_state['watches']
    def holdings(self): raise AssertionError('Must never read private portfolio')
def fetcher(*a,**kw): raise RuntimeError('SECRET_NEVER_DISPLAY')
render_overview({'ready':False,'message':'Chưa chạy Ollama'},True,store=Store(),history=ReportHistory(st.session_state['path']),fetcher=fetcher)
''',default_timeout=30)
    app.session_state['path']=str(history.path)
    app.session_state['watches']=watches
    return app.run(),history


def button(app,label): return next(b for b in app.button if b.label==label)


def test_overview_offline_filter_detail_and_report_navigation(tmp_path):
    app,history=make_app(tmp_path,['FPT','MBB'])
    assert not app.exception,app.exception
    assert len(history.list('FPT'))==1
    next(t for t in app.text_input if t.key=='overview_search').set_value('quân đội').run()
    assert not any(b.label=='Mở chi tiết FPT' for b in app.button)
    next(t for t in app.text_input if t.key=='overview_search').set_value('').run()
    button(app,'Mở chi tiết FPT').click().run()
    assert not app.exception,app.exception
    assert any('FPT' in t.value for t in app.title)
    button(app,'Báo cáo & lịch sử FPT').click().run()
    assert app.session_state['pending_stock_navigation']['symbol']=='FPT'
    assert app.session_state['stock_reports']['FPT']['report']['symbol']=='FPT'


def test_empty_watchlist_can_open_archive_without_adding(tmp_path):
    app,history=make_app(tmp_path,[])
    assert not app.exception
    assert any('Bắt đầu' in h.value for h in app.subheader)
    button(app,'Xem bản lưu FPT').click().run()
    assert not app.exception,app.exception
    assert app.session_state['watches']==[]
    button(app,'← Danh sách quan tâm').click().run()
    assert any('Bắt đầu' in h.value for h in app.subheader)


def test_refresh_failure_retains_price_and_does_not_expose_secret(tmp_path):
    app,history=make_app(tmp_path,['FPT'])
    next(m for m in app.multiselect if m.key=='overview_update_symbols').set_value(['FPT']).run()
    button(app,'Cập nhật mã đã chọn').click().run()
    assert not app.exception,app.exception
    assert len(history.list('FPT'))==1
    assert any('Chưa cập nhật' in w.value for w in app.warning)
    assert 'SECRET_NEVER_DISPLAY' not in str([w.value for w in app.warning])
    assert any('9.000' in m.value for m in app.metric)
