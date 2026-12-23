<template>
  <div class="redact-wrap">
    <iframe src="/drawing-redact.html" title="图纸脱敏工具" class="redact-frame" />
  </div>
</template>

<style scoped>
.redact-wrap {
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  overflow: hidden;
  height: calc(100vh - 90px);
  min-height: 600px;
}
.redact-frame { width: 100%; height: 100%; border: 0; display: block; }
</style>
