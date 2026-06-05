# AccessibilityExtensionContext (辅助功能扩展上下文)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext


AccessibilityExtensionContext是AccessibilityExtensionAbility上下文环境，继承自ExtensionContext。


辅助功能扩展上下文模块提供辅助功能扩展的上下文环境的能力，包括允许配置辅助应用关注信息类型、查询节点信息、手势注入等。

       - 本模块首批接口从API version 9开始支持。后续版本的新增接口，采用上角标单独标记接口的起始版本。


#### 使用说明


在使用AccessibilityExtensionContext的功能前，需要通过AccessibilityExtensionAbility子类实例获取AccessibilityExtensionContext的实例。


```typescript
import { AccessibilityExtensionAbility } from '@kit.AccessibilityKit';

class EntryAbility extends AccessibilityExtensionAbility {
  onConnect(): void {
    let axContext = this.context;
  }
}
```


#### ElementAttributeValues


节点元素具备的属性名称及属性值类型信息。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


#### 属性


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| accessibilityFocused | boolean | 否 | 否 | 表示元素是否处于无障碍焦点状态。true表示元素当前处于无障碍焦点状态，false表示元素当前不处于无障碍焦点状态，默认值为false。 |
| accessibilityText12+ | string | 否 | 否 | 元素的无障碍文本信息。 |
| bundleName | string | 否 | 否 | 应用包名。 |
| checkable | boolean | 否 | 否 | 表示元素是否支持点击操作。true表示元素支持点击操作，false表示元素不支持点击操作，默认值为false。 |
| checked | boolean | 否 | 否 | 表示元素当前的可点击状态。true表示元素当前是可点击的，false表示元素当前是不可点击的，默认值为false。 |
| children | Array<[AccessibilityElement](#accessibilityelement)> | 否 | 否 | 所有子元素。 |
| clickable | boolean | 否 | 否 | 表示元素是否可点击。true表示元素可点击，false表示元素不可点击，默认值为false。 |
| componentId | number | 否 | 否 | 元素所属的组件ID。默认值为-1。 |
| componentType | string | 否 | 否 | 应与元素所属的组件类型所对应，如：按钮Button类型->'Button'、图像Image类型->'Image'。 |
| contents | Array<string> | 否 | 否 | 内容列表。根据实际场景设置，无特殊限制。 |
| currentIndex | number | 否 | 否 | 当前项的索引。默认值为0。 |
| description | string | 否 | 否 | 元素的描述信息。根据实际场景设置，无特殊限制。 |
| editable | boolean | 否 | 否 | 表示元素是否可编辑。true表示元素可编辑，false表示元素不可编辑，默认值为false。 |
| endIndex | number | 否 | 否 | 屏幕最后显示项的列表索引。默认值为0。 |
| error | string | 否 | 否 | 错误状态字符串。 |
| focusable | boolean | 否 | 否 | 表示元素是否可聚焦。true表示元素可聚焦，false表示元素不可聚焦，默认值为false。 |
| hintText | string | 否 | 否 | 提示文本。 |
| inputType | number | 否 | 否 | 输入文本的类型。默认值为0。 |
| inspectorKey | string | 否 | 否 | 检查键。 |
| isActive | boolean | 否 | 否 | 表示元素是否处于活动状态。true表示元素处于活动状态，false表示元素不处于活动状态，默认值为true。 |
| isEnable | boolean | 否 | 否 | 表示元素是否启用。true表示元素已启用，false表示元素未启用，默认值为false。 |
| isHint | boolean | 否 | 否 | 表示元素是否为提示状态。true表示元素处于提示状态，false表示元素不处于提示状态，默认值为false。 |
| isFocused | boolean | 否 | 否 | 表示元素是否聚焦。true表示元素处于聚焦状态，false表示元素不处于聚焦状态，默认值为false。 |
| isPassword | boolean | 否 | 否 | 表示元素是否为密码。true表示元素为密码，false表示元素不为密码，默认值为false。 |
| isVisible | boolean | 否 | 否 | 表示元素是否可见。true表示元素可见，false表示元素不可见，默认值为false。 |
| itemCount | number | 否 | 否 | 项目的总数。默认值为0。 |
| lastContent | string | 否 | 否 | 最后的内容。 |
| layer | number | 否 | 否 | 该元素的显示层。 |
| longClickable | boolean | 否 | 否 | 表示元素是否可长单击。true表示元素可长单击，false表示元素不可长单击，默认值为false。 |
| pageId | number | 否 | 否 | 页码id。默认值为-1。 |
| parent | [AccessibilityElement](#accessibilityelement) | 否 | 否 | 元素的父元素。 |
| pluralLineSupported | boolean | 否 | 否 | 表示元素是否支持多行文本。true表示元素支持多行文本，false表示元素不支持多行文本，默认值为false。 |
| rect | [Rect](#rect) | 否 | 否 | 元素的面积。 |
| resourceName | string | 否 | 否 | 元素的资源名称。 |
| rootElement | [AccessibilityElement](#accessibilityelement) | 否 | 否 | 窗口元素的根元素。 |
| screenRect | [Rect](#rect) | 否 | 否 | 元素的显示区域。 |
| scrollable | boolean | 否 | 否 | 表示元素是否可滚动。true表示元素可滚动，false表示元素不可滚动，默认值为false。 |
| selected | boolean | 否 | 否 | 表示元素是否被选中。true表示元素被选中，false表示元素未被选中，默认值为false。 |
| startIndex | number | 否 | 否 | 在屏幕上的第一个项目的列表索引。默认值为0。 |
| text | string | 否 | 否 | 元素的文本。 |
| textLengthLimit | number | 否 | 否 | 元素文本的最大长度限制。 |
| textMoveUnit | [accessibility.TextMoveUnit](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-accessibility#textmoveunit) | 否 | 否 | 文本被读取时的移动单位。 |
| triggerAction | [accessibility.Action](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-accessibility#action) | 否 | 否 | 触发元素事件的动作。 |
| type | [WindowType](#windowtype) | 否 | 否 | 元素的窗口类型。 |
| valueMax | number | 否 | 否 | 最大值。默认值为0。 |
| valueMin | number | 否 | 否 | 最小值。默认值为0。 |
| valueNow | number | 否 | 否 | 当前值。默认值为0。 |
| windowId | number | 否 | 否 | 窗口ID。默认值为-1。 |
| textType12+ | string | 否 | 否 | 元素的无障碍文本类型，由组件accessibilityTextHint属性配置。 |
| offset12+ | number | 否 | 否 | 对于可滚动类控件，如List、Grid，内容区相对控件的顶部坐标滚动的像素偏移量。默认值为0。 |
| hotArea12+ | [Rect](#rect) | 否 | 否 | 元素的可触摸区域。 |
| customComponentType18+ | string | 否 | 是 | 自定义组件类型。 |
| accessibilityNextFocusId18+ | number | 否 | 是 | 下一个要聚焦的组件ID。通过findElement('elementId')查询到的AccessibilityElementInfo对象中可获取到用户在控件上设置的该属性值。默认值为-1。 |
| accessibilityPreviousFocusId18+ | number | 否 | 是 | 上一个聚焦的组件ID。通过findElement('elementId')查询到的AccessibilityElementInfo对象中可获取到用户在控件上设置的该属性值。默认值为-1。 |
| extraInfo18+ | string | 否 | 是 | 扩展属性，用于定义一些特定组件的属性，包含：          - CheckboxGroupSelectedStatus：表示CheckboxGroup组件的选中状态，其中取值0表示已选中，取值1表示部分选中，取值2表示未选中。          - Row：Grid组件中聚焦item的行信息，表示该item在第几行。          - Column：Grid组件中聚焦的item的列，表示该item在第几列。          - ListItemIndex：List组件中聚焦item的行信息，表示当前该item在第几行。          - SideBarContainerStates：表示可展开类组件（SideBarContainer、Select）的展开状态，其中取值0表示收起态，取值1表示展开态。          - ToggleType：表示Toggle组件的具体类型，其中取值0表示Checkbox，取值1表示Switch，取值2表示Button。          - BindSheet：表示BindSheet组件的状态，其中取值0表示状态高，取值1表示状态中，取值2表示状态低。          - hasRegisteredHover：表示组件是否注册了onAccessibilityHover事件回调，取值为1表示组件注册了事件回调，若未注册不会使用该字段。          - direction：表示list组件的布局方向，其中取值"vertical"表示竖向，取值"horizontal"表示横向。          - expandedState：表示list组件中listItem的展开状态，其中取值"expanded"表示展开态，取值"collapsed"表示收起态。          - componentTypeDescription：组件类型详细信息，对componentType的补充描述。 |
| accessibilityScrollable18+ | boolean | 否 | 是 | 表示无障碍模式下元素是否滚动，优先级高于scrollable。其中，true表示可滚动，false表示不可滚动，默认值为true。 |


#### FocusDirection


type FocusDirection = 'up' | 'down' | 'left' | 'right' | 'forward' | 'backward'


表示查询下一焦点元素的方向。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| 'up' | 表示向上查询。 |
| 'down' | 表示向下查询。 |
| 'left' | 表示向左查询。 |
| 'right' | 表示向右查询。 |
| 'forward' | 表示向前查询。 |
| 'backward' | 表示向后查询。 |


#### FocusType


type FocusType = 'accessibility' | 'normal'


表示查询焦点元素的类型。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| 'accessibility' | 表示无障碍的焦点类型。 |
| 'normal' | 表示普通的焦点类型。 |


#### Rect


表示矩形区域。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| left | number | 否 | 否 | 矩形区域的左边界。 |
| top | number | 否 | 否 | 矩形区域的上边界。 |
| width | number | 否 | 否 | 矩形区域的宽度。 |
| height | number | 否 | 否 | 矩形区域的高度。 |


#### WindowType


type WindowType = 'application' | 'system'


表示窗口的类型。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| 'application' | 表示应用窗口类型。 |
| 'system' | 表示系统窗口类型。 |


#### AccessibilityElement


无障碍节点元素, 在调用AccessibilityElement的方法前，需要先通过[AccessibilityExtensionContext.getFocusElement() ](#accessibilityextensioncontextgetfocuselementdeprecated)或者[AccessibilityExtensionContext.getWindowRootElement() ](#accessibilityextensioncontextgetwindowrootelementdeprecated)获取AccessibilityElement实例。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core

