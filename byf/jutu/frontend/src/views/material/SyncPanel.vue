<template>
  <div class="sync-panel">
    <div class="sync-head">
      <div class="sync-left">
        <span class="sync-title">行情数据源 / 自动同步（预留）</span>
        <span class="sync-badge" :class="cfg.provider === 'manual' ? 'is-manual' : 'is-api'">
          {{ currentLabel }}
        </span>
      </div>
      <div class="sync-ops">
        <el-button size="small" @click="openDlg">数据源与映射</el-button>
        <el-button size="small" type="primary" plain :loading="busy" @click="trySync">试运行同步</el-button>
      </div>
    </div>
    <p class="sync-desc">
      当前使用合法公开数据，由采购手工登记或导入 JSON。付费接口凭证只放服务器 .env，
      后续开通 Mysteel 后在此切换数据源、填入各牌号指标编码即可，无需改代码或数据库。
    </p>
    <div class="sync-meta">
      <span>牌号映射：<b>{{ cfg.mapping_filled }} / {{ cfg.mapping_total }}</b></span>
      <span>上次同步：<b>{{ cfg.last_run_at || '尚未运行' }}</b></span>
      <span v-if="cfg.last_message">状态：{{ cfg.last_message }}</span>
    </div>

    <el-dialog v-model="dlg" title="行情数据源与自动同步" width="920px" destroy-on-close>
      <el-tabs v-model="tab">
        <el-tab-pane label="数据源" name="source">
          <el-alert type="info" :closable="false" show-icon style="margin-bottom:12px"
            title="凭证不保存在数据库，统一写在服务器 .env；切换数据源需管理员权限。" />
          <div class="prov-grid">
            <div v-for="p in cfg.providers" :key="p.key" class="prov-item"
                 :class="{ active: form.provider === p.key }" @click="form.provider = p.key">
              <div class="prov-name">{{ p.label }}</div>
              <div class="prov-hint">{{ p.hint }}</div>
              <span class="prov-state" :class="p.configured ? 'ok' : 'wait'">
                {{ p.configured ? '已就绪' : '待配置' }}
              </span>
            </div>
          </div>
          <div class="form-line">
            <span>启用自动同步</span>
            <el-switch v-model="form.enabled" />
            <span class="muted">频率</span>
            <el-input v-model="form.cron_note" size="small" style="width:180px" placeholder="每日 08:30" />
          </div>
          <div class="form-line">
            <span>Excel 目录</span>
            <el-input v-model="form.excel_dir" size="small" style="width:360px"
                      placeholder="仅 excel 模式需要，如 /opt/jutu/data/prices" />
          </div>
          <div style="margin-top:14px;text-align:right">
            <el-button type="primary" :loading="busy" @click="saveConfig">保存配置</el-button>
          </div>
        </el-tab-pane>

        <el-tab-pane label="牌号映射" name="mapping">
          <el-alert type="info" :closable="false" show-icon style="margin-bottom:10px"
            title="开通付费接口后，在这里填各牌号对应的外部指标编码；现阶段可留空。" />
          <el-table :data="mappings" size="small" max-height="420" border>
            <el-table-column prop="grade_name" label="内部牌号" width="110" fixed />
            <el-table-column prop="category" label="大类" width="80" />
            <el-table-column label="外部指标编码" width="180">
              <template #default="{ row }"><el-input v-model="row.external_code" size="small" /></template>
            </el-table-column>
            <el-table-column label="外部指标名称" width="180">
              <template #default="{ row }"><el-input v-model="row.external_name" size="small" /></template>
            </el-table-column>
            <el-table-column label="默认地区" width="110">
              <template #default="{ row }"><el-input v-model="row.default_region" size="small" /></template>
            </el-table-column>
            <el-table-column label="默认规格" width="110">
              <template #default="{ row }"><el-input v-model="row.default_spec" size="small" /></template>
            </el-table-column>
          </el-table>
          <div style="margin-top:12px;text-align:right">
            <el-button type="primary" :loading="busy" @click="saveMapping">保存映射</el-button>
          </div>
        </el-tab-pane>

        <el-tab-pane label="同步日志" name="logs">
          <el-table :data="cfg.logs" size="small" max-height="420" border>
            <el-table-column prop="started_at" label="时间" width="155" />
            <el-table-column prop="provider" label="数据源" width="130" />
            <el-table-column label="结果" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'success' ? 'success' : row.status === 'skipped' ? 'info' : 'danger'">
                  {{ row.status === 'success' ? '成功' : row.status === 'skipped' ? '跳过' : '失败' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="fetched" label="拉取" width="65" />
            <el-table-column prop="created" label="新增" width="65" />
            <el-table-column prop="skipped" label="跳过" width="65" />
            <el-table-column prop="message" label="说明" />
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../../api/http'

const busy = ref(false)
const dlg = ref(false)
const tab = ref('source')
const cfg = reactive({
  provider: 'manual', enabled: false, cron_note: '每日 08:30', excel_dir: '',
  last_run_at: '', last_status: 'never', last_message: '',
  providers: [], mapping_total: 0, mapping_filled: 0, logs: [],
})
const form = reactive({ provider: 'manual', enabled: false, cron_note: '', excel_dir: '' })
const mappings = ref([])

const currentLabel = computed(() =>
  (cfg.providers.find(p => p.key === cfg.provider) || {}).label || '手工录入 / 公开数据（当前）')

async function load() {
  const d = await http.get('/material/sync/config')
  Object.assign(cfg, d)
  Object.assign(form, {
    provider: d.provider, enabled: d.enabled, cron_note: d.cron_note, excel_dir: d.excel_dir,
  })
}

async function openDlg() {
  await load()
  mappings.value = await http.get('/material/sync/mapping')
  dlg.value = true
}

async function saveConfig() {
  busy.value = true
  try {
    await http.put('/material/sync/config', { ...form })
    ElMessage.success('数据源配置已保存')
    await load()
  } catch (e) { ElMessage.error(e?.message || '保存失败') }
  finally { busy.value = false }
}

async function saveMapping() {
  busy.value = true
  try {
    const rows = mappings.value.map(m => ({
      id: m.id, external_code: m.external_code, external_name: m.external_name,
      default_region: m.default_region, default_spec: m.default_spec, enabled: m.enabled,
    }))
    await http.put('/material/sync/mapping', { rows })
    ElMessage.success('映射已保存，开通接口后即可直接使用')
    await load()
  } catch (e) { ElMessage.error(e?.message || '保存失败') }
  finally { busy.value = false }
}

async function trySync() {
  busy.value = true
  try {
    const res = await http.post('/material/sync/run', { dry_run: true })
    ElMessage.success(res.message || '试运行完成')
    await load()
  } catch (e) { ElMessage.error(e?.message || '同步失败') }
  finally { busy.value = false }
}

load()
</script>

<style scoped>
.sync-panel{border:1px dashed #cbd5e1;background:#f8fafc;border-radius:8px;padding:12px 14px;margin-top:12px}
.sync-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.sync-left{display:flex;align-items:center;gap:8px}
.sync-title{font-weight:600;color:#334155}
.sync-badge{font-size:11px;padding:2px 8px;border-radius:10px}
.sync-badge.is-manual{background:#e0f2fe;color:#0369a1}
.sync-badge.is-api{background:#dcfce7;color:#15803d}
.sync-ops{display:flex;gap:6px}
.sync-desc{font-size:12px;color:#64748b;margin:6px 0}
.sync-meta{font-size:12px;color:#475569;display:flex;gap:16px;flex-wrap:wrap}
.prov-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}
.prov-item{border:1px solid #e2e8f0;border-radius:8px;padding:10px 12px;cursor:pointer;position:relative;background:#fff}
.prov-item.active{border-color:#2563eb;background:#eff6ff}
.prov-name{font-weight:600;font-size:13px;color:#1e293b;padding-right:60px}
.prov-hint{font-size:11px;color:#64748b;margin-top:3px}
.prov-state{position:absolute;top:10px;right:10px;font-size:11px;padding:1px 7px;border-radius:8px}
.prov-state.ok{background:#dcfce7;color:#15803d}
.prov-state.wait{background:#fef3c7;color:#b45309}
.form-line{display:flex;align-items:center;gap:10px;margin-top:12px;font-size:13px;color:#334155}
.muted{color:#64748b;margin-left:10px}
</style>
