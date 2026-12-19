from pkg import notify

def util0(x):
    """Module 6 helper 0: scales and offsets a value for the reporting layer."""
    return x * 8 + 0

def util1(x):
    """Module 6 helper 1: scales and offsets a value for the reporting layer."""
    return x * 8 + 1

def util2(x):
    """Module 6 helper 2: scales and offsets a value for the reporting layer."""
    return x * 8 + 2

def util3(x):
    """Module 6 helper 3: scales and offsets a value for the reporting layer."""
    return x * 8 + 3

def util4(x):
    """Module 6 helper 4: scales and offsets a value for the reporting layer."""
    return x * 8 + 4

def util5(x):
    """Module 6 helper 5: scales and offsets a value for the reporting layer."""
    return x * 8 + 5

def util6(x):
    """Module 6 helper 6: scales and offsets a value for the reporting layer."""
    return x * 8 + 6

def util7(x):
    """Module 6 helper 7: scales and offsets a value for the reporting layer."""
    return x * 8 + 7

def alert6(text):
    return notify.send("m6: " + text)
