<script setup>
import {ref, computed, onMounted, onBeforeUnmount, nextTick, watch} from 'vue'
import {Sparkles, Plus, ArrowUp, Paperclip, Mic, Square, History, Trash2, Pencil, BookOpen, ListChecks, Brain, Lightbulb, LoaderCircle, RefreshCw, X, Bot} from '@lucide/vue'
import {request, upload, id, readSSE, plainText} from './api.js'
import Markdown from './Markdown.vue'
const props=defineProps({user:Object, initialPrompt:String}), emit=defineEmits(['notify','consume'])
const threads=ref([]), thread=ref(null), messages=ref([]), draft=ref(''), models=ref([]), model=ref(''), busy=ref(false), loading=ref(false), error=ref(''), showHistory=ref(false), attached=ref(null), attaching=ref(false), recorder=ref(null), recording=ref(false), scroll=ref(null), fileInput=ref(null)
let controller, disposed=false, generation=0, recordingStream, audioChunks=[]
const suggestions=[{icon:BookOpen,title:'整理课堂重点',text:'帮我从个人知识库梳理本周课堂的重点知识，并标注来源。'},{icon:ListChecks,title:'制定学习计划',text:'帮我安排今天的学习任务，预留适当的复习时间。'},{icon:Brain,title:'理解与自测',text:'根据我的课程资料给我出几道自测题，逐题检查我的理解。'},{icon:Lightbulb,title:'复盘学习进度',text:'查看我的学习任务，帮我梳理最近的学习进度和下一步。'}]
const name=computed(()=>props.user?.display_name||props.user?.username||'同学')
async function loadThreads(){try{threads.value=await request('/api/threads')}catch(e){if(!disposed)error.value=e.message}}
async function loadModels(){try{models.value=await request('/api/models');const saved=localStorage.getItem(`alfred.model.${props.user.id}`);model.value=models.value.find(m=>m.id===saved)?.id||models.value.find(m=>m.id!=='gemma-local')?.id||models.value[0]?.id||''}catch(e){error.value=e.message}}
watch(model,v=>{if(v)localStorage.setItem(`alfred.model.${props.user.id}`,v)})
function bottom(){nextTick(()=>{if(scroll.value)scroll.value.scrollTop=scroll.value.scrollHeight})}
async function openThread(t){if(busy.value)return;const run=++generation;thread.value=t;messages.value=[];loading.value=true;error.value='';showHistory.value=false;try{const data=await request(`/api/threads/${id(t.thread_id)}/messages`);if(run===generation)messages.value=data}catch(e){if(run===generation)error.value=e.message}finally{if(run===generation){loading.value=false;bottom()}}}
function newChat(){if(busy.value)return;generation++;thread.value=null;messages.value=[];draft.value='';attached.value=null;loading.value=false;error.value='';showHistory.value=false}
defineExpose({newChat})
async function rename(t){const title=window.prompt('对话名称',t.title);if(!title?.trim()||title.trim()===t.title)return;try{await request(`/api/threads/${id(t.thread_id)}`,{method:'PATCH',body:{title:title.trim()}});if(thread.value?.thread_id===t.thread_id)thread.value.title=title.trim();await loadThreads()}catch(e){emit('notify',e.message,'error')}}
async function remove(t){if(!window.confirm(`删除「${t.title}」？`))return;try{await request(`/api/threads/${id(t.thread_id)}`,{method:'DELETE'});if(thread.value?.thread_id===t.thread_id)newChat();await loadThreads()}catch(e){emit('notify',e.message,'error')}}
async function send(){
  if(busy.value||loading.value||(!draft.value.trim()&&!attached.value)||!model.value)return
  const typed=draft.value.trim(), attachment=attached.value
  const content=[typed,attachment?`\n\n[附件 ${attachment.name}]\n${attachment.text}`:''].join('').trim()
  if(content.length>100000){error.value='消息和附件合计超过 100000 字符，请缩短内容。';return}
  busy.value=true;error.value='';controller=new AbortController();const signal=controller.signal
  let sent=false, t=thread.value, first=false
  try{
    if(!t){t=await request('/api/threads',{method:'POST',signal});thread.value=t;first=true}
    const path=`/api/threads/${id(t.thread_id)}`
    const live={id:'live',role:'assistant',content:'',steps:[],tools:[]}
    messages.value.push({id:'pending',role:'user',content:typed||`附件：${attachment.name}`},live)
    draft.value='';attached.value=null;bottom()
    const response=await request(`${path}/run`,{method:'POST',body:{message:content,model_selection:model.value},signal,raw:true});sent=true
    let partial='', final='', lastId=''
    for await(const frame of readSSE(response.body)){
      const {event,data}=frame
      if(event==='error'||data?.error) throw new Error(typeof data==='string'?data:data?.message||data?.error||'AI 服务返回错误')
      const item=messages.value.at(-1)
      if(event.startsWith('messages')&&Array.isArray(data)){
        // LangGraph messages-tuple: [message chunk, metadata]. Restrict to the agent node.
        const [msg,meta]=data
        if(meta?.langgraph_node==='agent'&&(msg?.type==='AIMessageChunk'||msg?.type==='ai'||msg?.type==='AIMessage')){
          if(msg.id&&lastId&&msg.id!==lastId)partial=''
          lastId=msg.id||lastId;partial+=plainText(msg.content);item.content=partial||final
        }
      }
      if(event.startsWith('updates')||data?.agent){
        const update=data?.agent||data?.data?.agent
        for(const msg of update?.messages||[]){if(msg.type!=='ai')continue;const calls=msg.tool_calls||[];if(calls.length){item.tools=calls.map(c=>({name:c.name,status:'running'}));partial=''}else{final=plainText(msg.content);item.content=final;item.tools=[];partial=''}}
      }
      bottom()
    }
    if(signal.aborted)return
    const saved=await request(`${path}/messages`,{signal})
    if(saved.length)messages.value=saved
    if(first){const title=(typed||attachment?.name||'新对话').slice(0,24);await request(path,{method:'PATCH',body:{title}});t.title=title}
    await loadThreads()
  }catch(e){if(!disposed){if(e.name!=='AbortError')error.value=e.message;if(!sent){messages.value=messages.value.filter(m=>!['pending','live'].includes(m.id));draft.value=typed;attached.value=attachment}else if(t){try{messages.value=await request(`/api/threads/${id(t.thread_id)}/messages`)}catch{}}}}finally{busy.value=false;controller=null;bottom()}
}
async function attachFile(file){if(!file)return;attaching.value=true;error.value='';try{if(file.size>25*1024*1024)throw new Error('文件不能超过 25 MB');const result=await upload('/api/parse-file',file);if(!result.text?.trim())throw new Error('没有提取到文本，请检查文件内容');attached.value={name:file.name,text:result.text}}catch(e){error.value=e.message}finally{attaching.value=false;if(fileInput.value)fileInput.value.value=''}}
async function toggleRecord(){if(recording.value){recorder.value?.stop();return}try{if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)throw new Error('录音需要 HTTPS 或 localhost，请使用音频文件上传。');recordingStream=await navigator.mediaDevices.getUserMedia({audio:true});audioChunks=[];recorder.value=new MediaRecorder(recordingStream);recorder.value.ondataavailable=e=>audioChunks.push(e.data);recorder.value.onstop=async()=>{recording.value=false;recordingStream?.getTracks().forEach(t=>t.stop());if(disposed)return;const blob=new Blob(audioChunks,{type:recorder.value.mimeType});await transcribe(new File([blob],`recording.${blob.type.includes('mp4')?'m4a':'webm'}`,{type:blob.type}))};recorder.value.start();recording.value=true}catch(e){error.value=e.message}}
async function transcribe(file){attaching.value=true;try{const data=await upload('/api/transcribe',file);const text=typeof data.text==='string'?data.text:Array.isArray(data.text)?data.text.map(t=>typeof t==='string'?t:t.text||'').join('\n'):'';if(!text.trim())throw new Error('没有识别出语音内容');draft.value+=(draft.value?'\n':'')+text}catch(e){error.value=e.message}finally{attaching.value=false}}
function chooseFile(e){const file=e.target.files[0];if(file?.type.startsWith('audio/')||/\.(wav|mp3|m4a|webm|ogg)$/i.test(file?.name||''))transcribe(file);else attachFile(file);e.target.value=''}
function consume(){if(props.initialPrompt){draft.value=props.initialPrompt;emit('consume')}}
watch(()=>props.initialPrompt,consume)
onMounted(()=>{consume();loadThreads();loadModels()})
onBeforeUnmount(()=>{disposed=true;controller?.abort();if(recording.value)recorder.value?.stop();recordingStream?.getTracks().forEach(t=>t.stop())})
</script>
<template>
  <div class="chat-layout"><aside :class="['history-panel',{visible:showHistory}]"><div class="history-header"><strong><History :size="17"/> 对话记录</strong><button class="icon-button" title="刷新" @click="loadThreads"><RefreshCw :size="16"/></button><button class="icon-button history-close" @click="showHistory=false"><X :size="18"/></button></div><button class="secondary full" :disabled="busy" @click="newChat"><Plus :size="16"/> 新建对话</button><p v-if="!threads.length" class="muted small">暂无对话记录</p><div v-for="t in threads" :key="t.thread_id" :class="['thread-row',{selected:t.thread_id===thread?.thread_id}]"><button class="thread-title" :disabled="busy" @click="openThread(t)">{{t.title}}</button><button class="icon-button" title="重命名" :disabled="busy" @click="rename(t)"><Pencil :size="14"/></button><button class="icon-button danger" title="删除" :disabled="busy" @click="remove(t)"><Trash2 :size="14"/></button></div></aside>
  <section class="chat-main"><div class="chat-head"><button class="secondary history-toggle" @click="showHistory=!showHistory"><History :size="17"/> 历史</button><div><strong>{{thread?.title||'新对话'}}</strong><small>你的个人 AI 学习伙伴</small></div><select v-model="model" :disabled="busy||!models.length" aria-label="选择模型"><option v-if="!models.length" value="">无可用模型</option><option v-for="m in models" :key="m.id" :value="m.id">{{m.name}} · {{m.provider}}</option></select></div>
    <div ref="scroll" class="chat-scroll"><div v-if="loading" class="empty-state"><LoaderCircle class="spin"/> 正在加载对话…</div><div v-else-if="!messages.length" class="welcome"><div class="welcome-symbol"><Sparkles :size="29"/></div><h1>你好，{{name}}。</h1><p>今天想学点什么？我可以帮你整理课堂资料、理解知识，<br class="desktop-only"/> 或制定更适合你的学习计划。</p><div class="suggestions"><button v-for="s in suggestions" :key="s.title" @click="draft=s.text"><component :is="s.icon" :size="21"/><strong>{{s.title}}</strong><span>{{s.text}}</span></button></div></div><div v-else class="messages"><article v-for="m in messages" :key="m.id" :class="['message',m.role]"><div v-if="m.role==='assistant'" class="message-icon"><Bot :size="20"/></div><div class="message-body"><span class="message-name">{{m.role==='assistant'?'Alfred':name}}</span><template v-if="m.role==='assistant'"><template v-if="m.steps?.length"><template v-for="s in m.steps" :key="s.id"><Markdown v-if="s.type==='text'" :text="s.content"/><div v-else-if="s.type==='tools'" class="tool-chip" v-for="t in s.tools" :key="t.id">{{t.name}} 已执行</div></template></template><template v-else><div v-for="t in m.tools||[]" :key="t.name" class="tool-chip">{{t.name}} 正在处理</div><Markdown v-if="m.content" :text="m.content"/><span v-else-if="busy" class="muted"><LoaderCircle class="spin" :size="16"/> 正在思考…</span></template></template><div v-else class="user-text">{{plainText(m.content)}}</div></div></article></div></div>
    <div class="composer-wrap"><p v-if="error" class="error-box" role="alert">{{error}} <button class="link-button" @click="error=''">关闭</button></p><div v-if="attached" class="attachment"><Paperclip :size="16"/> {{attached.name}} <button class="icon-button" @click="attached=null"><X :size="16"/></button></div><form class="composer" @submit.prevent="send"><textarea v-model="draft" :placeholder="recording?'正在录音…':'向 Alfred 提问，或让它帮你安排学习任务…'" rows="3" @keydown.enter.exact.prevent="send"/><div class="composer-tools"><div><input ref="fileInput" type="file" hidden accept=".pdf,.docx,.txt,.md,.csv,.wav,.mp3,.m4a,.webm,.ogg" @change="chooseFile"/><button type="button" class="icon-button" title="上传文件或音频" :disabled="busy||attaching" @click="fileInput.click()"><Paperclip :size="20"/></button><button type="button" :class="['icon-button',{danger:recording}]" :title="recording?'结束录音':'开始录音'" :disabled="busy||attaching" @click="toggleRecord"><component :is="recording?Square:Mic" :size="20"/></button><small v-if="attaching" class="muted">正在处理附件…</small><small v-if="recording" class="danger">正在录音</small></div><button v-if="busy" type="button" class="primary" @click="controller?.abort()"><Square :size="17"/> 停止</button><button v-else class="primary send" :disabled="attaching||recording||loading||(!draft.trim()&&!attached)||!model" title="发送"><ArrowUp :size="22"/></button></div></form><p class="composer-caption">AI 内容可能有误，请结合原始资料核对。Enter 发送 · Shift+Enter 换行</p></div>
  </section></div>
</template>
