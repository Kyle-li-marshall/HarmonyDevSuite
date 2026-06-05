import asyncio
import time
from typing import Coroutine, TypeVar, Any, Optional
import threading

T = TypeVar('T')


def run_async_func(coro: Coroutine[Any, Any, T], timeout: Optional[float] = None) -> T:
    """
    在已有的异步事件循环中执行异步函数

    Args:
        coro: 要执行的协程对象
        timeout: 可选的超时时间（秒）

    Returns:
        协程的返回值

    Raises:
        RuntimeError: 如果没有正在运行的事件循环
        TimeoutError: 如果超时
        Exception: 协程中抛出的异常
    """
    try:
        # 获取当前正在运行的事件循环
        loop = asyncio.get_running_loop()

        # 检查是否在同一个线程
        current_thread = threading.current_thread()
        loop_thread = getattr(loop, '_thread_id', None)

        if loop_thread and current_thread.ident == loop_thread:
            # 在同一个线程中，直接创建任务
            # 注意：这要求调用者后续会等待任务完成
            task = asyncio.create_task(coro)

            # 如果提供了timeout，使用asyncio.wait_for
            if timeout is not None:
                return asyncio.run_coroutine_threadsafe(
                    asyncio.wait_for(task, timeout),
                    loop
                ).result()

            # 创建一个Future来等待结果
            result_future = asyncio.Future()

            async def wait_task():
                try:
                    result = await task
                    result_future.set_result(result)
                except Exception as e:
                    result_future.set_exception(e)

            asyncio.create_task(wait_task())

            # 注意：这里不能直接返回result_future.result()，因为会阻塞事件循环
            # 我们需要返回一个可以在异步上下文中await的对象
            return result_future  # 返回Future，调用者需要在异步上下文中await
        else:
            # 在不同线程中，使用线程安全的调用
            future = asyncio.run_coroutine_threadsafe(coro, loop)

            # 等待结果（这会阻塞当前线程）
            if timeout:
                return future.result(timeout)
            else:
                return future.result()

    except RuntimeError:
        raise RuntimeError("没有正在运行的事件循环，无法执行异步函数")


def wait_if_not_exceed(wait_time: float, start_timestamp: Optional[float] = None) -> float:
    """
    检查当前时间距离

    Args:
        wait_time: 需要等待的时间，单位为秒
        start_timestamp: 开始时间戳，单位为秒
    Returns:
        实际等待时间，单位为秒
    """
    actual_wait_time = wait_time
    if not start_timestamp:
        time.sleep(actual_wait_time)
        return actual_wait_time
    elapse = time.time() - start_timestamp
    if elapse >= wait_time:
        return 0
    else:
        actual_wait_time = wait_time - elapse
        time.sleep(actual_wait_time)
        return actual_wait_time
