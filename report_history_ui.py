"""Offline history browsing; never calls market sources or agents."""
import json
import sqlite3

import pandas as pd
import streamlit as st

from company_updates import google_link
from report_history import compare_reports
from explanations import number
from report_downloads import html_report


def render_history(history,symbol):
    with st.expander('Lịch sử báo cáo và so sánh thay đổi · '+symbol):
        st.caption('Các bản lưu trên máy, mở lại không tải nguồn. Chỉ gồm báo cáo dữ liệu công khai; không chứa giá vốn/số lượng. '
                   'Tệp lịch sử chưa được mã hóa. Không tự xóa bản cũ.')
        try:
            records=history.list(symbol)
            if not records:
                st.info('Chưa có bản lưu. Tạo báo cáo mới để lưu tự động hoặc lưu bản đang xem.')
                return
            by_id={r['id']:r for r in records}
            def label(i):
                r=by_id[i]
                return '#'+str(i)+' · tạo '+r['fetched_at']+' · yêu cầu '+str(r['days'])+' ngày'
            chosen=st.selectbox('Bản đã lưu của '+symbol,list(by_id),format_func=label,key='history_view_'+symbol)
            saved=history.load(symbol,chosen)
            st.caption('Lưu trên máy lúc '+saved['saved_at']+'. Ngày tạo/nguồn giữ nguyên trong báo cáo.')
            if st.button('Mở bản đã lưu '+symbol,key='history_open_'+symbol):
                st.session_state.setdefault('stock_reports',{})[symbol]={'days':saved['days'],'report':saved['report']}
                st.session_state.setdefault('stock_report_failures',{}).pop(symbol,None)
                st.session_state.pop('report_agent_'+symbol,None)
                st.session_state['history_open_notice_'+symbol]=saved['id']
            st.download_button('Tải bản lưu dễ đọc '+symbol+' (HTML)',html_report(saved['report']),
                               file_name=f'{symbol}-ban-{chosen}.html',mime='text/html',key='history_html_'+symbol)
            with st.expander('Tệp Markdown gốc của bản lưu'):
                st.download_button('Tải nguyên bản đã lưu '+symbol,saved['report_markdown'],
                                   file_name=f'{symbol}-ban-{chosen}.md',mime='text/markdown',key='history_md_'+symbol)
            if len(records)<2:
                st.info('Cần ít nhất hai bản lưu khác nhau để so sánh. Bạn có thể tạo bản mới vào lần xem sau.')
                return
            older=st.selectbox('Bản trước · '+symbol,list(by_id),index=1,format_func=label,key='history_old_'+symbol)
            newer=st.selectbox('Bản sau · '+symbol,list(by_id),index=0,format_func=label,key='history_new_'+symbol)
            if older==newer:
                st.info('Chọn hai bản khác nhau để so sánh.')
                return
            a,b=history.load(symbol,older),history.load(symbol,newer)
            diff=compare_reports(a['report'],b['report'])
            st.write('**So #'+str(older)+' → #'+str(newer)+'**')
            display=[]
            for row in diff['rows']:
                shown=dict(row)
                scale=1e9 if row['Đơn vị']=='đồng' else 1
                if scale!=1: shown['Đơn vị']='tỷ đồng'
                for key in ('Bản trước','Bản sau','Chênh lệch'):
                    shown[key]=number(row[key]/scale) if row[key] is not None else ('Chưa tính' if key=='Chênh lệch' else 'Thiếu dữ liệu')
                display.append(shown)
            st.dataframe(pd.DataFrame(display),hide_index=True,width='stretch')
            st.caption('Tiền trong báo cáo tài chính quy đổi sang tỷ đồng trên bảng cho dễ đọc; JSON đối chiếu vẫn giữ đồng. Ô Chưa tính có lý do ở cột Ghi chú.')
            for note in diff['notes']: st.caption(note)
            st.write('**Tin mới xuất hiện trong tập kết quả:**')
            if not diff['news_comparable']: st.info('Ít nhất một bản thiếu nguồn tin; chưa xác định tin nào mới.')
            elif not diff['new_news']: st.write('Không có tiêu đề mới trong hai tập tin nhận được.')
            for item in diff['new_news']:
                st.text(item['title'])
                st.caption(item['publisher']+' · ngày đăng theo RSS '+item['published_at'])
                url=google_link(item['url'])
                if url: st.link_button('Đọc tin qua Google News',url)
            st.write('**Sự kiện mới / thay đổi:**')
            if not diff['events_comparable']: st.info('Ít nhất một bản thiếu lịch; chưa so sánh sự kiện.')
            elif not diff['new_events'] and not diff['changed_events']: st.write('Chưa thấy sự kiện mới hoặc khác nội dung trong hai tập lịch.')
            for event in diff['new_events']:
                st.text('Mới trong tập kết quả: '+event['title'])
            for item in diff['changed_events']:
                st.text('Nội dung nguồn thay đổi: '+item['after']['title'])
                st.json(item)
            for key,title in [('new_risk_text','Cảnh báo xuất hiện ở bản sau'),('absent_risk_text','Cảnh báo không còn xuất hiện — chưa có nghĩa đã hết rủi ro'),
                              ('new_missing','Phần thiếu mới xuất hiện'),('absent_missing','Thông báo thiếu không còn xuất hiện')]:
                st.write('**'+title+'**')
                if not diff[key]: st.write('Không có thay đổi câu chữ trong mục này.')
                for text in diff[key]: st.text(text)
            st.download_button('Tải đối chiếu '+symbol,json.dumps(diff,ensure_ascii=False,indent=2,allow_nan=False),
                               file_name=f'{symbol}-doi-chieu-{older}-{newer}.json',mime='application/json',key='history_diff_'+symbol)
        except (OSError,sqlite3.Error,ValueError,KeyError,TypeError):
            st.warning('Chưa đọc/so sánh được lịch sử. Dữ liệu cũ được giữ nguyên; kiểm tra tệp hoặc chọn lại thứ tự hai bản.')
