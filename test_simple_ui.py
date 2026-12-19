"""Offline integration of the simplified shell; fixtures never touch actual holdings/keys."""
from pathlib import Path
from streamlit.testing.v1 import AppTest
from stock_report import build_report
from test_stock_report import report_input,NOW
from report_history import ReportHistory


def shell(tmp_path):
    history=ReportHistory(tmp_path/'reports.db')
    history.save(build_report(report_input(),NOW),180)
    app=AppTest.from_string('''
from pathlib import Path
from unittest.mock import patch
import streamlit as st
from catalog import CompanyCatalog
from report_history import ReportHistory
st.session_state['company_catalog']=CompanyCatalog({'FPT':'Công ty FPT','MBB':'Ngân hàng quân đội'},'2026-12-12')
class Store:
    def watchlist(self):return ['FPT']
    def holdings(self):raise AssertionError('Public views must not read holdings')
def forbidden(*a,**k):raise AssertionError('Browsing must not fetch sources')
fixture_history=ReportHistory(st.session_state['history_path'])
with patch('connection_status.local_ai_status',return_value={'ready':False,'message':'Chưa sẵn sàng'}),patch('connection_status.source_key_status',return_value=False),patch('portfolio.PortfolioStore',return_value=Store()),patch('report_history.ReportHistory',return_value=fixture_history),patch('overview_ui.PortfolioStore',return_value=Store()),patch('overview_ui.ReportHistory',return_value=fixture_history),patch('stock_hub_ui.PortfolioStore',return_value=Store()),patch('stock_hub_ui.ReportHistory',return_value=fixture_history),patch('catalog.load_catalog',side_effect=forbidden):
    exec(compile(Path(st.session_state['app_path']).read_text(encoding='utf-8'),st.session_state['app_path'],'exec'),globals())
''',default_timeout=30)
    app.session_state['history_path']=str(history.path)
    app.session_state['app_path']=str(Path(__file__).with_name('app.py'))
    app.session_state['stock_symbol']='FPT'
    return app.run(),history


def radio(app,key):return next(r for r in app.radio if r.key==key)
def click(app,label):return next(b for b in app.button if b.label==label).click().run()


def test_four_menu_items_and_help_no_duplicate_generic_heading(tmp_path):
    app,history=shell(tmp_path)
    assert not app.exception,app.exception
    assert [b.label for b in app.sidebar.button]==['Tổng quan','Tìm cổ phiếu','Danh mục của tôi','Trợ giúp']
    click(app,'Trợ giúp')
    assert not app.exception,app.exception
    assert app.title[0].value=='Trợ giúp'
    assert not any('MINI PROJECT' in m.value for m in app.markdown)
    assert len(history.list('FPT'))==1


def test_single_stock_views_reuse_selection_without_fetching(tmp_path):
    app,history=shell(tmp_path)
    click(app,'Tìm cổ phiếu')
    assert not app.exception,app.exception
    assert any('9.000' in m.value for m in app.metric)
    assert any('cơ sở điều chỉnh' in c.value for c in app.caption)
    for view in ['Doanh nghiệp','Tin tức','Báo cáo đầy đủ','Giá','Tóm tắt']:
        radio(app,'stock_view').set_value(view).run()
        assert not app.exception,(view,app.exception)
        assert app.session_state['stock_symbol']=='FPT'
        assert not app.multiselect # single stock views must not ask for the stock again
        assert not any(t.key in ('business_search','updates_search','report_search') for t in app.text_input)
    assert len(history.list('FPT'))==1
    assert next(e for e in app.expander if e.label=='Xem đầy đủ nhận xét, rủi ro và phần thiếu').proto.expanded is False


def test_switch_stock_does_not_mix_saved_report_and_legacy_navigation(tmp_path):
    app,history=shell(tmp_path)
    click(app,'Tìm cổ phiếu')
    next(t for t in app.text_input if t.key=='hub_search').set_value('MBB').run()
    next(s for s in app.selectbox if s.key=='hub_choice').set_value('MBB').run()
    click(app,'Mở cổ phiếu')
    assert not app.exception,app.exception
    assert app.session_state['stock_symbol']=='MBB'
    assert not any('9.000' in m.value for m in app.metric)
    assert history.latest('MBB') is None
    click(app,'Tổng quan')
    click(app,'Mở chi tiết FPT')
    assert not app.exception,app.exception
    assert app.session_state['main_section']=='Tìm cổ phiếu'
    assert app.session_state['stock_symbol']=='FPT'


def test_advanced_multi_stock_tools_remain_accessible(tmp_path):
    app,history=shell(tmp_path)
    click(app,'Tìm cổ phiếu')
    click(app,'Mở công cụ so sánh nhiều mã')
    assert not app.exception,app.exception
    assert app.title[0].value=='Phân tích nhiều cổ phiếu'
    assert any(r.label=='Cách chọn cổ phiếu' for r in app.radio)
    click(app,'← Xem từng cổ phiếu')
    assert not app.exception
    assert app.session_state['stock_symbol']=='FPT'


def test_sidebar_overview_returns_from_watchlist_child(tmp_path):
    app,_=shell(tmp_path)
    # This child intentionally does not open the actual portfolio store.
    app.session_state['app_section']='Cổ phiếu quan tâm'
    app.session_state['main_section']='Tổng quan'
    # Trigger the navigation callback before the child renders.
    click(app,'Tổng quan')
    assert not app.exception,app.exception
    assert app.session_state['app_section']=='Tổng quan'
    assert any(t.value=='Cổ phiếu bạn đang theo dõi' for t in app.title)
