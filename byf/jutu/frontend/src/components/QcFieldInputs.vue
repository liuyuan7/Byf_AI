<template>
  <div class="fields">
    <template v-for="f in fields" :key="f.code">
      <div class="frow" v-if="f.status === 'enabled'">
        <div class="flabel">
          <span class="req" v-if="f.required">*</span>{{ f.label }}
          <span class="unit" v-if="f.unit">（{{ f.unit }}）</span>
        </div>
        <div class="finput">
          <el-input-number v-if="f.ftype === 'number'" v-model="model[f.code]"
                           :min="f.min_value ?? -Infinity" :max="f.max_value ?? Infinity"
                           :placeholder="tip(f)" style="width: 200px" :disabled="disabled" />
          <el-date-picker v-else-if="f.ftype === 'date'" v-model="model[f.code]" type="date"
                          value-format="YYYY-MM-DD" :placeholder="tip(f)" :disabled="disabled"
                          style="width: 200px" />
          <el-select v-else-if="f.ftype === 'select'" v-model="model[f.code]" :placeholder="tip(f)"
                     :disabled="disabled" style="width: 200px" clearable>
            <el-option v-for="op in f.options || []" :key="op" :label="op" :value="op" />
          </el-select>
          <el-select v-else-if="f.ftype === 'multi'" v-model="model[f.code]" multiple
                     :disabled="disabled" style="width: 260px">
            <el-option v-for="op in f.options || []" :key="op" :label="op" :value="op" />
          </el-select>
          <el-switch v-else-if="f.ftype === 'bool'" v-model="model[f.code]"
                     active-text="是" inactive-text="否" :disabled="disabled" />
          <el-input v-else-if="f.ftype === 'textarea'" v-model="model[f.code]" type="textarea"
                    :rows="2" :placeholder="tip(f)" :disabled="disabled" />
          <el-input v-else v-model="model[f.code]" :placeholder="tip(f)" :disabled="disabled"
                    style="width: 240px" />
          <span class="range" v-if="f.ftype === 'number' && (f.min_value != null || f.max_value != null)">
            允许范围 {{ f.min_value ?? '-∞' }} ~ {{ f.max_value ?? '+∞' }}
          </span>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
const props = defineProps({
  fields: { type: Array, default: () => [] },
  model: { type: Object, required: true },
  disabled: { type: Boolean, default: false },
})

function tip(f) {
  return f.placeholder || (f.required ? '必填' : '')
}
</script>

<style scoped>
.frow { display: flex; align-items: flex-start; margin-bottom: 10px; gap: 12px; }
.flabel { width: 170px; text-align: right; padding-top: 5px; font-size: 13px; color: #344054; flex-shrink: 0; }
.req { color: #dc2626; margin-right: 3px; }
.unit { color: #98a2b3; font-size: 12px; }
.finput { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.range { font-size: 11px; color: #98a2b3; }
</style>
