# Class (ConsoleMessage)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-basic-components-web-consolemessage


Web组件获取控制台信息对象。示例代码参考[onConsole事件](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-basic-components-web-events#onconsole)。

- 该组件首批接口从API version 8开始支持。后续版本如有新增内容，则采用上角标单独标记该内容的起始版本。


- 本Class首批接口从API version 8开始支持。


- 示例效果请以真机运行为准。


#### constructor9+


constructor()


ConsoleMessage的构造函数。


**系统能力：** SystemCapability.Web.Webview.Core


#### getLineNumber


getLineNumber(): number


获取ConsoleMessage的行数。


**系统能力：** SystemCapability.Web.Webview.Core


**返回值：**


| 类型 | 说明 |
| --- | --- |
| number | 返回ConsoleMessage的行数。 |


#### getMessage


getMessage(): string


获取ConsoleMessage的日志信息。


**系统能力：** SystemCapability.Web.Webview.Core


**返回值：**


| 类型 | 说明 |
| --- | --- |
| string | 返回ConsoleMessage的日志信息。 |


#### getMessageLevel


getMessageLevel(): MessageLevel


获取ConsoleMessage的信息级别。


**系统能力：** SystemCapability.Web.Webview.Core


**返回值：**


| 类型 | 说明 |
| --- | --- |
| [MessageLevel](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/arkts-basic-components-web-e#messagelevel) | 返回ConsoleMessage的信息级别。 |


#### getSourceId


getSourceId(): string


获取网页源文件路径和名字。


**系统能力：** SystemCapability.Web.Webview.Core


**返回值：**


| 类型 | 说明 |
| --- | --- |
| string | 返回网页源文件路径和名字。 |