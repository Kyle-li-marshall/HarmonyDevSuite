#!/usr/bin/env python3
"""
ArkTS 包聚类分析关键函数的单元测试。

防止回归 BUGFIX 标记的 bug：
- E009: _extract_package_name 必须取 package 字段（group 2），不是 module 字段（group 1）
- E010: entry 不是系统包，只有 @ohos/* 是系统包

运行: python3 -m pytest tests/test_arkts_packages.py -v
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

from analyze_arkts_packages import ArkTSPackageAnalyzer


class DummyAnalyzer(ArkTSPackageAnalyzer):
    """Minimal stub to test _extract_package_name without a database."""
    def __init__(self):
        pass  # skip DB connection


analyzer = DummyAnalyzer()


def test_extract_package_business_package():
    """E009: 业务包必须返回 package 字段，不能返回 entry"""
    sym = "manageExecuteTask:[url:entry|@jd-oh/base-network|1.3.109|src/main/ets/concurrent/TaskManager/TaskManager.ts:396:1]"
    assert analyzer._extract_package_name(sym) == "@jd-oh/base-network"


def test_extract_package_ohos_system():
    """@ohos/* 系统包必须返回 package 字段"""
    sym = "filter:[url:entry|@ohos/axios|0.1.0|src/main/ets/components/lib/helpers/toFormData.js:23:1]"
    assert analyzer._extract_package_name(sym) == "@ohos/axios"


def test_extract_package_entry_module():
    """module=entry 时，必须返回 package 字段，不能返回 entry"""
    sym = "func_main_0:[url:entry|@jd-oh/jdg|2.0.0|BuildProfile.ts:7:1]"
    result = analyzer._extract_package_name(sym)
    assert result == "@jd-oh/jdg", f"Expected @jd-oh/jdg, got {result}"
    assert result != "entry", "BUG E009 regression: returned 'entry' instead of package name"


def test_extract_package_no_url():
    """没有 [url:] 格式的符号应返回 None"""
    assert analyzer._extract_package_name("libark_jsruntime.so+0x12345") is None
    assert analyzer._extract_package_name(None) is None
    assert analyzer._extract_package_name("") is None


def test_extract_package_file_path_format():
    """文件路径格式 [url:/usr1/hmos_for_system/...] 应返回 None（无法解析包名）"""
    sym = "runIdleTasks:[url:/usr1/hmos_for_system/src/increment/sourcecode/out/generic/obj/foo.js:10:5]"
    assert analyzer._extract_package_name(sym) is None


def test_extract_package_various_business_packages():
    """各种业务包格式都应正确解析"""
    cases = [
        ("init:[url:entry|@jr-risk/biometric|1.0.0|src/main/ets/function/BiometricTaskpool.js:14:1]", "@jr-risk/biometric"),
        ("func_main_0:[url:entry|@jd-oh/jd-compress|1.0.0|src/main/ets/utils/JDCompressUtils.ts:10:1]", "@jd-oh/jd-compress"),
        ("func_main_0:[url:entry|@jd-oh/mobile_config|1.0.0|src/main/ets/utils/LogUtil.ts:5:1]", "@jd-oh/mobile_config"),
        ("func_main_0:[url:entry|@jd-oh/security-tool|1.0.0|BuildProfile.js:7:1]", "@jd-oh/security-tool"),
    ]
    for sym, expected in cases:
        result = analyzer._extract_package_name(sym)
        assert result == expected, f"For {sym[:60]}...: expected {expected}, got {result}"


if __name__ == '__main__':
    test_extract_package_business_package()
    test_extract_package_ohos_system()
    test_extract_package_entry_module()
    test_extract_package_no_url()
    test_extract_package_file_path_format()
    test_extract_package_various_business_packages()
    print("All tests passed!")
