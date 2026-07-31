# Android→HarmonyOS 能力映射表

Android非UI核心能力→HarmonyOS对照。同名同概念已跳过，只列API名不同或行为差异的关键映射。7项找不到的能力标注[待查]。

## 一、应用架构与生命周期

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| Activity | UIAbility + Navigation页面 | 一个UIAbility内用Navigation管理多页面 |
| Service | BackgroundTask / LongTask | TaskPool LongTask或后台任务 |
| BroadcastReceiver | CommonEvent | emitter.subscribe |
| ContentProvider | DataShare / [待查] | DataShare对应公开数据共享；AppDataShare vs ContentProvider[待查] |
| Application | UIAbilityContext | 应用级上下文 |
| Fragment | NavDestination | Navigation子页面 |
| ViewModel (Jetpack) | @ObservedV2/@Trace ViewModel类 | MVVM ViewModel |
| LiveData | @Trace + @Monitor | 可观察属性+监听 |
| LifecycleOwner | 组件生命周期装饰器 | @ComponentAppear/@ComponentDisappear |
| Process | 多HAP/多UIAbility | 进程模型不同 |
| Task/Affinity | Mission | 任务管理模型 |

## 二、路由与导航

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| Intent (显式) | NavPathStack.pushPathByName | 组件导航跳转 |
| Intent (隐式) | CommonEvent / router_map.json | 隐式跳转用路由表 |
| startActivityForResult | pushPathByName + onResult回调 | 带返回结果跳转 |
| onBackPressed | onBackPress / NavPathStack.pop | 返回处理 |
| deepLink | router_map.json + module.json5 | 路由表配置 |
| NavGraph (Jetpack) | NavPathStack + router_map.json | 声明式路由 |
| PendingIntent | 无直接映射 | 用emitter或定时任务替代 |

## 三、数据存储

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| SharedPreferences | Preferences | KV轻量存储 |
| SQLite / Room | relationalStore / [待查] | relationalStore对应RDB；Room迁移模式[待查] |
| ContentValues | ValuesBucket | RDB操作数据容器 |
| Cursor | ResultSet | RDB查询结果 |
| File (内部存储) | context.filesDir | 应用私有文件 |
| File (外部存储) | context.cacheDir / distributedDir | 区分缓存和分布式 |
| DataStore (Jetpack) | PersistenceV2 | 持久化状态 |
| DataShare | DataShare | 跨应用数据共享 |

## 四、网络与通信

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| HttpURLConnection | @kit.NetworkKit http | HTTP请求 |
| OkHttp | @kit.NetworkKit http | 官方HTTP模块 |
| Retrofit | [待查] | Retrofit架构迁移模式[待查] |
| WebView网络请求 | @kit.NetworkKit | Web组件外网络 |
| Socket | @kit.NetworkKit socket | TCP/UDP |
| WebSocket | @kit.NetworkKit websocket | WebSocket |
| BluetoothAdapter | @kit.ConnectivityKit bluetooth | BLE/经典蓝牙 |
| WifiManager | @kit.ConnectivityKit wifi | WiFi管理 |
| NetworkInfo | @kit.NetworkKit connection | 网络状态监听 |
| TelephonyManager | @kit.TelephonyKit | 电话/SIM |
| NFCAdapter | @kit.ConnectivityKit nfc | NFC |

## 五、并发与异步

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| Thread / Runnable | TaskPool / Worker | TaskPool推荐大多数场景 |
| Handler + Looper | TaskPool回调 / emitter | 异步消息 |
| AsyncTask (废弃) | TaskPool.execute | 直接替代 |
| Coroutine (Kotlin) | async/await / Promise | 异步并发 |
| RxJava | [待查] | RxJava→ArkTS响应式模式[待查] |
| ExecutorService | TaskPool | 自动线程池管理 |
| Future | TaskPool.Task | 异步结果 |
| CountDownLatch | [待查] | 无直接映射，可用Promise.all替代 |
| Semaphore | ArkTS AsyncLock (API12+) | 并发锁 |
| ThreadPoolExecutor | TaskPool自动管理 | 无需手动配置 |

## 六、状态管理对比

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| ViewModel+LiveData | @ObservedV2+@Trace+@Monitor | V2状态管理 |
| StateFlow/SharedFlow | @Trace + AppStorageV2 | 可观察+全局 |
| DataBinding | @Param/@Event双向绑定 | V2声明式绑定 |
| SavedStateHandle | PersistenceV2.connect | 持久化恢复 |
| onSaveInstanceState | PersistenceV2 | 页面状态持久化 |
| ObservableField | @Trace | 属性级观测 |

