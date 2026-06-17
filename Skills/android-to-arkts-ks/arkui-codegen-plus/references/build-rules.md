# Part A+B: build() 方法限制与结构要求

> **领域**：组件基础 | **何时加载**：需要 build() 写法示例或排查 build() 编译错误时

> SKILL.md 已有精炼规则条目（A1-A8, B1-B3），本文件补充关键写法示例和V2/V1渲染模板。

## A. build() 禁止项速查

| # | 禁止 | 替代 |
|---|------|------|
| A1 | 声明局部变量 | 提升到类属性或aboutToAppear预计算；简单表达式内联 |
| A2 | console.log | 移到生命周期或事件回调 |
| A3 | switch | if/else if |
| A4 | for/while循环 | Repeat(V2) / ForEach(V1) |
| A5 | 调用普通函数 | @Builder |
| A6 | 赋值状态变量 | 放到事件回调（onClick等） |
| A7 | return / async / await | if条件包裹UI |
| A8 | 本地作用域块{} | 直接写组件 |

## B. build() 结构要求

| # | 要求 | 说明 |
|---|------|------|
| B1 | 只能有一个根组件 | 多根编译报错 |
| B2 | @Entry根必须是容器 | Column/Row/Stack等，不能是Text/Image |
| B3 | Repeat/ForEach不能做根 | 必须包裹在List/Column等容器中 |

## 关键写法示例

### Repeat（V2列表渲染）

```ts
Column() {
  Repeat(this.list)
    .each((ri: RepeatItem<string>) => { Text(ri.item) })
    .key((item: string) => item)
}

List() {
  Repeat(this.dataList)
    .each((ri: RepeatItem<Item>) => { ListItem() { Text(ri.item.name) } })
    .key((item: Item) => item.id.toString())
    .virtualScroll()
}.cachedCount(5)
```

### ForEach（V1列表渲染）

```ts
Column() {
  ForEach(this.list, (item: string) => { Text(item) }, (item: string) => item)
}
```

### if/else 条件渲染

```ts
build() {
  Column() {
    if (this.isLoading) {
      LoadingProgress()
    } else if (this.hasError) {
      Text('Error')
    } else {
      this.contentBuilder()
    }
  }
}
```

### @Builder 替代普通函数

```ts
@Builder
renderHeader() {
  Text('Header')
}

build() {
  Column() {
    this.renderHeader()
  }
}
```