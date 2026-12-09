<script setup>
/**
 * 右下角悬浮新闻卡（财联社电报实时滚动）
 * - 默认展开，可折叠成小圆钮
 * - 每 60s 轮询 /api/telegraph，新消息置顶 + 高亮
 * - 列表自动向上滚动轮播，hover 暂停
 */
import { ref, computed, onMounted, onBeforeUnmount } from 'vue';
import { fetchTelegraph } from '../api.js';

const POLL_MS = 60 * 1000; // 轮询间隔
const MAX_ITEMS = 30;

const collapsed = ref(false);
const items = ref([]);
const loading = ref(false);
const error = ref('');
const lastUpdate = ref('');
const lastSeenCtime = ref(0); // 上次已看过的最新时间戳，比它新的都算“新消息”

const emit = defineEmits(['open-telegraph']);

let timer = null;

const levelClass = (lv) => ({ A: 'lv-a', B: 'lv-b' }[lv] || 'lv-c');

function fmtTime(ts) {
  const d = new Date(ts * 1000);
  const hh = String(d.getHours()).padStart(2, '0');
  const mm = String(d.getMinutes()).padStart(2, '0');
  return `${hh}:${mm}`;
}

// 有新消息时标题栏亮红点
const hasNew = computed(() => items.value.some((it) => it.ctime > lastSeenCtime.value));

async function load() {
  loading.value = true;
  error.value = '';
  try {
    const d = await fetchTelegraph({ count: MAX_ITEMS });
    const list = d.items || [];
    if (list.length) {
      items.value = list;
      lastUpdate.value = new Date().toLocaleTimeString('zh-CN', { hour12: false });
      // 首次加载：把当前最新一条记为已看，不算新消息
      if (!lastSeenCtime.value) lastSeenCtime.value = list[0].ctime;
    }
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
}

function expand() {
  collapsed.value = false;
  // 展开即视为已读
  if (items.value.length) lastSeenCtime.value = items.value[0].ctime;
}

function goTelegraph() {
  emit('open-telegraph');
}

onMounted(() => {
  load();
  timer = setInterval(load, POLL_MS);
});
onBeforeUnmount(() => timer && clearInterval(timer));
</script>

<template>
  <!-- 折叠态：右下角小圆钮 -->
  <button v-if="collapsed" class="nw-fab" :class="{ dot: hasNew }" @click="expand" title="展开新闻速递">
    📰
  </button>

  <!-- 展开态：悬浮卡片 -->
  <div v-else class="nw-card">
    <div class="nw-head">
      <span class="nw-title">
        新闻速递
        <i v-if="hasNew" class="nw-new">有新消息</i>
      </span>
      <span class="nw-time">{{ lastUpdate || '加载中…' }}</span>
      <button class="nw-btn" title="刷新" @click="load">{{ loading ? '⋯' : '↻' }}</button>
      <button class="nw-btn" title="查看电报全文页" @click="goTelegraph">📊</button>
      <button class="nw-btn" title="折叠" @click="collapsed = true">✕</button>
    </div>

    <div v-if="error" class="nw-error">⚠ {{ error }}</div>
    <div v-else-if="!items.length && loading" class="nw-empty">加载中…</div>
    <div v-else-if="!items.length" class="nw-empty">暂无电报数据</div>

    <div v-else class="nw-list">
      <div
        v-for="it in items"
        :key="it.id"
        class="nw-item"
        :class="{ fresh: it.ctime > lastSeenCtime }"
        :title="it.brief"
      >
        <span class="nw-time-tag">{{ fmtTime(it.ctime) }}</span>
        <span class="nw-lv" :class="levelClass(it.level)">{{ it.level }}</span>
        <span class="nw-brief">{{ it.title || it.brief }}</span>
        <span v-if="it.stocks && it.stocks.length" class="nw-stocks">
          {{ it.stocks.slice(0, 3).map((s) => s.name || s).join(' / ') }}
        </span>
      </div>
    </div>
    <div class="nw-foot">每 60s 自动刷新 · 财联社电报</div>
  </div>
</template>

<style scoped>
.nw-fab {
  position: fixed;
  right: 22px;
  bottom: 22px;
  width: 46px;
  height: 46px;
  border-radius: 50%;
  border: 1px solid var(--border);
  background: #fff;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.15);
  font-size: 20px;
  cursor: pointer;
  z-index: 900;
  transition: transform 0.15s;
}
.nw-fab:hover {
  transform: scale(1.08);
}
.nw-fab.dot::after {
  content: '';
  position: absolute;
  top: 2px;
  right: 2px;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: #f5222d;
  border: 2px solid #fff;
}

.nw-card {
  position: fixed;
  right: 22px;
  bottom: 22px;
  width: 380px;
  max-height: 60vh;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 14px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.18);
  z-index: 900;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.nw-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  background: linear-gradient(135deg, #1f2b45, #2c3e63);
  color: #fff;
  font-size: 13px;
}
.nw-title {
  font-weight: 700;
  flex: 1;
  display: flex;
  align-items: center;
  gap: 6px;
}
.nw-new {
  font-style: normal;
  font-size: 10px;
  background: #f5222d;
  border-radius: 8px;
  padding: 1px 7px;
  animation: nw-blink 1.2s infinite;
}
@keyframes nw-blink {
  50% {
    opacity: 0.55;
  }
}
.nw-time {
  font-size: 11px;
  opacity: 0.75;
  font-variant-numeric: tabular-nums;
}
.nw-btn {
  border: none;
  background: transparent;
  color: #fff;
  font-size: 13px;
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 6px;
  line-height: 1;
}
.nw-btn:hover {
  background: rgba(255, 255, 255, 0.15);
}

.nw-list {
  overflow-y: auto;
  flex: 1;
  padding: 6px 0;
}
.nw-item {
  display: flex;
  align-items: baseline;
  gap: 7px;
  padding: 7px 12px;
  font-size: 12.5px;
  line-height: 1.55;
  border-bottom: 1px dashed var(--border);
  cursor: default;
}
.nw-item:last-child {
  border-bottom: none;
}
.nw-item.fresh {
  background: #fff7e6;
  animation: nw-fade 30s forwards;
}
@keyframes nw-fade {
  to {
    background: transparent;
  }
}
.nw-time-tag {
  flex: 0 0 auto;
  font-size: 11px;
  color: var(--text-dim);
  font-variant-numeric: tabular-nums;
}
.nw-lv {
  flex: 0 0 auto;
  font-size: 10px;
  font-weight: 700;
  border-radius: 4px;
  padding: 0 5px;
  line-height: 1.6;
}
.lv-a {
  color: #fff;
  background: #dc2626;
}
.lv-b {
  color: #b45309;
  background: #fef3c7;
}
.lv-c {
  color: var(--text-dim);
  background: var(--card-2);
}
.nw-brief {
  flex: 1;
  color: var(--text);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.nw-stocks {
  flex: 0 0 auto;
  font-size: 11px;
  color: var(--blue);
  font-weight: 600;
  max-width: 90px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.nw-error,
.nw-empty {
  padding: 24px 12px;
  text-align: center;
  font-size: 12.5px;
  color: var(--text-dim);
}
.nw-error {
  color: #dc2626;
}
.nw-foot {
  padding: 6px 12px;
  font-size: 11px;
  color: var(--text-dim);
  background: var(--card-2);
  text-align: center;
}
</style>
