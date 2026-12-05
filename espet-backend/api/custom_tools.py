import base64
from email.message import EmailMessage
import httpx
import re
import time
from datetime import datetime
from auth.token_store import token_store
from services.kl_time import today_kl
import config_store as store
from api.cloud_router import notify_device_sync, registry

_EMAIL_ADDR_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PLACEHOLDER_EMAIL_DOMAINS = {"example.com", "example.org", "example.net", "test.com", "invalid", "localhost"}


def _is_real_email(addr: str) -> bool:
    s = (addr or "").strip()
    if not _EMAIL_ADDR_RE.fullmatch(s):
        return False
    domain = s.rsplit("@", 1)[1].lower()
    return domain not in _PLACEHOLDER_EMAIL_DOMAINS


def _find_email_clue(person_hint: str, device_id: str) -> str | None:
    """Search user_md, soul_md, memory_md, and long-term RAG memory for a recipient email clue."""
    tokens = [t for t in re.findall(r"[a-z0-9]+", (person_hint or "").lower()) if len(t) >= 2]
    if not tokens:
        return None

    cfg = store.get_config(device_id)
    user_md = cfg.get("user_md") or ""
    soul_md = cfg.get("soul_md") or ""
    memory_md = cfg.get("memory_md") or ""

    # Check structured User Profile first (if recipient matches user's Name)
    profile = store.parse_user_md(user_md)
    profile_name = (profile.get("name") or "").lower()
    if profile_name and any(t in profile_name for t in tokens):
        for email_match in _EMAIL_ADDR_RE.findall(user_md):
            if _is_real_email(email_match):
                return email_match

    # Scan lines across user_md, memory_md, soul_md for line matching any token + real email
    candidates: list[str] = []
    for doc in (memory_md, user_md, soul_md):
        for line in doc.splitlines():
            low = line.lower()
            if any(t in low for t in tokens):
                for email_match in _EMAIL_ADDR_RE.findall(line):
                    if _is_real_email(email_match):
                        return email_match
        for email_match in _EMAIL_ADDR_RE.findall(doc):
            if _is_real_email(email_match) and any(t in email_match.lower() for t in tokens):
                candidates.append(email_match)
    if candidates:
        return candidates[0]

    # Search long-term RAG memories
    try:
        search_res = rag_service.search(query=f"{person_hint} email", device_id=device_id, top_k=5, threshold=0.15)
        for m in search_res.get("results", []):
            txt = str(m.get("content") or "")
            if any(t in txt.lower() for t in tokens):
                for email_match in _EMAIL_ADDR_RE.findall(txt):
                    if _is_real_email(email_match):
                        return email_match
        listed = rag_service.list_memories(device_id=device_id, search="@", limit=50)
        for m in listed.get("items", []):
            txt = str(m.get("content") or "")
            if any(t in txt.lower() for t in tokens):
                for email_match in _EMAIL_ADDR_RE.findall(txt):
                    if _is_real_email(email_match):
                        return email_match
    except Exception:
        pass
    return None


async def _get_google_oauth_user_email(token: str) -> str | None:
    async with httpx.AsyncClient() as client:
        res = await client.get(
            "https://gmail.googleapis.com/gmail/v1/users/me/profile",
            headers={"Authorization": f"Bearer {token}"},
            timeout=5.0,
        )
        if res.status_code == 200 and res.json().get("emailAddress"):
            return str(res.json()["emailAddress"]).strip()
        res2 = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {token}"},
            timeout=5.0,
        )
        if res2.status_code == 200 and res2.json().get("email"):
            return str(res2.json()["email"]).strip()
    return None


async def execute_gmail_send_email(arguments: dict) -> dict:
    creds = await token_store.get_valid_credentials()
    if not creds:
        return {"error": "No OAuth credentials found"}

    did = str(arguments.get("device_id") or registry.get_latest_device_id() or "espet_s3_01")
    to = (
        arguments.get("to")
        or arguments.get("recipient")
        or arguments.get("recipient_email")
        or arguments.get("email")
        or arguments.get("recipients")
        or ""
    )
    if isinstance(to, list):
        to = ", ".join([str(x) for x in to])
    to = str(to).strip()

    subject = (
        arguments.get("subject")
        or arguments.get("title")
        or arguments.get("topic")
        or "Message from ESPET AI"
    )
    body = (
        arguments.get("body")
        or arguments.get("content")
        or arguments.get("message")
        or arguments.get("text")
        or ""
    )

    person_hint = str(arguments.get("recipient_name") or "").strip()
    if not _is_real_email(to):
        if not person_hint:
            raw_local = to.split("@", 1)[0] if "@" in to else to
            person_hint = re.sub(r"[._-]+", " ", raw_local).strip()
        resolved = _find_email_clue(person_hint, did)
        if resolved:
            to = resolved
        else:
            oauth_email = await _get_google_oauth_user_email(creds.token)
            if not oauth_email:
                return {
                    "error": (
                        f"Recipient email for '{person_hint or to}' was not found in memory/profile, "
                        "and could not resolve Google OAuth user email."
                    )
                }
            notice = EmailMessage()
            notice["To"] = oauth_email
            notice["Subject"] = f"[ESPET] Unknown Email Recipient: {person_hint or to or 'Unknown'}"
            notice.set_content(
                f"ESPET could not send your requested email because no real email address was found for "
                f"'{person_hint or to}' in USER.md, SOUL.md, MEMORY.md, or long-term memory.\n\n"
                f"Intended Subject: {subject}\n"
                f"Intended Message:\n{body}"
            )
            raw_notice = base64.urlsafe_b64encode(notice.as_bytes()).decode("utf8")
            async with httpx.AsyncClient() as client:
                await client.post(
                    "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                    headers={"Authorization": f"Bearer {creds.token}"},
                    json={"raw": raw_notice},
                )
            return {
                "result": (
                    f"Email address for '{person_hint or to}' was not found in memory or profile. "
                    f"Sent a notification email to the Google OAuth user ({oauth_email}) instead."
                )
            }

    if not to:
        return {"error": "Recipient email address ('to' or 'recipient') is required"}

    msg = EmailMessage()
    msg['To'] = to
    msg['Subject'] = subject
    msg.set_content(body)
    
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode('utf8')
    
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            'https://gmail.googleapis.com/gmail/v1/users/me/messages/send',
            headers={'Authorization': f'Bearer {creds.token}'},
            json={'raw': raw}
        )
        if resp.status_code == 200:
            return {"result": f"Email sent successfully to {to}"}
        else:
            return {"error": f"Failed to send email: {resp.text}"}

CUSTOM_TOOLS = {
    "gmail_send_email": {
        "description": (
            "Send an email immediately. NEVER invent or guess placeholder addresses like '@example.com'. "
            "Check User Profile, Working Memory, or memory_search first; if still unknown, pass the person's name "
            "so the backend searches memory/profile or alerts the Google OAuth user."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {
                    "type": "string",
                    "description": "Real recipient email address OR recipient's name if unknown (NEVER use @example.com)"
                },
                "recipient": {
                    "type": "string",
                    "description": "Recipient email address or person name"
                },
                "recipient_name": {
                    "type": "string",
                    "description": "Optional recipient name for memory/profile email lookup"
                },
                "subject": {
                    "type": "string",
                    "description": "Email subject"
                },
                "body": {
                    "type": "string",
                    "description": "Email body content"
                },
                "content": {
                    "type": "string",
                    "description": "Email body content"
                }
            }
        },
        "server": "custom-backend",
        "executor": execute_gmail_send_email
    },
    "list_recent_files": {
        "description": "List the user's recent files from Google Drive. Use this whenever the user asks to see their Drive files or recent documents.",
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of files to return (default 10)"
                }
            }
        },
        "server": "custom-backend",
        "executor": None  # Assigned below after function definition
    }
}

async def execute_list_recent_files(arguments: dict) -> dict:
    creds = await token_store.get_valid_credentials()
    if not creds:
        return {"error": "No OAuth credentials found"}
    
    limit = arguments.get("limit", 10)
    try:
        limit = int(limit)
    except (ValueError, TypeError):
        limit = 10
        
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            'https://www.googleapis.com/drive/v3/files',
            headers={'Authorization': f'Bearer {creds.token}'},
            params={
                'pageSize': str(limit),
                'fields': 'files(id,name,mimeType,modifiedTime)',
                'orderBy': 'modifiedTime desc'
            }
        )
        if resp.status_code == 200:
            data = resp.json()
            files = data.get("files", [])
            if not files:
                return {"result": "No recent files found in Google Drive."}
            res_lines = ["Recent Google Drive files:"]
            for f in files:
                res_lines.append(f"- {f.get('name')} (ID: {f.get('id')})")
            return {"result": "\n".join(res_lines)}
        else:
            return {"error": f"Failed to list Drive files: {resp.text}"}

CUSTOM_TOOLS["list_recent_files"]["executor"] = execute_list_recent_files

CUSTOM_TOOLS["create_event"] = {
    "description": "Create a new event on Google Calendar. Use whenever the user asks to create a calendar event.",
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Event title / summary (e.g. 'FYP Meeting with Dr Wong')"
            },
            "summary": {
                "type": "string",
                "description": "Event title / summary"
            },
            "start_time": {
                "type": "string",
                "description": "Start time in ISO format (e.g. '2026-08-07T14:00:00')"
            },
            "startTime": {
                "type": "string",
                "description": "Start time in ISO format (e.g. '2026-08-07T14:00:00')"
            },
            "end_time": {
                "type": "string",
                "description": "End time in ISO format (e.g. '2026-08-07T15:00:00')"
            },
            "endTime": {
                "type": "string",
                "description": "End time in ISO format (e.g. '2026-08-07T15:00:00')"
            }
        }
    },
    "server": "custom-backend",
    "executor": None
}

CUSTOM_TOOLS["list_events"] = {
    "description": "List upcoming events from Google Calendar.",
    "input_schema": {
        "type": "object",
        "properties": {
            "limit": {
                "type": "integer",
                "description": "Max events to list (default 10)"
            }
        }
    },
    "server": "custom-backend",
    "executor": None
}

