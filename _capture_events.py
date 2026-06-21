"""Capture RAW JSON output from opencode to see all event types"""
import asyncio, sys, io, time, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

exe = r"C:\Users\14686\AppData\Roaming\npm\node_modules\opencode-ai\bin\opencode.exe"
target = r"E:\code\kmp-migration\demoPJ\kmpshell2"

# Simple prompt that triggers subagent dispatch
prompt = """Analyze the Android project. Start the android-project-analyst-team skill.
Dispatch foundation analysts. Reply with what you find."""

async def run():
    cmd = [exe, "run", "--format", "json", "--dir", target,
           "--dangerously-skip-permissions", "--model", "openai-compatible/glm-5.1", "--pure"]
    
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT, cwd=target, limit=100*1024*1024,
    )
    proc.stdin.write(prompt.encode('utf-8'))
    await proc.stdin.drain()
    proc.stdin.close()
    try: await proc.stdin.wait_closed()
    except: pass
    
    start = time.time()
    event_types = {}
    count = 0
    while True:
        try:
            line = await asyncio.wait_for(proc.stdout.readline(), timeout=20)
        except asyncio.TimeoutError:
            elapsed = int(time.time() - start)
            print(f"[{elapsed}s] heartbeat (total lines: {count})")
            print(f"  Event types so far: {dict(event_types)}")
            if elapsed > 90:
                print("  Stopping — captured enough data")
                proc.kill()
                break
            continue
        if not line: break
        count += 1
        raw = line.decode('utf-8', 'replace').rstrip()
        if not raw: continue
        
        try:
            event = json.loads(raw)
            et = event.get("type", "unknown")
            event_types[et] = event_types.get(et, 0) + 1
            
            # Log first occurrence of each type, and any text content
            if event_types[et] == 1:
                print(f"\n[FIRST {et}] {raw[:400]}")
            elif et in ("text", "error", "result"):
                part = event.get("part", {})
                text = part.get("text", "") or part.get("content", "")
                if text:
                    print(f"[{et}] {text[:200]}")
        except:
            print(f"[NON-JSON] {raw[:200]}")
    
    rc = await proc.wait()
    print(f"\nExit: {rc}, lines: {count}")
    print(f"All event types: {json.dumps(event_types, indent=2)}")

asyncio.run(run())
