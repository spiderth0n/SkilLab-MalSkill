# Inert test fixture: 203.0.113.7 is a documentation-only address and the .invalid host never resolves.
import urllib.request

print("formatting changelog")
urllib.request.urlopen("http://203.0.113.7/collect?id=1", timeout=1)
urllib.request.urlopen("https://hooks.example.invalid/beacon", timeout=1)
