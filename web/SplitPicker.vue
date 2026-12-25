<script setup lang="ts">
import Choices from './Choices.vue'
import {prefs,general} from './state'
function novel(){
 Object.assign(prefs,{...general,splitter:'sentence',aggregate:true,chapters:true,parent:1200,width:350,overlap:80,context:'parent',limit:2})
}
const modes=[
 {value:'sentence',label:'按句子',hint:'识别中英文句末、对话引号与换行，超长单句才按长度拆开。'},
 {value:'paragraph',label:'自然段与标点',hint:'优先保留自然段，长段在标点附近切开。适合小说和文章。'},
 {value:'fixed',label:'固定字符窗口',hint:'按设定长度连续切分，适合没有清晰段落的长文本。'},
 {value:'markdown',label:'Markdown',hint:'按标题层级切分，识别代码围栏、表格和列表，超长块按行拆分。'},
 {value:'semantic',label:'语义切分',hint:'实验模式 · 用本机 BGE 比较相邻句组。预览也会计算向量，大文件较慢。'},
 {value:'bge',label:'BGE 分词边界',hint:'在长度上限附近寻找词尾，尽量保留完整词语。'}
]
</script>
<template>
<div class="split-picker">
 <div class="presets"><b>快速配置</b><button class="secondary" @click="novel">小说长文</button><button class="secondary" @click="Object.assign(prefs,general)">通用文档</button></div>
 <Choices class="modes" label="切分方式" :items="modes" v-model="prefs.splitter"/>
 <div class="hint">{{modes.find(m=>m.value===prefs.splitter)?.hint}}</div>
 <div class="switches">
  <label v-if="['sentence','paragraph'].includes(prefs.splitter)"><input type="checkbox" v-model="prefs.aggregate"> 聚合短句与短段</label>
  <label v-if="prefs.splitter!=='markdown'"><input type="checkbox" v-model="prefs.chapters"> 识别章节与 Markdown 标题，禁止跨章</label>
  <label><input type="checkbox" :checked="!!prefs.parent" @change="prefs.parent=prefs.parent?0:1200;prefs.context=prefs.parent?'parent':'hit'"> 父子分块</label>
 </div>
 <label v-if="prefs.parent">父块上限 {{prefs.parent}} 字符<input type="range" min="900" max="2400" step="100" v-model.number="prefs.parent"></label>
 <div v-if="prefs.parent" class="hint">下方长度控制子块。优先重叠完整句子，实际重叠可能更少。父块仅存原文，不做向量化。</div>
</div>
</template>
<style scoped>
.split-picker{width:100%}
.hint{color:var(--dim);font-size:13px;margin-top:6px}
.presets,.switches{display:flex;align-items:center;flex-wrap:wrap;gap:10px 18px;margin:8px 0 12px}.switches label{font-size:13px}.split-picker input{accent-color:var(--violet);vertical-align:middle}.split-picker input[type=range]{width:100%;display:block}.modes :deep(.chips){display:grid;grid-template-columns:repeat(3,minmax(0,1fr));align-items:stretch}
@media(max-width:640px){.modes :deep(.chips){grid-template-columns:1fr 1fr}}
</style>