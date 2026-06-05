"""
Web UI 后端集成测试

验证目标：
1. FastAPI 应用能正常启动
2. 中间件配置正确（__init__ 不是 async）
3. API 端点能正常响应
"""

import sys
from pathlib import Path

# 添加 backend 目录到路径
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "dashboard" / "backend"
sys.path.insert(0, str(BACKEND_DIR))


def test_middleware_init_is_not_async():
    """测试中间件 __init__ 不是 async 函数"""
    from middleware import RequestLoggingMiddleware
    import inspect
    
    # __init__ 不能是 coroutine function
    assert not inspect.iscoroutinefunction(RequestLoggingMiddleware.__init__), \
        "RequestLoggingMiddleware.__init__ must not be async"
    
    print("✓ 中间件 __init__ 验证通过（不是 async）")


def test_fastapi_app_can_be_imported():
    """测试 FastAPI 应用能正常导入"""
    try:
        from main import app
        assert app is not None, "FastAPI app should not be None"
        print("✓ FastAPI 应用导入成功")
    except Exception as e:
        raise AssertionError(f"Failed to import FastAPI app: {e}")


def test_middleware_stack_can_be_built():
    """测试中间件栈能正常构建"""
    from main import app
    from fastapi.testclient import TestClient
    
    try:
        # TestClient 会触发中间件栈构建
        client = TestClient(app)
        print("✓ 中间件栈构建成功")
    except TypeError as e:
        if "__init__() should return None, not 'coroutine'" in str(e):
            raise AssertionError(
                "Middleware __init__ is async! "
                "FastAPI middleware __init__ must be synchronous."
            )
        raise


def test_api_endpoints_respond():
    """测试 API 端点能正常响应"""
    from main import app
    from fastapi.testclient import TestClient
    
    client = TestClient(app)
    
    # 测试 /api/tasks 端点
    response = client.get("/api/tasks")
    assert response.status_code == 200, \
        f"GET /api/tasks should return 200, got {response.status_code}"
    
    # 验证响应是 JSON 数组
    data = response.json()
    assert isinstance(data, list), "Response should be a list"
    
    print(f"✓ API 端点响应正常（GET /api/tasks → {response.status_code}）")


def test_health_check_endpoint():
    """测试健康检查端点"""
    from main import app
    from fastapi.testclient import TestClient
    
    client = TestClient(app)
    
    # 测试根路径或健康检查端点
    response = client.get("/")
    
    # 应该返回 200 或重定向
    assert response.status_code in [200, 301, 302, 307, 308], \
        f"GET / should return success or redirect, got {response.status_code}"
    
    print(f"✓ 健康检查端点响应正常（GET / → {response.status_code}）")


if __name__ == "__main__":
    print("=" * 70)
    print("Web UI 后端集成测试")
    print("=" * 70)
    
    test_middleware_init_is_not_async()
    test_fastapi_app_can_be_imported()
    test_middleware_stack_can_be_built()
    test_api_endpoints_respond()
    test_health_check_endpoint()
    
    print("\n" + "=" * 70)
    print("所有集成测试通过")
    print("=" * 70)
