import urllib.request, json, sys
resp = urllib.request.urlopen('http://127.0.0.1:21002/api/tasks/task-77205ee1')
data = json.loads(resp.read())
# Print key fields
print(f"Status: {data['status']}")
print(f"Scenario: {data['scenario_name']}")
print(f"Agent: {data['coding_agent_type']}")
print(f"Created: {data['created_at']}")
print(f"Started: {data.get('started_at')}")
print(f"Ended: {data.get('ended_at')}")
print(f"Nodes count: {len(data['pipeline']['nodes'])}")
for i, n in enumerate(data['pipeline']['nodes']):
    print(f"  {i+1}. [{n['status']}] {n['name']} (id={n['id']}, skill={n['skill']})")
    if n.get('error_message'):
        print(f"     ERROR: {n['error_message']}")
    if n.get('stdout_lines'):
        last_lines = n['stdout_lines'][-5:] if len(n['stdout_lines']) > 5 else n['stdout_lines']
        print(f"     Last stdout ({len(n['stdout_lines'])} total):")
        for l in last_lines:
            print(f"       {l}")
