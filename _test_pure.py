"""Quick test: does --pure fix the UnknownError?"""
import subprocess, sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

exe = r"C:\Users\14686\AppData\Roaming\npm\node_modules\opencode-ai\bin\opencode.exe"
target = r"E:\code\kmp-migration\demoPJ\kmpshell2"
prompt = "E2E MIGRATION TASK. Reply OK."

for label, extra_flags in [
    ("WITHOUT --pure", []),
    ("WITH --pure", ["--pure"]),
]:
    print(f"\n=== {label} ===")
    start = time.time()
    result = subprocess.run(
        [exe, "run", "--format", "json", "--dir", target,
         "--dangerously-skip-permissions", "--model", "openai-compatible/glm-5.1"] + extra_flags,
        input=prompt.encode('utf-8'),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        cwd=target,
        timeout=60,
    )
    elapsed = int(time.time() - start)
    output = result.stdout.decode('utf-8', errors='replace')
    has_error = 'UnknownError' in output or 'error' in output.lower()[:200]
    print(f"  Exit: {result.returncode}, time: {elapsed}s, error: {has_error}")
    # Show first 3 lines
    for i, line in enumerate(output.splitlines()[:3]):
        print(f"  [{i+1}] {line[:200]}")
    if result.returncode != 0:
        print(f"  >>> FAILED")
        break
