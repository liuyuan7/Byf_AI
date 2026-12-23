<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd">
        <b>我的询价单</b>
        <span class="sub">单号可以含中文；成本附件你看不到，这是设计不是 bug</span>
        <el-button type="primary" style="margin-left: auto" @click="openCreate">新建询价</el-button>
      </div>
    </template>
    <div class="toolbar">
      <el-input v-model="filter.keyword" placeholder="搜单号 / 名称" style="width: 220px" clearable
                @keyup.enter="load" @clear="load" />
    </div>
    <el-table :data="rows" v-loading="loading">
      <el-table-column prop="inquiry_no" label="询价单号" width="180" />
      <el-table-column prop="inquiry_name" label="名称" min-width="180" />
      <el-table-column label="状态" width="120">
        <template #default="{ row }"><el-tag :type="statusType[row.status]" size="small">{{ statusText[row.status] }}</el-tag></template>
      </el-table-column>
      <el-table-column label="报价" width="140">
        <template #default="{ row }">{{ row.quote_version_no ? `v${row.quote_version_no}` : '—' }}</template>
      </el-table-column>
      <el-table-column prop="submitted_at" label="提交时间" width="120" />
      <el-table-column label="操作" width="230" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link type="primary" @click="openDetail(row)">详情</el-button>
          <el-button v-if="canEdit(row)" size="small" link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button v-if="['draft', 'submitted', 'withdrawn'].includes(row.status)" size="small" link
                     type="success" @click="submit(row)">提交</el-button>
          <el-button v-if="row.status === 'submitted'" size="small" link type="warning"
                     @click="withdraw(row)">撤回</el-button>
          <el-button v-if="['draft', 'withdrawn'].includes(row.status)" size="small" link type="danger"
                     @click="del(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-if="total > pageSize" layout="prev, pager, next" :total="total"
                   :page-size="pageSize" v-model:current-page="page" @current-change="load"
                   style="margin-top: 14px; justify-content: flex-end" />
  </el-card>

  <el-dialog v-model="dlg" :title="detail?.inquiry_no" width="640px">
    <template v-if="detail">
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="询价单名称" :span="2">{{ detail.inquiry_name }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ statusText[detail.status] }}</el-descriptions-item>
        <el-descriptions-item label="提交人">{{ detail.sales_name }}</el-descriptions-item>
        <el-descriptions-item label="备注" :span="2">{{ detail.remark || '—' }}</el-descriptions-item>
      </el-descriptions>
      <div class="sec">销售附件</div>
      <Attachments biz-type="inq_sales" :biz-id="detail.id" readonly />
      <div class="sec">报价记录（{{ (detail.quote_versions || []).length }} 个版本）</div>
      <el-table :data="detail.quote_versions || []" size="small">
        <el-table-column prop="version_no" label="版本" width="70" />
        <el-table-column label="报价金额" width="130">
          <template #default="{ row }">{{ row.amount }} {{ row.currency }}</template>
        </el-table-column>
        <el-table-column prop="by" label="报价人" width="100" />
        <el-table-column prop="time" label="时间" width="110" />
        <el-table-column prop="remark" label="说明" />
      </el-table>
      <el-alert v-if="detail.cost_versions === null" type="info" :closable="false" style="margin-top: 10px"
                title="成本信息对你不可见（权限控制）。需要底价请线下沟通，或由老板决定披露。" />
    </template>
  </el-dialog>

  <el-dialog v-model="createDlg" :title="form.id ? '编辑询价' : '新建询价'" width="520px">
    <el-form label-width="100px">
      <el-form-item label="询价单号" required>
        <el-input v-model="form.inquiry_no" placeholder="可含中文，如：中东-1116-仓栅车" />
      </el-form-item>
      <el-form-item label="询价单名称" required>
        <el-input v-model="form.inquiry_name" placeholder="一句话说清是什么生意" />
      </el-form-item>
      <el-form-item label="备注">
        <el-input v-model="form.remark" type="textarea" :rows="2"
                  placeholder="客户要求、交期、目标价区间等" />
      </el-form-item>
      <el-form-item label="附件">
        <div style="width: 100%">
          <Attachments ref="attRef" biz-type="inq_sales" :biz-id="form.id" defer />
        </div>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="createDlg = false">取消</el-button>
      <el-button plain @click="save">保存草稿</el-button>
      <el-button type="primary" @click="save(true)">保存并提交</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api/http'
