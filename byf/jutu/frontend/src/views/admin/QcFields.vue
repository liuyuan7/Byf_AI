<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd"><b>质检字段配置</b>
        <span class="sub">字段挂在产品族上，同族所有配置共用；上百产品时用搜索定位</span></div>
    </template>
    <el-row :gutter="16">
      <el-col :span="7">
        <el-card shadow="never" :body-style="{ padding: '8px 0' }">
          <template #header>
            <el-input v-model="kw" placeholder="搜索产品族" size="small" @input="loadFamilies" />
          </template>
          <div v-for="f in families" :key="f.id" class="fam-row" :class="{ active: curFam?.id === f.id }"
               @click="selectFam(f)">
            <div><b>{{ f.name }}</b></div>
            <span class="cnt">{{ f.field_count }} 个字段</span>
          </div>
        </el-card>
      </el-col>
      <el-col :span="17">
        <el-card shadow="never" v-if="curFam">
          <template #header>
            <div class="hd"><b>{{ curFam.name }} — 字段（分组折叠见下方分组标题）</b>
              <el-button type="primary" size="small" style="margin-left: auto" @click="addRow">+ 加字段</el-button>
              <el-button size="small" :loading="saving" @click="save">保存字段</el-button>
            </div>
          </template>
          <div v-for="g in ['doc', 'item', 'common']" :key="g" class="group">
            <div class="g-title">{{ groupText[g] }}</div>
            <el-table :data="rowsByGroup(g)" size="small">
              <el-table-column label="字段编码" width="150">
                <template #default="{ row }"><el-input v-model="row.code" size="small" :disabled="row.locked" /></template>
              </el-table-column>
              <el-table-column label="名称" width="150">
                <template #default="{ row }"><el-input v-model="row.label" size="small" /></template>
              </el-table-column>
              <el-table-column label="类型" width="110">
                <template #default="{ row }">
                  <el-select v-model="row.ftype" size="small" :disabled="row.locked">
                    <el-option v-for="(t, k) in types" :key="k" :label="t" :value="k" />
                  </el-select>
                </template>
              </el-table-column>
              <el-table-column label="必填" width="60">
                <template #default="{ row }"><el-checkbox v-model="row.required" size="small" /></template>
              </el-table-column>
              <el-table-column label="单位" width="80">
                <template #default="{ row }"><el-input v-model="row.unit" size="small" /></template>
              </el-table-column>
              <el-table-column label="下限" width="90">
                <template #default="{ row }"><el-input-number v-model="row.min_value" size="small" :controls="false" style="width: 70px" /></template>
              </el-table-column>
              <el-table-column label="上限" width="90">
                <template #default="{ row }"><el-input-number v-model="row.max_value" size="small" :controls="false" style="width: 70px" /></template>
              </el-table-column>
              <el-table-column label="操作" width="70">
                <template #default="{ $index }">
                  <el-button size="small" link type="danger" :disabled="rows[findIndex($index, g)]?.locked"
                             @click="removeRow(findIndex($index, g))">删</el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </el-card>
        <el-empty v-else description="先选择左侧产品族" />
      </el-col>
    </el-row>
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../../api/http'

const families = ref([])
const curFam = ref(null)
const rows = ref([])
const kw = ref('')
const saving = ref(false)
const groupText = { doc: '单据级（合同号等，整份资料共用）', item: '检测项（这个产品验什么）', common: '通用（日期/机构/备注）' }
const types = { text: '文本', textarea: '多行', number: '数值', date: '日期', select: '单选', multi: '多选', bool: '是/否' }

async function loadFamilies() {
  families.value = (await http.get('/families', { params: { page_size: 200, keyword: kw.value } })).items
}

async function selectFam(f) {
  curFam.value = f
  rows.value = await http.get(`/families/${f.id}/fields`)
}

function rowsByGroup(g) { return rows.value.filter((r) => r.fgroup === g) }

function findIndex(localIdx, g) {
  let seen = -1
  for (let i = 0; i < rows.value.length; i++) {
    if (rows.value[i].fgroup === g) {
      seen += 1
      if (seen === localIdx) return i
    }
  }
  return -1
}

function addRow() {
  rows.value.push({ fgroup: 'item', code: '', label: '', ftype: 'number', required: true,
                    unit: '', min_value: null, max_value: null, sort: rows.value.length })
}

function removeRow(idx) { rows.value.splice(idx, 1) }

async function save() {
  for (const [i, r] of rows.value.entries()) {
    if (!r.code.trim()) return ElMessage.warning(`第 ${i + 1} 行字段编码为空`)
  }
  saving.value = true
  try {
    const payload = rows.value.map((r, i) => ({ ...r, sort: i }))
    rows.value = await http.put(`/families/${curFam.value.id}/fields`, { fields: payload })
    ElMessage.success('已保存，供应商下次上传即按新模板')
    loadFamilies()
  } catch { /* 已提示 */ } finally { saving.value = false }
}

onMounted(loadFamilies)
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.fam-row { padding: 10px 14px; cursor: pointer; border-left: 3px solid transparent; }
.fam-row:hover { background: #f5f6f8; }
.fam-row.active { background: #ecf3fd; border-left-color: #175cd3; }
.cnt { color: #98a2b3; font-size: 12px; }
.g-title { font-weight: 600; color: #475467; font-size: 13px; margin: 12px 0 6px; }
</style>
