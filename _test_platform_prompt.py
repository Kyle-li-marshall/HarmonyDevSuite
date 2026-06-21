"""Directly capture the EXACT prompt from task stdout and test it"""
import urllib.request, json, asyncio, sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# Get the custom_prompt from the failed task
# But actually task-74ba3ed0 had custom_prompt=False, so platform builds it
# Let me instead just call the preview-prompt API

req_data = {
    "scenario_id": "android-to-kmp-e2e",
    "android_project_path": r"E:\code\kmp-migration\demoPJ\GoodWeather-master",
    "target_project_path": r"E:\code\kmp-migration\demoPJ\kmpshell2",
    "nodes": None,  # Will use scenario defaults
}

# First, just run a simple test
async def test_simple():
    cmd = [
        "cmd", "/c",
        r"C:\Users\14686\AppData\Roaming\npm\opencode.CMD",
        "run", "--format", "json",
        "--dir", r"E:\code\kmp-migration\demoPJ\kmpshell2",
        "--dangerously-skip-permissions",
        "--model", "opencode/big-pickle",
    ]
    
    prompt = "Reply with just OK."
    print(f"Test 1: simple prompt")
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        cwd=r"E:\code\kmp-migration\demoPJ\kmpshell2",
        limit=100*1024*1024,
    )
    proc.stdin.write(prompt.encode())
    await proc.stdin.drain()
    proc.stdin.close()
    try: await proc.stdin.wait_closed()
    except: pass
    
    while True:
        try:
            line = await asyncio.wait_for(proc.stdout.readline(), timeout=60)
        except asyncio.TimeoutError:
            print("  [timeout]")
            break
        if not line: break
        print(f"  {line.decode('utf-8','replace').rstrip()[:200]}")
    
    rc = await proc.wait()
    print(f"Exit: {rc}")
    return rc == 0

ok = asyncio.run(test_simple())
if not ok:
    print("\n>>> Even simple prompt fails now — opencode server is down")
else:
    print("\n>>> Simple prompt works — issue is with complex prompt")
