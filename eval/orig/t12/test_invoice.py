import sys
sys.path.insert(0, ".")
from invoice import total_cents
def test_simple():
    assert total_cents([(1000, 1)], 0.07) == 1070
def test_halves():
    assert total_cents([(50, 1)], 0.05) == 53      # 52.5 -> 53 (half up)
    assert total_cents([(10, 1)], 0.25) == 13      # 12.5 -> 13
def test_per_invoice_not_per_line():
    assert total_cents([(33, 1), (33, 1), (33, 1)], 0.07) == 106   # subtotal 99, tax 6.93 -> 7
