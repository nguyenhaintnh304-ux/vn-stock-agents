from streamlit.testing.v1 import AppTest
from report_history import ReportHistory
from test_report_history import pair


def test_reopen_offline_select_history_and_compare_without_fetch(tmp_path):
    store=ReportHistory(tmp_path/'history.sqlite3')
    a,b=pair()
    first=store.save(a,180)
    second=store.save(b,90)
    app=AppTest.from_string('''
import streamlit as st
from catalog import CompanyCatalog
from report_history import ReportHistory
from stock_report_ui import render_stock_reports
st.session_state['company_catalog']=CompanyCatalog({'FPT':'FPT'},'2026-12-11T10:00:00+07:00')
class Store:
    def watchlist(self): return ['FPT']
    def holdings(self): raise AssertionError('Never read private holdings')
def fetcher(*args,**kwargs): raise AssertionError('Offline history must not fetch')
render_stock_reports(store=Store(),fetcher=fetcher,history=ReportHistory(st.session_state['path']))
''',default_timeout=30)
    app.session_state['path']=str(store.path)
    app.run()
    app.multiselect[0].set_value(['FPT']).run()
    assert not app.exception,app.exception
    assert any('Chỉ tiêu' in d.value.columns for d in app.dataframe)
    next(s for s in app.selectbox if s.label=='Bản đã lưu của FPT').set_value(first).run()
    next(bt for bt in app.button if bt.label=='Mở bản đã lưu FPT').click().run()
    assert not app.exception,app.exception
    assert app.session_state['stock_reports']['FPT']['report']==a
    assert any('Đang mở bản lịch sử' in info.value for info in app.info)
    next(s for s in app.selectbox if s.label=='Bản sau · FPT').set_value(first).run()
    assert any('Chọn hai bản khác nhau' in info.value for info in app.info)
    assert len(store.list('FPT'))==2
