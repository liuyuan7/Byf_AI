<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd"><b>通知与发送队列</b>
        <span class="sub">站内信每条必发不可关；钉钉排队 1 条/秒，月度 1 万条</span></div>
    </template>

    <!-- 配额概览 -->
    <el-row :gutter="12" style="margin-bottom: 16px">
      <el-col :span="6">
        <el-card shadow="never">
          <div class="stat-lbl">本月已发（钉钉）</div>
          <div class="stat-num" :class="quota.usedPct >= 100 ? 'red' : quota.usedPct >= 80 ? 'orange' : ''">
            {{ quota.sent_count }} <span class="small">/ {{ quota.limit_count }}</span>
          </div>
          <el-progress :percentage="quota.usedPct" :status="quota.usedPct >= 100 ? 'exception' : ''"
                       style="margin-top: 6px" />
        </el-card>
      </el-col>
      <el-col :span="4"><el-card shadow="never"><div class="stat-lbl">队列中</div>
        <div class="stat-num">{{ quota.queued }}</div></el-card></el-col>
      <el-col :span="4"><el-card shadow="never"><div class="stat-lbl">待手动推送</div>
        <div class="stat-num">{{ quota.blocked_now }}</div></el-card></el-col>
      <el-col :span="4"><el-card shadow="never"><div class="stat-lbl">失败待重试</div>
        <div class="stat-num">{{ quota.failed_now }}</div></el-card></el-col>
      <el-col :span="6"><el-card shadow="never">
        <div class="stat-lbl">钉钉渠道</div>
        <div class="stat-num" style="font-size: 18px">{{ quota.channel_enabled ? '已启用' : '未配置' }}</div>
        <el-button size="small" plain style="margin-top: 4px" @click="tab = 'channel'">去配置</el-button>
      </el-card></el-col>
    </el-row>

    <el-tabs v-model="tab">
      <!-- 场景与接收人 -->
      <el-tab-pane label="节点接收人" name="receivers">
        <el-table :data="scenes" size="small">
          <el-table-column prop="name" label="场景" width="170" />
          <el-table-column prop="module" label="模块" width="90" />
          <el-table-column label="接收人" min-width="200">
            <template #default="{ row }">
              <el-tag v-for="r in row.receivers" :key="r.id" size="small" style="margin-right: 4px">
                {{ r.receiver_type === 'role' ? `角色:${r.role_name}` : `人员:${r.user_name}` }}
              </el-tag>
              <span v-if="!row.receivers.length" class="dim">未配置（只通知单据关系人）</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="150" fixed="right">
            <template #default="{ row }">
              <el-button size="small" link type="primary" @click="openScene(row)">编辑接收人</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- 消息模板 -->
      <el-tab-pane label="消息模板" name="tpl">
        <el-form label-width="90px" style="max-width: 760px">
          <el-form-item label="场景">
            <el-select v-model="tplScene" style="width: 300px" @change="loadTpl">
              <el-option v-for="s in scenes" :key="s.code" :label="s.name" :value="s.code" />
            </el-select>
          </el-form-item>
          <el-form-item label="标题模板">
            <el-input v-model="tpl.title" />
          </el-form-item>
          <el-form-item label="正文模板">
            <el-input v-model="tpl.body" type="textarea" :rows="7" />
          </el-form-item>
          <el-form-item label="实时预览">
            <div class="preview">{{ preview }}</div>
          </el-form-item>
          <el-button type="primary" :loading="savingTpl" @click="saveTpl">保存模板</el-button>
        </el-form>
      </el-tab-pane>

      <!-- 渠道配置 -->
      <el-tab-pane label="钉钉渠道" name="channel">
        <el-form label-width="120px" style="max-width: 620px">
          <el-form-item label="启用钉钉推送">
            <el-switch v-model="channel.enabled" />
          </el-form-item>
          <el-form-item label="Client ID">
            <el-input v-model="channel.client_id" />
          </el-form-item>
          <el-form-item label="Client Secret">
            <el-input v-model="channel.client_secret" type="password" show-password
                      :placeholder="channel.has_secret ? '已加密存储，留空表示不修改' : '粘贴后保存'" />
          </el-form-item>
          <el-form-item label="AgentId">
            <el-input v-model="channel.agent_id" />
          </el-form-item>
          <div class="dim" style="margin: 0 0 12px 120px">
            凭证加密存储，任何人都无法读回明文，只能重置。最近测试：{{ channel.last_test_at || '未测试' }}
            <el-tag v-if="channel.last_test_ok === true" type="success" size="small">成功</el-tag>
            <el-tag v-else-if="channel.last_test_ok === false" type="danger" size="small">失败</el-tag>
          </div>
          <el-button type="primary" :loading="saving" @click="saveChannel">保存渠道配置</el-button>
          <el-button plain :loading="testing" @click="testChannel">测试发送（只发给我自己）</el-button>
        </el-form>
      </el-tab-pane>

      <!-- 发送队列 -->
      <el-tab-pane label="发送记录" name="queue">
        <div class="toolbar">
          <el-select v-model="qFilter.status" style="width: 160px" @change="loadQueue" clearable placeholder="状态">
            <el-option v-for="(t, k) in qStatus" :key="k" :label="t" :value="k" />
          </el-select>
          <el-input v-model="qFilter.keyword" placeholder="搜单号 / 标题" style="width: 220px" clearable
                    @keyup.enter="loadQueue" />
          <el-button plain @click="loadQueue">刷新（顺带按 1 条/秒消化队列）</el-button>
          <el-button type="warning" plain :disabled="!selected.length" @click="pushSelected">
            手动推送选中（{{ selected.length }}）
          </el-button>
        </div>
        <el-table :data="queueRows" size="small" @selection-change="selected = $event">
          <el-table-column type="selection" width="42" :selectable="(r) => ['blocked', 'failed'].includes(r.status)" />
          <el-table-column prop="time" label="时间" width="100" />
          <el-table-column prop="title" label="标题" min-width="220" />
          <el-table-column prop="ref_no" label="单号" width="150" />
          <el-table-column label="状态" width="120">
            <template #default="{ row }">
              <el-tag :type="qType[row.status]" size="small">{{ qStatus[row.status] }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="error" label="失败原因" min-width="160" />
          <el-table-column prop="sent_at" label="送达" width="100" />
        </el-table>
        <el-pagination v-if="qTotal > 20" layout="prev, pager, next" :total="qTotal"
                       :page-size="20" v-model:current-page="qPage" @current-change="loadQueue"
                       style="margin-top: 12px; justify-content: flex-end" />
      </el-tab-pane>
    </el-tabs>
  </el-card>

  <el-dialog v-model="recvDlg" :title="`接收人：${curScene?.name}`" width="560px">
    <div v-for="(r, i) in recvForm" :key="i" class="recv-row">
      <el-select v-model="r.receiver_type" style="width: 110px" size="small">
        <el-option label="按角色" value="role" /><el-option label="指定人员" value="user" />
      </el-select>
      <el-select v-if="r.receiver_type === 'role'" v-model="r.role_id" size="small" style="width: 300px">
        <el-option v-for="role in allRoles" :key="role.code" :label="role.name" :value="role.id" />
      </el-select>
      <span v-else class="dim" style="margin: 0 10px">按角色配，不写手机号；人事变动自动生效</span>
      <el-button link type="danger" size="small" @click="recvForm.splice(i, 1)">移除</el-button>
    </div>
    <el-button size="small" plain style="margin-top: 10px"
               @click="recvForm.push({ receiver_type: 'role', role_id: null })">+ 加接收人</el-button>
    <template #footer>
      <el-button @click="recvDlg = false">取消</el-button>
      <el-button type="primary" @click="saveReceivers">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api/http'

const tab = ref('receivers')
const scenes = ref([])
const allRoles = ref([])
const quota = ref({ usedPct: 0, sent_count: 0, limit_count: 10000, queued: 0, blocked_now: 0, failed_now: 0 })
const curScene = ref(null)
const recvDlg = ref(false)
const recvForm = ref([])
const tplScene = ref('')
const tpl = reactive({ title: '', body: '' })
const savingTpl = ref(false)
const channel = reactive({ enabled: false, client_id: '', client_secret: '', agent_id: '', has_secret: false,
                           last_test_at: '', last_test_ok: null })
const saving = ref(false)
const testing = ref(false)
const queueRows = ref([]); const qTotal = ref(0); const qPage = ref(1)
const qFilter = reactive({ status: '', keyword: '' })
const selected = ref([])
const qStatus = { queued: '排队中', sending: '发送中', sent: '已发送', failed: '失败',
                  blocked: '超额待推送', fallback: '未送达(站内信已发)', canceled: '已取消' }
const qType = { queued: 'info', sending: 'primary', sent: 'success', failed: 'danger',
                blocked: 'warning', fallback: 'info', canceled: 'info' }

const preview = computed(() => (tpl.body || '')
  .replace(/\{\{\s*doc_no\s*\}\}/g, 'BYF-2026-1112')
  .replace(/\{\{\s*supplier_name\s*\}\}/g, '山东梁山挂车配件厂')
  .replace(/\{\{\s*item_count\s*\}\}/g, '2')
  .replace(/\{\{\s*inquiry_no\s*\}\}/g, '中东-001')
  .replace(/\{\{\s*inquiry_name\s*\}\}/g, '40 台仓栅车')
  .replace(/\{\{\s*[a-z_]+\s*\}\}/g, '…'))

async function loadScenes() {
  scenes.value = await http.get('/admin/notify/scenes')
  if (!tplScene.value && scenes.value.length) { tplScene.value = scenes.value[0].code; loadTpl() }
}

async function loadQuota() {
  const data = await http.get('/admin/notify/queue/summary')
  data.usedPct = Math.round((data.sent_count / (data.limit_count || 10000)) * 100)
  quota.value = data
}

async function loadTpl() {
  const s = scenes.value.find((x) => x.code === tplScene.value)
  if (s) { tpl.title = s.tpl_title; tpl.body = s.tpl_body }
}

function openScene(row) {
  curScene.value = row
  recvForm.value = row.receivers.map((r) => ({ receiver_type: r.receiver_type, role_id: r.role_id }))
  recvDlg.value = true
}

async function saveReceivers() {
  await http.put(`/admin/notify/scenes/${curScene.value.code}/receivers`,
                 { receivers: recvForm.value.filter((r) => r.role_id) })
  ElMessage.success('接收人已更新')
  recvDlg.value = false
  loadScenes()
}

async function saveTpl() {
  savingTpl.value = true
  try {
    await http.put(`/admin/notify/scenes/${tplScene.value}/template`, { title: tpl.title, body: tpl.body })
    ElMessage.success('模板已保存')
    loadScenes()
  } catch { /* 已提示 */ } finally { savingTpl.value = false }
}

async function loadChannel() {
  Object.assign(channel, await http.get('/admin/notify/channel'))
}

async function saveChannel() {
  saving.value = true
  try {
    await http.put('/admin/notify/channel', { ...channel })
    ElMessage.success('已保存')
    loadChannel()
    loadQuota()
  } catch { /* 已提示 */ } finally { saving.value = false }
}

async function testChannel() {
  testing.value = true
  try {
    await http.post('/admin/notify/channel/test')
    ElMessage.success('测试消息已发出，请查收钉钉')
    loadChannel()
  } catch { /* 已提示 */ } finally { testing.value = false }
}

async function loadQueue() {
  // 刷新顺带消费队列（无凭证时立即标失败并写明原因，不会无限排队）
  const params = { page: qPage.value, status: qFilter.status, keyword: qFilter.keyword }
  const data = await http.get('/admin/notify/queue/messages', { params })
  queueRows.value = data.items
  qTotal.value = data.total
  loadQuota()
}

async function pushSelected() {
  await ElMessageBox.confirm(
    `本次手动推送 ${selected.value.length} 条。允许突破月度上限，但仍然按 1 条/秒发送。确认？`,
    '手动推送', { type: 'warning' })
  const res = await http.post('/admin/notify/queue/push', { ids: selected.value.map((r) => r.id) })
  ElMessage.success(res?.message || '已提交推送')
  loadQueue()
}

onMounted(() => {
  loadScenes(); loadQuota(); loadChannel(); loadQueue()
  http.get('/admin/roles').then((rs) => { allRoles.value = rs || [] })
})
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.stat-lbl { color: #98a2b3; font-size: 12px; }
.stat-num { font-size: 26px; font-weight: 700; color: #101828; }
.stat-num .small { font-size: 13px; color: #98a2b3; font-weight: normal; }
.red { color: #dc2626; }
.orange { color: #f5821f; }
.toolbar { display: flex; gap: 10px; margin-bottom: 12px; align-items: center; }
.dim { color: #98a2b3; font-size: 12px; }
.preview { white-space: pre-wrap; background: #f8f9fb; border: 1px solid #e8eaee; border-radius: 6px;
           padding: 12px; min-height: 100px; font-size: 12px; color: #344054; width: 100%; }
.recv-row { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; }
</style>
