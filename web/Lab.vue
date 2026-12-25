<script setup lang="ts">
import {ref,computed,reactive,onUnmounted} from 'vue'
import {api,params,docs,displayName,docName,error,preferred,type Source} from './state'
import Choices from './Choices.vue'
import EvidenceCard from './EvidenceCard.vue'
const documents=computed(()=>[{value:0,label:'全部当前版本'},...docs.value.map(d=>({value:d.id,label:displayName(d)}))])
const modes=[{value:'hit',label:'命中块'},{value:'neighbors',label:'相邻扩展'},{value:'parent',label:'父块'}]
const ranks=[{value:'rrf',label:'混合排序'},{value:'sentence',label:'句组重排'},{value:'cross',label:'交叉编码'}]
const plans=reactive([{doc:0,context:'hit',rank:'rrf'},{doc:0,context:'parent',rank:'cross'}])
const input=ref('用户数据导出权限最长可以申请几天？ | 3'),running=ref(false),progress=ref(''),titles=ref<string[]>([])
interface Result {refs:Source[];ms:number;used:number;budget:number;missing:string[];pass:boolean|null;count:number}
const rows=ref<{question:string;expected:string;items:Result[]}[]>([])
const questions=computed(()=>input.value.split('\n').map(x=>x.trim()).filter(Boolean))
const scores=computed(()=>[0,1].map(i=>{
 const all=rows.value.map(r=>r.items[i]),marked=all.filter(r=>r.pass!==null)
 return {pass:marked.filter(r=>r.pass).length,n:marked.length,ms:Math.round(all.reduce((s,r)=>s+r.ms,0)/(all.length||1)),chars:Math.round(all.reduce((s,r)=>s+r.used,0)/(all.length||1))}
}))
let controller:AbortController|undefined
onUnmounted(()=>controller?.abort())
async function run(){
 const batch=questions.value.map(x=>{const [question,expected='']=x.split('|').map(v=>v.trim());return {question,expected}})
 if(!batch.length||batch.length>20||batch.some(x=>!x.question||x.question.length>400)){error(Error('请填写 1–20 道问题，每题最多 400 字符'));return}
 running.value=true;rows.value=[];controller=new AbortController()
 titles.value=plans.map(p=>[docName(p.doc||null),modes.find(m=>m.value===p.context)?.label,ranks.find(r=>r.value===p.rank)?.label].join(' · '))
 try{
  for(const [n,q] of batch.entries()){
   const items:Result[]=[]
   for(const [i,p] of plans.entries()){
    progress.value='第 '+(n+1)+' / '+batch.length+' 题 · '+(i?'B':'A')
    const opts=params(q.question,p.doc||null,preferred.value,{context:p.context,cross:p.rank==='cross',rerank:p.rank==='sentence'})
    const result=await api('search',{...opts,signal:controller.signal}) as Result
    const texts=result.refs.filter(x=>x.decision==='入选').map(x=>x.context_text||x.text)
    result.count=texts.length
    result.pass=!q.expected?null:q.expected==='拒答'?!texts.length:texts.some(t=>t.includes(q.expected))
    items.push(result)
   }
   rows.value.push({...q,items})
  }
  progress.value='已完成 '+batch.length+' 题'
 }catch(e){if(!controller.signal.aborted)error(e);progress.value='已停止，保留完整结果'}
 finally{running.value=false}
}
function download(){
 const url=URL.createObjectURL(new Blob([JSON.stringify({titles:titles.value,results:rows.value},null,2)],{type:'application/json'}))
 const a=document.createElement('a');a.href=url;a.download='zhiyu-lab.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1500)
}
</script>
<template>
<div class="scroll"><div class="content lab">
 <h1>检索实验室</h1>
 <p>同一批问题，比较两套检索方案。仅在本机查原文，不调用生成模型。</p>
 <div class="grid2">
  <fieldset v-for="(p,i) in plans" :key="i" :disabled="running">
   <h2>{{i?'B · 对照方案':'A · 基准方案'}}</h2>
   <b>文档与版本</b><Choices :label="i?'B 文档':'A 文档'" v-model="p.doc" :items="documents" compact/>
   <b>上下文</b><Choices label="上下文" v-model="p.context" :items="modes"/>
   <b>排序方式</b><Choices label="排序方式" v-model="p.rank" :items="ranks"/>
  </fieldset>
 </div>
 <label for="cases">测试问题 · 每行一题，最多 20 题</label>
 <textarea id="cases" rows="4" v-model="input" :disabled="running" placeholder="问题 | 预期出现的原文或拒答"></textarea>
 <p>竖线后可写预期原文或“拒答”。统计入选上下文中的精确包含，未标注的题不计分。耗时含首次加载。</p>
 <div class="bar">
  <button v-if="!running" class="primary" @click="run">开始对比</button>
  <button v-else class="secondary" @click="controller?.abort()">停止</button>
  <button v-if="rows.length" class="secondary" @click="download">导出含原文的 JSON</button>
  <span role="status">{{progress}}</span>
 </div>
 <template v-if="rows.length">
  <div class="grid2">
   <section v-for="(s,i) in scores" :key="i">
    <b>{{i?'B':'A'}} · {{titles[i]}}</b>
    <h2>{{s.n?'通过 '+s.pass+' / '+s.n:'未标注'}} · 平均 {{s.ms}} ms</h2>
    <progress v-if="s.n" :value="s.pass" :max="s.n"/>
    <p>平均入选 {{s.chars}} 字符</p>
   </section>
  </div>
  <article v-for="(row,n) in rows" :key="n">
   <h2>{{n+1}}. {{row.question}}</h2><p v-if="row.expected">预期 · {{row.expected}}</p>
   <div class="grid2">
    <section v-for="(r,i) in row.items" :key="i">
     <b>{{i?'B':'A'}} · {{r.pass===null?'未评分':r.pass?'通过':'未通过'}} · {{r.ms}} ms</b>
     <p>入选 {{r.count}} / {{r.refs.length}} · {{r.used}} / {{r.budget}} 字符</p>
     <p v-if="r.missing.length">编号缺证 · {{r.missing.join('、')}}</p>
     <details v-if="r.refs.length"><summary>查看排名、入选原因与原文</summary>
     <EvidenceCard v-for="r0 in r.refs" :key="r0.doc+'-'+r0.idx" testing :source="r0"/></details>
    </section>
   </div>
  </article>
 </template>
</div></div>
</template>
<style scoped>
.lab{overflow-wrap:anywhere;line-height:1.6}
.grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin:16px 0 24px}
fieldset,section,textarea{min-width:0;border:1px solid var(--border);padding:16px;border-radius:14px;background:var(--paper)}
fieldset b,label{display:block;margin:12px 0 5px;font-weight:600}
p,summary{color:var(--dim);font-size:13px;margin:6px 0}
textarea,progress{width:100%;accent-color:var(--violet)}
.bar{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:14px 0}
summary{cursor:pointer;color:var(--violet)}
@media(max-width:900px){.grid2{grid-template-columns:1fr}}
</style>
