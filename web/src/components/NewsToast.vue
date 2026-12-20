<script setup>
/**
 * 微信式新闻弹窗：轮询财联社电报，新消息从右下角滑入，最多同时 3 条，自动消失
 * - 默认只提醒 A/B 级重要电报，可切到「重要+个股」或「全部」
 * - 首次加载不弹，只把之后出现的新消息当作提醒；刷新页面不会重复弹旧消息
 * - 页面切到后台时改用浏览器系统通知（需授权）；点击弹窗跳到电报页对应条目
 */
import { ref, reactive, computed, watch, onMounted, onBeforeUnmount } from 'vue';
import { fetchTelegraph } from '../api.js';

const POLL_MS = 30 * 1000;
const FRESH_MS = 3 * 60 * 1000; // 超过这个时长的未见消息视为补数据，不弹
const MAX_VISIBLE = 3;
const MAX_QUEUE = 4;
const STAY_MS = 8000;
const SETTINGS_KEY = 'news-toast-settings';
const LAST_CTIME_KEY = 'news-toast-last-ctime';

const SCOPES = [
  { value: 'important', label: '仅重要', hint: 'A/B 级电报，约 40~60 条/天' },
  { value: 'stock', label: '重要+个股', hint: '再加上关联了个股的电报，约 100 条/天' },
  { value: 'all', label: '全部', hint: '含一般新闻，盘中约每半分钟一条' },
];

const emit = defineEmits(['open']);

function loadSettings() {
  try {
    return JSON.parse(localStorage.getItem(SETTINGS_KEY)) || {};
  } catch {
    return {};
  }
}
const saved = loadSettings();
const settings = reactive({
  scope: SCOPES.some((s) => s.value === saved.scope) ? saved.scope : 'important',
  sound: saved.sound === true,
  systemNotify: saved.systemNotify === true,
});
watch(settings, () => localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)), { deep: true });

const systemSupport = typeof window !== 'undefined' && 'Notification' in window;
const permission = ref(systemSupport ? Notification.permission : 'denied');
const permTip = ref(false);

const visible = ref([]);
const queue = ref([]);
const panelOpen = ref(false);
const status = ref('loading');
const statusText = ref('');
const hopping = ref(false);
const timers = new Map();
let hopTimer = null;

const scopeHint = computed(() => SCOPES.find((s) => s.value === settings.scope)?.hint || '');
const bellTitle = computed(
  () =>
    ({
      loading: '新闻提醒：连接中…',
      ok: '新闻提醒已开启，点击设置',
      error: `新闻提醒连接失败：${statusText.value}`,
    })[status.value]
);

function inScope(it) {
  if (settings.scope === 'all') return true;
  if (it.level === 'A' || it.level === 'B') return true;
  return settings.scope === 'stock' && it.stocks?.length > 0;
}

