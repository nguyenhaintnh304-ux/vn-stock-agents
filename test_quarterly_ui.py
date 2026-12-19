from streamlit.testing.v1 import AppTest


def app_for():
    return AppTest.from_string('''
import streamlit as st
from quarterly_ui import render_quarterly
from test_quarterly import sample_quarters
st.caption('KIỂM THỬ BÁO CÁO QUÝ GIẢ LẬP')
def fetcher(symbol,progress=None):
    st.session_state['calls']=st.session_state.get('calls',0)+1
    return sample_quarters()
render_quarterly('FPT',fetcher=fetcher)
''',default_timeout=30).run()


def test_quarter_ui_default_unknown_manual_confirmation_and_derivation():
    app=app_for()
    assert 'calls' not in app.session_state
    next(b for b in app.button if b.label=='Tải báo cáo quý').click().run()
    assert not app.exception,app.exception
    assert any(m.label=='Doanh thu thuần' and m.value=='260,00 tỷ đ' for m in app.metric)
    assert any('Chưa xác minh quý riêng/lũy kế' in i.value for i in app.info)
    table=next(d.value for d in app.dataframe if 'Thay đổi cùng kỳ' in d.value.columns)
    assert 'Chưa tính' in table.iloc[0]['Thay đổi cùng kỳ']
    next(s for s in app.selectbox if s.label=='Kết quả kinh doanh — cách ghi số').set_value('Quý riêng').run()
    next(t for t in app.text_input if t.label=='Kết quả kinh doanh — link hoặc ghi chú đối chiếu').set_value('BCTC giả lập: số từng quý cùng phạm vi').run()
    app.checkbox[0].check().run()
    assert not app.exception,app.exception
    assert any(m.label=='Doanh thu thuần' and m.delta=='+100,00% so 2025-Q3' for m in app.metric)
    app.radio[0].set_value('Quy đổi lũy kế').run()
    assert any(m.label=='Doanh thu thuần' and m.value=='700,00 tỷ đ' for m in app.metric)
    assert app.session_state['calls']==1
    assert any('Ví dụ giả định' in m.value for m in app.markdown)
    assert len(app.get('download_button'))==5


def test_changing_period_does_not_reuse_confirmation():
    app=app_for()
    next(b for b in app.button if b.label=='Tải báo cáo quý').click().run()
    next(s for s in app.selectbox if s.label=='Kết quả kinh doanh — cách ghi số').set_value('Quý riêng').run()
    next(t for t in app.text_input if t.label=='Kết quả kinh doanh — link hoặc ghi chú đối chiếu').set_value('test fixture').run()
    app.checkbox[0].check().run()
    next(s for s in app.selectbox if s.label=='Kỳ quý').set_value('2026-Q2').run()
    assert not app.exception,app.exception
    assert any('Chưa xác minh quý riêng/lũy kế' in i.value for i in app.info)
