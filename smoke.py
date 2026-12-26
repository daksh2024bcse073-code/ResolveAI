"""Check the running app without creating users or touching customer data."""
import sys
import json
from urllib.request import urlopen
from urllib.error import HTTPError

url = (sys.argv[1] if len(sys.argv)>1 else "http://127.0.0.1:8070").rstrip("/")
with urlopen(url+"/healthz", timeout=8) as response:
    assert json.load(response)=={"status":"ok"}
with urlopen(url+"/", timeout=8) as response:
    assert b'id="root"' in response.read()
try:
    urlopen(url+"/api/workspace",timeout=8)
except HTTPError as error:
    assert error.code==401
else:
    raise AssertionError("Anonymous workspace request succeeded")
print("Health, frontend and anonymous access checks passed")
