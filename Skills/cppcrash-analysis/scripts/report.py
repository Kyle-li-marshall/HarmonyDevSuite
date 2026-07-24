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

"""关键日志报告渲染：CppCrashLog -> 供大模型分析的文本。

报告各小节与 SKILL.md 的分析步骤对应：
信号/崩溃地址解读 -> 步骤二、三；崩溃线程堆栈（保留 pc 偏移）-> 步骤五 addr2line；
寄存器/寄存器附近内存 -> 步骤六反汇编分析；HiLog 提示 -> 步骤四。
"""

from typing import List, Optional

from crash_log import CppCrashLog
from hints import match_hints

# 信号 + code 的含义与排查方向（来自 SKILL.md 信号速查表）
_SIGNAL_NOTES = {
    ('SIGSEGV', 'SEGV_MAPERR'): '访问未映射内存，排查方向：空指针、野指针、越界',
    ('SIGSEGV', 'SEGV_ACCERR'): '访问权限不足，排查方向：写只读内存、代码段写操作',
    ('SIGSEGV', 'SI_TKILL'): '信号由其他进程/线程通过 tkill 发送，关注 Reason 中的 from 进程',
    ('SIGILL', None): '非法指令，排查方向：跳转地址不是有效代码段（函数指针被破坏）',
    ('SIGBUS', 'BUS_ADRALN'): '地址未对齐，排查方向：指针强转后非对齐访问',
    ('SIGBUS', 'BUS_OBJERR'): '对象硬件错误，常见于文件映射页异常（如数据库文件被破坏）',
    ('SIGABRT', None): '进程主动终止，排查方向：断言失败、线程/FD 资源耗尽，'
                       '跳过 C 库帧直接看第一个业务帧',
    ('SIGTRAP', None): '调试陷阱指令，常见于主动检测代码触发',
    ('SIGSYS', None): '非法系统调用',
}


def render_report(crash: CppCrashLog,
                  other_logs: Optional[List] = None) -> str:
    sections = [
        _render_basic(crash),
        _render_fault_stack(crash),
        _render_hints(crash),
        _render_registers(crash),
        _render_maps(crash),
        _render_other_threads(crash),
        _render_attachments(crash, other_logs or []),
    ]
    return '\n'.join(section for section in sections if section)


def _title(name: str) -> str:
    return f'\n【{name}】'


# ---------------------------------------------------------------- 基本信息
def _render_basic(crash: CppCrashLog) -> str:
    header = crash.header
    lines = ['【故障基本信息】',
             '故障类型：CPP_CRASH',
             f'故障进程pid：{header.pid}',
             f'故障线程tid：{crash.fault_stack.tid}（{crash.fault_stack.name}）',
             f'故障模块：{header.module_name or header.process_name}',
             f'故障时间：{header.timestamp}',
             f'故障原因：{header.reason}']
    lines += _signal_lines(crash)
    optional = [
        ('前后台状态', {'Yes': '前台', 'No': '后台'}.get(header.foreground, header.foreground)),
        ('是否预安装', {'Yes': '是', 'No': '否'}.get(header.is_pre_installed, header.is_pre_installed)),
        ('进程存活时长', header.process_life_time),
        ('构建版本', header.build_version),
        ('应用版本', header.app_version),
        ('LastFatalMessage', header.last_fatal_message),
    ]
    lines += [f'{label}：{value}' for label, value in optional if value]
    lines.append(f'日志文件：{crash.path}')
    return '\n'.join(lines)


def _signal_lines(crash: CppCrashLog) -> List[str]:
    """信号与崩溃地址的解读（SKILL.md 步骤二、三）。"""
    signal = crash.header.signal()
    if not signal:
        return []
    code = crash.header.signal_code()
    note = _SIGNAL_NOTES.get((signal, code)) or _SIGNAL_NOTES.get((signal, None))
    lines = []
    if note:
        lines.append(f'信号解读：{signal}({code}) {note}' if code else f'信号解读：{signal} {note}')
    address = crash.header.crash_address()
    if address is not None:
        if address == 0:
            lines.append('崩溃地址解读：@0x0，高概率为空指针解引用')
        elif address < 0x1000:
            lines.append(f'崩溃地址解读：@{hex(address)} 为极小值，'
                         '疑似通过空对象指针访问结构体成员（偏移量即该地址）')
    lines += _stack_overflow_line(crash)
    return lines


