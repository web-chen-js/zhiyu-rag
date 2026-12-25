<script setup lang="ts">
import {computed,ref,watch} from 'vue'
import {Search,MessageSquareText,Trash2,FileSearch,FileText,ChevronLeft,ChevronRight,Plus,RefreshCw,LoaderCircle} from '@lucide/vue'
import {ElMessage} from 'element-plus/es/components/message/index.mjs'
import {ElMessageBox} from 'element-plus/es/components/message-box/index.mjs'
import {ElDrawer} from 'element-plus/es/components/drawer/index.mjs'
import {motion} from 'motion-v'
import dayjs from 'dayjs'
import {docs,api,refresh,chat,prefs,loaded,error,busy,type Doc,type Chunk} from './state'
import Choices from './Choices.vue'
import ChunkStats from './ChunkStats.vue'
import UploadZone from './UploadZone.vue'
import {formats,view} from './state'
const zone=ref<InstanceType<typeof UploadZone>>(), importing=ref(false)
const query=ref(''), kind=ref('全部类型'),page=ref(1)
const current=ref<Doc>(), details=ref<Chunk[]>([]), show=ref(false)
watch(view,()=>{show.value=false})
const ext=(name:string)=>name.split('.').pop()!.toUpperCase()
const filtered=computed(()=>docs.value.filter(d=>(kind.value==='全部类型'||kind.value===ext(d.name))&&d.name.toLowerCase().includes(query.value.toLowerCase().trim())))
const per=8
const count=computed(()=>Math.max(1,Math.ceil(filtered.value.length/per)))
const list=computed(()=>filtered.value.slice((page.value-1)*per,page.value*per))
watch([query,kind],()=>page.value=1)
watch(count,()=>page.value=Math.min(page.value,count.value))
function size(n:number){return n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KB':(n/1048576).toFixed(1)+' MB'}
function resetList(){query.value='';kind.value='全部类型';page.value=1}
async function examples(){
 importing.value=true
 try{
  const {added}=await api('examples',{method:'POST'})
  await refresh()
  resetList()
  ElMessage.success(added?'已导入 '+added+' 份资料':'示例资料已存在')
 }catch(e){error(e)}finally{importing.value=false}
}
const batch=ref(1)
async function inspect(d:Doc,n=1){
 batch.value=n
 current.value=d;details.value=[];show.value=true
 try{const rows=await api('docs/'+d.id+'?offset='+(n-1)*50);if(current.value?.id===d.id&&batch.value===n)details.value=rows}catch(e){error(e)}
}
async function activate(id:number){
 try{await api('docs/'+id+'/activate',{method:'POST'});await refresh();current.value=docs.value.find(d=>d.id===id);ElMessage.success('已切换全库检索版本')}
 catch(e){error(e)}
}
async function removeDocument(d:Doc){
 if(busy.value){ElMessage.warning('请等待当前问答结束');return}
 try{await ElMessageBox.confirm('将移除「'+d.name+'」的全部片段和向量，已有对话快照会保留。','删除文档',{confirmButtonText:'删除',cancelButtonText:'取消',type:'warning'})}catch{return}
 try{await api('docs/'+d.id,{method:'DELETE'});await refresh();ElMessage.success('文档已删除')}catch(e){error(e)}
}
</script>
<template>
<!-- 保留上传进度与筛选状态。组件还有抽屉根节点，直接控制文档区的显示。 -->
<div v-show="view==='docs'" class="scroll">
<div class="content">
 <div class="row title">
  <div><h1>文档管理</h1><p>上传原文件，系统会自动切分并建立向量索引。</p></div>
  <button class="primary" :disabled="!!zone?.uploading" @click="zone?.pick()"><Plus/>上传文档</button>
 </div>
 <UploadZone ref="zone" @uploaded="resetList"/>
 <div v-if="loaded && docs.filter(d=>d.sample).length<3" class="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-surface px-4 py-3">
  <span class="text-muted">想先试试问答？可导入权限制度、商品规范和使用指南。</span>
  <button class="text" :disabled="importing" @click="examples">{{importing?'导入中…':'导入示例资料'}}</button>
 </div>
 <div class="row toolbar">
  <h2>文档列表 <span>{{filtered.length}}</span></h2>
  <div class="tools">
   <label class="field"><Search/><input v-model="query" type="search" placeholder="搜索文档名称" aria-label="搜索文档名称"></label>
  </div>
 </div>
 <Choices class="filetypes" label="文档类型" v-model="kind" :items="['全部类型',...formats.map(f=>f.slice(1).toUpperCase())].map(value=>({value,label:value}))"/>
 <div class="doc-table">
  <div class="docrow head"><span>文档名称</span><span>切片数</span><span>上传时间</span><span>状态</span><span>操作</span></div>
  <motion.div v-for="d in list" :key="d.id" class="docrow" :initial="{opacity:0}" :animate="{opacity:1}" :transition="{duration:0.16}">
   <button class="docname" @click="inspect(d)" :title="d.name">
    <span class="filebadge" :class="ext(d.name)"><FileText/><b>{{ext(d.name)==='DOCX'?'DOC':ext(d.name)}}</b></span>
    <span class="docinfo"><span class="filename"><b>{{d.name}}</b><small v-if="d.sample">示例</small></span>
    <small>#{{d.id}} · {{d.latest?"当前":"历史"}} · {{size(d.size)}}<span class="mobile"> · {{d.count}} 个切片</span></small></span>
   </button>
   <span>{{d.count}}</span><span>{{dayjs(d.created).format('YYYY-MM-DD HH:mm')}}</span>
   <span><span class="ready"><i></i>已就绪</span></span>
   <div class="actions">
    <button class="icon" title="对这份文档提问" :aria-label="'向'+d.name+'提问'" @click="chat(d.id)"><MessageSquareText/></button>
    <button class="icon" title="查看切片" aria-label="查看切片" @click="inspect(d)"><FileSearch/></button>
    <button class="icon" title="删除文档" aria-label="删除文档" @click="removeDocument(d)"><Trash2/></button>
   </div>
  </motion.div>
  <div v-if="!loaded" class="empty"><button class="secondary" @click="refresh"><RefreshCw/>重新连接本地服务</button></div>
  <div v-else-if="!list.length" class="empty">{{docs.length?'没有匹配的文档，请更换关键词或类型。':'还没有文档，上传后即可开始问答。'}}</div>
 </div>
 <footer><span>共 {{filtered.length}} 份文档</span><div class="pager"><button aria-label="上一页" class="icon" :disabled="page===1" @click="page--"><ChevronLeft/></button><span>{{page}} / {{count}}</span><button aria-label="下一页" class="icon" :disabled="page===count" @click="page++"><ChevronRight/></button></div></footer>
</div>
</div>
<ElDrawer v-model="show" size="min(510px,100%)" title="文档切片">
 <template v-if="current">
 <h2 class="break">{{current.name}}</h2><p>共 {{current.count}} 个片段 · 上限 {{current.width}} 字符 · 重叠 {{current.overlap}} 字符</p>
 <p>索引 #{{current.id}} · {{current.latest?'全库检索使用此版本':'历史版本，仅指定时检索'}} · {{current.settings?.splitter||'旧版'}}</p>
 <ChunkStats v-if="current.stats" :stats="current.stats"/>
 <div v-for="v in docs.filter(x=>x.family===current?.family&&x.id!==current?.id)" :key="v.id">
 <button class="text" @click="inspect(v)">查看同一原文 #{{v.id}} · {{v.count}} 片段</button>
 </div>
 <button v-if="!current.latest" class="secondary" @click="activate(current.id)">设为全库检索版本</button>
 <button v-if="current.reusable" class="secondary" @click="zone?.rebuild(current.id);show=false">用当前设置预览重切</button>
 <button class="primary" @click="chat(current.id)"><MessageSquareText/>向这份文档提问</button>
 <footer v-if="current.count>50">
 <button class="secondary" :disabled="batch===1" @click="inspect(current,batch-1)">上一组</button>
 <span>{{batch}} / {{Math.ceil(current.count/50)}}</span>
 <button class="secondary" :disabled="batch*50>=current.count" @click="inspect(current,batch+1)">下一组</button>
 </footer>
 <div v-for="c in details" :key="c.idx" class="part"><small>{{c.chapter_title}} {{c.parent_id?" · 父块 "+c.parent_id:""}} {{c.tokens?" · "+c.tokens+" token · 字符 "+c.char_start+"–"+c.char_end:""}} · 片段 {{c.idx}} {{c.page?' · 第 '+c.page+' 页':''}} · {{c.text.length}} 字符</small><div>{{c.text}}</div></div>
 </template>
</ElDrawer>
</template>
