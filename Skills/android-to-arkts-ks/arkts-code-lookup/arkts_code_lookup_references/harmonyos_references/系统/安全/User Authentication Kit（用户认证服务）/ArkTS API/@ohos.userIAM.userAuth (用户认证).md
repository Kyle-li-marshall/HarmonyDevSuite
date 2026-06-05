# @ohos.userIAM.userAuth (用户认证)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-useriam-userauth


提供用户认证能力，应用于设备解锁、支付、应用登录等场景。

本模块首批接口从API version 6开始支持。后续版本的新增接口，采用上角标单独标记接口的起始版本。


#### 导入模块


```typescript
import { userAuth } from '@kit.UserAuthenticationKit';
```


#### 常量


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 类型 | 值 | 说明 |
| --- | --- | --- | --- |
| MAX_ALLOWABLE_REUSE_DURATION12+ | number | 300000 | 复用解锁认证结果最大有效时长，值为300000毫秒。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| PERMANENT_LOCKOUT_DURATION22+ | number | 0x7fffffff | 永久冻结时间，值为0x7fffffff毫秒。          **元服务API：** 从API version 22开始，该接口支持在元服务中使用。 |


#### AuthLockState22+


认证类型的身份认证冻结状态。


**元服务API：** 从API version 22开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| isLocked | boolean | 否 | 否 | 表示认证是否已被冻结。true表示已冻结；false表示未冻结。 |
| remainingAuthAttempts | number | 否 | 否 | 认证未被冻结时的剩余尝试次数，最大为5次。 |
| lockoutDuration | number | 否 | 否 | 认证被冻结时的剩余冻结时间，单位为毫秒。          当永久冻结时，值为PERMANENT_LOCKOUT_DURATION，需要PIN认证解锁。 |


#### UserAuthTipCode20+


表示身份认证中间状态的枚举。


**元服务API：** 从API version 20开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 值 | 说明 |
| --- | --- | --- |
| COMPARE_FAILURE | 1 | 认证失败。 |
| TIMEOUT | 2 | 认证超时。 |
| TEMPORARILY_LOCKED | 3 | 临时冻结。 |
| PERMANENTLY_LOCKED | 4 | 永久冻结。 |
| WIDGET_LOADED | 5 | 身份认证界面加载完毕。 |
| WIDGET_RELEASED | 6 | 当前的身份认证界面退出，切换其他认证界面或身份认证控件关闭。 |
| COMPARE_FAILURE_WITH_FROZEN | 7 | 认证失败并触发了认证冻结。 |


#### EnrolledState12+


用户注册凭据的状态。


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| credentialDigest | number | 否 | 否 | 注册的凭据摘要，在凭据增加时随机生成。 |
| credentialCount | number | 否 | 否 | 注册的凭据数量。 |


#### ReuseMode12+


复用解锁认证结果的模式。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 值 | 说明 |
| --- | --- | --- |
| AUTH_TYPE_RELEVANT | 1 | 与认证类型相关，只有当设备解锁认证结果在有效时间内，并且设备解锁的认证类型匹配上本次认证指定认证类型之一时，可以复用该结果。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| AUTH_TYPE_IRRELEVANT | 2 | 与认证类型无关，设备解锁认证结果在有效时间内，可以重复使用。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| CALLER_IRRELEVANT_AUTH_TYPE_RELEVANT14+ | 3 | 与认证类型相关，任意身份认证（包括设备解锁）结果在有效时间内，并且身份认证的认证类型匹配上本次认证指定认证类型之一时，可以复用该结果。          **元服务API：** 从API version 14开始，该接口支持在元服务中使用。 |
| CALLER_IRRELEVANT_AUTH_TYPE_IRRELEVANT14+ | 4 | 与认证类型无关，任意身份认证（包括设备解锁）结果在有效时间内，可以重复使用。          **元服务API：** 从API version 14开始，该接口支持在元服务中使用。 |


#### ReuseUnlockResult12+


复用解锁认证结果。

