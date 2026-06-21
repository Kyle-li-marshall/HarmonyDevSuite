"""Diagnose: run opencode via asyncio + cmd /c with different prompts"""
import asyncio, sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

sys.path.insert(0, r"E:\code\HarmonyAgenticE2ELoop\Platform\backend")
from services.agent_runner import AgentRunner
from models.models import PipelineNode

async def run_one(prompt, label):
    print(f"\n{'='*60}")
    print(f"TEST: {label}")
    print(f"Prompt length: {len(prompt)} chars")
    print('='*60)
    
    cmd = [
        "cmd", "/c",
        r"C:\Users\14686\AppData\Roaming\npm\opencode.CMD",
        "run", "--format", "json",
        "--dir", r"E:\code\kmp-migration\demoPJ\kmpshell2",
        "--dangerously-skip-permissions",
        "--model", "opencode/big-pickle",
    ]
    
    start = time.time()
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        cwd=r"E:\code\kmp-migration\demoPJ\kmpshell2",
        limit=100 * 1024 * 1024,
    )
    
    if proc.stdin:
        proc.stdin.write(prompt.encode('utf-8'))
        await proc.stdin.drain()
        proc.stdin.close()
        try:
            await proc.stdin.wait_closed()
        except:
            pass
    
    line_count = 0
    while True:
        try:
            line_bytes = await asyncio.wait_for(proc.stdout.readline(), timeout=120)
        except asyncio.TimeoutError:
            print(f"[TIMEOUT after 120s]")
            break
        if not line_bytes:
            break
        line_count += 1
        raw = line_bytes.decode("utf-8", errors="replace").rstrip()
        if raw:
            print(f"  [{line_count}] {raw[:300]}")
    
    returncode = await proc.wait()
    elapsed = int(time.time() - start)
    print(f"\nExit code: {returncode}, time: {elapsed}s, lines: {line_count}")
    return returncode

async def main():
    # Test 1: Simple prompt
    rc1 = await run_one("Hello, reply OK.", "simple prompt")
    
    if rc1 != 0:
        print("\n>>> Simple prompt also failed — server-side issue")
        return
    
    # Test 2: Platform prompt
    nodes = [
        PipelineNode(
            id="e2e-case-gen", name="E2E用例生成", skill=None,
            is_loop=True, max_rounds=1,
            sub_nodes=[
                PipelineNode(id="e2e-source-analysis", name="源码分析", skill="android-source-analysis"),
                PipelineNode(id="e2e-testcase-design", name="测试用例设计", skill="app-testcase-design"),
            ]
        ),
    ]
    runner = AgentRunner()
    platform_prompt = runner.build_e2e_prompt(
        nodes=nodes,
        android_path=r"E:\code\kmp-migration\demoPJ\GoodWeather-master",
        target_path=r"E:\code\kmp-migration\demoPJ\kmpshell2",
        output_path="",
    )
    rc2 = await run_one(platform_prompt, "platform prompt")

asyncio.run(main())
