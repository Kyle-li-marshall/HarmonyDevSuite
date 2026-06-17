# MVVM 架构模式

> **领域**：架构模式 | **何时加载**：需要设计 MVVM 层次结构、组织项目目录或创建 Model/ViewModel/View 时

## 核心原则

| # | 原则 | 说明 |
|---|------|------|
| 1 | 不可跨层访问 | View不直接调Model，只能通过ViewModel |
| 2 | 下层不可访问上层 | Model→ViewModel通知，ViewModel不依赖View值 |
| 3 | 非父子不可直接访问 | 禁止直接访问父组件或兄弟组件，用事件/订阅 |

## 数据流向

```
Model → ViewModel → View（数据下行）
View → ViewModel → Model（事件上行）
```

## 目录结构

```
entry/src/main/ets/
├── model/              # Model层：XxxModel.ets
├── viewmodel/          # ViewModel层：XxxViewModel.ets
├── view/               # 业务组件（含ViewModel数据）
├── pages/              # 页面组件（Navigation入口）
├── common/             # 通用组件（不含ViewModel，可跨项目）
├── utils/              # 工具类
└── entryability/       # Ability入口
```

## Model层

数据结构定义 + 数据获取/存储，不与UI交互。

```typescript
export default class TaskModel {
  public taskName: string = 'Todo';
  public isFinish: boolean = false;
}

export default class TaskListModel {
  public tasks: TaskModel[] = [];
  async loadTasks(context: common.UIAbilityContext) {
    let raw = await context.resourceManager.getRawFileContent('default_tasks.json');
    let decoder = util.TextDecoder.create('utf-8');
    this.tasks = JSON.parse(decoder.decodeToString(raw)).map(t => { ... });
  }
}
```

## ViewModel层

连接Model和View的桥梁，向上刷新UI，向下更新数据。

```typescript
@ObservedV2
export default class TaskViewModel {
  @Trace public taskName: string = 'Todo';
  @Trace public isFinish: boolean = false;
  updateTask(task: TaskModel) { this.taskName = task.taskName; }
  updateIsFinish() { this.isFinish = !this.isFinish; }
}

@ObservedV2
export default class TaskListViewModel {
  @Type(TaskViewModel) @Trace public tasks: TaskViewModel[] = [];
  async loadTasks(context) { /* 调Model获取数据，转ViewModel */ }
  finishAll(f: boolean) { this.tasks.forEach(t => t.isFinish = f); }
  addTask(t) { this.tasks.push(t); }
  removeTask(t) { this.tasks.splice(this.tasks.indexOf(t), 1); }
}
```

**关键：ViewModel用@ObservedV2/@Trace使属性可观察，@Type标注数组元素类型以支持深度观测。**

## View层

### 业务组件（含ViewModel数据）

```typescript
@ComponentV2
struct TaskItem {
  @Param task: TaskViewModel = new TaskViewModel();
  @Event deleteTask: () => void = () => {};
  build() {
    Row() {
      Image(this.task.isFinish ? $r('app.media.finished') : $r('app.media.unfinished'))
      Text(this.task.taskName)
    }.onClick(() => this.task.updateIsFinish())
  }
}

@ComponentV2
export default struct ListView {
  @Param taskList: TaskListViewModel = new TaskListViewModel();
  build() {
    Repeat<TaskViewModel>(this.taskList.tasks)
      .each((obj) => TaskItem({ task: obj.item, deleteTask: () => this.taskList.removeTask(obj.item) }))
  }
}
```

### 通用组件（不含ViewModel）

```typescript
@ComponentV2
export default struct CommonButton {
  @Param label: string = '';
  @Event onClick: () => void = () => {};
  build() { Button(this.label).onClick(() => this.onClick()) }
}
```

## Page层

```typescript
@Entry @ComponentV2
struct TodoListPage {
  @Local taskList: TaskListViewModel = PersistenceV2.connect(
    TaskListViewModel, 'TaskList', () => new TaskListViewModel()
  )!;
  @Computed get tasksUnfinished(): number {
    return this.taskList.tasks.filter(t => !t.isFinish).length;
  }
  async aboutToAppear() {
    if (this.taskList.tasks.length === 0) await this.taskList.loadTasks(this.context);
  }
  build() {
    Column() {
      TitleView({ tasksUnfinished: this.tasksUnfinished })
      ListView({ taskList: this.taskList })
      BottomView({ taskList: this.taskList })
    }
  }
}
```

## 组件分类

| 类型 | 位置 | 含ViewModel | 可跨项目 |
|------|------|:-----------:|:--------:|
| 页面组件 | pages/ | ✅ | ❌ |
| 业务组件 | view/ | ✅ | ❌ |
| 通用组件 | common/ | ❌ | ✅ |

## 命名规范

| 层 | 文件命名 | 类命名 |
|----|---------|--------|
| Model | `XxxModel.ets` | `XxxModel` |
| ViewModel | `XxxViewModel.ets` | `XxxViewModel` |
| 业务组件 | `XxxView.ets` | `XxxView` |
| 通用组件 | `XxxComponent.ets` | `XxxComponent` |
| 页面 | `XxxPage.ets` | `XxxPage` |

## 持久化与全局状态

| 场景 | 方案 | 代码 |
|------|------|------|
| 页面级持久化 | PersistenceV2.connect | `@Local vm: VM = PersistenceV2.connect(VM, 'key', () => new VM())!;` |
| 应用级全局 | AppStorageV2.connect | `@Local config: C = AppStorageV2.connect(C, () => new C())!;` |
| 简单KV持久化 | PersistenceV2实例 | `new PersistenceV2('app').set('k', 'v')` / `.get('k')` |

## 最佳实践

1. ViewModel数据按页面组织，实现懒加载，避免启动时加载全部
2. 复杂页面拆分为多个子组件，每个子组件接收@Param
3. 扁平化数据结构简化状态管理
4. 状态分层：全局(AppStorageV2) → 页面(LocalStorage) → 组件(@Local)
5. @Computed缓存计算结果，避免重复计算
6. 只@Trace需要观察的属性，减少不必要的更新