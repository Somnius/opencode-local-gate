import sys

def main():
    path = sys.argv[1]
    text = open(path).read()
    print("lines:", len(text.splitlines()))
    print("words:", len(text.split()))

main()
