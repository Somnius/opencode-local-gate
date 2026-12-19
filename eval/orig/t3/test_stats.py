from stats import average, median
def test_average():
    assert average([2, 4, 6]) == 4
def test_median_even():
    assert median([1, 2, 3, 4]) == 2.5
def test_median_odd():
    assert median([3, 1, 2]) == 2
