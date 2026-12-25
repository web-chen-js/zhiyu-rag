<script setup lang="ts">
import ChunkStats from './ChunkStats.vue'
import SplitPicker from './SplitPicker.vue'
import {ref,onMounted,onUnmounted,computed} from 'vue'
import {LoaderCircle,SlidersHorizontal,BookOpen} from '@lucide/vue'
import {ElMessage} from 'element-plus/es/components/message/index.mjs'
import {api,refresh,prefs,chat,docs,type Stats,type Chunk} from './state'

const labels={preview:"预览完成 · 未入库",queued:'等待处理',check:'检查文件',split:'提取正文与切分',ocr:'识别扫描页',embed:'向量化',save:'写入知识库',ready:'已完成',failed:'处理失败',cancelled:'已取消'}
interface Job {recovered?:boolean;stats?:Stats;source_doc?:number;preview_only:boolean;duration?:number;id:string;name:string;stage:keyof typeof labels;doc?:number;total:number;done:number;chars:number;page?:number;pages?:number;ocr?:number;error?:string;preview:Chunk[];cancel:boolean;width:number;overlap:number}
const file=ref<HTMLInputElement>(),dragging=ref(false),uploading=ref(''),jobs=ref<Job[]>([])
const errors=ref<{file:File;message:string}[]>([]),originals=new Map<string,File>()
const emit=defineEmits<{uploaded:[]}>()
defineExpose({pick,uploading,rebuild})
function pick(){if(!uploading.value)file.value?.click()}
const active=(j:Job)=>!['preview','ready','failed','cancelled'].includes(j.stage)
const visible=computed(()=>jobs.value.filter(j=>!j.doc||docs.value.some(d=>d.id===j.doc)))
let timer:number|undefined,disposed=false,version=0
const disconnected=ref(false)
async function poll(){
 clearTimeout(timer)
 const request=++version
 try{
  const next:Job[]=await api('imports')
  if(request!==version)return
  disconnected.value=false
  const completed=next.some(j=>j.doc&&!jobs.value.some(old=>old.doc===j.doc))
  jobs.value=next
  for(const j of next)if(j.doc)originals.delete(j.id)
  if(completed){emit('uploaded');await refresh()}
 }catch{disconnected.value=true}
 finally{
  if(!disposed&&request===version&&(disconnected.value||jobs.value.some(active)))timer=window.setTimeout(poll,disconnected.value?3000:700)
 }
}
onMounted(poll)
onUnmounted(()=>{disposed=true;clearTimeout(timer)})
async function dismiss(j:Job){
 try{await api('imports/'+j.id,{method:'DELETE'});if(!active(j))originals.delete(j.id);await poll()}
 catch{ElMessage.warning('连接失败，请稍后重试')}
}
async function retry(j:Job){
 const src=originals.get(j.id)
 if(!src){pick();return}
 await dismiss(j);await upload([src])
}
const previewInput=ref<HTMLInputElement>()
function configuration(){
 const {splitter,width,overlap,aggregate,chapters,parent}=prefs
 return {splitter,width,overlap,aggregate,chapters,parent}
}
function payload(cfg:ReturnType<typeof configuration>,preview:boolean){
 const body=new FormData()
 for(const [k,v] of Object.entries({...cfg,preview_only:preview}))body.append(k,String(v))
 return body
}
async function rebuild(doc:number,preview=true){
 const body=payload(configuration(),preview)
 body.append("source_doc",String(doc))
 try{await api("imports",{method:"POST",body});await poll();document.querySelector(".ingest")?.scrollIntoView()}
 catch(e){ElMessage.error((e as Error).message)}
}
async function resume(j:Job,preview:boolean){
 if(j.source_doc)return rebuild(j.source_doc,preview)
 const src=originals.get(j.id)
 if(src)await upload([src],preview,true)
 else ElMessage.warning("刷新后请重新选择原文件")
}
async function upload(files:FileList|File[]|null|undefined,preview=false,version=false){
 dragging.value=false
 if(uploading.value||!files?.length)return
 const queue=Array.from(files)
 if(file.value)file.value.value=''
 errors.value=[]
 const cfg=configuration()
 if(previewInput.value)previewInput.value.value=""
 for(const [i,f] of queue.entries()){
  uploading.value='正在上传 '+(i+1)+' / '+queue.length+' · '+f.name
  try{
   if(f.size>200*1024*1024)throw Error('原文件超过 200 MB')
   const body=payload(cfg,preview)
   body.append('file',f);body.append('version',String(version))
   const {id}=await api('imports',{method:'POST',body})
   originals.set(id,f)
   await poll()
  }catch(e){errors.value.push({file:f,message:e instanceof Error?e.message:'上传失败'})}
 }
 uploading.value=''
}
</script>
<template>
 <input type="file" ref="file" hidden multiple accept=".txt,.text,.md,.pdf,.docx" @change="upload(($event.target as HTMLInputElement).files)">
 <section class="ingest">
  <button class="drop" :class="{dragging}" :disabled="!!uploading" @click="pick" @dragover.prevent="dragging=true" @dragleave.prevent="dragging=false" @drop.prevent="upload($event.dataTransfer?.files)">
   <img src="/upload.svg" width="124" height="85" alt="">
   <strong v-if="uploading"><LoaderCircle class="spin"/>{{uploading}}</strong>
   <strong v-else-if="dragging">松开鼠标开始处理</strong>
   <strong v-else>拖入原始文档，或<span>点击上传</span></strong>
   <small>TXT / TEXT、Markdown、PDF、DOCX · 每份最多 200 MB</small>
  </button>
  <div class="strip">
   <b><SlidersHorizontal/>切分设置</b>
   <span>仅对新建索引生效</span>
  </div>
  <div class="tune">
   <SplitPicker/>
   <label>每段最多 {{prefs.width}} 字符<input type="range" min="100" max="450" step="10" v-model.number="prefs.width" @input="prefs.overlap=Math.min(prefs.overlap,Math.floor(+($event.target as HTMLInputElement).value/2)-1)"></label>
   <label>相邻长段重叠 {{prefs.overlap}} 字符<input type="range" min="0" :max="Math.floor(prefs.width/2)-1" v-model.number="prefs.overlap"></label>

  </div>
  <div class="strip">
   <input ref="previewInput" type="file" hidden accept=".txt,.text,.md,.pdf,.docx" @change="upload(($event.target as HTMLInputElement).files,true)">
   <button class="secondary" :disabled="!!uploading" @click="previewInput?.click()">选择文件预览切分</button>
   <span>预览不入库。正式入库会在本机保留原文件，可再次切分。</span>
  </div>
 </section>
 <div v-if="disconnected" role="status">正在重新连接处理队列…</div>
 <div v-for="e in errors" :key="e.file.name" class="errors" role="alert">{{e.file.name}} · {{e.message}} <button class="text" @click="upload([e.file])">重试</button></div>
 <section v-if="visible.length" class="tasks" aria-label="文档处理任务">
  <div v-for="j in visible" :key="j.id" class="task">
   <div class="strip"><b>{{j.name}} {{j.recovered?'· 重启后重新处理':''}}</b><span :class="{ok:j.doc,bad:j.error}"><LoaderCircle v-if="active(j)" class="spin"/> {{j.cancel&&active(j)?'正在取消':labels[j.stage]}}</span></div>
   <progress v-if="j.stage==='embed'" :value="j.done" :max="j.total"/>
   <div v-if="j.error" role="alert" class="bad">{{j.error}}</div>
   <small v-else>{{j.pages?'第 '+j.page+' / '+j.pages+' 页 · ':''}}{{j.ocr?'识别 '+j.ocr+' 页 · ':''}}{{j.chars.toLocaleString()}} 字符 · {{j.total.toLocaleString()}} 个切片 · 向量 {{j.done}} / {{j.total}}</small>
   <ChunkStats v-if="j.stats" :stats="j.stats"/>
   <div v-if="j.stage==='preview'" class="links">
    <button class="secondary" @click="resume(j,true)">重新预览</button>
    <button class="primary" @click="resume(j,false)">按当前设置建索引 · 保留旧版</button>
   </div>
   <div class="links">
    <button v-if="j.doc" class="text" @click="chat(j.doc)"><BookOpen/>向这份文档提问</button>
    <button v-if="j.error||j.stage==='cancelled'" class="text" :disabled="!!uploading" @click="retry(j)">{{originals.has(j.id)?'重试':'重新选文件'}}</button>
    <button class="text" :disabled="j.stage==='save'||(j.cancel&&active(j))" @click="dismiss(j)">{{active(j)?'取消处理':'收起任务'}}</button>
   </div>
   <details v-if="j.preview.length" :open="j.stage==='preview'"><summary>预览前 {{j.preview.length}} 个切片</summary>
    <div v-for="c in j.preview" :key="c.idx" class="part"><small>{{c.chapter_title}} · 片段 {{c.idx}} {{c.page?' · 第 '+c.page+' 页':''}}</small><div>{{c.text}}</div></div>
   </details>
  </div>
 </section>
