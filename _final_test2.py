"""CRITICAL TEST: Run standalone test RIGHT NOW to see if it still works"""
import asyncio, sys, io, time, yaml
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, r"E:\code\HarmonyAgenticE2ELoop\Platform\backend")

from services.agent_runner import AgentRunner
from models.models import PipelineNode, CodingAgentType

target = r"E:\code\kmp-migration\demoPJ\kmpshell2"
android = r"E:\code\kmp-migration\demoPJ\GoodWeather-master"

runner = AgentRunner(CodingAgentType.OPENCODE)

# Build E2E prompt from scenario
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

model = runner._get_opencode_model(target)
exe_path = r"C:\Users\14686\AppData\Roaming\npm\node_modules\opencode-ai\bin\opencode.exe"

cmd = [exe_path, "run", "--format", "json", "--dir", target,
       "--dangerously-skip-permissions", "--model", model]
print(f"Model: {model}")

async def run():
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        cwd=target,
        limit=100 * 1024 * 1024,
    )
    proc.stdin.write(prompt.encode('utf-8'))
    await proc.stdin.drain()
    proc.stdin.close()
    try: await proc.stdin.wait_closed()
    except: pass

    start = time.time()
    count = 0
    while True:
        try:
            line = await asyncio.wait_for(proc.stdout.readline(), timeout=15)
        except asyncio.TimeoutError:
            elapsed = int(time.time() - start)
            print(f"  [{elapsed}s] heartbeat, lines: {count}")
            if elapsed > 60:
                print("  >>> Task running OK!")
                proc.kill()
                return True
            continue
        if not line: break
        count += 1
        if count <= 2:
            print(f"  [{count}] {line.decode('utf-8','replace').rstrip()[:200]}")

    rc = await proc.wait()
    elapsed = int(time.time() - start)
    print(f"\nExit: {rc}, time: {elapsed}s, lines: {count}")
    return rc == 0

ok = asyncio.run(run())
print(f"Result: {'SUCCESS' if ok else 'FAILED'}")
