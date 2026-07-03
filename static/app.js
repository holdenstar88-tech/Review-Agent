class ReviewAgentApp {
    constructor() {
        this.apiBaseUrl = 'http://localhost:9900/api';
        this.currentMode = 'quick';
        this.sessionId = this.generateSessionId();
        this.isStreaming = false;
        this.currentChatHistory = [];
        this.theme = localStorage.getItem('review_agent_theme') || 'light';
        this.historySearchTimer = null;

        this.initializeElements();
        this.bindEvents();
        this.applyTheme();
        this.updateUI();
        this.refreshChatSessions();
    }

    initializeElements() {
        this.newChatBtn = document.getElementById('newChatBtn');
        this.reviewBtn = document.getElementById('aiOpsSidebarBtn');
        this.messageInput = document.getElementById('messageInput');
        this.sendButton = document.getElementById('sendButton');
        this.toolsBtn = document.getElementById('toolsBtn');
        this.toolsMenu = document.getElementById('toolsMenu');
        this.uploadFileItem = document.getElementById('uploadFileItem');
        this.fileInput = document.getElementById('fileInput');
        this.modeSelectorBtn = document.getElementById('modeSelectorBtn');
        this.modeDropdown = document.getElementById('modeDropdown');
        this.currentModeText = document.getElementById('currentModeText');
        this.chatMessages = document.getElementById('chatMessages');
        this.welcomeGreeting = document.getElementById('welcomeGreeting');
        this.loadingOverlay = document.getElementById('loadingOverlay');
        this.themeToggleBtn = document.getElementById('themeToggleBtn');
        this.chatHistoryList = document.getElementById('chatHistoryList');
        this.historySearchInput = document.getElementById('historySearchInput');
    }

    bindEvents() {
        this.newChatBtn?.addEventListener('click', () => this.newChat());
        this.reviewBtn?.addEventListener('click', () => this.triggerReview());
        this.themeToggleBtn?.addEventListener('click', () => this.toggleTheme());
        this.historySearchInput?.addEventListener('input', () => this.scheduleHistorySearch());
        this.sendButton?.addEventListener('click', () => this.sendMessage());
        this.messageInput?.addEventListener('keydown', (event) => {
            if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                this.sendMessage();
            }
        });

        this.toolsBtn?.addEventListener('click', (event) => {
            event.stopPropagation();
            this.toolsBtn.closest('.tools-btn-wrapper')?.classList.toggle('active');
        });
        this.uploadFileItem?.addEventListener('click', () => {
            this.fileInput?.click();
            this.toolsBtn?.closest('.tools-btn-wrapper')?.classList.remove('active');
        });
        this.fileInput?.addEventListener('change', (event) => this.handleFileSelect(event));

        this.modeSelectorBtn?.addEventListener('click', (event) => {
            event.stopPropagation();
            this.modeSelectorBtn.closest('.mode-selector-wrapper')?.classList.toggle('active');
        });
        document.querySelectorAll('.dropdown-item').forEach((item) => {
            item.addEventListener('click', () => {
                this.currentMode = item.dataset.mode || 'quick';
                document.querySelectorAll('.dropdown-item').forEach((node) => node.classList.remove('active'));
                item.classList.add('active');
                this.modeSelectorBtn?.closest('.mode-selector-wrapper')?.classList.remove('active');
                this.updateUI();
            });
        });
        document.addEventListener('click', () => {
            this.toolsBtn?.closest('.tools-btn-wrapper')?.classList.remove('active');
            this.modeSelectorBtn?.closest('.mode-selector-wrapper')?.classList.remove('active');
        });
    }

    generateSessionId() {
        return `session_${Math.random().toString(36).slice(2, 10)}_${Date.now()}`;
    }

    applyTheme() {
        document.body.dataset.theme = this.theme;
        this.themeToggleBtn?.setAttribute('aria-label', this.theme === 'dark' ? '切换到亮色模式' : '切换到暗色模式');
        this.themeToggleBtn?.setAttribute('title', this.theme === 'dark' ? '切换到亮色模式' : '切换到暗色模式');
    }

    toggleTheme() {
        this.theme = this.theme === 'dark' ? 'light' : 'dark';
        localStorage.setItem('review_agent_theme', this.theme);
        this.applyTheme();
    }

    updateUI() {
        if (this.messageInput) {
            this.messageInput.disabled = this.isStreaming;
            this.messageInput.placeholder = '向 Review Agent 提问';
        }
        if (this.sendButton) {
            this.sendButton.disabled = this.isStreaming;
        }
        if (this.currentModeText) {
            this.currentModeText.textContent = this.currentMode === 'stream' ? '流式' : '快速';
        }
    }

    newChat() {
        if (this.isStreaming) return;
        this.sessionId = this.generateSessionId();
        this.currentChatHistory = [];
        if (this.chatMessages) this.chatMessages.innerHTML = '';
        if (this.messageInput) this.messageInput.value = '';
        this.welcomeGreeting?.classList.remove('hidden');
        this.refreshChatSessions();
    }

    async sendMessage() {
        const message = this.messageInput?.value.trim() || '';
        if (!message || this.isStreaming) return;

        this.addMessage('user', message);
        if (this.messageInput) this.messageInput.value = '';
        this.isStreaming = true;
        this.updateUI();

        const loading = this.addLoadingMessage('处理中...');
        try {
            if (this.currentMode === 'stream') {
                await this.sendStreamMessage(message, loading);
            } else {
                await this.sendQuickMessage(message, loading);
            }
        } catch (error) {
            this.updateMessage(loading, `请求失败：${error.message}`);
        } finally {
            this.isStreaming = false;
            this.updateUI();
            this.refreshChatSessions();
        }
    }

    async sendQuickMessage(message, loadingElement) {
        const response = await fetch(`${this.apiBaseUrl}/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ Id: this.sessionId, Question: message }),
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const payload = await response.json();
        const answer = payload?.data?.answer || payload?.data?.errorMessage || '没有返回内容。';
        this.updateMessage(loadingElement, answer);
    }

    async sendStreamMessage(message, loadingElement) {
        const response = await fetch(`${this.apiBaseUrl}/chat_stream`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
            body: JSON.stringify({ Id: this.sessionId, Question: message }),
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        await this.consumeSse(response, loadingElement);
    }

    async triggerReview() {
        if (this.isStreaming) return;
        const question = this.messageInput?.value.trim() || '请帮我分析这个问题';
        if (this.messageInput) this.messageInput.value = '';

        this.addMessage('user', question);
        this.isStreaming = true;
        this.updateUI();
        const loading = this.addLoadingMessage('Review Agent 处理中...');

        try {
            const response = await fetch(`${this.apiBaseUrl}/review`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ session_id: this.sessionId, question }),
            });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            await this.consumeSse(response, loading);
        } catch (error) {
            this.updateMessage(loading, `请求失败：${error.message}`);
        } finally {
            this.isStreaming = false;
            this.updateUI();
            this.refreshChatSessions();
        }
    }

    scheduleHistorySearch() {
        clearTimeout(this.historySearchTimer);
        this.historySearchTimer = setTimeout(() => this.refreshChatSessions(), 250);
    }

    async refreshChatSessions() {
        if (!this.chatHistoryList) return;
        const query = this.historySearchInput?.value.trim() || '';
        try {
            const response = await fetch(`${this.apiBaseUrl}/chat/sessions?q=${encodeURIComponent(query)}&limit=50`);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const payload = await response.json();
            const sessions = payload?.data?.sessions || [];
            this.renderChatSessions(sessions);
        } catch (error) {
            this.chatHistoryList.innerHTML = `<div class="history-empty">历史对话暂不可用</div>`;
        }
    }

    renderChatSessions(sessions) {
        if (!this.chatHistoryList) return;
        if (!sessions.length) {
            this.chatHistoryList.innerHTML = `<div class="history-empty">暂无历史对话</div>`;
            return;
        }

        this.chatHistoryList.innerHTML = '';
        sessions.forEach((session) => {
            const item = document.createElement('button');
            item.type = 'button';
            item.className = `history-item ${session.id === this.sessionId ? 'active' : ''}`;
            item.innerHTML = `
                <div class="history-item-content">
                    <div class="history-item-title">${this.escapeHtml(session.title || '新对话')}</div>
                    <div class="history-item-time">${this.formatHistoryTime(session.updated_at)}</div>
                </div>
            `;
            item.addEventListener('click', () => this.loadSession(session.id));
            this.chatHistoryList.appendChild(item);
        });
    }

    async loadSession(sessionId) {
        if (!sessionId || this.isStreaming) return;
        try {
            const response = await fetch(`${this.apiBaseUrl}/chat/session/${encodeURIComponent(sessionId)}`);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const payload = await response.json();
            const history = payload?.history || [];
            this.sessionId = sessionId;
            this.currentChatHistory = [];
            if (this.chatMessages) this.chatMessages.innerHTML = '';
            history.forEach((message) => {
                this.addMessage(message.role === 'user' ? 'user' : 'assistant', message.content || '');
            });
            if (!history.length) {
                this.welcomeGreeting?.classList.remove('hidden');
            }
            this.refreshChatSessions();
        } catch (error) {
            this.addMessage('assistant', `加载历史对话失败：${error.message}`);
        }
    }

    formatHistoryTime(value) {
        if (!value) return '';
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return '';
        return date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
    }

    async consumeSse(response, loadingElement) {
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        let content = '';

        const handleMessage = (message) => {
            if (message.type === 'content') {
                content += message.data || '';
            } else if (message.type === 'plan') {
                const steps = Array.isArray(message.plan) ? message.plan : [];
                content += `\n\n## 执行计划\n${steps.map((step, index) => `${index + 1}. ${this.stripLeadingNumber(step)}`).join('\n') || message.message || ''}`;
            } else if (message.type === 'analysis') {
                content += `\n\n## 问题分析\n${message.data || message.analysis || ''}`;
            } else if (message.type === 'solution_plan') {
                const steps = Array.isArray(message.data) ? message.data : (message.solution_plan || []);
                content += `\n\n## 解决方案\n${steps.map((step, index) => `${index + 1}. ${this.stripLeadingNumber(step)}`).join('\n')}`;
            } else if (message.type === 'step_complete') {
                content += `\n\n- ${message.message || '步骤完成'}：${message.current_step || ''}`;
            } else if (message.type === 'status') {
                content += `\n\n${message.message || ''}`;
            } else if (message.type === 'report') {
                content += `\n\n${message.summary || message.report || ''}`;
            } else if (message.type === 'complete' || message.type === 'done') {
                const finalAnswer = message.data?.answer || message.answer || message.summary || message.report || '';
                if (!content && finalAnswer) {
                    content += finalAnswer;
                } else if ((message.summary || message.report) && finalAnswer) {
                    content += `\n\n${finalAnswer}`;
                }
            } else if (message.type === 'error') {
                throw new Error(message.data || message.message || '请求失败');
            }
            this.updateMessage(loadingElement, content.trim() || '处理中...');
        };

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const chunks = buffer.split(/\r?\n\r?\n/);
            buffer = chunks.pop() || '';

            for (const chunk of chunks) {
                const dataLines = chunk
                    .split(/\r?\n/)
                    .map((line) => line.trimEnd())
                    .filter((line) => line.startsWith('data:'))
                    .map((line) => line.slice(5).trim());

                for (const dataLine of dataLines) {
                    if (!dataLine) continue;
                    handleMessage(JSON.parse(dataLine));
                }
            }
        }

        if (buffer.trim()) {
            const dataLines = buffer
                .split(/\r?\n/)
                .map((line) => line.trimEnd())
                .filter((line) => line.startsWith('data:'))
                .map((line) => line.slice(5).trim());

            for (const dataLine of dataLines) {
                if (!dataLine) continue;
                handleMessage(JSON.parse(dataLine));
            }
        }

        this.updateMessage(loadingElement, content.trim() || '处理中...');
    }

    async handleFileSelect(event) {
        const file = event.target.files?.[0];
        if (!file) return;

        this.showUploadOverlay(true, file.name);
        try {
            const formData = new FormData();
            formData.append('file', file);
            const response = await fetch(`${this.apiBaseUrl}/upload`, {
                method: 'POST',
                body: formData,
            });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            this.addMessage('assistant', `文件 ${file.name} 上传成功。`);
        } catch (error) {
            this.addMessage('assistant', `上传失败：${error.message}`);
        } finally {
            this.showUploadOverlay(false);
            event.target.value = '';
        }
    }

    addMessage(type, content) {
        this.welcomeGreeting?.classList.add('hidden');
        const message = document.createElement('div');
        message.className = `message ${type === 'user' ? 'user' : 'assistant'}`;
        message.innerHTML = `
            <div class="message-avatar">${type === 'user' ? 'U' : 'R'}</div>
            <div class="message-content-wrapper">
                <div class="message-content"></div>
            </div>
        `;
        this.chatMessages?.appendChild(message);
        this.updateMessage(message, content);
        this.currentChatHistory.push({ type, content, timestamp: new Date().toISOString() });
        return message;
    }

    addLoadingMessage(content) {
        const message = this.addMessage('assistant', content);
        message.querySelector('.message-content')?.classList.add('loading-message-content');
        return message;
    }

    updateMessage(messageElement, content) {
        const contentElement = messageElement?.querySelector('.message-content');
        if (!contentElement) return;
        contentElement.classList.remove('loading-message-content');
        contentElement.innerHTML = this.renderMarkdown(content);
        this.highlightCodeBlocks(contentElement);
        this.scrollToBottom();
    }

    renderMarkdown(content) {
        if (!content) return '';
        if (typeof marked === 'undefined') return this.escapeHtml(content);
        try {
            return marked.parse(content);
        } catch {
            return this.escapeHtml(content);
        }
    }

    stripLeadingNumber(step) {
        return String(step || '').replace(/^\s*(?:\d+[\.\、\)]\s*)+/, '').trim();
    }

    highlightCodeBlocks(container) {
        if (typeof hljs === 'undefined') return;
        container.querySelectorAll('pre code').forEach((block) => hljs.highlightElement(block));
    }

    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    scrollToBottom() {
        if (this.chatMessages) {
            this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
        }
    }

    showUploadOverlay(show, fileName = '') {
        if (!this.loadingOverlay) return;
        this.loadingOverlay.style.display = show ? 'flex' : 'none';
        const loadingText = this.loadingOverlay.querySelector('.loading-text');
        const loadingSubtext = this.loadingOverlay.querySelector('.loading-subtext');
        if (loadingText) loadingText.textContent = show ? '正在上传文件...' : '';
        if (loadingSubtext) loadingSubtext.textContent = fileName ? `文件：${fileName}` : '';
    }
}

document.addEventListener('DOMContentLoaded', () => {
    new ReviewAgentApp();
});
