"""Local-only key entry; never echo credentials or persist them in project files."""
from urllib.parse import urlsplit

import streamlit as st

from market_data import today_vn


def save_fhsc_key(value,issued_on=None):
    value=value.strip()
    if not value or len(value)>4096 or any(c.isspace() for c in value):
        raise ValueError('Nhập API Key FHSC hợp lệ, không kèm khoảng trắng hoặc Secret Key.')
    if issued_on and issued_on>today_vn():
        raise ValueError('Ngày tạo khóa không được ở tương lai.')
    import keyring
    from keyring.backends.Windows import WinVaultKeyring
    if not isinstance(keyring.get_keyring(),WinVaultKeyring):
        raise ValueError('Chưa mở được kho thông tin xác thực Windows; chưa lưu khóa.')
    import vnstock_oapi as oapi
    from vnstock_oapi.core import credentials,key_dates
    source=oapi.source('fhsc')
    # Use exactly the credential field of the installed official source, not a secret field.
    if [f.name for f in source.spec.credentials]!=['api_key']:
        raise ValueError('Cấu hình nguồn đã thay đổi; chưa lưu khóa.')
    credentials.keyring_set(source.name,source.profile,'api_key',value)
    source.forget_credentials()
    try:
        if issued_on:key_dates.record(source.name,source.profile,issued_on)
        else:key_dates.forget(source.name,source.profile)
    except Exception:
        return 'Đã lưu khóa, nhưng chưa ghi được ngày tạo. Chưa xác nhận hạn dùng; kiểm tra trên trang FHSC.'
    return None


def render_key_setup(on_saved=None,saver=save_fhsc_key):
    if st.session_state.get('read_only_demo'):
        return
    st.subheader('Đổi khóa dữ liệu FHSC / Finhay')
    if urlsplit(st.context.url or '').hostname not in ('localhost','127.0.0.1','::1'):
        st.info('Mở ứng dụng tại http://127.0.0.1:8501 trên máy của bạn để đổi khóa.')
        return
    st.write('Nhập **API Key của FHSC / Finhay**, không phải khóa tài khoản Vnstock. Không cần Secret Key.')
    st.caption('Chỉ khi bấm Lưu, khóa mới thay khóa FHSC đang cất trong kho thông tin xác thực Windows. '
               'Không ghi khóa vào tệp dự án. Lưu khóa không tự gọi API hoặc xác nhận khóa còn dùng được.')
    def submit_key():
        value=st.session_state.get('fhsc_new_key','')
        issued=st.session_state.get('fhsc_key_created')
        try:
            warning=saver(value,issued)
        except Exception:
            st.session_state['fhsc_key_feedback']=('error',None,issued is None)
        else:
            if on_saved:on_saved()
            st.session_state['fhsc_key_feedback']=('success',warning,issued is None)
        finally:
            st.session_state['fhsc_new_key']=''
    with st.form('fhsc_key_setup',clear_on_submit=True):
        st.text_input('API Key FHSC mới',type='password',key='fhsc_new_key',max_chars=4096)
        st.date_input('Ngày tạo khóa (không nhớ thì để trống)',value=None,max_value=today_vn(),key='fhsc_key_created')
        st.form_submit_button('Lưu khóa trên máy',on_click=submit_key)
    feedback=st.session_state.pop('fhsc_key_feedback',None)
    if feedback:
        state,warning,unknown_date=feedback
        if state=='error':
            # Provider/keyring exceptions may embed secrets. Never render/log their content.
            st.error('Chưa hoàn tất lưu khóa. Kiểm tra đã nhập API Key FHSC, không có khoảng trắng, và kho thông tin xác thực Windows đang hoạt động.')
        else:
            st.success('Đã lưu khóa vào kho thông tin xác thực Windows. Chưa thử kết nối; vào Giá và bấm Tải giá khi muốn kiểm tra.')
            if warning:st.warning(warning)
            if unknown_date:st.caption('Chưa có ngày tạo nên không ước tính hạn khóa. Xem hạn dùng trên trang nguồn dữ liệu.')
