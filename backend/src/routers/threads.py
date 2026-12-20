import logging
import base64
import binascii
import re
import httpx
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, field_validator
from fastapi.responses import StreamingResponse

from core.config import config
from logic.context_manager import ContextManager
ctx_manager = ContextManager()
from routers.auth import get_current_user, security

router = APIRouter(prefix="/api/threads", tags=["threads"])
logger = logging.getLogger("threads-router")

class ThreadRenameRequest(BaseModel):
    title: str


class ChatRequest(BaseModel):
    message: str
    model_selection: str
    images: list[str] = Field(default_factory=list, max_length=4)

    @field_validator("images")
    @classmethod
    def validate_images(cls, images: list[str]) -> list[str]:
        total_bytes = 0
        pattern = re.compile(r"^data:image/(?:jpeg|png|webp);base64,([A-Za-z0-9+/]*={0,2})$")
        for image in images:
            match = pattern.fullmatch(image)
            if not match:
                raise ValueError("图片仅支持 JPEG、PNG 或 WebP 格式")
            try:
                decoded = base64.b64decode(match.group(1), validate=True)
            except (ValueError, binascii.Error) as exc:
                raise ValueError("图片数据格式无效") from exc
            if not decoded or len(decoded) > 8 * 1024 * 1024:
                raise ValueError("单张图片不能为空或超过 8 MB")
            total_bytes += len(decoded)
        if total_bytes > 20 * 1024 * 1024:
            raise ValueError("图片总大小不能超过 20 MB")
        return images


