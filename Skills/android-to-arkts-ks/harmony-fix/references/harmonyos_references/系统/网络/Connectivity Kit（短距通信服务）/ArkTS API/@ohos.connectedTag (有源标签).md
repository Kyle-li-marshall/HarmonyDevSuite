# @ohos.connectedTag (有源标签)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-connectedtag


本模块提供有源标签的使用，包括初始化有源标签芯片、读取有源标签内容、写入内容到有源标签等。

本模块首批接口从API version 8开始支持。后续版本的新增接口，采用上角标单独标记接口的起始版本。


#### 导入模块


```typescript
import { connectedTag } from '@kit.ConnectivityKit';
```


#### connectedTag.initialize9+


initialize(): void


初始化有源标签芯片。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.ConnectedTag


**错误码：**


以下错误码的详细介绍请参见[通用错误码说明文档](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 801 | Capability not supported. |
| 3200101 | Connected NFC tag running state is abnormal in service. |


#### connectedTag.uninitialize9+


uninitialize(): void


卸载有源标签芯片资源。


**需要权限:** ohos.permission.NFC_TAG


**系统能力:** SystemCapability.Communication.ConnectedTag


**错误码：**


以下错误码的详细介绍请参见[通用错误码说明文档](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 801 | Capability not supported. |
| 3200101 | Connected NFC tag running state is abnormal in service. |


#### connectedTag.read9+


read(): Promise<number[]>


读取有源标签内容，使用promise方式作为异步方法。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.ConnectedTag


**返回值：**


| **类型** | **说明** |
| --- | --- |
| Promise<number[]> | 返回读取有源标签内容。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码说明文档](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 801 | Capability not supported. |
| 3200101 | Connected NFC tag running state is abnormal in service. |


**示例：**


```typescript
import { connectedTag } from '@kit.ConnectivityKit';
import { BusinessError } from '@kit.BasicServicesKit';

connectedTag.read().then((data) => {
    console.info("connectedTag read Promise data = " + data);
}).catch((err: BusinessError)=> {
    console.error("connectedTag read Promise err: " + err);
});
```


#### connectedTag.read9+


read(callback: AsyncCallback<number[]>): void


读取有源标签内容，使用AsyncCallback方式作为异步方法。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.ConnectedTag


**参数：**


| **参数名** | **类型** | **必填** | **说明** |
| --- | --- | --- | --- |
| callback | AsyncCallback<number[]> | 是 | 读取有源标签内容回调函数。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码说明文档](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 801 | Capability not supported. |
| 3200101 | Connected NFC tag running state is abnormal in service. |


**示例：**


```typescript
import { connectedTag } from '@kit.ConnectivityKit';

connectedTag.read((err, data)=> {
    if (err) {
        console.error("connectedTag read AsyncCallback err: " + err);
    } else {
        console.info("connectedTag read AsyncCallback data: " + data);
    }
});
```


#### connectedTag.write9+


write(data: number[]): Promise<void>


写入内容到有源标签，使用promise方式作为异步方法。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.ConnectedTag


**参数：**


| **参数名** | **类型** | **必填** | **说明** |
| --- | --- | --- | --- |
| data | number[] | 是 | 有源标签内容, 由十六进制数字组成。范围：0x00至0xFF。 |


**返回值：**


| **类型** | **说明** |
| --- | --- |
| Promise<void> | 无返回值。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码说明文档](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 401 | The parameter check failed. Possible causes:          1. Mandatory parameters are left unspecified.          2. Incorrect parameters types.          3. Parameter verification failed. |
| 801 | Capability not supported. |
| 3200101 | Connected NFC tag running state is abnormal in service. |


**示例：**


```typescript
import { connectedTag } from '@kit.ConnectivityKit';
import { BusinessError } from '@kit.BasicServicesKit';

let rawData = [0x01, 0x02, 0x03]; // change it to be correct.
connectedTag.write(rawData).then(() => {
    console.info("connectedTag.writeNdefTag Promise success.");
}).catch((err: BusinessError)=> {
    console.error("connectedTag.writeNdefTag Promise err: " + err);
});
```


#### connectedTag.write9+


write(data: number[], callback: AsyncCallback<void>): void


写入内容到有源标签，使用AsyncCallback方式作为异步方法。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.ConnectedTag


**参数：**


| **参数名** | **类型** | **必填** | **说明** |
| --- | --- | --- | --- |
| data | number[] | 是 | 有源标签内容, 由十六进制数字组成。范围：0x00至0xFF。 |
| callback | AsyncCallback<void> | 是 | 读取有源标签内容回调函数。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码说明文档](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 401 | The parameter check failed. Possible causes:          1. Mandatory parameters are left unspecified.          2. Incorrect parameters types.          3. Parameter verification failed. |
| 801 | Capability not supported. |
| 3200101 | Connected NFC tag running state is abnormal in service. |


**示例：**


```typescript
import { connectedTag } from '@kit.ConnectivityKit';

let rawData = [0x01, 0x02, 0x03]; // change it to be correct.
connectedTag.write(rawData, (err)=> {
    if (err) {
        console.error("connectedTag.writeNdefTag AsyncCallback err: " + err);
    } else {
        console.info("connectedTag.writeNdefTag AsyncCallback success.");
    }
});
```


#### connectedTag.on('notify')


on(type: "notify", callback: Callback<number>): void


注册NFC场强状态事件。


**需要权限**：ohos.permission.NFC_TAG


**系统能力**：SystemCapability.Communication.ConnectedTag


**参数：**


| **参数名** | **类型** | **必填** | **说明** |
| --- | --- | --- | --- |
| type | string | 是 | 固定填"notify"字符串。 |
| callback | Callback<number> | 是 | 状态改变回调函数，返回值参见[NfcRfType](#nfcrftype)。 |


#### connectedTag.off('notify')


off(type: "notify", callback?: Callback<number>): void


取消NFC场强状态事件的注册。


**需要权限**：ohos.permission.NFC_TAG


**系统能力**：SystemCapability.Communication.ConnectedTag


**参数：**


| **参数名** | **类型** | **必填** | **说明** |
| --- | --- | --- | --- |
| type | string | 是 | 固定填"notify"字符串。 |
| callback | Callback<number> | 否 | 状态改变回调函数。如果callback不填，将“去注册”该事件关联的所有回调函数。 |


**示例：**


```typescript
import { connectedTag } from '@kit.ConnectivityKit';

function nfcStatusCb(rfState: connectedTag.NfcRfType) {
    console.info("connectedTag on Callback rfState: ", rfState);
}

// 有源nfc标签的使用流程
async function nfcTagTestOn(): Promise<void> {
    try {
        console.info("connectedTag initialize");
        connectedTag.initialize();
    } catch (error) {
        console.error("initialize error:" + error);
    }
    // 注册回调以接收nfc进离场状态更改通知
    connectedTag.on("notify", nfcStatusCb);
    try {
        let tag = [3, 1, 0];
        console.info("connectedTag write: tag=" + tag);
        await connectedTag.write(tag);
        let data = await connectedTag.read();
        console.info("connectedTag read: data=" + data);
    } catch (error) {
        console.error("connectedTag error: " + error);
    }
}

// 业务退出时，取消注册回调、取消初始化
async function nfcTagTestOff(): Promise<void> {
    // 取消注册回调
    connectedTag.off("notify", nfcStatusCb);
    try {
        console.info("connectedTag uninitialize");
        connectedTag.uninitialize();
    } catch (error) {
        console.error("connectedTag error: " + error);
    }
}

export { nfcTagTestOn, nfcTagTestOff }
```


#### NfcRfType


表示NFC场强状态的枚举。


**系统能力**：SystemCapability.Communication.ConnectedTag


| 名称 | 值 | 说明 |
| --- | --- | --- |
| NFC_RF_LEAVE | 0 | NFC离场事件。 |
| NFC_RF_ENTER | 1 | NFC进场事件。 |