# @ohos.settings (设置数据项名称)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-settings


本模块提供访问设置数据项的能力。

       - 本模块首批接口从API version 7开始支持。后续版本的新增接口，采用上角标单独标记接口的起始版本。


       - 如果访问的数据项没有获取到值，表示当前系统应用没有将该数据项的值添加到数据库。


#### 导入模块


```typescript
import { settings } from '@kit.BasicServicesKit';
```


#### domainName


提供查询的域名。


#### 常量


**系统能力：** SystemCapability.Applications.Settings.Core


| 名称 | 类型 | 只读 | 说明 |
| --- | --- | --- | --- |
| DEVICE_SHARED11+ | string | 是 | 设备属性共享域，所有设置项不区分多用户。 |
| USER_PROPERTY11+ | string | 是 | 为用户属性域，该域下所有配置区分多用户。 |


#### date


提供设置时间和日期格式的数据项。


#### 常量


**系统能力：** SystemCapability.Applications.Settings.Core


| 名称 | 类型 | 只读 | 说明 |
| --- | --- | --- | --- |
| TIME_FORMAT | string | 是 | 时间以12小时格式或24小时格式显示。          - 值为 "12"表示12小时格式。          - 值为"24"表示24小时格式。 |


#### display


提供设置显示效果的数据项。


#### 常量


**系统能力：** SystemCapability.Applications.Settings.Core


| 名称 | 类型 | 只读 | 说明 |
| --- | --- | --- | --- |
| FONT_SCALE | string | 是 | （domainName为USER_PROPERTY）字体的比例因子，值为固定浮点数。标准档位取值为1，其他档位包括0.85、1.15、1.3、1.45。关怀模式下，额外提供1.75、2、3.2档位。 |
| SCREEN_BRIGHTNESS_STATUS | string | 是 | 屏幕亮度。取值范围:0到255。 |
| AUTO_SCREEN_BRIGHTNESS | string | 是 | 是否启用屏幕亮度自动调整。          - 值为AUTO_SCREEN_BRIGHTNESS_MODE，表示启用自动调整。          - 值为MANUAL_SCREEN_BRIGHTNESS_MODE，表示不启用自动调整。 |
| AUTO_SCREEN_BRIGHTNESS_MODE | number | 是 | 使用屏幕亮度自动调整时AUTO_SCREEN_BRIGHTNESS的值。 |
| MANUAL_SCREEN_BRIGHTNESS_MODE | number | 是 | 使用屏幕亮度手动调整时的AUTO_SCREEN_BRIGHTNESS值。 |
| SCREEN_OFF_TIMEOUT | string | 是 | 设备在一段时间不活动后进入睡眠状态的等待时间（单位: ms）。 |


#### general


提供设置设备常规信息的数据项。


#### 常量


**系统能力：** SystemCapability.Applications.Settings.Core


| 名称 | 类型 | 只读 | 说明 |
| --- | --- | --- | --- |
| ACCELEROMETER_ROTATION_STATUS | string | 是 | 是否启用加速计更改屏幕方向（是否启用自动旋转）。          - 值为1，表示启用加速计。          - 值为0，表示不启用加速计。 |
| DEVICE_NAME | string | 是 | 设备名称。 |


#### input


提供设置有关输入法信息的数据项。


#### 常量


**系统能力：** SystemCapability.Applications.Settings.Core


| 名称 | 类型 | 只读 | 说明 |
| --- | --- | --- | --- |
| ACTIVATED_INPUT_METHOD_SUB_MODE | string | 是 | 默认输入法键盘类型及其ID。 |


#### network


提供设置网络信息的数据项。


#### 常量


**系统能力：** SystemCapability.Applications.Settings.Core


| 名称 | 类型 | 只读 | 说明 |
| --- | --- | --- | --- |


#### phone


提供设置来电和去电接听方式的数据项。


#### 常量


**系统能力：** SystemCapability.Applications.Settings.Core


| 名称 | 类型 | 只读 | 说明 |
| --- | --- | --- | --- |


#### sound


提供设置声音效果的数据项。


#### 常量


