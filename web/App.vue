<script setup lang="ts">
import {computed,onMounted,ref,defineAsyncComponent} from 'vue'
import {ElDialog} from 'element-plus/es/components/dialog/index.mjs'
import {ElConfigProvider} from 'element-plus/es/components/config-provider/index.mjs'
import {ElSlider} from 'element-plus/es/components/slider/index.mjs'
import {ElMessageBox} from 'element-plus/es/components/message-box/index.mjs'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import {Layers3, KeyRound, PanelLeft, Plus, FolderOpen, ScanSearch, Settings2, CircleHelp, Sun, Moon, Menu, X, MessageSquare, Trash2, ChevronRight, HardDrive, MessagesSquare} from '@lucide/vue'
import {general,loadCatalog,view,chat,sessions,current,refresh,save,prefs,busy,model,loaded} from './state'
import Choices from './Choices.vue'
import SplitPicker from './SplitPicker.vue'
import Library from './Library.vue'
const Lab=defineAsyncComponent(()=>import('./Lab.vue'))
const Models=defineAsyncComponent(()=>import('./Models.vue'))
const Workspace=defineAsyncComponent(()=>import('./Workspace.vue'))
const nav=ref(false), collapsed=ref(false), settings=ref(false), help=ref(false)
const title=computed(()=>({lab:'检索实验室',models:'模型与 API',docs:'文档管理',test:'检索测试',chat:'知识问答'})[view.value])
const history=computed(()=>[...sessions.value].sort((a,b)=>b.date-a.date))
function change(page:'lab'|'test'|'docs'|'models'){view.value=page;nav.value=false}
async function remove(id:string){
 if(busy.value&&current.value===id)return
 try{await ElMessageBox.confirm('删除后将无法恢复这段对话。','删除对话',{confirmButtonText:'删除',cancelButtonText:'取消',type:'warning'})}catch{return}
 sessions.value=sessions.value.filter(s=>s.id!==id);save()
 if(current.value===id)current.value=''
}
onMounted(refresh)
onMounted(loadCatalog)
</script>
<template>
<ElConfigProvider :locale="zhCn">
<div class="shell" :class="{collapsed,nav}">
 <div v-if="nav" class="shade" @click="nav=false"></div>
 <aside>
  <div class="brand"><img src="/logo.svg" alt="" width="34"><b>知屿</b><span>知识库</span><button aria-label="关闭菜单" class="icon mobile" @click="nav=false"><X/></button></div>
  <button class="primary create" @click="chat();nav=false"><Plus/>新建对话</button>
  <nav>
   <button :class="{selected:view==='docs'}" @click="change('docs')"><FolderOpen/>文档管理</button>
   <button :class="{selected:view==='test'}" @click="change('test')"><ScanSearch/>检索测试</button>
   <button :class="{selected:view==='lab'}" @click="change('lab')"><Layers3/>检索实验室</button>
   <button :class="{selected:view==='models'}" @click="change('models')"><KeyRound/>模型与 API</button>
  </nav>
  <div class="hlabel">最近对话</div>
  <div class="recent">
   <div v-for="s in history" :key="s.id" class="hist" :class="{selected:current===s.id&&view==='chat'}">
    <button @click="chat(s.doc,s.id);nav=false"><MessageSquare/><span>{{s.turns[0]?.q}}</span></button>
    <button class="icon erase" aria-label="删除对话" :disabled="busy&&current===s.id" @click="remove(s.id)"><Trash2/></button>
   </div>
   <div v-if="!sessions.length" class="nohistory"><MessagesSquare/><span>暂无对话记录</span></div>
  </div>
  <div class="bottom">
   <button @click="settings=true;nav=false"><Settings2/>偏好设置</button>
   <div class="machine"><HardDrive/><div><b>本地工作空间</b><small><i :class="{offline:!model}"></i>{{model?'本地模型 · 按需加载':loaded?'生成模型未连接':'正在连接服务'}}</small></div></div>
  </div>
 </aside>
 <main>
  <header>
   <button class="icon desktop" aria-label="折叠侧栏" @click="collapsed=!collapsed"><PanelLeft/></button>
   <button class="icon mobile" aria-label="打开菜单" @click="nav=true"><Menu/></button>
   <span class="crumb">个人空间</span><ChevronRight class="crumb"/><b>{{title}}</b>
   <div class="grow"></div>
   <button class="icon" title="使用帮助" aria-label="使用帮助" @click="help=true"><CircleHelp/></button>
   <button class="icon" title="切换主题" aria-label="切换主题" @click="prefs.dark=!prefs.dark"><Sun v-if="prefs.dark"/><Moon v-else/></button>
  </header>
  <Library/>
  <Lab v-if="view==='lab'"/>
  <Models v-else-if="view==='models'"/>
  <Workspace v-else-if="view!=='docs'"  :key="view"/>
 </main>
