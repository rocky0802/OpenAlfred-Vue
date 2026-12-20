import assert from 'node:assert/strict'
import {afterEach, test} from 'node:test'

import {plainText, readSSE, request, setToken, token, upload} from './api.js'

const originalFetch = globalThis.fetch
const originalStorage = globalThis.sessionStorage

afterEach(() => {
  globalThis.fetch = originalFetch
  if (originalStorage === undefined) delete globalThis.sessionStorage
  else globalThis.sessionStorage = originalStorage
})

test('request sends the session token and JSON payload', async () => {
  const values = new Map()
  globalThis.sessionStorage = {
    getItem: key => values.get(key) || null,
    setItem: (key, value) => values.set(key, value),
    removeItem: key => values.delete(key),
  }
  setToken('session-token')

  globalThis.fetch = async (path, options) => {
    assert.equal(path, '/api/todos')
    assert.equal(options.headers.get('Authorization'), 'Bearer session-token')
    assert.equal(options.headers.get('Content-Type'), 'application/json')
    assert.deepEqual(JSON.parse(options.body), {title: '复习'})
    return Response.json({id: 'todo-1'})
  }

  assert.deepEqual(await request('/api/todos', {method: 'POST', body: {title: '复习'}}), {id: 'todo-1'})
  assert.equal(token(), 'session-token')
})

test('upload leaves multipart boundary generation to fetch', async () => {
  globalThis.sessionStorage = {getItem: () => 'session-token', setItem() {}, removeItem() {}}
  const file = new File(['学习笔记'], 'notes.txt', {type: 'text/plain'})

  globalThis.fetch = async (path, options) => {
    assert.equal(path, '/api/rag/upload')
    assert.equal(options.headers.get('Authorization'), 'Bearer session-token')
    assert.equal(options.headers.has('Content-Type'), false)
    assert.ok(options.body instanceof FormData)
    assert.equal(options.body.get('file').name, 'notes.txt')
    assert.equal(options.body.get('title'), '课堂笔记')
    return Response.json({task_id: 'task-1'})
  }

  assert.deepEqual(await upload('/api/rag/upload', file, {title: '课堂笔记'}), {task_id: 'task-1'})
})

test('readSSE parses incremental UTF-8 events with CRLF separators', async () => {
  const bytes = new TextEncoder().encode(
    'event: messages/partial\r\ndata: {"text":"课堂"}\r\n\r\nevent: updates\r\ndata: {"agent":{"messages":[]}}\r\n\r\n',
  )
  const split = bytes.indexOf(0xe5) + 1
  const stream = new ReadableStream({
    start(controller) {
      controller.enqueue(bytes.subarray(0, split))
      controller.enqueue(bytes.subarray(split, split + 3))
      controller.enqueue(bytes.subarray(split + 3))
      controller.close()
    },
  })

  const events = []
  for await (const event of readSSE(stream)) events.push(event)

  assert.deepEqual(events, [
    {event: 'messages/partial', data: {text: '课堂'}},
    {event: 'updates', data: {agent: {messages: []}}},
  ])
})

test('plainText keeps text and refusal blocks from message content', () => {
  assert.equal(plainText([{type: 'text', text: '你好'}, {type: 'refusal', refusal: '无法处理'}]), '你好无法处理')
})
