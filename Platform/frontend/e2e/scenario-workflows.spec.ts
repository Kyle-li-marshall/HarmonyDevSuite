import { expect, test, type Page } from '@playwright/test'


const READY_AGENT = {
  agent_type: 'opencode',
  installed: true,
  ready: true,
  version: 'e2e',
  path: '/opt/opencode',
  error: null,
}

async function stabilizeLocalEnvironment(page: Page): Promise<{
  deviceRequests: () => number
}> {
  let deviceRequestCount = 0
  await page.route('**/api/agents/status', route => route.fulfill({
    json: [
      READY_AGENT,
      {
        ...READY_AGENT,
        agent_type: 'jiuwenswarm',
        installed: false,
        ready: false,
        version: null,
        path: null,
      },
      {
        ...READY_AGENT,
        agent_type: 'deveco-coder',
        installed: false,
        ready: false,
        version: null,
        path: null,
      },
    ],
  }))
  await page.route('**/api/config', route => route.fulfill({ json: {} }))
  await page.route('**/api/config/homegraph', route => route.fulfill({
    json: { installed: false, version: null, error: null },
  }))
  await page.route('**/api/projects', route => route.fulfill({ json: [] }))
  await page.route('**/api/devices', route => {
    deviceRequestCount += 1
    return route.fulfill({
      json: {
        devices: [],
        emulators: [],
        hdc_available: true,
        emulator_available: false,
        emulator_detail: '',
      },
    })
  })
  return { deviceRequests: () => deviceRequestCount }
}

test('通用场景由 Catalog 驱动并渲染通用输入表单', async ({ page }) => {
  await stabilizeLocalEnvironment(page)
  await page.goto('/scenarios?select=full-migration-android-to-kmp')

  const form = page.getByTestId('workflow-input-form')
  const drawer = page.getByRole('dialog', { name: '安卓转KMP' })
  await expect(form).toBeVisible()
  await expect(page.getByTestId('device-selector')).toHaveCount(0)

  const source = page.getByRole('textbox', {
    name: 'Android Project Path *',
    exact: true,
  })
  const target = page.getByRole('textbox', {
    name: 'Target Project Path *',
    exact: true,
  })
  await source.fill('/workspace/android-app')
  await target.fill('/workspace/kmp-app')

  await expect(source).toHaveValue('/workspace/android-app')
  await expect(target).toHaveValue('/workspace/kmp-app')
  await expect(drawer).toHaveScreenshot('generic-workflow-drawer.png')
})

test('全量和增量 ArkTS 共用声明式表单且不渲染旧项目路径', async ({ page }) => {
  await stabilizeLocalEnvironment(page)
  for (const scenarioId of [
    'full-migration-android-to-arkts',
    'incremental-android-to-arkts',
  ]) {
    await page.goto(`/scenarios?select=${scenarioId}`)

    await expect(page.locator('.workflow-input-form')).toBeVisible()
    await expect(page.locator('[data-input="android_project_path"]')).toHaveCount(1)
    await expect(page.locator('[data-input="target_project_path"]')).toHaveCount(1)
    await expect(page.locator('[data-input="requirement_description_file"]')).toHaveCount(1)
    await expect(page.locator('[data-input="pages"]')).toHaveCount(1)
    await expect(page.getByPlaceholder('/path/to/android', { exact: true })).toHaveCount(0)
    await expect(page.getByPlaceholder('/path/to/harmonyos', { exact: true })).toHaveCount(0)
    await expect(page.getByTestId('feature-tree-picker')).toHaveCount(
      scenarioId === 'incremental-android-to-arkts' ? 1 : 0,
    )
  }
})

test('特殊测试流程渲染专用输入并可刷新设备', async ({ page }) => {
  const environment = await stabilizeLocalEnvironment(page)
  await page.goto('/scenarios?select=e2e-test-execution')

  const deviceSelector = page.getByTestId('device-selector')
  const drawer = page.getByRole('dialog', { name: '测试执行' })
  await expect(deviceSelector).toBeVisible()
  await expect(page.getByTestId('workflow-input-form')).toHaveCount(0)
  await expect(drawer).toHaveScreenshot('special-test-inputs-drawer.png')

  const testCase = page.getByRole('textbox', {
    name: '单条测试用例',
    exact: true,
  })
  await testCase.fill('验证登录按钮点击后进入首页')
  await expect(testCase).toHaveValue('验证登录按钮点击后进入首页')

  const requestsBeforeRefresh = environment.deviceRequests()
  await page.getByRole('button', {
    name: 'refresh devices',
    exact: true,
  }).click()
  await expect.poll(environment.deviceRequests).toBeGreaterThan(
    requestsBeforeRefresh,
  )
  await expect(deviceSelector).toHaveAttribute('data-real-count', '0')
  await expect(drawer).toHaveScreenshot('special-test-workflow-drawer.png')
})
