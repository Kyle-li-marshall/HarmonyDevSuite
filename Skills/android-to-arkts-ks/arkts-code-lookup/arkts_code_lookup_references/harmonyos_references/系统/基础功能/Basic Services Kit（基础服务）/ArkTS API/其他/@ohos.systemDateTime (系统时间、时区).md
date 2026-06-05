# @ohos.systemDateTime (系统时间、时区)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-date-time


本模块主要由系统时间和系统时区功能组成。开发者可以获取系统时间及系统时区。

本模块首批接口从API version 9开始支持。后续版本的新增接口，采用上角标单独标记接口的起始版本。


#### 导入模块


```typescript
import { systemDateTime } from '@kit.BasicServicesKit';
```


#### TimeType10+


定义获取时间的枚举类型。


**系统能力**: SystemCapability.MiscServices.Time


| 名称 | 值 | 说明 |
| --- | --- | --- |
| STARTUP | 0 | 自系统启动以来经过的毫秒数，包括深度睡眠时间。 |
| ACTIVE | 1 | 自系统启动以来经过的毫秒数，不包括深度睡眠时间。 |


#### systemDateTime.getTime10+


getTime(isNanoseconds?: boolean): number


使用同步方式获取自Unix纪元以来到当前系统时间所经过的时间。


**系统能力：** SystemCapability.MiscServices.Time


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| isNanoseconds | boolean | 否 | 返回结果是否为纳秒数。          - true：表示返回结果为纳秒数(ns)。          - false：表示返回结果为毫秒数(ms)。          默认值为false。 |


**返回值：**


| 类型 | 说明 |
| --- | --- |
| number | 自Unix纪元以来到当前系统时间所经过的时间。 |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';

try {
  let time: number = systemDateTime.getTime(true)
} catch(e) {
  let error = e as BusinessError;
  console.error(`Failed to get time. message: ${error.message}, code: ${error.code}`);
}
```


#### systemDateTime.getUptime10+


getUptime(timeType: TimeType, isNanoseconds?: boolean): number


使用同步方式获取自系统启动以来经过的时间。


**系统能力：** SystemCapability.MiscServices.Time


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| timeType | [TimeType](#timetype10) | 是 | 获取时间的类型，仅能为STARTUP或者ACTIVE。 |
| isNanoseconds | boolean | 否 | 返回结果是否为纳秒数。          - true：表示返回结果为纳秒数(ns)。          - false：表示返回结果为毫秒数(ms)。          默认值为false。 |


**返回值：**


| 类型 | 说明 |
| --- | --- |
| number | 自系统启动以来经过的时间。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码说明文档](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)。


| 错误码ID | 错误信息 |
| --- | --- |
| 401 | Parameter error. Possible causes: 1.Mandatory parameters are left unspecified; 2.Incorrect parameter types; 3.Parameter verification          failed.This error code was added due to missing issues. |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';

try {
  let time: number = systemDateTime.getUptime(systemDateTime.TimeType.ACTIVE, false);
} catch(e) {
  let error = e as BusinessError;
  console.error(`Failed to get uptime. message: ${error.message}, code: ${error.code}`);
}
```


#### systemDateTime.getTimezone


getTimezone(callback: AsyncCallback<string>): void


获取系统时区，使用callback异步回调。


**系统能力：** SystemCapability.MiscServices.Time


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| callback | AsyncCallback<string> | 是 | 回调函数，返回系统时区。具体可见[支持的系统时区](#支持的系统时区)。 |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';

try {
  systemDateTime.getTimezone((error: BusinessError, data: string) => {
    if (error) {
      console.error(`Failed to get timezone. message: ${error.message}, code: ${error.code}`);
      return;
    }
    console.info(`Succeeded in get timezone : ${data}`);
  });
} catch(e) {
  let error = e as BusinessError;
  console.error(`Failed to get timezone. message: ${error.message}, code: ${error.code}`);
}
```


#### systemDateTime.getTimezone


getTimezone(): Promise<string>


获取系统时区，使用Promise异步回调。


**系统能力：** SystemCapability.MiscServices.Time


**返回值：**


| 类型 | 说明 |
| --- | --- |
| Promise<string> | Promise对象，返回系统时区。具体可见[支持的系统时区](#支持的系统时区)。 |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';

try {
  systemDateTime.getTimezone().then((data: string) => {
    console.info(`Succeeded in getting timezone: ${data}`);
  }).catch((error: BusinessError) => {
    console.error(`Failed to get timezone. message: ${error.message}, code: ${error.code}`);
  });
} catch(e) {
  let error = e as BusinessError;
  console.error(`Failed to get timezone. message: ${error.message}, code: ${error.code}`);
}
```


#### systemDateTime.getTimezoneSync10+


getTimezoneSync(): string


获取系统时区，使用同步方式。


**系统能力：** SystemCapability.MiscServices.Time


**返回值：**


| 类型 | 说明 |
| --- | --- |
| string | 返回系统时区。具体可见[支持的系统时区](#支持的系统时区)。 |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';

try {
  let timezone: string = systemDateTime.getTimezoneSync();
} catch(e) {
  let error = e as BusinessError;
  console.error(`Failed to get timezone. message: ${error.message}, code: ${error.code}`);
}
```


#### 支持的系统时区


支持的系统时区及各时区与0时区相比的偏移量(单位：h)可见下表。


| 时区 | 偏移量 |
| --- | --- |
| Antarctica/McMurdo | 12 |
| America/Argentina/Buenos_Aires | -3 |
| Australia/Sydney | 10 |
| America/Noronha | -2 |
| America/St_Johns | -3 |
| Africa/Kinshasa | 1 |
| America/Santiago | -3 |
| Asia/Shanghai | 8 |
| Asia/Nicosia | 3 |
| Europe/Berlin | 2 |
| America/Guayaquil | -5 |
| Europe/Madrid | 2 |
| Pacific/Pohnpei | 11 |
| America/Godthab | -2 |
| Asia/Jakarta | 7 |
| Pacific/Tarawa | 12 |
| Asia/Almaty | 6 |
| Pacific/Majuro | 12 |
| Asia/Ulaanbaatar | 8 |
| America/Mexico_City | -5 |
| Asia/Kuala_Lumpur | 8 |
| Pacific/Auckland | 12 |
| Pacific/Tahiti | -10 |
| Pacific/Port_Moresby | 10 |
| Asia/Gaza | 3 |
| Europe/Lisbon | 1 |
| Europe/Moscow | 3 |
| Europe/Kiev | 3 |
| Pacific/Wake | 12 |
| America/New_York | -4 |
| Asia/Tashkent | 5 |


#### systemDateTime.getAutoTimeStatus21+


getAutoTimeStatus(): boolean


获取自动设置时间开关状态，使用同步方式。


**系统能力：** SystemCapability.MiscServices.Time


**返回值：**


| 类型 | 说明 |
| --- | --- |
| boolean | 返回自动设置时间开关状态。          - true：表示自动设置时间开关状态为打开。          - false：表示自动设置时间开关状态为关闭。 |


**错误码：**


以下错误码的详细介绍请参见[时间时区服务错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-time)和[通用错误码说明文档](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)。


| 错误码ID | 错误信息 |
| --- | --- |
| 13000001 | Network connection error or OS error. Possible causes: 1.System memory is insufficient; 2.Calls the underlying system interface failed. |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';

try {
  let status: boolean = systemDateTime.getAutoTimeStatus();
} catch(e) {
  let error = e as BusinessError;
  console.error(`Failed to get autotime status. message: ${error.message}, code: ${error.code}`);
}
```