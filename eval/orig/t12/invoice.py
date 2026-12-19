def total_cents(lines, tax_rate):
    """lines: list of (price_cents, qty)."""
    total = 0
    for price, qty in lines:
        line = price * qty
        total += round(line * (1 + tax_rate))
    return total
