// 测试用例：@Builder 不能定义状态变量
// 预期：应检测出 4 个违规（3 个状态变量 + 1 个 const 变量）

// ❌ Case 1: Builder 中定义 @State
@Builder function myBuilder1() {
  @State count: number = 0;
  Text(`${count}`)
}

// ❌ Case 2: Builder 中定义 @Link
@Builder function myBuilder2() {
  @Link data: string;
  Text(data)
}

// ❌ Case 3: Builder 中定义 @Prop
@Builder function myBuilder3() {
  @Prop title: string;
  Text(title)
}

// ✅ Case 4: 合法的 Builder（接收参数）
@Builder function myBuilder4(text: string) {
  Text(text)
}

// ✅ Case 5: 合法的 Builder（无参数）
@Builder function myBuilder5() {
  Column() {
    Text('Static content')
  }
}

// ✅ Case 6: 组件中的状态变量（合法）
@Component
struct MyComponent {
  @State count: number = 0;

  build() {
    Text(`${this.count}`)
  }
}


// ❌ Case 7: Builder 中定义变量
@Builder
function tabBadgeBuilder(tabId:string) {
	const badge = tabBadgeMap.get(tabId);
	if(!badge || badge.isVisible()) {
		return;
	}
}