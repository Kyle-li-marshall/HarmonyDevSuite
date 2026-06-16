import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import './assets/style.css'
import App from './App.vue'
import router from './router'
import i18n from './locales'

createApp(App).use(router).use(ElementPlus).use(i18n).mount('#app')