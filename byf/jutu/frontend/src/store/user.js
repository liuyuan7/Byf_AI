import { reactive } from 'vue'

export const user = reactive({
  token: localStorage.getItem('jutu_token') || '',
  refreshToken: localStorage.getItem('jutu_refresh') || '',
  info: JSON.parse(localStorage.getItem('jutu_user') || 'null'),
  permissions: JSON.parse(localStorage.getItem('jutu_perms') || '[]'),
  isAdminEntry: localStorage.getItem('jutu_admin_entry') === '1',

  setLogin({ access_token, refresh_token, user: info, permissions, admin_entry }) {
    this.token = access_token
    this.refreshToken = refresh_token
    this.info = info
    this.permissions = permissions || []
    this.isAdminEntry = !!admin_entry
    localStorage.setItem('jutu_token', access_token)
    localStorage.setItem('jutu_refresh', refresh_token)
    localStorage.setItem('jutu_user', JSON.stringify(info))
    localStorage.setItem('jutu_perms', JSON.stringify(permissions || []))
    localStorage.setItem('jutu_admin_entry', admin_entry ? '1' : '0')
  },

  setTokens({ access_token, refresh_token }) {
    this.token = access_token
    if (refresh_token) this.refreshToken = refresh_token
    localStorage.setItem('jutu_token', access_token)
    if (refresh_token) localStorage.setItem('jutu_refresh', refresh_token)
  },

  logout() {
    this.token = this.refreshToken = ''
    this.info = null
    this.permissions = []
    this.isAdminEntry = false
    ;['jutu_token', 'jutu_refresh', 'jutu_user', 'jutu_perms', 'jutu_admin_entry'].forEach((k) =>
      localStorage.removeItem(k),
    )
  },

  has(code) {
    return this.permissions.includes(code)
  },
})
