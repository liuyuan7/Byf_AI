import axios from 'axios'
import { ElMessage } from 'element-plus'
import { user } from '../store/user'

const http = axios.create({ baseURL: '/api', timeout: 20000 })

// 统一响应：HTTP 200 + code 字段。401/403/429 是真实状态码。
http.interceptors.request.use((cfg) => {
  if (user.token) cfg.headers.Authorization = `Bearer ${user.token}`
  return cfg
})

let refreshing = false

http.interceptors.response.use(
  (resp) => {
    const body = resp.data
    if (body && typeof body.code === 'number' && body.code !== 0) {
      ElMessage.error(body.message || '操作失败')
      return Promise.reject(body)
    }
    return body.data !== undefined ? body.data : body
  },
  async (err) => {
    const status = err.response?.status
    const body = err.response?.data || {}
    if (status === 401) {
      // access 过期 → 先尝试刷新一次
      if (user.refreshToken && !refreshing && !err.config.__retried) {
        refreshing = true
        try {
          const res = await axios.post('/api/auth/refresh', { refresh_token: user.refreshToken })
          user.setTokens(res.data.data)
          refreshing = false
          err.config.__retried = true
          err.config.headers.Authorization = `Bearer ${user.token}`
          return http.request(err.config)
        } catch {
          refreshing = false
        }
      }
      user.logout()
      if (location.pathname !== '/login') location.href = '/login'
      ElMessage.error('登录已失效，请重新登录')
    } else if (status === 403) {
      ElMessage.error(body.message || '没有该操作权限')
    } else if (status === 429) {
      ElMessage.error(body.message || '尝试过于频繁，请稍后再试')
    } else if (body.message) {
      ElMessage.error(body.message)
    } else {
      ElMessage.error('服务器错误，请稍后重试')
    }
    return Promise.reject(err)
  },
)

export default http
