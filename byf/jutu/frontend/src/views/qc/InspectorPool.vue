<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd">
        <b>质检公共池</b>
        <span class="sub">先到先得，领取后锁定到你名下（其他人只读），默认 4 小时时限</span>
        <el-button size="small" plain style="margin-left: auto" @click="load">刷新</el-button>
      </div>
    </template>
    <el-alert type="info" :closable="false" style="margin-bottom: 12px"
              title="业务流转类通知优先发送；集中提交时通知可能有几分钟延迟，以这里的列表为准" />
    <div class="stat-row">
      <div class="stat-card st-wait">
        <div class="stat-num">{{ stats.waiting ?? 0 }}</div>
        <div class="stat-label">待领取任务</div>
      </div>
      <div class="stat-card st-mine">
        <div class="stat-num">{{ stats.mine ?? 0 }}</div>
        <div class="stat-label">我正在审核（4 小时内须给出结论）</div>
      </div>
    </div>
    <el-table :data="rows" v-loading="loading">
      <el-table-column prop="doc_no" label="合同号" width="180" />
      <el-table-column prop="supplier_name" label="供应商" min-width="180" />
      <el-table-column prop="total_items" label="产品行数" width="90" />
      <el-table-column prop="submitter_name" label="提交人" width="110" />
      <el-table-column prop="submitted_at" label="提交时间" width="120" />
      <el-table-column label="操作" width="130" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" size="small" @click="claim(row)">领取任务</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-if="total > pageSize" layout="prev, pager, next" :total="total"
                   :page-size="pageSize" v-model:current-page="page" @current-change="load"
                   style="margin-top: 14px; justify-content: flex-end" />
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRouter } from 'vue-router'
import http from '../../api/http'

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const stats = ref({})
const router = useRouter()

async function load() {
  loading.value = true
  try {
    const data = await http.get('/qc/pool', { params: { page: page.value } })
    rows.value = data.items
    total.value = data.total
    stats.value = data.stats || {}
  } finally { loading.value = false }
}

async function claim(row) {
  const data = await http.post(`/qc/docs/${row.id}/claim`)
  ElMessage.success(data.message || '已领取')
  router.push(`/qc/review/${row.id}`)
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.stat-row { display: flex; gap: 10px; margin-bottom: 14px; }
.stat-card {
  flex: 1; text-align: center; padding: 12px 6px;
  background: #f7f8fa; border: 1px solid #e8eaee; border-radius: 8px;
}
.stat-num { font-size: 22px; font-weight: 700; color: #101828; line-height: 1.2; }
.st-wait .stat-num { color: #d97706; }
.st-mine .stat-num { color: #2563eb; }
.stat-label { font-size: 12px; color: #667085; margin-top: 2px; }
</style>
