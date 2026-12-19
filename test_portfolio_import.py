from io import BytesIO
from datetime import date
import pytest
from openpyxl import Workbook
from portfolio_import import read_table,sheets,suggest_columns,normalize_rows,validate_mapping,parse_number,complete_proposal


def csv_table():
    data='Ngày;Mã;Mua/Bán;Số lượng;Giá;Phí;Thuế\n02/01/2026;FPT;Mua;100;20.000,50;10.000;0\n03/01/2026;FPT;Bán;50;22.000;5.000;1000\n'.encode('utf-8-sig')
    return read_table(data,'test.csv','CSV')


def test_vietnamese_csv_requires_explicit_units_and_preserves_fees():
    table=csv_table();mapping=suggest_columns(table)['columns']
    result=normalize_rows(table,mapping,'trades','vi',1,'dayfirst',{'Mua':'BUY','Bán':'SELL'})
    assert all(r['error'] is None for r in result)
    assert result[0]['trade']['price']=='20000.50'
    assert result[0]['trade']['fee']=='10000'
    assert result[1]['trade']['kind']=='SELL'
    with pytest.raises(ValueError):normalize_rows(table,mapping,'trades',None,None,'dayfirst',{})


def test_excel_sheet_offset_duplicate_headers_and_formula_never_executed():
    book=Workbook();page=book.active;page.title='Giao dịch'
    page.append(['Sao kê thử']);page.append(['Ngày','Mã','Mua/Bán','Số lượng','Giá','Phí','Thuế'])
    page.append([date(2026,1,2),'FPT','BUY',100,20000,0,0])
    page.append([date(2026,1,3),'FPT','BUY',100,'=10000+10000',0,0])
    stream=BytesIO();book.save(stream);data=stream.getvalue()
    assert sheets(data,'test.xlsx')==['Giao dịch']
    table=read_table(data,'test.xlsx','Giao dịch',2)
    result=normalize_rows(table,suggest_columns(table)['columns'],'trades','plain',1,'dayfirst',{'BUY':'BUY'})
    assert result[0]['error'] is None and result[1]['error'] is not None


def test_positions_require_opening_date_and_do_not_invent_trade_history():
    table=read_table(b'symbol,quantity,price\nFPT,100,20\n','p.csv','CSV')
    mapping=suggest_columns(table)['columns']
    result=normalize_rows(table,mapping,'positions','plain',1000,'dayfirst',{},opening_date=date(2026,1,2))
    assert result[0]['trade']['kind']=='OPENING' and result[0]['trade']['price']=='20000'
    assert result[0]['trade']['fee']=='0'
    assert normalize_rows(table,mapping,'positions','plain',1000,'dayfirst',{})[0]['error']


def test_missing_costs_are_not_silently_zero_and_unknown_side_is_blocked():
    table=read_table(b'date,symbol,kind,quantity,price\n2026-01-02,FPT,B,100,20000\n','t.csv','CSV')
    mapping=suggest_columns(table)['columns']
    assert normalize_rows(table,mapping,'trades','plain',1,'dayfirst',{'B':'BUY'})[0]['error']
    assert normalize_rows(table,mapping,'trades','plain',1,'dayfirst',{},True)[0]['error']
    assert normalize_rows(table,mapping,'trades','plain',1,'dayfirst',{'B':'BUY'},True)[0]['trade']


@pytest.mark.parametrize('columns',[{'symbol':'invented'}, {'symbol':'c0','quantity':'c0'}, {'price':['c0']}])
def test_agent_cannot_invent_or_duplicate_column_ids(columns):
    with pytest.raises(ValueError):validate_mapping({'file_type':'trades','columns':columns,'notes':''},csv_table())


def test_wrong_number_locale_does_not_guess_or_strip_currency():
    with pytest.raises(ValueError):parse_number('20.000,50','en')
    with pytest.raises(ValueError):parse_number('20.000 đồng','vi')


def test_agent_uncertainty_can_use_exact_header_without_overriding_other_columns():
    table=read_table(b'Trade Date,Ticker,Side,Quantity,Price\n2026-01-02,FPT,BUY,100,20000\n','t.csv','CSV')
    result=complete_proposal({'file_type':'trades','columns':{'date':None,'symbol':'c1','kind':'c2','quantity':'c3','price':'c4'}},table)
    assert result['columns']['date']=='c0' and result['columns']['symbol']=='c1'


def test_agent_prompt_contains_only_headers_not_private_cells():
    from portfolio_import import schema_prompt
    table=read_table(b'date,symbol,kind,quantity,price\nPRIVATE_SENTINEL,FPT,BUY,123456,98765\n','t.csv','CSV')
    prompt=schema_prompt(table)
    assert 'PRIVATE_SENTINEL' not in prompt and '123456' not in prompt and '98765' not in prompt
    assert 'UNTRUSTED DATA' in prompt
