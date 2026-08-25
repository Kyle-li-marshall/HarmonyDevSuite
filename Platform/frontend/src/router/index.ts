import { createRouter, createWebHistory } from 'vue-router'
import type { RouteLocationNormalized } from 'vue-router'

const routes = [
  { path: '/', name: 'dashboard', component: () => import('../views/DashboardView.vue') },
  {
    path: '/scenarios',
    name: 'scenarios',
    component: () => import('../views/ScenarioSelectView.vue'),
    beforeEnter: (to: RouteLocationNormalized) => to.query.select ? true : { name: 'dashboard' },
  },
  { path: '/run/:taskId', name: 'pipeline', component: () => import('../views/PipelineRunView.vue'), props: true },
  { path: '/skills', name: 'skills', component: () => import('../views/SkillEditorView.vue') },
  { path: '/mcp-library', name: 'mcp-library', component: () => import('../views/McpLibraryView.vue') },
  { path: '/project-management', name: 'project-management', component: () => import('../views/ProjectManagementView.vue') },
  { path: '/vibe-coding', name: 'vibe-coding', component: () => import('../views/VibeCodingView.vue') },
  { path: '/history', name: 'history', component: () => import('../views/HistoryView.vue') },
  { path: '/config', name: 'config', component: () => import('../views/EnvironmentConfigView.vue') },
]

export default createRouter({
  history: createWebHistory(),
  routes,
})