## 七、权限与安全

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| Manifest权限声明 | module.json5 requestPermissions | 权限声明 |
| runtime permission | abilityAccessCtrl.requestPermissionsFromUser | 动态授权 |
| PackageManager | bundleManager | 包信息查询 |
| KeyStore / Keystore | @kit.CryptoArchitectureKit | 密钥存储 |
| BiometricPrompt | @kit.CryptoArchitectureKit biometric | 生物识别 |
| fingerprint | @kit.CryptoArchitectureKit | 指纹 |

## 八、多媒体

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| CameraX/Camera2 | @kit.CameraKit camera | 相机 |
| MediaPlayer | @kit.MediaKit avPlayer / soundPool | 音频播放 |
| ExoPlayer | @kit.MediaKit avPlayer | 视频播放 |
| MediaRecorder | @kit.MediaKit avRecorder | 音视频录制 |
| Bitmap / Drawable | PixelMap | 图片处理 |
| Glide / Coil | @kit.ImageKit / PixelMap | 图片加载框架 |
| NotificationCompat | @kit.NotificationKit reminderAgentManager | 通知 |
| AudioManager | @kit.AudioKit audioVolumeManager | 音量管理 |

## 九、位置与地图

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| LocationManager | @kit.LocationKit geoLocationManager | 定位 |
| FusedLocationProvider | @kit.LocationKit fusedLocationProvider | 高精度定位 |
| Geocoder | @kit.LocationKit geoAddressManager | 地理编码 |
| Google Maps | MapComponent | 华为地图组件 |
| Google Maps SDK | @kit.MapKit map | 华为Map Kit |

## 十、设备与传感器

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| SensorManager | @kit.SensorKit sensor | 传感器 |
| Vibrator | @kit.SensorKit vibrator | 振动 |
| BatteryManager | @kit.BasicServicesKit batteryInfo | 电池信息 |
| WindowManager | @kit.ArkUI window | 窗口管理 |
| DisplayManager | @kit.ArkUI display | 屏幕信息 |
| ClipboardManager | @kit.ArkUI pasteboard | 剪贴板 |
| InputMethodManager | @kit.ArkUI inputMethod | 键盘管理 |

## 十一、项目构建与包管理

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| Gradle | hvigorw | 构建工具 |
| build.gradle | build-profile.json5 + hvigorfile.ts | 构建配置 |
| AndroidManifest.xml | module.json5 / app.json5 | 模块配置 |
| AAR | HAR | 静态共享包 |
| APK | HAP | 安装包 |
| Multi-APK | App Pack (.app) / [待查] | 多模块项目结构[待查] |
| Maven / Google Maven | ohpm / [待查] | ohpm三方库发现机制[待查] |
| ProGuard | source-obfuscation / bytecode-obfuscation | 代码混淆 |
| module.json5完整结构 | [待查] | 完整配置参考[待查] |

## 十二、测试与调试

| Android | HarmonyOS | 说明 |
|---------|----------|------|
| JUnit | JsUnit | 单元测试 |
| Espresso | UITest | UI测试 |
| AndroidJUnitRunner | 测试框架Runner | |
| Logcat | hilog | 日志输出 |
| LeakCanary | DevEco Profiler | 内存分析 |
| Systrace | DevEco Profiler Trace | 性能追踪 |
| Debug / ADB | hdc | 调试命令行 |

## [待查] 清单

| # | 能力 | 说明 |
|---|------|------|
| 1 | Retrofit网络层架构迁移模式 | Android Retrofit声明式API→HarmonyOS替代方案 |
| 2 | Room/relationalStore迁移模式 | Android Room ORM→HarmonyOS RDB封装模式 |
| 3 | RxJava/Flow→ArkTS响应式模式 | Android响应式编程→ArkTS异步+状态管理替代 |
| 4 | DataShare/AppDataShare vs ContentProvider | ContentProvider完整替代方案对比 |
| 5 | module.json5完整结构参考 | 全字段配置参考文档 |
| 6 | HAP/HSP/APP多模块项目结构 | 多模块应用构建与配置 |
| 7 | ohpm三方库发现机制 | 对应Maven Central的仓库与搜索方式 |