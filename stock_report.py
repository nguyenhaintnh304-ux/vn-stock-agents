"""Evidence-bound per-stock synthesis; no position sizing, targets or cloud AI."""
from dataclasses import dataclass,field
from datetime import datetime,timedelta
import re

import pandas as pd

from analysis import compare_prices
from business import fetch_business,report_years,year_metrics,year_growth,business_facts
from cash_flow import cash_flow_observations
from company_updates import VN,fetch_updates,event_status,EVENT_LABELS,google_link
from data_quality import quality_rows
from explanations import number
from market_data import fetch_prices
from portfolio import symbol_code
from quarterly import fetch_quarterly,quarter_periods,quarter_metrics,quarter_report


@dataclass
class ReportInput:
    symbol: str
    fetched_at: str
    start: str
    end: str
    prices: object = None
    business: object = None
    updates: object = None
    errors: dict = field(default_factory=dict)
    quarterly: object = None


def fetch_report(symbol,days=180,progress=None,now=None,
                 price_fetcher=fetch_prices,business_fetcher=fetch_business,updates_fetcher=fetch_updates,
                 quarterly_fetcher=fetch_quarterly):
    symbol=symbol_code(symbol)
    if days not in (90,180,365):
        raise ValueError('Khoảng giá hỗ trợ 90, 180 hoặc 365 ngày.')
    now=now or datetime.now(VN)
    end=now.date()
    start=end-timedelta(days=days)
    result=ReportInput(symbol,now.isoformat(timespec='seconds'),start.isoformat(),end.isoformat())
    for name,label in [('prices','Giá lịch sử'),('business','Tài chính và dòng tiền'),('quarterly','Báo cáo quý'),('updates','Tin và sự kiện')]:
        if progress: progress(symbol+' · '+label+'…')
        try:
            if name=='prices':
                value=price_fetcher(symbol,start,end)
            elif name=='business':
                value=business_fetcher(symbol,progress=progress)
            elif name=='quarterly':
                if quarterly_fetcher is None:
                    continue
                value=quarterly_fetcher(symbol,progress=progress)
            else:
                value=updates_fetcher(symbol,days=30)
            if value.symbol!=symbol:
                raise ValueError('Mã nguồn không khớp.')
            setattr(result,name,value)
        except Exception:
            result.errors[name]=label+': chưa lấy/kiểm chứng được. Báo cáo phần này chưa đầy đủ.'
    result.fetched_at=datetime.now(VN).isoformat(timespec='seconds')
    return result