**系统能力：** SystemCapability.Applications.Settings.Core


| 名称 | 类型 | 只读 | 说明 |
| --- | --- | --- | --- |


#### TTS


提供设置文本到语音(TTS)转换信息的数据项。


#### 常量


**系统能力：** SystemCapability.Applications.Settings.Core


| 名称 | 类型 | 只读 | 说明 |
| --- | --- | --- | --- |


#### wireless


提供设置无线网络信息的数据项。


#### 常量


**系统能力：** SystemCapability.Applications.Settings.Core


| 名称 | 类型 | 只读 | 说明 |
| --- | --- | --- | --- |


#### settings.setValue10+


setValue(context: Context, name: string, value: string, callback: AsyncCallback<boolean>): void


将数据项名称及数据项的值保存到DEVICE_SHARED域数据库中，使用callback异步回调。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**需要权限**： ohos.permission.MANAGE_SETTINGS，仅系统应用可用。


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |
| value | string | 是 | 数据项值。取值范围随业务变动。 |
| callback | AsyncCallback<boolean> | 是 | 回调函数。返回true表示操作成功，返回false表示操作失败。 |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 更新数据项亮度的值(该数据项在数据库中已存在，故setValue方法将更新该数据项的值)。
// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
settings.setValue(context, settings.display.SCREEN_BRIGHTNESS_STATUS, '100', (status) => {
  console.info('Callback return whether value is set.');
});
```


#### settings.setValue10+


setValue(context: Context, name: string, value: string): Promise<boolean>


将数据项名称及数据项的值保存到DEVICE_SHARED域数据库中。使用Promise异步回调。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**需要权限**： ohos.permission.MANAGE_SETTINGS，该权限仅系统应用可用。


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |
| value | string | 是 | 数据项值。取值范围随业务变动。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| Promise<boolean> | Promise对象。返回true表示操作成功，返回false表示操作失败。 |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 更新数据项亮度的值(该数据项在数据库中已存在，故setValue方法将更新该数据项的值)。
// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
settings.setValue(context, settings.display.SCREEN_BRIGHTNESS_STATUS, '100').then((status) => {
  console.info('Callback return whether value is set.');
});
```


#### settings.setValue11+


setValue(context: Context, name: string, value: string, domainName: string): Promise<boolean>


将数据项名称及数据项的值保存到数据库中。使用Promise异步回调。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**需要权限**：


      - 写入DEVICE_SHARED、USER_PROPERTY域需要权限ohos.permission.MANAGE_SETTINGS，该权限仅系统应用可用。
      - 写入USER_SECURITY域需要权限ohos.permission.MANAGE_SECURE_SETTINGS，该权限仅系统应用可用。


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |
| value | string | 是 | 数据项值。取值范围随业务变动。 |
| domainName | string | 是 | 指定要设置的域名。          - domainName为domainName.DEVICE_SHARED,          表示设备属性共享域。          - domainName为domainName.USER_PROPERTY,          表示用户属性域。          - domainName为domainName.USER_SECURITY,          表示用户安全属性域(仅对系统应用开放)。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| Promise<boolean> | Promise对象。返回true表示操作成功，返回false表示操作失败。 |


**错误码**：


