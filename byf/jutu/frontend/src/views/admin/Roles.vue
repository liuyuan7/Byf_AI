<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd"><b>角色与权限</b>
        <span class="sub">模块 → 页面 → 按钮三级；内置 7 角色不可删，可自建角色；权限取并集</span>
        <el-button type="primary" style="margin-left: auto" @click="createDlg = true">新建角色</el-button>
      </div>
    </template>

    <el-row :gutter="16">
      <el-col :span="7">
        <el-card shadow="never" :body-style="{ padding: '8px 0' }">
          <div v-for="r in roles" :key="r.code" class="role-row" :class="{ active: current?.code === r.code }"
               @click="select(r)">
            <div>
              <b>{{ r.name }}</b>
              <el-tag v-if="r.is_builtin" size="small" type="info" style="margin-left: 6px">内置</el-tag>
            </div>
            <span class="cnt">{{ r.user_count }} 人</span>
          </div>
        </el-card>
      </el-col>
      <el-col :span="17">
        <el-card shadow="never" v-if="current">
          <template #header>
            <div class="hd">
              <b>{{ current.name }} 的权限</b>
              <span class="sub">保存后在线用户刷新页面立即生效，无需重启</span>
              <div style="margin-left: auto">
                <el-button v-if="!current.is_builtin" type="danger" plain size="small"
                           @click="delRole">删除角色</el-button>
                <el-button type="primary" size="small" :loading="saving" @click="save">保存权限</el-button>
              </div>
            </div>
          </template>
          <el-tree ref="treeRef" :data="tree" show-checkbox node-key="id" default-expand-all
                   :props="{ label: 'name', children: 'children' }" :default-checked-keys="checked" />
        </el-card>
      </el-col>
    </el-row>
  </el-card>

  <el-dialog v-model="createDlg" title="新建角色" width="420px">
    <el-form label-width="90px">
      <el-form-item label="角色编码" required>
        <el-input v-model="newRole.code" placeholder="小写英文，如 qc_lead" />
      </el-form-item>
      <el-form-item label="角色名称" required><el-input v-model="newRole.name" placeholder="如 质检主管" /></el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="createDlg = false">取消</el-button>
      <el-button type="primary" @click="create">创建</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api/http'

const roles = ref([])
const tree = ref([])
const current = ref(null)
const checked = ref([])
const treeRef = ref()
const saving = ref(false)
const createDlg = ref(false)
const newRole = ref({ code: '', name: '' })

async function load() {
  roles.value = (await http.get('/admin/roles')) || []
  if (!current.value && roles.value.length) select(roles.value[0])
}

async function select(r) {
  current.value = r
  tree.value = await http.get('/admin/permissions/tree', { params: { role_id: r.id } })
  collectChecked(tree.value)
}

function collectChecked(nodes) {
  const arr = []
  const walk = (list) => list.forEach((n) => {
    if (n.checked && (!n.children || !n.children.length)) arr.push(n.id)
    if (n.children) walk(n.children)
  })
  walk(nodes)
  checked.value = arr
}

async function save() {
  const ids = treeRef.value.getCheckedKeys().concat(treeRef.value.getHalfCheckedKeys())
  saving.value = true
  try {
    await http.put(`/admin/roles/${current.value.id}/permissions`, { permission_ids: ids })
    ElMessage.success('权限已保存，在线用户刷新页面即生效')
    load()
  } catch { /* 已提示 */ } finally { saving.value = false }
}

async function create() {
  if (!newRole.value.code || !newRole.value.name) return ElMessage.warning('编码和名称必填')
  await http.post('/admin/roles/create', { ...newRole.value })
  ElMessage.success('已创建，请在右侧勾选权限后保存')
  createDlg.value = false
  newRole.value = { code: '', name: '' }
  await load()
  select(roles.value.find((r) => r.code === newRole.value.code) || roles.value[roles.value.length - 1])
}

async function delRole() {
  const { value } = await ElMessageBox.prompt(
    `删除「${current.value.name}」后，该角色人员立即失去对应权限；一个角色都不剩的人将被禁止登录。输入 DELETE 确认：`,
    '删除角色', { type: 'warning', inputPattern: /^DELETE$/ },
  )
  try {
    const res = await http.post(`/admin/roles/${current.value.id}/delete`, { confirm: value })
    ElMessage.success(res.message || '已删除')
    current.value = null
    load()
  } catch { /* 已提示 */ }
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.role-row { display: flex; justify-content: space-between; align-items: center; padding: 10px 14px;
            cursor: pointer; border-left: 3px solid transparent; }
.role-row:hover { background: #f5f6f8; }
.role-row.active { background: #ecf3fd; border-left-color: #175cd3; }
.cnt { color: #98a2b3; font-size: 12px; }
</style>
