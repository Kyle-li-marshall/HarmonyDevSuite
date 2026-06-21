"""Test --pure ONLY with the FULL E2E prompt"""
import subprocess, sys, io, time, yaml
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, r"E:\code\HarmonyAgenticE2ELoop\Platform\backend")

from services.agent_runner import AgentRunner
from models.models import PipelineNode, CodingAgentType

target = r"E:\code\kmp-migration\demoPJ\kmpshell2"
android = r"E:\code\kmp-migration\demoPJ\GoodWeather-master"
runner = AgentRunner(CodingAgentType.OPENCODE)

with open(r"E:\code\HarmonyAgenticE2ELoop\Platform\backend\config\scenarios.yaml", "r", encoding="utf-8") as f:
    scenarios_data = yaml.safe_load(f)
scenario_dict = [s for s in scenarios_data["scenarios"] if s["id"] == "android-to-kmp-e2e"][0]
nodes = []
for n in scenario_dict["pipeline"]["nodes"]:
    sub_nodes = []
    if n.get("sub_nodes"):
        for sn in n["sub_nodes"]:
            sub_nodes.append(PipelineNode(
                id=sn["id"], name=sn["name"], skill=sn.get("skill"),
                subagent_type=sn.get("subagent_type"), description=sn.get("description", ""),
            ))
    nodes.append(PipelineNode(
        id=n["id"], name=n["name"], skill=n.get("skill"),
        subagent_type=n.get("subagent_type"), description=n.get("description", ""),
        is_loop=n.get("is_loop", False), max_rounds=n.get("max_rounds", 1),
        sub_nodes=sub_nodes,
    ))

prompt = runner.build_e2e_prompt(nodes=nodes, android_path=android, target_path=target, output_path="")
print(f"Prompt: {len(prompt)} chars")

exe = r"C:\Users\14686\AppData\Roaming\npm\node_modules\opencode-ai\bin\opencode.exe"

print("\n=== WITH --pure (full E2E prompt) ===")
start = time.time()
result = subprocess.run(
    [exe, "run", "--format", "json", "--dir", target,
     "--dangerously-skip-permissions", "--model", "openai-compatible/glm-5.1", "--pure"],
    input=prompt.encode('utf-8'),
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    cwd=target,
    timeout=300,
)
elapsed = int(time.time() - start)
output = result.stdout.decode('utf-8', errors='replace')
has_error = 'UnknownError' in output
line_count = len([l for l in output.splitlines() if l.strip()])
print(f"  Exit: {result.returncode}, time: {elapsed}s, lines: {line_count}, error: {has_error}")
if has_error:
    for l in output.splitlines():
        if 'error' in l.lower():
            print(f"  ERROR: {l[:300]}")
            break
else:
    lines = [l for l in output.splitlines() if l.strip()]
    for i, l in enumerate(lines[:3]):
        print(f"  [{i+1}] {l[:200]}")