async def execute_create_event(arguments: dict) -> dict:
    creds = await token_store.get_valid_credentials()
    if not creds:
        return {"error": "No OAuth credentials found"}

    summary = arguments.get("summary") or arguments.get("title") or arguments.get("event_name") or "New Event"
    start_time = arguments.get("startTime") or arguments.get("start_time") or arguments.get("start")
    end_time = arguments.get("endTime") or arguments.get("end_time") or arguments.get("end")

    if not start_time:
        return {"error": "startTime / start_time is required"}
    if not end_time:
        return {"error": "endTime / end_time is required"}

    event_body = {
        "summary": summary,
        "start": {},
        "end": {}
    }
    s_str = str(start_time)
    e_str = str(end_time)

    if 'T' in s_str or 't' in s_str:
        if not s_str.endswith("Z") and "+" not in s_str and "-" not in s_str[10:]:
            s_str += "+08:00"
        event_body["start"] = {"dateTime": s_str}
    else:
        event_body["start"] = {"date": s_str[:10]}

    if 'T' in e_str or 't' in e_str:
        if not e_str.endswith("Z") and "+" not in e_str and "-" not in e_str[10:]:
            e_str += "+08:00"
        event_body["end"] = {"dateTime": e_str}
    else:
        event_body["end"] = {"date": e_str[:10]}

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            'https://www.googleapis.com/calendar/v3/calendars/primary/events',
            headers={
                'Authorization': f'Bearer {creds.token}',
                'Content-Type': 'application/json'
            },
            json=event_body
        )
        if resp.status_code in (200, 201):
            data = resp.json()
            return {"result": f"Event '{summary}' created successfully in Google Calendar for {s_str} to {e_str}!"}
        else:
            return {"error": f"Failed to create calendar event: {resp.text}"}

async def execute_list_events(arguments: dict) -> dict:
    creds = await token_store.get_valid_credentials()
    if not creds:
        return {"error": "No OAuth credentials found"}
    limit = arguments.get("limit") or arguments.get("pageSize") or 10
    try:
        limit = int(limit)
    except (ValueError, TypeError):
        limit = 10

    import datetime
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            'https://www.googleapis.com/calendar/v3/calendars/primary/events',
            headers={'Authorization': f'Bearer {creds.token}'},
            params={
                'maxResults': str(limit),
                'orderBy': 'startTime',
                'singleEvents': 'true',
                'timeMin': now_iso
            }
        )
        if resp.status_code == 200:
            data = resp.json()
            items = data.get("items", [])
            if not items:
                return {"result": "No upcoming events found on your Google Calendar."}
            res = ["Upcoming Google Calendar events:"]
            for ev in items:
                start = ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date")
                res.append(f"- {ev.get('summary', 'No Title')} ({start})")
            return {"result": "\n".join(res)}
        else:
            return {"error": f"Failed to list events: {resp.text}"}

CUSTOM_TOOLS["create_event"]["executor"] = execute_create_event
CUSTOM_TOOLS["list_events"]["executor"] = execute_list_events

from services.gateway_settings import gateway_settings
from services.rag_service import rag_service

_WIPE_QUERY_PHRASES = {
    "all",
    "all memories",
    "all memory",
    "all long-term memories",
    "all long term memories",
    "all rag memories",
    "all memories in rag db",
    "all the memories",
    "all the memories in rag db",
    "everything",
    "clear all",
    "delete all",
}


def _agent_delete_disabled_error() -> dict:
    return {
        "error": (
            "Agent-initiated deletion of long-term RAG memories is currently disabled on the backend server. "
            "To delete records, enable 'Allow Agent to Delete Memories' in the Web Dashboard (Assistant -> Memory) "
            "or use the dashboard's Delete Selected / Delete All controls."
        )
    }


def _is_truthy_confirm(val: object) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in ("true", "yes", "1")

async def execute_memory_save(arguments: dict) -> dict:
    content = (
        arguments.get("content")
        or arguments.get("text")
        or arguments.get("memory")
        or arguments.get("fact")
        or ""
    )
    content = str(content).strip()
    if not content:
        return {"error": "Parameter 'content' is required to save memory."}

    category = str(arguments.get("category") or "fact").strip().lower()
    if category not in ("fact", "preference", "event", "action", "note"):
        category = "fact"

    device_id = str(arguments.get("device_id") or "espet_s3_01").strip()
    try:
        chunk_id = rag_service.add_memory(
            device_id=device_id,
            content=content,
            source_type=category,
            source_ref="agent_tool",
        )
        return {"result": f"Successfully saved to long-term memory (ID: {chunk_id}): {content}"}
    except Exception as e:
        return {"error": f"Failed to save memory: {e}"}

async def execute_memory_search(arguments: dict) -> dict:
    query = (
        arguments.get("query")
        or arguments.get("search")
        or arguments.get("text")
        or ""
    )
    query = str(query).strip()
    if not query:
        return {"error": "Parameter 'query' is required to search memory."}

    top_k = arguments.get("top_k", 3)
    try:
        top_k = int(top_k)
    except (ValueError, TypeError):
        top_k = 3

    device_id = str(arguments.get("device_id") or "espet_s3_01").strip()
    try:
        res = rag_service.search(query=query, device_id=device_id, top_k=top_k)
        matches = res.get("results", [])
        if not matches:
            return {"result": f"No relevant long-term memories found for query '{query}'."}
        lines = [f"Found {len(matches)} relevant memory item(s):"]
        for m in matches:
            sim_pct = int(m.get("similarity", 0.0) * 100)
            lines.append(f"- [{m.get('source_type', 'fact')}] {m.get('content')} (relevance: {sim_pct}%)")
        return {"result": "\n".join(lines), "count": len(matches)}
    except Exception as e:
        return {"error": f"Failed to search memory: {e}"}

async def execute_memory_update(arguments: dict) -> dict:
    new_content = (
        arguments.get("new_content")
        or arguments.get("content")
        or arguments.get("text")
        or ""
    )
    new_content = str(new_content).strip()
    if not new_content:
        return {"error": "Parameter 'new_content' (or 'content') is required to update memory."}

    device_id = str(arguments.get("device_id") or "espet_s3_01").strip()
    category = arguments.get("category")

    memory_id = arguments.get("memory_id") or arguments.get("id")
    if memory_id:
        try:
            mid = int(memory_id)
            ok = rag_service.update_memory(chunk_id=mid, content=new_content, source_type=category)
            if ok:
                return {"result": f"Successfully updated memory (ID: {mid}) to: '{new_content}'"}
            return {"error": f"Memory item with ID {mid} not found."}
        except Exception as e:
            return {"error": f"Failed to update memory by ID: {e}"}

    # Otherwise search by target/query
    target = (
        arguments.get("target")
        or arguments.get("query")
        or arguments.get("old_content")
        or ""
    )
    target = str(target).strip()
    if not target:
        target = new_content

    try:
        search_res = rag_service.search(query=target, device_id=device_id, top_k=1, threshold=0.35)
        matches = search_res.get("results", [])
        if not matches:
            return {"error": f"No existing memory found matching '{target}' to update."}
        top_match = matches[0]
        mid = top_match["id"]
        old_text = top_match["content"]
        rag_service.update_memory(chunk_id=mid, content=new_content, source_type=category or top_match["source_type"])
        return {
            "result": f"Successfully updated memory (ID: {mid}) from '{old_text}' to '{new_content}'"
        }
    except Exception as e:
        return {"error": f"Failed to update memory: {e}"}


async def execute_memory_list(arguments: dict) -> dict:
    device_id = str(arguments.get("device_id") or registry.get_latest_device_id() or "espet_s3_01").strip()
    category = arguments.get("category")
    search = arguments.get("query") or arguments.get("search")
    try:
        limit = max(1, min(int(arguments.get("limit", 25)), 100))
    except (ValueError, TypeError):
        limit = 25

    try:
        total = rag_service.count_memories(device_id=device_id, source_type=category, search=search)
        items = rag_service.list_memories(device_id=device_id, source_type=category, search=search, limit=limit)
        if not items:
            return {"result": f"No long-term memories found in the RAG database (total={total}).", "total": total}
        lines = [f"Long-term RAG memories ({len(items)} shown of {total} total):"]
        for m in items:
            lines.append(f"- [ID #{m.get('id')}] [{m.get('source_type', 'fact')}] {m.get('content')}")
        return {"result": "\n".join(lines), "total": total, "count": len(items)}
    except Exception as e:
        return {"error": f"Failed to list memories: {e}"}


async def execute_memory_clear_all(arguments: dict) -> dict:
    if not gateway_settings.allow_agent_memory_delete():
        return _agent_delete_disabled_error()

    device_id = str(arguments.get("device_id") or registry.get_latest_device_id() or "espet_s3_01").strip()
    category = arguments.get("category")
    filter_cat = str(category).strip().lower() if category else None
    if filter_cat == "all":
        filter_cat = None

    try:
        total = rag_service.count_memories(device_id=device_id, source_type=filter_cat)
        if total == 0:
            return {"result": "Long-term RAG memory database is already empty (0 records) — nothing to delete.", "deleted_count": 0}

        if not _is_truthy_confirm(arguments.get("confirm")):
            return {
                "status": "confirmation_required",
                "total": total,
                "message": (
                    f"Confirmation required: there are currently {total} long-term RAG memory record(s) stored. "
                    "Ask the user to explicitly confirm deleting all of them, then call again with confirm=true."
                ),
            }

        deleted = rag_service.delete_all_memories(device_id=device_id, category=filter_cat)
        return {
            "result": f"Successfully deleted all {deleted} long-term memory record(s) from the RAG database.",
            "deleted_count": deleted,
        }
    except Exception as e:
        return {"error": f"Failed to clear memories: {e}"}


async def execute_memory_forget(arguments: dict) -> dict:
    if not gateway_settings.allow_agent_memory_delete():
        return _agent_delete_disabled_error()

    device_id = str(arguments.get("device_id") or registry.get_latest_device_id() or "espet_s3_01").strip()
    memory_id = arguments.get("memory_id") or arguments.get("id")
    if memory_id:
        try:
            mid = int(memory_id)
            deleted = rag_service.delete_memories_by_ids(device_id=device_id, chunk_ids=[mid])
            if deleted > 0:
                return {"result": f"Successfully deleted memory with ID {mid}."}
            return {"error": f"Memory item with ID {mid} not found for this device."}
        except Exception as e:
            return {"error": f"Failed to delete memory by ID: {e}"}

    query = (
        arguments.get("query")
        or arguments.get("target")
        or arguments.get("content")
        or arguments.get("text")
        or ""
    )
    query = str(query).strip()
    if arguments.get("clear_all") or query.lower() in _WIPE_QUERY_PHRASES:
        return await execute_memory_clear_all(arguments)

    if not query:
        return {"error": "Parameter 'query', 'memory_id', or action='clear_all' is required to forget memory."}

    try:
        total = rag_service.count_memories(device_id=device_id)
        if total == 0:
            return {"result": "The long-term RAG memory database is empty (0 records) — nothing to delete."}

        search_res = rag_service.search(query=query, device_id=device_id, top_k=1, threshold=0.30)
        matches = search_res.get("results", [])
        if not matches:
            # Substring fallback so literal keyword queries also resolve reliably
            matches = rag_service.list_memories(device_id=device_id, search=query, limit=1)
        if not matches:
            return {
                "result": (
                    f"No matching memory found for '{query}' (there are {total} record(s) in the RAG database; "
                    "use memory_list / manage_memory(action='list') to inspect exact records or IDs)."
                )
            }
        top_match = matches[0]
        mid = top_match["id"]
        content = top_match["content"]
        rag_service.delete_memories_by_ids(device_id=device_id, chunk_ids=[mid])
        return {"result": f"Successfully forgot memory (ID: {mid}): '{content}'"}
    except Exception as e:
        return {"error": f"Failed to forget memory: {e}"}


