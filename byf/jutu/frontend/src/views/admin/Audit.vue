<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd"><b>审计日志</b>
        <span class="sub">谁在什么时候做了什么，管理员也删不了；出问题查这里</span>
        <el-button plain size="small" style="margin-left: auto" @click="load">刷新</el-button></div>
    </template>
    <div class="toolbar">
      <el-input v-model="filter.keyword" placeholder="搜账号 / 姓名" style="width: 200px" clearable @keyup.enter="load" />
      <el-input v-model="filter.module" placeholder="模块（auth/admin/qc/inquiry）" style="width: 240px" clearable @keyup.enter="load" />
      <el-date-picker v-model="filter.date" type="date" value-format="YYYY-MM-DD" placeholder="日期" style="width: 140px" @change="load" />
    </div>
    <el-table :data="rows" v-loading="loading" size="small">
      <el-table-column label="时间" width="150">
        <template #default="{ row }">{{ (row.created_at || '').replace('T', ' ').slice(5, 16) }}</template>
      </el-table-column>
      <el-table-column prop="account" label="账号" width="120" />
      <el-table-column prop="module" label="模块" width="90" />
      <el-table-column prop="action" label="动作" width="150" />
      <el-table-column prop="result" label="结果" width="80">
        <template #default="{ row }">
          <el-tag :type="row.result === 'success' ? 'success' : 'danger'" size="small">{{ row.result }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="detail" label="详情" min-width="220" />
      <el-table-column prop="ip" label="IP" width="130" />
    </el-table>
    <el-pagination v-if="total > pageSize" layout="prev, pager, next" :total="total"
                   :page-size="pageSize" v-model:current-page="page" @current-change="load"
                   style="margin-top: 14px; justify-content: flex-end" />
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import http from '../../api/http'

const rows = ref([]); const total = ref(0); const page = ref(1); const pageSize = 20
const loading = ref(false)
const filter = reactive({ keyword: '', module: '', date: '' })

async function load() {
  loading.value = true
  try {
    const data = await http.get('/admin/audit-logs', {
      params: { page: page.value, account: filter.keyword, module: filter.module,
                start: filter.date || '', end: filter.date || '' },
    })
    rows.value = data.items; total.value = data.total
  } finally { loading.value = false }
}
onMounted(load)
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.toolbar { display: flex; gap: 12px; margin-bottom: 14px; }
</style>
