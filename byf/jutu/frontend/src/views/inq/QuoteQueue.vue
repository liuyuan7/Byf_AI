<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd">
        <b>报价处理</b>
        <span class="sub">结合成本与老板给的价格出对客户的报价；支持多版本</span>
        <el-radio-group v-model="tab" style="margin-left: auto" @change="load">
          <el-radio-button value="quoting">待报价 ({{ quoteCount }})</el-radio-button>
          <el-radio-button value="quoted">已报价</el-radio-button>
        </el-radio-group>
      </div>
    </template>
    <el-table :data="rows" v-loading="loading">
      <el-table-column prop="inquiry_no" label="询价单号" width="180" />
      <el-table-column prop="inquiry_name" label="名称" min-width="160" />
      <el-table-column prop="sales_name" label="销售" width="100" />
      <el-table-column label="报价" width="120">
        <template #default="{ row }">{{ row.quote_version_no ? `v${row.quote_version_no}` : '—' }}</template>
      </el-table-column>
      <el-table-column prop="status" label="状态" width="110">
        <template #default="{ row }"><el-tag :type="row.status === 'quoting' ? 'warning' : 'success'" size="small">{{ row.status === 'quoting' ? '待报价' : '已报价' }}</el-tag></template>
      </el-table-column>
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link type="primary" @click="open(row)">
            {{ row.status === 'quoting' ? '去报价' : '重新报价' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>
  </el-card>

  <el-dialog v-model="dlg" :title="detail?.inquiry_no" width="720px">
    <template v-if="detail">
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="名称">{{ detail.inquiry_name }}</el-descriptions-item>
        <el-descriptions-item label="销售">{{ detail.sales_name }}</el-descriptions-item>
        <el-descriptions-item label="备注" :span="2">{{ detail.remark || '—' }}</el-descriptions-item>
      </el-descriptions>
      <div class="sec">销售附件</div>
      <Attachments biz-type="inq_sales" :biz-id="detail.id" readonly />
      <div class="sec">成本附件<span class="sec-sub">（采购上传，只读参考）</span></div>
      <Attachments biz-type="inq_cost" :biz-id="detail.id" readonly />
      <div class="sec">成本参考（不可对外）</div>
      <el-table :data="detail.cost_versions || []" size="small">
        <el-table-column prop="version_no" label="版本" width="70" />
        <el-table-column label="金额" width="130">
          <template #default="{ row }">{{ row.amount }} {{ row.currency }}</template>
        </el-table-column>
        <el-table-column prop="by" label="采购" width="100" />
        <el-table-column prop="remark" label="说明" />
      </el-table>
      <div class="sec">我的报价附件<span class="sec-sub">（对外报价文件，Excel/PDF 等）</span></div>
      <Attachments biz-type="inq_quote" :biz-id="detail.id" />
      <div class="sec">历史报价</div>
      <el-table :data="detail.quote_versions || []" size="small">
        <el-table-column prop="version_no" label="版本" width="70" />
        <el-table-column label="金额" width="130">
          <template #default="{ row }">{{ row.amount }} {{ row.currency }}</template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column prop="remark" label="说明" />
      </el-table>
      <el-form inline style="margin-top: 14px">
        <el-form-item label="报价合计">
          <el-input-number v-model="quoteForm.amount" :min="0" :precision="2" style="width: 160px" />
        </el-form-item>
        <el-form-item label="币种">
          <el-select v-model="quoteForm.currency" style="width: 100px">
            <el-option value="USD" /><el-option value="EUR" /><el-option value="CNY" />
          </el-select>
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="quoteForm.remark" style="width: 240px" placeholder="有效期、付款条件等" />
        </el-form-item>
      </el-form>
      <div style="text-align: right">
        <el-button type="primary" :loading="saving" @click="submit">提交报价（销售立刻收到通知）</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../../api/http'
import Attachments from '../../components/Attachments.vue'

const tab = ref('quoting')
const rows = ref([])
const loading = ref(false)
const dlg = ref(false)
const detail = ref(null)
const saving = ref(false)
const quoteForm = reactive({ amount: null, currency: 'USD', remark: '' })
const quoteCount = computed(() => rows.value.filter((r) => r.status === 'quoting').length)

async function load() {
  loading.value = true
  try {
    const params = tab.value === 'quoting' ? { scope: 'quoting' } : { scope: 'all', status: 'quoted' }
    rows.value = (await http.get('/inq/inquiries', { params })).items
  } finally { loading.value = false }
}

async function open(row) {
  detail.value = await http.get(`/inq/inquiries/${row.id}`)
  Object.assign(quoteForm, { amount: null, currency: 'USD', remark: '' })
  dlg.value = true
}

async function submit() {
  saving.value = true
  try {
    const data = await http.post(`/inq/inquiries/${detail.value.id}/quote`, { ...quoteForm })
    ElMessage.success(data.message)
    dlg.value = false
    load()
  } catch { /* 已提示 */ } finally { saving.value = false }
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.sec { font-weight: 600; margin: 14px 0 6px; font-size: 13px; color: #344054; }
.sec-sub { font-weight: normal; font-size: 11px; color: #98a2b3; }
</style>