</div>
<ElDialog v-model="settings" title="偏好设置" width="460px" align-center>
 <div class="guide" style="max-height:65vh;overflow:auto;padding:0 10px">
 <b>文档切分</b><p>只对新上传的文档生效。按所选策略切分，PDF 仍按页处理。</p>
 <SplitPicker/>
 <label>每段最多 {{prefs.width}} 字符</label><ElSlider v-model="prefs.width" :min="100" :max="450" :step="10" @input="prefs.overlap=Math.min(prefs.overlap,Math.floor(prefs.width/2)-1)"/>
 <label>相邻长段重叠 {{prefs.overlap}} 字符</label><ElSlider v-model="prefs.overlap" :max="Math.floor(prefs.width/2)-1"/>
 <b>检索与回答</b>
 <Choices label="检索上下文" v-model="prefs.context" :items="[{value:'hit',label:'仅命中块'},{value:'neighbors',label:'相邻扩展'},{value:'parent',label:'返回父块'}]"/>
 <p>旧索引没有父块或位置时使用原片段。精确编号只使用命中块。</p>
 <label><input type="checkbox" v-model="prefs.rerank" @change="prefs.cross=false"> BGE 句组重排 · 实验，增加本机计算耗时</label>
 <label><input type="checkbox" v-model="prefs.cross" @change="prefs.rerank=false"> BGE 交叉编码重排 · CPU 按需加载</label>
 <label v-if="prefs.context==='neighbors'">前后各 {{prefs.radius}} 块<input type="range" min="1" max="3" v-model.number="prefs.radius"></label>
 <label v-if="prefs.context!=='hit'||prefs.rerank||prefs.cross">候选子块 {{prefs.candidates}} 个<input type="range" v-model.number="prefs.candidates" min="6" max="30"></label>
 <label>云端原文预算 {{prefs.cloudBudget}} 字符<input type="range" min="1400" max="10000" step="100" v-model.number="prefs.cloudBudget"></label>
 <p>本地预算 1350 字符。父块本身超限时改用子块。</p><p>每次最多找回 {{prefs.limit}} 个片段</p><ElSlider v-model="prefs.limit" :min="1" :max="6" show-stops/>
 <label>检索门槛 {{prefs.threshold.toFixed(2)}}</label><ElSlider v-model="prefs.threshold" :min="0" :max="1" :step="0.01"/>
 <p>数值越高，筛选越严格。门槛不高于 0.55 时，强关键词匹配最多补 0.08 分。默认使用 BGE-small-zh 与本地 Qwen，云端默认项可在「模型与 API」切换，设置自动保存在本机浏览器。</p></div>
 <template #footer><button class="secondary" @click="Object.assign(prefs,general)">恢复默认</button> <button class="primary" @click="settings=false">完成</button></template>
</ElDialog>
<ElDialog v-model="help" title="如何使用知屿" width="480px" align-center>
 <div class="guide"><b>上传资料</b><p>点击上传或将文件拖进文档管理页。点文件名可查看切分后的文字。无文字层的 PDF 页面会自动做本地文字识别，扫描件耗时更长，建议核对切片。</p>
 <b>提问并核对</b><p>新建对话可以查询全部资料，点每行的问答图标可以只问一份文档。会话记忆最多参考当前对话最近 24 轮，云端携带摘要需单独开启。默认使用本地模型，建议展开来源核对数字。</p>
 <b>找不到答案？</b><p>去检索测试查看匹配片段。试着改写问题，或在偏好设置里适当降低检索门槛。</p>
 <b>数据位置</b><p>本地服务保存切片和向量，浏览器保存对话及引用快照。删除文档不会清除已保存的聊天，敏感内容请一并删除对话。</p></div>
</ElDialog>
</ElConfigProvider>
</template>
