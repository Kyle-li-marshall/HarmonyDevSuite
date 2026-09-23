"""memory.reflector 反思触发与 prompt 构建测试。"""

from AutoTest.execution.memory.reflector import ReflectionConfig, Reflector


class TestShouldReflect:
    def test_below_initial_step(self):
        reflector = Reflector(ReflectionConfig(initial_step=10, interval=10))
        assert reflector.should_reflect(5) is False

    def test_at_initial_step(self):
        reflector = Reflector(ReflectionConfig(initial_step=10, interval=10))
        assert reflector.should_reflect(10) is True

    def test_not_interval_multiple(self):
        reflector = Reflector(ReflectionConfig(initial_step=10, interval=10))
        assert reflector.should_reflect(11) is False

    def test_avoids_repeat(self):
        reflector = Reflector(ReflectionConfig(initial_step=10, interval=10))
        assert reflector.should_reflect(10) is True
        reflector.mark_reflection_done(10)
        assert reflector.should_reflect(10) is False

    def test_default_config(self):
        reflector = Reflector()
        assert reflector._config.initial_step == 10
        assert reflector._config.interval == 10


class TestResetReflection:
    def test_reset_to_nearest_multiple(self):
        reflector = Reflector(ReflectionConfig(initial_step=10, interval=10))
        reflector.reset_reflection(15)
        assert reflector._last_reflection_step == 10

    def test_reset_below_initial(self):
        reflector = Reflector(ReflectionConfig(initial_step=10, interval=10))
        reflector.reset_reflection(3)
        assert reflector._last_reflection_step == 0


class TestBuildReflectionPrompt:
    def test_returns_json_without_images(self):
        reflector = Reflector()
        items = [
            {"role": "user", "content": [{"type": "text", "text": "hi"}, {"type": "input_image", "image_url": "x"}]}
        ]
        prompt = reflector.build_reflection_prompt(items)
        assert "hi" in prompt
        assert "input_image" not in prompt


class TestCreateReflectionMessage:
    def test_creates_user_message(self):
        reflector = Reflector()
        msg = reflector.create_reflection_message("反思内容", 10)
        assert msg["role"] == "user"
        assert "反思内容" in msg["content"]
        assert "10" in msg["content"]
