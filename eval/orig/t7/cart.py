from rates import tax_rate
from discounts import bulk_discount

def total(items, country):
    sub = sum(i["price"] * i["qty"] * (1 - bulk_discount(i["qty"])) for i in items)
    return round(sub * (1 + tax_rate(country)), 2)
