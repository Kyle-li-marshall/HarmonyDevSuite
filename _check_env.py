"""Dump env vars from the uvicorn process to compare with standalone"""
import os, json, urllib.request, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# This is the env from the CURRENT process (standalone script)
print("=== STANDALONE ENV ===")
env = {k: v for k, v in os.environ.items() if any(x in k.upper() for x in ['OPEN', 'NODE', 'PATH', 'PYTHON', 'HOME', 'TEMP'])}
print(json.dumps(env, indent=2, ensure_ascii=False)[:2000])

# Check the env from the backend by calling an endpoint
try:
    resp = urllib.request.urlopen('http://127.0.0.1:21002/api/debug/env')
    data = json.loads(resp.read())
    print("\n=== BACKEND ENV ===")
    print(json.dumps(data, indent=2, ensure_ascii=False)[:2000])
except Exception as e:
    print(f"\nBackend env endpoint not available: {e}")
