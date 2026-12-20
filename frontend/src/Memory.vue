<script setup>
import {ref,onMounted} from 'vue'
import {Brain,RefreshCw,Save} from '@lucide/vue'
import {request} from './api.js'
const emit=defineEmits(['notify']),memories=ref({}),loading=ref(false),saving=ref(''),error=ref('')
async function load(){loading.value=true;try{memories.value=await request('/api/memory');error.value=''}catch(e){error.value=e.message}finally{loading.value=false}}
async function save(key){saving.value=key;try{await request(`/api/memory/${key}`,{method:'PUT',body:{content:memories.value[key].content}});emit('notify','记忆已保存')}catch(e){emit('notify',e.message,'error')}finally{saving.value=''}}
onMounted(load)
</script>
<template><div class="page"><div class="page-heading"><div><span class="eyebrow">个性化学习</span><h1>个人记忆</h1><p>查看 Alfred 了解的学习背景和偏好，随时核对并修正。</p></div><button class="secondary" @click="load"><RefreshCw :size="17"/> 刷新</button></div><p v-if="error" class="error-box">{{error}}</p><div v-if="loading" class="empty-state">正在读取…</div><div class="card-grid"><article v-for="(memory,key) in memories" :key="key" class="panel form-grid"><div class="section-heading"><h3><Brain :size="19"/> {{memory.title}}</h3></div><textarea v-model="memory.content" rows="9" placeholder="暂无内容，可以手动补充…"/><button class="primary" :disabled="!!saving" @click="save(key)"><Save :size="16"/> {{saving===key?'保存中…':'保存'}}</button></article></div></div></template>
