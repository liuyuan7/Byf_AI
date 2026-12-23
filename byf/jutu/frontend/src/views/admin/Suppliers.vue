<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd"><b>供应商档案</b><span class="sub">供应商账号必须挂在企业下；企业之间数据完全隔离</span>
        <el-button type="primary" style="margin-left: auto" @click="openCreate">新建供应商</el-button></div>
    </template>
    <el-table :data="rows" v-loading="loading">
      <el-table-column prop="code" label="编码" width="110" />
      <el-table-column prop="name" label="名称" min-width="160" />
      <el-table-column prop="contact_name" label="联系人" width="110" />
      <el-table-column prop="contact_phone" label="电话" width="130" />
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="row.status === 'enabled' ? 'success' : 'info'" size="small">
            {{ row.status === 'enabled' ? '合作中' : '停用' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="remark" label="备注" min-width="140" />
      <el-table-column label="操作" width="110" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link type="primary" @click="openEdit(row)">编辑</el-button>
        </template>
      </el-table-column>
    </el-table>
  </el-card>

  <el-dialog v-model="dlg" :title="form.id ? '编辑供应商' : '新建供应商'" width="480px">
    <el-form label-width="90px">
      <el-form-item label="编码" required><el-input v-model="form.code" :disabled="!!form.id" /></el-form-item>
      <el-form-item label="名称" required><el-input v-model="form.name" /></el-form-item>
      <el-form-item label="联系人"><el-input v-model="form.contact_name" /></el-form-item>
      <el-form-item label="电话"><el-input v-model="form.contact_phone" /></el-form-item>
      <el-form-item label="备注"><el-input v-model="form.remark" type="textarea" :rows="2" /></el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="dlg = false">取消</el-button>
      <el-button type="primary" @click="save">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../../api/http'

const rows = ref([]); const loading = ref(false)
const dlg = ref(false)
const form = reactive({ id: null, code: '', name: '', contact_name: '', contact_phone: '', remark: '' })

async function load() {
  loading.value = true
  try { rows.value = (await http.get('/suppliers', { params: { page_size: 100 } })).items }
  finally { loading.value = false }
}

function openCreate() {
  Object.assign(form, { id: null, code: '', name: '', contact_name: '', contact_phone: '', remark: '' })
  dlg.value = true
}

function openEdit(row) {
  Object.assign(form, row)
  dlg.value = true
}

async function save() {
  if (!form.code || !form.name) return ElMessage.warning('编码和名称必填')
  try {
    if (form.id) await http.put(`/suppliers/${form.id}`, { ...form })
    else await http.post('/suppliers/create', { ...form })
    ElMessage.success('已保存')
    dlg.value = false
    load()
  } catch { /* 已提示 */ }
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
</style>
