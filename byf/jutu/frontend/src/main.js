import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import * as Icons from '@element-plus/icons-vue'
import App from './App.vue'
import router from './router'

const app = createApp(App)
app.use(router).use(ElementPlus, { locale: zhCn })
Object.entries(Icons).forEach(([name, comp]) => app.component(name, comp))
app.mount('#app')
