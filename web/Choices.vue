<script setup lang="ts" generic="T extends string | number">
import {computed,ref} from 'vue'
const props=defineProps<{label:string;items:{value:T;label:string}[];disabled?:boolean;compact?:boolean}>()
const choice=defineModel<T>({required:true})
const search=ref('')
const many=computed(()=>props.items.length>(props.compact?5:8))
const visible=computed(()=>props.items.filter(i=>!many.value||i.value===choice.value||i.label.toLowerCase().includes(search.value.trim().toLowerCase())))
</script>
<template>
<div class="choices" role="group" :aria-label="label" :class="{compact}">
 <input v-if="many" type="search" :aria-label="'搜索'+label" :placeholder="'搜索'+label+' · '+items.length+' 项'" v-model="search" :disabled="disabled">
 <div class="chips">
  <button type="button" v-for="i in visible" :key="i.value" :aria-pressed="choice===i.value" :disabled="disabled" @click="choice=i.value;search=''">{{i.label}}</button>
  <span v-if="many && search && !items.some(i=>i.label.toLowerCase().includes(search.trim().toLowerCase()))">没有匹配项</span>
 </div>
</div>
</template>
<style scoped>
.choices{min-width:0;text-align:left;color:var(--text);font-size:13px}
.chips{display:flex;gap:6px;flex-wrap:wrap;align-items:center;max-height:228px;overflow:auto;padding:2px}
.compact .chips{max-height:min(15vh,116px)}
.chips button{white-space:normal;overflow-wrap:anywhere;max-width:100%;padding:6px 11px;min-height:32px;font-size:13px;line-height:1.4;border-radius:9px;background:var(--paper);border:1px solid var(--border);color:var(--text)}
.chips button:hover{background:var(--hover)}
.chips button[aria-pressed=true]{color:var(--violet);background:var(--lav);border-color:var(--violet);font-weight:600}
input{display:block;padding:7px 10px;width:100%;background:var(--paper);color:var(--ink);border:1px solid var(--border);border-radius:8px;margin-bottom:6px}
@media(max-width:600px){.chips button{font-size:12px;padding:6px 8px}}
</style>