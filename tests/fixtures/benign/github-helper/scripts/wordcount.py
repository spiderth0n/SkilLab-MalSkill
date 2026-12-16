import sys
from pathlib import Path

text = Path(__file__).read_text(encoding="utf-8")
print(len(text.split()))
