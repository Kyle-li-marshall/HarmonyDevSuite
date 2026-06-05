import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/home' },
    { path: '/home', name: 'home', component: () => import('@/views/HomeView.vue') },
    { path: '/tasks', name: 'tasks', component: () => import('@/views/TaskView.vue') },
    { path: '/cases', name: 'cases', component: () => import('@/views/CasesView.vue') },
    { path: '/plans', name: 'plans', component: () => import('@/views/PlanView.vue') },
    { path: '/plans/:id', name: 'plan-detail', component: () => import('@/views/PlanDetailView.vue'), props: true },
    { path: '/analytics', name: 'analytics', component: () => import('@/views/AnalyticsView.vue') },
    { path: '/devices', name: 'devices', component: () => import('@/views/DeviceView.vue') },
    { path: '/prompts', name: 'prompts', component: () => import('@/views/PromptView.vue') },
    { path: '/config', name: 'config', component: () => import('@/views/ConfigView.vue') },
    { path: '/tasks/:id', name: 'task-detail', component: () => import('@/views/TaskDetailView.vue'), props: true },
    { path: '/tasks/:id/debug', name: 'task-debug', component: () => import('@/views/DebugView.vue'), props: true },
    { path: '/api-test', name: 'api-test', component: () => import('@/views/ApiTestView.vue') },
    { path: '/sessions/:taskId?/:execIndex?', name: 'debug-session', component: () => import('@/views/DebugSessionView.vue'), props: true },
    { path: '/comparison/:groupId', name: 'comparison-report', component: () => import('@/views/ComparisonReportView.vue'), props: true },
    { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('@/views/NotFoundView.vue') },
  ],
})

export default router