"""任务拆分预处理模块测试

pytest规范测试文件
只包含实际测试用例
"""

import pytest
from AutoTest.config import config_manager
from AutoTest.preprocessor import TaskSplitter, split_task_async


@pytest.fixture(scope="module")
def setup_config():
    """加载配置"""
    config_manager.load_file_config()
    return config_manager.get_effective_config()


@pytest.fixture
def splitter(setup_config):
    """创建TaskSplitter实例"""
    return TaskSplitter(setup_config)


class TestRealCases:
    """实际测试用例"""
    
    @pytest.mark.asyncio
    async def test_case_1_music_notification(self, splitter):
        """
        测试用例一：音乐播放器通知栏显示
        
        动作：打开com.example.saltplayerharmony -> 播放歌曲 -> 下拉通知栏观察歌曲显示 -> 
              歌曲切换到另一首 -> 再次下拉通知栏观察歌曲显示
        
        预期结果：
        通知栏显示当前歌曲的封面，与App里的展示一致
        歌曲切换时通知内容自动更新，同步更新播放状态和媒体信息
        """
        task = """动作：打开com.example.saltplayerharmony -> 播放歌曲 -> 下拉通知栏观察歌曲显示 -> 歌曲切换到另一首 -> 再次下拉通知栏观察歌曲显示
预期结果：
通知栏显示当前歌曲的封面，与App里的展示一致
歌曲切换时通知内容自动更新， 同步更新播放状态和媒体信息"""
        
        result = await splitter.split_task(task)
        
        # 输出拆分结果
        print("\n" + "=" * 80)
        print("测试用例一：音乐播放器通知栏显示")
        print("=" * 80)
        print(f"\n原始任务:\n{task}")
        print(f"\n拆分结果 ({len(result.steps)}个步骤):")
        print("-" * 80)
        print(result.to_prompt_text())
        print("\n" + "=" * 80)
        
        # 验证拆分结果
        assert len(result.steps) >= 5, "应该至少拆分为5个步骤"
        assert any("saltplayerharmony" in step.description for step in result.steps), "应包含应用包名"
        assert any("通知栏" in step.description for step in result.steps), "应包含通知栏操作"
    
    @pytest.mark.asyncio
    async def test_case_2_webfifth8_email_long_press(self, splitter):
        """
        测试用例二：WebFifth8邮箱长按功能
        
        测试步骤：
        1、打开com.example.webfifth8，点击【6.0.0.37】按钮，点击【SR20250224905259】按钮，
           滑动屏幕找到【电子邮箱】，长按邮箱【sales@example.com】
        2、5秒后点击空白区域，长按邮箱【hr@example.org】
        3、5秒点击空白区域，长按邮箱【zhangsan@gmail.com】，弹出预览项和菜单后点击复制选项
        4、5秒后点击空白区域，长按邮箱【sales@alibaba.com】，弹出预览项和菜单后点击选择文本选项
        5、5秒后点击空白区域，长按邮箱【student@uni.edu】，点击空白区域
        6、5秒后点击空白区域，长按邮箱【zhangsan@outlook.com】，从屏幕右侧往左侧滑动返回
        7、依次点击【切AI长按预览】按钮和【Refresh】按钮，长按邮箱【tkmv29@163.com】
        
        预期结果：
        1、成功弹出预览项和菜单
        2、成功弹出预览项和菜单
        3、复制功能正常
        4、选择文本功能正常
        5、预览项和菜单关闭
        6、预览项和菜单关闭
        7、不会弹出预览项和菜单
        """
        task = """测试步骤：1、打开com.example.webfifth8，点击【6.0.0.37】按钮，点击【SR20250224905259】按钮，滑动屏幕找到【电子邮箱】，长按邮箱【sales@example.com】 2、5秒后点击空白区域，长按邮箱【hr@example.org】 3、5秒点击空白区域，长按邮箱【zhangsan@gmail.com】，弹出预览项和菜单后点击复制选项 4、5秒后点击空白区域，长按邮箱【sales@alibaba.com】，弹出预览项和菜单后点击选择文本选项 5、5秒后点击空白区域，长按邮箱【student@uni.edu】，点击空白区域 6、5秒后点击空白区域，长按邮箱【zhangsan@outlook.com】，从屏幕右侧往左侧滑动返回 7、依次点击【切AI长按预览】按钮和【Refresh】按钮，长按邮箱【tkmv29@163.com】 
预期结果：
1、成功弹出预览项和菜单
2、成功弹出预览项和菜单
3、复制功能正常
4、选择文本功能正常
5、预览项和菜单关闭
6、预览项和菜单关闭
7、不会弹出预览项和菜单"""
        
        result = await splitter.split_task(task)
        
        # 输出拆分结果
        print("\n" + "=" * 80)
        print("测试用例二：WebFifth8邮箱长按功能")
        print("=" * 80)
        print(f"\n原始任务:\n{task}")
        print(f"\n拆分结果 ({len(result.steps)}个步骤):")
        print("-" * 80)
        print(result.to_prompt_text())
        print("\n" + "=" * 80)
        
        # 验证拆分结果
        assert len(result.steps) >= 20, "应该至少拆分为20个步骤（27步为合理拆分）"
        assert any("webfifth8" in step.description for step in result.steps), "应包含应用包名"
        assert any("长按" in step.description for step in result.steps), "应包含长按操作"
        assert any("等待" in step.description for step in result.steps), "应包含等待操作"
    
    @pytest.mark.asyncio
    async def test_case_3_webfifth5one_onetime_code(self, splitter):
        """
        测试用例三：WebFifth5one验证码输入框支持拉起小艺数字键盘
        
        预置条件：webfifth5one hap
        测试步骤：
        1、打开WebFifth5one包，点击"5.1.0.50"按钮，点击"SR20240923620076【ArkWeb】 H5验证码输入框（autocomplete=one-time-code）支持拉起小艺数字键盘"按钮，点击"OneTimeCode"按钮
        2、手动点击聚焦输入框
        3、点击数字键盘，输入内容
        4、点击页面空白处
        
        预期结果：
        1、成功进入测试页
        2、输入框可以拉起小艺数字键盘
        3、输入数字可正常上屏
        4、数字键盘正常拉起
        """
        task = """预置条件：webfifth5one hap 测试步骤：1、打开WebFifth5one包，点击"5.1.0.50"按钮，点击"SR20240923620076【ArkWeb】 H5验证码输入框（autocomplete=one-time-code）支持拉起小艺数字键盘"按钮，点击"OneTimeCode"按钮 2、手动点击聚焦输入框 3、点击数字键盘，输入内容 4、点击页面空白处 预期结果：1、成功进入测试页 2、输入框可以拉起小艺数字键盘 3、输入数字可正常上屏 4、数字键盘正常拉起"""
        
        result = await splitter.split_task(task)
        
        # 输出拆分结果
        print("\n" + "=" * 80)
        print("测试用例三：WebFifth5one验证码输入框支持拉起小艺数字键盘")
        print("=" * 80)
        print(f"\n原始任务:\n{task}")
        print(f"\n拆分结果 ({len(result.steps)}个步骤):")
        print("-" * 80)
        print(result.to_prompt_text())
        print("\n" + "=" * 80)
        
        # 验证拆分结果
        assert len(result.steps) >= 4, "应该至少拆分为4个步骤"
        assert any("WebFifth5one" in step.description for step in result.steps), "应包含应用名"
        assert any("点击" in step.description for step in result.steps), "应包含点击操作"
        assert any("输入" in step.description for step in result.steps), "应包含输入操作"