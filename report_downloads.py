"""Portable, self-contained reports; raw source HTML is never executed."""
from html import escape

from markdown_it import MarkdownIt
import streamlit as st

from stock_report import export_report


def html_report(report):
    body=MarkdownIt('commonmark',{'html':False}).render(export_report(report))
    title=escape(str(report['symbol'])+' — Báo cáo cổ phiếu')
    return f'''<!doctype html>
<html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{title}</title><style>
body{{font:17px/1.7 system-ui,sans-serif;color:#17263c;background:#f5f7fb;margin:0}}
main{{max-width:900px;margin:auto;padding:28px;background:white;overflow-wrap:anywhere}}
h1,h2{{line-height:1.3}}h1{{font-size:1.8rem}}h2{{font-size:1.3rem;margin-top:2rem}}
a{{color:#2458d3}}li{{margin:.5rem 0}}@media print{{body{{background:white}}main{{padding:0}}}}
</style></head><body><main>{body}</main></body></html>'''


def report_downloads(report,label,stem,key):
    st.download_button(label+' (HTML)',html_report(report),file_name=stem+'.html',
                       mime='text/html',key=key+'_html')
    st.caption('Mở tệp HTML bằng trình duyệt để đọc. Muốn lưu PDF: mở tệp, chọn In → Lưu dưới dạng PDF.')
    with st.expander('Định dạng khác: Markdown'):
        st.download_button('Tải Markdown '+report['symbol'],export_report(report),
                           file_name=stem+'.md',mime='text/markdown',key=key+'_md')
