<template>
  <div class="atts">
    <div class="rows">
      <div v-for="a in allRows" :key="a._pending ? `p${a._key}` : a.id" class="att">
        <el-icon><Document /></el-icon>
        <a v-if="!a._pending" @click="download(a)">{{ a.file_name }}</a>
        <span v-else class="name">{{ a.file_name }}</span>
        <span class="size">{{ (a.size / 1024).toFixed(0) }} KB</span>
        <el-tag v-if="a._pending" size="small" type="warning">待上传</el-tag>
        <el-button v-if="!readonly" link type="danger" size="small" @click="del(a)">删除</el-button>
      </div>
      <div v-if="!allRows.length" class="empty">暂无附件</div>
    </div>
    <el-upload v-if="!readonly && (bizId || defer)" :show-file-list="false" :auto-upload="false"
               :on-change="upload" :disabled="uploading" multiple>
      <el-button size="small" plain :loading="uploading">上传附件</el-button>
      <template #tip>
        <div class="tip">支持 PDF / JPG / PNG / Office / ZIP，单个 ≤ {{ 50 }}MB<template v-if="defer && !bizId">；选中的文件会在保存单据时自动上传</template></div>
      </template>
    </el-upload>
    <div v-if="!bizId && !defer && !readonly" class="tip">先保存单据后才能上传附件</div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../api/http'

const props = defineProps({
  bizType: String,
  bizId: [Number, String],
  readonly: Boolean,
  // defer=true：还没有单据 ID 时也允许选文件，先暂存在本地，
  // 保存单据后由父组件调用 flush(单据ID) 统一上传
  defer: Boolean,
})
const rows = ref([])
const pending = ref([])
const uploading = ref(false)
let seq = 0

const allRows = computed(() => [...rows.value, ...pending.value])

async function load() {
  if (!props.bizId) { rows.value = []; return }
  rows.value = (await http.get('/files/by-biz', { params: { biz_type: props.bizType, biz_id: props.bizId } })) || []
}

async function upload(file) {
  // 已有单据 ID：直接传服务器；没有：暂存，保存时由父组件 flush
  if (props.bizId) {
    uploading.value = true
    try {
      const fd = new FormData()
      fd.append('file', file.raw)
      fd.append('biz_type', props.bizType)
      fd.append('biz_id', props.bizId)
      await http.post('/files', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
      ElMessage.success('上传成功')
      load()
    } catch { /* 已提示 */ } finally { uploading.value = false }
  } else {
    pending.value.push({ _pending: true, _key: ++seq, file_name: file.name, size: file.size, raw: file.raw })
  }
}

async function del(a) {
  if (a._pending) {
    pending.value = pending.value.filter((x) => x._key !== a._key)
    return
  }
  await http.post(`/files/${a.id}/delete`)
  load()
}

/** 保存单据后调用：把暂存的文件全部传到该单据名下，返回成功数量 */
async function flush(bizId) {
  if (!pending.value.length) return 0
  let okCount = 0
  uploading.value = true
  try {
    for (const f of pending.value) {
      try {
        const fd = new FormData()
        fd.append('file', f.raw)
        fd.append('biz_type', props.bizType)
        fd.append('biz_id', bizId)
        await http.post('/files', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
        okCount++
      } catch { /* 单个失败已提示，继续传其余 */ }
    }
    if (okCount < pending.value.length) {
      ElMessage.warning(`有 ${pending.value.length - okCount} 个附件上传失败，可稍后补传`)
    }
    pending.value = []
    props.bizId ? await load() : null
    return okCount
  } finally { uploading.value = false }
}

async function download(a) {
  const resp = await fetch(`/api/files/${a.id}`, {
    headers: { Authorization: `Bearer ${localStorage.getItem('jutu_token')}` },
  })
  if (!resp.ok) { ElMessage.error('下载失败'); return }
  const blob = await resp.blob()
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = a.file_name
  link.click()
  URL.revokeObjectURL(url)
}

watch(() => props.bizId, load)
onMounted(load)
defineExpose({ flush, reset: () => { pending.value = [] } })
</script>

<style scoped>
.att { display: flex; align-items: center; gap: 8px; padding: 5px 0; font-size: 13px; }
.att a, .name { color: #175cd3; cursor: pointer; }
.name { cursor: default; }
.size { color: #98a2b3; font-size: 11px; }
.empty { color: #98a2b3; font-size: 12px; padding: 4px 0; }
.tip { color: #98a2b3; font-size: 11px; margin-top: 4px; }
</style>
