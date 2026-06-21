import urllib.request, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# Get latest task
resp = urllib.request.urlopen('http://127.0.0.1:21002/api/tasks')
tasks = json.loads(resp.read())
task_id = tasks[0]['id']
print(f"Task: {task_id}")

resp = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}')
data = json.loads(resp.read())

print(f"Status: {data['status']}")
print(f"Created: {data['created_at']}")
print(f"Started: {data.get('started_at')}")
print(f"Ended: {data.get('ended_at')}")

# Get stdout for first node (where opencode runs)
for n in data['pipeline']['nodes']:
    nid = n['id']
    resp2 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}/stdout/{nid}')
    stdout_data = json.loads(resp2.read())
    lines = stdout_data['lines']
    print(f"\n--- {n['name']} ({nid}) [{n['status']}] --- {stdout_data['count']} lines ---")
    # Print ALL lines to see retry attempts
    for i, l in enumerate(lines):
        print(f"  [{i}] {l}")
    if n.get('sub_nodes'):
        for sn in n['sub_nodes']:
            snid = sn['id']
            resp3 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}/stdout/{snid}')
            sn_stdout = json.loads(resp3.read())
            print(f"\n  sub: {sn['name']} ({snid}) [{sn['status']}] --- {sn_stdout['count']} lines ---")
            for i, l in enumerate(sn_stdout['lines']):
                print(f"    [{i}] {l}")
