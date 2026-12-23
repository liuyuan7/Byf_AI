<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd">
        <b>我的质检资料</b>
        <span class="sub">合同号是资料的身份，一个合同多产品多批次；被退回的只改退回的行</span>
        <el-button type="primary" style="margin-left: auto" @click="openCreate">上传质检资料</el-button>
      </div>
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
      <el-input v-model="filter.keyword" placeholder="搜合同号" style="width: 200px" clearable
                @keyup.enter="load" @clear="load" />
    </div>

    <el-table :data="rows" v-loading="loading">
      <el-table-column prop="doc_no" label="合同号" width="170" />
      <el-table-column label="状态" width="110">
        <template #default="{ row }"><el-tag :type="statusType[row.status]" size="small">{{ statusText[row.status] || row.status }}</el-tag></template>
      </el-table-column>
      <el-table-column label="产品行" width="150">
        <template #default="{ row }">{{ row.total_items }} 行 · 过{{ row.passed_items }} 退{{ row.rejected_items }}</template>
      </el-table-column>
      <el-table-column prop="claimed_by_name" label="审核人" width="110" />
      <el-table-column prop="submitted_at" label="提交时间" width="120" />
      <el-table-column prop="reviewed_at" label="结论时间" width="120" />
      <el-table-column label="操作" width="220" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link type="primary" @click="openEdit(row)">详情 / 整改</el-button>
          <el-button v-if="row.status === 'submitted'" size="small" link type="warning"
                     @click="withdraw(row)">撤回</el-button>
          <el-button v-if="row.status === 'draft'" size="small" link type="danger" @click="del(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-if="total > pageSize" layout="prev, pager, next" :total="total"
                   :page-size="pageSize" v-model:current-page="page" @current-change="load"
                   style="margin-top: 14px; justify-content: flex-end" />
  </el-card>

  <!-- 新建 / 编辑 -->
  <el-dialog v-model="dlg" :title="form.id ? '编辑质检资料' : '上传质检资料'" width="880px" top="4vh">
    <el-form label-width="90px">
      <el-form-item label="合同号" required>
        <el-input v-model="form.doc_no" :disabled="!!form.id" placeholder="全系统唯一，填过会被拒绝"
                  style="width: 300px" />
        <span class="hint" v-if="!form.id">填错了不要重建，联系管理员处理</span>
      </el-form-item>
      <el-form-item label="备注">
        <el-input v-model="form.remark" type="textarea" :rows="1" style="width: 500px" />
      </el-form-item>
    </el-form>

    <el-divider content-position="left">产品行（每行 = 产品 × 批次）</el-divider>
    <div v-for="(item, idx) in form.items" :key="idx" class="item-card">
      <div class="item-head">
        <b>第 {{ idx + 1 }} 行</b>
        <span v-if="item._result === 'passed'" class="ok">已通过（锁定，不可改）</span>
        <span v-else-if="item._result === 'rejected'" class="bad">
          被退回：{{ item._reason || '按原因整改后重新提交' }}
        </span>
        <el-button link type="danger" size="small" style="margin-left: auto"
                   v-if="canRemoveRow(item)" @click="form.items.splice(idx, 1)">删除本行</el-button>
      </div>
      <el-form inline>
        <el-form-item label="产品配置">
          <el-select v-model="item.product_id" filterable placeholder="搜索编码或名称" style="width: 320px"
                     :disabled="item.id && item._result === 'passed'">
            <el-option v-for="p in products" :key="p.id"
                       :label="`${p.code} · ${p.name}（${p.family_name}）`" :value="p.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="批次号" required>
          <el-input v-model="item.batch_no" style="width: 130px" placeholder="分批交货必填" />
        </el-form-item>
      </el-form>
      <template v-if="itemFields(item.product_id).length">
        <div class="sub-title">检测项（按该产品的字段模板）</div>
        <QcFieldInputs :fields="itemFields(item.product_id)" :model="item.field_values"
                       :disabled="item.id && item._result === 'passed'" />
      </template>
      <div class="sub-title">附件</div>
      <Attachments v-if="form.id && item.id" biz-type="qc_item" :biz-id="item.id" />
      <div v-else class="hint">保存草稿后可为该行上传附件</div>
    </div>
    <el-button plain style="margin-top: 8px" @click="addRow">+ 添加产品行</el-button>

    <div style="margin-top: 14px">
      <el-button @click="dlg = false">取消</el-button>
      <el-button plain :loading="saving" @click="save(false)">保存草稿</el-button>
      <el-button type="primary" :loading="saving" @click="save(true)">保存并提交</el-button>
    </div>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api/http'
