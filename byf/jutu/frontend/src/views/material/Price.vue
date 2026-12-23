<template>
  <div class="mp-root" v-loading="loading">
    <div class="top">
      <div class="top-in">
        <div class="brand">
          <h1>材料价格与到厂成本核算</h1>
          <p>半挂车汽配 · 钢材 / 铝材 / 铜材　<span class="save-tip">（全平台共用一份数据，实时同步）</span></p>
        </div>
        <div class="save-tip">聚途平台 · 数据已接入服务端</div>
      </div>
      <div class="nav">
        <button :class="{ active: tab === 'calc' }" @click="tab = 'calc'">到厂成本核算</button>
        <button :class="{ active: tab === 'trend' }" @click="tab = 'trend'">价格走势</button>
        <button :class="{ active: tab === 'verify' }" @click="tab = 'verify'">手动核准</button>
      </div>
    </div>

    <div class="wrap">
      <!-- 到厂成本核算 -->
      <section v-show="tab === 'calc'">
        <div class="card">
          <h2><span class="left">核算一笔到厂成本</span><span class="sec-tag">① 选材料 → ② 带行情价 → ③ 选运费 → ④ 比价</span></h2>
          <p class="desc">行情价取所选条件下报价日期最新的一条；运费优先用你填的实际运费，未填用线路预估价。</p>
          <div class="grid g4">
            <div><label>金属大类</label><select v-model="cCat"><option value="">全部大类</option><option v-for="c in catOptions" :key="c" :value="c">{{ c }}</option></select></div>
            <div><label>材料牌号</label><select v-model="cGrade"><option v-for="g in calcGradeOptions" :key="g.id" :value="g.id">{{ gradeLabel(g) }}</option></select></div>
            <div><label>地区</label><select v-model="cRegion"><option value="">全部地区</option><option v-for="r in regionOptions" :key="r" :value="r">{{ r }}</option></select></div>
            <div><label>规格</label><select v-model="cSpec"><option value="">全部规格</option><option v-for="s in specOptions" :key="s" :value="s">{{ s }}</option></select></div>
          </div>
          <div class="grid g4" style="margin-top:14px">
            <div><label>运费线路</label><select v-model="cRoute"><option value="">不选线路</option><option v-for="r in DB.routes" :key="r.id" :value="r.id">{{ r.origin }} → {{ r.destination }}（{{ fmt(r.price) }}/吨）</option></select></div>
            <div><label>实际运费（元/吨，可空）</label><input v-model="cFreight" type="number" step="0.01" placeholder="留空用线路预估"></div>
            <div><label>实际成交价（元/吨，可空）</label><input v-model="cDeal" type="number" step="0.01" placeholder="供应商实际报价"></div>
            <div><label>报价单材料价（可空）</label><select v-model="cQuote"><option value="">不填</option><option v-for="q in approvedQuoteOptions" :key="q.id" :value="q.id">{{ q.quote_no }} · {{ fmt(q.price) }} 元/吨 ({{ q.quote_date }})</option></select></div>
          </div>
          <div class="grid g4" style="margin-top:14px">
            <div><label>采购数量（吨，可空）</label><input v-model="cQty" type="number" step="0.001" placeholder="用于算总差额"></div>
          </div>

          <div class="result" v-if="calcInfo.show" style="margin-top:16px">
            <h3>核算结果</h3>
            <div class="res-grid">
              <div class="res-item"><div class="lbl">当前行情价（含税）</div><div class="val" v-html="fmt(calcInfo.market.price) + ' ' + kindBadge(calcInfo.market.kind)"></div></div>
              <div class="res-item"><div class="lbl">运费（{{ calcInfo.freightType }}）</div><div class="val">{{ fmt(calcInfo.useFreight) }}</div></div>
              <div class="res-item hl"><div class="lbl">估算到厂成本</div><div class="val">{{ fmt(calcInfo.est) }}</div></div>
              <div class="res-item"><div class="lbl">实际成交价</div><div class="val">{{ calcInfo.deal != null ? fmt(calcInfo.deal) : '—' }}</div></div>
            </div>
            <div class="cmp">
              <div :class="'cmp-item ' + calcInfo.cmp1.cls"><div class="t">行情价 vs 实际成交价</div><div class="d">{{ calcInfo.cmp1.text }}</div></div>
              <div :class="'cmp-item ' + calcInfo.cmp2.cls"><div class="t">报价单材料价 vs 实际成交价</div><div class="d">{{ calcInfo.cmp2.text }}</div></div>
            </div>
            <div class="desc" style="margin:12px 0 0" v-html="calcInfo.source"></div>
          </div>
          <div class="note" v-html="calcInfo.hint"></div>
        </div>
      </section>

      <!-- 价格走势 -->
      <section v-show="tab === 'trend'">
        <div class="card">
          <h2><span class="left">价格走势</span><span class="sec-tag">按报价日期画折线 · 全平台历史数据</span></h2>
          <p class="desc">三条线分别是行情价、实际成交价、已核准的报价单材料价，用来看历史涨跌和三价差距。</p>
          <div class="filters">
            <select v-model="tCat"><option value="">全部大类</option><option v-for="c in catOptions" :key="c" :value="c">{{ c }}</option></select>
            <select v-model="tGrade"><option value="">全部牌号</option><option v-for="g in trendGradeOptions" :key="g.id" :value="g.id">{{ gradeLabel(g) }}</option></select>
            <input v-model="tRegion" placeholder="地区（可空）">
            <button class="btn btn-p btn-sm" @click="drawTrend">绘制走势</button>
          </div>
          <div style="margin-top:16px"><canvas ref="trendCanvas" class="trend-canvas"></canvas></div>
          <div class="legend" v-html="trendLegend"></div>
          <div v-if="trendEmpty" class="empty" v-html="trendEmpty"></div>
        </div>
      </section>

      <!-- 手动核准 -->
      <section v-show="tab === 'verify'">
        <div class="card">
          <h2><span class="left">① 报价单材料价登记与核准</span><span class="sec-tag">待核准 {{ pendingQuoteCount }} 条 / 共 {{ DB.quotes.length }} 条</span></h2>
          <p class="desc">报价单里的材料价外部拿不到，人工登记后须点「核准」才生效；未核准的不进入核算和走势。</p>
          <div class="grid g4">
            <div><label>牌号 *</label><select v-model="fQuote.grade_id"><option v-for="g in DB.grades" :key="g.id" :value="g.id">{{ gradeLabel(g) }}</option></select></div>
            <div><label>报价单号 *</label><input v-model="fQuote.quote_no" placeholder="XJ1326100201"></div>
            <div><label>材料价（元/吨）*</label><input v-model="fQuote.price" type="number" step="0.01" placeholder="3500"></div>
            <div><label>报价日期 *</label><input v-model="fQuote.quote_date" type="date"></div>
          </div>
          <div class="grid g3" style="margin-top:14px">
            <div><label>地区</label><input v-model="fQuote.region" placeholder="玉环"></div>
            <div><label>规格</label><input v-model="fQuote.spec" placeholder="Φ41-60"></div>
            <div><label>备注</label><input v-model="fQuote.note" placeholder="客户/项目"></div>
          </div>
          <div style="margin-top:16px"><button class="btn btn-p" :disabled="saving" @click="addQuote">登记报价单材料价</button></div>
          <div class="divider"></div>
          <div class="scroll">
            <table>
              <thead><tr><th>状态</th><th>报价单号</th><th>牌号/规格</th><th>地区</th><th>材料价</th><th>报价日期</th><th>备注</th><th>核准人</th><th>操作</th></tr></thead>
              <tbody>
                <tr v-for="q in sortedQuotes" :key="q.id">
                  <td><span :class="'tag ' + statusTag(q.status)">{{ statusText(q.status) }}</span></td>
                  <td><b>{{ q.quote_no }}</b></td>
                  <td>{{ gradeName(q.grade_id) }} {{ q.spec }}</td>
                  <td>{{ q.region }}</td>
                  <td><b>{{ fmt(q.price) }}</b></td>
                  <td>{{ q.quote_date }}</td>
                  <td>{{ q.note }}</td>
                  <td>{{ q.reviewed_by || '—' }}</td>
                  <td>
                    <button v-if="q.status !== 'approved'" class="btn btn-ok btn-sm" @click="reviewQuote(q, 'approved')">核准</button>
                    <button v-else class="btn btn-g btn-sm" @click="reviewQuote(q, 'pending')">撤销</button>
                    <button v-if="q.status !== 'rejected'" class="btn btn-g btn-sm" @click="reviewQuote(q, 'rejected')">驳回</button>
                    <button class="btn btn-d btn-sm" @click="del('quotes', q.id)">删</button>
                  </td>
                </tr>
                <tr v-if="!DB.quotes.length"><td colspan="9" class="empty">没有报价单材料价记录</td></tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="two-col">
          <div class="card">
            <h2><span class="left">② 行情价登记</span></h2>
            <p class="desc">外部查到的市场价，登记即全平台生效，不需核准；每次录入留一条历史。</p>
            <div class="grid g2">
              <div><label>牌号 *</label><select v-model="fPrice.grade_id"><option v-for="g in DB.grades" :key="g.id" :value="g.id">{{ gradeLabel(g) }}</option></select></div>
              <div><label>地区 *（杭州/玉环…）</label><input v-model="fPrice.region" placeholder="杭州"></div>
            </div>
            <div class="grid g2" style="margin-top:12px">
              <div><label>钢厂</label><input v-model="fPrice.mill" placeholder="淮钢"></div>
              <div><label>规格</label><input v-model="fPrice.spec" placeholder="Φ41-60"></div>
            </div>
            <div class="grid g2" style="margin-top:12px">
              <div><label>含税价（元/吨）*</label><input v-model="fPrice.price" type="number" step="0.01" placeholder="3480"></div>
              <div><label>报价日期 *</label><input v-model="fPrice.quote_date" type="date"></div>
            </div>
            <div class="grid g2" style="margin-top:12px">
              <div><label>数据性质</label><select v-model="fPrice.kind"><option value="实价">实价（公开挂牌）</option><option value="参照">参照（同类折算）</option><option value="基准">基准（原料价）</option></select></div>
              <div><label>来源备注</label><input v-model="fPrice.src" placeholder="我的钢铁网 12/17"></div>
            </div>
            <div style="margin-top:14px"><button class="btn btn-p" :disabled="saving" @click="addPrice">保存行情价</button></div>
            <div class="divider"></div>
            <div class="scroll" style="max-height:300px">
              <table>
                <thead><tr><th>日期</th><th>牌号</th><th>地区/钢厂</th><th>规格</th><th>价格</th><th>性质</th><th></th></tr></thead>
                <tbody>
                  <tr v-for="p in sortedPrices" :key="p.id">
                    <td>{{ p.quote_date }}</td>
                    <td><b>{{ gradeName(p.grade_id) }}</b></td>
                    <td>{{ p.region }}{{ p.mill ? '/' + p.mill : '' }}</td>
                    <td>{{ p.spec }}</td>
                    <td><b>{{ fmt(p.price) }}</b><div v-if="p.src" style="font-size:11px;color:var(--muted)">{{ p.src }}</div></td>
                    <td><span v-html="kindBadge(p.kind) || '—'"></span></td>
                    <td><button class="btn btn-d btn-sm" @click="del('prices', p.id)">删</button></td>
                  </tr>
                  <tr v-if="!DB.prices.length"><td colspan="7" class="empty">没有行情价</td></tr>
                </tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <h2><span class="left">③ 实际成交价登记</span></h2>
            <p class="desc">采购真实买价，登记即全平台生效，用于对比是否买贵。</p>
            <div class="grid g2">
              <div><label>牌号 *</label><select v-model="fDeal.grade_id"><option v-for="g in DB.grades" :key="g.id" :value="g.id">{{ gradeLabel(g) }}</option></select></div>
              <div><label>成交价（元/吨）*</label><input v-model="fDeal.price" type="number" step="0.01" placeholder="3520"></div>
            </div>
            <div class="grid g2" style="margin-top:12px">
              <div><label>地区</label><input v-model="fDeal.region" placeholder="玉环"></div>
              <div><label>规格</label><input v-model="fDeal.spec" placeholder="Φ41-60"></div>
            </div>
            <div class="grid g2" style="margin-top:12px">
              <div><label>采购日期 *</label><input v-model="fDeal.quote_date" type="date"></div>
              <div><label>备注（供应商/单号）</label><input v-model="fDeal.note" placeholder="供应商A"></div>
            </div>
            <div style="margin-top:14px"><button class="btn btn-p" :disabled="saving" @click="addDeal">保存成交价</button></div>
            <div class="divider"></div>
            <div class="scroll" style="max-height:300px">
              <table>
                <thead><tr><th>日期</th><th>牌号</th><th>地区</th><th>成交价</th><th>备注</th><th></th></tr></thead>
                <tbody>
                  <tr v-for="d in sortedDeals" :key="d.id">
                    <td>{{ d.quote_date }}</td>
                    <td><b>{{ gradeName(d.grade_id) }}</b></td>
                    <td>{{ d.region }}</td>
                    <td><b>{{ fmt(d.price) }}</b></td>
                    <td>{{ d.note }}</td>
                    <td><button class="btn btn-d btn-sm" @click="del('deals', d.id)">删</button></td>
                  </tr>
                  <tr v-if="!DB.deals.length"><td colspan="6" class="empty">没有成交价</td></tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div class="card">
          <h2><span class="left">④ 运费线路维护</span></h2>
          <p class="desc">外部没有可靠运费接口，这块自己维护；预估价用于算到厂成本，实际运费在核算页手填。</p>
          <div class="grid g4">
            <div><label>出发地 *</label><input v-model="fRoute.origin" placeholder="青岛"></div>
            <div><label>目的地 *</label><input v-model="fRoute.destination" placeholder="梁山"></div>
            <div><label>里程（km）</label><input v-model="fRoute.km" type="number" placeholder="476"></div>
            <div><label>预估运费（元/吨）*</label><input v-model="fRoute.price" type="number" step="0.01" placeholder="210"></div>
          </div>
          <div style="margin-top:14px"><button class="btn btn-p" :disabled="saving" @click="addRoute">保存线路</button></div>
          <div class="divider"></div>
          <table>
            <thead><tr><th>出发地</th><th>目的地</th><th>里程</th><th>预估运费</th><th></th></tr></thead>
            <tbody>
              <tr v-for="r in DB.routes" :key="r.id">
                <td>{{ r.origin }}</td><td>{{ r.destination }}</td><td>{{ r.km || '—' }}</td>
                <td><b>{{ fmt(r.price) }}</b></td>
                <td><button class="btn btn-d btn-sm" @click="del('routes', r.id)">删</button></td>
              </tr>
              <tr v-if="!DB.routes.length"><td colspan="5" class="empty">没有运费线路</td></tr>
            </tbody>
          </table>
        </div>

        <div class="card">
          <h2><span class="left">⑤ 数据备份与对接</span><span class="sec-tag">服务端共享 · 改动即时同步给全部非销售成员</span></h2>
          <p class="desc">数据统一保存在聚途数据库。导出 JSON 可用于备份；导入 JSON 会覆盖全平台数据，请谨慎操作。</p>
          <div class="grid g3">
            <div class="kpi"><div class="lbl">材料牌号</div><div class="val">{{ DB.grades.length }}</div></div>
            <div class="kpi"><div class="lbl">行情价 / 报价价 / 成交价</div><div class="val">{{ DB.prices.length }} / {{ DB.quotes.length }} / {{ DB.deals.length }}</div></div>
            <div class="kpi"><div class="lbl">运费线路</div><div class="val">{{ DB.routes.length }}</div></div>
          </div>
          <div class="row" style="margin-top:8px">
            <button class="btn btn-p fix" :disabled="saving" @click="exportData">导出 JSON</button>
            <label class="btn btn-g fix" style="margin:0;cursor:pointer">导入 JSON<input type="file" accept=".json" style="display:none" @change="importData"></label>
            <button class="btn btn-g fix" :disabled="saving" @click="loadData">刷新数据</button>
          </div>
          <div class="note">导出含 5 张表：material_grade / market_price / quote_material_price / actual_deal / freight_route，字段名与后端模型一致。</div>
          <SyncPanel />
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api/http'
import SyncPanel from './SyncPanel.vue'

