<template>
  <el-card shadow="never" v-if="doc">
    <template #header>
      <div class="hd">
        <el-button link @click="$router.push('/qc/pool')">← 返回</el-button>
        <b>审核：{{ doc.doc_no }}</b>
        <el-tag size="small">{{ doc.supplier_name }}</el-tag>
        <el-tag size="small" type="info">{{ doc.total_items }} 行</el-tag>
        <span class="countdown" v-if="remainText">剩余时间 {{ remainText }}</span>
        <div style="margin-left: auto">
          <el-button plain @click="release" v-if="canReview">退回公共池</el-button>
          <el-button type="primary" :loading="saving" :disabled="!canReview" @click="submitReview">
            提交结论
          </el-button>
        </div>
      </div>
    </template>

    <el-alert v-if="!canReview" type="warning" :closable="false" style="margin-bottom: 12px"
              :title="doc.status === 'reviewing'
                ? '该任务已被其他人领取，只能查看'
                : '该单不在审核中，仅可查看历史结论'" />

    <div class="sec">单据级字段</div>
    <el-descriptions :column="3" border size="small">
      <el-descriptions-item v-for="(v, k) in doc.doc_values" :key="k" :label="k">{{ v }}</el-descriptions-item>
      <el-descriptions-item v-if="!Object.keys(doc.doc_values || {}).length" label="—">无</el-descriptions-item>
    </el-descriptions>

    <div class="sec">逐产品行给结论（支持部分退回：退回必须写原因）</div>
    <div v-for="(item, idx) in doc.items" :key="item.id" class="item-card">
      <div class="item-head">
        <b>第 {{ idx + 1 }} 行</b>
        <el-tag size="small" style="margin-left: 8px">{{ item.product_code }}</el-tag>
        <span class="dim">{{ item.product_name }} · 批次 {{ item.batch_no }}</span>
        <el-tag v-if="item.result === 'passed'" type="success" size="small" style="margin-left: 8px">已通过</el-tag>
        <el-tag v-else-if="item.result === 'rejected'" type="danger" size="small" style="margin-left: 8px">
          已退回：{{ item.reject_reason }}
        </el-tag>
      </div>
      <el-descriptions :column="3" border size="small" style="margin-bottom: 8px">
        <el-descriptions-item v-for="(v, k) in item.field_values" :key="k" :label="k">{{ v }}</el-descriptions-item>
        <el-descriptions-item v-if="!Object.keys(item.field_values || {}).length" label="—">无检测值</el-descriptions-item>
      </el-descriptions>
      <div class="att-line"><span class="dim">附件：</span>
        <Attachments biz-type="qc_item" :biz-id="item.id" readonly />
      </div>
      <div v-if="canReview && item.result !== 'passed'" class="actions">
        <el-radio-group v-model="reviewMap[item.id]" :disabled="item.result === 'passed'">
          <el-radio-button value="passed">通过</el-radio-button>
          <el-radio-button value="rejected">退回</el-radio-button>
        </el-radio-group>
        <el-input v-if="reviewMap[item.id] === 'rejected'" v-model="reasonMap[item.id]"
                  type="textarea" :rows="2" placeholder="退回原因：哪个东西 + 什么问题 + 怎么改（供应商整改的唯一依据）"
                  style="margin-top: 8px; max-width: 640px" />
      </div>
    </div>

    <div class="sec">审核留痕</div>
    <el-table :data="doc.logs" size="small">
      <el-table-column prop="time" label="时间" width="110" />
      <el-table-column prop="operator" label="操作人" width="110" />
      <el-table-column prop="action" label="动作" width="150" />
      <el-table-column prop="item" label="对象" width="180" />
      <el-table-column prop="result" label="结论" width="90" />
      <el-table-column prop="reason" label="原因/备注" min-width="220" />
    </el-table>
  </el-card>
</template>

<script setup>
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api/http'
import Attachments from '../../components/Attachments.vue'

const route = useRoute()
const router = useRouter()
const doc = ref(null)
const saving = ref(false)
const reviewMap = reactive({})
const reasonMap = reactive({})
const remainText = ref('')
let timer = null

const canReview = computed(() => doc.value?.can_review)

function tick() {
  if (!doc.value?.timeout_at) return remainText.value
  const ms = new Date(doc.value.timeout_at).getTime() - Date.now()
  if (ms <= 0) return '已超时，即将释放'
  const m = Math.floor(ms / 60000)
  return m >= 60 ? `${Math.floor(m / 60)} 小时 ${m % 60} 分` : `${m} 分钟`
}

async function load() {
  doc.value = await http.get(`/qc/docs/${route.params.id}`)
  doc.value.items.forEach((i) => {
    if (i.result === 'pending' && doc.value.can_review) reviewMap[i.id] = 'passed'
  })
  remainText.value = tick()
}

async function release() {
  await ElMessageBox.confirm('退回公共池后别人可以领取，你已看的内容保留。确认退回？', '退回公共池')
  await http.post(`/qc/docs/${route.params.id}/release`)
  ElMessage.success('已退回公共池')
  router.push('/qc/pool')
}

async function submitReview() {
  const results = doc.value.items
    .filter((i) => i.result !== 'passed')
    .map((i) => ({ item_id: i.id, result: reviewMap[i.id] || 'passed', reason: reasonMap[i.id] || '' }))
  if (!results.length) return ElMessage.warning('没有需要给出结论的行')
  for (const r of results) {
    if (r.result === 'rejected' && !r.reason.trim()) {
      return ElMessage.warning('退回必须写明原因：哪个东西 + 什么问题 + 怎么改')
    }
  }
  const rejected = results.filter((r) => r.result === 'rejected').length
  await ElMessageBox.confirm(
    `确认提交？通过 ${results.length - rejected} 行，退回 ${rejected} 行。提交后供应商立刻收到通知，且不能反悔。`,
    '提交结论',
  )
  saving.value = true
  try {
    const data = await http.post(`/qc/docs/${route.params.id}/review`, { results })
    ElMessage.success(data.message)
    router.push('/qc/pool')
  } catch { /* 已提示 */ } finally { saving.value = false }
}

onMounted(() => {
  load()
  timer = setInterval(() => { remainText.value = tick() }, 30000)
})
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.countdown { color: #dc2626; font-size: 12px; margin-left: 8px; }
.sec { font-weight: 600; color: #344054; margin: 16px 0 8px; font-size: 14px; }
.item-card { border: 1px solid #e8eaee; border-radius: 8px; padding: 12px 14px; margin-bottom: 12px; }
.item-head { display: flex; align-items: center; margin-bottom: 8px; }
.dim { color: #667085; font-size: 12px; }
.att-line { display: flex; align-items: flex-start; gap: 6px; }
.actions { margin-top: 8px; }
</style>