function fmtTime(ts) {
  const d = new Date(ts * 1000);
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

async function load() {
  try {
    const d = await fetchTelegraph({ count: 30 });
    const list = (d.items || [])
      .map((it) => ({ ...it, ctime: Number(it.ctime) }))
      .filter((it) => it.ctime > 0);
    if (!list.length) return;
    const stored = localStorage.getItem(LAST_CTIME_KEY);
    const last = Number(stored) || 0;
    const now = Date.now();
    // 列表按时间倒序，反转后按从旧到新入队，最新的显示在最上面
    const fresh = stored
      ? list.filter((it) => it.ctime > last && now - it.ctime * 1000 < FRESH_MS && inScope(it)).reverse()
      : [];
    const newest = Math.max(...list.map((it) => it.ctime));
    if (newest > last) localStorage.setItem(LAST_CTIME_KEY, String(newest));
    status.value = 'ok';
    if (fresh.length) announce(fresh);
  } catch (e) {
    status.value = 'error';
    statusText.value = e.message;
  }
}

function announce(fresh) {
  if (settings.sound) beep();
  // 页面在后台时页内弹窗看不到，改走系统通知
  if (document.visibilityState === 'hidden') {
    if (settings.systemNotify && permission.value === 'granted') fresh.forEach(notifySystem);
    return;
  }
  enqueue(fresh);
}

function enqueue(items) {
  // items 按从旧到新排列；超出上限时丢弃较旧的，最新的几条一定要保留
  const keep = Math.min(items.length, MAX_VISIBLE + MAX_QUEUE);
  const rest = items.length - keep;
  let batch = items.slice(-keep);
  if (rest > 0) batch = [{ id: `more-${Date.now()}`, more: rest }, ...batch];
  queue.value.push(...batch);
  drain();
}

function drain() {
  // 队列按从旧到新排列，从最新的开始展示：洪峰时最新消息不必排队等位
  while (visible.value.length < MAX_VISIBLE && queue.value.length) {
    const it = queue.value.pop();
    visible.value.unshift(it);
    arm(it.id);
  }
  if (visible.value.length) hop();
}

function arm(id) {
  timers.set(
    id,
    setTimeout(() => dismiss(id), STAY_MS)
  );
}

function dismiss(id) {
  clearTimeout(timers.get(id));
  timers.delete(id);
  visible.value = visible.value.filter((t) => t.id !== id);
  drain();
}

function pause(id) {
  clearTimeout(timers.get(id));
  timers.delete(id);
}

function resume(id) {
  arm(id);
}

function hop() {
  hopping.value = true;
  clearTimeout(hopTimer);
  hopTimer = setTimeout(() => (hopping.value = false), 700);
}

function openNews(it) {
  panelOpen.value = false;
  dismiss(it.id);
  emit('open', it.more ? null : it);
}

function notifySystem(it) {
  try {
    const n = new Notification('财联社电报', { body: it.title || it.brief, tag: String(it.id) });
    n.onclick = () => {
      window.focus();
      emit('open', it);
      n.close();
    };
  } catch {
    // 部分浏览器不支持构造函数式通知，忽略即可
  }
}

async function toggleSystem() {
  permTip.value = false;
  if (settings.systemNotify) {
    settings.systemNotify = false;
    return;
  }
  let perm = Notification.permission;
  if (perm === 'default') perm = await Notification.requestPermission();
  permission.value = perm;
  if (perm !== 'granted') {
    permTip.value = true;
    return;
  }
  settings.systemNotify = true;
}

let audioCtx = null;
function beep() {
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    if (audioCtx.state === 'suspended') audioCtx.resume();
    const t = audioCtx.currentTime;
    [880, 1174].forEach((freq, i) => {
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      const at = t + i * 0.13;
      osc.type = 'sine';
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0, at);
      gain.gain.linearRampToValueAtTime(0.14, at + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, at + 0.4);
      osc.connect(gain).connect(audioCtx.destination);
      osc.start(at);
      osc.stop(at + 0.45);
    });
  } catch {
    // 浏览器未解锁音频时静默
  }
}

// 后台标签页的定时器会被浏览器降频，回到前台时立即补拉一次
function onVisible() {
  if (document.visibilityState === 'visible') load();
}

let timer = null;
onMounted(() => {
  load();
  timer = setInterval(load, POLL_MS);
  document.addEventListener('visibilitychange', onVisible);
});
onBeforeUnmount(() => {
  clearInterval(timer);
  timers.forEach((t) => clearTimeout(t));
  clearTimeout(hopTimer);
  document.removeEventListener('visibilitychange', onVisible);
});
</script>

