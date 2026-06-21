import urllib.request, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

task_id = 'task-59b500b4'
resp = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}')
data = json.loads(resp.read())

print(f"Status: {data['status']}")
print(f"Scenario: {data['scenario_name']}")
print(f"Agent: {data['coding_agent_type']}")
print(f"Android: {data['android_project_path']}")
print(f"Target: {data['target_project_path']}")
print(f"Custom prompt: {bool(data.get('custom_prompt'))}")
print(f"Selected nodes: {data.get('selected_nodes')}")
print(f"Created: {data['created_at']}")
print(f"Started: {data.get('started_at')}")
print(f"Ended: {data.get('ended_at')}")

for i, n in enumerate(data['pipeline']['nodes']):
    print(f"\n  {i+1}. [{n['status']}] {n['name']} (id={n['id']})")
    print(f"     skill={n['skill']}, is_loop={n['is_loop']}")
    if n.get('error_message'):
        print(f"     ERROR: {n['error_message']}")
    if n.get('duration_seconds'):
        print(f"     duration={n['duration_seconds']}s")
    if n.get('sub_nodes'):
        for j, sn in enumerate(n['sub_nodes']):
            print(f"     sub[{j}]: [{sn['status']}] {sn['name']} (skill={sn['skill']})")
            if sn.get('error_message'):
                print(f"              ERROR: {sn['error_message']}")

print("\n\n=== STDOUT PER NODE ===")
for n in data['pipeline']['nodes']:
    nid = n['id']
    resp2 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}/stdout/{nid}')
    stdout_data = json.loads(resp2.read())
    lines = stdout_data['lines']
    print(f"\n--- {n['name']} ({nid}) [{n['status']}] --- {stdout_data['count']} lines ---")
    if lines:
        for l in lines:
            print(f"  {l}")
    if n.get('sub_nodes'):
        for sn in n['sub_nodes']:
            snid = sn['id']
            resp3 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}/stdout/{snid}')
            sn_stdout = json.loads(resp3.read())
            print(f"\n  sub: {sn['name']} ({snid}) [{sn['status']}] --- {sn_stdout['count']} lines ---")
            if sn_stdout['lines']:
                for l in sn_stdout['lines']:
                    print(f"    {l}")