const loading = ref(true)
const saving = ref(false)
const tab = ref('calc')
const DB = reactive({ grades: [], prices: [], quotes: [], deals: [], routes: [] })

function today() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
function toNum(v) {
  if (v === '' || v == null) return null
  const n = Number(v)
  return Number.isNaN(n) ? null : n
}
function fmt(v) {
  return v == null || Number.isNaN(Number(v)) ? '—'
    : Number(v).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}
function uniq(arr) {
  return [...new Set(arr.filter((v) => v != null && v !== ''))]
}
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
}
function kindBadge(k) {
  if (k === '实价') return '<span class="badge badge-real">实价</span>'
  if (k === '参照') return '<span class="badge badge-ref">参照</span>'
  if (k === '基准') return '<span class="badge badge-base">基准</span>'
  return ''
}
function statusTag(s) {
  return s === 'approved' ? 'tag-g' : (s === 'rejected' ? 'tag-r' : 'tag-a')
}
function statusText(s) {
  return s === 'approved' ? '已核准' : (s === 'rejected' ? '已驳回' : '待核准')
}
function gradeName(id) {
  const g = DB.grades.find((x) => x.id === Number(id))
  return g ? g.name : '—'
}
function gradeById(id) {
  return DB.grades.find((x) => x.id === Number(id)) || null
}
function hasPrice(gid) {
  return DB.prices.some((p) => Number(p.grade_id) === Number(gid))
}
function gradeLabel(g) {
  return `[${g.category}] ${g.name}${g.is_common ? ' ★' : ''}${hasPrice(g.id) ? '' : ' · 未查到公开价'}`
}

