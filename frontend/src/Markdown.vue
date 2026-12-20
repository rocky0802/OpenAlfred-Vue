<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'
import { request } from './api.js'
const props=defineProps({text:{type:String,default:''}})
const root=ref(null), urls=new Set()
let generation=0
const md=new MarkdownIt({html:false, breaks:true, linkify:true})
const defaultFence=md.renderer.rules.fence
// Resolve protected images with Bearer authentication. Other images are displayed as links/text.
md.renderer.rules.image=(tokens,index)=>{
  const t=tokens[index], src=t.attrGet('src')||'', alt=md.utils.escapeHtml(t.content||'图片')
  if(/^\/api\/(?:generated-images\/[^/?#]+|images\/[^/?#]+\/[^/?#]+)$/.test(src)) return `<img data-protected-src="${md.utils.escapeHtml(src)}" alt="${alt}">`
  return `<span class="image-placeholder">${alt}</span>`
}
md.renderer.rules.fence=(tokens,index,options,env,self)=>{
  const token=tokens[index]
  if(token.info.trim()!=='email_draft')return defaultFence(tokens,index,options,env,self)
  try{
    const draft=JSON.parse(token.content)
    if(!draft.account_id||!draft.to||!draft.subject||!draft.body)throw new Error('Invalid email draft')
    const safe=value=>md.utils.escapeHtml(String(value))
    return `<section class="email-draft"><strong>待确认邮件草稿</strong><p>收件人：${safe(draft.to)}</p><p>主题：${safe(draft.subject)}</p><pre>${safe(draft.body)}</pre><button type="button" class="primary" data-email-draft="${safe(JSON.stringify(draft))}">确认后发送</button><small aria-live="polite"></small></section>`
  }catch{return defaultFence(tokens,index,options,env,self)}
}
const html=computed(()=>DOMPurify.sanitize(md.render(props.text||''),{ADD_ATTR:['data-protected-src','data-email-draft'],FORBID_TAGS:['style','iframe','form','object']}))
function clear(){generation++;for(const url of urls)URL.revokeObjectURL(url);urls.clear()}
watch(html,async()=>{clear();const run=generation;await nextTick();for(const img of root.value?.querySelectorAll('img[data-protected-src]')||[]){try{const r=await request(img.dataset.protectedSrc,{raw:true});const blob=await r.blob();if(run!==generation)continue;const url=URL.createObjectURL(blob);urls.add(url);img.src=url}catch{img.alt+='（加载失败）'}}for(const button of root.value?.querySelectorAll('button[data-email-draft]')||[]){button.addEventListener('click',async()=>{let draft;try{draft=JSON.parse(button.dataset.emailDraft)}catch{return}if(!window.confirm(`确认发送邮件给 ${draft.to}？`))return;button.disabled=true;try{await request('/api/emails/send',{method:'POST',body:{account_id:draft.account_id,to_address:draft.to,subject:draft.subject,body:draft.body}});button.textContent='邮件已发送';button.nextElementSibling.textContent='发送成功'}catch(error){button.disabled=false;button.nextElementSibling.textContent=error.message}})}},{immediate:true,flush:'post'})
onBeforeUnmount(clear)
</script>
<template><div ref="root" class="markdown" v-html="html"/></template>
