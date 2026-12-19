total = 0.0
for line in open("data.csv").read().splitlines()[1:]:
    name, amount = line.split(",")
    total += float(amount)
open("report.txt", "w").write("%.2f\n" % total)
