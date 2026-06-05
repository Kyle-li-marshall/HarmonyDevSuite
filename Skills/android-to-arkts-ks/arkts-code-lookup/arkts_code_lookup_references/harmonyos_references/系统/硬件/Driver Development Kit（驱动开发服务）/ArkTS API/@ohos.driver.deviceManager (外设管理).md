# @ohos.driver.deviceManager (外设管理)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-driver-devicemanager


本模块主要提供管理外部设备的相关功能，包括查询设备列表、绑定设备和解除绑定设备。

本模块首批接口从API version 10开始支持。后续版本的新增接口，采用上角标单独标记接口的起始版本。


#### 导入模块


```typescript
import { deviceManager } from '@kit.DriverDevelopmentKit';
```


#### deviceManager.queryDevices


queryDevices(busType?: number): Array<Readonly<Device>>


获取接入主设备的外部设备列表。如果没有设备接入，那么将会返回一个空的列表。


**需要权限：** ohos.permission.ACCESS_EXTENSIONAL_DEVICE_DRIVER


**系统能力：** SystemCapability.Driver.ExternalDevice


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| busType | number | 否 | 设备总线类型，不填则查找所有类型设备。 |


**返回值：**


| 类型 | 说明 |
| --- | --- |
| Array<Readonly<[Device](#device)>> | 设备信息列表。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[驱动错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-devicemanager)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | The permission check failed. |
| 22900001 | ExternalDeviceManager service exception or busType parameter error. |


**示例：**


```typescript
import { deviceManager } from '@kit.DriverDevelopmentKit';

try {
  let devices : Array<deviceManager.Device> = deviceManager.queryDevices(deviceManager.BusType.USB);
  for (let item of devices) {
    let device : deviceManager.USBDevice = item as deviceManager.USBDevice;
    console.info(`Device id is ${device.deviceId}`);
  }
} catch (error) {
  console.error(`Failed to query device. Code is ${error.code}, message is ${error.message}`);
}
```


#### deviceManager.bindDriverWithDeviceId19+


bindDriverWithDeviceId(deviceId: number, onDisconnect: AsyncCallback<number>): Promise<RemoteDeviceDriver>


根据queryDevices()返回的设备信息绑定设备。使用Promise异步回调。


需要调用[deviceManager.queryDevices](#devicemanagerquerydevices)获取设备信息列表。


**需要权限：** ohos.permission.ACCESS_DDK_DRIVERS


**系统能力：** SystemCapability.Driver.ExternalDevice


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| deviceId | number | 是 | 设备ID，通过queryDevices获得。 |
| onDisconnect | AsyncCallback<number> | 是 | 绑定设备断开的回调。 |


**返回值：**


| 类型 | 说明 |
| --- | --- |
| Promise<[RemoteDeviceDriver](#remotedevicedriver11)> | Promise对象，返回RemoteDeviceDriver对象。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[驱动错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-devicemanager)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | The permission check failed. |
| 26300001 | ExternalDeviceManager service exception. |
| 26300002 | The driver service does not allow any client to bind. |


**示例：**


```typescript
import { deviceManager } from '@kit.DriverDevelopmentKit';
import { BusinessError } from '@kit.BasicServicesKit';

try {
  // 12345678为示例deviceId，应用开发时可通过queryDevices查询到相应设备的deviceId作为入参
  deviceManager.bindDriverWithDeviceId(12345678, (error : BusinessError, data : number) => {
    console.error(`Device is disconnected`);
  }).then((data: deviceManager.RemoteDeviceDriver) => {
    console.info(`bindDriverWithDeviceId success, Device_Id is ${data.deviceId}.
    remote is ${data.remote != null ? data.remote.getDescriptor() : "null"}`);
  }, (error: BusinessError) => {
    console.error(`bindDriverWithDeviceId async fail. Code is ${error.code}, message is ${error.message}`);
  });
} catch (error) {
  console.error(`bindDriverWithDeviceId fail. Code is ${error.code}, message is ${error.message}`);
}
```


#### deviceManager.unbindDriverWithDeviceId19+


unbindDriverWithDeviceId(deviceId: number): Promise<number>


解除设备绑定。使用Promise异步回调。


**需要权限**：ohos.permission.ACCESS_DDK_DRIVERS


**系统能力：** SystemCapability.Driver.ExternalDevice


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| deviceId | number | 是 | 设备ID，通过[queryDevices](#devicemanagerquerydevices)获得。 |


**返回值：**


| 类型 | 说明 |
| --- | --- |
| Promise<number> | Promise对象，返回设备ID。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[驱动错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-devicemanager)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | The permission check failed. |
| 26300001 | ExternalDeviceManager service exception. |
| 26300003 | There is no binding relationship. |


**示例：**


```typescript
import { deviceManager } from '@kit.DriverDevelopmentKit';
import { BusinessError } from '@kit.BasicServicesKit';

try {
  // 12345678为示例deviceId，应用开发时可通过queryDevices查询到相应设备的deviceId作为入参
  deviceManager.unbindDriverWithDeviceId(12345678).then((data : number) => {
    console.info(`unbindDriverWithDeviceId success, Device_Id is ${data}.`);
  }, (error : BusinessError) => {
    console.error(`unbindDriverWithDeviceId async fail. Code is ${error.code}, message is ${error.message}`);
  });
} catch (error) {
  console.error(`unbindDriverWithDeviceId fail. Code is ${error.code}, message is ${error.message}`);
}
```


#### Device


外设信息。


**系统能力：** SystemCapability.Driver.ExternalDevice


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| busType | [BusType](#bustype) | 否 | 否 | 总线类型。 |
| deviceId | number | 否 | 否 | 设备ID。 |
| description | string | 否 | 否 | 设备描述。 |


#### USBDevice


USB设备信息，继承自[Device](#device)。


**系统能力：** SystemCapability.Driver.ExternalDevice


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| vendorId | number | 否 | 否 | USB设备Vendor ID。 |
| productId | number | 否 | 否 | USB设备Product ID。 |


#### BusType


设备总线类型。


**系统能力：** SystemCapability.Driver.ExternalDevice


| 名称 | 值 | 说明 |
| --- | --- | --- |
| USB | 1 | USB总线类型。 |


#### RemoteDeviceDriver11+


远程设备驱动。


**系统能力：** SystemCapability.Driver.ExternalDevice


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| deviceId11+ | number | 否 | 否 | 设备ID。 |
| remote11+ | [rpc.IRemoteObject](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-rpc#iremoteobject) | 否 | 否 | 远程驱动程序对象。 |