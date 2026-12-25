"""Puts the log into annotations, which can be read without downloading the log."""
import sys

text = open(sys.argv[1], errors="replace").read()
size = 3500
chunks = [text[i : i + size] for i in range(0, len(text), size)][:9]
for number, chunk in enumerate(chunks):
    body = chunk.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::notice title={sys.argv[2]}-{number}::{body}")
print(text)