@router.post('/{thread_id}/run')
async def run_thread(thread_id: str, req: ChatRequest, user: dict = Depends(get_current_user), credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Expose only the authenticated conversation run, with server-owned identity."""
    from routers.settings import get_models
    message = req.message.strip()
    if not message or len(message) > 100000:
        raise HTTPException(400, '消息不能为空或超过 100000 字符')
    if req.model_selection not in {model['id'] for model in await get_models()}:
        raise HTTPException(400, '所选模型尚未配置')
    client = httpx.AsyncClient(timeout=httpx.Timeout(300, connect=10))
    headers = _lg_headers(credentials.credentials)
    try:
        thread = await client.get(f'{config.LANGGRAPH_API_URL}/threads/{thread_id}', headers=headers)
        if thread.status_code != 200:
            raise HTTPException(thread.status_code, '无法访问该对话')
        if thread.json().get('metadata', {}).get('owner') != user['id']:
            raise HTTPException(404, '对话不存在')
        content = [{"type": "text", "text": message}]
        content.extend({"type": "image_url", "image_url": {"url": image}} for image in req.images)
        request = client.build_request('POST', f'{config.LANGGRAPH_API_URL}/threads/{thread_id}/runs/stream', headers=headers, json={
            'assistant_id': 'agent',
            'input': {'messages': [{'type': 'human', 'content': content if req.images else message}], 'model_selection': req.model_selection, 'user_id': user['id']},
            'config': {'configurable': {'thread_id': thread_id, 'owner': user['id'], 'user_id': user['id'], 'model_selection': req.model_selection}},
            'metadata': {'owner': user['id']},
            'stream_mode': ['messages', 'updates'],
            'multitask_strategy': 'reject',
        })
        response = await client.send(request, stream=True)
        if response.status_code != 200:
            detail = (await response.aread()).decode('utf-8', errors='replace')[:500]
            await response.aclose()
            raise HTTPException(response.status_code, detail)
    except httpx.HTTPError as exc:
        await client.aclose()
        raise HTTPException(502, 'LangGraph 服务暂不可用') from exc
    except BaseException:
        await client.aclose()
        raise

    async def stream():
        try:
            async for chunk in response.aiter_bytes():
                yield chunk
        finally:
            await response.aclose()
            await client.aclose()

    return StreamingResponse(stream(), media_type='text/event-stream', headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

def _lg_headers(token: str) -> dict:
    """Build headers for proxied requests to LangGraph Server."""
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

@router.get("")
async def list_threads(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    user: dict = Depends(get_current_user),
):
    """List all conversation threads owned by the current user."""
    headers = _lg_headers(credentials.credentials)
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{config.LANGGRAPH_API_URL}/threads/search",
            headers=headers,
            json={
                "metadata": {"owner": user["id"]},
                "limit": 100,
            },
            timeout=10.0,
        )
        if resp.status_code != 200:
            raise HTTPException(status_code=resp.status_code, detail="Failed to fetch threads")
        threads = resp.json()

    # Transform to a simplified format for the frontend
    result = []
    for t in threads:
        metadata = t.get("metadata", {})
        if metadata.get("type") == "call":
            continue  # Hide calls from regular chat list
        result.append({
            "thread_id": t["thread_id"],
            "title": metadata.get("title", "新对话"),
            "updated_at": t.get("updated_at", t.get("created_at", "")),
            "created_at": t.get("created_at", ""),
        })

    # Sort by updated_at descending
    result.sort(key=lambda x: x["updated_at"], reverse=True)
    return result

@router.post("")
async def create_thread(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    user: dict = Depends(get_current_user),
):
    """Create a new conversation thread."""
    headers = _lg_headers(credentials.credentials)
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{config.LANGGRAPH_API_URL}/threads",
            headers=headers,
            json={
                "metadata": {
                    "owner": user["id"],
                    "title": "新对话",
                },
            },
            timeout=10.0,
        )
        if resp.status_code not in (200, 201):
            raise HTTPException(status_code=resp.status_code, detail="Failed to create thread")
        thread = resp.json()

    return {
        "thread_id": thread["thread_id"],
        "title": "新对话",
        "created_at": thread.get("created_at", ""),
    }

@router.patch("/{thread_id}")
async def rename_thread(
    thread_id: str,
    req: ThreadRenameRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    user: dict = Depends(get_current_user),
):
    """Rename a conversation thread."""
    headers = _lg_headers(credentials.credentials)
    async with httpx.AsyncClient() as client:
        resp = await client.patch(
            f"{config.LANGGRAPH_API_URL}/threads/{thread_id}",
            headers=headers,
            json={
                "metadata": {
                    "owner": user["id"],
                    "title": req.title,
                },
            },
            timeout=10.0,
        )
        if resp.status_code == 404:
            raise HTTPException(status_code=404, detail="Thread not found")
        if resp.status_code not in (200, 204):
            raise HTTPException(status_code=resp.status_code, detail="Failed to rename thread")

    return {"status": "updated", "title": req.title}

@router.delete("/{thread_id}")
async def delete_thread(
    thread_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    user: dict = Depends(get_current_user),
):
    """Delete a conversation thread."""
    headers = _lg_headers(credentials.credentials)
    async with httpx.AsyncClient() as client:
        resp = await client.delete(
            f"{config.LANGGRAPH_API_URL}/threads/{thread_id}",
            headers=headers,
            timeout=10.0,
        )
        if resp.status_code == 404:
            raise HTTPException(status_code=404, detail="Thread not found")
        if resp.status_code not in (200, 204):
            raise HTTPException(status_code=resp.status_code, detail="Failed to delete thread")

    return {"status": "deleted"}

@router.get("/{thread_id}/messages")
async def get_thread_messages(
    thread_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    user: dict = Depends(get_current_user),
):
    """Get the message history for a specific thread."""
    headers = _lg_headers(credentials.credentials)
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{config.LANGGRAPH_API_URL}/threads/{thread_id}/state",
            headers=headers,
            timeout=10.0,
        )
        if resp.status_code == 404:
            raise HTTPException(status_code=404, detail="Thread not found")
        if resp.status_code != 200:
            raise HTTPException(status_code=resp.status_code, detail="Failed to get messages")

        state = resp.json()

    values = state.get("values", {})
    messages = values.get("messages", [])

    result = []
    current_ai_msg = None

    def _plain_text(content) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for block in content:
                if isinstance(block, str):
                    parts.append(block)
                elif isinstance(block, dict):
                    parts.append(str(block.get("text") or block.get("refusal") or ""))
            return "".join(parts)
        return str(content or "")

    def _flush_ai():
        nonlocal current_ai_msg
        if not current_ai_msg:
            return
        texts = [
            s["content"] for s in current_ai_msg.get("steps", [])
            if s.get("type") == "text" and s.get("content")
        ]
        current_ai_msg["content"] = texts[-1] if texts else current_ai_msg.get("content", "")
        result.append(current_ai_msg)
        current_ai_msg = None

    for msg in messages:
        msg_type = msg.get("type", "")

        if msg_type == "human":
            _flush_ai()
            content = msg.get("content", "")
            images = []
            if isinstance(content, list):
                images = [
                    block.get("image_url", {}).get("url", "")
                    for block in content
                    if isinstance(block, dict) and block.get("type") == "image_url"
                ]
            result.append({
                "id": msg.get("id", ""),
                "role": "user",
                "content": _plain_text(content),
                "images": images,
            })

        elif msg_type == "ai":
            if not current_ai_msg:
                current_ai_msg = {
                    "id": msg.get("id", ""),
                    "role": "assistant",
                    "content": "",
                    "steps": [],
                    "tools": [],
                }

            text = _plain_text(msg.get("content", ""))
            if text.strip():
                current_ai_msg["steps"].append({
                    "type": "text",
                    "id": msg.get("id") or f"text-{len(current_ai_msg['steps'])}",
                    "content": text,
                })

            tool_calls = msg.get("tool_calls", []) or []
            tools_step = []
            for tc in tool_calls:
                name = tc.get("name", "")
                if not name:
                    continue
                entry = {
                    "id": tc.get("id") or "",
                    "name": name,
                    "status": "done",
                }
                tools_step.append(entry)
                current_ai_msg["tools"].append(entry)
            if tools_step:
                current_ai_msg["steps"].append({
                    "type": "tools",
                    "id": f"tools-{msg.get('id') or len(current_ai_msg['steps'])}",
                    "tools": tools_step,
                })

        elif msg_type == "tool" and current_ai_msg and msg.get("status") != "error":
            from services.generated_images import image_markdown
            image = image_markdown(msg.get("artifact"))
            if image:
                current_ai_msg["steps"].append({
                    "type": "text", "id": f"image-{msg.get('tool_call_id')}",
                    "content": image,
                })

    _flush_ai()

    return result

@router.post("/{thread_id}/title")
async def generate_thread_title(
    thread_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    user: dict = Depends(get_current_user),
):
    """Auto-generate a title for the thread based on the first user message."""
    headers = _lg_headers(credentials.credentials)

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{config.LANGGRAPH_API_URL}/threads/{thread_id}/state",
            headers=headers,
            timeout=10.0,
        )
        if resp.status_code != 200:
            raise HTTPException(status_code=resp.status_code, detail="Failed to get thread state")

        state = resp.json()

    values = state.get("values", {})
    messages = values.get("messages", [])

    first_user_msg = None
    for msg in messages:
        if msg.get("type") == "human":
            first_user_msg = msg.get("content", "")
            break

    if not first_user_msg:
        return {"title": "新对话"}

    try:
        from services.llm import get_model
        from langchain_core.messages import HumanMessage

        title_prompt = ctx_manager.build_title_prompt(first_user_msg)
        llm = get_model("mimo-v2.6")
        result = await llm.ainvoke([HumanMessage(content=title_prompt)])
        title = result.content.strip().strip('"\'')[:20]

        async with httpx.AsyncClient() as client:
            await client.patch(
                f"{config.LANGGRAPH_API_URL}/threads/{thread_id}",
                headers=headers,
                json={"metadata": {"owner": user["id"], "title": title}},
                timeout=10.0,
            )

        return {"title": title}
    except Exception as e:
        logger.error(f"Title generation failed: {e}")
        return {"title": "新对话"}
