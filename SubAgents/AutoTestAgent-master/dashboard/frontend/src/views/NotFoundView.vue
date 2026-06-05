<template>
  <div class="not-found-page">
    <div class="not-found-card">
      <div class="not-found-code">404</div>
      <h1 class="not-found-title">页面未找到</h1>
      <p class="not-found-desc">您访问的页面不存在或已被移除</p>
      <router-link to="/home" class="not-found-link">
        <IconHome :size="16" />
        <span>返回首页</span>
      </router-link>
    </div>
  </div>
</template>

<script setup lang="ts">
import { IconHome } from '@/ui'
</script>

<style>
.not-found-page {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 28px 32px;
}
.not-found-card {
  text-align: center;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 48px 56px;
}
.not-found-code {
  font-size: 72px;
  font-weight: 700;
  color: var(--accent);
  line-height: 1;
  letter-spacing: -2px;
  margin-bottom: 12px;
}
.not-found-title {
  font-size: 22px;
  font-weight: 700;
  color: var(--text-primary);
  margin-bottom: 8px;
}
.not-found-desc {
  font-size: 15px;
  color: var(--text-muted);
  margin-bottom: 24px;
}
.not-found-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 20px;
  border-radius: 8px;
  background: var(--accent);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
  transition: opacity 0.2s;
}
.not-found-link:hover {
  opacity: 0.85;
}
</style>
