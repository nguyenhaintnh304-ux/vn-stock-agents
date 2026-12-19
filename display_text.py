"""Display-only wording. Original reports, values and exports remain unchanged."""
from datetime import datetime
from company_updates import VN


def readable_time(value):
    try:return datetime.fromisoformat(value).astimezone(VN).strftime('%H:%M ngày %d/%m/%Y')
    except (ValueError,TypeError):return str(value)


def plain_words(text):
    for old,new in [('LNST','lợi nhuận sau thuế'),('RSS','nguồn tin'),('max drawdown','mức giảm từ đỉnh')]:
        text=text.replace(old,new)
    return text
