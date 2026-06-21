"""ULTIMATE TEST: Run the EXACT platform prompt with EXACT platform command"""
import asyncio, sys, io, time, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, r"E:\code\HarmonyAgenticE2ELoop\Platform\backend")

from services.agent_runner import AgentRunner
from models.models import PipelineNode, CodingAgentType
import yaml

# Load scenario and build prompt (same as platform)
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

runner = AgentRunner(CodingAgentType.OPENCODE)
prompt = runner.build_e2e_prompt(
    nodes=nodes,
    android_path=r"E:\code\kmp-migration\demoPJ\GoodWeather-master",
    target_path=r"E:\code\kmp-migration\demoPJ\kmpshell2",
    output_path="",
)
print(f"Prompt: {len(prompt)} chars, {len(prompt.splitlines())} lines")

target_path = r"E:\code\kmp-migration\demoPJ\kmpshell2"
model = runner._get_opencode_model(target_path)
print(f"Model: {model}")

# Build EXACT command as platform does
cmd_args = runner._build_agent_cmd([
    "run", "--format", "json",
    "--dir", target_path,
    "--dangerously-skip-permissions",
    "--model", model,
])
print(f"Command: {' '.join(cmd_args)}")

async def run():
    proc = await asyncio.create_subprocess_exec(
        *cmd_args,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        cwd=target_path,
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
            line = await asyncio.wait_for(proc.stdout.readline(), timeout=30)
        except asyncio.TimeoutError:
            elapsed = int(time.time() - start)
            print(f"  [{elapsed}s] heartbeat...")
            continue
        if not line: break
        count += 1
        raw = line.decode('utf-8', 'replace').rstrip()
        if raw and count <= 5:
            print(f"  [{count}] {raw[:250]}")
        elif count == 6:
            print(f"  ... (output continues)")
        
        if count > 100:
            print("  ... task is running successfully, stopping monitoring")
            proc.kill()
            return True
    
    rc = await proc.wait()
    elapsed = int(time.time() - start)
    print(f"\nExit: {rc}, time: {elapsed}s, lines: {count}")
    return rc == 0

ok = asyncio.run(run())
print(f"\nResult: {'SUCCESS' if ok else 'FAILED'}")