import QcFieldInputs from '../../components/QcFieldInputs.vue'
import Attachments from '../../components/Attachments.vue'

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const filter = reactive({ status: '', keyword: '' })
const stats = ref({})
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
const products = ref([])
const fieldsCache = ref({})   // family_id -> fields
const dlg = ref(false)
const saving = ref(false)
const form = reactive({ id: null, doc_no: '', remark: '', items: [] })
const docStatus = ref('draft')

const statusText = { draft: '草稿', submitted: '待审核', reviewing: '审核中', partial_passed: '部分退回',
                     rejected: '已退回', passed: '已通过', withdrawn: '已撤回' }
const statusType = { draft: 'info', submitted: 'warning', reviewing: 'primary',
                     partial_passed: 'danger', rejected: 'danger', passed: 'success', withdrawn: 'info' }

async function load() {
  loading.value = true
  try {
    const data = await http.get('/qc/docs', { params: { page: page.value, ...filter } })
    rows.value = data.items
    total.value = data.total
    stats.value = data.stats || {}
  } finally { loading.value = false }
}

async function loadProducts() {
  products.value = (await http.get('/products', { params: { page_size: 200 } })).items
}

function itemFields(pid) {
  const p = products.value.find((x) => x.id === pid)
  if (!p) return []
  const fid = p.family_id
  return fieldsCache.value[fid] || []
}

async function ensureFields(pid) {
  const p = products.value.find((x) => x.id === pid)
  if (!p) return
  const fid = p.family_id
  if (!fieldsCache.value[fid]) {
    fieldsCache.value[fid] = await http.get(`/families/${fid}/fields`)
  }
}

function blankRow() {
  return { product_id: null, batch_no: '1', field_values: {} }
}

function canRemoveRow(item) {
  if (!form.id) return true
  if (!item.id) return true
  return item._result === 'rejected' || docStatus.value === 'draft'
}

function openCreate() {
  Object.assign(form, { id: null, doc_no: '', remark: '', items: [blankRow()] })
  docStatus.value = 'draft'
  dlg.value = true
}

async function openEdit(row) {
  const data = await http.get(`/qc/docs/${row.id}`)
  Object.assign(form, {
    id: data.id, doc_no: data.doc_no, remark: data.remark,
    items: data.items.map((i) => ({
      id: i.id, product_id: i.product_id, batch_no: i.batch_no,
      field_values: { ...(i.field_values || {}) },
      _result: i.result, _reason: i.reject_reason,
    })),
  })
  docStatus.value = data.status
  data.items.forEach((i) => ensureFieldsLoad(i.product_id))
  dlg.value = true
}

async function ensureFieldsLoad(pid) { await ensureFields(pid) }

function addRow() {
  form.items.push(blankRow())
}

async function save(submit) {
  if (!form.doc_no.trim()) return ElMessage.warning('合同号必填')
  for (const [idx, it] of form.items.entries()) {
    if (!it.product_id) return ElMessage.warning(`第 ${idx + 1} 行请选择产品`)
    if (!String(it.batch_no || '').trim()) return ElMessage.warning(`第 ${idx + 1} 行批次号必填`)
    await ensureFields(it.product_id)
  }
  saving.value = true
  try {
    const payload = {
      doc_no: form.doc_no.trim(), remark: form.remark,
      items: form.items.map((i) => ({
        id: i.id, product_id: i.product_id, batch_no: i.batch_no, field_values: i.field_values,
      })),
    }
    let data
    if (form.id) {
      data = await http.put(`/qc/docs/${form.id}`, payload)
    } else {
      data = await http.post('/qc/docs', payload)
    }
    if (submit) {
      await http.post(`/qc/docs/${data.id}/submit`)
      ElMessage.success('已提交，等待质检员领取')
    } else {
      ElMessage.success('草稿已保存')
    }
    dlg.value = false
    load()
  } catch { /* 已提示 */ } finally { saving.value = false }
}

async function withdraw(row) {
  await ElMessageBox.confirm('撤回后回到草稿状态，可修改后重新提交。确认撤回？', '撤回')
  await http.post(`/qc/docs/${row.id}/withdraw`)
  load()
}

async function del(row) {
  await ElMessageBox.confirm('确认删除这份草稿？', '删除', { type: 'warning' })
  await http.delete(`/qc/docs/${row.id}`)
  load()
}

onMounted(() => { load(); loadProducts() })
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
.item-card { border: 1px solid #e8eaee; border-radius: 8px; padding: 12px 14px; margin-bottom: 12px; }
.item-head { display: flex; align-items: center; margin-bottom: 8px; }
.ok { color: #12b76a; font-size: 12px; margin-left: 10px; }
.bad { color: #dc2626; font-size: 12px; margin-left: 10px; }
.sub-title { font-size: 12px; color: #667085; margin: 8px 0 4px; font-weight: 600; }
.hint { color: #98a2b3; font-size: 11px; margin-left: 10px; }
</style>