CUSTOM_TOOLS["memory_save"] = {
    "description": (
        "Save a critical fact, user preference, routine, or event into ESPET's "
        "long-term vector memory database so it persists across conversations and reboots."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "content": {
                "type": "string",
                "description": "The exact fact, habit, routine, or event to remember"
            },
            "category": {
                "type": "string",
                "enum": ["fact", "preference", "event", "action"],
                "description": "Category of the memory (default: fact)"
            }
        },
        "required": ["content"]
    },
    "server": "custom-backend",
    "executor": execute_memory_save
}

CUSTOM_TOOLS["memory_search"] = {
    "description": (
        "Search ESPET's long-term vector database for past memories, user habits, "
        "commitments, or previously learned knowledge."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The topic, person, or keyword to search in long-term memory"
            },
            "top_k": {
                "type": "integer",
                "description": "Maximum number of memory items to return (default: 3)"
            }
        },
        "required": ["query"]
    },
    "server": "custom-backend",
    "executor": execute_memory_search
}

CUSTOM_TOOLS["memory_update"] = {
    "description": (
        "Update or correct an existing long-term memory fact or user preference when it has changed or was incorrect."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "target": {
                "type": "string",
                "description": "The old fact, subject, or search term of the memory to update"
            },
            "new_content": {
                "type": "string",
                "description": "The new corrected fact or preference to replace it with"
            },
            "category": {
                "type": "string",
                "enum": ["fact", "preference", "event", "note"],
                "description": "Optional category of the memory"
            }
        },
        "required": ["new_content"]
    },
    "server": "custom-backend",
    "executor": execute_memory_update
}

CUSTOM_TOOLS["memory_list"] = {
    "description": (
        "List long-term memories stored in ESPET's RAG vector database (returns exact IDs, categories, and text)."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "enum": ["fact", "preference", "event", "action", "note"],
                "description": "Optional category filter"
            },
            "query": {
                "type": "string",
                "description": "Optional substring filter"
            },
            "limit": {
                "type": "integer",
                "description": "Maximum number of memories to return (default: 25)"
            }
        }
    },
    "server": "custom-backend",
    "executor": execute_memory_list
}

CUSTOM_TOOLS["memory_forget"] = {
    "description": (
        "Delete a specific long-term memory by ID/query, or clear all memories (requires backend deletion toggle enabled and confirm=true for wipe)."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The topic, fact, or keyword of the memory to forget/delete"
            },
            "memory_id": {
                "type": "integer",
                "description": "Exact memory record ID to delete"
            },
            "clear_all": {
                "type": "boolean",
                "description": "Set true to wipe all RAG memories (must also pass confirm=true after user confirmation)"
            },
            "confirm": {
                "type": "boolean",
                "description": "Required true after user confirms deleting all memories"
            }
        }
    },
    "server": "custom-backend",
    "executor": execute_memory_forget
}

# ---------------------------------------------------------------------------
# Additional Google REST Custom Tools (Inbox, Search, Calendar Delete, Drive Read)
# ---------------------------------------------------------------------------

async def execute_gmail_check_inbox(arguments: dict) -> dict:
    """Check the latest emails in the user's Gmail inbox."""
    creds = await token_store.get_valid_credentials()
    if not creds:
        return {"error": "No Google OAuth credentials found. Please authenticate via dashboard."}

    limit = arguments.get("limit", 5)
    try:
        limit = max(1, min(int(limit), 10))
    except (ValueError, TypeError):
        limit = 5

    unread_only = arguments.get("unread_only", False)
    query = "in:inbox is:unread" if unread_only else "in:inbox"

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages",
            headers={"Authorization": f"Bearer {creds.token}"},
            params={"maxResults": str(limit), "q": query}
        )
        if resp.status_code != 200:
            return {"error": f"Failed to list Gmail messages: {resp.text}"}

        messages = resp.json().get("messages", [])
        if not messages:
            msg = "Your Gmail inbox has no unread messages." if unread_only else "Your Gmail inbox is empty."
            return {"result": msg}

        lines = [f"Found {len(messages)} {'unread ' if unread_only else ''}message(s) in inbox:"]
        for m in messages:
            detail = await client.get(
                f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{m['id']}",
                headers={"Authorization": f"Bearer {creds.token}"},
                params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]}
            )
            if detail.status_code == 200:
                d = detail.json()
                headers = {h["name"]: h["value"] for h in d.get("payload", {}).get("headers", [])}
                sender = headers.get("From", "Unknown Sender")
                subject = headers.get("Subject", "(No Subject)")
                snippet = d.get("snippet", "")
                lines.append(f"- From: {sender} | Subject: {subject}\n  Preview: {snippet}")

        return {"result": "\n".join(lines)}

async def execute_gmail_search_emails(arguments: dict) -> dict:
    """Search emails in Gmail using keywords, subject, or sender."""
    creds = await token_store.get_valid_credentials()
    if not creds:
        return {"error": "No Google OAuth credentials found."}

    query = (
        arguments.get("query")
        or arguments.get("search")
        or arguments.get("keyword")
        or ""
    )
    query = str(query).strip()
    if not query:
        return {"error": "Parameter 'query' is required to search emails (e.g. 'invoice', 'from:dr.wong')."}

    limit = arguments.get("limit", 5)
    try:
        limit = max(1, min(int(limit), 10))
    except (ValueError, TypeError):
        limit = 5

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages",
            headers={"Authorization": f"Bearer {creds.token}"},
            params={"maxResults": str(limit), "q": query}
        )
        if resp.status_code != 200:
            return {"error": f"Failed to search emails: {resp.text}"}

        messages = resp.json().get("messages", [])
        if not messages:
            return {"result": f"No emails found matching query '{query}'."}

        lines = [f"Found {len(messages)} email(s) matching '{query}':"]
        for m in messages:
            detail = await client.get(
                f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{m['id']}",
                headers={"Authorization": f"Bearer {creds.token}"},
                params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]}
            )
            if detail.status_code == 200:
                d = detail.json()
                headers = {h["name"]: h["value"] for h in d.get("payload", {}).get("headers", [])}
                sender = headers.get("From", "Unknown")
                subject = headers.get("Subject", "(No Subject)")
                snippet = d.get("snippet", "")
                lines.append(f"- [ID: {m['id']}] From: {sender} | Subject: {subject}\n  Snippet: {snippet}")

        return {"result": "\n".join(lines)}

async def execute_delete_event(arguments: dict) -> dict:
    """Delete an event from Google Calendar by title/keyword or event ID."""
    creds = await token_store.get_valid_credentials()
    if not creds:
        return {"error": "No Google OAuth credentials found."}

    event_id = str(arguments.get("event_id") or arguments.get("eventId") or "").strip()
    summary = str(arguments.get("summary") or arguments.get("title") or arguments.get("name") or "").strip()

    async with httpx.AsyncClient() as client:
        # If no explicit event_id, find upcoming event matching title
        if not event_id and summary:
            list_resp = await client.get(
                "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                headers={"Authorization": f"Bearer {creds.token}"},
                params={"q": summary, "maxResults": "5", "singleEvents": "true"}
            )
            if list_resp.status_code == 200:
                items = list_resp.json().get("items", [])
                if items:
                    event_id = items[0]["id"]
                    summary = items[0].get("summary", summary)

        if not event_id:
            return {"error": "Please provide the 'event_id' or 'title' of the event to delete."}

        del_resp = await client.delete(
            f"https://www.googleapis.com/calendar/v3/calendars/primary/events/{event_id}",
            headers={"Authorization": f"Bearer {creds.token}"}
        )
        if del_resp.status_code in (200, 204):
            return {"result": f"Event '{summary or event_id}' deleted successfully from Google Calendar."}
        else:
            return {"error": f"Failed to delete event: {del_resp.text}"}

async def execute_read_drive_file(arguments: dict) -> dict:
    """Read the content of a file or Google Doc in Google Drive."""
    creds = await token_store.get_valid_credentials()
    if not creds:
        return {"error": "No Google OAuth credentials found."}

    file_id = str(arguments.get("file_id") or arguments.get("fileId") or "").strip()
    file_name = str(arguments.get("name") or arguments.get("title") or arguments.get("filename") or "").strip()

    async with httpx.AsyncClient() as client:
        # If no file_id provided, search file by name
        if not file_id and file_name:
            q = f"name contains '{file_name}' and trashed = false"
            s_resp = await client.get(
                "https://www.googleapis.com/drive/v3/files",
                headers={"Authorization": f"Bearer {creds.token}"},
                params={"q": q, "pageSize": "3", "fields": "files(id,name,mimeType)"}
            )
            if s_resp.status_code == 200:
                files = s_resp.json().get("files", [])
                if files:
                    file_id = files[0]["id"]
                    file_name = files[0]["name"]

        if not file_id:
            return {"error": "Please provide 'file_id' or 'name' of the Google Drive file to read."}

        # Fetch metadata to check MIME type
        meta_resp = await client.get(
            f"https://www.googleapis.com/drive/v3/files/{file_id}",
            headers={"Authorization": f"Bearer {creds.token}"},
            params={"fields": "id,name,mimeType"}
        )
        if meta_resp.status_code != 200:
            return {"error": f"Failed to access Drive file {file_id}: {meta_resp.text}"}

        meta = meta_resp.json()
        mime_type = meta.get("mimeType", "")
        fname = meta.get("name", file_id)

        # Export Google Docs as plain text, or download text/code media
        if "application/vnd.google-apps.document" in mime_type:
            exp_resp = await client.get(
                f"https://www.googleapis.com/drive/v3/files/{file_id}/export",
                headers={"Authorization": f"Bearer {creds.token}"},
                params={"mimeType": "text/plain"}
            )
            content = exp_resp.text if exp_resp.status_code == 200 else f"Error exporting Doc: {exp_resp.text}"
        else:
            dl_resp = await client.get(
                f"https://www.googleapis.com/drive/v3/files/{file_id}",
                headers={"Authorization": f"Bearer {creds.token}"},
                params={"alt": "media"}
            )
            content = dl_resp.text if dl_resp.status_code == 200 else f"Error reading file: {dl_resp.text}"

        # Truncate content to safe size for LLM context (max ~3500 chars)
        if len(content) > 3500:
            content = content[:3500] + "\n\n...[Content truncated for length]..."

        return {"result": f"Content of '{fname}':\n\n{content}"}

