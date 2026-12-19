"""Explicit private-file import: propose, review, validate, confirm, then commit."""
from datetime import date
import hashlib
import json
import sqlite3

import pandas as pd
import streamlit as st

from portfolio_import import sheets,read_table,suggest_columns,schema_agent,FIELDS,normalize_rows,plain


def render_import(store,today,agent_reader=schema_agent):
    if 'portfolio_import_notice' in st.session_state:st.success(st.session_state.pop('portfolio_import_notice'))
    st.subheader('Nhập danh mục từ file')
    st.write('Agent giúp đọc cấu trúc. Bạn kiểm tra các con số trước khi lưu.')
    st.html('<div class="hub-stepbar"><strong>1 · Chọn file</strong><span>→</span><span>2 · Hiểu các cột</span><span>→</span><span>3 · Kiểm tra &amp; lưu</span></div>')
    with st.expander('File nào được hỗ trợ và dữ liệu được giữ ở đâu?'):
        st.write('Excel .xlsx hoặc CSV dạng bảng, tối đa 5 MB, 5.000 dòng. Agent local chỉ đọc các tên cột bạn đã chọn, không nhận các dòng dữ liệu bên dưới. File được xử lý trên máy này.')
        st.caption('Bảng đang giữ chỉ tạo được số dư đầu kỳ; không khôi phục các lần mua/bán bị thiếu. Chưa hỗ trợ PDF, ảnh, .xls, công thức Excel hoặc điều chỉnh chia tách/cổ tức tự động.')
    example='Ngày,Mã,Mua/Bán,Số lượng,Giá,Phí,Thuế\n2026-01-02,FPT,Mua,100,20000,10000,0\n2026-01-05,FPT,Bán,50,22000,5000,1000\n'
    st.download_button('Tải file mẫu CSV (số giả lập)',example.encode('utf-8-sig'),file_name='mau-giao-dich-gia-lap.csv',mime='text/csv')
    file=st.file_uploader('Chọn file danh mục hoặc lịch sử giao dịch',type=['xlsx','csv'],key='portfolio_upload',max_upload_size=5)
    if not file:return
    data=file.getvalue();digest=hashlib.sha256(data).hexdigest()
    try:
        choices=sheets(data,file.name)
        a,b=st.columns(2)
        sheet=a.selectbox('Trang tính',choices,key='import_sheet_'+digest[:12])
        header=b.number_input('Dòng chứa tên cột',1,30,1,key='import_header_'+digest[:12])
        table=read_table(data,file.name,sheet,int(header))
    except Exception:
        st.error('Chưa đọc được bảng. Kiểm tra định dạng, dung lượng, trang tính và dòng tiêu đề; có thể xuất riêng bảng thành CSV UTF-8.')
        return
    identity=digest+'_'+str(sheet)+'_'+str(header)
    token=hashlib.sha256(identity.encode()).hexdigest()[:16]
    st.caption(f'Đã đọc {len(table["rows"])} dòng. Dòng tiêu đề hoặc trang tính khác sẽ được kiểm tra lại từ đầu.')
    with st.expander('Xem 5 dòng đầu của file gốc'):
        st.dataframe(pd.DataFrame([{c['label']+' ['+c['id']+']':r['cells'].get(c['id']) for c in table['columns']} for r in table['rows'][:5]]),hide_index=True)
    st.subheader('2 · Hiểu các cột trong file')
    if st.button('Nhờ agent local đọc cấu trúc file',key='agent_'+token):
        try:
            with st.spinner('Agent đang đề xuất cách hiểu các cột trên máy…'):
                proposal=agent_reader(table)
            st.session_state['import_agent_'+token]=proposal
            # Populate controls before constructing them; the proposal is never a save instruction.
            for field,column in proposal['columns'].items():st.session_state['map_'+token+'_'+field]=column
            if proposal['file_type']!='unknown':st.session_state['type_'+token]=proposal['file_type']
            st.success('Đã có gợi ý từ agent, bổ sung bằng tên cột khớp rõ ràng nếu cần. Kiểm tra từng cột và đơn vị bên dưới; chưa lưu dòng nào.')
        except Exception:
            st.warning('Agent local chưa đọc được cấu trúc. Bạn vẫn có thể chọn các cột bên dưới bằng tay. Kiểm tra Ollama nếu muốn thử lại.')
    proposal=st.session_state.get('import_agent_'+token,suggest_columns(table))
    options={None:'Chưa chọn / không có trong file',**{c['id']:c['label']+' ['+c['id']+']' for c in table['columns']}}
    file_type=st.selectbox('File này chứa gì?',['trades','positions'],format_func=lambda v: 'Lịch sử mua/bán' if v=='trades' else 'Số cổ phiếu đang giữ (số dư đầu kỳ)',key='type_'+token)
    mapping={}
    with st.expander('Kiểm tra và ghép tên cột',expanded=True):
        for fields in (['date','symbol','kind','quantity','price'],['fee','tax','reference']):
            container=st.expander('Phí, thuế và mã tham chiếu',expanded=False) if fields[0]=='fee' else st.container()
            with container:
                cols=st.columns(2)
                for index,field in enumerate(fields):
                    if file_type=='positions' and field in ('kind','fee','tax'):mapping[field]=None;continue
                    key='map_'+token+'_'+field
                    if key not in st.session_state:st.session_state[key]=proposal['columns'].get(field)
                    mapping[field]=cols[index%2].selectbox(FIELDS[field],list(options),format_func=lambda v:options[v],key=key)
    a,b=st.columns(2)
    style=a.selectbox('Dấu phân cách số trong file',[None,'vi','en','plain'],
        format_func=lambda v:{None:'Chọn để tránh đọc nhầm số','vi':'Việt Nam: 20.000,50','en':'Quốc tế: 20,000.50','plain':'Không dấu hàng nghìn: 20000.50'}[v],key='style_'+token)
    scale=b.selectbox('Đơn vị cột giá',[None,1,1000],format_func=lambda v:{None:'Chọn đơn vị giá',1:'Đồng/cổ phiếu — 20000 nghĩa là 20.000đ',1000:'Nghìn đồng/cổ phiếu — 20 nghĩa là 20.000đ'}[v],key='scale_'+token)
    st.caption('Số lượng luôn là cổ phiếu, không phải lô. Phí/thuế luôn là tổng tiền đồng của cả giao dịch, không phải tỷ lệ % và không nhân theo đơn vị giá.')
    date_style=st.selectbox('Ngày dạng có dấu /',['dayfirst','monthfirst'],format_func=lambda v:'Ngày/tháng/năm' if v=='dayfirst' else 'Tháng/ngày/năm',key='date_'+token)
    opening_date=st.date_input('Ngày chốt số dư đầu kỳ',value=None,max_value=today,key='opening_'+token) if file_type=='positions' else None
    zero=st.checkbox('Tôi xác nhận phí/thuế bị trống thực sự là 0; nếu có phí, tôi sẽ bổ sung vào file trước khi nhập.',key='zero_'+token) if file_type=='trades' else False
    kind_map={}
    if file_type=='trades' and mapping.get('kind'):
        values=list(dict.fromkeys(str(r['cells'].get(mapping['kind']) or '').strip() for r in table['rows']))
        if len(values)>20:st.error('Cột mua/bán có quá nhiều giá trị; kiểm tra đã chọn đúng cột.');return
        for i,value in enumerate(values):
            initial='BUY' if plain(value) in ('mua','buy') else 'SELL' if plain(value) in ('ban','sell') else None
            choices=[None,'BUY','SELL']
            kind_map[value]=st.selectbox('Giá trị “'+value+'” nghĩa là',choices,index=choices.index(initial),
                                        format_func=lambda v:{None:'Chưa xác định', 'BUY':'Mua','SELL':'Bán'}[v],key='side_'+token+'_'+str(i))
    try:
        preview=normalize_rows(table,mapping,file_type,style,scale,date_style,kind_map,zero,opening_date)
    except ValueError as exc:st.info(str(exc));return
    st.subheader('3 · Kiểm tra trước khi lưu')
    errors=sum(r['error'] is not None for r in preview)
    if errors:st.warning(f'{errors} dòng chưa hợp lệ đang bỏ chọn. Kiểm tra để tránh thiếu lịch sử; dòng lỗi không được lưu.')
    # A changed mapping/unit/interpretation must not reuse an earlier confirmation.
    review=hashlib.sha256(json.dumps(preview,sort_keys=True,default=str).encode()).hexdigest()[:16]
    display=[]
    for item in preview:
        shown={FIELDS[k]:({'BUY':'Mua','SELL':'Bán','OPENING':'Số dư đầu kỳ'}[v] if k=='kind' else v) for k,v in (item['trade'] or {}).items()}
        display.append({'Nhập':item['error'] is None,'Dòng file':item['line'],**shown,'Lỗi':item['error'] or ''})
    st.caption('Giá trong bảng xem trước đã đổi sang đồng/cổ phiếu theo đơn vị bạn chọn; phí/thuế là đồng cho cả giao dịch.')
    editor=st.data_editor(pd.DataFrame(display),hide_index=True,disabled=[c for c in pd.DataFrame(display).columns if c!='Nhập'],key='preview_'+token+'_'+review)
    st.caption('Chỉ cột Nhập được chọn/bỏ. Dòng lỗi phải sửa trong file hoặc bỏ chọn. Các giao dịch cùng ngày giữ thứ tự dòng trong file; hãy sắp xếp đúng trước khi nhập.')
    selected=editor.loc[editor['Nhập'],'Dòng file'].tolist()
    chosen=[r for r in preview if r['line'] in selected]
    if not chosen:st.info('Chưa có dòng nào được chọn.');return
    if any(r['error'] for r in chosen):st.error('Có dòng lỗi được chọn; chưa thể lưu.');return
    trades=[r['trade'] for r in chosen]
    review=hashlib.sha256(json.dumps(trades,sort_keys=True).encode()).hexdigest()[:16]
    try:store.preview(trades)
    except ValueError as exc:st.error(str(exc));return
    duplicate=st.checkbox('Tôi đã kiểm tra: nếu có dòng giống giao dịch cũ, đó là giao dịch khác thật sự và tôi muốn lưu thêm.',key='duplicate_'+token+'_'+review)
    confirm=st.checkbox('Tôi đã kiểm tra ngày, mã, loại giao dịch, số cổ phiếu, đơn vị giá và phí/thuế; đồng ý lưu các dòng đã chọn.',key='confirm_'+token+'_'+review)
    if file_type=='positions':
        st.warning('Chỉ tạo số dư đầu kỳ theo giá vốn trong file; phí trước kỳ được coi đã nằm trong giá vốn này. Không suy ra lãi/lỗ bán trong quá khứ.')
    if st.button('Xác nhận nhập '+str(len(trades))+' dòng',disabled=not confirm,type='primary',key='save_'+token):
        try:
            count=store.save(trades,digest=digest,allow_duplicates=duplicate)
            st.session_state['portfolio_import_notice']=f'Đã lưu {count} dòng. File này không thể nhập lần hai; xem Tổng quan & lịch sử để kiểm tra.'
            st.rerun()
        except (ValueError,OSError,sqlite3.Error) as exc:st.error(str(exc) if isinstance(exc,ValueError) else 'Chưa lưu được. Dữ liệu trước đó được giữ nguyên.')
