<script setup lang="ts">
import {ref,watch,computed,nextTick} from 'vue'
import {ElMessage} from 'element-plus/es/components/message/index.mjs'
import { ArrowUp, ArrowUpRight, Square, Search, Copy, BookOpen, RotateCw, FileText, LoaderCircle, Plus, Layers3 } from '@lucide/vue'
import EvidenceCard from './EvidenceCard.vue'
import MarkdownIt from 'markdown-it'
import {remembered,forget,displayName,docName,docs,view,api,send,stop,scope,active,current,params,prefs,busy,error,chat,preferred,type Source} from './state'
const md=new MarkdownIt({html:false,linkify:false,breaks:true})
// 输出中的远程图片和链接均不主动加载。
md.disable(['image','link','autolink'])
import Choices from './Choices.vue'
import ModelPicker from './ModelPicker.vue'
const unavailable=computed(()=>preferred.value==='unavailable'&&!/问|上次|上轮|总结|刚才/.test(draft.value))
const test=computed(()=>view.value==='test')
const draft=ref(''), found=ref<{budget:number,used:number,refs:Source[],ms:number,threshold:number,missing:string[],identifiers:string[]}>(),searching=ref(false), results=ref<HTMLElement>()
const filter=ref<number|null>(null)
const selected=computed({get:()=>(test.value?filter.value:scope.value)??0,set:(id:number)=>{const v=id||null;if(test.value){filter.value=v;found.value=undefined}else scope.value=v}})
const examples=computed(()=>{
 const names=docs.value.filter(d=>!selected.value||selected.value===d.id).map(d=>d.name)
 const choices=[]
 if(names.includes('知识库使用指南.md'))choices.push('支持上传哪些文件格式？')
 if(names.includes('员工权限申请制度.txt'))choices.push('用户数据导出权限最长可以申请几天？')
 if(names.includes('商品资料验收规范.txt'))choices.push('商品回传后改价怎么办？')
 return choices
})
let follow=true
function track(){const el=results.value;if(el)follow=el.scrollHeight-el.scrollTop-el.clientHeight<75}
function scroll(){nextTick(()=>{const el=results.value;if(el&&follow)el.scrollTop=el.scrollHeight})}
watch(current,()=>{draft.value='';follow=true;scroll()},{immediate:true})
watch(()=>active.value?.turns.at(-1)?.answer,scroll)
async function run(text=draft.value){
 if(searching.value||!text.trim())return
 if(!docs.value.length){view.value='docs';return}
 if(test.value){
  draft.value=text;searching.value=true;found.value=undefined
  try{found.value=await api('search',params(text,filter.value,preferred.value))}catch(e){error(e)}
  finally{searching.value=false}
 }else{
   if(busy.value||unavailable.value)return
   draft.value='';follow=true
   const task=send(text);scroll();await task;scroll()
 }
}
async function copy(text:string){
 try{await navigator.clipboard.writeText(text);ElMessage.success('已复制')}catch{ElMessage.warning('请选中文字手动复制')}
}
function key(e:KeyboardEvent){if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();run()}}
</script>
<template>
<div class="workspace" :class="{testing:test}">
 <div class="scope">
  <Layers3/>
  <span v-if="!test&&active" class="fixed-scope">{{docName(scope)}}</span>
  <Choices v-else compact label="选择检索范围" v-model="selected" :disabled="searching"
    :items="[{value:0,label:'全部文档'},...docs.map(d=>({value:d.id,label:displayName(d)}))]"/>
  <button class="text" v-if="!test&&active" @click="chat()" :disabled="busy"><Plus/>新对话</button>
 </div>
 <div class="messages" ref="results" @scroll="track">
  <div class="conversation">
   <div v-if="test||!active" class="welcome">
    <img v-if="!test" src="/logo.svg" width="50" alt=""><Search v-else/>
    <h1>{{test?'检索测试':'想了解文档里的什么内容？'}}</h1>
    <p>{{!docs.length?'先添加一份文档，再来试试。':test?'向量与 BM25 关键词联合检索，按 RRF 融合名次。此处不调用生成模型。':'根据所选资料回答，展开检索来源可核对原文。'}}</p>
    <button class="primary" v-if="!docs.length" @click="view='docs'">去上传文档</button>
    <div v-if="test" class="testform">
     <input placeholder="输入需要查找的内容" v-model="draft" maxlength="400" @keydown="key">
     <button class="primary" :disabled="searching||!draft.trim()" @click="run()"><Search/>检索</button>
    </div>
    <div v-if="!found&&examples.length" class="questions"><button v-for="e in examples" :key="e" @click="run(e)" :disabled="searching">{{e}}<ArrowUpRight/></button></div>
   </div>
   <template v-if="test">
    <Choices label="上下文策略" v-model="prefs.context" @update:model-value="found=undefined" :items="[{value:'hit',label:'仅命中块'},{value:'neighbors',label:'相邻扩展'},{value:'parent',label:'返回父块'}]"/>
    <label><input type="checkbox" v-model="prefs.rerank" @change="prefs.cross=false;found=undefined"> 句组重排　</label>
    <label><input type="checkbox" v-model="prefs.cross" @change="prefs.rerank=false;found=undefined"> BGE 交叉编码重排</label>
    <p v-if="searching">正在匹配…</p>
    <div v-if="found">
     <p>原文 {{found.used}} / {{found.budget}} 字符 · 检索到 {{found.refs.length}} 个片段 · {{found.ms}} 毫秒 · 本次阈值 {{found.threshold.toFixed(2)}}</p>
     <p class="text-muted">入选 {{found.refs.filter(r=>r.decision==='入选').length}} 个。关键词强匹配可补充分差，关联命令随正文入选。</p>
     <p v-if="found.missing.length" role="status">缺少完整编号证据 · {{found.missing.join('、').toUpperCase()}}，本次将拒答。</p>
     <EvidenceCard v-for="r in found.refs" :key="r.doc+'-'+r.idx" :source="r" testing/>
    </div>
   </template>
   <template v-else>
    <article v-for="(t,i) in active?.turns" :key="i">
     <div class="question">{{t.q}}</div>
     <div class="reply">
      <img src="/logo.svg" width="31" alt="知屿">
      <div class="message">
       <small v-if="t.recall">本机回顾 · 未调用模型</small>
       <small v-else-if="t.provider && t.provider!=='local'">本轮选择 {{t.modelName || "DeepSeek Flash"}} {{t.tokens?' · '+t.tokens+' tokens':''}}</small>
       <div v-if="t.memory?.follow" class="memory-detail">检索改写 · {{t.memory.query}}</div>
       <details v-if="t.memory?.summary && !t.recall"><summary>早期对话摘要 · {{t.memory.compressed}} 轮</summary>{{t.memory.summary}}</details>
       <div v-if="t.answer" class="markdown" v-html="md.render(t.answer)"></div>
       <div v-if="t.status" class="status"><LoaderCircle v-if="busy&&i===active!.turns.length-1" class="spin"/>{{t.status}}</div>
       <details v-if="t.refs.length">
        <summary><BookOpen/>检索来源 · {{t.refs.length}} 个片段 <small>{{t.ms}} ms</small></summary>
        <p v-if="t.candidates" class="text-muted">检索到 {{t.candidates}} 个片段，以下 {{t.refs.length}} 个入选。请对照原文核实回答。</p>
        <EvidenceCard v-for="r in t.refs" :key="r.doc+'-'+r.idx" :source="r"/>
       </details>
       <div class="actions" v-if="!busy">
        <button v-if="t.answer" class="icon" title="复制回答" @click="copy(t.answer)"><Copy/></button>
        <button class="icon" title="重新提问" @click="run(t.q)"><RotateCw/></button>
       </div>
      </div>
     </div>
    </article>
   </template>
  </div>
 </div>
 <div class="composer" v-if="!test">
  <section class="memory-tools">
   <label><input type="checkbox" v-model="prefs.memory" :disabled="busy"> 会话记忆 · {{remembered.length}} / 24 轮</label>
   <label v-if="preferred!=='local'&&prefs.memory"><input type="checkbox" v-model="prefs.cloudMemory" :disabled="busy"> 允许云端追问携带摘要和上轮摘录</label>
   <button v-if="remembered.length" class="text" :disabled="busy" @click="forget">重置记忆</button>
  </section>
  <section v-if="!busy" class="model-picker"><span>默认回答</span>
   <ModelPicker/>
  </section>
  <div><textarea v-model="draft" aria-label="输入问题" placeholder="询问知识库中的内容…" maxlength="400" rows="2" @keydown="key"></textarea>
   <button v-if="busy" aria-label="停止生成" class="primary" @click="stop"><Square fill="currentColor"/></button>
   <button v-else aria-label="发送" class="primary" :disabled="!draft.trim()||!docs.length||unavailable" @click="run()"><ArrowUp/></button>
  </div>
  <small v-if="preferred!=='local'&&preferred!=='unavailable'" class="cloud-note">后续提问将沿用该模型。问题与入选原文会发给服务商，可能产生费用。</small>
  <small v-else-if="preferred==='local'">{{prefs.memory?"可追问或直接问「我刚才问了什么」。":"会话记忆已关闭。"}}</small>
 </div>
</div>
</template>

<style scoped>
.memory-tools{display:flex;gap:5px 15px;align-items:center;flex-wrap:wrap;margin:0 4px 8px;font-size:12px;color:var(--text)}
.memory-tools input{accent-color:var(--violet);vertical-align:middle}.memory-detail{font-size:12px;color:var(--violet);overflow-wrap:anywhere}
</style>