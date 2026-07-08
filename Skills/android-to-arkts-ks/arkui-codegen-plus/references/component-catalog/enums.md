# 枚举类型速查表

> **领域**:组件基础 | **何时加载**:写任何带枚举参数的属性前,或不确定枚举值/枚举名时

## 使用规则

- ArkUI 枚举**不能写字符串字面量**,必须用枚举类型限定:❌ `.scrollBar('auto')` → ✅ `.scrollBar(BarState.Auto)`
- 枚举名易错,见文末"易错提示";不确定时回来查表,不要猜

## 布局枚举

| 枚举 | 值 |
|---|---|
| Alignment | TopStart(0), Top(1), TopEnd(2), Start(3), Center(4), End(5), BottomStart(6), Bottom(7), BottomEnd(8) |
| FlexAlign | Start, Center, End, SpaceBetween, SpaceAround, SpaceEvenly |
| FlexDirection | Row, RowReverse, Column, ColumnReverse |
| FlexWrap | NoWrap, Wrap, WrapReverse |
| ItemAlign | Auto, Start, Center, End, Stretch, Baseline |
| VerticalAlign | Top, Center, Bottom |
| HorizontalAlign | Start, Center, End |
| Axis | Vertical(0), Horizontal(1) |
| Direction | Ltr(0), Rtr(1), Auto(2) |
| ScrollDirection | Vertical(0), Horizontal(1), None(2), Free(3) |
| EdgeEffect | Spring(0), Fade(1), None(2) |
| BarState | Off(0), Auto(1), On(2) |
| NestedScrollMode | SELF_ONLY(0), SELF_FIRST(1), PARENT_FIRST(2), PARALLEL(3)(嵌套滚动方向优先级,见 behavior/nested-scroll.md) |

## 组件枚举

| 枚举 | 值 |
|---|---|
| ButtonType | Normal(0), Capsule(1), Circle(2), ROUNDED_RECTANGLE(8) |
| ImageFit | Fill(0), Contain(1), Cover(2), Auto(3), None(5), ScaleDown(6) |
| **ImageRenderMode** | **Original, Template** |
| InputType | Normal(0), Password(1), Email(2), Number(3), PhoneNumber(4), USER_NAME(5), NEW_PASSWORD(6), NUMBER_PASSWORD(7) |
| SliderStyle | OutSet(0), InSet(1) |
| ToggleType | Checkbox(0), Switch(1), Button(2) |
| ProgressType | Linear(0), Ring(1), Eclipse(2), ScaleRing(3), Capsule(4) |
| **DataPanelType** | **Circle(0), Line(1)** |
| TextAlign | Start(0), Center(1), End(2), Justify(3) |
| TextOverflow | None(0), Clip(1), Ellipsis(2), Marquee(3) |
| FontWeight | Lighter(0), Normal(1), Regular(2), Medium(3), Bold(4), Bolder(5) |
| FontStyle | Normal(0), Italic(1) |
| TextDecorationType | None(0), Underline(1), Overline(2), LineThrough(3) |
| LineCapStyle | Butt(0), Round(1), Square(2) |
| Visibility | Visible(0), Hidden(1), None(2) |
| CopyOptions | None(0), InApp(1), LocalDevice(2), CrossDevice(3) |
| EnterKeyType | Go(0), Search(1), Send(2), Next(3), Done(4) |
| PanelType | Minibar(0), Foldable(1), Temporary(2) |
| BarMode | Scrollable(0), Fixed(1) |
| BarPosition | Start(0), End(1) |
| NavigationMode | Stack(0), Split(1), Auto(2) |
| EllipsisMode | HEAD(0), CENTER(1), TAIL(2) |
| WordBreak | NORMAL(0), BREAK_ALL(1), BREAK_WORD(2) |

## 手势枚举

| 枚举 | 值 |
|---|---|
| GestureMode | Sequence, Parallel, Exclusive |
| PanDirection | All(15), Horizontal(3), Vertical(12), Left(1), Right(2), Up(4), Down(8) |
| SwipeDirection | All(15), Horizontal(3), Vertical(12) |
| TouchType | Down(0), Up(1), Move(2), Cancel(3) |

## 动画枚举

| 枚举 | 值 |
|---|---|
| AnimationStatus | Initial(0), Running(1), Paused(2), Stopped(3) |
| PlayMode | Normal(0), Reverse(1), Alternate(2), AlternateReverse(3) |
| FillMode | None(0), Forwards(1), Backwards(2), Both(3) |
| Curve | Linear, Ease, EaseIn, EaseOut, EaseInOut, FastOutSlowIn, LinearOutSlowIn, FastOutLinearIn, ExtremeDeceleration, Sharp, Rhythm, Smooth, Friction |

## 效果枚举

| 枚举 | 值 |
|---|---|
| BlurStyle | Thin, Regular, Thick, BackgroundThin, BackgroundRegular, BackgroundThick |
| ImageRepeat | NoRepeat(0), X(1), Y(2), XY(3) |
| HoverEffect | Auto, Scale, Highlight, None |
| HitTestMode | Default(0), Block(1), Transparent(2), None(3), BLOCK_HIERARCHY(4, API20+) |
| RenderFit | TOP_LEFT, TOP, TOP_RIGHT, LEFT, CENTER, RIGHT, BOTTOM_LEFT, BOTTOM, BOTTOM_RIGHT |
| BorderStyle | Dotted(0), Dashed(1), Solid(2) |
| SafeAreaType | SYSTEM, CUTOUT, KEYBOARD |
| KeyboardAvoidMode | OFFSET, RESIZE, RESIZE_ONLY |

## 枚举名易错提示

这些是 Agent 高频写错的枚举名和值,写之前务必对照:

- ❌ `.renderMode(ImageRenderingMode.Original)` → ✅ `.renderMode(ImageRenderMode.Original)` — 枚举名是 `ImageRenderMode` 不是 `ImageRenderingMode`
- ❌ `DataPanelType.Close` / `DataPanelType.Ring` → ✅ `DataPanelType.Circle` / `DataPanelType.Line`
- ❌ `StickyStyle.Normal` → ✅ `Sticky.Normal` — `StickyStyle` 枚举不存在,用 `Sticky`
- ❌ `.style(TextInputStyle.Normal)` → ✅ 不要用 — `TextInputStyle` 无 `Normal` 值
- ❌ `GradientDirection.BottomRight` → ✅ 不存在,可用:Top, Bottom, Left, Right, TopLeft, TopRight, BottomLeft
- ❌ `.scrollBar('auto')` → ✅ `.scrollBar(BarState.Auto)` — 枚举不能写字符串
- ❌ `.edgeEffect('spring')` → ✅ `.edgeEffect(EdgeEffect.Spring)`
- ❌ `.vertical(Horizontal)` 混用 → `Axis.Vertical` / `Axis.Horizontal` 是方向枚举,`VerticalAlign`/`HorizontalAlign` 是对齐枚举,不可混用