def build_report(data,now=None):
    now=now or datetime.now(VN)
    report={'symbol':symbol_code(data.symbol),'fetched_at':data.fetched_at,
            'requested_start':data.start,'requested_end':data.end,
            'price':None,'financial':None,'news':None,'events':None,
            'highlights':[],'risks':[],'checks':[],'sources':[],
            'missing':list(data.errors.values()),'component_errors':{}}
    h,r,c=report['highlights'],report['risks'],report['checks']
    if data.prices is not None:
        try:
            item=data.prices
            if item.symbol!=data.symbol or item.frame.attrs.get('price_unit')!='thousand_vnd':
                raise ValueError('Price symbol/unit mismatch')
            metrics,_=compare_prices({data.symbol:item.frame})
            p=metrics.iloc[0].to_dict()
            p['sessions']=int(p['sessions'])
            p['excluded_sessions']=int(p['excluded_sessions'])
            p['last_close_vnd']=float(item.frame.sort_values('date').iloc[-1]['close'])*1000
            p['basis']=item.price_basis
            p['fetched_at']=item.fetched_at
            p['quality']=quality_rows({data.symbol:item},data.end,now)[0]['Kiểm tra độ mới']
            report['price']=p
            h.append(f"Giá đóng cửa từ {p['start']} đến {p['end']} thay đổi {number(p['price_return_pct'],signed=True)}% qua {p['sessions']} phiên có số liệu. Đây không phải lãi/lỗ tài khoản.")
            r.append(f"Trong khoảng giá này, nhịp giảm sâu nhất tính từ đỉnh đóng cửa là {number(p['max_drawdown_pct'])}%; mức dao động giữa các phiên là {number(p['daily_volatility_pct'])}%. Lịch sử không cho biết mức lỗ tối đa trong tương lai.")
            if 'Cần kiểm tra' in p['quality'] or 'có thể cũ' in p['quality']:
                r.append('Độ mới giá cần kiểm tra: '+p['quality']+'.')
            report['sources'].append({'section':'Giá lịch sử','source':item.source,'period':p['start']+' → '+p['end'],
                                      'fetched_at':item.fetched_at,'note':p['quality']+' · '+p['basis']})
        except Exception:
            report['missing'].append('Giá lịch sử chưa qua kiểm tra mã/đơn vị/chỉ số; chưa dùng trong báo cáo.')
    snapshot=data.business
    if snapshot is not None:
        report['component_errors'].update(snapshot.errors)
        report['missing'].extend(snapshot.errors.values())
        try:
            if snapshot.symbol!=data.symbol: raise ValueError('Business symbol mismatch')
            # Do not label a current incomplete calendar year as the latest completed annual report.
            years=[y for y in report_years(snapshot) if int(y)<now.year]
            if years:
                year=years[0]
                m=year_metrics(snapshot,year)
                prev=year_metrics(snapshot,str(int(year)-1))
                f=business_facts(snapshot,m)
                f['net_margin_pct']=m['net_margin_pct']
                f['liabilities_assets_pct']=m['liabilities_assets_pct']
                f['revenue_growth_pct']=None
                f['profit_growth_pct']=None
                if not m['issues'] and not prev['issues']:
                    for key in ('revenue','profit'):
                        f[key+'_growth_pct']=year_growth(m[key],prev[key])[0]
                report['financial']=f
                if m['issues']:
                    r.append('Báo cáo tài chính năm '+year+' có cảnh báo đối chiếu kế toán; chưa dùng tỷ lệ hoặc tăng trưởng để nhận xét.')
                else:
                    for key,label in [('revenue',f['revenue_label']),('profit','Lợi nhuận sau thuế toàn doanh nghiệp')]:
                        value=f[key]
                        growth=f[key+'_growth_pct']
                        if value is not None:
                            h.append(label+' năm '+year+': '+amount(value)+
                                     (f"; thay đổi {number(growth,signed=True)}% so với {int(year)-1}." if growth is not None else '; chưa đủ cơ sở tính tăng trưởng % so với năm liền trước.'))
                    if f['profit'] is not None and f['profit']<0:
                        r.append('Doanh nghiệp ghi nhận lỗ sau thuế năm '+year+'. Cần đọc nguyên nhân và khả năng cải thiện, chưa suy ra từ một con số.')
                    if f['equity'] is not None and f['equity']<=0:
                        r.append('Vốn chủ sở hữu năm '+year+' không dương; cần kiểm tra báo cáo gốc và khả năng đáp ứng nghĩa vụ tài chính.')
                if f['company_type']=='regular' and f['liabilities_assets_pct'] is not None:
                    h.append('Nợ phải trả / tài sản năm '+year+': '+number(f['liabilities_assets_pct'])+'%. Nợ phải trả gồm nhiều nghĩa vụ, chưa tách riêng nợ vay có lãi; không tự chấm mức an toàn.')
                if f['company_type']!='regular':
                    c.append('Đây là doanh nghiệp tài chính: không áp tỷ lệ tiền kinh doanh/lợi nhuận hoặc ngưỡng nợ của doanh nghiệp sản xuất. Ngân hàng cần xem thêm nợ xấu, dự phòng, CAR và thanh khoản; bản này chưa đủ các chỉ tiêu đó.')
                cash=f['cash_flow']
                if cash['issues']:
                    r.append('Dòng tiền năm '+year+' có cảnh báo đối chiếu; chưa dùng tỷ lệ hoặc dấu dòng tiền để kết luận.')
                else:
                    if cash['operating'] is not None:
                        h.append('Tiền kinh doanh thuần năm '+year+': '+amount(cash['operating'])+'. Dương là thu ròng, âm là chi ròng.')
                    for observation in cash_flow_observations(cash):
                        if f['company_type']=='regular':
                            (r if ('báo lãi nhưng' in observation or 'âm liên tiếp' in observation) else c).append(observation)
                p=report['price']
                if (p and f['profit_growth_pct'] is not None and f['profit_growth_pct']>0 and p['price_return_pct']<0):
                    h.append('Giá giảm trong khoảng '+p['start']+' → '+p['end']+' dù LNST năm '+year+' tăng so với năm trước. Hai khoảng thời gian khác nhau; chưa chứng minh thị trường định giá sai hoặc nguyên nhân giá giảm.')
                for key,label in [('revenue','Doanh thu/thu nhập'),('profit','Lợi nhuận'),('assets','Tài sản'),('liabilities','Nợ phải trả'),('equity','Vốn chủ')]:
                    if f[key] is None: report['missing'].append(label+' năm '+year+': chưa có số liệu hợp lệ.')
                if any(cash[k] is None for k in ('operating','investing','financing')):
                    report['missing'].append('Chưa đủ ba dòng tiền chính cùng năm '+year+'.')
                if cash['flow_reconciles'] is None or cash['cash_reconciles'] is None:
                    c.append('Dòng tiền năm '+year+' thiếu số để đối chiếu đầy đủ hai phép tính đầu kỳ/cuối kỳ; khớp một phần không có nghĩa đã kiểm chứng toàn báo cáo.')
                if int(year)<now.year-1:
                    r.append('Báo cáo năm gần nhất lấy được là '+year+'; chưa có năm '+str(now.year-1)+' để cập nhật bức tranh tài chính.')
                report['sources'].append({'section':'Tài chính và dòng tiền','source':'FHSC / Finhay qua Vnstock',
                    'period':'Báo cáo năm '+year,'fetched_at':snapshot.fetched_at,
                    'note':'Chưa xác minh độc lập phạm vi riêng/hợp nhất, kiểm toán và ngày công bố. Không thay cho báo cáo quý gần nhất.'})
            else:
                report['missing'].append('Chưa có báo cáo năm đã kết thúc để ghép tài chính và dòng tiền; không dùng năm hiện tại thay thế.')
        except Exception:
            report['financial']=None
            report['missing'].append('Tài chính/dòng tiền không ghép được đúng mẫu biểu và kỳ; chưa nhận xét phần này.')
    if report['financial'] is not None:
        f=report['financial']
        for key,label in [('pe_source','P/E'),('pb_source','P/B')]:
            if f[key] is None or f[key]<=0:
                c.append(label+' chưa có số dương phù hợp để diễn giải; không coi chỉ số thiếu/âm là cổ phiếu rẻ.')
        c.append('P/E/P/B là bảng tổng quan lúc tải với cơ sở kỳ riêng theo nguồn; không phải tỷ số lịch sử của năm tài chính đã chọn. Thấp chưa đủ kết luận rẻ, chưa tính giá trị hợp lý.')
    updates=data.updates
    if updates is not None:
        if updates.symbol!=data.symbol:
            report['missing'].append('Tin/sự kiện không khớp mã; chưa ghép vào báo cáo.')
        else:
            report['missing'].extend(updates.errors.values())
            report['news']=updates.news
            report['events']=updates.events
            if updates.news is None:
                report['missing'].append('Tin tức: chưa có kết quả nguồn hợp lệ trong lượt tổng hợp này.')
            if updates.events is None:
                report['missing'].append('Sự kiện: chưa có lịch nguồn hợp lệ trong lượt tổng hợp này.')
            report['sources'].append({'section':'Tin và sự kiện','source':'Google News RSS (tin); FHSC (sự kiện)',
                'period':str(updates.metadata.get('news_days',30))+' ngày tin; lịch '+str(updates.metadata.get('events_start','?'))+' → '+str(updates.metadata.get('events_end','?')),
                'fetched_at':updates.fetched_at,'note':'Tin khớp từ khóa, chưa xác minh pháp nhân/toàn văn; lịch không phải ngày công bố.'})
            upcoming=[]
            for event in updates.events or []:
                status,stamp=event_status(event,now.date())
                if status in ('Hôm nay','Sắp tới'):
                    upcoming.append((stamp,event))
                if event.get('cash_title_conflict'):
                    r.append('Có sự kiện cổ tức mà tiêu đề ghi 0 nhưng cột chuẩn hóa có tiền dương. Chưa xác minh số tiền thực trả; không dùng để tính quyền.')
            upcoming.sort(key=lambda x:x[0])
            if upcoming:
                stamp,event=upcoming[0]
                h.append('Mốc sự kiện gần nhất từ '+now.date().isoformat()+': '+stamp+' — '+EVENT_LABELS.get(event['event_type'],'Sự kiện khác')+'. Cần kiểm tra điều kiện/ngày trong công bố gốc; lịch có thể thay đổi.')
            if updates.events==[]:
                c.append('Nguồn chưa trả sự kiện trong khoảng truy vấn; chưa chứng minh không có sự kiện.')
            if updates.news is not None:
                h.append('RSS trả '+str(len(updates.news))+' tin vượt qua bộ lọc cho mã trong '+str(updates.metadata.get('news_days',30))+' ngày. Đây là kết quả tìm kiếm, chưa xác nhận mọi bài đều nói về đúng doanh nghiệp.')
    if data.prices is None and 'prices' not in data.errors:
        report['missing'].append('Chưa có giá lịch sử.')
    if snapshot is None and 'business' not in data.errors:
        report['missing'].append('Chưa có tài chính/dòng tiền.')
    if updates is None and 'updates' not in data.errors:
        report['missing'].append('Chưa có tin và sự kiện.')
    if data.quarterly is not None:
        try:
            qs=data.quarterly
            if qs.symbol!=data.symbol: raise ValueError('Quarterly symbol mismatch')
            report['missing'].extend(qs.errors.values())
            periods=quarter_periods(qs)
            if not periods: raise ValueError('No completed quarter')
            q=quarter_metrics(qs,periods[0])
            report['quarterly']=q
            h.append('Nguồn đã có số gắn kỳ '+q['period']+'; xem mục báo cáo quý để cập nhật ngoài số năm. Cơ sở quý riêng/lũy kế vẫn cần xác minh.')
            c.append('Báo cáo quý có số nguồn nhưng chưa tự xác nhận cơ sở kỳ hoặc so tăng trưởng. Có thể kiểm tra và xác nhận tại Phân tích doanh nghiệp → Báo cáo quý.')
            report['sources'].append({'section':'Báo cáo quý','source':'FHSC / Finhay qua Vnstock','period':q['period'],
                                      'fetched_at':qs.fetched_at,'note':'Kỳ đã kết thúc nguồn trả; chưa xác minh quý riêng/lũy kế, ngày công bố hoặc thay đổi phạm vi hợp nhất.'})
        except Exception:
            report['missing'].append('Chưa ghép được báo cáo quý đúng mã/mẫu biểu/kỳ đã kết thúc.')
    c.extend(['Đọc các con số theo đúng mốc riêng: lịch sử giá, báo cáo năm, bảng định giá và ngày đăng tin không cùng kỳ.',
              'Chưa có TTM tự tính, chi tiết CAPEX, DCF hoặc toàn bộ công bố chính thức. Thiếu dữ liệu không đồng nghĩa không có rủi ro.',
              'Tin chưa được kiểm chứng không dùng làm nguyên nhân giải thích giá. Đọc bài và công bố gốc trước khi quyết định.'])
    for key in ('highlights','risks','checks','missing'):
        report[key]=list(dict.fromkeys(report[key]))
    report['status']='Có phần thiếu hoặc chưa kiểm chứng' if report['missing'] else 'Đã ghép các nguồn; vẫn cần đối chiếu'
    return report


