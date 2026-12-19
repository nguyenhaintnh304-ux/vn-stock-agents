from streamlit.testing.v1 import AppTest


def cached_prices(symbol='FPT'):
    app=AppTest.from_string('''
import pandas as pd
import streamlit as st
from datetime import date
from analysis import compare_prices
from market_data import PriceData
from price_ui import render_price_page
frame=pd.DataFrame({'date':pd.date_range('2026-12-08',periods=3),'open':[10.,11.,12.],
 'high':[12.,13.,14.],'low':[9.,10.,11.],'close':[11.,12.,13.],'volume':[100,200,300]})
frame.attrs['price_unit']='thousand_vnd'
metrics,growth=compare_prices({'FPT':frame})
st.session_state['analysis']={'data':{'FPT':PriceData('FPT',frame,'2026-12-10T20:00:00+07:00')},
 'metrics':metrics,'growth':growth,'signature':(('FPT',),'2026-12-08','2026-12-10'),'query_plan':None}
st.session_state['start_input']=date(2026,12,8)
st.session_state['end_input']=date(2026,12,10)
render_price_page(st.session_state['selected_symbol'])
''',default_timeout=30)
    app.session_state['selected_symbol']=symbol
    return app.run()


def test_cached_price_view_renders_charts_and_collapses_details():
    app=cached_prices()
    assert not app.exception,app.exception
    assert len(app.get('plotly_chart'))==2
    for label in ['Nguồn, ngày dữ liệu và kiểm tra chi tiết','Giải thích chỉ số bằng lời dễ hiểu']:
        assert next(e for e in app.expander if e.label==label).proto.expanded is False
    assert any(b.label=='Nhờ AI giải thích kết quả' and b.disabled for b in app.button)


def test_switching_stock_hides_other_codes_prices():
    app=cached_prices('MBB')
    assert not app.exception,app.exception
    assert not app.metric and not app.get('plotly_chart')
    assert any('đúng mã' in i.value for i in app.info)
