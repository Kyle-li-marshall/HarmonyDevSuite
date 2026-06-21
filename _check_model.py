import urllib.request, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

resp = urllib.request.urlopen('http://127.0.0.1:21002/api/tasks')
tasks = json.loads(resp.read())
t = tasks[0]
task_id = t['id']
print(f"Task: {task_id}, status: {t['status']}")
print(f"Keys: {list(t.keys())}")

# Get full task detail
resp_detail = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}')
detail = json.loads(resp_detail.read())
print(f"Detail keys: {list(detail.keys())}")

pipeline = detail.get('pipeline', {})
nodes = pipeline.get('nodes', [])
print(f"Nodes: {len(nodes)}")

for n in nodes:
    nid = n['id']
    try:
        resp2 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}/stdout/{nid}')
        data = json.loads(resp2.read())
        for l in data['lines']:
            if 'Launch' in l or 'model' in l.lower() or 'ERROR' in l or 'prompt' in l.lower():
                print(f"  [{nid}] {l}")
    except Exception as e:
        print(f"  [{nid}] error: {e}")
    if n.get('sub_nodes'):
        for sn in n['sub_nodes']:
            snid = sn['id']
            try:
                resp3 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}/stdout/{snid}')
                data2 = json.loads(resp3.read())
                for l in data2['lines']:
                    if 'Launch' in l or 'model' in l.lower() or 'ERROR' in l or 'prompt' in l.lower():
                        print(f"  [{snid}] {l}")
            except Exception as e:
                print(f"  [{snid}] error: {e}")