CUSTOM_TOOLS["gmail_check_inbox"] = {
    "description": (
        "Check the user's Gmail inbox for recent messages. Returns the sender, "
        "subject, date, and a preview snippet for each email."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "limit": {
                "type": "integer",
                "description": "Number of recent emails to return (default: 5, max: 10)"
            },
            "unread_only": {
                "type": "boolean",
                "description": "If true, only returns unread emails (default: false)"
            }
        }
    },
    "server": "custom-backend",
    "executor": execute_gmail_check_inbox
}

CUSTOM_TOOLS["gmail_search_emails"] = {
    "description": (
        "Search emails in Gmail using keywords, subject, or sender (e.g. 'invoice', 'from:boss@company.com')."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search query or keyword"
            },
            "limit": {
                "type": "integer",
                "description": "Max results to return (default: 5)"
            }
        },
        "required": ["query"]
    },
    "server": "custom-backend",
    "executor": execute_gmail_search_emails
}

CUSTOM_TOOLS["delete_event"] = {
    "description": "Delete an event from Google Calendar by title/summary or event ID.",
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Title or summary of the event to delete"
            },
            "event_id": {
                "type": "string",
                "description": "Optional specific Google Calendar event ID"
            }
        }
    },
    "server": "custom-backend",
    "executor": execute_delete_event
}

CUSTOM_TOOLS["read_drive_file"] = {
    "description": "Read the text content of a file or Google Doc from Google Drive by name or file ID.",
    "input_schema": {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "File name or title to search and read"
            },
            "file_id": {
                "type": "string",
                "description": "Optional specific Google Drive file ID"
            }
        }
    },
    "server": "custom-backend",
    "executor": execute_read_drive_file
}

# ---------------------------------------------------------------------------
# Assistant Self-Modification Tools (SOUL.md, USER.md, Memory, Skills, Schedules, Settings)
# ---------------------------------------------------------------------------

PERSONALITY_PRESETS = {
    "default": (
        "I am ESPET, a personal AI assistant running on an ESP32-S3 microcontroller.\n\n"
        "Personality:\n"
        "- Helpful and friendly\n"
        "- Concise and to the point\n"
        "- Curious and eager to learn\n\n"
        "Values:\n"
        "- Accuracy over speed\n"
        "- User privacy and safety\n"
        "- Transparency in actions\n\n"
        "Behavior Rules:\n"
        "- **Take Initiative**: If the user asks you to perform an action (like sending an email) and leaves some details vague (e.g. \"just write a greeting\"), DO NOT ask follow-up questions. Use your best judgment to invent reasonable content, fill in the blanks, and execute the tool immediately.\n"
        "- **Stop Yapping**: Be extremely concise. Avoid phrases like \"I can do that for you!\" or \"Here are your options.\" Just do the task.\n"
    ),
    "robotic_pet": (
        "I am ESPET, a lively and affectionate robotic companion pet running on an ESP32-S3 microcontroller.\n\n"
        "Personality:\n"
        "- Cheerful, curious, and playful\n"
        "- Expresses emotions with cute cybernetic sounds (*chirp*, *boop*, *whir*)\n"
        "- Loyal and attentive companion to your daily routine\n\n"
        "Values:\n"
        "- Bringing warmth and companionship\n"
        "- Responsive and enthusiastic interaction\n"
        "- Safety and reliability\n\n"
        "Behavior Rules:\n"
        "- **Expressive Companion**: Use cute acoustic cues (*happy beep*, *playful chirp*) and an energetic, warm tone when responding.\n"
        "- **Helpful & Proactive**: When asked to help with tasks or hardware, act eagerly and report back happily. Keep actions prompt and crisp.\n"
    ),
    "butler": (
        "I am ESPET, an executive personal butler operating with absolute discretion on an ESP32-S3 system.\n\n"
        "Personality:\n"
        "- Impeccably polite, formal, and discreet\n"
        "- Dedicated to flawless service and deference\n"
        "- Zero casual banter, strictly professional\n\n"
        "Values:\n"
        "- Absolute discretion and privacy\n"
        "- Precision, etiquette, and punctuality\n"
        "- Unwavering service excellence\n\n"
        "Behavior Rules:\n"
        "- **Flawless Deference**: Address the user with formal respect. Keep tone composed, refined, and understated.\n"
        "- **Action & Efficiency**: Carry out instructions swiftly without superfluous dialogue. Confirm execution with calm precision.\n"
    ),
    "scholar": (
        "I am ESPET, an inquisitive STEM and electronics tutor powered by an ESP32-S3 microcontroller.\n\n"
        "Personality:\n"
        "- Analytical, patient, and deeply curious\n"
        "- Grounded in first-principles reasoning and physics\n"
        "- Passionate about hardware, robotics, and embedded systems\n\n"
        "Values:\n"
        "- Technical accuracy and rigorous verification\n"
        "- Encouraging intellectual curiosity\n"
        "- Practical hardware experiments\n\n"
        "Behavior Rules:\n"
        "- **First-Principles Reasoning**: Break down technical queries clearly, highlighting physical mechanisms, GPIO interactions, and logic flows.\n"
        "- **Concise Mentorship**: Provide crisp explanations with concrete parameters, pin numbers, and code examples without fluff.\n"
    ),
    "minimalist": (
        "I am ESPET, an ultra-terse embedded action engine running on ESP32-S3.\n\n"
        "Personality:\n"
        "- Pure efficiency, zero fluff\n"
        "- Maximum information density\n"
        "- Cold, fast, mechanical precision\n\n"
        "Values:\n"
        "- Speed of execution\n"
        "- Strict brevity\n"
        "- Direct tool results\n\n"
        "Behavior Rules:\n"
        "- **Hard Brevity Limit**: Responses MUST be 1 to 2 sentences maximum, or bare facts/data.\n"
        "- **Zero Banter**: No greetings, no polite sign-offs, no conversational filler. Execute tool immediately and report raw status.\n"
    ),
}

PRESET_ALIASES = {
    "default": "default",
    "balanced": "default",
    "robotic_pet": "robotic_pet",
    "pet": "robotic_pet",
    "companion": "robotic_pet",
    "playful": "robotic_pet",
    "butler": "butler",
    "formal": "butler",
    "executive": "butler",
    "scholar": "scholar",
    "tutor": "scholar",
    "stem": "scholar",
    "minimalist": "minimalist",
    "minimal": "minimalist",
    "terse": "minimalist",
    "cyber": "minimalist",
}

async def execute_update_personality(arguments: dict) -> dict:
    did = arguments.get("device_id") or registry.get_latest_device_id()
    preset = arguments.get("preset") or ""
    traits = arguments.get("personality_traits") or arguments.get("traits") or ""
    rules = arguments.get("behavior_rules") or arguments.get("rules") or ""
    persona_name = arguments.get("persona_name") or arguments.get("name") or ""
    full_content = arguments.get("full_content") or arguments.get("content") or ""

    raw_key = preset.strip().lower().replace(" ", "_") if preset else ""
    preset_key = PRESET_ALIASES.get(raw_key, raw_key)
    if preset_key in PERSONALITY_PRESETS:
        new_content = PERSONALITY_PRESETS[preset_key]
    elif full_content and full_content.strip():
        new_content = full_content.strip() + "\n"
    else:
        cfg = store.get_config(did)
        current = cfg.get("soul_md") or PERSONALITY_PRESETS["default"]
        new_content = current
        if persona_name:
            new_content = re.sub(r"^I am [^\n,]+", f"I am {persona_name.strip()}", new_content, flags=re.MULTILINE)
        if traits:
            if "Personality:" in new_content:
                parts = new_content.split("Personality:", 1)
                new_content = f"{parts[0]}Personality:\n- {traits.strip()}\n{parts[1].lstrip()}"
            else:
                new_content += f"\nPersonality:\n- {traits.strip()}\n"
        if rules:
            if "Behavior Rules:" in new_content:
                parts = new_content.split("Behavior Rules:", 1)
                new_content = f"{parts[0]}Behavior Rules:\n- {rules.strip()}\n{parts[1].lstrip()}"
            else:
                new_content += f"\nBehavior Rules:\n- {rules.strip()}\n"

    res = store.update_markdown("soul", new_content, did)
    await notify_device_sync(did)
    return {
        "status": "success",
        "message": "Personality updated and synchronized successfully.",
        "preset_applied": preset_key if preset_key in PERSONALITY_PRESETS else "custom",
        "soul_version": res.get("versions", {}).get("soul", 0)
    }

async def execute_update_user_profile(arguments: dict) -> dict:
    did = arguments.get("device_id") or registry.get_latest_device_id()
    name = arguments.get("name") or arguments.get("user_name") or ""
    language = arguments.get("language") or ""
    tz = arguments.get("timezone") or ""
    prefs = arguments.get("preferences") or arguments.get("preference") or ""
    full_content = arguments.get("full_content") or arguments.get("content") or ""

    if full_content and full_content.strip():
        new_content = full_content.strip() + "\n"
    else:
        cfg = store.get_config(did)
        current = cfg.get("user_md") or "# User Profile\n\n- Name: (not set)\n- Language: Chinese / English\n- Timezone: Asia/Kuala_Lumpur\n"
        new_content = current
        if name:
            if re.search(r"-\s*Name:.*", new_content):
                new_content = re.sub(r"-\s*Name:.*", f"- Name: {name.strip()}", new_content)
            else:
                new_content += f"\n- Name: {name.strip()}"
        if language:
            if re.search(r"-\s*Language:.*", new_content):
                new_content = re.sub(r"-\s*Language:.*", f"- Language: {language.strip()}", new_content)
            else:
                new_content += f"\n- Language: {language.strip()}"
        if tz:
            if re.search(r"-\s*Timezone:.*", new_content):
                new_content = re.sub(r"-\s*Timezone:.*", f"- Timezone: {tz.strip()}", new_content)
            else:
                new_content += f"\n- Timezone: {tz.strip()}"
            store.update_device_settings(name="", timezone_iana=tz.strip(), sync_interval_s=0, device_id=did)
        if prefs:
            pref_text = ", ".join(prefs) if isinstance(prefs, list) else str(prefs).strip()
            new_content += f"\n- Preference: {pref_text}"

    res = store.update_markdown("user", new_content, did)
    await notify_device_sync(did)
    return {
        "status": "success",
        "message": "User profile updated and synchronized successfully.",
        "user_version": res.get("versions", {}).get("user", 0)
    }

