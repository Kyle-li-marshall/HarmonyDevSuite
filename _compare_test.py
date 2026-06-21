"""Compare test: run opencode with the exact same way as platform does (asyncio)"""
import asyncio, sys, io, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

async def test_async():
    prompt = "Hello, reply OK."
    cmd = [
        r"C:\Users\14686\AppData\Roaming\npm\opencode.CMD",
        "run",
        "--format", "json",
        "--dir", r"E:\code\kmp-migration\demoPJ\kmpshell2",
        "--dangerously-skip-permissions",
        "--model", "opencode/big-pickle",
    ]
    
    print("=== ASYNCIO TEST (same as platform) ===")
    print(f"Command: {' '.join(cmd)}")
    
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        cwd=r"E:\code\kmp-migration\demoPJ\kmpshell2",
        limit=100 * 1024 * 1024,
    )
    
    print(f"PID: {proc.pid}")
    
    if proc.stdin:
        proc.stdin.write(prompt.encode('utf-8'))
        await proc.stdin.drain()
        proc.stdin.close()
    
    line_count = 0
    while True:
        try:
            line_bytes = await asyncio.wait_for(proc.stdout.readline(), timeout=30)
        except asyncio.TimeoutError:
            print("[TIMEOUT after 30s]")
            break
        
        if not line_bytes:
            break
        
        line_count += 1
        raw = line_bytes.decode("utf-8", errors="replace").rstrip()
        if raw:
            print(f"  [{line_count}] {raw[:300]}")
    
    returncode = await proc.wait()
    print(f"\nExit code: {returncode}")
    print(f"Lines received: {line_count}")

asyncio.run(test_async())
