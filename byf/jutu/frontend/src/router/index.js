import { createRouter, createWebHistory } from 'vue-router'
import { user } from '../store/user'

const routes = [
  { path: '/login', component: () => import('../views/Login.vue'), meta: { public: true } },
  {
    path: '/',
    component: () => import('../layout/MainLayout.vue'),
    children: [
      { path: '', redirect: () => (user.info?.user_type === 'supplier' ? '/qc/my-docs' : '/messages') },
      { path: 'profile', component: () => import('../views/Profile.vue') },
      { path: 'messages', component: () => import('../views/Messages.vue') },
      // 质检
      { path: 'qc/my-docs', component: () => import('../views/qc/SupplierDocs.vue'), meta: { perm: 'qc:doc:view' } },
      { path: 'qc/pool', component: () => import('../views/qc/InspectorPool.vue'), meta: { perm: 'qc:doc:claim' } },
      { path: 'qc/review/:id', component: () => import('../views/qc/ReviewDetail.vue'), meta: { perm: 'qc:doc:review' } },
      { path: 'qc/all-docs', component: () => import('../views/qc/AllDocs.vue'), meta: { perm: 'qc:doc:view' } },
      // 询价
      { path: 'inq/mine', component: () => import('../views/inq/SalesInquiries.vue'), meta: { perm: 'inq:inquiry:view' } },
      { path: 'inq/purchase', component: () => import('../views/inq/PurchaseQueue.vue'), meta: { perm: 'inq:cost:create' } },
      { path: 'inq/quote', component: () => import('../views/inq/QuoteQueue.vue'), meta: { perm: 'inq:quote:create' } },
      { path: 'inq/overview', component: () => import('../views/inq/Overview.vue'), meta: { perm: 'inq:process:view' } },
      // 材料价格 / 图纸脱敏（共用 material:price:view 权限）
      { path: 'material/price', component: () => import('../views/material/Price.vue'), meta: { perm: 'material:price:view' } },
      { path: 'material/drawing-redact', component: () => import('../views/material/DrawingRedact.vue'), meta: { perm: 'material:price:view' } },
      // 管理后台
      { path: 'admin/users', component: () => import('../views/admin/Users.vue'), meta: { perm: 'admin:user:view' } },
      { path: 'admin/roles', component: () => import('../views/admin/Roles.vue'), meta: { perm: 'admin:role:view' } },
      { path: 'admin/suppliers', component: () => import('../views/admin/Suppliers.vue'), meta: { perm: 'supplier:view' } },
      { path: 'admin/products', component: () => import('../views/admin/Products.vue'), meta: { perm: 'admin:product:view' } },
      { path: 'admin/qc-fields', component: () => import('../views/admin/QcFields.vue'), meta: { perm: 'admin:qcfield:view' } },
      { path: 'admin/notify', component: () => import('../views/admin/Notify.vue'), meta: { perm: 'admin:notify:view' } },
      { path: 'admin/audit', component: () => import('../views/admin/Audit.vue'), meta: { perm: 'admin:audit:view' } },
    ],
  },
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  if (to.meta.public) {
    if (to.path === '/login' && user.token) return '/'
    return true
  }
  if (!user.token) return { path: '/login', query: { next: to.fullPath } }
  if (to.meta.perm && !user.has(to.meta.perm)) return '/messages'
  return true
})

export default router