以下错误码详细介绍请参考[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 更新数据项亮度的值(该数据项在数据库中已存在，故setValue方法将更新该数据项的值)。
// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
settings.setValue(context, settings.display.SCREEN_BRIGHTNESS_STATUS, '100', settings.domainName.DEVICE_SHARED).then((status) => {
  console.info(`callback:return whether value is set.`)
});
```


#### settings.getValue10+


getValue(context: Context, name: string, callback: AsyncCallback<string>): void


获取数据库中DEVICE_SHARD域指定数据项的值。使用callback异步回调。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |
| callback | AsyncCallback<string> | 是 | 使用callback方式获取数据项的值。 |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
settings.getValue(context, settings.display.SCREEN_BRIGHTNESS_STATUS, (err, value) => {
  if (err) {
    console.error(`Failed to get the setting. ${err.message} `);
    return;
  }
  console.info(`callback:value -> ${value}`)
});
```


#### settings.getValue10+


getValue(context: Context, name: string): Promise<string>


获取数据库中DEVICE_SHARD域指定数据项的值。使用Promise异步回调。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| Promise<string> | Promise对象。返回获得的数据项的值。 |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
settings.getValue(context, settings.display.SCREEN_BRIGHTNESS_STATUS).then((value) => {
  console.info(`promise:value -> ${value}`)
});
```


#### settings.getValue11+


getValue(context: Context, name: string, domainName: string): Promise<string>


获取数据库中指定数据项的值。使用Promise异步回调。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**需要权限**：


      - 读取USER_SECURITY域需要权限ohos.permission.MANAGE_SECURE_SETTINGS，该权限仅系统应用可用。


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |
| domainName | string | 是 | 指定要设置的域名。          - domainName为domainName.DEVICE_SHARED,          设备属性共享域。          - domainName为domainName.USER_PROPERTY,          表示为用户属性域。          - domainName为domainName.USER_SECURITY,          表示为用户安全属性域(仅对系统应用开放)。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| Promise<string> | Promise对象。返回获得的数据项的值。 |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 更新数据项亮度的值(该数据项在数据库中已存在，故getValue方法将更新该数据项的值)。
// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
settings.getValue(context, settings.display.SCREEN_BRIGHTNESS_STATUS, settings.domainName.DEVICE_SHARED).then((value) => {
  console.info(`Promise:value -> ${value}`);
});
```


#### settings.getValueSync10+


getValueSync(context: Context, name: string, defValue: string): string


获取数据库中DEVICE_SHARED域指定数据项的值。此方法相较getValue为同步方法。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |
| defValue | string | 是 | 默认值。由开发者设置，在数据库中查询不到该数据时，返回默认值。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| string | 返回数据项的值。 |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 获取数据项亮度的值(该数据项在数据库中已存在)。
// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
let value = settings.getValueSync(context, settings.display.SCREEN_BRIGHTNESS_STATUS, '10');
```


#### settings.getValueSync11+


getValueSync(context: Context, name: string, defValue: string, domainName: string): string


获取数据项的值。此方法相较getValue为同步方法。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**需要权限**：


      - 读取USER_SECURITY域需要权限ohos.permission.MANAGE_SECURE_SETTINGS，该权限仅系统应用可用。


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |
| defValue | string | 是 | 默认值。由开发者设置，在数据库中查询不到该数据时，返回默认值。 |
| domainName | string | 是 | 指定要设置的域名。          - domainName为domainName.DEVICE_SHARED,          设备属性共享域。          - domainName为domainName.USER_PROPERTY,          表示为用户属性域。          - domainName为domainName.USER_SECURITY,          表示为用户安全属性域(仅对系统应用开放)。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| string | 返回数据项的值。 |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 更新数据项亮度的值(该数据项在数据库中已存在)。
// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
let value = settings.getValueSync(context, settings.display.SCREEN_BRIGHTNESS_STATUS, '100',  settings.domainName.DEVICE_SHARED);
```


#### settings.setValueSync10+


setValueSync(context: Context, name: string, value: string): boolean


将数据项名称及数据项的值保存到DEVICE_SHARED域数据库中。此方法相较setValue为同步方法。


      - 如果数据库中已经存在该数据项，setValueSync方法将更新该数据项的值。
      - 如果数据库中不存在该数据项，setValueSync方法将向数据库中插入该数据项。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**需要权限**： ohos.permission.MANAGE_SETTINGS，该权限仅系统应用可用。


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |
| value | string | 是 | 数据项的具体数值。取值范围随业务变动。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| boolean | 返回设置数据项的值是否成功的结果。true表示设置成功，false表示设置失败。 |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 更新数据项亮度的值(该数据项在数据库中已存在，故setValueSync方法将更新该数据项的值)。
// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
let ret = settings.setValueSync(context, settings.display.SCREEN_BRIGHTNESS_STATUS, '100');
```


#### settings.setValueSync11+


setValueSync(context: Context, name: string, value: string, domainName: string): boolean


设置数据项的值。此方法相较setValue为同步方法。


      - 如果数据库中已经存在该数据项，则setValueSync方法将更新该数据项的值。
      - 如果数据库中尚未存在该数据项，则setValueSync方法将向数据库中插入该数据项。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**需要权限**：


      - 写入DEVICE_SHARED、USER_PROPERTY域需要权限ohos.permission.MANAGE_SETTINGS，该权限仅系统应用可用。
      - 写入USER_SECURITY域需要权限ohos.permission.MANAGE_SECURE_SETTINGS，该权限仅系统应用可用。


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |
| value | string | 是 | 数据项值。取值范围随业务变动。 |
| domainName | string | 是 | 指定要设置的域名。          - domainName为domainName.DEVICE_SHARED,          设备属性共享域。          - domainName为domainName.USER_PROPERTY,          表示为用户属性域。          - domainName为domainName.USER_SECURITY,          表示为用户安全属性域(仅对系统应用开放)。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| boolean | 返回设置数据项的值是否成功的结果。true表示设置成功，false表示设置失败。 |


**错误码**：


以下错误码详细介绍请参考[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 更新数据项亮度的值(该数据项在数据库中已存在，故setValueSync方法将更新该数据项的值)。
// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
let ret = settings.setValueSync(context, settings.display.SCREEN_BRIGHTNESS_STATUS, '100', settings.domainName.DEVICE_SHARED);
```


#### settings.registerKeyObserver11+


registerKeyObserver(context: Context, name: string, domainName: string, observer:AsyncCallback<void>): boolean


用于在指定上下文中注册一个观察者，以便在指定域名中观察指定的数据项。当该数据项的值发生变化时，将调用注册的回调函数。成功注册返回true，否则返回false。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |
| domainName | string | 是 | 指定要设置的域名。          - domainName为domainName.DEVICE_SHARED,          设备属性共享域。          - domainName为domainName.USER_PROPERTY,          表示为用户属性域。          - domainName为domainName.USER_SECURITY,          表示为用户安全属性域(仅对系统应用开放)。 |
| observer | AsyncCallback<void> | 是 | 使用callback方式获取数据项的值。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| boolean | 返回注册观察者是否成功的结果。true表示注册成功，false表示注册失败。 |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
settings.registerKeyObserver(context, settings.display.SCREEN_BRIGHTNESS_STATUS, settings.domainName.DEVICE_SHARED, () => {
  let value:string = settings.getValueSync(context, settings.display.SCREEN_BRIGHTNESS_STATUS, '10');
  console.info(`Promise:value -> ${value}`);
});
```


#### settings.unregisterKeyObserver11+


unregisterKeyObserver(context: Context, name: string, domainName: string): boolean


同步方法，注销指定域名下对指定数据项名称的观察者。


**模型约束**：此接口仅可在Stage模型下使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |
| domainName | string | 是 | 指定要设置的域名。          - domainName为domainName.DEVICE_SHARED,          设备属性共享域。          - domainName为domainName.USER_PROPERTY,          表示为用户属性域。          - domainName为domainName.USER_SECURITY,          表示为用户安全属性域(仅对系统应用开放) |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| boolean | 返回注销指定域名下指定键的监视器是否成功。true表示注销成功，false表示注销失败。 |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
let ret = settings.unregisterKeyObserver(context, settings.display.SCREEN_BRIGHTNESS_STATUS,  settings.domainName.DEVICE_SHARED);
```


#### settings.openNetworkManagerSettings18+


openNetworkManagerSettings(context: Context): Promise<boolean>


打开WLAN设置弹窗。使用Promise异步回调。


**元服务API：** 从API version 18开始，该接口支持在元服务中使用。


**系统能力**：SystemCapability.Applications.Settings.Core


**设备行为差异**：该接口在Phone、PC/2in1、Tablet设备中可正常调用，在其他设备调用不生效。


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| context | Context | 是 | 应用上下文（仅支持UIAbilityContext和ExtensionContext）。          Stage模型的应用Context定义见[Context](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-context)。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| Promise<boolean> | Promise对象。返回true表示操作成功，返回false表示操作失败。 |


**错误码**：


以下错误码详细介绍请参考[设置数据项错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-settings)。


| 错误码ID | 错误信息 |
| --- | --- |
| 14800000 | Parameter error. |
| 14800010 | Original service error. |


**示例**：


```typescript
import { settings } from '@kit.BasicServicesKit';
import { common } from '@kit.AbilityKit';

// 跳转网络管理器设置页面。
// 请在组件内获取context，确保this.getUIContext().getHostContext()返回结果为UIAbilityContext。
const context: Context = this.getUIContext().getHostContext() as common.UIAbilityContext;
settings.openNetworkManagerSettings(context).then((status) => {
  console.info(`callback:return whether settings is open.`);
});
```


#### settings.enableAirplaneMode


enableAirplaneMode(enable: boolean, callback: AsyncCallback<void>): void


启用或禁用飞行模式。使用callback异步回调（暂不支持）。


**系统能力**：SystemCapability.Applications.Settings.Core


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| enable | boolean | 是 | 是否开启飞行模式。true表示开启，false表示禁用。 |
| callback | AsyncCallback<void> | 是 | 回调函数。 |


**示例**：


```typescript
let isEnabled :boolean = true;
settings.enableAirplaneMode(isEnabled, (err:Error) => {
    if (err) {
        console.error('Failed to enable AirplaneMode.');
        return;
    }
    console.info('Return true if enable.');
})
```


#### settings.enableAirplaneMode


enableAirplaneMode(enable: boolean): Promise<void>


启用或禁用飞行模式。使用Promise异步回调（暂不支持）。


**系统能力**：SystemCapability.Applications.Settings.Core


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| enable | boolean | 是 | 是否开启飞行模式。true表示开启，false表示禁用。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| Promise<void> | 无返回结果的Promise对象。 |


**示例**：


```typescript
let isEnabled :boolean = true;
settings.enableAirplaneMode(isEnabled).then(() => {
  console.info('Succeeded in enabling AirplaneMode.');
}).catch((err:Error) => {
  console.error(`Failed to enable AirplaneMode. Cause: ${err}`);
})
```


#### settings.canShowFloating


canShowFloating(callback: AsyncCallback<boolean>): void


检查应用是否能够以悬浮窗形式显示。使用callback异步回调（暂不支持）。


**系统能力**：SystemCapability.Applications.Settings.Core


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| callback | AsyncCallback<boolean> | 是 | 回调函数。          返回true，表示应用能够以悬浮窗形式显示。返回false，表示不能。 |


**示例**：


```typescript
settings.canShowFloating((err:Error, status: boolean) => {
  if (err) {
    console.error(`Failed to Checks whether a specified application can show as float window ${err.message} `);
    return;
  }
  console.info('Checks whether a specified application can show as float window.');
});
```


#### settings.canShowFloating


canShowFloating(): Promise<boolean>


检查应用是否能够以悬浮窗形式显示。使用Promise异步回调（暂不支持）。


**系统能力**：SystemCapability.Applications.Settings.Core


**返回值**：


| 类型 | 说明 |
| --- | --- |
| Promise<boolean> | Promise对象。          返回true，表示应用能够以悬浮窗形式显示。返回false，表示不能。 |


**示例**：


```typescript
settings.canShowFloating().then((status:boolean) => {
    console.info('Checks whether a specified application can show as float window.');
});
```


#### settings.getUriSync8+


getUriSync(name: string): string


获取数据项的URI（暂不支持）。


**系统能力**：SystemCapability.Applications.Settings.Core


**参数**：


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| name | string | 是 | 数据项的名称。数据项名称分为以下两种：          - 上述任意一个数据库中已存在的数据项。          - 开发者自行添加的数据项。 |


**返回值**：


| 类型 | 说明 |
| --- | --- |
| string | 数据项的URI。 |


**示例**：


```typescript
// 获取数据项的URI。
let uriVar:string = settings.getUriSync(settings.display.SCREEN_BRIGHTNESS_STATUS);
```

