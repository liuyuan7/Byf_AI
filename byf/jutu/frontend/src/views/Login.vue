<template>
  <div class="login-wrap">
    <div class="login-card">
      <div class="brand">
        <div class="logo">聚途</div>
        <div class="slogan">聚货成途 · 信达万里</div>
      </div>
      <el-tabs v-model="tab" stretch>
        <el-tab-pane label="普通用户登录" name="user" />
        <el-tab-pane label="管理员入口" name="admin" />
      </el-tabs>
      <el-form @keyup.enter="doLogin">
        <el-form-item>
          <el-input v-model="mobile" placeholder="手机号（即登录账号）" size="large" />
        </el-form-item>
        <el-form-item>
          <el-input v-model="password" type="password" show-password placeholder="密码" size="large" />
        </el-form-item>
        <el-button type="primary" size="large" style="width: 100%" :loading="loading" @click="doLogin">
          {{ tab === 'admin' ? '进入管理后台' : '登 录' }}
        </el-button>
      </el-form>
      <div class="note">
        {{ tab === 'admin' ? '管理入口仅是页面侧重不同，认证规则完全一致，无需验证码。' : '账号由公司创建，不开放注册。首次登录会要求修改密码。' }}
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { user } from '../store/user'

const tab = ref('user')
const mobile = ref('')
const password = ref('')
const loading = ref(false)
const route = useRoute()

async function doLogin() {
  if (!mobile.value || !password.value) return ElMessage.warning('请输入手机号和密码')
  loading.value = true
  try {
    const path = tab.value === 'admin' ? '/api/auth/admin-login' : '/api/auth/login'
    const res = await axios.post(path, { mobile: mobile.value, password: password.value })
    const data = res.data.data
    user.setLogin({ ...data, admin_entry: tab.value === 'admin' })
    ElMessage.success(`欢迎，${data.user.name}`)
    // 首次登录（强制改密）先去个人设置；供应商默认进"我的质检资料"
    if (data.user.must_change_pwd) location.href = '/profile'
    else if (data.user.user_type === 'supplier') location.href = '/qc/my-docs'
    else location.href = route.query.next || '/'
  } catch {
    /* 拦截器已提示 */
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-wrap {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(160deg, #0f2a4a 0%, #1d4e79 60%, #2b6ca3 100%);
}
.login-card {
  width: 380px;
  background: #fff;
  border-radius: 12px;
  padding: 34px 36px 26px;
  box-shadow: 0 18px 50px rgba(0, 0, 0, 0.35);
}
.brand { text-align: center; margin-bottom: 18px; }
.logo {
  font-size: 40px; font-weight: 800; color: #0f2a4a; letter-spacing: 6px;
}
.slogan { color: #f5821f; font-size: 13px; letter-spacing: 3px; margin-top: 4px; }
.note { font-size: 12px; color: #98a2b3; margin-top: 14px; line-height: 1.7; text-align: center; }
</style>
