"""Local Streamlit interface: real FHSC data, deterministic metrics, two local agents."""
import json
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo

os.environ.setdefault("CREWAI_TELEMETRY_DISABLED", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

import pandas as pd
import plotly.express as px
import streamlit as st

from analysis import compare_prices
from answers import answer_question
from queries import parse_query
from charts import price_volume_chart, export_python
from market_data import fetch_prices, today_vn
from data_quality import quality_rows
from catalog import load_catalog, search_companies
from connection_status import local_ai_status, source_key_status
from explanations import explain_metrics, money_example, drawdown_episode, number, plain_report
from navigation import apply_pending_navigation
from ui_theme import apply_theme, sidebar_brand


def friendly_error(exc):
    if isinstance(exc, ValueError):
        return str(exc)
    code = getattr(exc, "code", None)
    if isinstance(code, str) and code.replace("_", "").isalnum():
        return f"Nguồn dữ liệu báo lỗi {code}. Kiểm tra key/quyền truy cập rồi thử lại."
    return "Không hoàn tất yêu cầu. Kiểm tra kết nối và trạng thái dịch vụ; chưa tạo kết quả thay thế."


def render_price_page(symbol=None,ai_status=None,has_source_key=False):
    ai_status=ai_status or {'ready':False,'message':'AI chưa sẵn sàng'}
    today=today_vn()
    st.session_state.setdefault('symbols_input', 'FPT, HPG')
    st.session_state.setdefault('start_input', (pd.Timestamp(today) - pd.DateOffset(months=6)).date())
    st.session_state.setdefault('end_input', today)
    
    
    def selection_changed():
        st.session_state['symbols_input'] = ', '.join(st.session_state['company_symbols'])
    
    
    def manual_changed():
        st.session_state['symbols_input'] = st.session_state['manual_symbols']
    
    
    with st.expander("So sánh nhiều mã hoặc nhập yêu cầu nâng cao"):
        st.caption('Chọn một mẫu để điền yêu cầu, rồi bấm Đọc yêu cầu và tải dữ liệu. Chọn mẫu chưa gọi nguồn dữ liệu.')
        st.session_state.setdefault('quick_request','Vẽ biểu đồ giá và khối lượng MBB, BID trong 3 tháng gần nhất')
        def fill_request(text):st.session_state['quick_request']=text
        samples=[('So sánh FPT và MBB · 6 tháng','So sánh FPT và MBB trong 6 tháng gần nhất'),
                 ('Giá và khối lượng · 3 tháng',f'Vẽ biểu đồ giá và khối lượng {symbol or "FPT"} trong 3 tháng gần nhất'),
                 ('Giá cao nhất · 1 tháng',f'Giá cao nhất {symbol or "FPT"} trong 1 tháng gần nhất')]
        for i,(label,text) in enumerate(samples):
            st.button(label,key='query_sample_'+str(i),on_click=fill_request,args=(text,))
        with st.form("quick_query"):
            quick_query = st.text_input("Yêu cầu", key='quick_request', max_chars=500)
            quick_submit = st.form_submit_button("Đọc yêu cầu và tải dữ liệu")
        st.caption("Viết HOA mã cổ phiếu. Hỗ trợ số ngày/tuần/tháng/năm gần nhất, YTD, hoặc hai ngày YYYY-MM-DD.")
    quick_load = st.session_state.pop('price_query_pending',False)
    if quick_submit:
        try:
            plan = parse_query(quick_query, today)
            st.session_state['symbols_input'] = ', '.join(plan.symbols)
            st.session_state['start_input'] = plan.start
            st.session_state['end_input'] = plan.end
            st.session_state['company_symbols'] = plan.symbols
            st.session_state['manual_symbols'] = ', '.join(plan.symbols)
            st.session_state['query_plan'] = plan.model_dump(mode='json')
            quick_load = True
            if symbol and plan.symbols!=[symbol]:
                st.session_state.update(batch_mode=True,batch_view='Giá',price_query_pending=True)
                st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    if symbol:
        symbols_text=symbol
        left,right=st.columns(2)
        start=left.date_input('Từ ngày',max_value=today,key='start_input')
        end=right.date_input('Đến ngày',max_value=today,key='end_input')
        load=st.button('Tải giá và biểu đồ',type='primary')
    else:
        with st.container(border=True):
            st.subheader('Chọn cổ phiếu bạn muốn xem')
            selection_mode = st.radio('Cách chọn cổ phiếu', ['Tìm theo tên công ty', 'Nhập mã cổ phiếu'], horizontal=True)
            if selection_mode == 'Tìm theo tên công ty':
                if st.button('Cập nhật danh sách công ty'):
                    st.session_state.pop('company_catalog', None)
                    st.session_state['refresh_catalog'] = True
                if 'company_catalog' not in st.session_state:
                    try:
                        with st.spinner('Đang lấy tên công ty từ FHSC…'):
                            st.session_state['company_catalog'] = load_catalog(st.session_state.pop('refresh_catalog', False))
                    except ValueError as exc:
                        st.warning(str(exc))
                catalog = st.session_state.get('company_catalog')
                if catalog is not None:
                    companies = catalog.companies
                    if catalog.refresh_failed:
                        st.warning('Chưa cập nhật được danh mục. Đang dùng tên công ty lưu từ lần tải trước; giá vẫn cần tải riêng.')
                    st.caption(f'Danh mục FHSC · cập nhật {catalog.fetched_at} · hỗ trợ mã gồm 3 chữ. '
                               'Tên trong danh mục không bảo đảm mã đang có dữ liệu giá.')
                    query = st.text_input('Tìm tên công ty hoặc mã', placeholder='Ví dụ: quân đội, quan doi, FPT', max_chars=100)
                    st.session_state.setdefault('company_symbols', [s.strip() for s in st.session_state['symbols_input'].split(',') if s.strip() in companies])
                    selected_codes = [s for s in st.session_state['company_symbols'] if s in companies]
                    st.session_state['company_symbols'] = selected_codes
                    options = list(dict.fromkeys(search_companies(companies, query) + selected_codes))
                    st.multiselect('Chọn tối đa 3 cổ phiếu', options, key='company_symbols', max_selections=3,
                                   format_func=lambda code: f'{code} — {companies[code]}', on_change=selection_changed)
                    if not search_companies(companies, query):
                        st.info('Không tìm thấy tên phù hợp. Thử tên ngắn hơn hoặc chuyển sang nhập mã.')
                    selection_changed()
                else:
                    st.info('Chọn “Nhập mã cổ phiếu” ở trên để tiếp tục khi chưa tải được tên công ty.')
            else:
                st.session_state.setdefault('manual_symbols', st.session_state['symbols_input'])
                st.text_input('Mã cổ phiếu, cách nhau bằng dấu phẩy', key='manual_symbols', max_chars=30, on_change=manual_changed)
                manual_changed()
            symbols_text = st.session_state['symbols_input']
            left, right = st.columns(2)
            start = left.date_input("Từ ngày", value=None, max_value=today, key='start_input')
            end = right.date_input("Đến ngày", value=None, max_value=today, key='end_input')
            load = st.button("1. Tải dữ liệu và tính chỉ số", type="primary", width="stretch")
            st.caption('Chọn 1–3 mã, chọn ngày rồi tải dữ liệu. Khi đổi lựa chọn, bấm tải lại để áp dụng.')
    if quick_load:symbols_text=st.session_state['symbols_input']
    symbols = [part.strip().upper() for part in symbols_text.split(",") if part.strip()]
    signature = (tuple(symbols), str(start), str(end))
    
    if load or quick_load:
        st.session_state.pop("analysis", None)
        st.session_state.pop("report", None)
        try:
            if not 1 <= len(symbols) <= 3 or len(set(symbols)) != len(symbols):
                raise ValueError("Chọn từ 1 đến 3 mã khác nhau.")
            with st.status("Đang lấy dữ liệu thật từ FHSC…", expanded=True) as status:
                data = {}
                for symbol in symbols:
                    st.write(f"Đang đọc {symbol}…")
                    data[symbol] = fetch_prices(symbol, start, end)
                    st.write(f"{symbol}: {len(data[symbol].frame)} phiên đã qua kiểm tra dữ liệu.")
                metrics, growth = compare_prices({code: item.frame for code, item in data.items()})
                st.session_state.analysis = {"data": data, "metrics": metrics,
                                             "growth": growth, "signature": signature,
                                             "query_plan": st.session_state.get('query_plan') if quick_load else None}
                status.update(label="Đã tải dữ liệu và tính chỉ số", state="complete", expanded=False)
        except Exception as exc:
            logging.error("Data step failed: %s", type(exc).__name__)
            st.error(friendly_error(exc))
    
    if "analysis" not in st.session_state:
        st.info('Chọn khoảng ngày rồi bấm Tải giá và biểu đồ. Chưa tải nguồn mới khi chỉ mở trang.')
        st.stop()
    
    analysis = st.session_state.analysis
    if symbol and tuple(symbols)!=tuple(analysis['signature'][0]):
        st.info('Chưa có giá đã tải cho '+symbol+' trong khoảng này. Bấm Tải giá và biểu đồ để xem đúng mã.')
        return
    metrics = analysis["metrics"]
    data = analysis["data"]
    first = metrics.iloc[0]
    changed = signature != analysis["signature"]
    st.caption(f"Kết quả đang hiển thị: {', '.join(data)} · {first['start']} → {first['end']} · "
               f"{int(first['sessions'])} phiên chung · lấy lúc {next(iter(data.values())).fetched_at}")
    if changed:
        st.info("Bạn đã đổi lựa chọn. Bấm tải dữ liệu để áp dụng trước khi chạy agent.")
    st.info('Dữ liệu nến ngày, không phải giá trực tiếp. Giá hiển thị bằng đồng/cổ phiếu khi đã xác minh đơn vị; '
            'dữ liệu CSV nguồn giữ nghìn đồng/cổ phiếu. Không dùng thời điểm tải để suy ra độ mới của giá.')
    quality = quality_rows(data, analysis['signature'][2], datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')))
    with st.expander('Nguồn, ngày dữ liệu và kiểm tra chi tiết'):
        st.subheader('Nguồn và độ mới của dữ liệu')
        st.dataframe(pd.DataFrame(quality)[['Mã', 'Dòng dữ liệu mới nhất', 'Giá đóng cửa dòng cuối',
                                          'Tải về lúc (giờ VN)', 'Kiểm tra độ mới']], hide_index=True, width='stretch')
        st.warning('Các chỉ số là thay đổi của chuỗi giá nguồn, không phải tổng lợi nhuận gồm cổ tức. '
                   'Giá lịch sử có thể được điều chỉnh, khác giá giao dịch gốc tại ngày đó.')
        with st.expander('Chi tiết đơn vị, điều chỉnh và kiểm tra dữ liệu'):
            for item_row in quality:
                st.write(f"**{item_row['Mã']}** — {item_row['Cơ sở giá']}")
                st.caption(f"Khối lượng: {item_row['Đơn vị khối lượng']}. "
                           f"Phiên chưa hoàn tất bị loại: {item_row['Phiên chưa hoàn tất bị loại']}.")
            st.markdown('[Quy ước dữ liệu Vnstock](https://www.vnstocks.com/docs/vnstock/v6/bo-cot-va-chuan-hoa)')
            st.caption('Đơn vị được đối chiếu hợp đồng thư viện đang cài. Chưa đối chiếu độc lập với sàn '
                       'hoặc lịch nghỉ lễ; không khẳng định đã đủ mọi phiên.')
            st.download_button('Tải thông tin kiểm chứng JSON',
                               json.dumps({'quality': quality, 'metadata': {s: d.audit for s, d in data.items()}},
                                          ensure_ascii=False, indent=2, default=str),
                               file_name='kiem-chung-du-lieu.json', mime='application/json')
    if analysis.get('query_plan'):
        with st.expander('Yêu cầu đã đọc thành kế hoạch'):
            st.json(analysis['query_plan'])
        action = analysis['query_plan']['action']
        if action in ('high', 'low', 'volume'):
            prompt = {'high': 'Giá cao nhất', 'low': 'Giá thấp nhất', 'volume': 'Khối lượng'}[action]
            if analysis['query_plan'].get('closing_only') and action in ('high', 'low'):
                prompt = prompt.replace('Giá ', 'Giá đóng cửa ')
            st.markdown(answer_question(data, [], prompt).text)
    
    for col, row in zip(st.columns(len(metrics)), metrics.to_dict("records")):
        col.metric(row["symbol"] + ' · Tăng/giảm cả kỳ', number(row['price_return_pct'], signed=True) + '%',
                   help="So sánh giá đóng cửa cuối kỳ với đầu kỳ. Không phải mức lãi/lỗ của tài khoản.")
    
    tab_metrics, tab_data, tab_report = st.tabs(["Biểu đồ và chỉ số", "Dữ liệu nguồn", "Báo cáo AI"], key="analysis_tabs")
    with tab_metrics:
        with st.expander('Giải thích chỉ số bằng lời dễ hiểu'):
            st.subheader('Hiểu các con số đang xem')
            explained_symbol = st.selectbox('Giải thích cho cổ phiếu', metrics.symbol.tolist(), key='explained_symbol')
            explained = metrics.loc[metrics.symbol.eq(explained_symbol)].iloc[0].to_dict()
            meaning = explain_metrics(explained)
            st.caption(f"Đang giải thích {explained_symbol}: {explained['start']} → {explained['end']}, "
                       f"{int(explained['sessions'])} phiên chung. Đổi khoảng ngày có thể làm các chỉ số thay đổi.")
            change_col, volatility_col, drawdown_col = st.columns(3)
            change_col.metric('Tăng/giảm cả kỳ', number(explained['price_return_pct'], signed=True) + '%')
            volatility_col.metric('Mức dao động giữa các phiên', number(explained['daily_volatility_pct']) + '%')
            drawdown_col.metric('Nhịp giảm sâu nhất từ đỉnh', number(explained['max_drawdown_pct']) + '%')
            st.markdown('**1. Giá đầu kỳ và cuối kỳ khác nhau thế nào?**\n\n' + meaning['change'])
            st.markdown('**2. Các mức tăng/giảm qua từng phiên có khác nhau nhiều không?**\n\n' + meaning['volatility'])
            st.markdown('**3. Đã từng có nhịp giảm sâu đến đâu?**\n\n' + meaning['drawdown'])
            episode = drawdown_episode(data[explained_symbol].frame, analysis['growth'].index)
            if episode['drop_pct'] < -1e-10:
                st.caption(f"Nhịp giảm trên chuỗi giá đóng cửa: từ đỉnh ngày {episode['peak_date']} "
                           f"đến đáy ngày {episode['trough_date']}. Không dùng giá cao/thấp trong phiên để tính chỉ số này.")
            with st.expander('Thử quy đổi tỷ lệ thành một số tiền minh họa'):
                amount = st.number_input('Mốc tiền minh họa (đồng)', min_value=100_000, max_value=1_000_000_000,
                                         value=10_000_000, step=1_000_000, key='example_amount')
                example = money_example(explained, amount)
                st.write(f"**So đầu kỳ với cuối kỳ:** mốc {number(amount, 0)} đồng tương ứng "
                         f"{number(example['end_amount'], 0)} đồng ở cuối kỳ, chênh lệch "
                         f"{number(example['change_amount'], 0, signed=True)} đồng.")
                st.write(f"**Riêng nhịp giảm từ đỉnh:** nếu quy ước một đỉnh là {number(amount, 0)} đồng, "
                         f"mức giảm sâu nhất tương ứng đưa mốc đó về {number(example['trough_amount'], 0)} đồng. "
                         'Mốc ở đỉnh này khác mốc đầu kỳ ở dòng trên.')
                st.caption('Đây chỉ là quy đổi tỷ lệ để dễ hình dung, không phải mô phỏng mua/bán hay lãi/lỗ tài khoản. '
                           'Chưa xét giá mua thực tế, số lượng cổ phiếu, phí, thuế và cổ tức.')
            st.download_button('Tải bản giải thích dễ hiểu', plain_report(metrics.to_dict('records')),
                               file_name='giai-thich-chi-so.txt', mime='text/plain')
            st.divider()
        st.caption('Cách đọc biểu đồ: mỗi mã bắt đầu ở 0%. Điểm +10% nghĩa là giá cao hơn đầu kỳ 10%; '
                   'đường đi thể hiện các thay đổi đã xảy ra trong dữ liệu, không phải dự báo.')
        chart = px.line(analysis["growth"], labels={"value": "Thay đổi giá (%)", "variable": "Mã", "date": "Ngày"},
                        color_discrete_sequence=["#0f766e", "#7c3aed", "#ea580c"])
        chart.update_layout(height=360, margin=dict(l=10, r=10, t=15, b=10), legend_title_text="Mã")
        chart.update_yaxes(ticksuffix="%")
        st.plotly_chart(chart, width="stretch")
        st.dataframe(metrics, hide_index=True, width="stretch", column_config={
            "symbol": "Mã", "start": "Phiên đầu", "end": "Phiên cuối", "sessions": "Phiên chung",
            "excluded_sessions": "Phiên không trùng bị loại",
            "price_return_pct": st.column_config.NumberColumn("Thay đổi giá toàn kỳ (%)", format="%.2f"),
            "daily_volatility_pct": st.column_config.NumberColumn("Mức dao động giữa các phiên (%)", format="%.2f"),
            "max_drawdown_pct": st.column_config.NumberColumn("Nhịp giảm sâu nhất từ đỉnh (%)", format="%.2f"),
        })
        if metrics.excluded_sessions.sum():
            st.info("Các mã có ngày quan sát khác nhau. Bảng và biểu đồ chỉ dùng những phiên chung; không nội suy giá.")
        with st.expander("Công thức và từ điển thuật ngữ"):
            st.markdown("- **Thay đổi giá toàn kỳ:** `(giá cuối / giá đầu − 1) × 100`.\n"
                        "- **Mức dao động:** độ lệch chuẩn mẫu của tỷ lệ thay đổi giữa hai phiên chung liên tiếp trong bảng; chưa quy đổi theo năm.\n"
                        "- **Sụt giảm tối đa (max drawdown):** giá đóng cửa chia đỉnh đóng cửa đã có trước đó, trừ 1; lấy mức âm sâu nhất.\n"
                        "- **Phiên:** một ngày giao dịch được ghi trong bảng. **Phiên chung:** ngày có dữ liệu cho tất cả mã đang so sánh.\n"
                        "- **Giá đóng cửa:** mức giá cuối phiên theo chuỗi nguồn; có thể đã được điều chỉnh. **Khối lượng:** số cổ phiếu được giao dịch, không phải số nhà đầu tư.\n"
                        "- Phiên chung không chứng minh nguồn đã có đủ mọi phiên. Nếu thiếu phiên, thay đổi giữa hai dòng có thể đi qua nhiều ngày giao dịch.")
            st.markdown('[Tìm hiểu về biến động — Fidelity](https://www.fidelity.com/learning-center/trading-investing/technical-analysis/technical-indicator-guide/historical-volatility) · '
                        '[Định nghĩa mức giảm từ đỉnh — Morningstar](https://admainnew.morningstar.com/directhelp/Glossary/Custom_Statistics/Maximum_Drawdown.htm)')
            st.caption('Tài liệu tham khảo giải thích khái niệm. Ứng dụng dùng thay đổi giá đơn giản và độ lệch chuẩn mẫu chưa quy đổi theo năm, '
                       'không sao chép công thức biến động quy đổi theo năm của Fidelity.')
        st.download_button("Tải bảng chỉ số CSV", metrics.to_csv(index=False).encode("utf-8-sig"),
                           file_name="chi-so-co-phieu.csv", mime="text/csv")
    
    with tab_data:
        selected = st.selectbox("Xem dữ liệu đã kiểm tra", list(data))
        item = data[selected]
        st.caption(f"Nguồn: {item.source}. {item.price_unit}.")
        st.plotly_chart(price_volume_chart(item.frame, selected), width="stretch")
        high_answer = answer_question({selected: item}, [], f"Giá cao nhất và thấp nhất {selected}")
        st.markdown(high_answer.text)
        st.caption(f"Khối lượng nguồn: tổng {item.frame.volume.sum():,.0f}; "
                   f"trung bình/phiên {item.frame.volume.mean():,.2f}. Đơn vị: {item.volume_unit}.")
        shown_frame = item.frame.copy()
        if item.frame.attrs.get('price_unit') == 'thousand_vnd':
            shown_frame[['open', 'high', 'low', 'close']] *= 1000
            st.caption('Bảng dưới: các cột giá tính bằng đồng/cổ phiếu. CSV tải về giữ nghìn đồng/cổ phiếu.')
        st.dataframe(shown_frame, hide_index=True, width="stretch")
        st.download_button("Tải dữ liệu giá CSV", item.frame.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"{selected}-gia-nguon-nghin-vnd.csv", mime="text/csv")
        st.download_button("Tải biểu đồ HTML", price_volume_chart(item.frame, selected).to_html(include_plotlyjs=True),
                           file_name=f"{selected}-ohlcv.html", mime="text/html")
        st.download_button("Tải mã Python tái tạo biểu đồ", export_python({s: d.frame for s, d in data.items()}),
                           file_name="stock_analysis.py", mime="text/x-python")
        st.caption("Mã xuất chứa dữ liệu giá đã tải, không chứa key. Chạy bằng Python của dự án để tạo HTML.")
    
    with tab_report:
        question = st.text_area("Bạn muốn hiểu thêm điều gì?",
                                "So sánh thay đổi giá, biến động ngày và sụt giảm tối đa của các mã trong kỳ đã chọn.",
                                max_chars=500)
        st.caption("Hỗ trợ giá cao nhất/thấp nhất, khối lượng và so sánh các chỉ số trong kỳ đã tải. "
                   "Python tính và tạo câu trả lời; hai agent local chỉ đọc kết quả qua tool. "
                   "Câu trả lời cuối được kiểm tra khớp hoàn toàn trước khi hiển thị.")
        # Invalidate reports generated before the final-answer verification fix.
        if st.session_state.get("report", {}).get("format_version") != 4:
            st.session_state.pop("report", None)
        if not ai_status['ready']:
            st.info('Nút AI chưa mở vì dịch vụ AI trên máy chưa sẵn sàng. Xem hướng dẫn trong Trợ giúp; biểu đồ và bảng số liệu vẫn xem được.')
        if st.button("Nhờ AI giải thích kết quả", disabled=changed or not question.strip() or not ai_status['ready'], type="primary"):
            st.session_state.pop("report", None)
            try:
                from agents import build_crew
                records = json.loads(metrics.round(4).to_json(orient="records"))
                answer = answer_question(data, records, question.strip())
                if not answer.supported:
                    st.warning(answer.text)
                    st.stop()
                with st.status("Hai agent đang xử lý trên máy…", expanded=True) as status:
                    st.write("Agent 1 đọc chỉ số; agent 2 đọc câu trả lời tiếng Việt đã tính từ dữ liệu qua tool.")
                    result = build_crew(records, question.strip(), answer.text).kickoff()
                    if json.loads(result.tasks_output[0].raw) != records:
                        raise ValueError("Kết quả bàn giao của agent không khớp số liệu Python; chưa hiển thị báo cáo.")
                    if result.raw.strip() != answer.text.strip():
                        raise ValueError("Câu trả lời cuối không khớp kết quả đã tính; chưa hiển thị báo cáo.")
                    st.session_state.report = {"text": answer.text, "question": question.strip(), "format_version": 4}
                    status.update(label="Hai agent đã hoàn tất", state="complete", expanded=False)
            except Exception as exc:
                logging.error("Agent step failed: %s", type(exc).__name__)
                st.error("Chưa tạo được báo cáo AI. Kiểm tra Ollama đang chạy và model qwen3:1.7b đã có trên máy. "
                         "Bảng chỉ số ở tab đầu vẫn có thể sử dụng.")
        if "report" in st.session_state:
            report = st.session_state.report
            st.caption("Câu hỏi đã trả lời: " + report["question"])
            st.markdown(report["text"])
            st.download_button("Tải báo cáo AI", report["text"].encode("utf-8"), file_name="bao-cao-ai.txt", mime="text/plain")
