<script setup lang="ts">
import type {Source} from './state'
import {docs} from './state'
defineProps<{source:Source;testing?:boolean}>()
</script>
<template>
 <div class="part">
  <small class="flex flex-wrap items-center gap-2">
   <span class="break-all">{{source.name}} · {{source.chapter_title}}  片段 {{source.idx}} {{source.page?' · 第 '+source.page+' 页':''}}</span>
   <span v-if="source.local_score!=null">重排前 #{{source.original_rank}} · 句组相似度 {{source.local_score}}</span>
   <span v-if="source.cross_score!=null">重排前 #{{source.original_rank}} · 交叉编码 {{source.cross_score}}</span>
   <span v-if="source.parent_id">父块 #{{source.parent_id}}</span>
   <span v-if="source.fallback">扩展超限，使用命中块</span>
   <span class="tabular-nums">相似度 {{source.score.toFixed(3)}}</span>
   <span v-if="testing && source.support">关键词支持 +{{source.support.toFixed(3)}}（阈值 ≤ 0.55 时有效）</span>
   <span v-if="source.matched_ids?.length">精确匹配 {{source.matched_ids.join('、').toUpperCase()}}</span>
   <span v-if="testing && source.context_of">关联片段 {{source.context_of}} 的命令</span>
   <span v-else-if="testing && source.rrf!=null">向量 #{{source.vector_rank??'—'}} · BM25 #{{source.bm25_rank??'—'}} · RRF {{source.rrf.toFixed(4)}}</span>
   <span v-if="testing" class="rounded-md bg-surface px-2 py-1" :class="source.decision==='入选'?'text-accent':'text-muted'">{{source.decision}}</span>
   <span v-if="!docs.some(d=>d.id===source.doc)">原文已删除 · 历史快照</span>
  </small>
  <div>{{source.text}}</div>
  <details v-if="source.context_text&&source.decision==='入选'"><summary>查看实际上下文 · {{source.context_text.length}} 字符</summary>{{source.context_text}}</details>
 </div>
</template>
