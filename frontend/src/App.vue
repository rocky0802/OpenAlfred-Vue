<script setup>
import { ref, onMounted, onBeforeUnmount, computed } from 'vue'
import { Sparkles, MessageCircle, LibraryBig, CalendarCheck, Bell, Brain, Boxes, Settings, LogOut, Menu, X, Plus, Mail, Phone, ChevronRight, PanelLeftClose } from '@lucide/vue'
import { request, token, setToken } from './api.js'
import Chat from './Chat.vue'
import Knowledge from './Knowledge.vue'
import Tasks from './Tasks.vue'
import Memory from './Memory.vue'
import Toolbox from './Toolbox.vue'
import SettingsPage from './Settings.vue'
import Integrations from './Integrations.vue'

const user = ref(null), boot = ref(true), loginMode = ref(true), form = ref({username:'', password:'', display_name:''})
const authBusy = ref(false), authError = ref(''), page = ref('chat'), drawer = ref(false), chat = ref(), chatPrompt = ref(''), notices = ref([])
const sipInfo = ref(null), showSip = ref(false), showTutorial = ref(false), showOnboarding = ref(false)
let onboardingAfterSip = false
const nav = [
  {key:'chat', label:'AI 伴学', icon:MessageCircle}, {key:'knowledge', label:'知识库', icon:LibraryBig},
  {key:'todos', label:'学习任务', icon:CalendarCheck}, {key:'reminders', label:'学习提醒', icon:Bell},
  {key:'memory', label:'个人记忆', icon:Brain}, {key:'toolbox', label:'学习工具', icon:Boxes},
  {key:'email', label:'邮箱', icon:Mail}, {key:'calls', label:'通话记录', icon:Phone}, {key:'settings', label:'设置', icon:Settings},
]
const current = computed(() => nav.find(item => item.key === page.value))
function notify(message, kind='success') {
  const key = Date.now() + Math.random()
  notices.value.push({key,message,kind})
  setTimeout(() => { notices.value = notices.value.filter(n=>n.key!==key) }, 5500)
}
function navigate(key){ page.value=key; drawer.value=false }
function ask(prompt) { chatPrompt.value=prompt; navigate('chat') }
function logout(){ setToken(''); user.value=null; page.value='chat'; authError.value=''; form.value.password=''; chatPrompt.value='' }
function expired(){ logout(); authError.value='登录已过期，请重新登录。' }
async function loadSip(show=true){try{sipInfo.value=await request('/api/auth/me/sip');showSip.value=show&&sipInfo.value.available}catch{sipInfo.value=null}}
async function checkOnboarding(){try{const unseen=!(await request('/api/onboarding')).seen;if(showSip.value)onboardingAfterSip=unseen;else showOnboarding.value=unseen}catch{showOnboarding.value=false}}
async function closeOnboarding(){try{await request('/api/onboarding',{method:'POST',body:{seen:true}})}finally{showOnboarding.value=false}}
async function finishTutorial(){showTutorial.value=false;if(showOnboarding.value)await closeOnboarding()}
function closeSip(){showSip.value=false;if(onboardingAfterSip){showOnboarding.value=true;onboardingAfterSip=false}}
async function copySip(value){try{await navigator.clipboard.writeText(value);notify('已复制')}catch{notify('复制失败，请手动复制','error')}}
async function submitAuth(){
  authBusy.value=true; authError.value=''
  try {
    const method = loginMode.value?'login':'register'
    const payload = {username:form.value.username.trim(), password:form.value.password, ...(loginMode.value?{}:{display_name:form.value.display_name.trim()})}
    const result=await request(`/api/auth/${method}`,{method:'POST',body:payload,auth:false})
    setToken(result.token); user.value=result.user; form.value.password=''; page.value='chat'
    try { user.value=await request('/api/auth/me'); await loadSip(); await checkOnboarding() } catch(e){ if(user.value) notify(e.message,'error') }
  } catch(e){ authError.value=e.message } finally {authBusy.value=false}
}
onMounted(async()=>{ window.addEventListener('alfred-unauthorized',expired); if(token()) { try {user.value=await request('/api/auth/me'); await checkOnboarding()}catch(e){authError.value=e.message} } boot.value=false })
onBeforeUnmount(()=>window.removeEventListener('alfred-unauthorized',expired))
</script>

