"""Create AND start a task, then monitor"""
import urllib.request, json, time, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# Create task
task_data = {
    "scenario_id": "android-to-kmp-e2e",
    "android_project_path": r"E:\code\kmp-migration\demoPJ\GoodWeather-master",
    "target_project_path": r"E:\code\kmp-migration\demoPJ\kmpshell2",
    "coding_agent_type": "opencode",
}

req = urllib.request.Request(
    'http://127.0.0.1:21002/api/tasks',
    data=json.dumps(task_data).encode('utf-8'),
    headers={'Content-Type': 'application/json'},
    method='POST'
)

resp = urllib.request.urlopen(req)
task = json.loads(resp.read())
task_id = task['id']
print(f"Created task: {task_id}")
print(f"Initial status: {task['status']}")

# Start the task
print("\nStarting task...")
req2 = urllib.request.Request(
    f'http://127.0.0.1:21002/api/tasks/{task_id}/start',
    data=b'',
    method='POST'
)
resp2 = urllib.request.urlopen(req2)
print(f"Start response: {resp2.status}")

# Monitor
for i in range(120):
    time.sleep(3)
    try:
        resp3 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}')
        data = json.loads(resp3.read())
    except Exception as e:
        print(f"[{(i+1)*3}s] Error fetching: {e}")
        continue
    
    elapsed = (i+1)*3
    status = data['status']
    
    # Compact status
    node_info = []
    for n in data['pipeline']['nodes']:
        if n.get('sub_nodes'):
            for sn in n['sub_nodes']:
                node_info.append(f"{sn['name']}:{sn['status'][0]}")
        else:
            node_info.append(f"{n['name']}:{n['status'][0]}")
    
    print(f"[{elapsed}s] {status} | {' '.join(node_info)}")
    
    if status in ('completed', 'failed'):
        # Show last stdout from first sub_node
        for n in data['pipeline']['nodes']:
            if n.get('sub_nodes'):
                snid = n['sub_nodes'][0]['id']
                try:
                    resp4 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/{task_id}/stdout/{snid}')
                    stdout_data = json.loads(resp4.read())
                    print(f"\n--- Last 15 stdout lines ({snid}) ---")
                    for l in stdout_data['lines'][-15:]:
                        print(f"  {l}")
                except:
                    pass
                break
        break
