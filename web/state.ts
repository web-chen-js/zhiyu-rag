import {ref, reactive, computed, watch} from 'vue'
import {ElMessage} from 'element-plus/es/components/message/index.mjs'
import {api,streamChat} from './client'
export {api} from './client'

export interface Stats {total:number;avg:number;parents:number;chapters:number;shortest:number;longest:number;max_tokens:number;hist:number[];split_s:number;embed_s?:number;save_s?:number;elapsed_s?:number}
export interface Doc {latest:number;family:number;reusable:number;stats?:Stats;settings?:{splitter:string;parent:number;aggregate:boolean};id:number;name:string;size:number;created:number;width:number;overlap:number;count:number;sample:number}
export interface Chunk {chapter_title?:string;parent_id?:number;char_start?:number;char_end?:number;tokens?:number;context_text?:string;fallback?:boolean;local_score?:number;original_rank?:number;cross_score?:number;idx:number;page:number;text:string}
export interface Source extends Chunk {doc:number;name:string;score:number;decision?:string;matched_ids?:string[];vector_rank?:number;bm25_rank?:number;rrf?:number;context_of?:number;support?:number}
export interface Memory {query:string;summary:string;turns:number;compressed:number;follow:boolean}
export interface Turn {memory?:Memory;recall?:boolean;q:string;answer:string;refs:Source[];status:string;ms?:number;candidates?:number;modelName?:string;provider?:Provider;tokens?:number}
interface Session {memoryStart?:number;id:string;doc:number|null;turns:Turn[];date:number}
export type Provider=string
export interface Preset {id:string;label:string;endpoint:string;models:string[];defaultModel:string}
export interface Saved {id:string;label:string;connection:string;model:string}
export const presets=ref<Preset[]>([]), saved=ref<Saved[]>([])
// 只记住供应商和模型名称。连接标识在服务重启或重新保存后会变化。
const preference=ref(localStorage.getItem('rag.defaultModel')||'local')
const identity=(s:Saved)=>JSON.stringify([s.id,s.model])
export const preferred=computed<string>({
 get(){
  const choice=preference.value
  if(choice==='local')return choice
  if(choice==='deepseek')return cloudReady.value?choice:'unavailable'
  return saved.value.find(s=>identity(s)===choice)?.connection??'unavailable'
 },
 set(value){
  const entry=saved.value.find(s=>s.connection===value)
  if(!entry && value!=='local' && value!=='deepseek')return
  preference.value=entry?identity(entry):value
  localStorage.setItem('rag.defaultModel',preference.value)
 }
})
export function applyCatalog(data:{presets:Preset[];saved:Saved[]}){
 presets.value=data.presets;saved.value=data.saved

}
export async function loadCatalog(){try{applyCatalog(await api('models'))}catch(e){error(e)}}
export const cloudReady=ref(false)
export const formats=ref(['.pdf','.docx','.txt','.md'])
export const docs=ref<Doc[]>([]), model=ref(false), loaded=ref(false)
export const view=ref<'docs'|'test'|'chat'|'lab'|'models'>('docs')
export const general={splitter:"paragraph",width:320,overlap:40,aggregate:false,chapters:false,parent:0,context:"hit",rerank:false,cross:false,radius:1,candidates:10,cloudBudget:3600,limit:3,threshold:0.55}
export const prefs=reactive({...general,memory:true,cloudMemory:false,dark:false,...JSON.parse(localStorage.getItem('prefs')||'{}')}) as typeof general & {dark:boolean;memory:boolean;cloudMemory:boolean}
watch(prefs,()=>{document.documentElement.classList.toggle('dark',prefs.dark);localStorage.setItem('prefs',JSON.stringify(prefs))},{immediate:true})
export const busy=ref(false), sessions=ref<Session[]>(JSON.parse(localStorage.getItem('sessions')||'[]'))
export const current=ref(''), scope=ref<number|null>(null)
export const active=computed(()=>sessions.value.find(s=>s.id===current.value))
export function displayName(d:Doc){
 return docs.value.some(x=>x.family===d.family&&x.id!==d.id)?d.name+' · #'+d.id+(d.latest?' 当前':' 历史'):d.name
}
export const docName=(id:number|null)=>id==null?'全部文档':docs.value.filter(d=>d.id===id).map(displayName)[0]||'文档已删除'
export const error=(e:unknown)=>ElMessage.error(e instanceof Error?e.message:'服务暂时不可用')
export async function refresh(){
 try{const data=await api('docs'); docs.value=data.items;formats.value=data.formats??formats.value; model.value=data.model;cloudReady.value=!!data.providers?.deepseek;loaded.value=true}
 catch(e){loaded.value=false;error(e)}
}
export function save(){
 try{localStorage.setItem('sessions',JSON.stringify(sessions.value))}
 catch{ElMessage.warning('浏览器存储已满，请清理历史对话')}
}
export function chat(doc:number|null=null,id=''){
 if(busy.value){ElMessage.warning('请先停止正在生成的回答');return}
 current.value=id;scope.value=doc;view.value='chat'
}
let controller:AbortController|undefined
export function stop(){controller?.abort()}
export function params(q:string,doc:number|null,provider:Provider="local",extra:Record<string,unknown>={}){
 return {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,doc,provider:provider==="local"||provider==="deepseek"?provider:"configured",connection:provider,context:prefs.context,rerank:prefs.rerank,candidates:prefs.candidates,cloud_budget:prefs.cloudBudget,limit:prefs.limit,threshold:prefs.threshold,cross:prefs.cross,radius:prefs.radius,...extra})}
}
export const remembered=computed(()=>prefs.memory&&active.value?active.value.turns.slice(active.value.memoryStart??0).filter(t=>!t.status&&t.answer).slice(-24):[])
export function forget(){
 if(active.value){active.value.memoryStart=active.value.turns.length;save();ElMessage.success('已重置记忆，原消息仍可查看')}
}
export async function send(question:string,provider:Provider=preferred.value){

 const q=question.trim()
 if(!q||busy.value)return
 if(!docs.value.length||(scope.value!==null&&!docs.value.some(d=>d.id===scope.value))){
   ElMessage.warning('请先添加可用文档或新建对话');return
 }
 if(!active.value){
   current.value=crypto.randomUUID()
   sessions.value.unshift({id:current.value,turns:[],doc:scope.value,date:Date.now()})
 }
 const session=active.value!
 const history=remembered.value.map(t=>({q:t.q,answer:t.answer.slice(0,600),recall:!!t.recall}))
 session.date=Date.now()
 session.turns.push({q,provider,modelName:saved.value.find(x=>x.connection===provider)?.model,answer:'',refs:[],status:'正在连接'})
 const turn=session.turns.at(-1)!
 controller=new AbortController()
 busy.value=true
 let finished=false
 try{
   await streamChat({...params(q,scope.value,provider,{history,share_memory:prefs.cloudMemory}),signal:controller.signal},(event,data)=>{
     const x=JSON.parse(data)
     if(event==='memory')turn.memory=x
     if(event==='status')turn.status=x
     if(event==='sources'){turn.refs=x.refs;turn.ms=x.ms;turn.candidates=x.candidates}
     if(event==='usage')turn.tokens=x.total_tokens
     if(event==='delta'){turn.status='';turn.answer+=x}
     if(event==='done'){turn.recall=x==='recall';finished=true;turn.status=''}
     if(event==='failed'){finished=true;turn.status=x}
   })
   if(!finished)turn.status='连接中断，回答可能不完整'
 }catch(e){turn.status=controller.signal.aborted?'已停止生成':'生成中断，请重试'}
 finally{busy.value=false;controller=undefined;save()}
}
