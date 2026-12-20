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
async function submitAuth(){
  authBusy.value=true; authError.value=''
  try {
    const method = loginMode.value?'login':'register'
    const payload = {username:form.value.username.trim(), password:form.value.password, ...(loginMode.value?{}:{display_name:form.value.display_name.trim()})}
    const result=await request(`/api/auth/${method}`,{method:'POST',body:payload,auth:false})
    setToken(result.token); user.value=result.user; form.value.password=''; page.value='chat'
    try { user.value=await request('/api/auth/me') } catch(e){ if(user.value) notify(e.message,'error') }
  } catch(e){ authError.value=e.message } finally {authBusy.value=false}
}
onMounted(async()=>{ window.addEventListener('alfred-unauthorized',expired); if(token()) { try {user.value=await request('/api/auth/me')}catch(e){authError.value=e.message} } boot.value=false })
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
      <div class="main-content" :class="{'chat-content':page==='chat'}"><Chat v-if="page==='chat'" ref="chat" :user="user" :initial-prompt="chatPrompt" @consume="chatPrompt=''" @notify="notify"/><Knowledge v-else-if="page==='knowledge'" @notify="notify" @ask="ask"/><Tasks v-else-if="page==='todos'||page==='reminders'" :key="page" :kind="page" @notify="notify" @ask="ask"/><Memory v-else-if="page==='memory'" @notify="notify"/><Toolbox v-else-if="page==='toolbox'" @notify="notify" @ask="ask"/><SettingsPage v-else-if="page==='settings'" :user="user" @notify="notify" @profile="user=$event"/><Integrations v-else :key="page" :kind="page" @notify="notify"/></div>
    </section>
  </div>
  <div class="toast-stack" aria-live="polite"><div v-for="n in notices" :key="n.key" :class="['toast',n.kind]">{{n.message}}<button class="icon-button" aria-label="关闭通知" @click="notices=notices.filter(x=>x.key!==n.key)"><X :size="15"/></button></div></div>
</template>
