<script setup lang="ts">
import type {Stats} from './state'
defineProps<{stats:Stats}>()
const bins=['不足 50','50–149','150–299','300 以上']
</script>
<template>
<div class="stats">
 <b>{{stats.chapters}} 个标题 · {{stats.parents}} 个父块 · {{stats.total}} 个检索片段</b>
 <div>平均 {{stats.avg}} 字符 · 范围 {{stats.shortest}}–{{stats.longest}} · 最长 {{stats.max_tokens}} / 512 token</div>
 <div v-for="(v,i) in stats.hist" :key="i" class="bin"><span>{{bins[i]}} 字</span><meter min="0" :max="stats.total" :value="v"/>{{v}}</div>
 <div>解析与切分 {{stats.split_s}} 秒 <template v-if="stats.elapsed_s!=null"> · 向量化 {{stats.embed_s}} 秒 · 写入 {{stats.save_s}} 秒 · 合计 {{stats.elapsed_s}} 秒</template></div>
</div>
</template>
<style scoped>
.stats{background:var(--soft);padding:12px 15px;margin:10px 0;font-size:13px;line-height:1.8;border-radius:10px}
.bin{display:grid;grid-template-columns:82px minmax(40px,1fr) 55px;align-items:center;gap:8px}
meter{width:100%;accent-color:var(--violet)}
</style>
