from streamlit.testing.v1 import AppTest


def app_for(tmp_path):
    app=AppTest.from_string('''
import streamlit as st
from catalog import CompanyCatalog
from stock_report_ui import render_stock_reports
from test_stock_report import report_input
from report_history import ReportHistory
st.caption('KIỂM THỬ BÁO CÁO GIẢ LẬP — không phải dữ liệu đầu tư')
st.session_state['company_catalog']=CompanyCatalog({'FPT':'FPT','MBB':'Ngân hàng Quân Đội'},'2026-12-10T10:00:00+07:00')
class Store:
    def watchlist(self): return ['FPT']
    def holdings(self): raise AssertionError('Never read holdings')
def fetcher(symbol,days=180,progress=None):
    st.session_state.setdefault('calls',[]).append((symbol,days))
    if st.session_state.get('fail',False): raise RuntimeError('SECRET')
    return report_input()
render_stock_reports(store=Store(),fetcher=fetcher,history=ReportHistory(st.session_state['fixture_history_path']))
''',default_timeout=30)
    app.session_state['fixture_history_path']=str(tmp_path/'report-history.sqlite3')
    return app.run()


def test_watchlist_report_is_explicit_and_contains_price_cash_news_and_downloads(tmp_path):
    app=app_for(tmp_path)
    app.multiselect[0].set_value(['FPT']).run()
    assert 'calls' not in app.session_state
    next(b for b in app.button if b.label=='Tạo / cập nhật báo cáo tổng hợp').click().run()
    assert not app.exception,app.exception
    assert app.session_state['calls']==[('FPT',180)]
    assert any(m.value=='9.000,00 đ/cp' for m in app.metric)
    text=' '.join(m.value for m in app.markdown)
    assert 'Điểm đáng chú ý' in text and 'báo lãi nhưng' in text and 'Ngày và nguồn dữ liệu' in text
    labels=[b.label for b in app.get('download_button')]
    assert 'Tải báo cáo dễ đọc FPT (HTML)' in labels
    assert 'Tải Markdown FPT' in labels
    assert 'Tải số liệu và nguồn FPT' in labels
    assert any('Nhờ AI giải thích báo cáo' in b.label and b.disabled for b in app.button)
    app.selectbox[0].set_value(90).run()
    assert len(app.session_state['calls'])==1
    assert any('chưa tải lại' in w.value for w in app.warning)


def test_refresh_failure_keeps_original_report_date_with_visible_notice(tmp_path):
    app=app_for(tmp_path)
    app.multiselect[0].set_value(['FPT']).run()
    button=next(b for b in app.button if b.label=='Tạo / cập nhật báo cáo tổng hợp')
    button.click().run()
    original=app.session_state['stock_reports']['FPT']['report']['fetched_at']
    app.session_state['fail']=True
    next(b for b in app.button if b.label=='Tạo / cập nhật báo cáo tổng hợp').click().run()
    assert not app.exception,app.exception
    assert app.session_state['stock_reports']['FPT']['report']['fetched_at']==original
    assert any('Bản trước' in w.value for w in app.warning)
    assert all('SECRET' not in w.value for w in app.warning)
