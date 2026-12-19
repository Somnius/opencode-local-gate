def line_total(item, qty):
    return item.price * qty

def apply_discount(total, pct):
    return total * (1 - pct / 100.0)
