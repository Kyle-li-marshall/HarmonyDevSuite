import urllib.request, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

task_id = 'task-74ba3ed0'
resp = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}')
data = json.loads(resp.read())

print(f"Status: {data['status']}")
print(f"Custom prompt: {bool(data.get('custom_prompt'))}")

# Get stdout for ALL nodes
for n in data['pipeline']['nodes']:
    nid = n['id']
    resp2 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}/stdout/{nid}')
    stdout_data = json.loads(resp2.read())
    lines = stdout_data['lines']
    print(f"\n--- {n['name']} ({nid}) [{n['status']}] --- {stdout_data['count']} lines ---")
    for l in lines:
        print(f"  {l}")
    if n.get('sub_nodes'):
        for sn in n['sub_nodes']:
            snid = sn['id']
            resp3 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}/stdout/{snid}')
            sn_stdout = json.loads(resp3.read())
            print(f"\n  sub: {sn['name']} ({snid}) [{sn['status']}] --- {sn_stdout['count']} lines ---")
            for l in sn_stdout['lines']:
                print(f"    {l}")
