/* Wiki AI Chat Widget
 * Depends on wiki-config.js being loaded first (via customHead.html).
 * If WIKI_CONFIG.chatApiUrl is not set, the chat button is hidden.
 */
(function () {
    'use strict';

    var chatApiUrl = (window.WIKI_CONFIG && window.WIKI_CONFIG.chatApiUrl) || '';
    var BROWSER_URL = window.location.origin;

    // Hide chat UI if no API URL is configured
    if (!chatApiUrl) {
        document.addEventListener('DOMContentLoaded', function () {
            var toggle = document.getElementById('wiki-ai-toggle');
            var panel = document.getElementById('wiki-ai-panel');
            if (toggle) toggle.style.display = 'none';
            if (panel) panel.style.display = 'none';
        });
        return;
    }

    var API_ENDPOINT = chatApiUrl.replace(/\/$/, '') + '/chat';

    var panel, input, messages, toggleBtn, sendBtn;
    var currentES = null;
    var isOpen = false;

    function init() {
        panel = document.getElementById('wiki-ai-panel');
        input = document.getElementById('wiki-ai-input');
        messages = document.getElementById('wiki-ai-messages');
        toggleBtn = document.getElementById('wiki-ai-toggle');
        sendBtn = document.getElementById('wiki-ai-send');
        if (!panel) return;
    }

    function toggle() {
        isOpen = !isOpen;
        panel.classList.toggle('wiki-ai-open', isOpen);
        toggleBtn.classList.toggle('wiki-ai-toggle-active', isOpen);
        if (isOpen) {
            setTimeout(function () { input.focus(); }, 150);
        }
    }

    function send() {
        var q = input.value.trim();
        if (!q || input.disabled) return;

        appendMessage('user', escapeHtml(q));
        input.value = '';
        input.disabled = true;
        sendBtn.disabled = true;

        var thinkingEl = appendThinking();

        var url = API_ENDPOINT + '?q=' + encodeURIComponent(q) + '&browser_url=' + encodeURIComponent(BROWSER_URL);

        if (currentES) { currentES.close(); currentES = null; }

        var assistantEl = null;
        var sourcesRendered = false;

        currentES = new EventSource(url);

        currentES.onmessage = function (e) {
            var data;
            try { data = JSON.parse(e.data); } catch (_) { return; }

            if (data.type === 'sources' && data.sources && data.sources.length > 0) {
                if (thinkingEl) { thinkingEl.remove(); thinkingEl = null; }
                if (!sourcesRendered) {
                    sourcesRendered = true;
                    renderSources(data.sources);
                }
                assistantEl = appendMessage('assistant', '');
            }

            if (data.type === 'token') {
                if (thinkingEl) { thinkingEl.remove(); thinkingEl = null; }
                if (!assistantEl) { assistantEl = appendMessage('assistant', ''); }
                assistantEl.innerHTML += renderInlineMarkdown(escapeHtml(data.text));
                scrollToBottom();
            }

            if (data.type === 'done') {
                currentES.close(); currentES = null;
                input.disabled = false;
                sendBtn.disabled = false;
                input.focus();
            }

            if (data.type === 'error') {
                if (thinkingEl) { thinkingEl.remove(); thinkingEl = null; }
                appendMessage('error', 'Error: ' + escapeHtml(data.message || 'unknown error'));
                currentES.close(); currentES = null;
                input.disabled = false;
                sendBtn.disabled = false;
            }
        };

        currentES.onerror = function () {
            if (thinkingEl) { thinkingEl.remove(); thinkingEl = null; }
            if (!assistantEl) {
                appendMessage('error', 'Could not connect to the AI service. Please try again later.');
            }
            currentES.close(); currentES = null;
            input.disabled = false;
            sendBtn.disabled = false;
        };
    }

    function appendMessage(role, html) {
        var wrap = document.createElement('div');
        wrap.className = 'wiki-ai-msg wiki-ai-msg-' + role;
        var bubble = document.createElement('div');
        bubble.className = 'wiki-ai-bubble';
        bubble.innerHTML = html;
        wrap.appendChild(bubble);
        messages.appendChild(wrap);
        scrollToBottom();
        return bubble;
    }

    function appendThinking() {
        var wrap = document.createElement('div');
        wrap.className = 'wiki-ai-msg wiki-ai-msg-thinking';
        wrap.innerHTML = '<div class="wiki-ai-dots"><span></span><span></span><span></span></div>';
        messages.appendChild(wrap);
        scrollToBottom();
        return wrap;
    }

    function renderSources(sources) {
        var wrap = document.createElement('div');
        wrap.className = 'wiki-ai-sources';
        var label = document.createElement('div');
        label.className = 'wiki-ai-sources-label';
        label.textContent = 'Sources:';
        wrap.appendChild(label);
        sources.forEach(function (s) {
            var a = document.createElement('a');
            a.href = s.url;
            a.target = '_blank';
            a.rel = 'noopener';
            a.className = 'wiki-ai-source-link';
            a.textContent = s.title;
            wrap.appendChild(a);
        });
        messages.appendChild(wrap);
        scrollToBottom();
    }

    function scrollToBottom() {
        messages.scrollTop = messages.scrollHeight;
    }

    function escapeHtml(str) {
        return str
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    /* minimal inline markdown: **bold**, *italic*, `code`, [text](url) */
    function renderInlineMarkdown(html) {
        return html
            .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
            .replace(/\*(.+?)\*/g, '<em>$1</em>')
            .replace(/`(.+?)`/g, '<code>$1</code>')
            .replace(/\[(.+?)\]\((https?:\/\/.+?)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
            .replace(/\n/g, '<br>');
    }

    window.wikiAIChat = { toggle: toggle, send: send };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
