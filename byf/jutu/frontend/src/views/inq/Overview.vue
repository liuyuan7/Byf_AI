<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd"><b>询价总览</b><span class="sub">全部询价单一盘棋：卡在谁手里、成本与报价差额</span>
        <el-input v-model="filter.keyword" placeholder="搜单号 / 名称 / 销售" style="width: 240px; margin-left: auto"
                  clearable @keyup.enter="load" @clear="load" /></div>
    </template>
    <el-table :data="rows" v-loading="loading">
      <el-table-column prop="inquiry_no" label="询价单号" width="170" />
      <el-table-column prop="inquiry_name" label="名称" min-width="150" />
      <el-table-column prop="sales_name" label="销售" width="90" />
      <el-table-column label="状态" width="120">
        <template #default="{ row }"><el-tag :type="statusType[row.status]" size="small">{{ statusText[row.status] }}</el-tag></template>
      </el-table-column>
      <el-table-column prop="claimed_by_name" label="采购" width="90" />
      <el-table-column prop="quoter_name" label="报价人" width="90" />
      <el-table-column label="最新成本" width="130">
        <template #default="{ row }">{{ costOf(row) }}</template>
      </el-table-column>
      <el-table-column label="最新报价" width="130">
        <template #default="{ row }">{{ row.quote_version_no ? `v${row.quote_version_no}` : '—' }}</template>
      </el-table-column>
      <el-table-column prop="submitted_at" label="提交时间" width="110" />
      <el-table-column label="操作" width="90" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link type="primary" @click="open(row)">详情</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-if="total > pageSize" layout="prev, pager, next" :total="total"
                   :page-size="pageSize" v-model:current-page="page" @current-change="load"
                   style="margin-top: 14px; justify-content: flex-end" />
  </el-card>

  <el-dialog v-model="dlg" :title="detail?.inquiry_no" width="700px">
    <template v-if="detail">
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="名称">{{ detail.inquiry_name }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ statusText[detail.status] }}</el-descriptions-item>
        <el-descriptions-item label="销售">{{ detail.sales_name }}</el-descriptions-item>
        <el-descriptions-item label="采购">{{ detail.claimed_by_name || '—' }}</el-descriptions-item>
      </el-descriptions>
      <div class="sec">销售附件</div>
      <Attachments biz-type="inq_sales" :biz-id="detail.id" readonly />
      <div class="sec">成本附件<span class="sec-sub">（采购上传，Excel/报价底稿等；无成本权限的人看不到）</span></div>
      <Attachments biz-type="inq_cost" :biz-id="detail.id" readonly />
      <div class="sec">报价附件<span class="sec-sub">（报价员上传的对外报价文件）</span></div>
      <Attachments biz-type="inq_quote" :biz-id="detail.id" readonly />
      <div class="sec">成本版本</div>
      <el-table :data="detail.cost_versions || []" size="small">
        <el-table-column prop="version_no" label="版本" width="70" />
        <el-table-column label="金额" width="130">
          <template #default="{ row }">{{ row.amount }} {{ row.currency }}</template>
        </el-table-column>
        <el-table-column prop="by" label="采购" width="100" />
        <el-table-column prop="time" label="时间" width="110" />
        <el-table-column prop="remark" label="说明" />
      </el-table>
      <div class="sec">报价版本</div>
      <el-table :data="detail.quote_versions || []" size="small">
        <el-table-column prop="version_no" label="版本" width="70" />
        <el-table-column label="金额" width="130">
          <template #default="{ row }">{{ row.amount }} {{ row.currency }}</template>
        </el-table-column>
        <el-table-column prop="by" label="报价人" width="100" />
        <el-table-column prop="time" label="时间" width="110" />
        <el-table-column prop="remark" label="说明" />
      </el-table>
    </template>
  </el-dialog>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import http from '../../api/http'
import Attachments from '../../components/Attachments.vue'

const rows = ref([]); const total = ref(0); const page = ref(1); const pageSize = 20
const loading = ref(false)
const filter = reactive({ keyword: '' })
const dlg = ref(false); const detail = ref(null)
const statusText = { draft: '草稿', submitted: '待采购领取', costing: '采购处理中', quoting: '待报价',
                     quoted: '已报价', closed: '已关闭', withdrawn: '已撤回' }
const statusType = { draft: 'info', submitted: 'warning', costing: 'primary', quoting: 'primary',
                     quoted: 'success', closed: 'info', withdrawn: 'info' }

function costOf(row) { return row.cost_version_no ? `v${row.cost_version_no}` : '—' }

async function load() {
  loading.value = true
  try {
    const data = await http.get('/inq/inquiries', { params: { scope: 'all', page: page.value, ...filter } })
    rows.value = data.items; total.value = data.total
  } finally { loading.value = false }
}

async function open(row) {
  detail.value = await http.get(`/inq/inquiries/${row.id}`)
  dlg.value = true
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.sec { font-weight: 600; margin: 14px 0 6px; font-size: 13px; color: #344054; }
.sec-sub { font-weight: normal; font-size: 11px; color: #98a2b3; }
</style>
