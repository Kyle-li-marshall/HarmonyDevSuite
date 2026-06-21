"""Test: read model from config and test with full command"""
import asyncio, sys, io, json, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
from pathlib import Path

# Read model from config
config_path = Path.home() / ".config" / "opencode" / "opencode.json"
config = json.loads(config_path.read_text(encoding="utf-8"))
model = config.get("model", "opencode/big-pickle")
print(f"Config model: {model}")

async def test():
    # Use the EXACT model from config
    cmd = [
        "cmd", "/c",
        r"C:\Users\14686\AppData\Roaming\npm\opencode.CMD",
        "run", "--format", "json",
        "--dir", r"E:\code\kmp-migration\demoPJ\kmpshell2",
        "--dangerously-skip-permissions",
        "--model", model,  # Use config model
    ]
    print(f"Command: ... --model {model}")
    
    prompt = """============================================================
E2E MIGRATION TASK — FULL-LINK EXECUTION
============================================================

Android source project: E:\\code\\kmp-migration\\demoPJ\\GoodWeather-master
Target project: E:\\code\\kmp-migration\\demoPJ\\kmpshell2

EXECUTION PIPELINE:
  Step 1: [android-project-analyst-team] Analyze
  Step 2: [android-to-kmp-migrator-team] Migrate

SKILL ACTIVATION PROTOCOL:
  Before using EACH skill, output: [SKILL:name]

Start now."""
    
    print(f"Prompt: {len(prompt)} chars")
    
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        cwd=r"E:\code\kmp-migration\demoPJ\kmpshell2",
        limit=100*1024*1024,
    )
    proc.stdin.write(prompt.encode('utf-8'))
    await proc.stdin.drain()
    proc.stdin.close()
    try: await proc.stdin.wait_closed()
    except: pass
    
    start = time.time()
    while True:
        try:
            line = await asyncio.wait_for(proc.stdout.readline(), timeout=30)
        except asyncio.TimeoutError:
            elapsed = int(time.time() - start)
            print(f"  [{elapsed}s] heartbeat...")
            continue
        if not line: break
        raw = line.decode('utf-8','replace').rstrip()
        if raw:
            print(f"  {raw[:300]}")
    
    rc = await proc.wait()
    elapsed = int(time.time() - start)
    print(f"\nExit: {rc}, time: {elapsed}s")

asyncio.run(test())
