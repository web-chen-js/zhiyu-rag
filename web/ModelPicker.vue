<script setup lang="ts">
import {computed} from 'vue'
import {preferred,saved,cloudReady} from './state'
import Choices from './Choices.vue'
const items=computed(()=>[
 {value:'local',label:'Qwen · 本机'},
 ...saved.value.map(s=>({value:s.connection,label:s.label+' · '+s.model})),
 ...(cloudReady.value?[{value:'deepseek',label:'DeepSeek Flash · 环境变量'}]:[])
])
</script>
<template>
 <Choices label="默认回答模型" v-model="preferred" :items="items" compact/>
 <small v-if="preferred==='unavailable'">默认模型不可用，请重新配置或选择其他模型。</small>
</template>