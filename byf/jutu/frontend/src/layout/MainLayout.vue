<template>
  <el-container style="min-height: 100vh">
    <el-aside width="210px" class="aside">
      <div class="brand-box">
        <div class="brand-name">聚途</div>
        <div class="brand-sub">BYF · JuTu</div>
      </div>
      <el-menu :default-active="$route.path" router background-color="#0f2a4a"
               text-color="#c7d2e0" active-text-color="#f5821f" class="menu">
        <el-menu-item v-for="m in menus" :key="m.path" :index="m.path">
          <el-icon><component :is="m.icon" /></el-icon>
          <span>{{ m.title }}</span>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="topbar">
        <div class="crumb">{{ currentTitle }}</div>
        <div class="right">
          <el-badge :value="unread" :hidden="!unread" class="bell" @click="$router.push('/messages')">
            <el-icon :size="18"><Bell /></el-icon>
          </el-badge>
          <el-dropdown @command="onCommand">
            <span class="who">
              {{ user.info?.name }}
              <el-tag size="small" type="info" style="margin-left: 6px">{{ user.info?.user_type_display || '用户' }}</el-tag>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="profile">个人设置</el-dropdown-item>
                <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-header>
      <el-main class="main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import http from '../api/http'
import { user } from '../store/user'

const route = useRoute()
const router = useRouter()
const unread = ref(0)
let timer = null

const allMenus = [
  { path: '/qc/my-docs', title: '我的质检资料', icon: 'UploadFilled', perm: 'qc:doc:view', supplierOnly: true },
  { path: '/qc/pool', title: '质检公共池', icon: 'BellFilled', perm: 'qc:doc:claim' },
  { path: '/qc/all-docs', title: '质检总览', icon: 'DataAnalysis', perm: 'qc:doc:view', hideForSupplier: true },
  { path: '/inq/mine', title: '我的询价单', icon: 'Document', perm: 'inq:inquiry:view' },
  { path: '/inq/purchase', title: '询价处理', icon: 'ShoppingCart', perm: 'inq:cost:create' },
  { path: '/inq/quote', title: '报价处理', icon: 'PriceTag', perm: 'inq:quote:create' },
  { path: '/inq/overview', title: '询价总览', icon: 'TrendCharts', perm: 'inq:process:view' },
  { path: '/material/price', title: '材料价格', icon: 'Coin', perm: 'material:price:view', hideForSupplier: true },
  { path: '/material/drawing-redact', title: '图纸脱敏', icon: 'EditPen', perm: 'material:price:view', hideForSupplier: true },
  { path: '/admin/users', title: '用户管理', icon: 'User', perm: 'admin:user:view' },
  { path: '/admin/roles', title: '角色与权限', icon: 'Key', perm: 'admin:role:view' },
  { path: '/admin/suppliers', title: '供应商档案', icon: 'OfficeBuilding', perm: 'supplier:view' },
  { path: '/admin/products', title: '产品配置', icon: 'Box', perm: 'admin:product:view' },
  { path: '/admin/qc-fields', title: '质检字段配置', icon: 'List', perm: 'admin:qcfield:view' },
  { path: '/admin/notify', title: '通知与发送队列', icon: 'ChatDotRound', perm: 'admin:notify:view' },
  { path: '/admin/audit', title: '审计日志', icon: 'Memo', perm: 'admin:audit:view' },
]

const menus = computed(() => {
  const isSupplier = user.info?.user_type === 'supplier'
  return allMenus.filter((m) => {
    if (!user.has(m.perm)) return false
    if (m.supplierOnly && !isSupplier) return false
    if (m.hideForSupplier && isSupplier) return false
    return true
  })
})

const currentTitle = computed(
  () => allMenus.find((m) => m.path === route.path)?.title || '聚途平台',
)

async function poll() {
  try {
    const data = await http.get('/messages/unread-count')
    unread.value = data.total || 0
  } catch { /* 静默 */ }
}

function onCommand(cmd) {
  if (cmd === 'profile') router.push('/profile')
  if (cmd === 'logout') {
    http.post('/auth/logout').catch(() => {})
    user.logout()
    location.href = '/login'
  }
}

onMounted(() => {
  poll()
  timer = setInterval(poll, 30000)
})
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.aside { background: #0f2a4a; }
.brand-box { padding: 22px 0 14px; text-align: center; }
.brand-name { color: #fff; font-size: 26px; font-weight: 800; letter-spacing: 6px; }
.brand-sub { color: #f5821f; font-size: 11px; letter-spacing: 2px; margin-top: 3px; }
.menu { border-right: none; }
.topbar {
  background: #fff; display: flex; align-items: center; justify-content: space-between;
  border-bottom: 1px solid #e8eaee; height: 54px;
}
.crumb { font-size: 15px; font-weight: 600; color: #101828; }
.right { display: flex; align-items: center; gap: 18px; }
.bell { cursor: pointer; display: flex; }
.who { cursor: pointer; color: #344054; font-size: 13px; display: flex; align-items: center; }
.main { background: #f5f6f8; padding: 18px 22px; }
</style>
