import sys
sys.path.insert(0, ".")
from a import func_a
from b import helper_b
def test_app():
    assert func_a(2) == 21
    assert helper_b(3) == 30