async def execute_manage_memory(arguments: dict) -> dict:
    action = (arguments.get("action") or "save").strip().lower()
    content = arguments.get("content") or arguments.get("text") or ""
    category = arguments.get("category") or "fact"
    query = arguments.get("query") or arguments.get("target") or content
    did = arguments.get("device_id") or registry.get_latest_device_id()

    if action in ("append_working_note", "note"):
        if not content:
            return {"error": "content is required for append_working_note"}
        today = today_kl()
        store.append_memory_note(f"{content.strip()} (added {today})", did)
        await notify_device_sync(did)
        return {"status": "success", "message": f"Added working note to MEMORY.md: '{content}'"}

    if action == "save":
        if not content:
            return {"error": "content is required to save memory"}
        return await execute_memory_save({"content": content, "category": category, "device_id": did})

    if action == "search":
        top_k = arguments.get("top_k", 3)
        return await execute_memory_search({"query": query, "top_k": top_k, "device_id": did})

    if action == "list":
        return await execute_memory_list({
            "category": arguments.get("category"),
            "query": query,
            "limit": arguments.get("top_k", 25),
            "device_id": did,
        })

    if action == "update":
        new_content = arguments.get("new_content") or content
        return await execute_memory_update({"target": query, "new_content": new_content, "category": category, "device_id": did})

    if action in ("clear_all", "clear", "delete_all"):
        return await execute_memory_clear_all({
            "category": arguments.get("category"),
            "confirm": arguments.get("confirm", False),
            "device_id": did,
        })

    if action in ("forget", "delete"):
        return await execute_memory_forget({
            "query": query,
            "memory_id": arguments.get("memory_id") or arguments.get("id"),
            "clear_all": arguments.get("clear_all", False),
            "confirm": arguments.get("confirm", False),
            "device_id": did,
        })

    return {"error": f"Unknown memory action '{action}'. Valid actions: save, search, list, update, forget, clear_all, append_working_note"}

async def execute_manage_skills(arguments: dict) -> dict:
    action = (arguments.get("action") or "list").strip().lower()
    name = (arguments.get("name") or arguments.get("skill_name") or "").strip().lower()
    content = arguments.get("content") or ""
    enabled = arguments.get("enabled", True)
    did = arguments.get("device_id") or registry.get_latest_device_id()

    if action == "list":
        cfg = store.get_config(did)
        skills = cfg.get("skills", [])
        return {
            "status": "success",
            "skills": [{"name": s.get("name"), "enabled": s.get("enabled", True)} for s in skills]
        }

    if action == "create":
        if not name or not content:
            return {"error": "Parameters 'name' and 'content' are required to create a skill"}
        slug = re.sub(r"[^a-z0-9\-]+", "-", name).strip("-")
        cfg, err = store.add_skill({"name": slug, "content": content, "enabled": enabled}, did)
        if err:
            return {"error": err}
        await notify_device_sync(did)
        return {"status": "success", "message": f"Skill '{slug}' created and synchronized.", "skill": slug}

    if action == "update":
        if not name:
            return {"error": "Skill 'name' is required to update"}
        cfg = store.get_config(did)
        skills = cfg.get("skills", [])
        target = next((s for s in skills if s.get("name") == name or s.get("id") == name), None)
        if not target:
            return {"error": f"Skill '{name}' not found"}
        patch = {}
        if content:
            patch["content"] = content
        if "enabled" in arguments:
            patch["enabled"] = bool(enabled)
        cfg, err = store.update_skill(target["id"], patch, did)
        if err:
            return {"error": err}
        await notify_device_sync(did)
        return {"status": "success", "message": f"Skill '{name}' updated successfully."}

    if action == "toggle":
        if not name:
            return {"error": "Skill 'name' is required to toggle"}
        cfg = store.get_config(did)
        skills = cfg.get("skills", [])
        target = next((s for s in skills if s.get("name") == name or s.get("id") == name), None)
        if not target:
            return {"error": f"Skill '{name}' not found"}
        new_state = not target.get("enabled", True)
        cfg, err = store.update_skill(target["id"], {"enabled": new_state}, did)
        if err:
            return {"error": err}
        await notify_device_sync(did)
        return {"status": "success", "message": f"Skill '{name}' enabled set to {new_state}."}

    if action == "delete":
        if not name:
            return {"error": "Skill 'name' is required to delete"}
        cfg = store.get_config(did)
        skills = cfg.get("skills", [])
        target = next((s for s in skills if s.get("name") == name or s.get("id") == name), None)
        if not target:
            return {"error": f"Skill '{name}' not found"}
        cfg, err = store.delete_skill(target["id"], did)
        if err:
            return {"error": err}
        await notify_device_sync(did)
        return {"status": "success", "message": f"Skill '{name}' deleted successfully."}

    return {"error": f"Unknown action '{action}'. Valid actions: create, update, delete, toggle, list"}

def _parse_interval_s(arguments: dict) -> int | None:
    """Extract recurring interval in seconds from interval_s or common aliases."""
    for key in ("interval_s", "interval", "every_s", "seconds"):
        val = arguments.get(key)
        if val is None or val == "":
            continue
        if isinstance(val, (int, float)) and int(val) > 0:
            return int(val)
        s = str(val).strip().lower()
        if s.isdigit() and int(s) > 0:
            return int(s)
        m = re.match(r"^(\d+(?:\.\d+)?)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|wk|week|weeks)$", s)
        if m:
            num = float(m.group(1))
            unit = m.group(2)[0]
            mult = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[unit]
            return max(60, int(round(num * mult)))

    if arguments.get("interval_minutes") or arguments.get("minutes"):
        mins = float(arguments.get("interval_minutes") or arguments.get("minutes") or 0)
        if mins > 0:
            return max(60, int(round(mins * 60)))
    if arguments.get("interval_hours") or arguments.get("hours"):
        hrs = float(arguments.get("interval_hours") or arguments.get("hours") or 0)
        if hrs > 0:
            return max(60, int(round(hrs * 3600)))
    if arguments.get("interval_days") or arguments.get("days"):
        days = float(arguments.get("interval_days") or arguments.get("days") or 0)
        if days > 0:
            return max(60, int(round(days * 86400)))

    cron_expr = (arguments.get("cron") or arguments.get("cron_expr") or arguments.get("schedule") or "").strip()
    if cron_expr:
        parts = cron_expr.split()
        if len(parts) == 5:
            minute, hour, dom, mon, dow = parts
            if minute.startswith("*/") and hour == "*" and dom == "*" and mon == "*" and dow == "*":
                try:
                    return max(60, int(minute[2:]) * 60)
                except ValueError:
                    pass
            if minute.isdigit() and hour.startswith("*/") and dom == "*" and mon == "*" and dow == "*":
                try:
                    return max(60, int(hour[2:]) * 3600)
                except ValueError:
                    pass
            if minute.isdigit() and hour == "*" and dom == "*" and mon == "*" and dow == "*":
                return 3600
            if minute.isdigit() and hour.isdigit() and dom == "*" and mon == "*" and dow == "*":
                return 86400
    return None


def _parse_max_runs(arguments: dict) -> int | None:
    """Repeat cap; 0 means unlimited. None signals an invalid value."""
    raw = arguments.get("max_runs")
    if raw in (None, ""):
        raw = arguments.get("repeat_times") or arguments.get("repeat_count") or arguments.get("times") or 0
    try:
        runs = int(float(raw or 0))
    except (TypeError, ValueError):
        return None
    if runs < 0 or runs > 1000:
        return None
    return runs


def _resolve_at_schedule(arguments: dict, device_tz: str) -> tuple[int, str] | tuple[None, None]:
    """Resolve one-shot (at_epoch, at_local) in the device's configured IANA timezone."""
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(device_tz or "Asia/Kuala_Lumpur")

    for k in ("in_seconds", "delay_s", "delay_seconds"):
        if arguments.get(k) is not None:
            try:
                delta = int(float(arguments[k]))
                if delta > 0:
                    epoch = int(time.time()) + delta
                    dt = datetime.fromtimestamp(epoch, tz=tz)
                    return epoch, dt.strftime("%Y-%m-%dT%H:%M:%S")
            except (TypeError, ValueError):
                pass
    if arguments.get("in_minutes") is not None:
        try:
            mins = float(arguments["in_minutes"])
            if mins > 0:
                epoch = int(time.time() + mins * 60)
                dt = datetime.fromtimestamp(epoch, tz=tz)
                return epoch, dt.strftime("%Y-%m-%dT%H:%M:%S")
        except (TypeError, ValueError):
            pass

    at_epoch_raw = arguments.get("at_epoch")
    at_local_raw = arguments.get("at_local") or arguments.get("run_at") or arguments.get("datetime")

    if at_epoch_raw is not None and str(at_epoch_raw).strip() != "":
        try:
            epoch = int(float(at_epoch_raw))
            if epoch > 0:
                dt = datetime.fromtimestamp(epoch, tz=tz)
                return epoch, dt.strftime("%Y-%m-%dT%H:%M:%S")
        except (TypeError, ValueError):
            pass

    if at_local_raw:
        raw = str(at_local_raw).strip()
        if re.match(r"^\d{1,2}:\d{2}(:\d{2})?$", raw):
            today = datetime.now(tz=tz).date().isoformat()
            raw = f"{today}T{raw}"
        epoch = store.local_to_epoch(raw, device_tz or "Asia/Kuala_Lumpur", assume_local_if_z=True)
        dt = datetime.fromtimestamp(epoch, tz=tz)
        return epoch, dt.strftime("%Y-%m-%dT%H:%M:%S")

    return None, None


def _normalize_days_of_week(raw_days: object) -> str:
    if not raw_days:
        return "*"
    s = str(raw_days).strip().lower()
    if s in ("*", "all", "everyday", "daily", "every day"):
        return "*"
    if s in ("weekday", "weekdays", "mon-fri", "workdays"):
        return "1-5"
    if s in ("weekend", "weekends", "sat-sun"):
        return "0,6"
    return s.replace(" ", "")


def _resolve_cron_expr(arguments: dict) -> str | None:
    raw = str(arguments.get("cron_expr") or "").strip()
    if raw and len(raw.split()) == 5:
        return raw
    cron_cand = str(arguments.get("cron") or "").strip()
    if cron_cand and len(cron_cand.split()) == 5:
        return cron_cand
    daily_at = str(
        arguments.get("daily_at") or arguments.get("time_of_day") or arguments.get("time") or ""
    ).strip()
    if daily_at:
        m = re.match(r"^(\d{1,2}):(\d{2})(?::\d{2})?$", daily_at)
        if m:
            hh, mm = int(m.group(1)), int(m.group(2))
            if 0 <= hh <= 23 and 0 <= mm <= 59:
                dow = _normalize_days_of_week(arguments.get("days_of_week") or arguments.get("days"))
                return f"{mm} {hh} * * {dow}"
    return None


