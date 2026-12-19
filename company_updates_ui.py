"""On-demand news and events; no scheduled alerts or private holding context."""
from dataclasses import asdict
from datetime import datetime
import json
import sqlite3

import streamlit as st

from catalog import load_catalog,search_companies
from company_updates import VN,fetch_updates,event_status,event_explanation,EVENT_LABELS
from explanations import number
from portfolio import PortfolioStore
from overview import local_company_names


def merge_updates(previous,current):
    """Keep only previous successful section on a partial failure, with its original time."""
    record=asdict(current)
    record['section_times']={}
    record['using_previous']=[]
    for key in ('news','events'):
        if record[key] is not None:
            record['section_times'][key]=current.fetched_at
        elif previous and previous.get(key) is not None:
            record[key]=previous[key]
            record['section_times'][key]=previous['section_times'][key]
            record['using_previous'].append(key)
            if key=='news':
                record['metadata']['news_days']=previous['metadata']['news_days']
            else:
                for name in ('events_start','events_end','events_source'):
                    if name in previous['metadata']:
                        record['metadata'][name]=previous['metadata'][name]
    return record


def render_updates_page(store=None,fetcher=fetch_updates,symbol=None):
    st.header('Tin tức và sự kiện doanh nghiệp')
    st.write('Xem tin khớp mã và các mốc cổ tức, quyền mua, đại hội. Mỗi mục ghi nguồn và thời điểm; '
             'không dự báo tin này sẽ làm giá tăng hay giảm.')
    st.caption('Chỉ cập nhật khi bạn bấm nút. Không chạy theo dõi nền hoặc gửi thông báo. '
               'Mỗi truy vấn chỉ dùng mã công khai, không gửi giá mua, số lượng hoặc dữ liệu tài khoản.')
    companies=local_company_names(st.session_state.get('company_catalog')) if symbol else {}
    symbols=[symbol]
    if symbol is None:
        mode=st.radio('Chọn mã để đọc tin',['Tìm mã bất kỳ','Từ danh sách quan tâm'],horizontal=True,key='updates_mode')
        try:
            if 'company_catalog' not in st.session_state:
                st.session_state['company_catalog']=load_catalog()
            companies=st.session_state['company_catalog'].companies
        except ValueError:
            companies={}
        if mode=='Từ danh sách quan tâm':
            try:
                watches=(store or PortfolioStore()).watchlist()  # Do not read holdings/cost/quantity.
            except (OSError,sqlite3.Error,ValueError):
                st.error('Chưa mở được danh sách quan tâm trên máy. Bạn vẫn có thể tìm mã bất kỳ.')
                return
            if not watches:
                st.info('Danh sách quan tâm đang trống. Thêm mã ở màn hình Cổ phiếu quan tâm, hoặc chọn Tìm mã bất kỳ.')
                return
            options=watches
        elif companies:
            query=st.text_input('Tìm tên công ty hoặc mã',key='updates_search',placeholder='Ví dụ: FPT, quân đội')
            options=search_companies(companies,query)
        else:
            code=st.text_input('Mã cổ phiếu (3 chữ)',max_chars=3,key='updates_manual').strip().upper()
            options=[code] if code else []
        symbols=st.multiselect('Cổ phiếu muốn đọc tin (tối đa 3)',options,max_selections=3,
                               format_func=lambda s:f'{s} — {companies.get(s,s)}',key='updates_symbols')
    days=st.selectbox('Tin trong bao nhiêu ngày gần đây?',[7,30,90],index=1,key='updates_days')
    if st.button('Cập nhật tin tức và sự kiện',disabled=not symbols,type='primary'):
        cache=st.session_state.setdefault('company_updates',{})
        with st.status('Đang cập nhật tin và lịch sự kiện…',expanded=True) as status:
            for symbol in symbols:
                try:
                    current=fetcher(symbol,days=days)
                    if current.symbol!=symbol:
                        raise ValueError('Symbol mismatch')
                    cache[symbol]=merge_updates(cache.get(symbol),current)
                    st.write(symbol+': đã kết thúc lượt cập nhật.')
                except Exception:
                    # Preserve snapshot and mark request failure separately, never leak raw provider errors.
                    old=cache.get(symbol)
                    if old:
                        old['errors']={'request':'Lượt cập nhật mới thất bại; đang giữ bản trước theo ngày ghi bên dưới.'}
                        old['using_previous']=['news','events']
                    else:
                        st.warning(symbol+': chưa lấy được tin/sự kiện. Kiểm tra kết nối rồi thử lại.')
            status.update(label='Đã kết thúc cập nhật',state='complete',expanded=False)
    if not symbols:
        st.info('Chọn tối đa 3 mã, rồi bấm cập nhật. Không cần key mới cho tin RSS; sự kiện dùng FHSC đã cấu hình.')
        return
    st.info('Tin RSS chỉ khớp từ khóa mã, chưa xác minh liên quan trực tiếp tới đúng pháp nhân. '
            'Có thể lẫn công ty con/công ty cùng tên. Nhãn chủ đề dựa trên tiêu đề, chưa đọc toàn bài và không phải đánh giá tích cực/tiêu cực.')
    today=datetime.now(VN).date()
    for symbol in symbols:
        name=companies.get(symbol)
        st.subheader(symbol+' — '+name if name and name!=symbol else symbol)
        record=st.session_state.get('company_updates',{}).get(symbol)
        if not record:
            st.info('Chưa có dữ liệu cho mã này. Bấm cập nhật để lấy về.')
            continue
        for error in record['errors'].values():
            st.warning(error)
        events_tab,news_tab=st.tabs(['Sự kiện quyền','Tin khớp từ khóa'])
        with news_tab:
            st.markdown('**Tin khớp từ khóa — Google News RSS**')
            st.caption('Lấy về: '+record['section_times'].get('news','chưa thành công')+
                       f" · Khoảng truy vấn: {record['metadata']['news_days']} ngày · tối đa 30 tin sau lọc/trùng. "
                       'Nguồn có giới hạn kết quả; không bảo đảm đầy đủ hoặc trực tiếp theo thời gian thực.')
            if days!=record['metadata']['news_days']:
                st.warning('Bạn đã đổi khoảng ngày. Bấm cập nhật để áp dụng; tin bên dưới vẫn theo khoảng truy vấn cũ.')
            if 'news' in record['using_previous']:
                st.warning('Tin bên dưới là bản lưu trong phiên trước lượt cập nhật bị lỗi; không phải tin mới vừa tải.')
            if record['news'] is None:
                st.info('Chưa có nguồn tin hợp lệ để hiển thị.')
            elif not record['news']:
                st.info('Không có tin vượt qua bộ lọc trong kết quả RSS nhận được; không có nghĩa doanh nghiệp không có tin tức.')
            for item in record['news'] or []:
                with st.container(border=True):
                    st.text(item['title'])  # External text is data, never HTML/LLM instructions.
                    stamp=datetime.fromisoformat(item['published_at']).strftime('%d/%m/%Y %H:%M')
                    st.caption(item['publisher']+' · ngày đăng theo RSS: '+stamp+' (VN) · chủ đề tự gắn: '+item['topic'])
                    st.link_button('Mở bài qua Google News',item['url'])
        with events_tab:
            st.markdown('**Sự kiện quyền — FHSC / Finhay**')
            st.caption('Lấy về: '+record['section_times'].get('events','chưa thành công')+
                       ' · Truy vấn: '+record['metadata']['events_start']+' đến '+record['metadata']['events_end']+
                       ' (180 ngày trước, 90 ngày tới). Lịch có thể thay đổi; đây không phải ngày tin được công bố.')
            if 'events' in record['using_previous']:
                st.warning('Sự kiện đang dùng bản lưu trước lượt cập nhật lỗi. Đối chiếu lại công bố mới nhất.')
            if record['events'] is None:
                st.info('Chưa có lịch sự kiện hợp lệ; không kết luận doanh nghiệp không có sự kiện.')
            elif not record['events']:
                st.info('Nguồn chưa trả sự kiện trong khoảng truy vấn; không bảo đảm lịch đầy đủ.')
            ordered=[]
            for event in record['events'] or []:
                status,stamp=event_status(event,today)
                ordered.append((event,status,stamp))
            ordered.sort(key=lambda r:(0 if r[1] in ('Hôm nay','Sắp tới') else 1,
                                       r[2] if r[1] in ('Hôm nay','Sắp tới') else '',
                                       -(date_number(r[2]))))
            if len(ordered)>30:
                st.caption(f'Hiển thị 30/{len(ordered)} sự kiện; tệp JSON tải về có toàn bộ bản đã lọc.')
            for event,status,stamp in ordered[:30]:
                with st.container(border=True):
                    st.text(event['title'])
                    st.caption(status+(' · mốc gần nhất: '+stamp if stamp else '')+' · '+EVENT_LABELS.get(event['event_type'],'Sự kiện khác'))
                    for key,label in [('ex_right_date','Ngày giao dịch không hưởng quyền'),('record_date','Ngày đăng ký cuối cùng'),
                                      ('payment_date','Ngày thanh toán dự kiến theo nguồn'),('issue_date','Ngày phát hành theo nguồn')]:
                        st.write(label+': '+(event[key] or 'Nguồn chưa ghi'))
                    if event['cash_per_share_vnd'] is not None:
                        st.write('Cổ tức tiền mặt theo nguồn: **'+number(event['cash_per_share_vnd'])+' đồng/cổ phiếu**, chưa trừ thuế.')
                        st.caption('Số chuẩn hóa có thể được thư viện suy ra từ tỷ lệ cổ tức; chưa xác minh độc lập với công bố gốc.')
                        if event.get('cash_title_conflict'):
                            st.warning('Tiêu đề nguồn ghi số tiền 0 nhưng cột chuẩn hóa có số tiền dương. '
                                       'Chưa xác minh số tiền thực trả; cần đối chiếu công bố gốc. Không dùng số này để tính quyền được nhận.')
                    if event['ratio_text']:
                        st.text('Tỷ lệ nguyên văn theo nguồn: '+event['ratio_text'])
                    st.write(event_explanation(event['event_type']))
            st.caption('Nguồn sự kiện hiện không trả đường dẫn công bố gốc. Hãy đối chiếu website quan hệ cổ đông/sở giao dịch '
                       'trước khi hành động. Chưa tự tính quyền được nhận hay sửa số lượng/giá vốn trong danh mục.')
        st.download_button('Tải tin và sự kiện '+symbol,json.dumps(record,ensure_ascii=False,indent=2,allow_nan=False),
                           file_name=symbol+'-tin-va-su-kien.json',mime='application/json',key='updates_export_'+symbol)
    with st.expander('Tôi nên đọc những gì có thể ảnh hưởng đến cổ phiếu?'):
        st.write('**Kết quả kinh doanh:** so với kế hoạch, cùng kỳ và dòng tiền; lợi nhuận tăng chưa bảo đảm giá tăng. '
                 '**Cổ tức/quyền:** kiểm tra điều kiện hưởng quyền, mốc ngày, thuế và điều chỉnh giá. '
                 '**Tăng vốn/nợ:** xem mục đích sử dụng tiền và khả năng pha loãng. '
                 '**Quản trị/pháp lý:** kiểm tra nghị quyết, công bố chính thức và thời điểm có hiệu lực.')
        st.write('Phản ứng giá còn tùy kỳ vọng trước đó, quy mô sự kiện và tình hình thị trường. '
                 'Ứng dụng chưa xác nhận tính đúng/sai của bài báo, chưa đọc toàn văn hoặc tự đưa khuyến nghị mua/bán.')


def date_number(value):
    return datetime.fromisoformat(value).date().toordinal() if value else 0
