# Interface (AudioManager)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-audiomanager


音频音量和设备管理。


在使用AudioManager的接口之前，需先通过[getAudioManager](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-f#audiogetaudiomanager)获取AudioManager实例。

本模块首批接口从API version 7开始支持。后续版本的新增接口，采用上角标单独标记接口的起始版本。


#### 导入模块


```typescript
import { audio } from '@kit.AudioKit';
```


#### getAudioScene8+


getAudioScene(callback: AsyncCallback<AudioScene>): void


获取音频场景模式。使用callback异步回调。


**系统能力：** SystemCapability.Multimedia.Audio.Communication


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| callback | AsyncCallback<[AudioScene](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-e#audioscene8)> | 是 | 回调函数。当获取音频场景模式成功，err为undefined，data为获取到的音频场景模式；否则为错误对象。 |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';

audioManager.getAudioScene((err: BusinessError, value: audio.AudioScene) => {
  if (err) {
    console.error(`Failed to obtain the audio scene mode. ${err}`);
    return;
  }
  console.info(`Callback invoked to indicate that the audio scene mode is obtained ${value}.`);
});
```


#### getAudioScene8+


getAudioScene(): Promise<AudioScene>


获取音频场景模式。使用Promise异步回调。


**系统能力：** SystemCapability.Multimedia.Audio.Communication


**返回值：**


| 类型 | 说明 |
| --- | --- |
| Promise<[AudioScene](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-e#audioscene8)> | Promise对象，返回音频场景模式。 |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';

audioManager.getAudioScene().then((value: audio.AudioScene) => {
  console.info(`Promise returned to indicate that the audio scene mode is obtained ${value}.`);
}).catch ((err: BusinessError) => {
  console.error(`Failed to obtain the audio scene mode ${err}`);
});
```


#### getAudioSceneSync10+


getAudioSceneSync(): AudioScene


获取音频场景模式。同步返回结果。


**系统能力：** SystemCapability.Multimedia.Audio.Communication


**返回值：**


| 类型 | 说明 |
| --- | --- |
| [AudioScene](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-e#audioscene8) | 音频场景模式。 |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';

try {
  let value: audio.AudioScene = audioManager.getAudioSceneSync();
  console.info(`indicate that the audio scene mode is obtained ${value}.`);
} catch (err) {
  let error = err as BusinessError;
  console.error(`Failed to obtain the audio scene mode ${error}`);
}
```


#### on('audioSceneChange')20+


on(type: 'audioSceneChange', callback: Callback<AudioScene>): void


监听音频场景变化事件。使用callback异步回调。


**系统能力：** SystemCapability.Multimedia.Audio.Communication


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| type | string | 是 | 事件回调类型，支持的事件为'audioSceneChange'，当音频场景模式发生变化时，触发该事件。 |
| callback | Callback<[AudioScene](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-e#audioscene8)> | 是 | 回调函数，返回当前音频场景模式。 |


**示例：**


```typescript
audioManager.on('audioSceneChange', (audioScene: audio.AudioScene) => {
  console.info(`audio scene : ${audioScene}.`);
});
```


#### off('audioSceneChange')20+


off(type: 'audioSceneChange', callback?: Callback<AudioScene>): void


取消监听音频场景变化事件。使用callback异步回调。


**系统能力：** SystemCapability.Multimedia.Audio.Communication


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| type | string | 是 | 事件回调类型，支持的事件为'audioSceneChange'，当取消监听当前音频场景变化事件时，触发该事件。 |
| callback | Callback<[AudioScene](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-e#audioscene8)> | 否 | 回调函数，返回当前音频场景模式。 |


**示例：**


```typescript
// 取消该事件的所有监听。
audioManager.off('audioSceneChange');

// 同一监听事件中，on方法和off方法传入callback参数一致，off方法取消对应on方法订阅的监听。
let audioSceneChangeCallback = (audioScene: audio.AudioScene) => {
  console.info(`audio scene : ${audioScene}.`);
};

audioManager.on('audioSceneChange', audioSceneChangeCallback);

audioManager.off('audioSceneChange', audioSceneChangeCallback);
```


#### getVolumeManager9+


getVolumeManager(): AudioVolumeManager


获取音频音量管理器。


**系统能力：** SystemCapability.Multimedia.Audio.Volume


**返回值：**


| 类型 | 说明 |
| --- | --- |
| [AudioVolumeManager](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-audiovolumemanager) | AudioVolumeManager实例。 |


**示例：**


```typescript
import { audio } from '@kit.AudioKit';

let audioVolumeManager: audio.AudioVolumeManager = audioManager.getVolumeManager();
```


#### getStreamManager9+


getStreamManager(): AudioStreamManager


获取音频流管理器。


**系统能力：** SystemCapability.Multimedia.Audio.Core


**返回值：**


| 类型 | 说明 |
| --- | --- |
| [AudioStreamManager](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-audiostreammanager) | AudioStreamManager实例。 |


**示例：**


```typescript
import { audio } from '@kit.AudioKit';

let audioStreamManager: audio.AudioStreamManager = audioManager.getStreamManager();
```


#### getRoutingManager9+


getRoutingManager(): AudioRoutingManager


获取音频路由管理器。


**系统能力：** SystemCapability.Multimedia.Audio.Device


**返回值：**


| 类型 | 说明 |
| --- | --- |
| [AudioRoutingManager](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-audioroutingmanager) | AudioRoutingManager实例。 |


**示例：**


```typescript
import { audio } from '@kit.AudioKit';

let audioRoutingManager: audio.AudioRoutingManager = audioManager.getRoutingManager();
```


#### getSessionManager12+


getSessionManager(): AudioSessionManager


获取音频会话管理器。


**系统能力：** SystemCapability.Multimedia.Audio.Core


**返回值：**


| 类型 | 说明 |
| --- | --- |
| [AudioSessionManager](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-audiosessionmanager) | AudioSessionManager实例。 |


**示例：**


```typescript
import { audio } from '@kit.AudioKit';

let audioSessionManager: audio.AudioSessionManager = audioManager.getSessionManager();
```


#### getSpatializationManager18+


getSpatializationManager(): AudioSpatializationManager


获取空间音频管理器。


**系统能力：** SystemCapability.Multimedia.Audio.Spatialization


**返回值：**


| 类型 | 说明 |
| --- | --- |
| [AudioSpatializationManager](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-apis-audio-audiospatializationmanager) | AudioSpatializationManager实例。 |


**示例：**


```typescript
import { audio } from '@kit.AudioKit';
let audioSpatializationManager: audio.AudioSpatializationManager = audioManager.getSpatializationManager();
```