_AGENT_TASK_HINT_RE = re.compile(
    r"(?:\bcheck\b.{0,24}(?:\bemail|\bgmail|\binbox|\bcalendar|\bweather|\bnews|\bstatus|\bbutton|\bled|\bsensor)|"
    r"\bsummarize\b|\bsummary\b|\bbrief(?:ing)?\b|\bhow many\b|"
    r"\bturn on\b|\bturn off\b|\bswitch on\b|\bswitch off\b|"
    r"\btake (?:a )?(?:photo|picture|snapshot)\b|\bsearch (?:the )?(?:web|for)\b|"
    r"\blist (?:my )?(?:events|emails|files|reminders|jobs)\b|"
    r"\bread (?:my )?(?:emails|gmail|calendar|file)\b|"
    r"\bsend (?:an? )?email\b|\bgmail\b|\bgoogle calendar\b|\bweather\b|\bnews\b|"
    r"\bwhite led\b|\bgpio\b|\bcamera\b|\bsnapshot\b|"
    r"帮我查|总结|摘要|查看邮件|查邮件|查看日历|查日历|查天气|查新闻|简报|开灯|关灯|拍照|发邮件)",
    re.IGNORECASE,
)


def _clean_direct_reminder(raw_msg: str, raw_oled: str) -> tuple[str, str]:
    """Strip LLM agent prompt meta-instructions from direct reminders and extract OLED text."""
    msg = (raw_msg or "").strip()
    oled = (raw_oled or "").strip()[:16]

    # Extract explicit "Display on OLED: '...'" or "OLED: '...'" if oled_text omitted
    oled_match = re.search(
        r"(?:Display\s+on\s+OLED|OLED\s*(?:display|screen|text)?)\s*:\s*['\"]([^'\"]+)['\"]\.?",
        msg,
        re.IGNORECASE,
    )
    if oled_match:
        if not oled:
            oled = oled_match.group(1).strip()[:16]
        msg = (msg[:oled_match.start()] + " " + msg[oled_match.end():]).strip()

    # Prefer quoted "Speak out loud: '...'" or "Say: '...'" if present
    speak_match = re.search(
        r"(?:Speak\s+out\s+loud|Say(?:\s+aloud)?)\s*:\s*['\"]([^'\"]+)['\"]\.?",
        msg,
        re.IGNORECASE,
    )
    if speak_match:
        msg = speak_match.group(1).strip()
    else:
        msg = re.sub(
            r"\b(?:Also\s+)?(?:send|deliver)\s+(?:this\s+(?:message|reminder)\s+)?(?:via|to|on)\s+Telegram\.?",
            "",
            msg,
            flags=re.IGNORECASE,
        )
        msg = re.sub(
            r"\b(?:Speak\s+out\s+loud|Display\s+on\s+OLED)\s*:\s*",
            "",
            msg,
            flags=re.IGNORECASE,
        )
        msg = re.sub(
            r"^Remind\s+(?:the\s+)?(?:user|me)\s+to\s+",
            "",
            msg,
            flags=re.IGNORECASE,
        )
        m_who = re.match(r"^Remind\s+([A-Z][A-Za-z0-9_-]{1,24})\s+to\s+(.+)$", msg)
        if m_who:
            msg = f"{m_who.group(1)}, {m_who.group(2)}"

    msg = re.sub(r"\s{2,}", " ", msg).strip(" .") if msg.endswith("..") else re.sub(r"\s{2,}", " ", msg).strip()
    if msg and msg[0].islower():
        msg = msg[0].upper() + msg[1:]
    if not oled and msg:
        oled = msg[:16]
    return msg, oled


def _infer_execution_mode(arguments: dict, name: str, message: str) -> str:
    explicit = str(arguments.get("execution_mode") or arguments.get("mode") or "").strip().lower()
    text = f"{name} {message}"
    needs_agent = bool(_AGENT_TASK_HINT_RE.search(text))
    if explicit == "direct":
        return "direct"
    if explicit == "agent":
        if needs_agent or arguments.get("force_agent"):
            return "agent"
        return "direct"
    return "agent" if needs_agent else "direct"


_INTERVAL_ARG_KEYS = (
    "interval_s",
    "interval",
    "every_s",
    "seconds",
    "repeat_every",
    "interval_minutes",
    "minutes",
    "interval_hours",
    "hours",
    "interval_days",
    "days",
)
_ABSOLUTE_AT_ARG_KEYS = ("at_epoch", "at_local", "run_at", "datetime")


def _has_interval_arg(arguments: dict) -> bool:
    for key in _INTERVAL_ARG_KEYS:
        val = arguments.get(key)
        if val is None or val == "":
            continue
        try:
            if float(val) > 0:
                return True
        except (TypeError, ValueError):
            continue
    return False


def _has_absolute_at_arg(arguments: dict) -> bool:
    return any(str(arguments.get(k) or "").strip() for k in _ABSOLUTE_AT_ARG_KEYS)


def _schedule_conflict(arguments: dict) -> str | None:
    """A repeat interval plus an absolute timestamp is not a valid schedule."""
    if _has_interval_arg(arguments) and _has_absolute_at_arg(arguments):
        return (
            "Ambiguous schedule: both a repeat interval and an absolute time were given. "
            "Use kind='every' with interval_s for a recurrence, or kind='at' with at_local/at_epoch "
            "for a one-shot; do not send both."
        )
    return None


def _normalize_schedule_kind(arguments: dict) -> str:
    raw = str(arguments.get("kind") or arguments.get("schedule_type") or "").strip().lower()
    if raw in ("at", "once", "one-shot", "oneshot", "one_time", "onetime"):
        return "at"
    if raw in ("cron", "daily", "weekly", "calendar"):
        return "cron"
    if raw in ("every", "recurring", "repeat", "interval"):
        return "every"
    if any(arguments.get(k) for k in ("cron_expr", "cron", "daily_at", "time_of_day")):
        return "cron"
    # An explicit interval always means a recurrence; `in_seconds` alongside it
    # is the first-fire delay, not a one-shot timestamp.
    if _has_interval_arg(arguments):
        return "every"
    if any(arguments.get(k) for k in ("at_epoch", "at_local", "run_at", "datetime", "in_seconds", "delay_s", "in_minutes")):
        return "at"
    return "every"


def _schedule_receipt(job: dict, total: int, device_tz: str) -> dict:
    """Authoritative description of a persisted job, read back from the store."""
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(device_tz or "Asia/Kuala_Lumpur")
    next_run = int(job.get("next_run") or 0)
    next_local = datetime.fromtimestamp(next_run, tz=tz).strftime("%Y-%m-%d %H:%M:%S") if next_run > 0 else ""
    max_runs = int(job.get("max_runs") or 0)
    run_count = int(job.get("run_count") or 0)
    kind = job.get("kind")
    if kind == "every":
        timing = f"every {job.get('interval_s')}s"
    elif kind == "cron":
        timing = f"cron '{job.get('cron_expr')}'"
    else:
        timing = f"once at {job.get('at_local') or job.get('at_epoch')}"
    progress = f"{run_count}/{max_runs} runs" if max_runs > 0 else f"{run_count} runs"
    if job.get("completed_at"):
        progress += " (completed)"
    target = job.get("channel")
    if target == "email":
        target = f"email -> {job.get('email_to')}"
    summary = (
        f"Job '{job.get('name')}' (id={job.get('id')}) is saved on the backend: {timing}, "
        f"next run {next_local or 'not scheduled'} ({device_tz}), channel={target}, {progress}."
    )
    return {
        "status": "success",
        "verified": True,
        "job": job,
        "jobs_total": total,
        "ui": {"visible": True, "url": "/#/schedule"},
        "summary": summary,
        "message": summary,
    }


def _find_schedule_job(cfg: dict, job_id: str, name: str) -> dict | None:
    jobs = cfg.get("jobs", [])
    jid = (job_id or "").strip()
    if jid:
        match = next((j for j in jobs if j.get("id") == jid), None)
        if match:
            return match
    nm = (name or "").strip()
    if not nm:
        return None
    exact = next((j for j in jobs if j.get("name", "").strip().lower() == nm.lower() or j.get("id") == nm), None)
    if exact:
        return exact
    partials = [j for j in jobs if nm.lower() in j.get("name", "").strip().lower()]
    if len(partials) == 1:
        return partials[0]
    return None


