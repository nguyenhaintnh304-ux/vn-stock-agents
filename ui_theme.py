"""Approved light/blue workspace, using native Streamlit controls and real data."""
from html import escape
import streamlit as st


def apply_theme():
    st.html('''<style>
    :root{--hub-ink:#17263c;--hub-muted:#526175;--hub-line:#dfe6f0;--hub-blue:#2458d3;--primary-color:#2458d3}
    .stApp{background:#f5f7fb;color:var(--hub-ink)}
    [data-testid="stSidebar"]{background:#fff;border-right:1px solid var(--hub-line)}
    [data-testid="stMainBlockContainer"]{max-width:1520px;padding:3rem clamp(24px,3.4vw,52px)}
    h1,h2,h3{color:var(--hub-ink);letter-spacing:-.025em}
    [data-testid="stSidebar"] [role="radiogroup"]{gap:.3rem}
    [data-testid="stSidebar"] [data-testid="stRadio"] label{padding:.4rem .25rem;min-height:44px}
    [data-testid="stVerticalBlockBorderWrapper"]>div{border-radius:12px}
    [data-testid="stMetricValue"]{font-variant-numeric:tabular-nums;font-size:clamp(1.35rem,2.1vw,2rem)}
    [data-testid="stMetricValue"], [data-testid="stMetricValue"] *,
    [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] *{white-space:normal!important;overflow:visible!important;text-overflow:clip!important;overflow-wrap:anywhere}
    [data-testid="stButton"] button,[data-testid="stDownloadButton"] button{min-height:44px;border-radius:8px}
    [data-testid="stBaseButton-primary"],[data-testid="stBaseButton-primaryFormSubmit"]{background:#2458d3!important;border-color:#2458d3!important;color:#fff!important}
    [data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-secondaryFormSubmit"]{background:#fff;border-color:#bfcee8;color:#234c99}
    [data-testid="stSidebar"] [data-testid="stBaseButton-primary"]{background:#eaf0fc!important;border-color:#eaf0fc!important;color:#2458d3!important}
    [data-testid="stSidebar"] [data-testid="stButton"] button{text-align:left;justify-content:flex-start;padding:12px 15px}
    [data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]{border-color:transparent;color:#526175}
    [data-testid="stForm"],[data-testid="stVerticalBlockBorderWrapper"]>div{background:#fff;border-color:#dfe6f0}
    [data-baseweb="input"],[data-baseweb="select"]>div{background:#fff;border-color:#bbc9df;border-radius:8px;min-height:44px}
    [role="tablist"]{gap:10px;border-bottom:1px solid #dfe6f0}
    [role="tab"]{min-height:46px;padding:10px 16px;border-radius:8px 8px 0 0;color:#526175}
    [role="tab"][aria-selected="true"]{background:#eaf0fc;color:#2458d3}
    [data-testid="stRadio"] [role="radiogroup"]{gap:8px;flex-wrap:wrap}
    [data-testid="stRadio"] label{min-height:44px;padding:8px 10px;border-radius:8px}
    [data-testid="stButton"] button p,[data-testid="stDownloadButton"] button p{white-space:normal!important;overflow:visible!important;text-overflow:clip!important;overflow-wrap:anywhere}
    [data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] p{color:#526175!important;font-size:.85rem;line-height:1.55}
    [data-testid="stMarkdownContainer"] p{line-height:1.6}
    .hub-kicker{font-size:.76rem;letter-spacing:.09em;font-weight:700;color:var(--hub-muted);margin:0 0 .5rem}
    .hub-stat{padding:1.25rem 1.35rem;background:#fff;border:1px solid var(--hub-line);border-radius:12px;height:100%}
    .hub-stat strong{display:block;font-size:2rem;line-height:1.3;margin:.5rem 0;color:var(--hub-ink)}
    .hub-stat span{font-size:.82rem;color:var(--hub-muted)}
    .hub-symbol{display:inline-block;padding:.3rem .7rem;background:#edf2fc;color:#234c99;border-radius:7px;font-weight:750}
    .hub-date{font-size:.8rem;color:var(--hub-muted)}
    .hub-hero h2{color:#fff;font-size:1.7rem;margin:8px 0 12px;line-height:1.3}
    .hub-hero p{color:#d4e0f5;margin:0;max-width:680px}
    .hub-hero small{color:#d4e0f5;letter-spacing:.08em}
    .st-key-home_hero{background:#183b78;border-radius:16px;padding:26px 30px;margin-bottom:12px}
    .st-key-home_hero [data-testid="stButton"] button{background:#fff!important;color:#183b78!important;border:0;font-weight:650}
    .hub-breadcrumb{color:#526175;font-size:.82rem;margin-bottom:8px}
    .hub-stepbar{display:flex;flex-wrap:wrap;gap:14px;padding:15px 20px;background:#edf2fc;color:#314d7d;border-radius:10px;margin-bottom:12px;font-size:.9rem}
    .hub-stepbar strong{color:#2458d3}
    .st-key-mobile_nav{display:none}
    .hub-brand{display:flex;align-items:center;gap:12px;margin:8px 0 30px}
    .hub-brand-icon{background:#2458d3;color:white;border-radius:10px;width:40px;height:40px;display:grid;place-items:center}
    .hub-brand-bars{display:flex;align-items:flex-end;gap:4px;height:22px}
    .hub-brand-bars i{display:block;width:4px;border-radius:1px;background:#fff}
    [class*="st-key-panel_"]{background:#fff;border:1px solid #dfe6f0;border-radius:14px;padding:22px}
    .st-key-panel_trade_guide{background:#edf3ff;border-color:#c9d8f3}
    .st-key-panel_start_entry{background:#f5f8ff;border-color:#c7d5ef}
    @media(max-width:700px){
      [data-testid="stMainBlockContainer"]{padding:4.5rem 1rem 2rem}
      h1{font-size:1.9rem!important}.hub-stat{padding:1rem}
      [data-testid="stMetricValue"]{font-size:1.6rem}
      [data-testid="stHorizontalBlock"]{flex-direction:column!important;align-items:stretch!important}
      [data-testid="stColumn"]{min-width:100%!important;width:100%!important;flex:1 1 100%!important}
      [data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],[data-testid="stExpandSidebarButton"]{display:none!important}
      [role="tablist"]{gap:4px!important;width:100%}
      [role="tab"]{flex:1 1 0%!important;min-width:0!important;padding:9px 4px!important;height:auto!important}
      [role="tab"] p{white-space:normal!important;font-size:.78rem!important;text-align:center}
      [data-testid="stMain"]{margin-left:0!important;width:100%!important;flex:1 1 100%!important}
      .st-key-mobile_nav{display:block;margin-bottom:12px}
      .st-key-mobile_nav [data-testid="stHorizontalBlock"]{flex-direction:row!important;gap:4px!important}
      .st-key-mobile_nav [data-testid="stColumn"]{min-width:0!important;width:25%!important;flex:1 1 0%!important}
      .st-key-mobile_nav button{font-size:.75rem;padding:8px 3px;min-height:46px}
      .st-key-mobile_nav .hub-brand{margin-bottom:16px}
      .st-key-home_hero{padding:22px}
    }
    </style>''')


def sidebar_brand():
    st.html('''<div class="hub-brand"><div class="hub-brand-icon"><span class="hub-brand-bars" aria-hidden="true"><i style="height:9px"></i><i style="height:15px"></i><i style="height:22px"></i></span></div><div><div style="font-size:1.2rem;font-weight:750;color:#17263c">Sổ theo dõi</div><div style="color:#526175;font-size:.8rem">Cổ phiếu Việt Nam</div></div></div>''')


def hero(title,subtitle,kicker='BẮT ĐẦU TỪ MỘT DOANH NGHIỆP'):
    st.html('<div class="hub-hero"><small>'+escape(kicker)+'</small><h2>'+escape(title)+'</h2><p>'+escape(subtitle)+'</p></div>')


def mobile_navigation(current):
    from navigation import navigate,MAIN_SECTIONS
    with st.container(key='mobile_nav'):
        sidebar_brand()
        for col,label,section in zip(st.columns(4),['Tổng quan','Tìm cổ phiếu','Danh mục','Trợ giúp'],MAIN_SECTIONS):
            col.button(label,key='mobile_'+section,type='primary' if current==section else 'secondary',width='stretch',on_click=navigate,args=(section,))
