<template>
  <div v-if="error" class="error-boundary">
    <div class="error-boundary-card">
      <div class="error-boundary-icon">!</div>
      <h3 class="error-boundary-title">组件渲染出错</h3>
      <p class="error-boundary-msg">{{ error.message }}</p>
      <button class="error-boundary-btn" @click="reset">重试</button>
    </div>
  </div>
  <slot v-else />
</template>

<script setup lang="ts">
import { ref, onErrorCaptured } from 'vue'

const error = ref<Error | null>(null)

onErrorCaptured((err: Error) => {
  error.value = err
  console.error('[ErrorBoundary]', err)
  return false
})

function reset() {
  error.value = null
}
</script>

<style>
.error-boundary {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px;
}
.error-boundary-card {
  text-align: center;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 32px 40px;
  max-width: 400px;
}
.error-boundary-icon {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: rgba(207, 34, 46, 0.1);
  color: var(--danger);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 20px;
  font-weight: 700;
  margin-bottom: 12px;
}
.error-boundary-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-primary);
  margin-bottom: 8px;
}
.error-boundary-msg {
  font-size: 14px;
  color: var(--text-muted);
  margin-bottom: 20px;
  word-break: break-word;
}
.error-boundary-btn {
  padding: 6px 20px;
  border-radius: 8px;
  background: var(--accent);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  border: none;
  cursor: pointer;
  transition: opacity 0.2s;
}
.error-boundary-btn:hover {
  opacity: 0.85;
}
</style>
