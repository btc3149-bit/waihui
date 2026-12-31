<script setup>
defineProps({
  title: { type: String, default: '' },
  desc: { type: String, default: '' },
})
</script>

<template>
  <section class="section">
    <header v-if="title || desc || $slots.actions" class="section-head">
      <div class="section-heading">
        <h3 v-if="title" class="section-title">{{ title }}</h3>
        <p v-if="desc" class="section-desc">{{ desc }}</p>
      </div>
      <div v-if="$slots.actions" class="section-actions">
        <slot name="actions" />
      </div>
    </header>
    <slot />
  </section>
</template>
