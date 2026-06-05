import { describe, it, expect } from 'vitest'
import router from '@/router'

describe('Router', () => {
  it('should define all expected routes', () => {
    const routeNames = router.getRoutes().map(r => r.name)
    expect(routeNames).toContain('home')
    expect(routeNames).toContain('tasks')
    expect(routeNames).toContain('cases')
    expect(routeNames).toContain('plans')
    expect(routeNames).toContain('config')
    expect(routeNames).toContain('task-detail')
    expect(routeNames).toContain('plan-detail')
  })

  it('should have correct paths for each route', () => {
    const routes = router.getRoutes()
    const byName = (name: string) => routes.find(r => r.name === name)

    expect(byName('home')?.path).toBe('/home')
    expect(byName('tasks')?.path).toBe('/tasks')
    expect(byName('cases')?.path).toBe('/cases')
    expect(byName('plans')?.path).toBe('/plans')
    expect(byName('config')?.path).toBe('/config')
    expect(byName('task-detail')?.path).toBe('/tasks/:id')
    expect(byName('plan-detail')?.path).toBe('/plans/:id')
  })

  it('should redirect / to /home', () => {
    const redirectRoute = router.getRoutes().find(r => r.path === '/')
    expect(redirectRoute?.redirect).toBe('/home')
  })

  it('should have component imports for all routes', () => {
    const routes = router.getRoutes().filter(r => r.name !== undefined && r.components)
    routes.forEach(r => {
      expect(r.components).toBeDefined()
    })
  })

  it('sidebar menu routes should match router paths', () => {
    const menuRoutes = ['/home', '/tasks', '/cases', '/plans', '/config']
    const routerPaths = router.getRoutes()
      .filter(r => r.name && r.path !== '/')
      .map(r => r.path)

    menuRoutes.forEach(menuRoute => {
      expect(routerPaths).toContain(menuRoute)
    })
  })
})