def amount(value):
    return 'chưa có số liệu' if value is None else number(value/1e9)+' tỷ đồng'


def report_text(report):
    """Core text has only trusted templates/numbers; no external headlines in agent context."""
    lines=[f"# {report['symbol']} — Báo cáo tổng hợp dễ hiểu",'Tạo lúc '+report['fetched_at']+' · '+report['status']+'.',
           '## Điểm đáng chú ý']
    lines.extend('- '+s for s in report['highlights'])
    if not report['highlights']: lines.append('Chưa đủ số liệu để nêu điểm đáng chú ý.')
    lines.append('## Rủi ro và tín hiệu cần xem kỹ')
    lines.extend('- '+s for s in report['risks'])
    if not report['risks']: lines.append('Chưa phát hiện tín hiệu theo các quy tắc đang kiểm tra; không đồng nghĩa cổ phiếu an toàn.')
    f=report['financial']
    if f:
        lines.extend(['## Tài chính, dòng tiền và định giá',
                      '- Báo cáo năm '+f['year']+': tài sản '+amount(f['assets'])+'; nợ phải trả '+amount(f['liabilities'])+'; vốn chủ '+amount(f['equity'])+'.',
                      '- Tiền đầu tư thuần '+amount(f['cash_flow']['investing'])+'; tiền tài chính thuần '+amount(f['cash_flow']['financing'])+'. Âm/dương không tự nói lên tốt/xấu.'])
        for key in ('pe','pb'):
            v=f[key+'_source']
            basis={'current_price_trailing_12m':'giá hiện tại / lợi nhuận mỗi cổ phiếu trượt 12 tháng theo nhãn nguồn',
                   'current_price_latest_book':'giá hiện tại / giá trị sổ sách mỗi cổ phiếu gần nhất theo nhãn nguồn'}.get(f[key+'_basis'],'nguồn chưa ghi rõ cơ sở kỳ')
            lines.append('- '+key[0].upper()+'/'+key[1].upper()+': '+(number(v)+' lần' if v is not None and v>0 else 'chưa có số dương phù hợp')+'; cơ sở: '+basis+'.')
    if report.get('quarterly'):
        lines.extend(['## Báo cáo quý gần nhất từ nguồn',quarter_report(report['symbol'],report['quarterly'])])
    lines.append('## Cần kiểm tra thêm')
    lines.extend('- '+s for s in report['checks'])
    if report['missing']:
        lines.append('## Phần còn thiếu / nguồn lỗi')
        lines.extend('- '+s for s in report['missing'])
    lines.append('## Ngày và nguồn dữ liệu')
    for source in report['sources']:
        lines.append('- '+source['section']+': '+source['source']+' · '+source['period']+' · lấy về '+source['fetched_at']+'. '+source['note'])
    lines.append('Báo cáo hỗ trợ đọc dữ liệu, chưa kiểm toán độc lập; không chấm điểm mua/bán, dự báo giá hoặc tính lãi/lỗ danh mục cá nhân.')
    return '\n\n'.join(lines)


