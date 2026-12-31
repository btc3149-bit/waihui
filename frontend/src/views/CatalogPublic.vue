<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">支持的券商与交易所</h1>
        <p class="page-desc">平台已接入的券商与交易所目录；点开官网可查看各自的账户与 PAMM 入口。</p>
      </div>
      <div class="page-actions">
        <span class="chip">券商 {{ brokers.length }}</span>
        <span class="chip">交易所 {{ exchanges.length }}</span>
      </div>
    </div>

    <section v-for="g in groups" :key="g.key" class="group">
      <header class="group-head">
        <h2 class="group-title">{{ g.title }}</h2>
        <span class="muted">共 {{ g.items.length }} 家已接入</span>
      </header>

      <div v-if="loading" class="cat-grid" aria-hidden="true">
        <div v-for="i in 6" :key="i" class="cat-item is-sk">
          <div class="cat-head">
            <span class="sk cat-logo-sk"></span>
            <span class="sk sk-line sk-name"></span>
          </div>
          <span class="sk sk-line" style="width: 46%"></span>
          <span class="sk sk-line" style="width: 92%"></span>
          <span class="sk sk-line" style="width: 74%"></span>
        </div>
      </div>

      <EmptyState v-else-if="!g.items.length" :title="g.emptyTitle" :desc="g.emptyDesc" />

      <div v-else class="cat-grid">
        <article v-for="it in g.items" :key="it.id" class="cat-item">
          <header class="cat-head">
            <img v-if="it.logo" :src="it.logo" alt="" class="cat-logo" />
            <span v-else class="cat-logo cat-logo-fb">{{ it.initial }}</span>
            <div class="cat-title">
              <h3 class="cat-name" :title="it.name">{{ it.name }}</h3>
              <div class="cat-code">编码 <span class="num">{{ it.code }}</span></div>
            </div>
          </header>

          <div class="cat-tags">
            <span v-for="t in it.tags" :key="t.text" class="chip" :class="t.tone">{{ t.text }}</span>
            <span v-if="!it.tags.length" class="muted">—</span>
          </div>

          <p class="cat-desc">{{ it.desc || '—' }}</p>

          <a
            v-if="it.website"
            class="cat-link"
            :href="it.website"
            target="_blank"
            rel="noopener noreferrer"
          >
            <AppIcon name="link" :size="14" />
            <span>访问官网</span>
          </a>
        </article>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../api'
import AppIcon from '../components/AppIcon.vue'
import EmptyState from '../components/EmptyState.vue'

const MODE_LABEL = { mt5: 'MT5 只读', pamm_api: 'PAMM API', csv: 'CSV 导入', manual: '手动录入' }

const brokers = ref([])
const exchanges = ref([])
const loading = ref(true)

function modeLabel(m) {
  return MODE_LABEL[m] || m
}

function initialOf(name) {
  const s = String(name || '').trim()
  return s ? s.slice(0, 1) : '·'
}

// 纯展示归一化：把券商 / 交易所两种条目收成同一张卡片结构，图标与文案逻辑不变
const brokerCards = computed(() =>
  brokers.value.map((b) => ({
    id: `b-${b.id}`,
    name: b.name || '—',
    initial: initialOf(b.name),
    code: b.code || '—',
    logo: b.logo_url || '',
    desc: b.description || '',
    tags: (b.access_modes || []).map((m) => ({ text: modeLabel(m), tone: 'is-brand' })),
    website: b.website || '',
  })),
)

const exchangeCards = computed(() =>
  exchanges.value.map((e) => ({
    id: `e-${e.id}`,
    name: e.name || '—',
    initial: initialOf(e.name),
    code: e.code || '—',
    logo: e.logo_url || '',
    desc: e.description || '',
    tags: (e.payout_chains || []).map((c) => ({ text: c, tone: 'is-warn' })),
    website: e.website || '',
  })),
)

const groups = computed(() => [
  {
    key: 'brokers',
    title: '支持的券商',
    items: brokerCards.value,
    emptyTitle: '暂无已接入的券商',
    emptyDesc: '平台接入券商后会显示在这里，稍后刷新页面再查看。',
  },
  {
    key: 'exchanges',
    title: '支持的交易所',
    items: exchangeCards.value,
    emptyTitle: '暂无已接入的交易所',
    emptyDesc: '平台接入交易所后会显示在这里，稍后刷新页面再查看。',
  },
])

async function load() {
  loading.value = true
  try {
    const [b, e] = await Promise.all([api.get('/catalog/brokers'), api.get('/catalog/exchanges')])
    brokers.value = b.data
    exchanges.value = e.data
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.group {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  min-width: 0;
}

.group-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-3);
  flex-wrap: wrap;
  padding-bottom: var(--sp-2);
  border-bottom: 1px solid var(--line);
}

.group-title {
  font-size: var(--fs-lg);
  font-weight: 600;
  color: var(--text-1);
}

.cat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: var(--sp-3);
}

.cat-item {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  min-width: 0;
  padding: 14px 16px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--sh-1);
  transition: transform 0.16s var(--ease-out);
}

.cat-item:not(.is-sk):hover {
  transform: translateY(-1px);
}

.cat-item.is-sk {
  gap: var(--sp-2);
}

.cat-logo-sk {
  width: 40px;
  height: 40px;
  border-radius: var(--r-sm);
  flex: none;
}

.sk-name {
  width: 62%;
}

.cat-head {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  min-width: 0;
}

.cat-logo {
  width: 40px;
  height: 40px;
  flex: none;
  border-radius: var(--r-sm);
  border: 1px solid var(--line);
  background: var(--surface);
  object-fit: contain;
}

.cat-logo-fb {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--brand-050);
  border-color: var(--line);
  color: var(--brand-700);
  font-size: var(--fs-lg);
  font-weight: 600;
}

.cat-title {
  min-width: 0;
  flex: 1;
}

.cat-name {
  font-size: var(--fs-md);
  font-weight: 600;
  color: var(--text-1);
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.cat-code {
  margin-top: 2px;
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.cat-tags {
  display: flex;
  align-items: center;
  gap: var(--sp-1);
  flex-wrap: wrap;
  min-height: 22px;
}

.cat-desc {
  font-size: var(--fs-sm);
  line-height: 1.55;
  color: var(--text-2);
  overflow-wrap: anywhere;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  overflow: hidden;
  min-height: calc(1.55em * 2);
}

.cat-link {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-1);
  margin-top: auto;
  padding-top: var(--sp-1);
  font-size: var(--fs-sm);
  font-weight: 500;
  color: var(--brand-600);
}

.cat-link:hover {
  color: var(--brand-700);
  text-decoration: none;
}

@media (max-width: 768px) {
  .cat-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
