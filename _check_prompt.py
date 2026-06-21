import sys
sys.path.insert(0, r"E:\code\HarmonyAgenticE2ELoop\Platform\backend")

from services.agent_runner import AgentRunner

# Create a simple scenario to test prompt generation
runner = AgentRunner()

# Minimal nodes for testing
class MockNode:
    def __init__(self, name, skill=None, description=""):
        self.name = name
        self.skill = skill
        self.description = description
        self.sub_nodes = []
        self.is_loop = False

nodes = [
    MockNode("源码分析", "android-source-analysis", "分析Android源码"),
    MockNode("测试用例设计", "app-testcase-design", "设计测试用例"),
]

android_path = r"E:\code\kmp-migration\demoPJ\GoodWeather-master"
target_path = r"E:\code\kmp-migration\demoPJ\kmpshell2"
output_path = ""

prompt = runner.build_e2e_prompt(nodes, android_path, target_path, output_path)

print("=" * 80)
print("Generated Prompt:")
print("=" * 80)
print(prompt)
print("=" * 80)
print(f"\nPrompt length: {len(prompt)} chars")
