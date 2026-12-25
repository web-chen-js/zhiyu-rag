<script setup lang="ts">
import Choices from './Choices.vue'
import ModelPicker from './ModelPicker.vue'
import {ref,computed,watch} from 'vue'
import {api,presets,saved,applyCatalog,preferred,loadCatalog} from './state'
const id=ref('deepseek'), key=ref(''), model=ref(''), options=ref<string[]>([])
const preset=computed(()=>presets.value.find(p=>p.id===id.value))
const existing=computed(()=>saved.value.find(p=>p.id===id.value))
const busy=ref(false),visible=ref(false),message=ref(''),failed=ref(false)
function reset(){
 key.value='';visible.value=false;message.value='';failed.value=false
 const p=preset.value
 model.value=existing.value?.model??p?.defaultModel??''
 options.value=p?.models??[]
}
watch(()=>[id.value,preset.value?.id].join(':'),reset,{immediate:true})
function auto(){
 const p=preset.value
 const recommended=[p?.defaultModel,...(p?.models??[])].find(m=>m&&options.value.includes(m))
 model.value=recommended||options.value.find(m=>/flash|mini|plus/i.test(m)&&!/(audio|image|embed|tts|vision|rerank)/i.test(m))||''
 message.value=model.value?'已选择 '+model.value+'，保存后生效。':'未找到推荐项，请手动选择对话模型。'
}
async function run(action:string){
 busy.value=true;failed.value=false;message.value='正在处理…'
 try{
 const data=await api('models/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Rag-Config':'1'},
 body:JSON.stringify({id:id.value,key:key.value,model:model.value})})
 if(action==='list'){options.value=data.models;auto();message.value='已拉取 '+options.value.length+' 个模型。'+message.value}
 else if(action==='test')message.value='连接成功，已收到完整流式回答。'
 else{
 const wasDefault=existing.value?.connection===preferred.value
 applyCatalog(data);reset()
 if(wasDefault && existing.value)preferred.value=existing.value.connection
 message.value=action==='remove'?'配置已移除。':'已保存到本机服务，可在下方设为默认或在对话中选择。'
 }
 }catch(e){failed.value=true;message.value=(e as Error).message}
 finally{busy.value=false}
}
</script>
<template>
<div class="scroll"><div class="models">
 <h1>模型与 API</h1><p>配置知识问答使用的模型。文档切分、向量化与检索仍在本机完成。</p>
 <button v-if="!preset" class="secondary" @click="loadCatalog">重新加载供应商</button>
 <fieldset v-else :disabled="busy" @input="message=''">
  <div class="row"><h2>连接服务商</h2><span>{{existing?'已保存 · 可更新':'尚未配置'}}</span></div>
  <b class="caption">接口供应商</b>
  <Choices label="接口供应商" v-model="id" :items="presets.map(p=>({value:p.id,label:p.label}))"/>
  <small>接口地址 · {{preset.endpoint}}</small>
  <label for="secret">API Key</label>
  <div class="row"><input id="secret" :type="visible?'text':'password'" autocomplete="off" spellcheck="false" v-model.trim="key" :placeholder="existing?'留空沿用此服务商的密钥':'粘贴此服务商的 API Key'"><button class="secondary" @click="visible=!visible">{{visible?'隐藏':'显示'}}</button></div>
  <small>密钥仅保存在本机服务内存中，重启后清除。切换供应商会清空未保存的输入。</small>
  <div class="row"><b class="caption">对话模型</b><button class="text" @click="run('list')">拉取模型</button><button class="text" @click="auto">自动选择</button></div>
  <Choices :key="id" label="对话模型" v-model="model" :items="options.map(value=>({value,label:value}))"/>
  <input aria-label="模型 ID" v-model.trim="model" placeholder="也可以手动输入模型 ID" spellcheck="false">
  <small>预设仅供参考，以账号实际可用模型为准。测试会发送一条简短消息，可能计费，不包含文档。</small>
  <div class="row actions"><button v-if="existing" class="text danger" @click="run('remove')">移除配置</button><button class="secondary" @click="run('test')">测试连接</button><button class="primary" @click="run('save')">保存配置</button></div>
  <p v-if="message" role="status" :class="{danger:failed}">{{message}}</p>
 </fieldset>
 <fieldset><h2 style="margin-bottom:10px">默认回答模型</h2>
 <ModelPicker/>
 <small>对话框与此处共用一个默认模型，刷新后保留。云端会接收问题和入选原文。允许共享记忆后，追问还会携带历史摘要，可能产生费用。</small></fieldset>
</div></div>
</template>
<style scoped>
.models{width:min(680px,92%);margin:32px auto 60px}
h1,h2,label{font-weight:600;color:var(--ink)}h1{font-size:24px}h2{font-size:16px}
p,small{display:block;margin-top:7px;line-height:1.6;overflow-wrap:anywhere}small{color:var(--dim);font-size:13px}
fieldset{min-width:0;border:1px solid var(--border);border-radius:16px;margin-top:20px;padding:clamp(14px,3vw,24px)}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.row>:first-child{margin-right:auto}
.row span{font-size:12px;background:var(--lav);color:var(--violet);padding:4px 10px;border-radius:20px}
label{display:block;margin-top:18px}.row label,.row .text{margin-top:16px}
.caption{display:block;margin:16px 0 8px;color:var(--ink)}
input{display:block;width:100%;min-width:0;margin-top:8px;border:1px solid var(--border);border-radius:9px;background:var(--paper);color:var(--ink);padding:10px;font:inherit}
.row input{flex:1;margin:0}.row:has(input){margin-top:8px}
.actions{justify-content:flex-end;margin-top:18px}.actions .text{margin-top:0}.actions .secondary{margin-right:0}
.text,p[role]{color:var(--violet)}.danger{color:#cc4755!important}
</style>
