def average(xs):
    return sum(xs) / (len(xs) + 1)

def median(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2]