<template>
  <div class="nt-root">
    <TransitionGroup name="nt" tag="div" class="nt-stack">
      <div
        v-for="t in visible"
        :key="t.id"
        class="nt-toast"
        :class="`nt-lv-${(t.level || 'C').toLowerCase()}`"
        @mouseenter="pause(t.id)"
        @mouseleave="resume(t.id)"
        @click="openNews(t)"
      >
        <div class="nt-avatar">财</div>
        <div class="nt-body">
          <div class="nt-head">
            <span class="nt-name">财联社电报</span>
            <span v-if="t.level" class="nt-level">{{ t.level }}</span>
            <span class="nt-time">{{ t.ctime ? fmtTime(t.ctime) : '刚刚' }}</span>
          </div>
          <div class="nt-text">{{ t.more ? `另有 ${t.more} 条新消息` : t.title || t.brief }}</div>
          <div v-if="!t.more && t.stocks && t.stocks.length" class="nt-stocks">
            {{ t.stocks.slice(0, 4).map((s) => s.name).join(' / ') }}
          </div>
        </div>
        <button class="nt-close" title="关闭" @click.stop="dismiss(t.id)">✕</button>
      </div>
    </TransitionGroup>

    <Transition name="nt-pop">
      <div v-if="panelOpen" class="nt-panel">
        <div class="nt-panel-title">
          新闻提醒
          <span class="nt-status" :class="status">{{ status === 'error' ? '连接失败' : status === 'loading' ? '连接中…' : '运行中' }}</span>
        </div>
        <div v-if="status === 'error'" class="nt-error">{{ statusText }}</div>

        <div class="nt-row stack">
          <span class="nt-label">提醒范围</span>
          <div class="nt-chips">
            <button
              v-for="s in SCOPES"
              :key="s.value"
              class="nt-chip"
              :class="{ on: settings.scope === s.value }"
              @click="settings.scope = s.value"
            >
              {{ s.label }}
            </button>
          </div>
        </div>
        <p class="nt-hint flat">{{ scopeHint }}</p>

        <div class="nt-row">
          <span class="nt-label">声音提示</span>
          <button class="nt-switch" :class="{ on: settings.sound }" @click="settings.sound = !settings.sound"><i></i></button>
        </div>

        <div v-if="systemSupport" class="nt-row">
          <span class="nt-label">系统通知</span>
          <button class="nt-switch" :class="{ on: settings.systemNotify }" @click="toggleSystem"><i></i></button>
        </div>
        <p v-if="systemSupport" class="nt-hint">切到其它窗口时也能弹出，需浏览器授权。</p>
        <p v-if="permTip" class="nt-warn">浏览器未授权：请点击地址栏左侧的站点设置，允许「通知」。</p>

        <button class="nt-go" @click="openNews(null)">查看电报 →</button>
      </div>
    </Transition>

    <button class="nt-bell" :class="{ err: status === 'error', hop: hopping }" :title="bellTitle" @click="panelOpen = !panelOpen">
      🔔
    </button>
  </div>
</template>

<style scoped>
.nt-root {
  position: fixed;
  right: 20px;
  bottom: 20px;
  z-index: 900;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}