<template>
  <div v-if="boot" class="boot"><div class="brandmark"><Sparkles :size="28"/></div><p>正在连接学习空间…</p></div>
  <main v-else-if="!user" class="auth-layout">
    <section class="auth-art"><div class="auth-brand"><span class="brandmark"><Sparkles/></span> OpenAlfred</div><div class="auth-story"><span class="eyebrow">AI 学习空间</span><h1>让每一次学习<br>都有迹可循。</h1><p>整理资料、探索知识、安排下一步学习。<br>一个懂你学习节奏的智能伙伴。</p><div class="art-cards"><div><LibraryBig/><strong>知识就在手边</strong><small>让课堂资料成为可检索的个人知识库</small></div><div><CalendarCheck/><strong>清晰的学习节奏</strong><small>管理学习任务与复习提醒</small></div></div></div><small class="art-footer">OpenAlfred × 学习生产力</small></section>
    <section class="auth-form-wrap"><div class="auth-form"><div class="brandmark mobile-brand"><Sparkles/></div><h2>{{ loginMode?'欢迎回来':'创建学习空间' }}</h2><p class="muted">{{ loginMode?'登录，继续你的学习旅程。':'注册后即可使用个人知识库和 AI 助手。' }}</p><form @submit.prevent="submitAuth"><label>用户名<input v-model="form.username" required minlength="2" autocomplete="username" placeholder="输入用户名"/></label><label v-if="!loginMode">昵称<input v-model="form.display_name" placeholder="你的称呼"/></label><label>密码<input v-model="form.password" type="password" required minlength="6" :autocomplete="loginMode?'current-password':'new-password'" placeholder="至少 6 个字符"/></label><p v-if="authError" class="error-box" role="alert">{{authError}}</p><button class="primary full" :disabled="authBusy">{{authBusy?'正在处理…':loginMode?'登录':'注册'}}<ChevronRight :size="18"/></button></form><p class="auth-switch">{{loginMode?'还没有账号？':'已有账号？'}} <button class="link-button" @click="loginMode=!loginMode;authError=''">{{loginMode?'立即注册':'返回登录'}}</button></p></div></section>
  </main>
  <div v-else class="app-shell">
    <div v-if="drawer" class="overlay" @click="drawer=false"/>
    <aside class="sidebar" :class="{open:drawer}"><div class="brand"><div class="brandmark"><Sparkles :size="21"/></div><div><strong>OpenAlfred</strong><small>学习空间</small></div><button class="icon-button sidebar-close" aria-label="关闭菜单" @click="drawer=false"><PanelLeftClose :size="20"/></button></div>
      <button class="new-chat" @click="navigate('chat');chatPrompt='';chat?.newChat()"><Plus :size="20"/> 开启新对话</button>
      <p class="nav-label">工作空间</p><nav><button v-for="item in nav" :key="item.key" :class="['nav-item',{active:page===item.key}]" @click="navigate(item.key)"><component :is="item.icon" :size="19"/><span>{{item.label}}</span></button></nav>
      <div class="sidebar-bottom"><div class="profile"><img v-if="user.avatar_url" :src="user.avatar_url" alt=""/><div v-else class="avatar">{{(user.display_name||user.username).slice(0,1).toUpperCase()}}</div><div><strong>{{user.display_name||user.username}}</strong><small>{{user.username}}</small></div><button class="icon-button" title="退出登录" @click="logout"><LogOut :size="18"/></button></div></div>
    </aside>
    <section class="workspace"><header class="topbar"><button class="icon-button mobile-menu" aria-label="打开菜单" @click="drawer=true"><Menu/></button><div class="breadcrumb"><component :is="current?.icon" :size="18"/><span>{{current?.label}}</span></div><span class="top-tag"><span></span>个人学习空间</span></header>
      <div class="main-content" :class="{'chat-content':page==='chat'}"><Chat v-if="page==='chat'" ref="chat" :user="user" :initial-prompt="chatPrompt" @consume="chatPrompt=''" @notify="notify" @open-settings="navigate('settings')"/><Knowledge v-else-if="page==='knowledge'" @notify="notify" @ask="ask"/><Tasks v-else-if="page==='todos'||page==='reminders'" :key="page" :kind="page" @notify="notify" @ask="ask"/><Memory v-else-if="page==='memory'" @notify="notify"/><Toolbox v-else-if="page==='toolbox'" @notify="notify" @ask="ask"/><SettingsPage v-else-if="page==='settings'" :user="user" @notify="notify" @profile="user=$event" @tutorial="showTutorial=true" @sip="loadSip"/><Integrations v-else :key="page" :kind="page" @notify="notify"/></div>
    </section>
  </div>
  <div v-if="showSip&&sipInfo" class="modal-backdrop" @click.self="closeSip"><section class="panel dialog form-grid"><div class="section-heading"><h2>手机软电话</h2><button class="icon-button" aria-label="关闭" @click="closeSip"><X/></button></div><p>在任意手机安装 Zoiper 或 Linphone，选择第三方 SIP 账号，并直接填写下面的服务器、端口、用户名和密码。手机可使用蜂窝网络或任意 Wi-Fi。</p><label>SIP 服务器<div class="copy-value"><input :value="sipInfo.server||'请在服务器配置 SIP_SERVER'" readonly/><button class="secondary" :disabled="!sipInfo.server" @click="copySip(sipInfo.server)">复制</button></div></label><div class="two-col"><label>用户名<div class="copy-value"><input :value="sipInfo.username||sipInfo.extension" readonly/><button class="secondary" @click="copySip(sipInfo.username||sipInfo.extension)">复制</button></div></label><label>端口<input :value="sipInfo.port" readonly/></label></div><label>SIP 密码<div class="copy-value"><input :value="sipInfo.password" readonly/><button class="secondary" @click="copySip(sipInfo.password)">复制</button></div></label><p class="muted">传输协议：{{sipInfo.transport||'UDP'}}。分机注册成功后，需配置 LiveKit SIP 桥接和语音 Worker，才能拨 <strong>{{sipInfo.dial_code}}</strong> 呼入 Alfred。</p><button class="primary" @click="closeSip">完成</button></section></div>
  <div v-if="showOnboarding||showTutorial" class="modal-backdrop" @click.self="showOnboarding?closeOnboarding():showTutorial=false"><section class="panel dialog form-grid"><div class="section-heading"><h2>{{showOnboarding?'欢迎使用 OpenAlfred':'快速使用指南'}}</h2><button class="icon-button" aria-label="关闭" @click="showOnboarding?closeOnboarding():showTutorial=false"><X/></button></div><p>从聊天开始安排学习，上传课程资料到知识库，维护任务和提醒，并在设置里接入 AI 模型、邮箱和 Bark。</p><ol><li>在“AI 模型服务”中添加 API Key。</li><li>在“知识库”上传笔记，或直接在聊天中提问。</li><li>在“学习任务”和“学习提醒”页面管理日程。</li><li>配置 Bark 后，可在手机上接收推送提醒。</li><li>需要语音时，查看 SIP 设置并配置手机软电话。</li></ol><div class="actions"><button class="primary" @click="finishTutorial">开始使用</button><button v-if="showOnboarding" class="secondary" @click="closeOnboarding">以后再说</button></div></section></div>
  <div class="toast-stack" aria-live="polite"><div v-for="n in notices" :key="n.key" :class="['toast',n.kind]">{{n.message}}<button class="icon-button" aria-label="关闭通知" @click="notices=notices.filter(x=>x.key!==n.key)"><X :size="15"/></button></div></div>
</template>
