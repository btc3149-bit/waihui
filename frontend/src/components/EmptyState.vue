<script setup>
import AppIcon from './AppIcon.vue'

defineProps({
  title: { type: String, default: '暂无数据' },
  desc: { type: String, default: '' },
})
</script>

<template>
  <div class="empty-state">
    <span class="empty-icon"><AppIcon name="inbox" :size="18" /></span>
    <div class="empty-title">{{ title }}</div>
    <p v-if="desc" class="empty-desc">{{ desc }}</p>
    <div v-if="$slots.default" class="empty-actions">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--sp-2);
  padding: var(--sp-8) var(--sp-4);
  text-align: center;
}

.empty-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 999px;
  background: var(--surface-2);
  border: 1px solid var(--line);
  color: var(--text-3);
}

.empty-title {
  font-size: var(--fs-md);
  font-weight: 600;
  color: var(--text-2);
}

.empty-desc {
  max-width: 360px;
  font-size: var(--fs-sm);
  color: var(--text-3);
  line-height: 1.55;
}

.empty-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--sp-2);
  margin-top: var(--sp-2);
  flex-wrap: wrap;
}
</style>
