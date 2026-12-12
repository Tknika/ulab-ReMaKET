import { createApp } from 'vue'
import { VueQueryPlugin } from '@tanstack/vue-query'
import App from './App.vue'
import router from './router'
import { i18n } from './i18n'
import { queryClient } from './queries/client'
import './styles/globals.css'

const app = createApp(App)
app.config.errorHandler = (err, _instance, info) => {
  console.error('[Vue error]', info, err)
  const el = document.createElement('pre')
  el.style.cssText = 'position:fixed;top:0;left:0;right:0;background:#dc2626;color:white;z-index:9999;padding:1rem;font-size:12px;white-space:pre-wrap;overflow:auto;max-height:50vh'
  el.textContent = `[Vue Error] ${info}\n${String(err)}`
  document.body.appendChild(el)
}
app.use(router).use(i18n).use(VueQueryPlugin, { queryClient }).mount('#app')
