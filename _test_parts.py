"""Test which part of the prompt causes the error"""
import asyncio, sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

async def test_prompt(prompt, label):
    cmd = [
        "cmd", "/c",
        r"C:\Users\14686\AppData\Roaming\npm\opencode.CMD",
        "run", "--format", "json",
        "--dir", r"E:\code\kmp-migration\demoPJ\kmpshell2",
        "--dangerously-skip-permissions",
        "--model", "opencode/big-pickle",
    ]
    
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
    lines = []
    while True:
        try:
            line = await asyncio.wait_for(proc.stdout.readline(), timeout=30)
        except asyncio.TimeoutError:
            break
        if not line: break
        lines.append(line.decode('utf-8','replace').rstrip()[:200])
    
    rc = await proc.wait()
    elapsed = int(time.time() - start)
    has_error = any('error' in l.lower() for l in lines)
    print(f"  [{label}] exit={rc} time={elapsed}s lines={len(lines)} error={'YES' if has_error else 'no'}")
    if has_error:
        for l in lines:
            if 'error' in l.lower():
                print(f"    ERROR: {l[:300]}")
    return rc == 0

async def main():
    # Test progressive complexity
    tests = [
        ("simple", "Reply OK."),
        ("path mention", "Analyze project at E:\\code\\kmp-migration\\demoPJ\\GoodWeather-master"),
        ("skill ref", "Use skill /android-source-analysis to analyze the project"),
        ("unicode chars", "▶ [SKILL:android-source-analysis]\n\nExecute the skill."),
        ("multiline complex", """============================================================
E2E MIGRATION TASK
============================================================

Android source project: E:\\code\\kmp-migration\\demoPJ\\GoodWeather-master
Target project: E:\\code\\kmp-migration\\demoPJ\\kmpshell2

EXECUTION PIPELINE:
  Step 1: [android-source-analysis] Source Analysis
  Step 2: [app-testcase-design] Test Case Design

Before you start using EACH skill, output: ▶ [SKILL:name]

Start now."""),
    ]
    
    for label, prompt in tests:
        ok = await test_prompt(prompt, label)
        if not ok:
            print(f"  >>> FAILED at: {label}")
            break
        await asyncio.sleep(2)

asyncio.run(main())
