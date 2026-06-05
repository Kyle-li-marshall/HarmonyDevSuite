# @ohos.application.AccessibilityExtensionAbility (辅助功能扩展能力)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-application-accessibilityextensionability


AccessibilityExtensionAbility基于ExtensionAbility框架，提供辅助功能业务的能力。

       - 本模块首批接口从API version 9开始支持，后续版本的新增接口，采用上角标单独标记接口的起始版本。


#### 导入模块


```typescript
import { AccessibilityExtensionAbility } from '@kit.AccessibilityKit';
```


#### AccessibilityExtensionAbility


AccessibilityExtensionAbility基于ExtensionAbility框架，提供辅助功能业务的能力。


#### 属性


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| context | [AccessibilityExtensionContext](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext) | 否 | 否 | 表示辅助扩展能力上下文。 |


#### AccessibilityEvent


辅助事件信息。


#### 属性


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| eventType | [accessibility.EventType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-accessibility#eventtype) | [accessibility.WindowUpdateType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-accessibility#windowupdatetype) | [TouchGuideType](#touchguidetype) | [GestureType](#gesturetype) | [PageUpdateType](#pageupdatetype) | 否 | 否 | 具体事件类型。          EventType：无障碍事件类型；          WindowUpdateType：窗口变化类型；          TouchGuideType：触摸浏览事件类型；          GestureType：手势事件类型；          PageUpdateType：页面刷新类型。 |
| target | [AccessibilityElement](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#accessibilityelement) | 否 | 是 | 发生事件的目标组件。 |
| timeStamp | number | 否 | 是 | 事件时间戳，单位是毫秒。默认值为0。 |
| elementId12+ | number | 否 | 是 | 主动聚焦的组件ID。默认值为0。 |
| textAnnouncedForAccessibility12+ | string | 否 | 是 | 主动播报的内容。当应用需要主动播报时根据实际场景设置播报内容，无特殊限制。 |
| extraInfo20+ | string | 否 | 是 | 针对TextArea、TextInput、SearchField、RichEdit组件，当文本内容有新增或删除时，携带的文本内容。根据实际场景设置，无特殊限制。 |


#### AccessibilityElement10+


type AccessibilityElement = _AccessibilityElement


表示无障碍节点元素，请参考[AccessibilityElement](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#accessibilityelement)。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| _AccessibilityElement | 表示无障碍节点元素，请参考[AccessibilityElement](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#accessibilityelement)。 |


**示例：**


```typescript
import { AccessibilityElement } from '@kit.AccessibilityKit';

let accessibilityElement: AccessibilityElement;
```


#### ElementAttributeValues10+


type ElementAttributeValues = _ElementAttributeValues


表示节点元素具备的属性名称及属性值类型信息，请参考[ElementAttributeValues](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#elementattributevalues)。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| _ElementAttributeValues | 表示节点元素具备的属性名称及属性值类型信息，请参考[ElementAttributeValues](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#elementattributevalues)。 |


**示例：**


```typescript
import { ElementAttributeValues } from '@kit.AccessibilityKit';

let elementAttributeValues: ElementAttributeValues;
```


#### FocusDirection10+


type FocusDirection = _FocusDirection


表示查询下一焦点元素的方向，请参考[FocusDirection](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#focusdirection)。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| _FocusDirection | 表示查询下一焦点元素的方向，请参考[FocusDirection](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#focusdirection)。 |


**示例：**


```typescript
import { FocusDirection } from '@kit.AccessibilityKit';

let focusDirection: FocusDirection;
```


#### ElementAttributeKeys10+


type ElementAttributeKeys = keyof ElementAttributeValues


表示[ElementAttributeValues](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#elementattributevalues)的属性名称。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| keyof [ElementAttributeValues](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#elementattributevalues) | 表示[ElementAttributeValues](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#elementattributevalues)中所有属性名组成的联合类型。 |


**示例：**


```typescript
import { ElementAttributeKeys } from '@kit.AccessibilityKit';

let elementAttributeKeys: ElementAttributeKeys;
```


#### FocusType10+


type FocusType = _FocusType


表示查询焦点元素的类型，请参考[FocusType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#focustype)。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| _FocusType | 表示查询焦点元素的类型，请参考[FocusType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#focustype)。 |


**示例：**


```typescript
import { FocusType } from '@kit.AccessibilityKit';

let focusType: FocusType;
```


#### WindowType 10+


type WindowType = _WindowType


表示窗口的类型，请参考[WindowType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#windowtype)。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| _WindowType | 表示窗口的类型，请参考[WindowType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#windowtype)。 |


**示例：**


```typescript
import { WindowType } from '@kit.AccessibilityKit';

let windowType: WindowType;
```


#### Rect10+


type Rect = _Rect


表示矩形区域，请参考[Rect](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#rect)。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| _Rect | 表示矩形区域，请参考[Rect](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext#rect)。 |


**示例：**


```typescript
import { Rect } from '@kit.AccessibilityKit';

let rect: Rect;
```


#### AccessibilityExtensionContext10+


type AccessibilityExtensionContext = _AccessibilityExtensionContext.default


表示辅助功能扩展的上下文环境，请参考[AccessibilityExtensionContext](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext)。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| _AccessibilityExtensionContext.default | 表示辅助功能扩展的上下文环境，请参考[AccessibilityExtensionContext](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/is-inner-application-accessibilityextensioncontext)。 |


**示例：**


```typescript
import { AccessibilityExtensionAbility } from '@kit.AccessibilityKit';

class EntryAbility extends AccessibilityExtensionAbility {
  onConnect(): void {
    let axContext = this.context;
  }
}
```


#### GestureType


type GestureType = 'left' | 'leftThenRight' | 'leftThenUp' | 'leftThenDown' | 'right' | 'rightThenLeft' | 'rightThenUp' | 'rightThenDown' | 'up' | 'upThenLeft' | 'upThenRight' | 'upThenDown' | 'down' | 'downThenLeft' | 'downThenRight' | 'downThenUp' | 'twoFingerSingleTap' | 'twoFingerDoubleTap' | 'twoFingerDoubleTapAndHold' | 'twoFingerTripleTap' | 'twoFingerTripleTapAndHold' | 'threeFingerSingleTap' | 'threeFingerDoubleTap' | 'threeFingerDoubleTapAndHold' | 'threeFingerTripleTap' | 'threeFingerTripleTapAndHold' | 'fourFingerSingleTap' | 'fourFingerDoubleTap' | 'fourFingerDoubleTapAndHold' | 'fourFingerTripleTap' | 'fourFingerTripleTapAndHold' | 'threeFingerSwipeUp' | 'threeFingerSwipeDown' | 'threeFingerSwipeLeft' | 'threeFingerSwipeRight' | 'fourFingerSwipeUp' | 'fourFingerSwipeDown' | 'fourFingerSwipeLeft' | 'fourFingerSwipeRight'


手势事件类型。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| 'left' | 表示向左的手势。 |
| 'leftThenRight' | 表示先向左再向右的手势。 |
| 'leftThenUp' | 表示先向左再向上的手势。 |
| 'leftThenDown' | 表示先向左再向下的手势。 |
| 'right' | 表示向右的手势。 |
| 'rightThenLeft' | 表示先向右再向左的手势。 |
| 'rightThenUp' | 表示先向右再向上的手势。 |
| 'rightThenDown' | 表示先向右再向下的手势。 |
| 'up' | 表示向上的手势。 |
| 'upThenLeft' | 表示先向上再向左的手势。 |
| 'upThenRight' | 表示先向上再向右的手势。 |
| 'upThenDown' | 表示先向上再向下的手势。 |
| 'down' | 表示向下的手势。 |
| 'downThenLeft' | 表示先向下再向左的手势。 |
| 'downThenRight' | 表示先向下再向右的手势。 |
| 'downThenUp' | 表示先向下再向上的手势。 |
| 'twoFingerSingleTap'11+ | 表示双指单击的手势。 |
| 'twoFingerDoubleTap'11+ | 表示双指双击的手势。 |
| 'twoFingerDoubleTapAndHold'11+ | 表示双指双击长按的手势。 |
| 'twoFingerTripleTap'11+ | 表示双指三击的手势。 |
| 'twoFingerTripleTapAndHold'11+ | 表示双指三击长按的手势。 |
| 'threeFingerSingleTap'11+ | 表示三指单击的手势。 |
| 'threeFingerDoubleTap'11+ | 表示三指双击的手势。 |
| 'threeFingerDoubleTapAndHold'11+ | 表示三指双击长按的手势。 |
| 'threeFingerTripleTap'11+ | 表示三指三击的手势。 |
| 'threeFingerTripleTapAndHold'11+ | 表示三指三击长按的手势。 |
| 'fourFingerSingleTap'11+ | 表示四指单击的手势。 |
| 'fourFingerDoubleTap'11+ | 表示四指双击的手势。 |
| 'fourFingerDoubleTapAndHold'11+ | 表示四指双击长按的手势。 |
| 'fourFingerTripleTap'11+ | 表示四指三击的手势。 |
| 'fourFingerTripleTapAndHold'11+ | 表示四指三击长按的手势。 |
| 'threeFingerSwipeUp'11+ | 表示三指向上滑动的手势。 |
| 'threeFingerSwipeDown'11+ | 表示三指向下滑动的手势。 |
| 'threeFingerSwipeLeft'11+ | 表示三指向左滑动的手势。 |
| 'threeFingerSwipeRight'11+ | 表示三指向右滑动的手势。 |
| 'fourFingerSwipeUp'11+ | 表示四指向上滑动的手势。 |
| 'fourFingerSwipeDown'11+ | 表示四指向下滑动的手势。 |
| 'fourFingerSwipeLeft'11+ | 表示四指向左滑动的手势。 |
| 'fourFingerSwipeRight'11+ | 表示四指向右滑动的手势。 |


#### PageUpdateType


type PageUpdateType = 'pageContentUpdate' | 'pageStateUpdate'


页面刷新类型。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| 'pageContentUpdate' | 表示页面内容刷新。 |
| 'pageStateUpdate' | 表示页面状态刷新。 |


#### TouchGuideType


type TouchGuideType = 'touchBegin' | 'touchEnd'


触摸浏览事件类型。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


| 类型 | 说明 |
| --- | --- |
| 'touchBegin' | 表示触摸浏览时开始触摸。 |
| 'touchEnd' | 表示触摸浏览时结束触摸。 |