如果身份认证解锁（包括设备解锁）后，在有效时间内凭据发生了变化，身份认证的结果依然可以复用，认证结果中返回当前实际的EnrolledState。若复用认证结果时，之前认证时所使用的身份认证凭据已经被删除，如果删除的是人脸、指纹，则认证结果依然可以复用，只是返回的EnrolledState中credentialCount和credentialDigest均为0；如果删除的是锁屏口令，则此次复用会失败。


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| reuseMode | [ReuseMode](#reusemode12) | 否 | 否 | 复用解锁认证结果的模式。 |
| reuseDuration | number | 否 | 否 | 允许复用解锁认证结果的有效时长，有效时长的值应大于0，最大值为[MAX_ALLOWABLE_REUSE_DURATION](#常量)。 |


#### userAuth.getAuthLockState22+


getAuthLockState(authType: UserAuthType): Promise<AuthLockState>


查询指定认证类型的冻结状态，使用Promise异步回调。


**需要权限：** ohos.permission.ACCESS_BIOMETRIC


**元服务API：** 从API version 22开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| authType | [UserAuthType](#userauthtype8) | 是 | 认证类型。 |


**返回值：**


| 类型 | 说明 |
| --- | --- |
| Promise<[AuthLockState](#authlockstate22)> | Promise对象，当查询成功时，返回值为指定认证类型的身份认证冻结状态。失败时报错。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[用户认证错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-useriam)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 12500002 | General operation error. |
| 12500005 | The authentication type is not supported. |
| 12500008 | The parameter is out of range. |
| 12500010 | The type of credential has not been enrolled. |


**示例：**


```typescript
import { userAuth } from '@kit.UserAuthenticationKit';
import { BusinessError } from '@kit.BasicServicesKit';

let queryType = userAuth.UserAuthType.PIN;
let authLockState : userAuth.AuthLockState = {
  isLocked : false,
  remainingAuthAttempts : 0,
  lockoutDuration : 0
}

userAuth.getAuthLockState(queryType)
  .then((result : userAuth.AuthLockState) => {
    authLockState = result;
    console.info(`get auth lock state success, authLockState is: ${JSON.stringify(authLockState)}`);
  })
  .catch((err : BusinessError) => {
    console.info(`get auth lock state failed, err code is : ${err?.code}, err message is : ${err?.message}`);
  })
```


#### userAuth.getEnrolledState12+


getEnrolledState(authType: UserAuthType): EnrolledState


查询凭据注册的状态，以检测用户注册凭据的变更。


**需要权限：** ohos.permission.ACCESS_BIOMETRIC


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| authType | [UserAuthType](#userauthtype8) | 是 | 认证类型。 |


**返回值：**


| 类型 | 说明 |
| --- | --- |
| [EnrolledState](#enrolledstate12) | 当查询成功时，返回值为用户注册凭据的状态。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[用户认证错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-useriam)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 401 | Parameter error. Possible causes:          1.Mandatory parameters are left unspecified. |
| 12500002 | General operation error. |
| 12500005 | The authentication type is not supported. |
| 12500010 | The type of credential has not been enrolled. |


**示例：**


```typescript
import { userAuth } from '@kit.UserAuthenticationKit';
import { BusinessError } from '@kit.BasicServicesKit';

try {
  let enrolledState = userAuth.getEnrolledState(userAuth.UserAuthType.FACE);
  console.info(`get current enrolled state success, enrolledState = ${JSON.stringify(enrolledState)}`);
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`get current enrolled state failed, Code is ${err?.code}, message is ${err?.message}`);
}
```


#### AuthParam10+


用户认证相关参数。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| challenge | Uint8Array | 否 | 否 | 随机挑战值，可用于防重放攻击。最大长度为32字节，可传Uint8Array([])。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| authType | [UserAuthType](#userauthtype8)[] | 否 | 否 | 认证类型列表，用来指定用户认证界面提供的认证方法。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| authTrustLevel | [AuthTrustLevel](#authtrustlevel8) | 否 | 否 | 期望达到的认证可信等级。典型操作需要的身份认证可信等级，以及身份认证可信等级的划分请参见[认证可信等级划分原则](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/user-authentication-overview#生物认证可信等级划分原则)。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| reuseUnlockResult12+ | [ReuseUnlockResult](#reuseunlockresult12) | 否 | 是 | 表示可以复用解锁认证的结果。默认为不复用。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| skipLockedBiometricAuth20+ | boolean | 否 | 是 | 是否跳过已禁用的认证方式自动切换至其它方式的认证。若无可切换的认证方式则关闭控件，返回认证冻结错误码。          true表示生物认证冻结时，跳过倒计时界面直接切换到其他方式的认证；          false表示不跳过；默认为false。          **元服务API：** 从API version 20开始，该接口支持在元服务中使用。 |


#### WidgetParam10+


用户认证界面配置相关参数。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| title | string | 否 | 否 | 用户认证界面的标题，建议传入认证目的，例如用于支付、登录应用等，不支持传空字串，最大长度为500字符。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| navigationButtonText | string | 否 | 是 | 导航按键的说明文本，最大长度为60字符。在单指纹、单人脸场景下支持，从API 18开始，增加支持人脸+指纹场景。默认为不展示自定义导航按键。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| uiContext18+ | Context | 否 | 是 | 以模应用方式显示身份认证对话框，仅支持在2in1设备上使用，如果没有此参数或其他类型的设备，身份认证对话框将以模系统方式显示。 默认以模系统方式显示身份认证对话框。          **元服务API：** 从API version 18开始，该接口支持在元服务中使用。 |


#### UserAuthResult10+


用户认证结果。认证成功时，返回认证类型和认证成功的令牌信息。


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| result | number | 否 | 否 | 用户认证结果。若成功返回SUCCESS，若失败返回相应错误码，参见[UserAuthResultCode](#userauthresultcode9)。 |
| token | Uint8Array | 否 | 是 | 认证成功时，返回认证成功的令牌信息。最大长度为1024字节。 |
| authType | [UserAuthType](#userauthtype8) | 否 | 是 | 认证成功时，返回认证类型。 |
| enrolledState12+ | [EnrolledState](#enrolledstate12) | 否 | 是 | 认证成功时，返回注册凭据的状态。 |


#### IAuthCallback10+


返回认证结果的回调对象。


#### onResult10+


onResult(result: UserAuthResult): void


回调函数，返回认证结果。认证成功时，可以通过UserAuthResult获取到认证成功的令牌信息。


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| result | [UserAuthResult](#userauthresult10) | 是 | 认证结果。 |


**示例1：**


发起用户认证，采用认证可信等级≥ATL3的锁屏口令认证，获取认证结果。


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

try {
  const rand = cryptoFramework.createRandom();
  const len: number = 16;
  let randData: Uint8Array | null = null;
  let retryCount = 0;
  while(retryCount < 3){
    randData = rand?.generateRandomSync(len)?.data;
    if(randData){
      break;
    }
    retryCount++;
  }
  if(!randData){
    return;
  }
  const authParam: userAuth.AuthParam = {
    challenge: randData,
    authType: [userAuth.UserAuthType.PIN],
    authTrustLevel: userAuth.AuthTrustLevel.ATL3,
  };
  const widgetParam: userAuth.WidgetParam = {
    title: '请输入密码',
  };

  const userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
  console.info('get userAuth instance success');
  // 需要调用UserAuthInstance的start()接口，启动认证后，才能通过onResult获取到认证结果。
  userAuthInstance.on('result', {
    onResult (result) {
      console.info(`userAuthInstance callback result = ${JSON.stringify(result)}`);
    }
  });
  console.info('auth on success');
  userAuthInstance.start();
  console.info('auth start success');
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
}
```


**示例2：**


发起用户认证，采用认证可信等级≥ATL3的锁屏口令+认证类型相关+复用设备解锁最大有效时长认证，获取认证结果。


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

let reuseUnlockResult: userAuth.ReuseUnlockResult = {
  reuseMode: userAuth.ReuseMode.AUTH_TYPE_RELEVANT,
  reuseDuration: userAuth.MAX_ALLOWABLE_REUSE_DURATION,
}
try {
  const rand = cryptoFramework.createRandom();
  const len: number = 16;
  let randData: Uint8Array | null = null;
  let retryCount = 0;
  while(retryCount < 3){
    randData = rand?.generateRandomSync(len)?.data;
    if(randData){
      break;
    }
    retryCount++;
  }
  if(!randData){
    return;
  }
  const authParam: userAuth.AuthParam = {
    challenge: randData,
    authType: [userAuth.UserAuthType.PIN],
    authTrustLevel: userAuth.AuthTrustLevel.ATL3,
    reuseUnlockResult: reuseUnlockResult,
  };
  const widgetParam: userAuth.WidgetParam = {
    title: '请输入密码',
  };
  const userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
  console.info('get userAuth instance success');
  // 需要调用UserAuthInstance的start()接口，启动认证后，才能通过onResult获取到认证结果。
  userAuthInstance.on('result', {
    onResult (result) {
      console.info(`userAuthInstance callback result = ${JSON.stringify(result)}`);
    }
  });
  console.info('auth on success');
  userAuthInstance.start();
  console.info('auth start success');
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
}
```


**示例3：**


发起用户认证，采用认证可信等级≥ATL3的锁屏口令+任意应用认证类型相关+复用任意应用最大有效时长认证，获取认证结果。


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

let reuseUnlockResult: userAuth.ReuseUnlockResult = {
  reuseMode: userAuth.ReuseMode.CALLER_IRRELEVANT_AUTH_TYPE_RELEVANT,
  reuseDuration: userAuth.MAX_ALLOWABLE_REUSE_DURATION,
}
try {
  const rand = cryptoFramework.createRandom();
  const len: number = 16;
  let randData: Uint8Array | null = null;
  let retryCount = 0;
  while(retryCount < 3){
    randData = rand?.generateRandomSync(len)?.data;
    if(randData){
      break;
    }
    retryCount++;
  }
  if(!randData){
    return;
  }
  const authParam: userAuth.AuthParam = {
    challenge: randData,
    authType: [userAuth.UserAuthType.PIN],
    authTrustLevel: userAuth.AuthTrustLevel.ATL3,
    reuseUnlockResult: reuseUnlockResult,
  };
  const widgetParam: userAuth.WidgetParam = {
    title: '请输入密码',
  };
  const userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
  console.info('get userAuth instance success');
  // 需要调用UserAuthInstance的start()接口，启动认证后，才能通过onResult获取到认证结果。
  userAuthInstance.on('result', {
    onResult (result) {
      console.info(`userAuthInstance callback result = ${JSON.stringify(result)}`);
    }
  });
  console.info('auth on success');
  userAuthInstance.start();
  console.info('auth start success');
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
}
```


#### AuthTipInfo20+


用户认证中间状态。


**元服务API：** 从API version 20开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| tipType | [UserAuthType](#userauthtype8) | 否 | 否 | 中间状态对应的认证类型。 |
| tipCode | [UserAuthTipCode](#userauthtipcode20) | 否 | 否 | 中间状态值。 |


#### AuthTipCallback20+


type AuthTipCallback = (authTipInfo: AuthTipInfo) => void


回调函数，返回认证中间状态。


**元服务API：** 从API version 20开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| authTipInfo | [AuthTipInfo](#authtipinfo20) | 是 | 认证中间状态。 |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

try {
  const rand = cryptoFramework.createRandom();
  const len: number = 16;
  let randData: Uint8Array | null = null;
  let retryCount = 0;
  while(retryCount < 3){
    randData = rand?.generateRandomSync(len)?.data;
    if(randData){
      break;
    }
    retryCount++;
  }
  if(!randData){
    return;
  }
  const authParam: userAuth.AuthParam = {
    challenge: randData,
    authType: [userAuth.UserAuthType.PIN],
    authTrustLevel: userAuth.AuthTrustLevel.ATL3,
  };
  const widgetParam: userAuth.WidgetParam = {
    title: '请输入密码',
  };

  const userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
  console.info('get userAuth instance success');
  // 需要调用UserAuthInstance的start()接口，启动认证后，才能通过onAuthTip获取到认证中间状态。
  userAuthInstance.on('authTip', (authTipInfo: userAuth.AuthTipInfo) => {
    console.info(`userAuthInstance callback authTipInfo = ${JSON.stringify(authTipInfo)}`);
  });
  console.info('auth on success');
  userAuthInstance.start();
  console.info('auth start success');
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
}
```


#### UserAuthInstance10+


用于执行用户身份认证，并支持使用统一用户身份认证控件。


使用以下接口前，需先通过[getUserAuthInstance](#userauthgetuserauthinstance10)方法获取UserAuthInstance对象。


#### on10+


on(type: 'result', callback: IAuthCallback): void


订阅用户身份认证的最终结果。通过该接口获取到的是用户在认证控件完成身份认证交互后的最终身份认证结果。认证控件消失前，用户中间的认证失败尝试并不会通过该接口返回。如果需要感知整个认证过程中用户的每一次认证失败尝试，请通过[on('authTip')](#on20)接口订阅。

在PC/2in1设备上，应用如果使用模应用方式发起认证（即配置用户界面参数[widgetParam](#widgetparam10)时传入了有效的uiContext），收到认证结果后，若需弹出其他窗口，应先获取控件弹窗释放的标志消息，通过[on('authTip')](#on20)接口订阅控件释放消息（authTipInfo.tipCode = UserAuthTipCode.WIDGET_RELEASED）。


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| type | 'result' | 是 | 订阅事件类型，表明该事件用来返回认证结果。 |
| callback | [IAuthCallback](#iauthcallback10) | 是 | 认证接口的回调函数，用于返回认证结果。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[用户认证错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-useriam)。


| 错误码ID | 错误信息 |
| --- | --- |
| 401 | Parameter error. Possible causes:          1.Mandatory parameters are left unspecified.          2.Incorrect parameter types.          3.Parameter verification failed. |
| 12500002 | General operation error. |


**示例1：**


以模系统方式进行用户身份认证。


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

try {
  const rand = cryptoFramework.createRandom();
  const len: number = 16;
  let randData: Uint8Array | null = null;
  let retryCount = 0;
  while(retryCount < 3){
    randData = rand?.generateRandomSync(len)?.data;
    if(randData){
      break;
    }
    retryCount++;
  }
  if(!randData){
    return;
  }
  const authParam: userAuth.AuthParam = {
    challenge: randData,
    authType: [userAuth.UserAuthType.PIN],
    authTrustLevel: userAuth.AuthTrustLevel.ATL3,
  };
  const widgetParam: userAuth.WidgetParam = {
    title: '请输入密码',
  };
  const userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
  console.info('get userAuth instance success');
  // 需要调用UserAuthInstance的start()接口，启动认证后，才能通过onResult获取到认证结果。
  userAuthInstance.on('result', {
    onResult (result) {
      console.info(`userAuthInstance callback result = ${JSON.stringify(result)}`);
    }
  });
  console.info('auth on success');
  userAuthInstance.start();
  console.info('auth start success');
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
}
```


**示例2：**


以模应用方式进行用户身份认证。


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

@Entry
@Component
struct Index {
  modelApplicationAuth(): void {
    try {
      const rand = cryptoFramework.createRandom();
      const len: number = 16;
      let randData: Uint8Array | null = null;
      let retryCount = 0;
      while(retryCount < 3){
        randData = rand?.generateRandomSync(len)?.data;
        if(randData){
          break;
        }
        retryCount++;
      }
      if(!randData){
        return;
      }
      const authParam: userAuth.AuthParam = {
        challenge: randData,
        authType: [userAuth.UserAuthType.PIN],
        authTrustLevel: userAuth.AuthTrustLevel.ATL3,
      };
      const uiContext: UIContext = this.getUIContext();
      const context: Context | undefined = uiContext.getHostContext();
      const widgetParam: userAuth.WidgetParam = {
        title: '请输入密码',
        uiContext: context,
      };
      const userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
      console.info('get userAuth instance success');
      // 需要调用UserAuthInstance的start()接口，启动认证后，才能通过onResult获取到认证结果。
      userAuthInstance.on('result', {
        onResult (result) {
          console.info(`userAuthInstance callback result = ${JSON.stringify(result)}`);
        }
      });
      console.info('auth on success');
      userAuthInstance.start();
      console.info('auth start success');
    } catch (error) {
      const err: BusinessError = error as BusinessError;
      console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
    }
  }

  build() {
    Column() {
      Button('start auth')
        .onClick(() => {
          this.modelApplicationAuth();
        })
    }
  }
}
```


#### off10+


off(type: 'result', callback?: IAuthCallback): void


取消订阅用户身份认证的结果。

需要使用已经成功订阅事件的[UserAuthInstance](#userauthinstance10)对象调用该接口进行取消订阅。


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| type | 'result' | 是 | 订阅事件类型，表明该事件用来返回认证结果。 |
| callback | [IAuthCallback](#iauthcallback10) | 否 | 认证接口的回调函数，用于返回认证结果。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[用户认证错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-useriam)。


| 错误码ID | 错误信息 |
| --- | --- |
| 401 | Parameter error. Possible causes:          1.Mandatory parameters are left unspecified.          2.Incorrect parameter types.          3.Parameter verification failed. |
| 12500002 | General operation error. |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

try {
  const rand = cryptoFramework.createRandom();
  const len: number = 16;
  let randData: Uint8Array | null = null;
  let retryCount = 0;
  while(retryCount < 3){
    randData = rand?.generateRandomSync(len)?.data;
    if(randData){
      break;
    }
    retryCount++;
  }
  if(!randData){
    return;
  }
  const authParam: userAuth.AuthParam = {
    challenge: randData,
    authType: [userAuth.UserAuthType.PIN],
    authTrustLevel: userAuth.AuthTrustLevel.ATL3,
  };
  const widgetParam: userAuth.WidgetParam = {
    title: '请输入密码',
  };
  const userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
  console.info('get userAuth instance success');
  userAuthInstance.off('result', {
    onResult (result) {
      console.info(`auth off result = ${JSON.stringify(result)}`);
    }
  });
  console.info('auth off success');
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
}
```


#### start10+


start(): void


开始认证。

每个UserAuthInstance只能进行一次认证，需要再次认证时，必须重新获取UserAuthInstance。


**需要权限：** ohos.permission.ACCESS_BIOMETRIC 或 ohos.permission.USER_AUTH_FROM_BACKGROUND（仅向系统应用开放）


从API 20开始，仅系统应用可以通过申请ohos.permission.USER_AUTH_FROM_BACKGROUND，在后台发起认证。


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**错误码：**


以下错误码的详细介绍请参见[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[用户认证错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-useriam)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. Possible causes:          1.No permission to access biometric.          2.No permission to start authentication from background. |
| 401 | Parameter error. Possible causes:          1.Incorrect parameter types. |
| 12500002 | General operation error. |
| 12500003 | Authentication canceled. |
| 12500005 | The authentication type is not supported. |
| 12500006 | The authentication trust level is not supported. |
| 12500009 | Authentication is locked out. |
| 12500010 | The type of credential has not been enrolled. |
| 12500011 | Switched to the customized authentication process. |
| 12500013 | Operation failed because of PIN expired. |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

try {
  const rand = cryptoFramework.createRandom();
  const len: number = 16;
  let randData: Uint8Array | null = null;
  let retryCount = 0;
  while(retryCount < 3){
    randData = rand?.generateRandomSync(len)?.data;
    if(randData){
      break;
    }
    retryCount++;
  }
  if(!randData){
    return;
  }
  const authParam: userAuth.AuthParam = {
    challenge: randData,
    authType: [userAuth.UserAuthType.PIN],
    authTrustLevel: userAuth.AuthTrustLevel.ATL3,
  };
  const widgetParam: userAuth.WidgetParam = {
    title: '请输入密码',
  };
  const userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
  console.info('get userAuth instance success');
  userAuthInstance.start();
  console.info('auth start success');
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
}
```


#### cancel10+


cancel(): void


取消认证。

此时UserAuthInstance必须是正在进行认证的对象。


**需要权限：** ohos.permission.ACCESS_BIOMETRIC


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**错误码：**


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 401 | Parameter error. Possible causes:          1.Incorrect parameter types. |
| 12500002 | General operation error. |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

try {
  const rand = cryptoFramework.createRandom();
  const len: number = 16;
  let randData: Uint8Array | null = null;
  let retryCount = 0;
  while(retryCount < 3){
    randData = rand?.generateRandomSync(len)?.data;
    if(randData){
      break;
    }
    retryCount++;
  }
  if(!randData){
    return;
  }
  const authParam : userAuth.AuthParam = {
    challenge: randData,
    authType: [userAuth.UserAuthType.PIN],
    authTrustLevel: userAuth.AuthTrustLevel.ATL3,
  };
  const widgetParam: userAuth.WidgetParam = {
    title: '请输入密码',
  };
  const userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
  console.info('get userAuth instance success');
  // 需要调用UserAuthInstance的start()接口，启动认证后，才能调用cancel()接口。
  userAuthInstance.start();
  console.info('auth start success');
  userAuthInstance.cancel();
  console.info('auth cancel success');
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
}
```


#### on20+


on(type: 'authTip', callback: AuthTipCallback): void


订阅身份认证过程中的提示信息。通过该接口可以获取到认证过程中控件的拉起和退出提示，以及认证过程中用户的每一次认证失败尝试。使用callback异步回调。

在PC/2in1设备上，应用如果使用模应用方式发起认证（即配置用户界面参数[widgetParam](#widgetparam10)时传入了有效的uiContext），收到认证结果后，若需弹出其他窗口，应先获取控件弹窗释放的标志消息，通过[on('authTip')](#on20)接口订阅控件释放消息（authTipInfo.tipCode = UserAuthTipCode.WIDGET_RELEASED）。


**元服务API：** 从API version 20开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| type | string | 是 | 订阅事件类型，支持的事件为'authTip'，当[start()](#start10)调用完成，发起身份认证，触发该事件。 |
| callback | [AuthTipCallback](#authtipcallback20) | 是 | 认证接口的回调函数，用于返回认证中间状态。 |


**错误码：**


以下错误码的详细介绍请参见[用户认证错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-useriam)。


| 错误码ID | 错误信息 |
| --- | --- |
| 12500002 | General operation error. |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

try {
  const rand = cryptoFramework.createRandom();
  const len: number = 16;
  let randData: Uint8Array | null = null;
  let retryCount = 0;
  while(retryCount < 3){
    randData = rand?.generateRandomSync(len)?.data;
    if(randData){
      break;
    }
    retryCount++;
  }
  if(!randData){
    return;
  }
  const authParam: userAuth.AuthParam = {
    challenge: randData,
    authType: [userAuth.UserAuthType.PIN],
    authTrustLevel: userAuth.AuthTrustLevel.ATL3,
  };
  const widgetParam: userAuth.WidgetParam = {
    title: '请输入密码',
  };
  const userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
  console.info('get userAuth instance success');
  // 需要调用UserAuthInstance的start()接口，启动认证后，才能通过onAuthTip获取到认证中间状态。
  userAuthInstance.on('authTip', (authTipInfo: userAuth.AuthTipInfo) => {
    console.info(`userAuthInstance callback authTipInfo = ${JSON.stringify(authTipInfo)}`);
  });
  console.info('auth on success');
  userAuthInstance.start();
  console.info('auth start success');
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
}
```


#### off20+


off(type: 'authTip', callback?: AuthTipCallback): void


取消订阅用户身份认证中间状态。

需要使用已经成功订阅事件的[UserAuthInstance](#userauthinstance10)对象调用该接口进行取消订阅。


**元服务API：** 从API version 20开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| type | string | 是 | 取消订阅的事件类型，支持的事件为'authTip'，当[start()](#start10)调用完成，发起身份认证并调用[on()](#on20)订阅该事件后，调用该方法可取消订阅，不会再触发该事件。 |
| callback | [AuthTipCallback](#authtipcallback20) | 否 | 认证接口的回调函数，用于返回认证中间状态。 当不传该参数时默认值为调用[on()](#on20)接口时传递的参数值。 |


**错误码：**


以下错误码的详细介绍请参见[用户认证错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-useriam)。


| 错误码ID | 错误信息 |
| --- | --- |
| 12500002 | General operation error. |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

try {
  const rand = cryptoFramework.createRandom();
  const len: number = 16;
  let randData: Uint8Array | null = null;
  let retryCount = 0;
  while(retryCount < 3){
    randData = rand?.generateRandomSync(len)?.data;
    if(randData){
      break;
    }
    retryCount++;
  }
  if(!randData){
    return;
  }
  const authParam: userAuth.AuthParam = {
    challenge: randData,
    authType: [userAuth.UserAuthType.PIN],
    authTrustLevel: userAuth.AuthTrustLevel.ATL3,
  };
  const widgetParam: userAuth.WidgetParam = {
    title: '请输入密码',
  };
  const userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
  console.info('get userAuth instance success');
  userAuthInstance.off('authTip', (authTipInfo: userAuth.AuthTipInfo) => {
    console.info(`userAuthInstance callback authTipInfo = ${JSON.stringify(authTipInfo)}`);
  });
  console.info('auth off success');
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
}
```


#### userAuth.getUserAuthInstance10+


getUserAuthInstance(authParam: AuthParam, widgetParam: WidgetParam): UserAuthInstance


获取[UserAuthInstance](#userauthinstance10)对象，执行用户身份认证，并支持使用统一用户身份认证控件。

每个UserAuthInstance只能进行一次认证，需要再次认证时，必须重新获取UserAuthInstance。


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| authParam | [AuthParam](#authparam10) | 是 | 用户认证相关参数。 |
| widgetParam | [WidgetParam](#widgetparam10) | 是 | 用户认证界面配置相关参数。 |


**返回值：**


| 类型 | 说明 |
| --- | --- |
| [UserAuthInstance](#userauthinstance10) | 支持用户界面的认证器对象。 |


**错误码：**


以下错误码的详细介绍请参见[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[用户认证错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-useriam)。


| 错误码ID | 错误信息 |
| --- | --- |
| 401 | Parameter error. Possible causes:          1.Mandatory parameters are left unspecified.          2.Incorrect parameter types.          3.Parameter verification failed. |
| 12500002 | General operation error. |
| 12500005 | The authentication type is not supported. |
| 12500006 | The authentication trust level is not supported. |


**示例：**


```typescript
import { BusinessError } from '@kit.BasicServicesKit';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { userAuth } from '@kit.UserAuthenticationKit';

try {
  const rand = cryptoFramework.createRandom();
  const len: number = 16;
  let randData: Uint8Array | null = null;
  let retryCount = 0;
  while(retryCount < 3){
    randData = rand?.generateRandomSync(len)?.data;
    if(randData){
      break;
    }
    retryCount++;
  }
  if(!randData){
    return;
  }
  const authParam: userAuth.AuthParam = {
    challenge: randData,
    authType: [userAuth.UserAuthType.PIN],
    authTrustLevel: userAuth.AuthTrustLevel.ATL3,
  };
  const widgetParam: userAuth.WidgetParam = {
    title: '请输入密码',
  };
  let userAuthInstance = userAuth.getUserAuthInstance(authParam, widgetParam);
  console.info('get userAuth instance success');
} catch (error) {
  const err: BusinessError = error as BusinessError;
  console.error(`auth catch error. Code is ${err?.code}, message is ${err?.message}`);
}
```


#### userAuth.getAvailableStatus9+


getAvailableStatus(authType : UserAuthType, authTrustLevel : AuthTrustLevel): void


查询指定类型和等级的认证能力是否支持。


**需要权限：** ohos.permission.ACCESS_BIOMETRIC


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


**参数：**


| 参数名 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| authType | [UserAuthType](#userauthtype8) | 是 | 认证类型。从 API version 11 开始支持PIN查询。 |
| authTrustLevel | [AuthTrustLevel](#authtrustlevel8) | 是 | 认证信任等级。 |

如果未注册对应执行器，系统不支持该认证能力，需返回12500005。


如果已注册对应执行器，功能未禁用，但认证安全等级低于业务指定时，需返回12500006。


如果已注册对应执行器，功能未禁用，但用户未注册凭据时，需返回12500010。


如果已注册对应执行器，功能未禁用，但密码过期时，需返回12500013。

若用户注册的锁屏口令是4位PIN时，其认证可信等级为ATL3，调用该接口查询是否支持ATL4级别的密码认证时，需返回12500010。


**错误码：**


以下错误码的详细介绍请参见[通用错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-universal)和[用户认证错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-useriam)。


| 错误码ID | 错误信息 |
| --- | --- |
| 201 | Permission denied. |
| 401 | Parameter error. Possible causes:          1.Mandatory parameters are left unspecified. |
| 12500002 | General operation error. |
| 12500005 | The authentication type is not supported. |
| 12500006 | The authentication trust level is not supported. |
| 12500010 | The type of credential has not been enrolled. |
| 12500013 | Operation failed because of PIN expired. |


**示例：**


```typescript
import { userAuth } from '@kit.UserAuthenticationKit';

try {
  userAuth.getAvailableStatus(userAuth.UserAuthType.FACE, userAuth.AuthTrustLevel.ATL3);
  console.info('current auth trust level is supported');
} catch (error) {
  console.error(`current auth trust level is not supported, error = ${error}`);
}
```


#### UserAuthResultCode9+


表示返回码的枚举。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 值 | 说明 |
| --- | --- | --- |
| SUCCESS | 12500000 | 执行成功。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| FAIL | 12500001 | 认证失败。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| GENERAL_ERROR | 12500002 | 操作通用错误。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| CANCELED | 12500003 | 认证取消。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| TIMEOUT | 12500004 | 认证超时。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| TYPE_NOT_SUPPORT | 12500005 | 认证类型不支持。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| TRUST_LEVEL_NOT_SUPPORT | 12500006 | 认证等级不支持。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| BUSY | 12500007 | 系统繁忙。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| INVALID_PARAMETERS20+ | 12500008 | 参数校验失败。          **元服务API：** 从API version 20开始，该接口支持在元服务中使用。 |
| LOCKED | 12500009 | 认证器已锁定。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| NOT_ENROLLED | 12500010 | 用户未录入指定的系统身份认证凭据。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| CANCELED_FROM_WIDGET10+ | 12500011 | 用户取消了系统认证方式，选择应用自定义认证。需调用者拉起自定义认证界面。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |
| PIN_EXPIRED12+ | 12500013 | 当前的认证操作执行失败。返回这个错误码，表示系统锁屏口令过期。          **元服务API：** 从API version 12开始，该接口支持在元服务中使用。 |


#### UserAuthType8+


表示身份认证的凭据类型枚举。


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 值 | 说明 |
| --- | --- | --- |
| PIN10+ | 1 | 口令认证。 |
| FACE | 2 | 人脸认证。 |
| FINGERPRINT | 4 | 指纹认证。 |


#### AuthTrustLevel8+


表示认证结果的信任等级枚举。


典型场景及举例可参考[认证可信等级划分原则](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/user-authentication-overview#生物认证可信等级划分原则)。


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.UserIAM.UserAuth.Core


| 名称 | 值 | 说明 |
| --- | --- | --- |
| ATL1 | 10000 | 认证结果的信任等级级别1，表示该认证方案能够识别用户个体，具备一定的活体检测能力。适用于业务风控、一般个人数据查询等场景。 |
| ATL2 | 20000 | 认证结果的信任等级级别2，表示该认证方案能够精确识别用户个体，具备一定的活体检测能力。适用于维持设备解锁状态、应用登录等场景。 |
| ATL3 | 30000 | 认证结果的信任等级级别3，表示该认证方案能够精确识别用户个体，具备较强的活体检测能力。适用于设备解锁等场景。 |
| ATL4 | 40000 | 认证结果的信任等级级别4，表示该认证方案能够高精度的识别用户个体，具备很强的活体检测能力。适用于小额支付等场景。 |

