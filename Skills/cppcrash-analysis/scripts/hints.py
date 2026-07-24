# Copyright (c) 2021-2026 Huawei Device Co., Ltd.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""常见崩溃特征匹配。

每条规则 = (匹配函数, 提示文本)。命中的提示会进入报告的【特征匹配提示】小节，
作为大模型分析的线索，不替代人工/模型的根因判断。
规则沉淀自历史问题：JS 堆 OOM、跨线程使用 JS 对象、napi 野指针、
libuv 异步任务生命周期、XComponent 回调生命周期、sqlite 文件页异常等。
"""

import re
from typing import List

from crash_log import CppCrashLog


def _stack_text(crash: CppCrashLog) -> str:
    return ''.join(frame.raw for frame in crash.fault_stack.frames)


def _first_frame(crash: CppCrashLog) -> str:
    frames = crash.fault_stack.frames
    return frames[0].raw if frames else ''


def _is_js_oom(crash: CppCrashLog) -> bool:
    if re.search(r'libark_jsruntime\.so\(.*(HandleUncatchableError|AllocateAlignedRegion|'
                 r'CollectGarbageFinish|ThrowOutOfMemoryError)', _stack_text(crash)):
        return True
    return bool(re.search(r'\[gc].*(Out of Memory|OOM fatal when trying to allocate|'
                          r'pool is empty in GC unexpectedly|SharedHeap OOM)',
                          crash.header.last_fatal_message))


def _is_vm_multi_thread(crash: CppCrashLog) -> bool:
    return bool(re.search(r'Fatal: ecma_vm cannot run in multi-thread!',
                          crash.header.last_fatal_message))


def _is_napi_wild_pointer(crash: CppCrashLog) -> bool:
    first = _first_frame(crash)
    if 'libace_napi.z.so' not in first:
        return False
    return bool(re.search(r'napi_delete_reference|napi_get_reference_value|'
                          r'napi_get_(undefined|null|boolean)|'
                          r'napi_create_(object|array|int64|int32|uint32|string_\w+|reference)|'
                          r'ArkNativeReference::ArkNativeReference', first))


def _is_napi_in_worker(crash: CppCrashLog) -> bool:
    return 'napi_' in _first_frame(crash) and \
        bool(re.match(r'OS_(FFRT|IPC)', crash.fault_stack.name))


def _is_uv_async_task(crash: CppCrashLog) -> bool:
    first = _first_frame(crash)
    return 'libuv.so' in first and \
        bool(re.search(r'uv_ffrt_work|uv_queue_done|uv_queue_work|uv_async_send', first))


def _is_xcomponent_lifecycle(crash: CppCrashLog) -> bool:
    first = _first_frame(crash)
    return 'XComponentPattern::OnSurfaceDestroyed' in first or \
        ('libace_ndk.z.so' in first and 'OH_NativeXComponent' in first)


def _is_sqlite_bus_error(crash: CppCrashLog) -> bool:
    return 'SIGBUS' in crash.header.signal() and \
        crash.header.signal_code() == 'BUS_OBJERR' and \
        'sqlite' in _first_frame(crash)


def _is_memtracker(crash: CppCrashLog) -> bool:
    first = _first_frame(crash)
    return 'libmemtracker.so' in first or 'mem_abort' in first


def _uncaught_exception_type(crash: CppCrashLog) -> str:
    match = re.search(r'terminating due to uncaught exception of type (\S+)',
                      crash.header.last_fatal_message)
    return match.group(1).rstrip(':') if match else ''


def _is_uncaught_exception(crash: CppCrashLog) -> bool:
    return bool(_uncaught_exception_type(crash))


_HINT_RULES = [
    (_is_uncaught_exception,
     'C++未捕获异常导致abort：LastFatalMessage 给出了异常类型，'
     '请在崩溃栈/业务代码中定位 throw 该异常的位置并补充捕获或入参校验'),
    (_is_js_oom,
     'JS堆OOM特征：堆栈/LastFatalMessage 出现 GC OOM 关键字，'
     '大概率是应用侧 JS 内存泄漏导致虚拟机申请内存失败，建议应用排查 JS 内存泄漏'),
    (_is_vm_multi_thread,
     '跨线程使用JS对象：ecma_vm cannot run in multi-thread，JS 是单线程的，'
     '请排查在非 JS 线程使用 napi_env/JS 对象的代码'),
    (_is_napi_wild_pointer,
     'napi接口野指针特征：栈顶为 napi 引用/创建类接口，'
     '常见原因是传入已释放的 napi_ref/env 或非法指针，请排查 napi_ref 与 env 的生命周期'),
    (_is_napi_in_worker,
     '在 FFRT/IPC 工作线程中调用 napi 接口：napi 接口只能在创建 env 的 JS 线程使用，'
     '请排查异步回调中对 napi_env 的使用'),
    (_is_uv_async_task,
     'libuv异步任务特征：常见原因是 uv_work_t/napi_async_work/loop 生命周期管理不当'
     '（env 已退出仍触发回调、loop 为空、fd double close），请排查异步任务代码'),
    (_is_xcomponent_lifecycle,
     'XComponent生命周期特征：疑似在 OnSurfaceDestroyed 前析构回调所在对象，'
     '或回调结束后继续调用 OH_NativeXComponent 接口（裸指针管理），请排查相关生命周期'),
    (_is_sqlite_bus_error,
     'sqlite文件页异常特征：SIGBUS(BUS_OBJERR) + sqlite 栈，'
     '常见原因是使用非数据库接口操作数据库文件（文件锁失效/fd double close）'),
    (_is_memtracker,
     'memtracker监控栈：崩溃由内存检测工具触发，请结合 LastFatalMessage 中的地址判断；'
     '若监控到的内存值为全 e 填充，可能为误报'),
]


def match_hints(crash: CppCrashLog) -> List[str]:
    """返回所有命中的崩溃特征提示。"""
    return [hint for rule, hint in _HINT_RULES if rule(crash)]
