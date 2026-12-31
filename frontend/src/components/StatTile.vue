<script setup>
import { computed } from 'vue'

const props = defineProps({
  label: { type: String, default: '' },
  value: { type: [String, Number], default: '' },
  hint: { type: String, default: '' },
  tone: { type: String, default: '' },
  loading: { type: Boolean, default: false },
})

const toneClass = computed(() => (props.tone ? `is-${props.tone}` : ''))
</script>

<template>
  <div class="stat" :class="toneClass">
    <div class="label">{{ label }}</div>
    <template v-if="loading">
      <div class="sk sk-line sk-value"></div>
      <div class="sk sk-line sk-hint"></div>
    </template>
    <template v-else>
      <div class="value"><span class="num num-lg">{{ value }}</span></div>
      <div v-if="hint" class="hint">{{ hint }}</div>
    </template>
  </div>
</template>

<style scoped>
.sk-value {
  width: 62%;
  height: 22px;
  margin-top: 8px;
}

.sk-hint {
  width: 42%;
  margin-top: 8px;
}
</style>
