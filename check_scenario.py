import urllib.request, json
resp = urllib.request.urlopen('http://127.0.0.1:21002/api/scenarios')
data = json.loads(resp.read())
e2e = [s for s in data if s['id'] == 'android-to-kmp-e2e'][0]
nodes = e2e['pipeline']['nodes']
print(f'Total nodes: {len(nodes)}')
for i, n in enumerate(nodes):
    print(f"  {i+1}. {n['name']} (id={n['id']})")
