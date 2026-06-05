# tagSession (标准NFC-Tag TagSession)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-tagsession


本模块是对NFC TagSession的使用说明。

本模块首批接口从API version 7开始支持。后续版本的新增接口，采用上角标单独标记接口的起始版本。

导入tag模块编辑器报错，在某个具体设备型号上能力可能超出工程默认设备定义的能力集范围，如需要使用此部分能力需额外配置自定义syscap，参考[syscap开发指南](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/syscap#syscap开发指导)。


#### 导入模块**


```typescript
import { tag } from '@kit.ConnectivityKit';
```


#### TagSession


TagSession是所有[nfcTag技术类型](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-nfctech)的基类， 提供建立连接和发送数据等共同接口。


需要通过其子类来访问以下接口。在下面的示例中 统一用 getXXX()表示获取子类实例的方法。


具体使用时,请根据实际采用的nfcTag技术，选择对应的方法，具体请参见[nfcTag](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-nfctag)文档。


#### connect9+


connect(): void;


和标签建立连接。在从标签读取数据或将数据写入标签之前，必须调用此方法。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.NFC.Tag


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**错误码：**


以下错误码的详细介绍请参见[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 801 | Capability not supported. |
| 3100201 | The tag running state is abnormal in the service. |


**示例：**


```typescript
import { tag } from '@kit.ConnectivityKit';

// 参考 @ohos.nfc.tag（标准NFC-Tag）中 tag.TagInfo 接口，tagInfo是nfc服务在分派标签时给出的对象
// getXXX，可以是getIsoDep、getNdef、getMifareClassic...

try {
    tag.getIsoDep(tagInfo).connect();
    console.info("tag connect success");
} catch (businessError) {
    console.error("tag connect businessError: " + businessError);
}
```


#### resetConnection()9+


resetConnection(): void


重置与标签的连接。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.NFC.Tag


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**错误码：**


以下错误码的详细介绍请参见[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 801 | Capability not supported. |
| 3100201 | The tag running state is abnormal in the service. |


**示例：**


```typescript
import { tag } from '@kit.ConnectivityKit';

// 参考 @ohos.nfc.tag（标准NFC-Tag）中 tag.TagInfo 接口，tagInfo是nfc服务在分派标签时给出的对象
// getXXX，可以是getIsoDep、getNdef、getMifareClassic...

try {
    tag.getIsoDep(tagInfo).resetConnection();
    console.info("tag resetConnection success");
} catch (businessError) {
    console.error("tag resetConnection businessError: " + businessError);
}
```


#### isConnected9+


isConnected(): boolean


检查是否已与标签建立连接。如果返回未连接，则需要先调用[tagSession.connect](#connect9)建立连接。


**系统能力：** SystemCapability.Communication.NFC.Tag


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**返回值：**


| **类型** | **说明** |
| --- | --- |
| boolean | 已建立连接返回 true，未建立连接返回false。 |


**错误码：**


以下错误码的详细介绍请参见[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 801 | Capability not supported. |


**示例：**


```typescript
import { tag } from '@kit.ConnectivityKit';

// 参考 @ohos.nfc.tag（标准NFC-Tag）中 tag.TagInfo 接口，tagInfo是nfc服务在分派标签时给出的对象
// getXXX，可以是getIsoDep、getNdef、getMifareClassic...

try {
    let isConnected = tag.getIsoDep(tagInfo).isConnected();
    console.info("tag isConnected = " + isConnected);
} catch (businessError) {
    console.error("tag isConnected businessError: " + businessError);
}
```


#### getMaxTransmitSize9+


getMaxTransmitSize(): number


查询可以发送到标签的最大数据长度。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.NFC.Tag


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**返回值：**


| **类型** | **说明** |
| --- | --- |
| number | 可以发送到标签的最大数据长度，非负数。 |


**错误码：**


以下错误码的详细介绍请参见[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 801 | Capability not supported. |
| 3100201 | The tag running state is abnormal in the service. |


**示例：**


```typescript
import { tag } from '@kit.ConnectivityKit';

// 参考 @ohos.nfc.tag（标准NFC-Tag）中 tag.TagInfo 接口，tagInfo是nfc服务在分派标签时给出的对象
// getXXX，可以是getIsoDep、getNdef、getMifareClassic...

try {
    let maxTransmitSize = tag.getIsoDep(tagInfo).getMaxTransmitSize();
    console.info("tag maxTransmitSize = " + maxTransmitSize);
} catch (businessError) {
    console.error("tag getMaxTransmitSize businessError: " + businessError);
}
```


#### getTimeout9+


getTimeout(): number


查询发送数据到Tag的等待超时时间，单位是毫秒。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.NFC.Tag


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**返回值：**


| **类型** | **说明** |
| --- | --- |
| number | 发送数据到Tag的等待超时时间，单位是毫秒，非负数。 |


**错误码：**


以下错误码的详细介绍请参见[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 801 | Capability not supported. |
| 3100201 | The tag running state is abnormal in the service. |


**示例：**


```typescript
import { tag } from '@kit.ConnectivityKit';

// 参考 @ohos.nfc.tag（标准NFC-Tag）中 tag.TagInfo 接口，tagInfo是nfc服务在分派标签时给出的对象
// getXXX，可以是getIsoDep、getNdef、getMifareClassic...

try {
    let timeout = tag.getIsoDep(tagInfo).getTimeout();
    console.info("tag timeout = " + timeout);
} catch (businessError) {
    console.error("tag getTimeout businessError: " + businessError);
}
```


#### setTimeout9+


setTimeout(timeout: number): void


设置发送数据到Tag的等待超时时间，单位是毫秒。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.NFC.Tag


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| timeout | number | 是 | 超时时间，单位毫秒，非负值。 |


**错误码：**


以下错误码的详细介绍请参见[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 401 | The parameter check failed. Possible causes:  1. Mandatory parameters are left unspecified. 2. Incorrect parameters types. 3. Parameter verification failed. |
| 801 | Capability not supported. |
| 3100201 | The tag running state is abnormal in the service. |


**示例：**


```typescript
import { tag } from '@kit.ConnectivityKit';

// 参考 @ohos.nfc.tag（标准NFC-Tag）中 tag.TagInfo 接口，tagInfo是nfc服务在分派标签时给出的对象
// getXXX，可以是getIsoDep、getNdef、getMifareClassic...

let timeoutMs = 700;  // 修改为预期的超时时间
try {
    tag.getIsoDep(tagInfo).setTimeout(timeoutMs);
    console.info("tag setTimeout success");
} catch (businessError) {
    console.error("tag setTimeout businessError: " + businessError);
}
```


#### transmit9+


transmit(data: number[]): Promise<number[]>


发送指令到Tag上。使用Promise异步回调。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.NFC.Tag


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| data | number[] | 是 | 要发送的指令。每个number十六进制表示，范围是0x00~0xFF。 |


**返回值：**


| **类型** | **说明** |
| --- | --- |
| Promise<number[]> | Promise对象，返回对端Tag对指令的响应数据，每个number十六进制表示，范围是0x00~0xFF。 |


**错误码：**


以下错误码的详细介绍请参见[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 401 | The parameter check failed. Possible causes:  1. Mandatory parameters are left unspecified. 2. Incorrect parameters types. 3. Parameter verification failed. |
| 801 | Capability not supported. |
| 3100201 | The tag running state is abnormal in the service. |
| 3100204 | The tag I/O operation failed. |


**示例：**


```typescript
import { tag } from '@kit.ConnectivityKit';
import { BusinessError } from '@kit.BasicServicesKit';

// 参考 @ohos.nfc.tag（标准NFC-Tag）中 tag.TagInfo 接口，tagInfo是nfc服务在分派标签时给出的对象
// getXXX，可以是getIsoDep、getNdef、getMifareClassic...

function tagSessionDemo() {
// 如果没有连接，请先连接tag
    try {
        if (!tag.getIsoDep(tagInfo).isConnected()) {
            tag.getIsoDep(tagInfo).connect();
        }
    } catch (businessError) {
        console.error("tag connect businessError: " + businessError);
        return;
    }

    let cmdData = [0x01, 0x02, 0x03, 0x04]; // 更改为正确的 data
    try {
    tag.getIsoDep(tagInfo).transmit(cmdData).then((response) => {
        console.info("tagSession transmit Promise response: " + response);
    }).catch((err : BusinessError)=> {
        console.error("tagSession transmit Promise err: " + err);
    });
    } catch (businessError) {
        console.error("tag transmit businessError: " + businessError);
        return;
    }
}
```


#### transmit9+


transmit(data: number[], callback: AsyncCallback<number[]>): void


发送指令到Tag上。使用callback异步回调。


**需要权限：** ohos.permission.NFC_TAG


**系统能力：** SystemCapability.Communication.NFC.Tag


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| data | number[] | 是 | 要发送的指令。每个number十六进制表示，范围是0x00~0xFF。 |
| callback | AsyncCallback<number[]> | 是 | 回调函数，返回响应数据。每个number十六进制表示，范围是0x00~0xFF。 |


**错误码：**


以下错误码的详细介绍请参见[NFC错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-nfc)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 401 | The parameter check failed. Possible causes:  1. Mandatory parameters are left unspecified. 2. Incorrect parameters types. 3. Parameter verification failed. |
| 801 | Capability not supported. |
| 3100201 | The tag running state is abnormal in the service. |
| 3100204 | The tag I/O operation failed.. |


**示例：**


```typescript
import { tag } from '@kit.ConnectivityKit';

// 参考 @ohos.nfc.tag（标准NFC-Tag）中 tag.TagInfo 接口，tagInfo是nfc服务在分派标签时给出的对象
// getXXX，可以是getIsoDep、getNdef、getMifareClassic...

function tagSessionDemo() {
    // 如果没有连接，请先连接tag
    try {
        if (!tag.getIsoDep(tagInfo).isConnected()) {
            tag.getIsoDep(tagInfo).connect();
        }
    } catch (businessError) {
        console.error("tag connect businessError: " + businessError);
        return;
    }

    let cmdData = [0x01, 0x02, 0x03, 0x04]; // 更改为正确的 data
    try {
        tag.getIsoDep(tagInfo).transmit(cmdData, (err, response)=> {
            if (err) {
                console.error("tagSession transmit AsyncCallback err: " + err);
            } else {
                console.info("tagSession transmit AsyncCallback response: " + response);
            }
        });
    } catch (businessError) {
        console.error("tag transmit businessError: " + businessError);
        return;
    }
}
```