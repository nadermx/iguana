"""/chat/: the owner talks to the Claude Code instance that runs the site (docs/chat-agent.md).

Superusers only. The agent can change code, deploy and read every booking, so the gate is the strongest account
type there is, not `is_staff` (which the bar and door accounts never have, but which a future manager might).

Nothing here waits on Claude. A message becomes a queued `Turn`, `manage.py chat_worker` runs it, and the page
polls every two seconds, because gunicorn has three sync workers and a held-open request would take a third of
the checkout's capacity for as long as the agent works.
"""

import json
import logging

from django.contrib.auth.decorators import user_passes_test
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from assistant import files as chat_files
from assistant.models import Conversation, Turn
from assistant.runner import MAX_RETRIES, looks_like_sign_in_code
from sales.i18n import lang_from_request, tr

log = logging.getLogger(__name__)

MAX_PROMPT = 20000
MAX_FILES = 20


def is_owner(user):
    return user.is_active and user.is_superuser


def _owner_json(view):
    """JSON endpoints answer 403 rather than redirect: a fetch() that follows a redirect to a login form reads
    an HTML page as JSON and fails without saying why."""
    def wrapped(request, *args, **kwargs):
        if not is_owner(request.user):
            return JsonResponse({'error': 'Not allowed'}, status=403)
        return view(request, *args, **kwargs)
    wrapped.__name__ = view.__name__
    return wrapped


def _turn(turn):
    return {
        'id': turn.pk,
        'prompt': turn.prompt,
        'status': turn.status,
        'reply': turn.reply,
        'activity': turn.activity,
        'error': turn.error,
        'cost': str(turn.cost_usd) if turn.cost_usd is not None else None,
        'created': turn.created_at.isoformat(),
        'finished': turn.finished,
        'notice': turn.notice if turn.status == Turn.QUEUED else '',
        'attempts': turn.attempts,
        'retry_at': turn.retry_at.isoformat() if turn.retry_at else None,
        'sign_in_url': turn.sign_in_url if turn.status == Turn.QUEUED and turn.notice == 'signed_out' else '',
    }


@user_passes_test(is_owner, login_url='/admin/login/')
@require_GET
def chat(request):
    lang = lang_from_request(request)
    # Every conversation, never the newest N: an older one dropped off the picker is a conversation the owner
    # can no longer open (owner, 2026-10-28: keep the old conversations).
    conversations = list(Conversation.objects.all())
    current = None
    if request.GET.get('c'):
        current = get_object_or_404(Conversation, pk=request.GET['c']) if request.GET['c'].isdigit() else None
        if current is None:
            raise Http404
    elif not request.GET.get('new') and conversations:
        current = conversations[0]
    turns = [_turn(t) for t in current.turns.all()] if current else []
    busy = Turn.objects.filter(status__in=(Turn.QUEUED, Turn.RUNNING)).exclude(conversation=current).exists()
    strings = {key: tr(lang, text) for key, text in {
        'queued': 'Waiting for the agent…',
        'running': 'Working…',
        'stopped': 'Stopped.',
        'failed': 'Failed',
        'stop': 'Stop',
        'steps': '{0} steps',
        'send_failed': 'Could not send. Check the connection and try again.',
        'files': 'Attached: {0}',
        'uploading': 'Uploading, {0}% done. Keep this page open.',
        'last_error': 'Last error: {0}',
        'notice_retry': 'That attempt hit an error, so the agent is trying again by itself (retry {0} of {1}). It will check what was already done and fix the cause if it can.',
        'notice_signed_out': "The club's Claude account is signed out on the server, so the agent cannot work. To sign it back in: open the link below, sign in to Claude as hello@iguanacomedy.com and press Authorize. Claude then shows a code: copy it and send it here as a message, straight away, because it expires after a few minutes. This message then runs by itself.",
        'sign_in': 'Sign in to Claude',
        'sign_in_then': 'After you press Authorize, Claude shows a code. Copy it, come back to this page, paste it in the message box below and press Send.',
        'paste_code': 'Paste the code Claude showed you here, then press Send',
        'sign_in_wait': 'Preparing a sign-in link, it appears here within a minute…',
        'notice_limit': "The club's Claude plan has reached its usage limit. This message runs by itself when the limit resets, around {0}.",
    }.items()}
    return render(request, 'embed/chat.html', {
        'lang': lang,
        'conversations': conversations,
        'current': current,
        'busy_elsewhere': busy,
        'bootstrap': {'conversation': current.pk if current else None, 'turns': turns, 'strings': strings,
                      'max_retries': MAX_RETRIES},
    })


@_owner_json
@require_POST
def send(request):
    """JSON, or multipart when files are attached. Attachments are saved to CHAT_FILES_DIR/chat/<conversation>/
    and their paths appended to the prompt, so the agent reads them where they are."""
    if request.content_type == 'multipart/form-data':
        body, uploads = request.POST, request.FILES.getlist('files')
    else:
        try:
            body = json.loads(request.body or b'{}')
        except ValueError:
            return JsonResponse({'error': 'Invalid request'}, status=400)
        uploads = []
    prompt = str(body.get('prompt') or '').strip()
    if not prompt and not uploads:
        return JsonResponse({'error': 'Write a message first'}, status=400)
    if len(uploads) > MAX_FILES:
        return JsonResponse({'error': 'Attach at most 20 files at a time'}, status=400)
    if uploads and chat_files.low_on_disk():
        log.critical('chat: refusing attachments, the disk is nearly full')
        return JsonResponse({'error': 'The server is short of space. Try again later.'}, status=507)
    if len(prompt) > MAX_PROMPT:
        return JsonResponse({'error': 'That message is too long'}, status=400)
    if body.get('conversation'):
        conversation = get_object_or_404(Conversation, pk=body['conversation'])
    else:
        title = prompt or ', '.join(u.name for u in uploads)
        conversation = Conversation.objects.create(title=' '.join(title.split())[:120], created_by=request.user)
    busy = conversation.turns.filter(status__in=(Turn.QUEUED, Turn.RUNNING))
    # While signed out, the sign-in code may go into a conversation whose message is waiting for it.
    signing_in = looks_like_sign_in_code(prompt) and not uploads and not busy.exclude(notice='signed_out').exists()
    if busy.exists() and not signing_in:
        return JsonResponse({'error': 'Wait for the current reply to finish, or stop it'}, status=409)
    if uploads:
        saved = chat_files.store(uploads, 'chat', conversation.pk)
        prompt = (prompt + '\n\n' if prompt else '') + 'Attached files:\n' + chat_files.describe(saved)
    turn = Turn.objects.create(conversation=conversation, prompt=prompt, created_by=request.user)
    conversation.save(update_fields=['updated_at'])
    return JsonResponse({'conversation': conversation.pk, 'turn': _turn(turn)})


@_owner_json
@require_GET
def turns(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id)
    return JsonResponse({'turns': [_turn(t) for t in conversation.turns.all()]})


@_owner_json
@require_POST
def stop(request, turn_id):
    turn = get_object_or_404(Turn, pk=turn_id)
    if turn.status == Turn.QUEUED:
        Turn.objects.filter(pk=turn.pk, status=Turn.QUEUED).update(status=Turn.STOPPED, stop_requested=True,
                                                                         finished_at=timezone.now())
    elif turn.status == Turn.RUNNING:
        Turn.objects.filter(pk=turn.pk).update(stop_requested=True)
    return JsonResponse({'ok': True})
