import subprocess, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

prompt = "Hello, just test if you work. Reply with 'OK'."
cmd = [
    r"C:\Users\14686\AppData\Roaming\npm\opencode.CMD",
    "run",
    "--format", "json",
    "--dir", r"E:\code\kmp-migration\demoPJ\kmpshell2",
    "--dangerously-skip-permissions",
    "--model", "opencode/big-pickle",
]

print(f"Command: {' '.join(cmd)}")
print(f"Prompt: {prompt}")
print("---")

proc = subprocess.Popen(
    cmd,
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    cwd=r"E:\code\kmp-migration\demoPJ\kmpshell2",
)

proc.stdin.write(prompt.encode('utf-8'))
proc.stdin.flush()
proc.stdin.close()

import time
start = time.time()
while True:
    line = proc.stdout.readline()
    if not line:
        break
    text = line.decode('utf-8', errors='replace').rstrip()
    if text:
        elapsed = int(time.time() - start)
        print(f"[{elapsed}s] {text[:500]}")

proc.wait()
print(f"\nExit code: {proc.returncode}")
print(f"Total time: {int(time.time() - start)}s")
