import math

import pandas as pd
import pytest

from analysis import compare_prices
from explanations import drawdown_episode, explain_metrics, money_example, number, plain_report
from answers import answer_question


def sample(prices=(100,120,90)):
    frame=pd.DataFrame({'date':pd.date_range('2026-01-01',periods=len(prices)), 'close':prices})
    metrics,growth=compare_prices({'MBB':frame})
    return frame,metrics.iloc[0].to_dict(),growth.index


def test_start_end_change_is_not_peak_to_trough_drop():
    frame,row,dates=sample()
    meaning=explain_metrics(row)
    assert 'thấp hơn đầu kỳ 10,00%' in meaning['change']
    assert 'cuối kỳ còn 90,00 điểm' in meaning['change']
    assert 'sâu nhất 25,00%' in meaning['drawdown']
    episode=drawdown_episode(frame,dates)
    assert episode['peak_date']=='2026-01-02'
    assert episode['trough_date']=='2026-01-03'
    assert episode['drop_pct']==pytest.approx(-25)
    example=money_example(row,10_000_000)
    assert example['end_amount']==pytest.approx(9_000_000)
    assert example['change_amount']==pytest.approx(-1_000_000)
    assert example['trough_amount']==pytest.approx(7_500_000)


def test_steady_increases_can_have_zero_return_dispersion():
    _,row,_=sample((100,110,121))
    meaning=explain_metrics(row)
    assert 'cao hơn đầu kỳ 21,00%' in meaning['change']
    assert 'Giá vẫn có thể tăng đều hoặc giảm đều' in meaning['volatility']
    assert 'Không ghi nhận' in meaning['drawdown']
    assert 'không có nghĩa cổ phiếu sẽ không giảm' in meaning['drawdown']


def test_same_start_and_end_can_hide_a_large_drawdown():
    _,row,_=sample((100,50,100))
    meaning=explain_metrics(row)
    assert 'cuối kỳ bằng' in meaning['change']
    assert 'sâu nhất 50,00%' in meaning['drawdown']


def test_drawdown_peak_must_precede_the_trough():
    frame,row,dates=sample((100,80,130,125))
    episode=drawdown_episode(frame,dates)
    assert episode['peak_date']=='2026-01-01'
    assert episode['trough_date']=='2026-01-02'
    assert episode['drop_pct']==pytest.approx(row['max_drawdown_pct'])


def test_episode_uses_same_shared_sessions_as_metrics():
    frame=pd.DataFrame({'date':pd.date_range('2026-01-01',periods=4),'close':[1000,100,120,90]})
    other=pd.DataFrame({'date':pd.date_range('2026-01-02',periods=3),'close':[10,11,12]})
    metrics,growth=compare_prices({'MBB':frame,'BID':other})
    episode=drawdown_episode(frame,growth.index)
    assert episode['peak_date']=='2026-01-03'
    assert episode['drop_pct']==pytest.approx(-25)


@pytest.mark.parametrize('amount',[0,-10,math.inf,math.nan])
def test_invalid_money_example_is_rejected(amount):
    _,row,_=sample()
    with pytest.raises(ValueError):
        money_example(row,amount)


def test_small_negative_change_not_displayed_as_zero_loss():
    _,row,_=sample((100,100,99.999))
    assert 'nhỏ hơn 0,01%' in explain_metrics(row)['change']
    assert number(-.000001,signed=True)=='+0,00'


def test_plain_question_and_report_keep_scope_and_do_not_invent_trade_results():
    frame,row,_=sample()
    answer=answer_question({'MBB':type('Item',(),{'frame':frame})()},[row],'Giải thích các chỉ số MBB dễ hiểu')
    assert answer.supported
    assert answer.text==plain_report([row])
    assert '2026-01-01 → 2026-01-03' in answer.text
    assert 'không phải mức lãi mỗi phiên' in answer.text
    assert 'không dự báo phiên tiếp theo' in answer.text
    assert 'không phải mức lỗ từ lúc bạn mua' in answer.text
    assert 'tổng lợi nhuận gồm cổ tức' in answer.text
