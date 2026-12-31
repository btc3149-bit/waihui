<template>
  <div>
    <el-card style="margin-bottom: 16px">
      <div class="bar">
        <h3>支持的券商</h3>
        <span class="muted">共 {{ brokers.length }} 家已接入</span>
      </div>
      <el-empty v-if="!loading && !brokers.length" description="暂无已接入的券商" />
      <el-row v-else :gutter="12" v-loading="loading">
        <el-col v-for="b in brokers" :key="b.id" :xs="24" :sm="12" :md="8" style="margin-bottom: 12px">
          <div class="cat-item">
            <div class="cat-head">
              <img v-if="b.logo_url" :src="b.logo_url" alt="" class="cat-logo" />
              <span v-else class="cat-logo cat-logo-fallback">{{ b.name.slice(0, 1) }}</span>
              <div class="cat-title">
                <div class="cat-name">{{ b.name }}</div>
                <div class="muted">编码：{{ b.code }}</div>
              </div>
            </div>
            <div class="cat-tags">
              <el-tag v-for="m in b.access_modes" :key="m" size="small" type="success" style="margin-right: 4px">{{ modeLabel(m) }}</el-tag>
            </div>
            <div class="cat-desc">{{ b.description || '—' }}</div>
            <div v-if="b.website" class="cat-link">
              <a :href="b.website" target="_blank" rel="noopener noreferrer">访问官网 ↗</a>
            </div>
          </div>
        </el-col>
      </el-row>
    </el-card>

    <el-card>
      <div class="bar">
        <h3>支持的交易所</h3>
        <span class="muted">共 {{ exchanges.length }} 家已接入</span>
      </div>
      <el-empty v-if="!loading && !exchanges.length" description="暂无已接入的交易所" />
      <el-row v-else :gutter="12" v-loading="loading">
        <el-col v-for="e in exchanges" :key="e.id" :xs="24" :sm="12" :md="8" style="margin-bottom: 12px">
          <div class="cat-item">
            <div class="cat-head">
              <img v-if="e.logo_url" :src="e.logo_url" alt="" class="cat-logo" />
              <span v-else class="cat-logo cat-logo-fallback">{{ e.name.slice(0, 1) }}</span>
              <div class="cat-title">
                <div class="cat-name">{{ e.name }}</div>
                <div class="muted">编码：{{ e.code }}</div>
              </div>
            </div>
            <div class="cat-tags">
              <el-tag v-for="c in e.payout_chains" :key="c" size="small" type="warning" style="margin-right: 4px">{{ c }}</el-tag>
            </div>
            <div class="cat-desc">{{ e.description || '—' }}</div>
            <div v-if="e.website" class="cat-link">
              <a :href="e.website" target="_blank" rel="noopener noreferrer">访问官网 ↗</a>
            </div>
          </div>
        </el-col>
      </el-row>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../api'

const MODE_LABEL = { mt5: 'MT5 只读', pamm_api: 'PAMM API', csv: 'CSV 导入', manual: '手动录入' }

const brokers = ref([])
const exchanges = ref([])
const loading = ref(false)

function modeLabel(m) {
  return MODE_LABEL[m] || m
}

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
.cat-item {
  border: 1px solid #e6ebf1;
  border-radius: 8px;
  padding: 12px;
  height: 100%;
  box-sizing: border-box;
}
.cat-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}
.cat-logo {
  width: 40px;
  height: 40px;
  border-radius: 8px;
  object-fit: contain;
  flex: none;
}
.cat-logo-fallback {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #eef2f7;
  color: #4a5a6a;
  font-weight: 600;
  font-size: 18px;
}
.cat-name {
  font-weight: 600;
  font-size: 15px;
}
.cat-tags {
  margin-bottom: 8px;
  min-height: 24px;
}
.cat-desc {
  color: #5a6675;
  font-size: 13px;
  line-height: 1.5;
  min-height: 38px;
  overflow-wrap: anywhere;
}
.cat-link {
  margin-top: 8px;
  font-size: 13px;
}
</style>
