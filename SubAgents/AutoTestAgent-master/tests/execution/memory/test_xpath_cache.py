"""memory.xpath_cache LayoutElement 与 LayoutToXPath 测试。"""

from AutoTest.execution.memory.xpath_cache import LayoutElement, LayoutToXPath

LAYOUT = (
    '{"attributes": {"type": "root"}, "children": ['
    '{"attributes": {"type": "Stack"}, "children": ['
    '{"attributes": {"type": "Text", "text": "登录", "bounds": "[0,0][100,50]"}},'
    '{"attributes": {"type": "Button", "text": "确认", "bounds": "[0,100][200,200]", "id": "btn_ok"}}'
    "]}]}"
)


def _element():
    return LayoutElement("Text", "登录", "", "", "[10,20][30,40]", "", 2)


class TestLayoutElement:
    def test_bounds_parsing(self):
        e = _element()
        assert e.center_x == 20
        assert e.center_y == 30
        assert e.clickable is False

    def test_invalid_bounds_zero(self):
        e = LayoutElement("Text", "", "", "", "", "", 0)
        assert e.center_x == 0
        assert e.center_y == 0

    def test_contains_point(self):
        e = _element()
        assert e.contains_point(20, 30) is True
        assert e.contains_point(5, 5) is False

    def test_contains_point_with_tolerance(self):
        e = _element()
        assert e.contains_point_with_tolerance(5, 25, 10) is True
        assert e.contains_point(5, 25) is False

    def test_distance_to_bounds(self):
        e = _element()
        assert e.distance_to_bounds(20, 30) == 0.0
        assert e.distance_to_bounds(40, 30) == 10.0

    def test_distance_to_point(self):
        e = _element()
        assert e.distance_to_point(20, 30) == 0.0
        assert e.distance_to_point(30, 30) == 10.0

    def test_bounds_area(self):
        e = _element()
        assert e.bounds_area == 400

    def test_bounds_area_invalid_bounds(self):
        e = LayoutElement("Text", "", "", "", "", "", 0)
        assert e.bounds_area == 0


class TestLayoutToXPath:
    def test_parses_elements(self):
        parser = LayoutToXPath(LAYOUT)
        assert len(parser.elements) == 2

    def test_find_element_at_text_match(self):
        parser = LayoutToXPath(LAYOUT)
        element = parser.find_element_at(50, 25, target_text="登录")
        assert element is not None
        assert element.text == "登录"

    def test_find_element_at_coords(self):
        parser = LayoutToXPath(LAYOUT)
        element = parser.find_element_at(150, 150)
        assert element is not None
        assert element.text == "确认"

    def test_parses_clickable_attribute(self):
        layout = (
            '{"attributes": {"type": "root"}, "children": ['
            '{"attributes": {"type": "Button", "text": "确认", "bounds": "[0,0][10,10]", "clickable": "true"}}'
            "]}"
        )
        parser = LayoutToXPath(layout)

        assert parser.elements[0].clickable is True

    def test_find_element_at_no_hit(self):
        parser = LayoutToXPath(LAYOUT)
        element = parser.find_element_at(-5, -5)
        assert element is None

    def test_to_xpath_prioritizes_text(self):
        parser = LayoutToXPath(LAYOUT)
        element = parser.find_element_at(150, 150)
        xpath = parser.to_xpath(element)
        assert "@text='确认'" in xpath

    def test_to_full_xpath_uses_structure(self):
        parser = LayoutToXPath(LAYOUT)
        element = parser.find_element_at(150, 150)
        xpath = parser.to_full_xpath(element)
        assert xpath.startswith("/")
        assert "Button" in xpath

    def test_to_xpath_by_text(self):
        parser = LayoutToXPath(LAYOUT)
        element = parser.find_element_at(50, 25)
        xpath = parser.to_xpath(element)
        assert "@text='登录'" in xpath

    def test_invalid_layout_no_crash(self):
        parser = LayoutToXPath("{not-json")
        assert parser.elements == []

    def test_find_element_empty_text_fallback(self):
        layout = '{"attributes": {"type": "root"}, "children": [{"attributes": {"type": "Text", "text": "a", "bounds": "[0,0][10,10]"}}]}'
        parser = LayoutToXPath(layout)
        element = parser.find_element_at(5, 5)
        assert element is not None
        assert element.text == "a"

    def test_find_element_at_prefers_clickable_candidate(self):
        layout = (
            '{"attributes": {"type": "root"}, "children": ['
            '{"attributes": {"type": "Stack", "text": "容器", "bounds": "[0,0][100,100]"}, "children": ['
            '{"attributes": {"type": "Button", "text": "按钮", "bounds": "[20,20][80,80]", "clickable": "true"}}'
            "]}]}"
        )
        parser = LayoutToXPath(layout)

        element = parser.find_element_at(50, 50)

        assert element is not None
        assert element.text == "按钮"

    def test_find_element_at_prefers_nearest_candidate(self):
        layout = (
            '{"attributes": {"type": "root"}, "children": ['
            '{"attributes": {"type": "Button", "text": "远按钮", "bounds": "[0,0][60,60]", "clickable": "true"}},'
            '{"attributes": {"type": "Button", "text": "近按钮", "bounds": "[20,20][100,100]", "clickable": "true"}}'
            "]}"
        )
        parser = LayoutToXPath(layout)

        element = parser.find_element_at(55, 55)

        assert element is not None
        assert element.text == "近按钮"

    def test_find_element_at_prefers_smaller_candidate_when_centers_match(self):
        layout = (
            '{"attributes": {"type": "root"}, "children": ['
            '{"attributes": {"type": "Button", "text": "大按钮", "bounds": "[0,0][100,100]", "clickable": "true"}, "children": ['
            '{"attributes": {"type": "Button", "text": "小按钮", "bounds": "[40,40][60,60]", "clickable": "true"}}'
            "]}]}"
        )
        parser = LayoutToXPath(layout)

        element = parser.find_element_at(50, 50)

        assert element is not None
        assert element.text == "小按钮"

    def test_find_element_at_prefers_deeper_candidate_on_tie(self):
        layout = (
            '{"attributes": {"type": "root"}, "children": ['
            '{"attributes": {"type": "Button", "text": "浅层按钮", "bounds": "[0,0][100,100]", "clickable": "true"}, "children": ['
            '{"attributes": {"type": "Button", "text": "深层按钮", "bounds": "[0,0][100,100]", "clickable": "true"}}'
            "]}]}"
        )
        parser = LayoutToXPath(layout)

        element = parser.find_element_at(50, 50)

        assert element is not None
        assert element.text == "深层按钮"
