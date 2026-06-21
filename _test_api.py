"""Direct test: call dashscope API right now"""
import urllib.request, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

url = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer sk-ccd45466f1d7458fb459f0ad5a2e1283",
}
data = json.dumps({
    "model": "glm-5.1",
    "messages": [{"role": "user", "content": "Say OK"}],
    "max_tokens": 10,
}).encode("utf-8")

try:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    resp = urllib.request.urlopen(req, timeout=30)
    result = json.loads(resp.read())
    print(f"SUCCESS: {json.dumps(result, ensure_ascii=False, indent=2)[:500]}")
except urllib.error.HTTPError as e:
    body = e.read().decode("utf-8", errors="replace")
    print(f"HTTP Error {e.code}: {body[:500]}")
except Exception as e:
    print(f"Error: {e}")
