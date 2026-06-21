"""Helper script to run opencode in a completely isolated process.
Usage: python _opencode_helper.py <output_file> <target_path> <model>
Reads prompt from stdin, writes opencode output to <output_file>.
"""
import subprocess, sys, os

if len(sys.argv) < 4:
    print("Usage: python _opencode_helper.py <output_file> <target_path> <model>")
    sys.exit(1)

output_file = sys.argv[1]
target_path = sys.argv[2]
model = sys.argv[3]

# Read prompt from stdin
prompt = sys.stdin.buffer.read()

exe = r"C:\Users\14686\AppData\Roaming\npm\node_modules\opencode-ai\bin\opencode.exe"

result = subprocess.run(
    [exe, "run", "--format", "json", "--dir", target_path,
     "--dangerously-skip-permissions", "--model", model],
    input=prompt,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    cwd=target_path,
    timeout=600,
)

# Write output to file
with open(output_file, "wb") as f:
    f.write(result.stdout)

# Also print exit code to stderr
print(f"EXIT_CODE:{result.returncode}", file=sys.stderr)
sys.exit(result.returncode)
