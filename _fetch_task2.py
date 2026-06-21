import urllib.request, json
resp = urllib.request.urlopen('http://127.0.0.1:21002/api/tasks/task-77205ee1')
data = json.loads(resp.read())
print(f"Android path: {data['android_project_path']}")
print(f"Target path: {data['target_project_path']}")
print(f"Output path: {data.get('assets_output_path')}")
print(f"Custom prompt: {bool(data.get('custom_prompt'))}")
print(f"Selected nodes: {len(data['pipeline']['nodes'])}")

# Get stdout for each node
for node in data['pipeline']['nodes']:
    nid = node['id']
    resp2 = urllib.request.urlopen(f'http://127.0.0.1:21002/api/tasks/task-77205ee1/stdout/{nid}')
    stdout_data = json.loads(resp2.read())
    lines = stdout_data['lines']
    print(f"\n=== {node['name']} ({nid}) === [{node['status']}] === {stdout_data['count']} lines ===")
    if lines:
        # Print first 10 and last 10 lines
        shown = lines[:15] if len(lines) <= 30 else lines[:15] + ['...'] + lines[-15:]
        for l in shown:
            print(f"  {l}")
    if node.get('error_message'):
        print(f"  ERROR: {node['error_message']}")
