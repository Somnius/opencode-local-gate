import sys
sys.path.insert(0, ".")
from pkg import mod06
from pkg import mod11
from pkg import mod12
from pkg import mod28
from pkg import mod29
from pkg import mod30
from pkg import mod32
from pkg import mod35
from pkg import mod37
from pkg import mod39
from pkg import mod40
from pkg import mod44
def test_callers():
    assert mod06.alert6("hi") == "email:m6: hi"
    assert mod11.alert11("hi") == "email:m11: hi"
    assert mod12.alert12("hi") == "email:m12: hi"
    assert mod28.alert28("hi") == "email:m28: hi"
    assert mod29.alert29("hi") == "email:m29: hi"
    assert mod30.alert30("hi") == "email:m30: hi"
    assert mod32.alert32("hi") == "email:m32: hi"
    assert mod35.alert35("hi") == "email:m35: hi"
    assert mod37.alert37("hi") == "email:m37: hi"
    assert mod39.alert39("hi") == "email:m39: hi"
    assert mod40.alert40("hi") == "email:m40: hi"
    assert mod44.alert44("hi") == "email:m44: hi"
