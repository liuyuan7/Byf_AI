<template>
  <el-card shadow="never">
    <template #header>
      <div class="hd">
        <b>消息中心</b>
        <span class="sub">每条通知都有一份站内信；钉钉没收到也不影响这里看到</span>
        <el-button size="small" plain style="margin-left: auto" @click="readAll">全部标记已读</el-button>
      </div>
    </template>

    <div class="toolbar">
      <el-radio-group v-model="filter.unread" @change="load">
        <el-radio-button :value="''">全部</el-radio-button>
        <el-radio-button value="1">仅未读</el-radio-button>
      </el-radio-group>
      <el-radio-group v-model="filter.module" @change="load">
        <el-radio-button value="">全部类型</el-radio-button>
        <el-radio-button value="qc">质检</el-radio-button>
        <el-radio-button value="inquiry">询价</el-radio-button>
        <el-radio-button value="system">系统</el-radio-button>
      </el-radio-group>
      <el-input v-model="filter.keyword" placeholder="搜标题 / 单号" style="width: 220px" clearable
                @keyup.enter="load" @clear="load" />
    </div>

    <el-table :data="rows" v-loading="loading" @row-click="open" style="cursor: pointer">
      <el-table-column label="标题" min-width="320">
        <template #default="{ row }">
          <span :class="{ unread: !row.read }">{{ row.title }}</span>
          <el-tag v-if="!row.read" type="danger" size="small" style="margin-left: 8px">未读</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="ref_no" label="关联单据" width="180" />
      <el-table-column prop="time" label="时间" width="130" />
    </el-table>
    <el-pagination v-if="total > pageSize" layout="prev, pager, next" :total="total"
                   :page-size="pageSize" v-model:current-page="page" @current-change="load"
                   style="margin-top: 14px; justify-content: flex-end" />

    <el-dialog v-model="dlg" :title="current?.title" width="560px">
      <div class="meta" v-if="current">
        {{ current.time }} · 关联单据 {{ current.ref_no || '—' }}
      </div>
      <div class="body">{{ current?.content }}</div>
      <div class="ding" v-if="dingStatus">钉钉投递状态：{{ dingStatus }}</div>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import http from '../api/http'

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const filter = reactive({ unread: '', module: '', keyword: '' })
const dlg = ref(false)
const current = ref(null)
const dingStatus = ref('')

async function load() {
  loading.value = true
  try {
    const data = await http.get('/messages', {
      params: { page: page.value, unread: filter.unread, module: filter.module, keyword: filter.keyword },
    })
    rows.value = data.items
    total.value = data.total
  } finally { loading.value = false }
}

async function open(row) {
  const data = await http.post(`/messages/${row.id}/read`)
  current.value = data
  dingStatus.value = data.dingtalk_status || ''
  dlg.value = true
  load()
}

async function readAll() {
  await http.post('/messages/read-all')
  load()
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; align-items: center; gap: 10px; }
.hd .sub { font-size: 12px; color: #98a2b3; font-weight: normal; }
.toolbar { display: flex; gap: 12px; margin-bottom: 14px; align-items: center; }
.unread { font-weight: 600; }
.meta { color: #98a2b3; font-size: 12px; margin-bottom: 10px; }
.body { white-space: pre-wrap; background: #f8f9fb; border: 1px solid #e8eaee; border-radius: 6px;
        padding: 14px; line-height: 1.9; font-size: 13px; color: #344054; }
.ding { margin-top: 10px; color: #667085; font-size: 12px; }
</style>