def agent_facts(report):
    # No news/article content, watchlist membership, cost or quantity enters the agents.
    f=report['financial']
    q=report.get('quarterly')
    return {'symbol':report['symbol'],'fetched_at':report['fetched_at'],'price':report['price'],
            'annual_year':f['year'] if f else None,
            'revenue':f['revenue'] if f else None,'profit':f['profit'] if f else None,
            'operating_cash':f['cash_flow']['operating'] if f else None,
            'quarterly':{key:q[key] for key in ('period','income_basis','cash_basis','revenue','profit')} if q else None,
            'matched_news_count':len(report['news']) if report['news'] is not None else None,
            'event_count':len(report['events']) if report['events'] is not None else None,
            'missing_count':len(report['missing'])}


def markdown_escape(text):
    return re.sub(r'([\\`*_{}\[\]()<>#!|])',r'\\\1',str(text))


def export_report(report):
    lines=[report_text(report),'## Tin khớp từ khóa — chưa xác minh đúng pháp nhân']
    if report['news'] is None:
        lines.append('Chưa có nguồn tin hợp lệ.')
    elif not report['news']:
        lines.append('Không có tin vượt qua bộ lọc; không đồng nghĩa doanh nghiệp không có tin tức.')
    for item in (report['news'] or [])[:5]:
        url=google_link(item['url'])
        if url:
            lines.append('- '+markdown_escape(item['title'])+' · '+markdown_escape(item['publisher'])+' · '+item['published_at']+' · [Mở qua Google News]('+url+')')
    lines.append('## Sự kiện từ nguồn — cần đối chiếu công bố gốc')
    if report['events'] is None: lines.append('Chưa có lịch hợp lệ.')
    elif not report['events']: lines.append('Nguồn chưa trả sự kiện trong khoảng truy vấn.')
    for event in report['events'] or []:
        lines.append('- '+markdown_escape(event['title'])+' · không hưởng quyền '+str(event['ex_right_date'] or 'chưa ghi')+
                     ' · đăng ký cuối cùng '+str(event['record_date'] or 'chưa ghi')+' · thanh toán '+str(event['payment_date'] or 'chưa ghi')+'.')
    return '\n\n'.join(lines)