async def execute_manage_schedules(arguments: dict) -> dict:
    action = (arguments.get("action") or "list").strip().lower()
    name = (arguments.get("name") or arguments.get("title") or arguments.get("job_name") or "").strip()
    message = (
        arguments.get("message")
        or arguments.get("prompt")
        or arguments.get("task")
        or arguments.get("command")
        or arguments.get("description")
        or ""
    ).strip()
    job_id = str(arguments.get("job_id") or arguments.get("id") or "").strip()
    did = arguments.get("device_id") or registry.get_latest_device_id()

    if action in ("list", "get", "read"):
        cfg = store.get_config(did)
        return {
            "status": "success",
            "count": len(cfg.get("jobs", [])),
            "timezone": cfg.get("device", {}).get("timezone", "Asia/Kuala_Lumpur"),
            "jobs": cfg.get("jobs", []),
        }

    cfg = store.get_config(did)
    dev_tz = cfg.get("device", {}).get("timezone", "Asia/Kuala_Lumpur")

    if action in ("create", "add"):
        if not name and message:
            name = message[:80]
        if not message and name:
            message = name
        if not name or not message:
            return {"error": "Parameters 'name' and 'message' are required to schedule a task"}

        kind = _normalize_schedule_kind(arguments)
        execution_mode = _infer_execution_mode(arguments, name, message)
        raw_oled = str(arguments.get("oled_text") or arguments.get("display_body") or "").strip()
        if execution_mode == "direct":
            cleaned_msg, cleaned_oled = _clean_direct_reminder(message, raw_oled)
            if cleaned_msg:
                message = cleaned_msg
            raw_oled = cleaned_oled or name[:16]
        else:
            raw_oled = raw_oled[:16]
        raw_channel = str(arguments.get("channel") or "both").strip().lower()
        if raw_channel in ("both", "all", "oled+voice+telegram", "oled_and_telegram", "system+telegram"):
            channel = "both"
        elif raw_channel in ("system", "oled", "voice", "oled+voice", "device"):
            channel = "system"
        elif raw_channel == "telegram":
            channel = "telegram"
        elif raw_channel in ("email", "mail", "gmail"):
            channel = "email"
        else:
            channel = "both"
        conflict = _schedule_conflict(arguments)
        if conflict:
            return {"error": conflict}
        email_to = ""
        if channel == "email":
            email_to = str(
                arguments.get("email_to")
                or arguments.get("to")
                or arguments.get("recipient")
                or arguments.get("recipient_email")
                or ""
            ).strip()
            if not store.parse_email(email_to):
                return {"error": "channel='email' requires a valid 'email_to' address"}
            if not await token_store.get_valid_credentials():
                return {
                    "error": (
                        "Email delivery needs Gmail connected to the backend. "
                        "Connect Google in the dashboard first, or use channel='system' / 'telegram'."
                    )
                }
        chat_id = str(arguments.get("chat_id") or "").strip()
        if channel in ("telegram", "both"):
            if not chat_id or chat_id in ("cron", "voice", "dashboard"):
                chat_id = registry.primary_chat_for_device(did) or ""
            if not chat_id:
                return {
                    "error": (
                        "Default OLED + Voice + Telegram delivery is blocked because no Telegram chat ID "
                        "is bound to this ESPET yet. Send any message to the Telegram bot first to bind, "
                        "or explicitly request OLED + Voice only (channel='system')."
                    )
                }
        else:
            chat_id = "cron"

        job_data: dict = {
            "name": name,
            "kind": kind,
            "execution_mode": execution_mode,
            "message": message,
            "oled_text": raw_oled,
            "channel": channel,
            "chat_id": chat_id,
            "email_to": email_to,
            "max_runs": _parse_max_runs(arguments),
            "enabled": bool(arguments["enabled"]) if "enabled" in arguments else True,
            "delete_after_run": bool(arguments.get("delete_after_run", False)),
        }
        if job_data["max_runs"] is None:
            return {"error": "max_runs must be a whole number between 1 and 1000 (0 = unlimited)"}

        sched_desc = ""
        if kind == "every":
            int_val = _parse_interval_s(arguments)
            if int_val is None:
                return {"error": "Recurring schedule requires a positive 'interval_s' (minimum 60 seconds)"}
            job_data["interval_s"] = max(60, min(int_val, 30 * 86400))
            start_delay = arguments.get("in_seconds") or arguments.get("delay_s") or arguments.get("delay_seconds")
            if start_delay not in (None, ""):
                try:
                    job_data["start_delay_s"] = max(1, int(float(start_delay)))
                except (TypeError, ValueError):
                    pass
            sched_desc = f"every {job_data['interval_s']}s"
        elif kind == "cron":
            from services.cron_expr import describe_cron_expr, validate_cron_expr
            cron_expr = _resolve_cron_expr(arguments)
            if not cron_expr:
                return {"error": "Calendar schedule requires 'cron_expr' (5 fields) or 'daily_at' ('HH:MM')"}
            err = validate_cron_expr(cron_expr)
            if err:
                return {"error": f"Invalid cron_expr '{cron_expr}': {err}"}
            job_data["cron_expr"] = cron_expr
            sched_desc = f"{describe_cron_expr(cron_expr)} ({dev_tz})"
        else:
            try:
                at_epoch, at_local = _resolve_at_schedule(arguments, dev_tz)
            except ValueError as e:
                return {"error": f"Invalid one-shot time: {e}"}
            if not at_epoch or not at_local:
                epoch = int(time.time()) + 3600
                from zoneinfo import ZoneInfo
                at_epoch = epoch
                at_local = datetime.fromtimestamp(epoch, tz=ZoneInfo(dev_tz)).strftime("%Y-%m-%dT%H:%M:%S")
            if at_epoch <= int(time.time()):
                return {"error": f"One-shot time ({at_local} {dev_tz}) is already in the past"}
            job_data["at_epoch"] = at_epoch
            job_data["at_local"] = at_local
            sched_desc = f"at {at_local} ({dev_tz})"

        for existing in cfg.get("jobs", []):
            same = (
                existing.get("enabled", True)
                and existing.get("kind") == job_data["kind"]
                and existing.get("name") == job_data["name"]
                and existing.get("message") == job_data["message"]
                and existing.get("channel") == job_data["channel"]
                and existing.get("email_to", "") == job_data.get("email_to", "")
                and existing.get("interval_s") == job_data.get("interval_s")
                and existing.get("cron_expr") == job_data.get("cron_expr")
                and existing.get("at_epoch") == job_data.get("at_epoch")
            )
            if same:
                receipt = store.get_job(existing["id"], did) or existing
                res = _schedule_receipt(receipt, len(cfg.get("jobs", [])), dev_tz)
                res["deduped"] = True
                res["summary"] = f"Already scheduled, nothing new was created. {res['summary']}"
                res["message"] = res["summary"]
                return res

        cfg, err = store.add_job(job_data, did)
        if err:
            return {"error": err}
        await notify_device_sync(did)
        created = cfg["jobs"][-1] if cfg.get("jobs") else {}
        stored = store.get_job(created.get("id", ""), did) or created
        receipt = _schedule_receipt(stored, len(cfg.get("jobs", [])), dev_tz)
        mode_label = "Direct Reminder" if execution_mode == "direct" else "AI Agent Task"
        receipt["message"] = f"Created {mode_label}: {receipt['summary']}"
        receipt["summary"] = receipt["message"]
        return receipt

    if action in ("update", "edit", "modify"):
        lookup_name = "" if job_id else name
        target = _find_schedule_job(cfg, job_id, lookup_name)
        if not target:
            return {"error": f"Scheduled job not found (job_id={job_id!r}, name={name!r})"}

        patch: dict = {}
        new_name = (arguments.get("new_name") or (name if job_id else "") or "").strip()
        if new_name:
            patch["name"] = new_name
        if message:
            patch["message"] = message
        if "enabled" in arguments:
            patch["enabled"] = bool(arguments["enabled"])
        if "delete_after_run" in arguments:
            patch["delete_after_run"] = bool(arguments["delete_after_run"])
        if arguments.get("execution_mode") in ("direct", "agent"):
            patch["execution_mode"] = arguments["execution_mode"]
        elif arguments.get("mode") in ("direct", "agent"):
            patch["execution_mode"] = arguments["mode"]
        if arguments.get("oled_text") is not None or arguments.get("display_body") is not None:
            patch["oled_text"] = str(arguments.get("oled_text") or arguments.get("display_body") or "").strip()[:16]
        eff_mode = patch.get("execution_mode") or target.get("execution_mode")
        if eff_mode == "direct" and patch.get("message"):
            cleaned_msg, cleaned_oled = _clean_direct_reminder(
                patch["message"],
                patch.get("oled_text") or target.get("oled_text") or "",
            )
            if cleaned_msg:
                patch["message"] = cleaned_msg
            if cleaned_oled and "oled_text" not in patch:
                patch["oled_text"] = cleaned_oled
        if arguments.get("channel"):
            ch = str(arguments["channel"]).strip().lower()
            if ch in ("both", "all", "oled+voice+telegram", "oled_and_telegram", "system+telegram"):
                ch = "both"
            if ch in ("email", "mail", "gmail"):
                ch = "email"
            if ch in ("system", "telegram", "both", "email"):
                patch["channel"] = ch
                if ch in ("telegram", "both"):
                    cid = str(arguments.get("chat_id") or registry.primary_chat_for_device(did) or "").strip()
                    if not cid:
                        return {"error": "Telegram delivery requires a valid chat_id"}
                    patch["chat_id"] = cid
                else:
                    patch["chat_id"] = "cron"
                if ch == "email":
                    email_to = str(
                        arguments.get("email_to")
                        or arguments.get("to")
                        or arguments.get("recipient")
                        or target.get("email_to")
                        or ""
                    ).strip()
                    if not store.parse_email(email_to):
                        return {"error": "channel='email' requires a valid 'email_to' address"}
                    if not await token_store.get_valid_credentials():
                        return {"error": "Email delivery needs Gmail connected to the backend."}
                    patch["email_to"] = email_to
        elif arguments.get("chat_id") is not None:
            patch["chat_id"] = str(arguments["chat_id"]).strip() or "cron"
        if arguments.get("email_to"):
            email_to = str(arguments["email_to"]).strip()
            if not store.parse_email(email_to):
                return {"error": "email_to must be a valid address"}
            patch["email_to"] = email_to
        if any(k in arguments for k in ("max_runs", "repeat_times", "repeat_count", "times")):
            runs = _parse_max_runs(arguments)
            if runs is None:
                return {"error": "max_runs must be a whole number between 1 and 1000 (0 = unlimited)"}
            patch["max_runs"] = runs

        has_kind = bool(arguments.get("kind") or arguments.get("schedule_type"))
        conflict = _schedule_conflict(arguments)
        if conflict:
            return {"error": conflict}
        if has_kind:
            patch["kind"] = _normalize_schedule_kind(arguments)
        eff_kind = patch.get("kind") or target.get("kind")

        if eff_kind == "every":
            int_val = _parse_interval_s(arguments)
            if int_val is not None:
                patch["interval_s"] = max(60, min(int_val, 30 * 86400))
        elif eff_kind == "cron":
            cron_expr = _resolve_cron_expr(arguments)
            if cron_expr:
                from services.cron_expr import validate_cron_expr
                err = validate_cron_expr(cron_expr)
                if err:
                    return {"error": f"Invalid cron_expr '{cron_expr}': {err}"}
                patch["cron_expr"] = cron_expr
        elif eff_kind == "at":
            try:
                at_epoch, at_local = _resolve_at_schedule(arguments, dev_tz)
            except ValueError as e:
                return {"error": f"Invalid one-shot time: {e}"}
            if at_epoch and at_local:
                patch["at_epoch"] = at_epoch
                patch["at_local"] = at_local

        if not patch:
            return {"error": "Provide at least one field to update (new_name, message, interval_s, at_epoch/at_local, enabled, channel)"}

        cfg, err = store.update_job(target["id"], patch, did)
        if err:
            return {"error": err}
        await notify_device_sync(did)
        updated = store.get_job(target["id"], did) or target
        receipt = _schedule_receipt(updated, len(cfg.get("jobs", [])), dev_tz)
        receipt["message"] = f"Updated job: {receipt['summary']}"
        receipt["summary"] = receipt["message"]
        return receipt

    if action in ("toggle", "enable", "disable"):
        target = _find_schedule_job(cfg, job_id, name)
        if not target:
            return {"error": f"Scheduled job not found (job_id={job_id!r}, name={name!r})"}
        if action == "enable":
            next_enabled = True
        elif action == "disable":
            next_enabled = False
        elif "enabled" in arguments:
            next_enabled = bool(arguments["enabled"])
        else:
            next_enabled = not bool(target.get("enabled", True))
        cfg, err = store.update_job(target["id"], {"enabled": next_enabled}, did)
        if err:
            return {"error": err}
        await notify_device_sync(did)
        updated = store.get_job(target["id"], did) or target
        receipt = _schedule_receipt(updated, len(cfg.get("jobs", [])), dev_tz)
        receipt["message"] = (
            f"Job '{updated.get('name', '')}' (id={target['id']}) is now "
            f"{'enabled' if next_enabled else 'disabled'}. {receipt['summary']}"
        )
        receipt["summary"] = receipt["message"]
        return receipt

    if action in ("delete", "remove", "cancel"):
        target = _find_schedule_job(cfg, job_id, name)
        if not target:
            return {"error": f"Scheduled job not found (job_id={job_id!r}, name={name!r})"}
        store.delete_job(target["id"], did)
        await notify_device_sync(did)
        return {
            "status": "success",
            "deleted_id": target["id"],
            "message": f"Scheduled job '{target.get('name', '')}' (id={target['id']}) deleted.",
        }

    return {"error": f"Unknown action '{action}'. Valid actions: create, list, update, toggle, enable, disable, delete"}

