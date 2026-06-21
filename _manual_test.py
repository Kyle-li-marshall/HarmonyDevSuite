import subprocess, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# Test with the exact prompt from the failed task
prompt = """You are helping migrate an Android project to KMP (Kotlin Multiplatform).

## Task
Migrate the Android project at `E:\code\kmp-migration\demoPJ\GoodWeather-master` to KMP at `E:\code\kmp-migration\demoPJ\kmpshell2`.

## Instructions
1. Analyze the Android source code structure
2. Create KMP module structure with commonMain, androidMain, iosMain
3. Identify platform-specific code that needs to be separated
4. Generate migration plan and execute it

Please start by analyzing the source project."""

cmd = [
    r"C:\Users\14686\AppData\Roaming\npm\opencode.CMD",
    "run",
    "--format", "json",
    "--dir", r"E:\code\kmp-migration\demoPJ\kmpshell2",
    "--dangerously-skip-permissions",
    "--model", "opencode/big-pickle"
]

print(f"Command: {' '.join(cmd)}")
print(f"Prompt length: {len(prompt)} chars")
print("\n--- Starting opencode ---\n")

proc = subprocess.Popen(
    cmd,
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
    encoding='utf-8',
    errors='replace'
)

proc.stdin.write(prompt)
proc.stdin.close()

for line in proc.stdout:
    print(line, end='')

proc.wait()
print(f"\n--- Exit code: {proc.returncode} ---")