async function loadData() {
  loading.value = true
  try {
    const d = await http.get('/material/bootstrap')
    DB.grades = d.grades || []
    DB.prices = d.prices || []
    DB.quotes = d.quotes || []
    DB.deals = d.deals || []
    DB.routes = d.routes || []
    if (!cGrade.value && DB.grades.length) cGrade.value = DB.grades[0].id
    const first = DB.grades[0]?.id || ''
    for (const f of [fQuote, fPrice, fDeal]) if (!f.grade_id) f.grade_id = first
  } finally {
    loading.value = false
  }
}

// ---------------- 核算页 ----------------
const cCat = ref('')
const cGrade = ref('')
const cRegion = ref('')
const cSpec = ref('')
const cRoute = ref('')
const cFreight = ref('')
const cDeal = ref('')
const cQuote = ref('')
const cQty = ref('')

const catOptions = computed(() => uniq(DB.grades.map((g) => g.category)))
const calcGradeOptions = computed(() => DB.grades.filter((g) => !cCat.value || g.category === cCat.value)
  .slice().sort((a, b) => b.is_common - a.is_common))
const regionOptions = computed(() => uniq(DB.prices.filter((p) => Number(p.grade_id) === Number(cGrade.value)).map((p) => p.region)))
const specOptions = computed(() => uniq(DB.prices.filter((p) => Number(p.grade_id) === Number(cGrade.value)).map((p) => p.spec)))
const approvedQuoteOptions = computed(() => DB.quotes.filter((q) => q.status === 'approved' && (!cGrade.value || Number(q.grade_id) === Number(cGrade.value))))
const latestPrice = computed(() => {
  const rows = DB.prices.filter((p) => Number(p.grade_id) === Number(cGrade.value)
    && (!cRegion.value || p.region === cRegion.value)
    && (!cSpec.value || p.spec === cSpec.value))
  rows.sort((a, b) => String(b.quote_date).localeCompare(String(a.quote_date)))
  return rows[0] || null
})