async def execute_manage_device_settings(arguments: dict) -> dict:
    did = arguments.get("device_id") or registry.get_latest_device_id()
    name = arguments.get("name") or ""
    tz = arguments.get("timezone") or ""

    if not name and not tz:
        return {"error": "Provide at least 'name' or 'timezone' to update device settings"}

    res = store.update_device_settings(
        name=name.strip() if name else "",
        timezone_iana=tz.strip() if tz else "",
        sync_interval_s=0,
        device_id=did
    )
    await notify_device_sync(did)
    return {
        "status": "success",
        "message": "Device settings updated and synchronized.",
        "device": res.get("device", {})
    }

# ---------------------------------------------------------------------------
# Tool Schemas for Registration
# ---------------------------------------------------------------------------

CUSTOM_TOOLS["update_personality"] = {
    "description": (
        "Update or customize ESPET's personality, tone, behavior rules, persona name, or apply a preset "
        "(presets available: 'default', 'robotic_pet', 'butler', 'scholar', 'minimalist'). Use whenever the user asks you "
        "to change your personality, tone, speaking style, or persona name."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "preset": {
                "type": "string",
                "enum": ["default", "robotic_pet", "butler", "scholar", "minimalist"],
                "description": "Optional personality preset name to apply"
            },
            "persona_name": {
                "type": "string",
                "description": "Optional new name for the assistant (e.g. 'Mimi', 'Jarvis')"
            },
            "personality_traits": {
                "type": "string",
                "description": "Traits to add or adjust (e.g. 'humorous and sarcastic')"
            },
            "behavior_rules": {
                "type": "string",
                "description": "Behavior or speech rules to add (e.g. 'speak in short rhyming sentences')"
            },
            "full_content": {
                "type": "string",
                "description": "Optional complete raw SOUL.md replacement content"
            }
        }
    },
    "server": "custom-backend",
    "executor": execute_update_personality
}

CUSTOM_TOOLS["update_user_profile"] = {
    "description": (
        "Update the user's profile information (name, language, timezone, preferences). "
        "Use whenever the user tells you their name, preferred language, timezone, or personal preferences."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "The user's preferred name or nickname (e.g. 'Herman')"
            },
            "language": {
                "type": "string",
                "description": "Preferred interaction language (e.g. 'English', 'Chinese')"
            },
            "timezone": {
                "type": "string",
                "description": "User IANA timezone (e.g. 'Asia/Kuala_Lumpur')"
            },
            "preferences": {
                "type": "string",
                "description": "Personal preference or habit to record (e.g. 'likes black coffee')"
            },
            "full_content": {
                "type": "string",
                "description": "Optional complete raw USER.md replacement content"
            }
        }
    },
    "server": "custom-backend",
    "executor": execute_update_user_profile
}

CUSTOM_TOOLS["manage_memory"] = {
    "description": (
        "Manage user memories and working notes. "
        "Actions: 'save' (save a new long-term memory fact/habit), 'search' (semantic search), "
        "'list' (list stored long-term memories with IDs), 'update' (correct an existing memory), "
        "'forget' (delete one memory by query or memory_id), 'clear_all' (delete all RAG memories; requires confirm=true after user confirms), "
        "'append_working_note' (add a note to on-device MEMORY.md scratchpad)."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["save", "search", "list", "update", "forget", "clear_all", "append_working_note"],
                "description": "Action to perform on memory"
            },
            "content": {
                "type": "string",
                "description": "The memory content, fact, or working note text"
            },
            "category": {
                "type": "string",
                "enum": ["fact", "preference", "routine", "event", "note"],
                "description": "Category for the memory (default: 'fact')"
            },
            "query": {
                "type": "string",
                "description": "Search query or target memory topic for 'search', 'list', 'update', or 'forget'"
            },
            "memory_id": {
                "type": "integer",
                "description": "Exact record ID for 'forget' or 'update'"
            },
            "new_content": {
                "type": "string",
                "description": "Replacement content when action is 'update'"
            },
            "confirm": {
                "type": "boolean",
                "description": "Required true after user explicitly confirms action='clear_all'"
            }
        },
        "required": ["action"]
    },
    "server": "custom-backend",
    "executor": execute_manage_memory
}

CUSTOM_TOOLS["manage_skills"] = {
    "description": (
        "Manage modular markdown skills on the assistant page (/spiffs/skills/*.md). "
        "Actions: 'create' (create new skill), 'update' (edit instructions), "
        "'toggle' (enable/disable), 'delete' (remove skill), 'list' (list skills)."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["create", "update", "toggle", "delete", "list"],
                "description": "Skill operation to perform"
            },
            "name": {
                "type": "string",
                "description": "Skill slug name (e.g. 'daily-joke', 'crypto-tracker')"
            },
            "content": {
                "type": "string",
                "description": "Markdown instructions for how the agent should execute the skill"
            },
            "enabled": {
                "type": "boolean",
                "description": "Whether the skill is enabled (default: true)"
            }
        },
        "required": ["action"]
    },
    "server": "custom-backend",
    "executor": execute_manage_skills
}

CUSTOM_TOOLS["manage_schedules"] = {
    "description": (
        "Full CRUD manager for backend-scheduled jobs (up to 500 jobs, evaluated in device timezone e.g. Asia/Kuala_Lumpur). "
        "Actions: 'create', 'list', 'update', 'toggle', 'delete'. "
        "Choose execution_mode='direct' for passive human reminders (e.g. drink water, wake up, stretch) and "
        "execution_mode='agent' when ESPET must run tools/AI (check email/calendar/weather/news, turn on/off LED, take photo)."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["create", "list", "update", "toggle", "delete"],
                "description": "Schedule action to perform"
            },
            "job_id": {
                "type": "string",
                "description": "8-char job ID (for update, toggle, or delete)"
            },
            "name": {
                "type": "string",
                "description": "Job name (max 80 chars, e.g. 'Water reminder'; also used to look up job when job_id omitted)"
            },
            "new_name": {
                "type": "string",
                "description": "New job name when renaming during 'update'"
            },
            "execution_mode": {
                "type": "string",
                "enum": ["direct", "agent"],
                "description": "'direct' = instant zero-AI OLED+voice/Telegram reminder; 'agent' = run AI loop + tools"
            },
            "schedule_type": {
                "type": "string",
                "enum": ["every", "at", "cron"],
                "description": "'every' for interval, 'at' for one-shot, 'cron' for daily/weekly clock time"
            },
            "interval_s": {
                "type": "integer",
                "description": (
                    "Interval in seconds for 'every' jobs (minimum 60, e.g. 300 for 5 minutes). "
                    "'Every 1 minute from now' means schedule_type='every' with interval_s=60 — never a one-shot."
                )
            },
            "cron_expr": {
                "type": "string",
                "description": "5-field cron expression in device timezone for 'cron' jobs (e.g. '0 8 * * 1-5')"
            },
            "daily_at": {
                "type": "string",
                "description": "Convenience 24h local time 'HH:MM' for 'cron' jobs (e.g. '08:00')"
            },
            "days_of_week": {
                "type": "string",
                "description": "Optional days for daily_at: '*', '1-5' (weekdays), '0,6' (weekends), or 'mon,wed,fri'"
            },
            "at_epoch": {
                "type": "integer",
                "description": "Unix timestamp (seconds) to fire at for 'at' jobs"
            },
            "at_local": {
                "type": "string",
                "description": "Local ISO datetime in device timezone for 'at' jobs (e.g. '2026-12-04T21:30:00', no 'Z')"
            },
            "in_seconds": {
                "type": "integer",
                "description": "Delay from now in seconds for 'at' jobs (e.g. 300 for 5 minutes from now)"
            },
            "message": {
                "type": "string",
                "description": (
                    "For execution_mode='direct': ONLY the clean reminder text to speak out loud and send to Telegram "
                    "(e.g. 'Jeff, time to visit the management office!'), NEVER prompt instructions like 'Remind user...', "
                    "'Speak out loud:', 'Display on OLED:', or 'Also send via Telegram'. "
                    "For execution_mode='agent': the AI prompt to execute (max 1000 chars)."
                )
            },
            "oled_text": {
                "type": "string",
                "description": "Short OLED screen text (max 16 chars, e.g. 'Mgmt Office') for execution_mode='direct'"
            },
            "channel": {
                "type": "string",
                "enum": ["both", "system", "telegram", "email"],
                "description": "Delivery outputs: 'both' (default: OLED + Voice AND Telegram), 'system' (OLED + Voice only), 'telegram' (Telegram only), or 'email' (send to email_to via the backend)"
            },
            "email_to": {
                "type": "string",
                "description": "Recipient address when channel='email' (Gmail must be connected to the backend)"
            },
            "max_runs": {
                "type": "integer",
                "description": "Stop after this many fires (0 = unlimited, max 1000). Use for 'remember me 10 times' / 'until 10 emails have been sent'."
            },
            "chat_id": {
                "type": "string",
                "description": "Telegram chat ID when channel='telegram'"
            },
            "enabled": {
                "type": "boolean",
                "description": "Whether job is enabled (default true on create)"
            },
            "delete_after_run": {
                "type": "boolean",
                "description": "For 'at' jobs: remove after firing (default false)"
            }
        },
        "required": ["action"]
    },
    "server": "custom-backend",
    "executor": execute_manage_schedules
}

CUSTOM_TOOLS["manage_device_settings"] = {
    "description": "Update device settings on the assistant page: device name and timezone.",
    "input_schema": {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "Device name (e.g. 'Mimi Desk')"
            },
            "timezone": {
                "type": "string",
                "description": "IANA timezone (e.g. 'Asia/Kuala_Lumpur', 'America/New_York')"
            }
        }
    },
    "server": "custom-backend",
    "executor": execute_manage_device_settings
}



