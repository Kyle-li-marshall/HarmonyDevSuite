import urllib.request, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

task_id = 'task-5786b5d5'
resp = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}')
data = json.loads(resp.read())

for n in data['pipeline']['nodes']:
    nid = n['id']
    resp2 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}/stdout/{nid}')
    stdout_data = json.loads(resp2.read())
    lines = stdout_data['lines']
    if lines:
        print(f"\n=== {nid} ({n['name']}) [{n['status']}] ===")
        for l in lines[:10]:
            print(f"  {l}")
    if n.get('sub_nodes'):
        for sn in n['sub_nodes']:
            snid = sn['id']
            resp3 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}/stdout/{snid}')
            sn_data = json.loads(resp3.read())
            if sn_data['lines']:
                print(f"\n=== sub: {snid} ({sn['name']}) [{sn['status']}] ===")
                for l in sn_data['lines'][:15]:
                    print(f"  {l}")
