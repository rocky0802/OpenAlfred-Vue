<script setup>
import {ref, computed, onMounted, onBeforeUnmount, nextTick, watch} from 'vue'
import {Sparkles, Plus, ArrowUp, Paperclip, Mic, Square, History, Trash2, Pencil, BookOpen, ListChecks, Brain, Lightbulb, LoaderCircle, RefreshCw, X, Bot, Search} from '@lucide/vue'
import {request, upload, id, readSSE, plainText} from './api.js'
import Markdown from './Markdown.vue'
const props=defineProps({user:Object, initialPrompt:String}), emit=defineEmits(['notify','consume','open-settings'])
const threads=ref([]), thread=ref(null), messages=ref([]), draft=ref(''), models=ref([]), model=ref(''), agentAvatar=ref(''), busy=ref(false), loading=ref(false), error=ref(''), showHistory=ref(false), attached=ref(null), images=ref([]), threadQuery=ref(''), attaching=ref(false), recorder=ref(null), recording=ref(false), scroll=ref(null), fileInput=ref(null)
const weather=ref(null),weatherStatus=ref('loading')
let controller, disposed=false, generation=0, recordingStream, audioChunks=[]
const filteredThreads=computed(()=>threads.value.filter(item=>!threadQuery.value.trim()||item.title.toLowerCase().includes(threadQuery.value.trim().toLowerCase())))
const threadGroups=computed(()=>{const now=Date.now(), day=86400000, groups=[{title:'今天',items:[]},{title:'最近 7 天',items:[]},{title:'最近 30 天',items:[]},{title:'更早',items:[]}];for(const item of filteredThreads.value){const age=now-(Date.parse(item.updated_at||item.created_at)||0);const index=age<day?0:age<7*day?1:age<30*day?2:3;groups[index].items.push(item)}return groups.filter(group=>group.items.length)})
const suggestions=[{icon:BookOpen,title:'整理课堂重点',text:'帮我从个人知识库梳理本周课堂的重点知识，并标注来源。'},{icon:ListChecks,title:'制定学习计划',text:'帮我安排今天的学习任务，预留适当的复习时间。'},{icon:Brain,title:'理解与自测',text:'根据我的课程资料给我出几道自测题，逐题检查我的理解。'},{icon:Lightbulb,title:'复盘学习进度',text:'查看我的学习任务，帮我梳理最近的学习进度和下一步。'}]
const name=computed(()=>props.user?.display_name||props.user?.username||'同学')
async function loadThreads(){try{threads.value=await request('/api/threads')}catch(e){if(!disposed)error.value=e.message}}
async function loadModels(){try{models.value=await request('/api/models');const saved=localStorage.getItem(`alfred.model.${props.user.id}`);model.value=models.value.find(m=>m.id===saved)?.id||models.value.find(m=>m.id!=='gemma-local')?.id||models.value[0]?.id||''}catch(e){error.value=e.message}}
async function loadAgentAvatar(){try{agentAvatar.value=(await request('/api/agent/config')).agent_avatar_url||''}catch{agentAvatar.value=''}}
async function loadWeather(){try{const result=await request('/api/weather/current');weather.value=result.weather;weatherStatus.value=result.needs_location?'needs-location':'ready'}catch{weatherStatus.value='unavailable'}}
watch(model,v=>{if(v)localStorage.setItem(`alfred.model.${props.user.id}`,v)})
function bottom(){nextTick(()=>{if(scroll.value)scroll.value.scrollTop=scroll.value.scrollHeight})}
function syncThreadUrl(threadId){const url=new URL(window.location.href);if(threadId)url.searchParams.set('thread',threadId);else url.searchParams.delete('thread');history.replaceState(null,'',url)}
async function openThread(t){if(busy.value)return;const run=++generation;thread.value=t;syncThreadUrl(t.thread_id);messages.value=[];loading.value=true;error.value='';showHistory.value=false;try{const data=await request(`/api/threads/${id(t.thread_id)}/messages`);if(run===generation)messages.value=data}catch(e){if(run===generation)error.value=e.message}finally{if(run===generation){loading.value=false;bottom()}}}
function newChat(){if(busy.value)return;generation++;thread.value=null;syncThreadUrl('');messages.value=[];draft.value='';attached.value=null;images.value=[];loading.value=false;error.value='';showHistory.value=false}
defineExpose({newChat})
async function rename(t){const title=window.prompt('对话名称',t.title);if(!title?.trim()||title.trim()===t.title)return;try{await request(`/api/threads/${id(t.thread_id)}`,{method:'PATCH',body:{title:title.trim()}});if(thread.value?.thread_id===t.thread_id)thread.value.title=title.trim();await loadThreads()}catch(e){emit('notify',e.message,'error')}}
async function remove(t){if(!window.confirm(`删除「${t.title}」？`))return;try{await request(`/api/threads/${id(t.thread_id)}`,{method:'DELETE'});if(thread.value?.thread_id===t.thread_id)newChat();await loadThreads()}catch(e){emit('notify',e.message,'error')}}
async function send(){
  if(busy.value||loading.value||(!draft.value.trim()&&!attached.value&&!images.value.length)||!model.value)return
  const typed=draft.value.trim(), attachment=attached.value
  const imageAttachments=images.value.slice()
  const content=[typed,attachment?`\n\n[附件 ${attachment.name}]\n${attachment.text}`:''].join('').trim()
  if(!content&&!imageAttachments.length)return
  if(content.length>100000){error.value='消息和附件合计超过 100000 字符，请缩短内容。';return}
  busy.value=true;error.value='';controller=new AbortController();const signal=controller.signal
  let sent=false, t=thread.value, first=false
  try{
    if(!t){t=await request('/api/threads',{method:'POST',signal});thread.value=t;first=true}
    const path=`/api/threads/${id(t.thread_id)}`
    const live={id:'live',role:'assistant',content:'',steps:[],tools:[]}
    messages.value.push({id:'pending',role:'user',content:content||'请分析这张图片。',images:imageAttachments.map(image=>image.data)},live)
    draft.value='';attached.value=null;images.value=[];bottom()
    const response=await request(`${path}/run`,{method:'POST',body:{message:content||'请分析这张图片。',images:imageAttachments.map(image=>image.data),model_selection:model.value},signal,raw:true});sent=true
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
    if(first){const title=(typed||attachment?.name||imageAttachments[0]?.name||'图片问答').slice(0,24);await request(path,{method:'PATCH',body:{title}});t.title=title}
    await loadThreads()
  }catch(e){if(!disposed){if(e.name!=='AbortError')error.value=e.message;if(!sent){messages.value=messages.value.filter(m=>!['pending','live'].includes(m.id));draft.value=typed;attached.value=attachment;images.value=imageAttachments}else if(t){try{messages.value=await request(`/api/threads/${id(t.thread_id)}/messages`)}catch{}}}}finally{busy.value=false;controller=null;bottom()}
}
async function attachImage(file){if(!file)return;if(!['image/jpeg','image/png','image/webp'].includes(file.type)){error.value='图片仅支持 JPEG、PNG 或 WebP 格式';return}if(file.size>8*1024*1024){error.value='单张图片不能超过 8 MB';return}if(images.value.length>=4){error.value='每条消息最多附加 4 张图片';return}if(images.value.reduce((total,image)=>total+image.size,0)+file.size>20*1024*1024){error.value='图片总大小不能超过 20 MB';return}attaching.value=true;error.value='';try{const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(new Error('读取图片失败'));reader.readAsDataURL(file)});images.value.push({name:file.name||'剪贴板图片',data,size:file.size})}catch(e){error.value=e.message}finally{attaching.value=false}}
async function attachFile(file){if(!file)return;attaching.value=true;error.value='';try{if(file.size>25*1024*1024)throw new Error('文件不能超过 25 MB');const result=await upload('/api/parse-file',file);if(!result.text?.trim())throw new Error('没有提取到文本，请检查文件内容');attached.value={name:file.name,text:result.text}}catch(e){error.value=e.message}finally{attaching.value=false;if(fileInput.value)fileInput.value.value=''}}
async function toggleRecord(){if(recording.value){recorder.value?.stop();return}try{if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)throw new Error('录音需要 HTTPS 或 localhost，请使用音频文件上传。');recordingStream=await navigator.mediaDevices.getUserMedia({audio:true});audioChunks=[];recorder.value=new MediaRecorder(recordingStream);recorder.value.ondataavailable=e=>audioChunks.push(e.data);recorder.value.onstop=async()=>{recording.value=false;recordingStream?.getTracks().forEach(t=>t.stop());if(disposed)return;const blob=new Blob(audioChunks,{type:recorder.value.mimeType});await transcribe(new File([blob],`recording.${blob.type.includes('mp4')?'m4a':'webm'}`,{type:blob.type}))};recorder.value.start();recording.value=true}catch(e){error.value=e.message}}
async function transcribe(file){attaching.value=true;try{const data=await upload('/api/transcribe',file);const text=typeof data.text==='string'?data.text:Array.isArray(data.text)?data.text.map(t=>typeof t==='string'?t:t.text||'').join('\n'):'';if(!text.trim())throw new Error('没有识别出语音内容');draft.value+=(draft.value?'\n':'')+text}catch(e){error.value=e.message}finally{attaching.value=false}}
function chooseFile(e){const file=e.target.files[0];if(file?.type.startsWith('image/'))attachImage(file);else if(file?.type.startsWith('audio/')||/\.(wav|mp3|m4a|webm|ogg)$/i.test(file?.name||''))transcribe(file);else attachFile(file);e.target.value=''}
function pasteImage(event){const file=Array.from(event.clipboardData?.items||[]).find(item=>item.type.startsWith('image/'))?.getAsFile();if(file){event.preventDefault();attachImage(file)}}
function dropImages(event){const files=Array.from(event.dataTransfer?.files||[]).filter(file=>file.type.startsWith('image/'));for(const file of files)attachImage(file)}
function consume(){if(props.initialPrompt){draft.value=props.initialPrompt;emit('consume')}}
watch(()=>props.initialPrompt,consume)
onMounted(async()=>{consume();await Promise.all([loadThreads(),loadModels(),loadAgentAvatar(),loadWeather()]);const threadId=new URLSearchParams(location.search).get('thread');const existing=threads.value.find(item=>item.thread_id===threadId);if(existing)await openThread(existing)})
onBeforeUnmount(()=>{disposed=true;controller?.abort();if(recording.value)recorder.value?.stop();recordingStream?.getTracks().forEach(t=>t.stop())})
</script>
<template>
  <div class="chat-layout"><aside :class="['history-panel',{visible:showHistory}]"><div class="history-header"><strong><History :size="17"/> 对话记录</strong><button class="icon-button" title="刷新" @click="loadThreads"><RefreshCw :size="16"/></button><button class="icon-button history-close" @click="showHistory=false"><X :size="18"/></button></div><button class="secondary full" :disabled="busy" @click="newChat"><Plus :size="16"/> 新建对话</button><label class="thread-search"><Search :size="16"/><input v-model="threadQuery" placeholder="搜索对话" aria-label="搜索对话"/></label><p v-if="!filteredThreads.length" class="muted small">{{threadQuery?'没有匹配的对话':'暂无对话记录'}}</p><section v-for="group in threadGroups" :key="group.title" class="thread-group"><small class="muted">{{group.title}}</small><div v-for="t in group.items" :key="t.thread_id" :class="['thread-row',{selected:t.thread_id===thread?.thread_id}]"><button class="thread-title" :disabled="busy" @click="openThread(t)">{{t.title}}</button><button class="icon-button" title="重命名" :disabled="busy" @click="rename(t)"><Pencil :size="14"/></button><button class="icon-button danger" title="删除" :disabled="busy" @click="remove(t)"><Trash2 :size="14"/></button></div></section></aside>
  <section class="chat-main" @dragover.prevent @drop.prevent="dropImages"><div class="chat-head"><button class="secondary history-toggle" @click="showHistory=!showHistory"><History :size="17"/> 历史</button><div><strong>{{thread?.title||'新对话'}}</strong><small>你的个人 AI 学习伙伴</small></div><select v-model="model" :disabled="busy||!models.length" aria-label="选择模型"><option v-if="!models.length" value="">无可用模型</option><option v-for="m in models" :key="m.id" :value="m.id">{{m.name}} · {{m.provider}}</option></select></div>
    <div ref="scroll" class="chat-scroll"><div v-if="loading" class="empty-state"><LoaderCircle class="spin"/> 正在加载对话…</div><div v-else-if="!messages.length" class="welcome"><div class="welcome-symbol"><Sparkles :size="29"/></div><h1>你好，{{name}}。</h1><p>今天想学点什么？我可以帮你整理课堂资料、理解知识，<br class="desktop-only"/> 或制定更适合你的学习计划。</p><article v-if="weather?.current" class="weather-card"><div><strong>{{weather.location?.label}}</strong><span>{{weather.current.weather}} · {{weather.current.temperature}}°C · 体感 {{weather.current.apparent_temperature}}°C</span></div><div><strong>今日预报</strong><span>{{weather.daily?.temperature_min}}–{{weather.daily?.temperature_max}}°C · 降水概率 {{weather.daily?.rain_probability}}%</span></div></article><div v-else-if="weatherStatus === 'needs-location'" class="weather-card weather-empty"><span>设置天气位置后，可在这里查看本地天气。</span><button class="secondary" @click="emit('open-settings')">设置位置</button></div><div class="suggestions"><button v-for="s in suggestions" :key="s.title" @click="draft=s.text"><component :is="s.icon" :size="21"/><strong>{{s.title}}</strong><span>{{s.text}}</span></button></div></div><div v-else class="messages"><article v-for="m in messages" :key="m.id" :class="['message',m.role]"><div v-if="m.role==='assistant'" class="message-icon"><img v-if="agentAvatar" :src="agentAvatar" alt=""/><Bot v-else :size="20"/></div><div class="message-body"><span class="message-name">{{m.role==='assistant'?'Alfred':name}}</span><template v-if="m.role==='assistant'"><template v-if="m.steps?.length"><template v-for="s in m.steps" :key="s.id"><Markdown v-if="s.type==='text'" :text="s.content"/><div v-else-if="s.type==='tools'" class="tool-chip" v-for="t in s.tools" :key="t.id">{{t.name}} 已执行</div></template></template><template v-else><div v-for="t in m.tools||[]" :key="t.name" class="tool-chip">{{t.name}} 正在处理</div><Markdown v-if="m.content" :text="m.content"/><span v-else-if="busy" class="muted"><LoaderCircle class="spin" :size="16"/> 正在思考…</span></template></template><template v-else><div v-if="m.images?.length" class="message-images"><img v-for="(image,index) in m.images" :key="index" :src="image" :alt="`附加图片 ${index+1}`"/></div><div class="user-text">{{plainText(m.content)}}</div></template></div></article></div></div>
    <div class="composer-wrap"><p v-if="error" class="error-box" role="alert">{{error}} <button class="link-button" @click="error=''">关闭</button></p><div v-if="attached" class="attachment"><Paperclip :size="16"/> {{attached.name}} <button class="icon-button" aria-label="移除附件" @click="attached=null"><X :size="16"/></button></div><div v-if="images.length" class="image-attachments"><div v-for="(image,index) in images" :key="index" class="image-attachment"><img :src="image.data" :alt="image.name"/><button class="icon-button" aria-label="移除图片" @click="images.splice(index,1)"><X :size="15"/></button></div></div><form class="composer" @submit.prevent="send"><textarea v-model="draft" :placeholder="recording?'正在录音…':'向 Alfred 提问，或让它帮你安排学习任务…'" rows="3" @keydown.enter.exact.prevent="send" @paste="pasteImage"/><div class="composer-tools"><div><input ref="fileInput" type="file" hidden accept="image/jpeg,image/png,image/webp,.pdf,.docx,.txt,.md,.csv,.wav,.mp3,.m4a,.webm,.ogg" @change="chooseFile"/><button type="button" class="icon-button" title="上传图片、文件或音频" :disabled="busy||attaching" @click="fileInput.click()"><Paperclip :size="20"/></button><button type="button" :class="['icon-button',{danger:recording}]" :title="recording?'结束录音':'开始录音'" :disabled="busy||attaching" @click="toggleRecord"><component :is="recording?Square:Mic" :size="20"/></button><small v-if="attaching" class="muted">正在处理附件…</small><small v-if="recording" class="danger">正在录音</small></div><button v-if="busy" type="button" class="primary" @click="controller?.abort()"><Square :size="17"/> 停止</button><button v-else class="primary send" :disabled="attaching||recording||loading||(!draft.trim()&&!attached&&!images.length)||!model" title="发送"><ArrowUp :size="22"/></button></div></form><p class="composer-caption">可粘贴或拖入图片，也可上传 PDF、DOCX 或音频。Enter 发送 · Shift+Enter 换行</p></div>
  </section></div>
</template>