</template>
<style scoped>
.ingest{margin:22px 0 25px;border:1px solid var(--border);border-radius:16px;overflow:hidden}
.ingest .drop{margin:0;border-radius:15px 15px 0 0;height:185px;overflow-wrap:anywhere}
.strip,.links,.tune{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px}
.ingest .strip,.tune,.task{padding:14px 18px}
.strip span,small{font-size:13px;color:var(--dim)}
.strip span{display:inline-flex;gap:6px;align-items:center}
.ingest b{display:flex;align-items:center;gap:7px;color:var(--ink)}.tune{background:var(--soft);gap:15px 30px}.tune label{flex:1;min-width:190px}
input[type=range],progress{display:block;width:100%;margin:10px 0 0;accent-color:var(--violet)}
.task{border:1px solid var(--border);border-radius:14px;margin-bottom:12px;overflow-wrap:anywhere}
.task .strip{margin-bottom:8px}.task .ok{color:var(--ok)}.task .bad{color:var(--el-color-danger)}
.links{margin-top:12px;justify-content:flex-end}
summary{cursor:pointer;color:var(--violet);font-size:13px;padding:8px 0}
@media(max-width:600px){.ingest .strip{justify-content:center}.strip span,small{font-size:12px}.ingest .drop{height:175px}}
</style>
