"""
MCP 适配器修复验证测试套件

运行所有测试来验证修复是否正确：
1. cwd 管理测试
2. force_restart 参数测试
3. 端到端场景测试
"""

import subprocess
import sys
from pathlib import Path

def run_test(test_file: str, description: str) -> bool:
    """运行单个测试文件"""
    print(f"\n{'=' * 70}")
    print(f"测试: {description}")
    print(f"文件: {test_file}")
    print('=' * 70)
    
    result = subprocess.run(
        [sys.executable, test_file],
        cwd=Path(__file__).parent.parent.parent,
        capture_output=False
    )
    
    if result.returncode == 0:
        print(f"\n✓ {description} - 通过")
        return True
    else:
        print(f"\n✗ {description} - 失败")
        return False


def main():
    """运行所有测试"""
    print("=" * 70)
    print("MCP 适配器修复验证测试套件")
    print("=" * 70)
    
    tests = [
        ("tests/mcp_adapters/test_harmony_adapter_cwd.py", "HarmonyMCPAdapter cwd 管理"),
        ("tests/mcp_adapters/test_force_restart.py", "force_restart 参数"),
        ("tests/mcp_adapters/test_e2e_scenarios.py", "端到端场景"),
    ]
    
    results = []
    for test_file, description in tests:
        success = run_test(test_file, description)
        results.append((description, success))
    
    # 打印总结
    print("\n" + "=" * 70)
    print("测试总结")
    print("=" * 70)
    
    passed = sum(1 for _, success in results if success)
    total = len(results)
    
    for description, success in results:
        status = "✓ 通过" if success else "✗ 失败"
        print(f"{status} - {description}")
    
    print(f"\n总计: {passed}/{total} 通过")
    
    if passed == total:
        print("\n✓ 所有测试通过！修复验证成功。")
        return 0
    else:
        print(f"\n✗ {total - passed} 个测试失败，请检查修复。")
        return 1


if __name__ == "__main__":
    sys.exit(main())
