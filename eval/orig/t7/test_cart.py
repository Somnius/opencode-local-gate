from cart import total
def test_bulk():
    assert total([{"price": 10, "qty": 10}], "GR") == 111.6
def test_small():
    assert total([{"price": 5, "qty": 2}], "DE") == 11.9
def test_nine():
    assert total([{"price": 10, "qty": 9}], "DE") == 107.1
