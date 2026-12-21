<script setup>
import { ref, onMounted } from 'vue'
import { Mail, Phone, RefreshCw, Plus, Trash2, Send } from '@lucide/vue'
import { request, id, displayDate, plainText } from './api.js'
import Markdown from './Markdown.vue'

const props = defineProps({ kind: String })
const emit = defineEmits(['notify'])

const accounts = ref([])
const items = ref([])
const detail = ref(null)
const folder = ref('inbox')
const showAccount = ref(false)
const showSend = ref(false)
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const form = ref({
  email_address: '',
  provider: 'custom',
  imap_server: '',
  imap_port: 993,
  smtp_server: '',
  smtp_port: 465,
  password: '',
})
const message = ref({ account_id: '', to_address: '', subject: '', body: '' })

async function load() {
  loading.value = true
  error.value = ''
  try {
    if (props.kind === 'email') {
      accounts.value = await request('/api/email/config')
      items.value = await request(`/api/emails/recent?folder=${folder.value}`)
      if (!message.value.account_id) {
        message.value.account_id = accounts.value[0]?.account_id || ''
      }
    } else {
      items.value = await request('/api/calls/threads')
    }
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

async function selectFolder(nextFolder) {
  if (folder.value === nextFolder) return
  folder.value = nextFolder
  detail.value = null
  await load()
}

async function saveAccount() {
  busy.value = true
  try {
    await request('/api/email/config', { method: 'POST', body: form.value })
    form.value.password = ''
    showAccount.value = false
    await load()
    emit('notify', '邮箱已绑定')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

async function remove(account) {
  if (!confirm(`解除 ${account.email_address} 的绑定？`)) return
  try {
    await request(`/api/email/config/${id(account.account_id)}`, { method: 'DELETE' })
    await load()
  } catch (e) {
    error.value = e.message
  }
}

async function open(item) {
  try {
    detail.value = props.kind === 'email'
      ? await request(`/api/emails/${id(item.id)}?account_id=${id(item.account_id)}`)
      : {
          title: item.title,
          messages: await request(`/api/threads/${id(item.thread_id)}/messages`),
        }
  } catch (e) {
    error.value = e.message
  }
}

async function send() {
  if (!confirm(`确认发送邮件给 ${message.value.to_address}？`)) return
  busy.value = true
  try {
    await request('/api/emails/send', { method: 'POST', body: message.value })
    message.value = { account_id: message.value.account_id, to_address: '', subject: '', body: '' }
    showSend.value = false
    folder.value = 'sent'
    detail.value = null
    await load()
    emit('notify', '邮件已发送并保存到发件箱')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <span class="eyebrow">服务集成</span>
        <h1>{{ kind === 'email' ? '邮箱' : '通话记录' }}</h1>
        <p>{{ kind === 'email' ? '在学习过程中回顾和整理课程相关邮件。' : '查看通过配置的语音服务产生的对话历史。' }}</p>
      </div>
      <div class="actions">
        <button class="secondary" @click="load"><RefreshCw :size="17" /> 刷新</button>
        <button v-if="kind === 'email'" class="primary" @click="showAccount = !showAccount">
          <Plus :size="18" /> 绑定邮箱
        </button>
      </div>
    </div>

    <p v-if="error" class="error-box">{{ error }}</p>

    <template v-if="kind === 'email'">
      <div v-if="showAccount" class="panel form-grid">
        <h3>绑定邮箱账户</h3>
        <form @submit.prevent="saveAccount">
          <label>邮箱地址<input v-model="form.email_address" type="email" required /></label>
          <label>服务商<input v-model="form.provider" required /></label>
          <div class="two-col">
            <label>IMAP 服务器<input v-model="form.imap_server" required /></label>
            <label>IMAP 端口<input v-model.number="form.imap_port" type="number" required /></label>
            <label>SMTP 服务器<input v-model="form.smtp_server" required /></label>
            <label>SMTP 端口<input v-model.number="form.smtp_port" type="number" required /></label>
          </div>
          <label>邮箱授权码<input v-model="form.password" type="password" required autocomplete="off" /></label>
          <button class="primary" :disabled="busy">验证并绑定</button>
        </form>
      </div>

      <section class="panel">
        <div class="section-heading">
          <h3>已绑定邮箱</h3>
          <button class="secondary" :disabled="!accounts.length" @click="showSend = !showSend">
            <Send :size="16" /> 写邮件
          </button>
        </div>
        <div v-if="!accounts.length" class="empty-state">暂无邮箱账户</div>
        <div v-for="account in accounts" :key="account.account_id" class="list-row">
          <Mail :size="20" />
          <div class="grow">
            <strong>{{ account.email_address }}</strong>
            <small>{{ account.provider }}</small>
          </div>
          <button class="icon-button danger" title="解绑" @click="remove(account)">
            <Trash2 :size="18" />
          </button>
        </div>
      </section>

      <div v-if="showSend" class="panel form-grid">
        <h3>发送邮件</h3>
        <form @submit.prevent="send">
          <label>发件账户
            <select v-model="message.account_id" required>
              <option v-for="account in accounts" :key="account.account_id" :value="account.account_id">
                {{ account.email_address }}
              </option>
            </select>
          </label>
          <label>收件人<input v-model="message.to_address" type="email" required /></label>
          <label>主题<input v-model="message.subject" required /></label>
          <label>正文<textarea v-model="message.body" rows="6" required /></label>
          <button class="primary" :disabled="busy">确认发送</button>
        </form>
      </div>
    </template>

    <section v-if="detail" class="panel form-grid">
      <div class="section-heading">
        <h3>{{ detail.subject || detail.title }}</h3>
        <button class="secondary" @click="detail = null">关闭</button>
      </div>
      <template v-if="kind === 'email'">
        <small>{{ folder === 'inbox' ? `发件人：${detail.from}` : `收件人：${detail.to}` }} · {{ displayDate(detail.date) }}</small>
        <div class="user-text">{{ detail.body }}</div>
      </template>
      <template v-else>
        <article v-for="item in detail.messages" :key="item.id">
          <strong>{{ item.role === 'user' ? '你' : 'Alfred' }}</strong>
          <Markdown :text="plainText(item.content)" />
        </article>
      </template>
    </section>

    <section class="panel">
      <div v-if="kind === 'email'" class="section-heading">
        <div class="tabs">
          <button :class="{ active: folder === 'inbox' }" @click="selectFolder('inbox')">收件箱</button>
          <button :class="{ active: folder === 'sent' }" @click="selectFolder('sent')">发件箱</button>
        </div>
      </div>
      <h3 v-else>通话历史</h3>
      <div v-if="loading" class="empty-state">正在加载…</div>
      <div v-else-if="!items.length" class="empty-state">
        <component :is="kind === 'email' ? Mail : Phone" :size="35" />
        <strong>{{ kind === 'email' ? (folder === 'inbox' ? '收件箱暂无邮件' : '发件箱暂无记录') : '暂无通话记录' }}</strong>
      </div>
      <button
        v-for="item in items"
        :key="item.id || item.email_id || item.thread_id"
        class="list-row clickable"
        @click="open(item)"
      >
        <component :is="kind === 'email' ? Mail : Phone" :size="20" />
        <div class="grow">
          <strong>{{ item.subject || item.title }}</strong>
          <small v-if="kind === 'email'">
            {{ folder === 'inbox' ? `发件人：${item.from}` : `收件人：${item.to}` }} · {{ displayDate(item.date) }}
          </small>
          <small v-else>{{ displayDate(item.updated_at) }}</small>
        </div>
      </button>
    </section>
  </div>
</template>