watch(cCat, () => { cGrade.value = '' })
watch(cGrade, () => { cRegion.value = ''; cSpec.value = ''; cQuote.value = '' })

const calcInfo = computed(() => {
  const gid = cGrade.value
  if (!gid) return { show: false, hint: '请先在上方选择一个材料牌号。' }
  const p = latestPrice.value
  if (!p) {
    const all = DB.prices.filter((x) => Number(x.grade_id) === Number(gid))
    return {
      show: false,
      hint: !all.length
        ? `<b style="color:var(--red)">未查询到公开行情价</b> · ${esc(gradeName(gid))} 暂无公开渠道报价，请到「手动核准」登记行情价或成交价后核价。`
        : `该牌号有 ${all.length} 条行情价，但当前地区/规格下没有匹配，试试放宽地区或规格筛选。`,
    }
  }
  const route = DB.routes.find((r) => Number(r.id) === Number(cRoute.value))
  const estFreight = route ? Number(route.price) : 0
  const actualFreight = toNum(cFreight.value)
  const useFreight = actualFreight != null ? actualFreight : estFreight
  const est = Number(p.price) + useFreight
  const deal = toNum(cDeal.value)
  const qty = toNum(cQty.value)
  const q = approvedQuoteOptions.value.find((x) => Number(x.id) === Number(cQuote.value))

  let cmp1 = { cls: 'neutral', text: '填成交价后显示' }
  if (deal != null) {
    const diff = deal - Number(p.price)
    const rate = Number(p.price) ? diff / Number(p.price) * 100 : 0
    let text = (diff > 0 ? '买贵了 +' : (diff < 0 ? '买便宜了 ' : '持平 ')) + fmt(Math.abs(diff)) + ` 元/吨（${Math.abs(rate).toFixed(2)}%）`
    if (qty && qty > 0) text += ` · 按${qty}吨合计${diff > 0 ? '多花 ' : '节省 '}${fmt(Math.abs(diff) * qty)} 元`
    cmp1 = { cls: diff > 0.01 ? 'bad' : (diff < -0.01 ? 'good' : 'neutral'),
      text: `${text}（行情 ${fmt(p.price)} / 成交 ${fmt(deal)}）` }
  }
  let cmp2 = { cls: 'neutral', text: deal == null ? '填成交价后显示' : '选一条已核准报价单材料价后显示' }
  if (deal != null && q) {
    const diff = deal - Number(q.price)
    const rate = Number(q.price) ? diff / Number(q.price) * 100 : 0
    let text = (diff > 0 ? '超报价 +' : (diff < 0 ? '低于报价 ' : '持平 ')) + fmt(Math.abs(diff)) + ` 元/吨（${Math.abs(rate).toFixed(2)}%）`
    if (qty && qty > 0) text += ` · 按${qty}吨合计${diff > 0 ? '多花 ' : '节省 '}${fmt(Math.abs(diff) * qty)} 元`
    cmp2 = { cls: diff > 0.01 ? 'bad' : (diff < -0.01 ? 'good' : 'neutral'),
      text: `${text}（报价单 ${esc(q.quote_no)} ${fmt(q.price)} / 成交 ${fmt(deal)}）` }
  }
  const source = `行情来源：${esc(p.region)}${p.mill ? ' / ' + esc(p.mill) : ''} / ${esc(p.spec)}，报价日期 ${esc(p.quote_date)}　${kindBadge(p.kind) || ''}` +
    `${p.src ? '　<span style="color:var(--muted)">' + esc(p.src) + '</span>' : ''}` +
    `${route ? `；运费 ${esc(route.origin)}→${esc(route.destination)} ${actualFreight != null ? '实际' : '预估'} ${fmt(useFreight)}` : '；未选线路'}`
  const hint = "<b>数据性质</b>：<span class='badge badge-real'>实价</span> 公开挂牌/现货成交 · <span class='badge badge-ref'>参照</span> 无单独挂牌，按同类折算 · <span class='badge badge-base'>基准</span> 原料基准价，非成品价。价格随行就市，下单前请以供应商实际报价核准。"
  return { show: true, market: p, freightType: actualFreight != null ? '实际' : '预估', useFreight, est, deal,
    cmp1, cmp2, source, hint }
})