import Attachments from '../../components/Attachments.vue'

const rows = ref([]); const total = ref(0); const page = ref(1); const pageSize = 20
const loading = ref(false)
const filter = reactive({ keyword: '' })
const dlg = ref(false)
const detail = ref(null)
const createDlg = ref(false)
const form = reactive({ id: null, inquiry_no: '', inquiry_name: '', remark: '' })
const attRef = ref(null)
const statusText = { draft: '草稿', submitted: '待采购领取', costing: '采购处理中', quoting: '待报价',
                     quoted: '已报价', closed: '已关闭', withdrawn: '已撤回' }
const statusType = { draft: 'info', submitted: 'warning', costing: 'primary', quoting: 'primary',
                     quoted: 'success', closed: 'info', withdrawn: 'info' }

async function load() {
  loading.value = true
  try {
    const data = await http.get('/inq/inquiries', { params: { scope: 'mine', page: page.value, ...filter } })
    rows.value = data.items; total.value = data.total
  } finally { loading.value = false }
}

function openCreate() {
  Object.assign(form, { id: null, inquiry_no: '', inquiry_name: '', remark: '' })
  attRef.value?.reset()
  createDlg.value = true
}

// 草稿/待领取/已撤回 都可编辑（采购领取后锁定）
function canEdit(row) {
  return ['draft', 'submitted', 'withdrawn'].includes(row.status)
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id, inquiry_no: row.inquiry_no, inquiry_name: row.inquiry_name, remark: row.remark || '',
  })
  attRef.value?.reset()
  createDlg.value = true
}

async function del(row) {
  await ElMessageBox.confirm(
    `删除「${row.inquiry_no}」后不可恢复（附件保留在服务器）。确认删除？`,
    '删除询价单', { type: 'warning' })
  await http.delete(`/inq/inquiries/${row.id}`)
  ElMessage.success('已删除')
  load()
}

async function save(submit) {
  if (!form.inquiry_no.trim() || !form.inquiry_name.trim()) return ElMessage.warning('单号和名称都是必填')
  try {
    let data
    if (form.id) data = await http.put(`/inq/inquiries/${form.id}`, { ...form })
    else data = await http.post('/inq/inquiries', { ...form })
    form.id = data.id
    // 新选的附件随单据一起上传（单个失败不阻塞，会提示补传）
    await attRef.value?.flush(data.id)
    if (submit) {
      await http.post(`/inq/inquiries/${data.id}/submit`)
      ElMessage.success('已提交，采购员会收到通知')
      createDlg.value = false
    } else {
      ElMessage.success('草稿已保存')
    }
    load()
  } catch { /* 已提示 */ }
}

async function openDetail(row) {
  detail.value = await http.get(`/inq/inquiries/${row.id}`)
  dlg.value = true
}

async function submit(row) {
  await http.post(`/inq/inquiries/${row.id}/submit`)
  ElMessage.success('已提交'); load()
}

async function withdraw(row) {
  await ElMessageBox.confirm('采购尚未领取，撤回后可修改重新提交。确认？', '撤回')
  await http.post(`/inq/inquiries/${row.id}/withdraw`)
  load()
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.toolbar { display: flex; gap: 12px; margin-bottom: 14px; }
.sec { font-weight: 600; margin: 14px 0 6px; font-size: 13px; color: #344054; }
.hint { color: #98a2b3; font-size: 12px; }
</style>
