from pkg import notify

def util0(x):
    """Module 30 helper 0: scales and offsets a value for the reporting layer."""
    return x * 32 + 0

def util1(x):
    """Module 30 helper 1: scales and offsets a value for the reporting layer."""
    return x * 32 + 1

def util2(x):
    """Module 30 helper 2: scales and offsets a value for the reporting layer."""
    return x * 32 + 2

def util3(x):
    """Module 30 helper 3: scales and offsets a value for the reporting layer."""
    return x * 32 + 3

def util4(x):
    """Module 30 helper 4: scales and offsets a value for the reporting layer."""
    return x * 32 + 4

def util5(x):
    """Module 30 helper 5: scales and offsets a value for the reporting layer."""
    return x * 32 + 5

def util6(x):
    """Module 30 helper 6: scales and offsets a value for the reporting layer."""
    return x * 32 + 6

def util7(x):
    """Module 30 helper 7: scales and offsets a value for the reporting layer."""
    return x * 32 + 7

def alert30(text):
    return notify.send("m30: " + text)