def _stack_overflow_line(crash: CppCrashLog) -> List[str]:
    """sp 紧贴所在栈区间下界（<4KB）时提示疑似栈溢出。"""
    sp = crash.register_values.get('sp')
    region = crash.sp_region()
    if sp is None:
        return []
    if region is None and crash.maps_lines:
        return [f'栈指针异常：sp({hex(sp)}) 未落在任何内存映射区间内，'
                '疑似栈被破坏或严重栈溢出']
    if region and 'stack' in region[2] and sp - region[0] < 0x1000:
        return [f'栈溢出特征：sp({hex(sp)}) 距所在栈区间 {region[2]} '
                f'下界({hex(region[0])})不足4KB，疑似栈溢出，请排查递归调用或大块栈内存使用']
    return []


# ------------------------------------------------------------ 崩溃线程堆栈
def _render_fault_stack(crash: CppCrashLog) -> str:
    lines = [_title('崩溃线程堆栈'),
             '说明：调用方向从栈底（最大编号）到栈顶（#00）；'
             '各帧保留 pc 相对偏移，可用 llvm-addr2line -pCfie <so> <偏移> 解析行号']
    if not crash.fault_stack.frames:
        lines.append('未解析到崩溃线程堆栈')
        return '\n'.join(lines)
    lines.append(crash.fault_stack.raw_str().rstrip('\n'))
    business = crash.fault_stack.first_business_frame()
    if business:
        lines.append(f'疑似业务首帧：{business.raw.strip()}')
        owner = '应用侧(so位于/data)' if business.so_path.startswith('/data') \
            else '系统侧(so位于/system等)' if business.so_path.startswith(('/system', '/vendor', '/prod')) \
            else '归属待确认'
        lines.append(f'该帧so归属：{owner}，文件:{business.file_name}，函数:{business.function_name or "未知"}')
    return '\n'.join(lines)


# ------------------------------------------------------------ 特征匹配提示
def _render_hints(crash: CppCrashLog) -> str:
    hints = match_hints(crash)
    if not hints:
        return ''
    lines = [_title('特征匹配提示'),
             '说明：以下为常见崩溃模式的特征匹配结果，仅作分析线索，需结合证据链确认']
    lines += [f'- {hint}' for hint in hints]
    return '\n'.join(lines)


# ---------------------------------------------------------------- 寄存器
def _render_registers(crash: CppCrashLog) -> str:
    lines = [_title('寄存器信息')]
    lines.append(crash.registers_text or '未解析到寄存器信息')
    if crash.memory_near_text:
        lines.append(_title('寄存器附近内存'))
        lines.append(crash.memory_near_text)
    if crash.fault_stack_memory_text:
        lines.append(_title('崩溃线程栈内存(FaultStack)'))
        lines.append(crash.fault_stack_memory_text)
    return '\n'.join(lines)


# ---------------------------------------------------------------- maps
def _render_maps(crash: CppCrashLog) -> str:
    relevant = crash.relevant_maps()
    if not relevant:
        return ''
    lines = [_title('崩溃相关maps'),
             '说明：仅保留崩溃地址所在区间与崩溃栈涉及 so 的映射行']
    lines += relevant
    return '\n'.join(lines)


# ------------------------------------------------------------ 其他线程概览
def _render_other_threads(crash: CppCrashLog) -> str:
    if not crash.other_threads:
        return ''
    lines = [_title('其他线程概览'),
             f'共 {len(crash.other_threads)} 个其他线程（SIGABRT 资源耗尽类问题需关注线程数量），'
             '线程列表：']
    names = [f'{thread.tid}({thread.name})' for thread in crash.other_threads[:50]]
    lines.append('、'.join(names))
    if len(crash.other_threads) > 50:
        lines.append(f'...（其余 {len(crash.other_threads) - 50} 个省略）')
    lines.append('如需查看其他线程完整堆栈，请直接阅读原始日志的 Other thread info 区段')
    return '\n'.join(lines)


# ---------------------------------------------------------------- 附件提示
def _render_attachments(crash: CppCrashLog, other_logs: List) -> str:
    lines = []
    if crash.has_hilog:
        lines.append(_title('HiLog流水日志'))
        lines.append('日志中包含 HiLog 区段，可执行 '
                     'python "scripts/extract_hilog.py" <faultlog路径> 提取崩溃前的业务流水')
    if other_logs:
        lines.append(_title('其他未分析的cppcrash日志'))
        lines += [f'{path}' for path in other_logs]
        lines.append('如需分析请单独指定文件路径重新运行')
    return '\n'.join(lines)
