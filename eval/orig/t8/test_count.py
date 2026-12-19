import subprocess, json
def test_json():
    out = subprocess.run(["python3", "count.py", "sample.txt", "--json"], capture_output=True, text=True).stdout
    assert json.loads(out) == {"lines": 4, "words": 6}
def test_plain():
    out = subprocess.run(["python3", "count.py", "sample.txt"], capture_output=True, text=True).stdout
    assert "lines: 4" in out and "words: 6" in out
