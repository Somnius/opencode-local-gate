from service import greeting, ids
from api import get_user
def test_all():
    assert greeting(3) == "Hello, user3"
    assert ids([1, 2]) == [1, 2]
    assert get_user(7)["id"] == 7
