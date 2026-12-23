<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd"><b>质检总览</b><span class="sub">全部供应商、全部状态的质检资料（老板/质检员可见）</span></div>
    </template>
    <div class="stat-row">
      <div v-for="s in statList" :key="s.value" class="stat-card"
           :class="[`st-${s.value || 'all'}`, { active: filter.status === s.value }]"
           @click="pickStatus(s.value)">
        <div class="stat-num">{{ s.count }}</div>
        <div class="stat-label">{{ s.label }}</div>
      </div>
    </div>
    <div class="toolbar">
      <el-radio-group v-model="filter.status" @change="load">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="draft">草稿</el-radio-button>
        <el-radio-button value="submitted">待审核</el-radio-button>
        <el-radio-button value="reviewing">审核中</el-radio-button>
        <el-radio-button value="partial_passed">部分退回</el-radio-button>
        <el-radio-button value="rejected">已退回</el-radio-button>
        <el-radio-button value="passed">已通过</el-radio-button>
      </el-radio-group>
      <el-input v-model="filter.keyword" placeholder="搜合同号 / 供应商" style="width: 220px" clearable
                @keyup.enter="load" @clear="load" />
    </div>
    <el-table :data="rows" v-loading="loading">
      <el-table-column prop="doc_no" label="合同号" width="170" />
      <el-table-column prop="supplier_name" label="供应商" min-width="160" />
      <el-table-column label="状态" width="110">
        <template #default="{ row }"><el-tag :type="statusType[row.status]" size="small">{{ statusText[row.status] }}</el-tag></template>
      </el-table-column>
      <el-table-column label="产品行" width="140">
        <template #default="{ row }">{{ row.total_items }} 行 · 过{{ row.passed_items }} 退{{ row.rejected_items }}</template>
      </el-table-column>
      <el-table-column prop="submitter_name" label="提交人" width="110" />
      <el-table-column prop="claimed_by_name" label="审核人" width="110" />
      <el-table-column prop="submitted_at" label="提交时间" width="120" />
      <el-table-column prop="reviewed_at" label="结论时间" width="120" />
      <el-table-column label="操作" width="110" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link type="primary" @click="$router.push(`/qc/review/${row.id}`)">查看</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-if="total > pageSize" layout="prev, pager, next" :total="total"
                   :page-size="pageSize" v-model:current-page="page" @current-change="load"
                   style="margin-top: 14px; justify-content: flex-end" />
  </el-card>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import http from '../../api/http'

const rows = ref([]); const total = ref(0); const page = ref(1); const pageSize = 20
const loading = ref(false)
const filter = reactive({ status: '', keyword: '' })
const stats = ref({})
const statusText = { draft: '草稿', submitted: '待审核', reviewing: '审核中', partial_passed: '部分退回',
                     rejected: '已退回', passed: '已通过', withdrawn: '已撤回' }
const statusType = { draft: 'info', submitted: 'warning', reviewing: 'primary',
                     partial_passed: 'danger', rejected: 'danger', passed: 'success', withdrawn: 'info' }
const statOrder = [
  { value: '', label: '资料总数' },
  { value: 'draft', label: '草稿' },
  { value: 'submitted', label: '已提交待审核' },
  { value: 'reviewing', label: '审核中' },
  { value: 'partial_passed', label: '部分退回' },
  { value: 'rejected', label: '已退回' },
  { value: 'passed', label: '已通过' },
]
const statList = computed(() => statOrder.map((s) => ({
  ...s, count: stats.value[s.value || 'all'] ?? 0,
})))

function pickStatus(v) {
  filter.status = v
  page.value = 1
  load()
}

async function load() {
  loading.value = true
  try {
    const data = await http.get('/qc/docs', { params: { page: page.value, ...filter } })
    rows.value = data.items; total.value = data.total
    stats.value = data.stats || {}
  } finally { loading.value = false }
}
onMounted(load)
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.stat-row { display: flex; gap: 10px; margin-bottom: 14px; flex-wrap: wrap; }
.stat-card {
  flex: 1; min-width: 100px; text-align: center; padding: 12px 6px;
  background: #f7f8fa; border: 1px solid #e8eaee; border-radius: 8px;
  cursor: pointer; transition: all 0.15s; user-select: none;
}
.stat-card:hover { border-color: #b2c7e0; background: #f0f5fb; }
.stat-card.active { border-color: #f5821f; background: #fff7ef; }
.stat-num { font-size: 22px; font-weight: 700; color: #101828; line-height: 1.2; }
.st-submitted .stat-num { color: #d97706; }
.st-reviewing .stat-num { color: #2563eb; }
.st-partial_passed .stat-num, .st-rejected .stat-num { color: #dc2626; }
.st-passed .stat-num { color: #12b76a; }
.stat-label { font-size: 12px; color: #667085; margin-top: 2px; }
.toolbar { display: flex; gap: 12px; margin-bottom: 14px; align-items: center; }
</style>
