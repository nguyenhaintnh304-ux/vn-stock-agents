from streamlit.testing.v1 import AppTest


def app_for(fail=False):
    return AppTest.from_string(f'''
import streamlit as st
from catalog import CompanyCatalog
from company_updates import CompanyUpdates
from company_updates_ui import render_updates_page
from test_company_updates import events,CONTRACT
from company_updates import normalize_events
st.caption('KIỂM THỬ TIN/SỰ KIỆN GIẢ LẬP')
st.session_state['company_catalog']=CompanyCatalog({{'FPT':'FPT','MBB':'Ngân hàng Quân Đội'}},'2026-12-10T10:00:00+07:00')
class Store:
    def watchlist(self): return ['FPT']
    def holdings(self): raise AssertionError('Must not read holdings')
def fetcher(symbol,days=30):
    st.session_state['called_with']=(symbol,days)
    return CompanyUpdates(symbol,'2026-12-10T10:00:00+07:00',news=[] if not {fail!r} else None,
        events=normalize_events(events(),symbol,'2026-06-01','2027-03-10',CONTRACT),
        errors={{'news':'Chưa tải được RSS'}} if {fail!r} else {{}},
        metadata={{'news_days':days,'events_start':'2026-06-01','events_end':'2027-03-10'}})
render_updates_page(store=Store(),fetcher=fetcher)
''',default_timeout=30).run()


def test_watchlist_is_local_only_and_refresh_is_explicit():
    app=app_for()
    assert 'called_with' not in app.session_state
    app.radio[0].set_value('Từ danh sách quan tâm').run()
    app.multiselect[0].set_value(['FPT']).run()
    assert 'called_with' not in app.session_state
    next(b for b in app.button if b.label=='Cập nhật tin tức và sự kiện').click().run()
    assert not app.exception,app.exception
    assert app.session_state['called_with']==('FPT',30)
    text=' '.join(m.value for m in app.markdown)
    assert '1.000,00 đồng/cổ phiếu' in text and 'Ngày đăng ký cuối cùng: 2026-11-30' in text
    assert any('Không có tin vượt qua' in i.value for i in app.info)
    app.selectbox[0].set_value(7).run()
    assert app.session_state['called_with']==('FPT',30)
    assert any('khoảng truy vấn cũ' in w.value for w in app.warning)


def test_rss_failure_does_not_hide_valid_events_or_claim_no_news():
    app=app_for(fail=True)
    app.multiselect[0].set_value(['FPT']).run()
    next(b for b in app.button if b.label=='Cập nhật tin tức và sự kiện').click().run()
    assert not app.exception,app.exception
    assert any('Chưa có nguồn tin hợp lệ' in i.value for i in app.info)
    assert any('Cổ tức tiền mặt theo nguồn' in m.value for m in app.markdown)
