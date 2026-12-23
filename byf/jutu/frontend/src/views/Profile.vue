<template>
  <el-card shadow="never" style="max-width: 560px; margin: 30px auto">
    <template #header><b>个人设置</b></template>
    <el-descriptions :column="1" border>
      <el-descriptions-item label="姓名">{{ user.info?.name }}</el-descriptions-item>
      <el-descriptions-item label="手机号（登录账号）">{{ user.info?.mobile }}</el-descriptions-item>
      <el-descriptions-item label="英文名">{{ user.info?.english_name || '—' }}</el-descriptions-item>
      <el-descriptions-item label="类型">{{ user.info?.user_type_display || user.info?.user_type }}</el-descriptions-item>
      <el-descriptions-item label="权限码数量">{{ user.permissions.length }}</el-descriptions-item>
    </el-descriptions>

    <el-divider />
    <h4>修改密码</h4>
    <el-form label-width="90px" style="max-width: 420px">
      <el-form-item label="原密码">
        <el-input v-model="oldPwd" type="password" show-password />
      </el-form-item>
      <el-form-item label="新密码">
        <el-input v-model="newPwd" type="password" show-password placeholder="至少 8 位，含字母和数字" />
      </el-form-item>
      <el-form-item label="确认新密码">
        <el-input v-model="newPwd2" type="password" show-password />
      </el-form-item>
      <el-button type="primary" :loading="saving" @click="save">保存新密码</el-button>
    </el-form>
  </el-card>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../api/http'
import { user } from '../store/user'

const oldPwd = ref('')
const newPwd = ref('')
const newPwd2 = ref('')
const saving = ref(false)

async function save() {
  if (!oldPwd.value || !newPwd.value) return ElMessage.warning('请填写完整')
  if (newPwd.value !== newPwd2.value) return ElMessage.warning('两次新密码不一致')
  saving.value = true
  try {
    await http.post('/me/password', { old_password: oldPwd.value, new_password: newPwd.value })
    ElMessage.success('密码已修改，请用新密码重新登录')
    user.logout()
    location.href = '/login'
  } catch { /* 已提示 */ } finally { saving.value = false }
}
</script>
