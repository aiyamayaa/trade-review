<script setup>
import { ref, computed } from 'vue';
import EmotionView from './views/EmotionView.vue';
import EmotionSummaryView from './views/EmotionSummaryView.vue';
import SectorView from './views/SectorView.vue';
import TiCaiView from './views/TiCaiView.vue';
import TiCaiSummaryView from './views/TiCaiSummaryView.vue';
import TiCaiTrendView from './views/TiCaiTrendView.vue';
import ChatView from './views/ChatView.vue';
import ConceptView from './views/ConceptView.vue';
import IndustryConceptView from './views/IndustryConceptView.vue';
import IndustryView from './views/IndustryView.vue';
import StockInfoView from './views/StockInfoView.vue';
import LimitUpTimelineView from './views/LimitUpTimelineView.vue';
import TickView from './views/TickView.vue';
import LinksView from './views/LinksView.vue';
import MeetingView from './views/MeetingView.vue';
import TelegraphView from './views/TelegraphView.vue';
import ZtPoolView from './views/ZtPoolView.vue';
import YidongView from './views/YidongView.vue';
import LhbRealtimeView from './views/LhbRealtimeView.vue';
import GonggaoView from './views/GonggaoView.vue';
import NewsToast from './components/NewsToast.vue';

// 导航分组配置：label = 大类名，items = 子类（key 对应视图 tab）
const navGroups = [
  {
    label: '新闻追踪',
    items: [
      { key: 'telegraph', label: '电报' },
      { key: 'meeting', label: '会议日历' },
      { key: 'gonggao', label: '公告' },
    ],
  },
  {
    label: '静态数据',
    items: [
      { key: 'industry', label: '行业' },
      { key: 'industry-concept', label: '概念' },
      { key: 'concept', label: '概念板块' },
      { key: 'stock-info', label: '个股信息' },
      { key: 'ticai-summary', label: '题材汇总' },
    ],
  },
  {
    label: '动态数据',
    items: [
      { key: 'sector', label: '板块分析' },
      { key: 'ticai', label: '题材板块' },
      { key: 'ticai-trend', label: '题材趋势' },
      { key: 'tick', label: '分时数据' },
      { key: 'emotion', label: '市场情绪' },
      { key: 'summary', label: '情绪汇总' },
      { key: 'limit-up-timeline', label: '涨停时间轴' },
      { key: 'zt-pool', label: '涨停池' },
    ],
  },
  {
    label: '实时追踪',
    items: [
      { key: 'yidong', label: '竞价异动' },
      { key: 'lhb-realtime', label: '实时龙虎榜' },
    ],
  },
  {
    label: 'AI 分析',
    items: [{ key: 'chat', label: 'AI 对话' }],
  },
  { label: '链接导航', items: [{ key: 'links', label: '链接导航' }] },
];

const tab = ref('telegraph');

// 当前 tab 所属的大类（用于高亮大类按钮 + 展开菜单）
const activeGroupLabels = computed(() =>
  navGroups.filter((g) => g.items.some((it) => it.key === tab.value)).map((g) => g.label)
);

// 点击大类：平铺展开/收起该组子类（悬浮下拉栏保留）
const expandedGroup = ref('');
function toggleGroup(label) {
  expandedGroup.value = expandedGroup.value === label ? '' : label;
}
const expandedItems = computed(
  () => navGroups.find((g) => g.label === expandedGroup.value)?.items || []
);

// 新闻弹窗被点击：切到电报页，并把目标条目交给电报页在列表就绪后滚动定位
const pendingNewsId = ref('');
function openNews(item) {
  pendingNewsId.value = item ? String(item.id) : '';
  tab.value = 'telegraph';
}
</script>

<template>
  <div class="app">
    <header class="topbar">
      <div class="brand">数据看板</div>
      <nav class="tabs">
        <div
          v-for="g in navGroups"
          :key="g.label"
          class="nav-group"
          :class="{ 'nav-single': g.items.length === 1, 'nav-active': activeGroupLabels.includes(g.label) }"
        >
          <!-- 单子类：直接点击切换 -->
          <button
            v-if="g.items.length === 1"
            class="nav-group-head single"
            :class="{ active: tab === g.items[0].key }"
            @click="tab = g.items[0].key"
          >
            {{ g.items[0].label }}
          </button>
          <!-- 多子类：悬浮/点击展开下拉 -->
          <template v-else>
            <button
              class="nav-group-head"
              :class="{ active: activeGroupLabels.includes(g.label), expanded: expandedGroup === g.label }"
              @click="toggleGroup(g.label)"
            >
              {{ g.label }}
              <span class="nav-caret" :class="{ open: expandedGroup === g.label }">▾</span>
            </button>
            <div class="nav-menu">
              <button
                v-for="it in g.items"
                :key="it.key"
                :class="{ active: tab === it.key }"
                @click="tab = it.key"
              >
                {{ it.label }}
              </button>
            </div>
          </template>
        </div>
      </nav>
    </header>
    <!-- 点击大类后平铺展示的子类条（下拉栏保留） -->
    <div v-if="expandedGroup" class="subnav">
      <span class="subnav-title">{{ expandedGroup }}</span>
      <button
        v-for="it in expandedItems"
        :key="it.key"
        :class="{ active: tab === it.key }"
        @click="tab = it.key"
      >
        {{ it.label }}
      </button>
      <button class="subnav-close" @click="expandedGroup = ''">✕ 收起</button>
    </div>
    <main class="content">
      <EmotionView v-show="tab === 'emotion'" />
      <EmotionSummaryView v-show="tab === 'summary'" />
      <SectorView v-show="tab === 'sector'" />
      <TiCaiView v-show="tab === 'ticai'" />
      <TiCaiSummaryView v-if="tab === 'ticai-summary'" />
      <TiCaiTrendView v-if="tab === 'ticai-trend'" />
      <ChatView v-if="tab === 'chat'" />
      <ConceptView v-if="tab === 'concept'" />
      <IndustryConceptView v-if="tab === 'industry-concept'" />
      <IndustryView v-if="tab === 'industry'" />
      <StockInfoView v-if="tab === 'stock-info'" />
      <LimitUpTimelineView v-if="tab === 'limit-up-timeline'" />
      <ZtPoolView v-if="tab === 'zt-pool'" />
      <YidongView v-if="tab === 'yidong'" />
      <LhbRealtimeView v-if="tab === 'lhb-realtime'" />
      <GonggaoView v-if="tab === 'gonggao'" />
      <TickView v-if="tab === 'tick'" />
      <LinksView v-if="tab === 'links'" />
      <MeetingView v-if="tab === 'meeting'" />
      <TelegraphView v-if="tab === 'telegraph'" :scroll-to-id="pendingNewsId" />
    </main>
    <NewsToast @open="openNews" />
  </div>
</template>
