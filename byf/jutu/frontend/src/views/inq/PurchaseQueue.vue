<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd">
        <b>询价处理（采购）</b>
        <span class="sub">领取后锁定 8 小时；成本附件只有采购、报价员、老板能看</span>
        <el-radio-group v-model="tab" style="margin-left: auto" @change="load">
          <el-radio-button value="pool">待领取 ({{ poolCount }})</el-radio-button>
          <el-radio-button value="mine">我处理中 ({{ mineCount }})</el-radio-button>
        </el-radio-group>
      </div>
    </template>
    <el-table :data="rows" v-loading="loading">
      <el-table-column prop="inquiry_no" label="询价单号" width="180" />
      <el-table-column prop="inquiry_name" label="名称" min-width="160" />
      <el-table-column prop="sales_name" label="销售" width="100" />
      <el-table-column label="状态" width="120">
        <template #default="{ row }"><el-tag :type="statusType[row.status]" size="small">{{ statusText[row.status] }}</el-tag></template>
      </el-table-column>
      <el-table-column prop="submitted_at" label="提交时间" width="120" />
      <el-table-column label="操作" width="200" fixed="right">
        <template #default="{ row }">
          <el-button v-if="row.status === 'submitted'" type="primary" size="small" @click="claim(row)">领取</el-button>
          <el-button v-else size="small" link type="primary" @click="openProcess(row)">成本处理</el-button>
        </template>
      </el-table-column>
    </el-table>
  </el-card>

  <el-dialog v-model="dlg" :title="detail?.inquiry_no" width="720px">
    <template v-if="detail">
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="名称">{{ detail.inquiry_name }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ statusText[detail.status] }}</el-descriptions-item>
        <el-descriptions-item label="备注" :span="2">{{ detail.remark || '—' }}</el-descriptions-item>
      </el-descriptions>
      <div class="sec">销售附件（客户询价原文）</div>
      <Attachments biz-type="inq_sales" :biz-id="detail.id" readonly />
      <div class="sec">我的处理附件（成本附件）</div>
      <Attachments biz-type="inq_cost" :biz-id="detail.id" />
      <div class="sec">历史成本版本</div>
      <el-table :data="detail.cost_versions || []" size="small">
        <el-table-column prop="version_no" label="版本" width="70" />
        <el-table-column label="金额" width="130">
          <template #default="{ row }">{{ row.amount }} {{ row.currency }}</template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column prop="time" label="时间" width="110" />
        <el-table-column prop="remark" label="说明" />
      </el-table>
      <el-form inline style="margin-top: 14px">
        <el-form-item label="成本合计">
          <el-input-number v-model="costForm.amount" :min="0" :precision="2" style="width: 160px" />
        </el-form-item>
        <el-form-item label="币种">
          <el-select v-model="costForm.currency" style="width: 100px">
            <el-option value="CNY" /><el-option value="USD" /><el-option value="EUR" />
          </el-select>
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="costForm.remark" style="width: 260px" placeholder="核算口径、有效期等" />
        </el-form-item>
      </el-form>
      <div style="text-align: right">
        <el-button plain @click="costWithdraw" v-if="detail.status === 'quoting'">撤回本次成本（回到处理中）</el-button>
        <el-button plain @click="release" v-if="detail.status === 'costing'">退回公共池</el-button>
        <el-button type="primary" :loading="saving" @click="submitCost" v-if="detail.status === 'costing'">
          提交成本（进入待报价）
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api/http'
import Attachments from '../../components/Attachments.vue'

const tab = ref('pool')
const rows = ref([])
const loading = ref(false)
const dlg = ref(false)
const detail = ref(null)
const saving = ref(false)
const costForm = reactive({ amount: null, currency: 'CNY', remark: '' })
const statusText = { submitted: '待采购领取', costing: '采购处理中', quoting: '待报价', quoted: '已报价' }
const statusType = { submitted: 'warning', costing: 'primary', quoting: 'primary', quoted: 'success' }

const poolCount = computed(() => rows.value.filter((r) => r.status === 'submitted').length)
const mineCount = computed(() => rows.value.filter((r) => r.status === 'costing').length)

async function load() {
  loading.value = true
  try {
    const params = tab.value === 'pool' ? { scope: 'pool' } : { scope: 'all', status: 'costing' }
    const data = await http.get('/inq/inquiries', { params })
    rows.value = data.items
  } finally { loading.value = false }
}

async function claim(row) {
  const data = await http.post(`/inq/inquiries/${row.id}/claim`)
  ElMessage.success(data.message)
  await openProcess(row)
}

async function openProcess(row) {
  detail.value = await http.get(`/inq/inquiries/${row.id}`)
  Object.assign(costForm, { amount: null, currency: 'CNY', remark: '' })
  dlg.value = true
}

async function submitCost() {
  saving.value = true
  try {
    const data = await http.post(`/inq/inquiries/${detail.value.id}/cost`, { ...costForm })
    ElMessage.success(data.message)
    dlg.value = false
    tab.value = 'mine'
    load()
  } catch { /* 已提示 */ } finally { saving.value = false }
}

async function costWithdraw() {
  await ElMessageBox.confirm('撤回后回到「处理中」，可以改了重新提交。确认？', '撤回成本')
  await http.post(`/inq/inquiries/${detail.value.id}/cost/withdraw`)
  ElMessage.success('已撤回')
  await openProcess(detail.value)
}

async function release() {
  await ElMessageBox.confirm('退回公共池后别人可以领取。确认？', '退回公共池')
  await http.post(`/inq/inquiries/${detail.value.id}/release`)
  dlg.value = false
  tab.value = 'pool'
  load()
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.sec { font-weight: 600; margin: 14px 0 6px; font-size: 13px; color: #344054; }
</style>