// ---------------- 走势页 ----------------
const tCat = ref('')
const tGrade = ref('')
const tRegion = ref('')
const trendCanvas = ref(null)
const trendLegend = ref('')
const trendEmpty = ref('')
const trendGradeOptions = computed(() => DB.grades.filter((g) => !tCat.value || g.category === tCat.value)
  .slice().sort((a, b) => b.is_common - a.is_common))
watch(tCat, () => { tGrade.value = '' })
watch([tab, tCat, tGrade, tRegion, () => DB.prices.length, () => DB.deals.length, () => DB.quotes.length],
  () => { if (tab.value === 'trend') nextTick(drawTrend) })

function drawTrend() {
  if (!trendCanvas.value) return
  const canvas = trendCanvas.value
  const series = [
    { name: '行情价', color: '#2563eb', rows: DB.prices },
    { name: '实际成交价', color: '#16a34a', rows: DB.deals },
    { name: '报价单材料价（已核准）', color: '#d97706', rows: DB.quotes.filter((q) => q.status === 'approved') },
  ]
  const points = []
  series.forEach((s) => {
    s.rows.forEach((r) => {
      const g = gradeById(r.grade_id)
      if (!g) return
      if (tCat.value && g.category !== tCat.value) return
      if (tGrade.value && Number(r.grade_id) !== Number(tGrade.value)) return
      const rg = (tRegion.value || '').trim().toLowerCase()
      if (rg && String(r.region || '').toLowerCase().indexOf(rg) < 0) return
      points.push({ d: r.quote_date, v: Number(r.price), color: s.color, series: s.name })
    })
  })
  if (!points.length) {
    canvas.style.display = 'none'
    trendLegend.value = ''
    trendEmpty.value = tGrade.value && !hasPrice(tGrade.value)
      ? `<b style="color:var(--red)">未查询到公开行情价</b> · ${esc(gradeName(tGrade.value))} 暂无公开渠道报价，可到「手动核准」登记后查看走势。`
      : (tGrade.value ? '该牌号暂无价格记录，先去「手动核准」登记几条。' : '没有匹配的价格记录，先去「手动核准」登记几条，或调整筛选条件。')
    return
  }
  canvas.style.display = 'block'
  trendEmpty.value = ''
  const dates = uniq(points.map((p) => p.d)).sort()
  const vals = points.map((p) => p.v)
  let vmin = Math.min(...vals); let vmax = Math.max(...vals)
  const pad = (vmax - vmin) || vmax * 0.1 || 100
  vmin = Math.max(0, vmin - pad * 0.2); vmax = vmax + pad * 0.2
  const rect = canvas.getBoundingClientRect()
  const dpr = window.devicePixelRatio || 1
  canvas.width = rect.width * dpr; canvas.height = rect.height * dpr
  const ctx = canvas.getContext('2d'); ctx.scale(dpr, dpr)
  const W = rect.width, H = rect.height, L = 64, R = 16, T = 18, B = 46
  const pw = W - L - R, ph = H - T - B
  ctx.clearRect(0, 0, W, H); ctx.strokeStyle = '#eef1f5'; ctx.lineWidth = 1
  ctx.fillStyle = '#8a94a3'; ctx.font = '11px system-ui'
  for (let i = 0; i <= 4; i++) {
    const y = T + ph * i / 4
    ctx.beginPath(); ctx.moveTo(L, y); ctx.lineTo(W - R, y); ctx.stroke()
    ctx.fillText(Math.round(vmax - (vmax - vmin) * i / 4).toLocaleString(), 6, y + 4)
  }
  const n = dates.length
  const xAt = (idx) => (n <= 1 ? L + pw / 2 : L + pw * idx / (n - 1))
  const yAt = (v) => T + ph * (vmax - v) / (vmax - vmin)
  dates.forEach((d, idx) => {
    if (n > 8 && idx % Math.ceil(n / 8) !== 0 && idx !== n - 1) return
    ctx.fillText(String(d).slice(5), xAt(idx) - 16, H - 22)
  })
  series.forEach((s) => {
    const pts = points.filter((p) => p.series === s.name).sort((a, b) => String(a.d).localeCompare(String(b.d)))
    if (!pts.length) return
    ctx.strokeStyle = s.color; ctx.fillStyle = s.color; ctx.lineWidth = 2
    ctx.beginPath()
    pts.forEach((p, idx) => {
      const x = xAt(dates.indexOf(p.d)), y = yAt(p.v)
      if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
    })
    ctx.stroke()
    pts.forEach((p) => {
      const x = xAt(dates.indexOf(p.d)), y = yAt(p.v)
      ctx.beginPath(); ctx.arc(x, y, 3.2, 0, Math.PI * 2); ctx.fill()
    })
  })
  trendLegend.value = series.map((s) => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join('')
    + `<span style="margin-left:auto">共 ${points.length} 个点 · ${dates.length} 个日期</span>`
}

// ---------------- 核准页表单 ----------------
const fQuote = reactive({ grade_id: '', quote_no: '', price: '', quote_date: today(), region: '', spec: '', note: '' })
const fPrice = reactive({ grade_id: '', region: '', mill: '', spec: '', price: '', quote_date: today(), kind: '实价', src: '' })
const fDeal = reactive({ grade_id: '', price: '', region: '', spec: '', quote_date: today(), note: '' })
const fRoute = reactive({ origin: '', destination: '', km: '', price: '' })

const sortedQuotes = computed(() => DB.quotes.slice().sort((a, b) => String(b.quote_date).localeCompare(String(a.quote_date))))
const sortedPrices = computed(() => DB.prices.slice().sort((a, b) => String(b.quote_date).localeCompare(String(a.quote_date))))
const sortedDeals = computed(() => DB.deals.slice().sort((a, b) => String(b.quote_date).localeCompare(String(a.quote_date))))
const pendingQuoteCount = computed(() => DB.quotes.filter((q) => q.status === 'pending').length)

async function run(fn, msg) {
  saving.value = true
  try { await fn(); await loadData(); ElMessage.success(msg) }
  catch (e) { ElMessage.error(e?.message || '操作失败') }
  finally { saving.value = false }
}
function clearForm(f, fields) { fields.forEach((k) => { f[k] = k === 'quote_date' ? today() : '' }) }

function addQuote() {
  if (!fQuote.quote_no || fQuote.price === '' || !fQuote.quote_date) { ElMessage.warning('请填牌号、报价单号、材料价和报价日期'); return }
  run(() => http.post('/material/quotes', { ...fQuote }), '已登记，待核准后生效')
    .then(() => clearForm(fQuote, ['quote_no', 'price', 'region', 'spec', 'note']))
}
function reviewQuote(q, status) {
  run(() => http.post(`/material/quotes/${q.id}/review`, { status }), '已更新核准状态')
}
function addPrice() {
  if (!fPrice.region || fPrice.price === '' || !fPrice.quote_date) { ElMessage.warning('请填牌号、地区、含税价和报价日期'); return }
  run(() => http.post('/material/prices', { ...fPrice }), '已保存行情价（全平台同步）')
    .then(() => clearForm(fPrice, ['region', 'mill', 'spec', 'price', 'src']))
}
function addDeal() {
  if (fDeal.price === '' || !fDeal.quote_date) { ElMessage.warning('请填牌号、成交价和采购日期'); return }
  run(() => http.post('/material/deals', { ...fDeal }), '已保存成交价（全平台同步）')
    .then(() => clearForm(fDeal, ['region', 'spec', 'price', 'note']))
}
function addRoute() {
  if (!fRoute.origin || !fRoute.destination || fRoute.price === '') { ElMessage.warning('请填出发地、目的地和预估运费'); return }
  run(() => http.post('/material/routes', { ...fRoute }), '已保存线路')
    .then(() => clearForm(fRoute, ['origin', 'destination', 'km', 'price']))
}
function del(key, id) {
  ElMessageBox.confirm('确认删除这条记录？全平台同步移除。', '提示', { type: 'warning' })
    .then(() => run(() => http.delete(`/material/${key}/${id}`), '已删除'))
    .catch(() => {})
}
async function exportData() {
  saving.value = true
  try {
    const data = await http.get('/material/export')
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `material_price_${today()}.json`
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  } catch (e) { ElMessage.error(e?.message || '导出失败') }
  finally { saving.value = false }
}
function importData(e) {
  const file = e.target.files[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = async () => {
    try {
      const obj = JSON.parse(reader.result)
      await ElMessageBox.confirm('导入将覆盖全平台全部数据，确认继续？', '警告', { type: 'warning' })
      await run(() => http.post('/material/import', obj), '导入成功，全平台已同步')
    } catch (err) {
      if (err !== 'cancel' && err?.message) ElMessage.error('导入失败：' + err.message)
    }
    e.target.value = ''
  }
  reader.readAsText(file)
}

onMounted(loadData)
</script>

<style scoped>
.mp-root{--primary:#2563eb;--primary-d:#1d4ed8;--bg:#f5f7fa;--card:#ffffff;--text:#1f2937;--muted:#6b7280;--border:#e5e7eb;--head:#f0f4f9;--green:#16a34a;--green-bg:#e8f5ec;--red:#dc2626;--red-bg:#fdecec;--amber:#d97706;--amber-bg:#fdf3e2;--shadow:0 1px 3px rgba(0,0,0,.06);
  font-size:14px;line-height:1.5;color:var(--text)}
.mp-root *{box-sizing:border-box}
.top{background:#fff;border-bottom:1px solid var(--border)}
.top-in{max-width:1280px;margin:0 auto;padding:14px 20px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px}
.brand h1{font-size:18px;font-weight:700}
.brand p{font-size:12px;color:var(--muted);margin-top:2px}
.save-tip{font-size:12px;color:var(--muted)}
.nav{max-width:1280px;margin:0 auto;padding:0 20px;display:flex;gap:4px;overflow-x:auto}
.nav button{border:0;background:transparent;padding:11px 16px;font-size:14px;color:var(--muted);cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap}
.nav button.active{color:var(--primary);font-weight:600;border-bottom-color:var(--primary)}
.wrap{max-width:1280px;margin:0 auto;padding:20px}
.card{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:20px;margin-bottom:16px;box-shadow:var(--shadow)}
.card h2{font-size:15px;font-weight:700;margin-bottom:4px;display:flex;align-items:center;gap:8px;justify-content:space-between}
.card h2 .left{display:flex;align-items:center;gap:8px}
.card h2 .left::before{content:"";width:3px;height:15px;background:var(--primary);border-radius:2px}
.desc{font-size:12px;color:var(--muted);margin-bottom:16px}
.grid{display:grid;gap:14px}
.g2{grid-template-columns:repeat(2,1fr)}.g3{grid-template-columns:repeat(3,1fr)}.g4{grid-template-columns:repeat(4,1fr)}
label{display:block;font-size:12px;color:var(--muted);margin-bottom:5px;font-weight:500}
input,select{width:100%;padding:8px 10px;border:1px solid var(--border);border-radius:6px;font-size:14px;font-family:inherit;background:#fff;color:var(--text)}
input:focus,select:focus{outline:none;border-color:var(--primary)}
.btn{border:0;border-radius:6px;padding:9px 16px;font-size:14px;cursor:pointer;font-family:inherit;font-weight:500}
.btn:disabled{opacity:.6;cursor:not-allowed}
.btn-p{background:var(--primary);color:#fff}.btn-p:hover{background:var(--primary-d)}
.btn-g{background:#fff;color:var(--text);border:1px solid var(--border)}.btn-g:hover{background:var(--bg)}
.btn-d{background:var(--red-bg);color:var(--red);border:1px solid #f5c6c6}.btn-d:hover{background:#fbdada}
.btn-ok{background:var(--green-bg);color:var(--green);border:1px solid #bbe6c6}.btn-ok:hover{background:#d3efda}
.btn-sm{padding:5px 10px;font-size:12px}
.row{display:flex;gap:10px;align-items:end;flex-wrap:wrap}.row>*{flex:1;min-width:120px}.row .fix{flex:0 0 auto}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:8px 10px;text-align:left;border-bottom:1px solid var(--border)}
th{background:var(--head);font-weight:600;color:#374151;white-space:nowrap}
tbody tr:hover{background:#fafbfe}
.tag{display:inline-block;padding:2px 8px;border-radius:4px;font-size:12px;font-weight:500}
.tag-g{background:var(--green-bg);color:var(--green)}.tag-r{background:var(--red-bg);color:var(--red)}.tag-a{background:var(--amber-bg);color:var(--amber)}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:16px}
.kpi{background:#fff;border:1px solid var(--border);border-radius:10px;padding:16px;box-shadow:var(--shadow)}
.kpi .lbl{font-size:12px;color:var(--muted)}.kpi .val{font-size:23px;font-weight:700;margin-top:6px}
.result{background:linear-gradient(135deg,#eff6ff,#f8fbff);border:1px solid #bfdbfe;border-radius:10px;padding:20px;margin-top:16px}
.result h3{font-size:14px;margin-bottom:14px;color:#1e3a8a}
.res-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.res-item{background:#fff;border:1px solid #dbeafe;border-radius:8px;padding:12px 14px}
.res-item .lbl{font-size:12px;color:var(--muted)}.res-item .val{font-size:19px;font-weight:700;margin-top:4px}
.res-item.hl{background:#1e40af;border-color:#1e40af}.res-item.hl .lbl{color:#bfdbfe}.res-item.hl .val{color:#fff}
.cmp{margin-top:14px;display:grid;grid-template-columns:1fr 1fr;gap:12px}
.cmp-item{padding:14px 16px;border-radius:8px;font-size:13px}
.cmp-item.good{background:var(--green-bg);color:var(--green)}.cmp-item.bad{background:var(--red-bg);color:var(--red)}.cmp-item.neutral{background:var(--bg);color:var(--muted)}
.cmp-item .t{font-weight:700;font-size:13px;margin-bottom:6px}.cmp-item .d{font-size:12px;opacity:.9;line-height:1.7}
.empty{text-align:center;color:var(--muted);padding:24px;font-size:13px}
.filters{display:flex;gap:10px;flex-wrap:wrap;align-items:end}.filters>*{min-width:120px;flex:1}
.trend-canvas{width:100%;height:340px;border:1px solid var(--border);border-radius:8px;background:#fff}
.legend{display:flex;gap:16px;flex-wrap:wrap;margin-top:12px;font-size:12px;color:var(--muted)}
.legend span{display:inline-flex;align-items:center;gap:6px}.legend i{width:12px;height:3px;border-radius:2px;display:inline-block}
.note{font-size:12px;color:var(--amber);background:var(--amber-bg);padding:10px 12px;border-radius:6px;margin-top:12px}
.two-col{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.sec-tag{font-size:11px;color:var(--muted);font-weight:500}
.badge{display:inline-block;font-size:11px;padding:1px 7px;border-radius:10px;font-weight:600;white-space:nowrap}
.badge-real{background:var(--green-bg);color:var(--green)}.badge-ref{background:var(--amber-bg);color:var(--amber)}.badge-base{background:#eef2ff;color:#4f46e5}
.divider{border-top:1px dashed var(--border);margin:18px 0}
.scroll{max-height:420px;overflow:auto;border:1px solid var(--border);border-radius:8px}
.scroll table th{position:sticky;top:0;z-index:2}
@media(max-width:900px){.g4,.res-grid,.kpis{grid-template-columns:repeat(2,1fr)}.g3,.g2,.two-col,.cmp{grid-template-columns:1fr}}
</style>
