import subprocess, sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

sys.path.insert(0, r"E:\code\HarmonyAgenticE2ELoop\Platform\backend")
from services.agent_runner import AgentRunner
from models.models import PipelineNode

# Recreate the exact nodes from the failed task
nodes = [
    PipelineNode(
        id="e2e-case-gen", name="E2E用例生成", skill=None,
        description="基于源码分析生成功能集成E2E测试用例",
        is_loop=True, max_rounds=1,
        sub_nodes=[
            PipelineNode(id="e2e-source-analysis", name="源码分析", skill="android-source-analysis",
                        description="使用 android-source-analysis 方法论从 Android 源码推导功能树骨架"),
            PipelineNode(id="e2e-testcase-design", name="测试用例设计", skill="app-testcase-design",
                        description="使用 app-testcase-design 从功能清单生成测试意图（JSON格式）"),
        ]
    ),
    PipelineNode(id="e2e-case-run", name="E2E用例执行", skill=None, subagent_type="AutoTestAgent",
                description="在目标设备上执行功能E2E集成测试"),
    PipelineNode(id="e2e-report", name="E2E测试报告", skill=None,
                description="汇总E2E测试结果，生成功能集成测试报告"),
]

runner = AgentRunner(coding_agent_type="opencode")
prompt = runner.build_e2e_prompt(
    nodes=nodes,
    android_path=r"E:\code\kmp-migration\demoPJ\GoodWeather-master",
    target_path=r"E:\code\kmp-migration\demoPJ\kmpshell2",
    output_path="",
)

print(f"Prompt length: {len(prompt)} chars, {len(prompt.splitlines())} lines")
print("=" * 60)
print(prompt)
print("=" * 60)
print("\nNow testing with opencode...")

cmd = [
    r"C:\Users\14686\AppData\Roaming\npm\opencode.CMD",
    "run",
    "--format", "json",
    "--dir", r"E:\code\kmp-migration\demoPJ\kmpshell2",
    "--dangerously-skip-permissions",
    "--model", "opencode/big-pickle",
]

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
