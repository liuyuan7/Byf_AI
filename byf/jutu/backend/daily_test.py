import akshare as ak
from django.template.defaultfilters import date

date = "20261222"
data = ak.futures_daily_shfe(date=date)
print(type(data))
