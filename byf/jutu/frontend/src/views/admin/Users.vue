<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd"><b>用户管理</b><span class="sub">手机号即登录账号，全库唯一；不开放注册</span>
        <div style="margin-left: auto; display: flex; gap: 8px">
          <el-button plain @click="downloadTemplate">下载导入模板</el-button>
          <el-upload :show-file-list="false" :auto-upload="false" :on-change="importExcel" accept=".xlsx,.xls">
            <el-button plain>Excel 批量导入</el-button>
          </el-upload>
          <el-button type="primary" @click="openCreate">新建用户</el-button>
        </div>
      </div>
    </template>
    <div class="toolbar">
      <el-input v-model="filter.keyword" placeholder="搜姓名 / 手机号" style="width: 220px" clearable
                @keyup.enter="load" @clear="load" />
      <el-select v-model="filter.status" placeholder="状态" style="width: 130px" clearable @change="load">
        <el-option label="启用" value="active" /><el-option label="冻结" value="frozen" />
        <el-option label="停用" value="disabled" /><el-option label="待分配角色" value="pending_role" />
      </el-select>
      <el-select v-model="filter.role" placeholder="角色" style="width: 130px" clearable @change="load">
        <el-option v-for="r in roles" :key="r.code" :label="r.name" :value="r.code" />
      </el-select>
    </div>
    <el-table :data="rows" v-loading="loading">
      <el-table-column prop="name" label="姓名" width="120" />
      <el-table-column prop="english_name" label="英文名" width="110" />
      <el-table-column prop="mobile" label="手机号" width="130" />
      <el-table-column label="类型" width="90">
        <template #default="{ row }">{{ row.user_type === 'supplier' ? '供应商' : '内部' }}</template>
      </el-table-column>
      <el-table-column label="角色" min-width="180">
        <template #default="{ row }">
          <el-tag v-for="r in row.roles" :key="r.code" size="small" style="margin-right: 4px">{{ r.name }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="{ active: 'success', frozen: 'warning', disabled: 'danger', pending_role: 'info' }[row.status]"
                  size="small">{{ statusText[row.status] || row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="supplier_name" label="所属供应商" width="140" />
      <el-table-column label="操作" width="240" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button v-if="row.status === 'active'" size="small" link type="warning"
                     @click="setStatus(row, 'frozen')">冻结</el-button>
          <el-button v-if="row.status === 'frozen'" size="small" link type="success"
                     @click="setStatus(row, 'active')">解冻</el-button>
          <el-button v-if="row.status === 'active'" size="small" link type="danger"
                     @click="setStatus(row, 'disabled')">停用</el-button>
          <el-button size="small" link @click="resetPwd(row)">重置密码</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-if="total > pageSize" layout="prev, pager, next" :total="total"
                   :page-size="pageSize" v-model:current-page="page" @current-change="load"
                   style="margin-top: 14px; justify-content: flex-end" />
  </el-card>

  <el-dialog v-model="dlg" :title="form.id ? '编辑用户' : '新建用户'" width="520px">
    <el-form label-width="100px">
      <el-form-item label="手机号" required>
        <el-input v-model="form.mobile" :disabled="!!form.id" maxlength="11" placeholder="即登录账号" />
      </el-form-item>
      <el-form-item label="姓名" required><el-input v-model="form.name" /></el-form-item>
      <el-form-item label="英文名"><el-input v-model="form.english_name" placeholder="提交记录会显示" /></el-form-item>
      <el-form-item label="邮箱"><el-input v-model="form.email" /></el-form-item>
      <el-form-item label="用户类型" v-if="!form.id">
        <el-radio-group v-model="form.user_type">
          <el-radio value="internal">内部员工</el-radio>
          <el-radio value="supplier">供应商</el-radio>
        </el-radio-group>
      </el-form-item>
      <el-form-item label="所属供应商" v-if="form.user_type === 'supplier'">
        <el-select v-model="form.supplier_id" style="width: 100%" placeholder="供应商账号必须选择企业">
          <el-option v-for="s in suppliers" :key="s.id" :label="s.name" :value="s.id" />
        </el-select>
      </el-form-item>
      <el-form-item label="角色">
        <el-select v-model="form.role_codes" multiple style="width: 100%" placeholder="可多选，权限取并集">
          <el-option v-for="r in roles" :key="r.code" :label="r.name" :value="r.code" />
        </el-select>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="dlg = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="save">保存</el-button>
    </template>
  </el-dialog>

  <el-dialog v-model="resultDlg" title="导入结果" width="560px">
    <el-alert v-if="importResult" type="success" :closable="false"
              :title="`成功导入 ${importResult.created} 条；跳过 ${importResult.skipped} 条（重复/失败行不入库，其余已正常导入）`"
              style="margin-bottom: 10px" />
    <el-alert v-if="importResult?.initial_password" type="info" :closable="false"
              :title="`初始密码：${importResult.initial_password}（首次登录强制改密）`" style="margin-bottom: 10px" />
    <el-table :data="importResult?.failed || []" size="small" v-if="importResult?.failed?.length">
      <el-table-column prop="row" label="行号" width="70" />
      <el-table-column prop="mobile" label="手机号" width="130" />
      <el-table-column prop="reason" label="原因" />
    </el-table>
  </el-dialog>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api/http'

const rows = ref([]); const total = ref(0); const page = ref(1); const pageSize = 20
const loading = ref(false)
const roles = ref([]); const suppliers = ref([])
const filter = reactive({ keyword: '', status: '', role: '' })
const dlg = ref(false); const saving = ref(false)
const form = reactive({ id: null, mobile: '', name: '', english_name: '', email: '',
                        user_type: 'internal', supplier_id: null, role_codes: [] })
const resultDlg = ref(false); const importResult = ref(null)
const statusText = { active: '启用', frozen: '冻结', disabled: '停用', pending_role: '待分配角色' }

function roleName(code) { return roles.value.find((r) => r.code === code)?.name || code }

async function load() {
  loading.value = true
  try {
    const data = await http.get('/admin/users', { params: { page: page.value, ...filter } })
    rows.value = data.items; total.value = data.total
  } finally { loading.value = false }
}

async function loadRefs() {
  roles.value = (await http.get('/admin/roles')) || []
  suppliers.value = (await http.get('/suppliers', { params: { page_size: 100 } })).items
}

function openCreate() {
  Object.assign(form, { id: null, mobile: '', name: '', english_name: '', email: '',
                        user_type: 'internal', supplier_id: null, role_codes: [] })
  dlg.value = true
}

async function openEdit(row) {
  const data = await http.get(`/admin/users/${row.id}`)
  Object.assign(form, {
    id: data.id, mobile: data.mobile, name: data.name, english_name: data.english_name || '',
    email: data.email || '', user_type: data.user_type, supplier_id: data.supplier_id,
    role_codes: (data.roles || []).map((r) => r.code),
  })
  dlg.value = true
}

async function save() {
  if (!form.mobile || !form.name) return ElMessage.warning('手机号和姓名必填')
  saving.value = true
  try {
    let res
    if (form.id) {
      res = await http.put(`/admin/users/${form.id}`, { ...form })
    } else {
      res = await http.post('/admin/users/create', { ...form })
      if (res.initial_password) {
        ElMessageBox.alert(
          `账号已创建。初始密码：<b style="font-size:16px">${res.initial_password}</b><br/>请转告本人，首次登录会强制改密。`,
          '初始密码', { dangerouslyUseHTMLString: true },
        )
      }
    }
    dlg.value = false
    load()
  } catch { /* 已提示 */ } finally { saving.value = false }
}

async function setStatus(row, status) {
  const word = { frozen: '冻结', active: '启用', disabled: '停用' }[status]
  await ElMessageBox.confirm(
    status === 'disabled'
      ? `停用后 ${row.name} 立即无法登录、会话失效、通知停止。历史记录保留。确认停用？`
      : `确认${word} ${row.name}？`, word, { type: 'warning' })
  await http.post(`/admin/users/${row.id}/status`, { status })
  ElMessage.success(`已${word}`)
  load()
}

async function resetPwd(row) {
  const { value } = await ElMessageBox.prompt(
    `为 ${row.name} 设置新密码（至少 8 位、含字母和数字，对方下次登录强制改密）`, '重置密码',
    { inputPattern: /^(?=.*[A-Za-z])(?=.*\d).{8,}$/, inputPlaceholder: '新密码' })
  const res = await http.post(`/admin/users/${row.id}/reset-password`, { new_password: value })
  ElMessage.success(res.initial_password ? `已重置为：${res.initial_password}` : '已重置')
}

async function downloadTemplate() {
  const resp = await fetch('/api/admin/users/template', {
    headers: { Authorization: `Bearer ${localStorage.getItem('jutu_token')}` },
  })
  const blob = await resp.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = '用户导入模板.xlsx'; a.click()
  URL.revokeObjectURL(url)
}

async function importExcel(file) {
  const fd = new FormData()
  fd.append('file', file.raw)
  const res = await http.post('/admin/users/import', fd,
                              { headers: { 'Content-Type': 'multipart/form-data' } })
  importResult.value = res
  resultDlg.value = true
  load()
}

onMounted(() => { load(); loadRefs() })
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.toolbar { display: flex; gap: 12px; margin-bottom: 14px; }
</style>
