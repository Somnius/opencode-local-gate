import sys
sys.path.insert(0, ".")
from inv.models import Item
from inv.pricing import line_total, apply_discount
from inv.report import format_total
from inv.store import Store

def test_cents():
    assert Item("pen", 150).price == 150
    assert line_total(Item("pen", 150), 3) == 450
def test_discount():
    assert apply_discount(1000, 10) == 900
    assert isinstance(apply_discount(999, 10), int)
def test_format():
    assert format_total(450) == "$4.50"
    assert format_total(5) == "$0.05"
def test_store():
    s = Store(); s.add(Item("pen", 150), 3); s.add(Item("cap", 99), 1)
    assert s.total() == 549 and isinstance(s.total(), int)
