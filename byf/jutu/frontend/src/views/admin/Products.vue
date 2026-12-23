<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd"><b>产品配置</b>
        <span class="sub">左：产品族（挂质检字段）｜右：配置编码（规格身份，改规格 = 发新版本）</span></div>
    </template>
    <el-row :gutter="16">
      <el-col :span="8">
        <el-card shadow="never" :body-style="{ padding: '8px 0' }">
          <template #header>
            <div class="hd"><b>产品族</b>
              <el-button size="small" type="primary" style="margin-left: auto" @click="openFam">新建族</el-button></div>
          </template>
          <div v-for="f in families" :key="f.id" class="fam-row" :class="{ active: curFam?.id === f.id }"
               @click="selectFam(f)">
            <div><b>{{ f.name }}</b> <span class="dim">{{ f.code }}</span></div>
            <span class="cnt">{{ f.product_count }} 个配置 · {{ f.field_count }} 个字段</span>
          </div>
        </el-card>
      </el-col>
      <el-col :span="16">
        <el-card shadow="never" v-if="curFam">
          <template #header>
            <div class="hd">
              <b>{{ curFam.name }} 的配置编码</b>
              <el-button type="primary" size="small" style="margin-left: auto" @click="openProd()">新建配置</el-button>
              <el-button size="small" plain style="margin-left: 8px"
                         @click="$router.push('/admin/qc-fields')">配质检字段</el-button>
            </div>
          </template>
          <el-table :data="products" size="small">
            <el-table-column prop="code" label="配置编码" width="150" />
            <el-table-column prop="name" label="名称" min-width="130" />
            <el-table-column label="规格" min-width="180">
              <template #default="{ row }">{{ JSON.stringify(row.spec) }}</template>
            </el-table-column>
            <el-table-column label="版本" width="100">
              <template #default="{ row }">
                v{{ row.version }}
                <el-tag v-if="row.is_current" type="success" size="small">当前</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="180" fixed="right">
              <template #default="{ row }">
                <el-button size="small" link type="primary" @click="openProd(row)">编辑</el-button>
                <el-button size="small" link @click="delProd(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
        <el-empty v-else description="先选择左侧产品族" />
      </el-col>
    </el-row>
  </el-card>

  <el-dialog v-model="famDlg" :title="famForm.id ? '编辑产品族' : '新建产品族'" width="420px">
    <el-form label-width="90px">
      <el-form-item label="族编码" required><el-input v-model="famForm.code" :disabled="!!famForm.id" /></el-form-item>
      <el-form-item label="族名称" required><el-input v-model="famForm.name" /></el-form-item>
      <el-form-item label="备注"><el-input v-model="famForm.remark" /></el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="famDlg = false">取消</el-button>
      <el-button type="primary" @click="saveFam">保存</el-button>
    </template>
  </el-dialog>

  <el-dialog v-model="prodDlg" :title="prodForm.id ? '编辑配置' : '新建配置'" width="560px">
    <el-form label-width="110px">
      <el-form-item label="配置编码" required>
        <el-input v-model="prodForm.code" :disabled="!!prodForm.id" placeholder="如 CP-001-L16-HD，唯一" />
      </el-form-item>
      <el-form-item label="产品名称" required><el-input v-model="prodForm.name" /></el-form-item>
      <el-form-item label="规格参数">
        <el-input v-model="specText" type="textarea" :rows="3"
                  placeholder='JSON，如 {"length": 1600, "material": "Q345"}' />
      </el-form-item>
      <el-alert v-if="prodForm.id && prodForm.is_current" type="warning" :closable="false"
                title="修改规格会发布新版本：旧版本保留用于解释历史单据，只有新版本能被选用于新单据"
                style="margin-bottom: 10px" />
    </el-form>
    <template #footer>
      <el-button @click="prodDlg = false">取消</el-button>
      <el-button plain v-if="prodForm.id" @click="saveProd(false)">仅改名称/备注</el-button>
      <el-button type="primary" @click="saveProd(true)">保存{{ prodForm.id ? '（发布新版本）' : '' }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api/http'

const families = ref([])
const products = ref([])
const curFam = ref(null)
const famDlg = ref(false)
const prodDlg = ref(false)
const famForm = reactive({ id: null, code: '', name: '', remark: '' })
const prodForm = reactive({ id: null, code: '', name: '', spec: {}, is_current: true })
const specText = ref('')

async function loadFamilies() {
  families.value = (await http.get('/families', { params: { page_size: 100 } })).items
  if (curFam.value) {
    curFam.value = families.value.find((f) => f.id === curFam.value.id) || null
  }
}

async function selectFam(f) {
  curFam.value = f
  products.value = (await http.get('/products', { params: { family_id: f.id, all_versions: 1, page_size: 100 } })).items
}

function openFam() {
  Object.assign(famForm, { id: null, code: '', name: '', remark: '' })
  famDlg.value = true
}

async function saveFam() {
  if (!famForm.code || !famForm.name) return ElMessage.warning('编码和名称必填')
  try {
    if (famForm.id) await http.put(`/families/${famForm.id}`, { ...famForm })
    else await http.post('/families', { ...famForm })
    ElMessage.success('已保存')
    famDlg.value = false
    loadFamilies()
  } catch { /* 已提示 */ }
}

function openProd(row) {
  if (row) {
    Object.assign(prodForm, { id: row.id, code: row.code, name: row.name, spec: row.spec, is_current: row.is_current })
    specText.value = JSON.stringify(row.spec || {})
  } else {
    Object.assign(prodForm, { id: null, code: '', name: '', spec: {}, is_current: true })
    specText.value = '{}'
  }
  prodDlg.value = true
}

async function saveProd(newVersion) {
  if (!prodForm.code || !prodForm.name) return ElMessage.warning('编码和名称必填')
  let spec = {}
  try { spec = specText.value ? JSON.parse(specText.value) : {} }
  catch { return ElMessage.error('规格参数不是合法 JSON') }
  try {
    if (prodForm.id) {
      await http.put(`/products/${prodForm.id}`, {
        new_version: newVersion, name: prodForm.name, spec,
      })
      ElMessage.success('已保存（新版本已发布，旧版本保留）')
    } else {
      await http.post('/products', { family_id: curFam.value.id, code: prodForm.code, name: prodForm.name, spec })
      ElMessage.success('已创建')
    }
    prodDlg.value = false
    loadFamilies()
    selectFam(curFam.value)
  } catch { /* 已提示 */ }
}

async function delProd(row) {
  await ElMessageBox.confirm('确认删除该配置？已被质检资料引用的不能删。', '删除', { type: 'warning' })
  await http.delete(`/products/${row.id}`)
  loadFamilies()
  selectFam(curFam.value)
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
.dim { color: #98a2b3; font-size: 12px; margin-left: 6px; }
</style>
