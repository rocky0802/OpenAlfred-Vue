<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'
import { request } from './api.js'
const props=defineProps({text:{type:String,default:''}})
const root=ref(null), urls=new Set()
let generation=0
const md=new MarkdownIt({html:false, breaks:true, linkify:true})
// Resolve protected images with Bearer authentication. Other images are displayed as links/text.
md.renderer.rules.image=(tokens,index)=>{
  const t=tokens[index], src=t.attrGet('src')||'', alt=md.utils.escapeHtml(t.content||'图片')
  if(/^\/api\/(?:generated-images\/[^/?#]+|images\/[^/?#]+\/[^/?#]+)$/.test(src)) return `<img data-protected-src="${md.utils.escapeHtml(src)}" alt="${alt}">`
  return `<span class="image-placeholder">${alt}</span>`
}
const html=computed(()=>DOMPurify.sanitize(md.render(props.text||''),{ADD_ATTR:['data-protected-src'],FORBID_TAGS:['style','iframe','form','object']}))
function clear(){generation++;for(const url of urls)URL.revokeObjectURL(url);urls.clear()}
watch(html,async()=>{clear();const run=generation;await nextTick();for(const img of root.value?.querySelectorAll('img[data-protected-src]')||[]){try{const r=await request(img.dataset.protectedSrc,{raw:true});const blob=await r.blob();if(run!==generation)continue;const url=URL.createObjectURL(blob);urls.add(url);img.src=url}catch{img.alt+='（加载失败）'}}},{immediate:true,flush:'post'})
onBeforeUnmount(clear)
</script>
<template><div ref="root" class="markdown" v-html="html"/></template>
