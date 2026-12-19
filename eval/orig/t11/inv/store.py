from inv.pricing import line_total

class Store:
    def __init__(self):
        self.lines = []

    def add(self, item, qty):
        self.lines.append((item, qty))

    def total(self):
        return sum(line_total(i, q) for i, q in self.lines)