/* ———— 弹窗 ———— */
.nt-stack {
  position: relative;
  width: 340px;
  margin-bottom: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.nt-toast {
  position: relative;
  display: flex;
  gap: 10px;
  padding: 12px 30px 12px 12px;
  background: #fff;
  border: 1px solid var(--border);
  border-left: 3px solid #d9dbe3;
  border-radius: 12px;
  box-shadow: 0 8px 28px rgba(28, 35, 60, 0.16);
  cursor: pointer;
  transition: box-shadow 0.15s;
}
.nt-toast:hover {
  box-shadow: 0 10px 32px rgba(28, 35, 60, 0.24);
}
.nt-lv-a {
  border-left-color: #dc2626;
}
.nt-lv-b {
  border-left-color: #e9a23b;
}
.nt-avatar {
  flex: 0 0 auto;
  width: 34px;
  height: 34px;
  border-radius: 8px;
  background: linear-gradient(135deg, #dc2626, #f5222d);
  color: #fff;
  font-size: 15px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}
.nt-body {
  flex: 1;
  min-width: 0;
}
.nt-head {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--text-dim);
}
.nt-name {
  font-weight: 600;
  color: var(--text);
}
.nt-level {
  font-size: 10px;
  font-weight: 700;
  line-height: 1.5;
  padding: 0 4px;
  border-radius: 3px;
  color: #b45309;
  background: #fef3c7;
}
.nt-lv-a .nt-level {
  color: #fff;
  background: #dc2626;
}
.nt-time {
  margin-left: auto;
  font-variant-numeric: tabular-nums;
}
.nt-text {
  margin-top: 3px;
  font-size: 13px;
  line-height: 1.5;
  color: var(--text);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.nt-stocks {
  margin-top: 4px;
  font-size: 12px;
  font-weight: 600;
  color: var(--blue);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.nt-close {
  position: absolute;
  top: 8px;
  right: 9px;
  border: none;
  background: transparent;
  color: var(--text-dim);
  font-size: 12px;
  line-height: 1;
  padding: 4px;
  border-radius: 4px;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.15s;
}
.nt-toast:hover .nt-close {
  opacity: 1;
}
.nt-close:hover {
  background: var(--card-2);
  color: var(--text);
}

/* 进出场：从右侧滑入；离场时脱离文档流，其余卡片平滑上移 */
.nt-enter-active,
.nt-leave-active {
  transition: all 0.35s ease;
}
.nt-leave-active {
  position: absolute;
  right: 0;
  width: 100%;
}
.nt-enter-from,
.nt-leave-to {
  opacity: 0;
  transform: translateX(120%);
}
.nt-move {
  transition: transform 0.35s ease;
}

/* ———— 设置面板 ———— */
.nt-panel {
  width: 280px;
  margin-bottom: 12px;
  padding: 14px 16px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 14px;
  box-shadow: 0 12px 40px rgba(28, 35, 60, 0.18);
  font-size: 13px;
}
.nt-panel-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 12px;
}
.nt-status {
  font-size: 11px;
  font-weight: 500;
  padding: 0 8px;
  border-radius: 999px;
  color: #52c41a;
  background: #f6ffed;
}
.nt-status.error {
  color: #dc2626;
  background: #fff2f0;
}
.nt-status.loading {
  color: var(--text-dim);
  background: var(--card-2);
}
.nt-error {
  margin-bottom: 10px;
  padding: 6px 10px;
  border-radius: 8px;
  font-size: 12px;
  color: #dc2626;
  background: #fff2f0;
  word-break: break-all;
}
.nt-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
}
.nt-label {
  flex: 0 0 56px;
  color: var(--text-dim);
}
.nt-row.stack {
  flex-direction: column;
  align-items: stretch;
  gap: 6px;
}
.nt-row.stack .nt-label {
  flex: none;
}
.nt-chips {
  display: flex;
  gap: 6px;
}
.nt-chip {
  flex: 1;
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 999px;
  padding: 4px 0;
  font-size: 12px;
  white-space: nowrap;
  color: var(--text);
  cursor: pointer;
}
.nt-chip.on {
  border-color: var(--blue);
  color: var(--blue);
  background: #e8f2ff;
  font-weight: 600;
}
.nt-hint {
  margin: 6px 0 0 66px;
  font-size: 11.5px;
  color: var(--text-dim);
}
.nt-hint.flat {
  margin-left: 0;
}
.nt-warn {
  margin: 8px 0 0;
  font-size: 12px;
  color: #dc2626;
}
.nt-switch {
  position: relative;
  width: 38px;
  height: 20px;
  border: none;
  border-radius: 999px;
  background: #d5d9e3;
  cursor: pointer;
  transition: background 0.2s;
}
.nt-switch i {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: #fff;
  transition: transform 0.2s;
}
.nt-switch.on {
  background: var(--blue);
}
.nt-switch.on i {
  transform: translateX(18px);
}
.nt-go {
  width: 100%;
  margin-top: 14px;
  padding: 7px 0;
  border: none;
  border-radius: 8px;
  background: #1f2b45;
  color: #fff;
  font-size: 13px;
  cursor: pointer;
}
.nt-go:hover {
  background: #2c3e63;
}
.nt-pop-enter-active,
.nt-pop-leave-active {
  transition: all 0.2s ease;
}
.nt-pop-enter-from,
.nt-pop-leave-to {
  opacity: 0;
  transform: translateY(8px);
}

/* ———— 铃铛 ———— */
.nt-bell {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  border: 1px solid var(--border);
  background: #fff;
  box-shadow: 0 6px 20px rgba(28, 35, 60, 0.14);
  font-size: 19px;
  cursor: pointer;
  transition: transform 0.15s;
}
.nt-bell:hover {
  transform: scale(1.08);
}
.nt-bell.err {
  border-color: #f0a5a5;
}
.nt-bell.hop {
  animation: nt-hop 0.7s ease;
}
@keyframes nt-hop {
  0%,
  100% {
    transform: translateY(0);
  }
  30% {
    transform: translateY(-12px) rotate(-10deg);
  }
  60% {
    transform: translateY(0) rotate(6deg);
  }
}
</style>
