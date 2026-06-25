// Avatar lookup by friendly model name (the canonical ID used everywhere).
const aiImages = {
    'Claude': 'Claude.png',
    'ChatGPT': 'ChatGPT.png',
    'Gemini': 'Gemini.png',
    'Llama': 'Llama.png',
    'Grok': 'grok1.jpeg',
};
const FALLBACK_AVATAR = 'grok1.jpeg';
const avatarFor = (name) => aiImages[name] || FALLBACK_AVATAR;

// ---------------------------------------------------------------------------
// Council Members: render cards, edit personas, toggle active state.
// ---------------------------------------------------------------------------
class CouncilMembersUI {
    constructor() {
        this.gridContainer = document.getElementById('council-members-grid');
        this.cardTemplate = document.getElementById('council-member-card-template');
        this.members = [];

        this.modal = document.getElementById('prompt-modal');
        this.modalMemberName = document.getElementById('modal-member-name');
        this.modalMemberId = document.getElementById('modal-member-id');
        this.modalSystemPrompt = document.getElementById('modal-system-prompt');
        this.modalStatusIndicator = document.getElementById('modal-status-indicator');
        this.modalCloseButton = document.getElementById('modal-close-button');
        this.modalCancelButton = document.getElementById('modal-cancel-button');
        this.promptForm = document.getElementById('prompt-form');

        this.init();
    }

    async init() {
        await this.loadCouncilData();
        this.render();
        this.setupEventListeners();
    }

    async loadCouncilData() {
        try {
            const [modelsRes, promptsRes, defaultsRes] = await Promise.all([
                fetch('/api/models'),
                fetch('/api/prompts'),
                fetch('/api/models/defaults'),
            ]);
            if (!modelsRes.ok || !promptsRes.ok || !defaultsRes.ok) {
                throw new Error('Failed to fetch council data from API');
            }

            const models = (await modelsRes.json()).models || [];
            const currentPrompts = (await promptsRes.json()).prompts || {};
            this.defaultPrompts = (await defaultsRes.json()).defaults || {};

            // Active/order state persists client-side in localStorage.
            let persisted = {};
            const saved = localStorage.getItem('councilMembersState');
            if (saved) {
                try {
                    persisted = JSON.parse(saved).reduce((acc, m) => {
                        acc[m.id] = { isActive: m.isActive, order: m.order };
                        return acc;
                    }, {});
                } catch (e) {
                    localStorage.removeItem('councilMembersState');
                }
            }

            this.members = models.map((name, index) => {
                const state = persisted[name] || {};
                return {
                    id: name,
                    name: name,
                    systemPrompt: currentPrompts[name] !== undefined
                        ? currentPrompts[name] : this.defaultPrompts[name],
                    isActive: state.isActive !== undefined ? state.isActive : true,
                    order: state.order !== undefined ? state.order : index,
                };
            });
            this.saveState();
        } catch (error) {
            console.error('Failed to initialize council members UI:', error);
            this.gridContainer.innerHTML =
                '<p class="error">Failed to load council members. Please refresh.</p>';
            this.members = [];
        }
    }

    saveState() {
        localStorage.setItem('councilMembersState', JSON.stringify(this.members));
    }

    render() {
        this.gridContainer.innerHTML = '';
        const sorted = [...this.members].sort((a, b) =>
            a.isActive !== b.isActive ? (a.isActive ? -1 : 1) : a.order - b.order);
        sorted.forEach((member) => this.gridContainer.appendChild(this.createCard(member)));
    }

    createCard(member) {
        const card = this.cardTemplate.content.cloneNode(true).children[0];
        card.dataset.memberId = member.id;
        card.querySelector('.member-name').textContent = member.name;
        card.querySelector('.member-provider').textContent = '';
        card.querySelector('.member-prompt').textContent = member.systemPrompt;
        card.querySelector('.sprite-container').style.backgroundImage =
            `url(/static/images/${avatarFor(member.id)})`;

        const indicator = card.querySelector('.member-status-indicator');
        if (member.isActive) {
            card.classList.add('active');
            card.classList.remove('inactive');
            indicator.title = 'Active';
        } else {
            card.classList.add('inactive');
            card.classList.remove('active');
            indicator.title = 'Inactive';
        }
        return card;
    }

    setupEventListeners() {
        this.gridContainer.addEventListener('click', (e) => {
            const card = e.target.closest('.council-member-card');
            if (!card) return;
            const memberId = card.dataset.memberId;
            if (e.target.classList.contains('card-status-indicator')) {
                e.stopPropagation();
                this.toggleCardActivation(memberId);
            } else {
                this.openPromptModal(memberId);
            }
        });

        this.modalCloseButton.addEventListener('click', () => this.closePromptModal());
        this.modalCancelButton.addEventListener('click', () => this.closePromptModal());
        this.modal.addEventListener('click', (e) => {
            if (e.target === this.modal) this.closePromptModal();
        });
        this.modalStatusIndicator.addEventListener('click', () => {
            const isActive = this.modalStatusIndicator.classList.toggle('active');
            this.modalStatusIndicator.classList.toggle('inactive', !isActive);
        });
        this.promptForm.addEventListener('submit', (e) => {
            e.preventDefault();
            this.handlePromptSave();
        });
    }

    toggleCardActivation(memberId) {
        const member = this.members.find((m) => m.id === memberId);
        if (!member) return;
        member.isActive = !member.isActive;
        this.saveState();
        this.render();
    }

    openPromptModal(memberId) {
        const member = this.members.find((m) => m.id === memberId);
        if (!member) return;
        this.modalMemberId.value = member.id;
        this.modalMemberName.textContent = member.name;
        this.modalSystemPrompt.value = member.systemPrompt;
        this.modalStatusIndicator.classList.toggle('active', member.isActive);
        this.modalStatusIndicator.classList.toggle('inactive', !member.isActive);
        this.modal.classList.add('visible');
        this.modal.classList.remove('hidden');
    }

    closePromptModal() {
        this.modal.classList.remove('visible');
        setTimeout(() => {
            if (!this.modal.classList.contains('visible')) this.modal.classList.add('hidden');
        }, 300);
    }

    async handlePromptSave() {
        const memberId = this.modalMemberId.value;
        const newPrompt = this.modalSystemPrompt.value;
        const member = this.members.find((m) => m.id === memberId);
        if (!member) return this.closePromptModal();

        if (member.systemPrompt !== newPrompt) {
            try {
                const res = await fetch('/api/prompts', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ prompts: { [memberId]: newPrompt } }),
                });
                if (!res.ok) {
                    const err = await res.json().catch(() => ({}));
                    throw new Error(err.message || `HTTP ${res.status}`);
                }
                member.systemPrompt = newPrompt;
            } catch (error) {
                alert(`Error saving prompt: ${error.message}`);
                return;
            }
        }

        member.isActive = this.modalStatusIndicator.classList.contains('active');
        this.saveState();
        this.render();
        this.closePromptModal();
    }

    getActiveMembers() {
        return this.members.filter((m) => m.isActive);
    }
}

// ---------------------------------------------------------------------------
// Chat: start a discussion, stream rounds, continue, contribute.
// ---------------------------------------------------------------------------
class ChatInterface {
    constructor(councilMembersUI) {
        this.form = document.getElementById('chat-form');
        this.inputField = document.getElementById('user-input');
        this.chatContainer = document.getElementById('chat-container');
        this.councilMembersUI = councilMembersUI;
        this.currentDiscussionId = null;
        this.eventSource = null;
        this.modelMessages = {};
        this.roundsSelector = document.getElementById('rounds-selector');
        this.supportsEventSource = typeof EventSource !== 'undefined';

        this.form.addEventListener('submit', (e) => {
            e.preventDefault();
            this.handleSendMessage();
        });
        this.updateInputPlaceholder();
    }

    get rounds() {
        return parseInt(this.roundsSelector.value, 10) || 1;
    }

    async handleSendMessage() {
        const text = this.inputField.value.trim();
        if (!text) return;
        this.addMessage('user', 'You', text);
        this.inputField.value = '';

        if (this.currentDiscussionId === null) {
            await this.startNewDiscussion(text);
        } else {
            await this.contributeToDiscussion(text);
        }
    }

    async startNewDiscussion(topic) {
        const activeMembers = this.councilMembersUI.getActiveMembers();
        if (activeMembers.length === 0) {
            this.addMessage('system', 'System', 'Activate at least one council member to start.');
            return;
        }
        activeMembers.forEach((m) => this.addTypingIndicator(m.id));

        try {
            const res = await fetch('/api/discussions', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ topic, active_models: activeMembers.map((m) => m.id) }),
            });
            const data = await res.json();
            if (!res.ok || data.status !== 'success') {
                throw new Error(data.message || `HTTP ${res.status}`);
            }
            this.currentDiscussionId = data.discussion_id;
            this.updateInputPlaceholder();

            if (this.supportsEventSource) {
                this.connectToStream(this.currentDiscussionId);
            } else {
                await this.runRoundNonStreaming('continue');
            }
        } catch (error) {
            this.removeAllTypingIndicators();
            this.addMessage('system', 'Error', error.message);
        }
    }

    connectToStream(discussionId) {
        if (this.eventSource) this.eventSource.close();
        this.eventSource = new EventSource(
            `/api/discussions/${discussionId}/stream?rounds=${this.rounds}`);
        this.modelMessages = {};

        this.eventSource.addEventListener('stream_start', (e) => {
            const data = JSON.parse(e.data);
            this.addMessage('system', 'System',
                `Discussion started — ${data.rounds_requested} round(s).`);
        });
        this.eventSource.addEventListener('model_start', (e) => {
            const { model } = JSON.parse(e.data);
            this.removeTypingIndicator(model);
            this.modelMessages[model] = this.createStreamingMessage(model);
        });
        this.eventSource.addEventListener('model_update', (e) => {
            const { model, chunk } = JSON.parse(e.data);
            this.appendToStreamingMessage(model, chunk);
        });
        this.eventSource.addEventListener('model_complete', (e) => {
            const { model, response } = JSON.parse(e.data);
            this.completeStreamingMessage(model, response);
        });
        this.eventSource.addEventListener('stream_complete', (e) => {
            const data = JSON.parse(e.data);
            this.addMessage('system', 'System', `Round(s) complete (${data.rounds} total).`);
            this.closeStream();
            this.addContinueButton();
        });
        this.eventSource.addEventListener('stream_error', (e) => {
            this.addMessage('system', 'Error', JSON.parse(e.data).error);
            this.closeStream();
        });
        this.eventSource.onerror = () => {
            this.addMessage('system', 'System', 'Connection error. Please try again.');
            this.closeStream();
        };
    }

    closeStream() {
        if (this.eventSource) {
            this.eventSource.close();
            this.eventSource = null;
        }
        this.removeAllTypingIndicators();
    }

    async continueDiscussion() {
        if (!this.currentDiscussionId) return;
        const btn = document.getElementById('continue-discussion-btn');
        if (btn) btn.remove();
        this.councilMembersUI.getActiveMembers().forEach((m) => this.addTypingIndicator(m.id));

        if (this.supportsEventSource) {
            this.connectToStream(this.currentDiscussionId);
        } else {
            await this.runRoundNonStreaming('continue');
            this.addContinueButton();
        }
    }

    async contributeToDiscussion(message) {
        this.councilMembersUI.getActiveMembers().forEach((m) => this.addTypingIndicator(m.id));
        await this.runRoundNonStreaming('contribute', message);
        this.addContinueButton();
    }

    async runRoundNonStreaming(kind, message) {
        const url = `/api/discussions/${this.currentDiscussionId}/${kind}`;
        const body = kind === 'contribute' ? { contribution: message } : {};
        try {
            const res = await fetch(url, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            });
            const data = await res.json();
            this.removeAllTypingIndicators();
            if (!res.ok || data.status !== 'success') {
                throw new Error(data.message || `HTTP ${res.status}`);
            }
            this.displayRound(data.results);
        } catch (error) {
            this.removeAllTypingIndicators();
            this.addMessage('system', 'Error', error.message);
        }
    }

    displayRound(responses) {
        if (!responses) return;
        Object.entries(responses).forEach(([name, content]) =>
            this.addMessage('ai', name, content));
    }

    // --- streaming message rendering --------------------------------------
    createStreamingMessage(modelName) {
        const container = document.createElement('div');
        container.className = 'message ai';
        container.dataset.model = modelName;

        const avatar = document.createElement('div');
        avatar.className = 'w-8 h-8 rounded-full bg-gray-600 mr-2 inline-block align-top ai-avatar';
        avatar.style.backgroundImage = `url(/static/images/${avatarFor(modelName)})`;
        avatar.style.backgroundSize = 'cover';
        avatar.style.backgroundPosition = 'center';
        avatar.title = modelName;

        const wrapper = document.createElement('div');
        wrapper.className = 'inline-block';
        const author = document.createElement('div');
        author.className = 'author text-green-400 block text-sm';
        author.textContent = modelName;
        const content = document.createElement('div');
        content.className = 'content streaming bg-gray-700 rounded-lg px-3 py-2 max-w-[80%]';
        const cursor = document.createElement('span');
        cursor.className = 'cursor';
        cursor.textContent = '|';
        content.appendChild(cursor);

        wrapper.appendChild(author);
        wrapper.appendChild(content);
        container.appendChild(avatar);
        container.appendChild(wrapper);
        this.chatContainer.appendChild(container);
        this.chatContainer.scrollTop = this.chatContainer.scrollHeight;
        return container;
    }

    appendToStreamingMessage(modelName, chunk) {
        const el = this.modelMessages[modelName];
        if (!el) return;
        const content = el.querySelector('.content');
        const cursor = content.querySelector('.cursor');
        if (cursor) content.removeChild(cursor);
        content.appendChild(document.createTextNode(chunk));
        const newCursor = document.createElement('span');
        newCursor.className = 'cursor';
        newCursor.textContent = '|';
        content.appendChild(newCursor);
        this.chatContainer.scrollTop = this.chatContainer.scrollHeight;
    }

    completeStreamingMessage(modelName, fullResponse) {
        const el = this.modelMessages[modelName];
        if (!el) return;
        const content = el.querySelector('.content');
        content.classList.remove('streaming');
        content.textContent = fullResponse;
        this.chatContainer.scrollTop = this.chatContainer.scrollHeight;
    }

    // --- typing indicators ------------------------------------------------
    addTypingIndicator(modelName) {
        const container = document.createElement('div');
        container.className = 'message typing-container';
        container.dataset.model = modelName;
        const author = document.createElement('div');
        author.className = 'author';
        author.textContent = modelName;
        const indicator = document.createElement('div');
        indicator.className = 'typing-indicator';
        indicator.innerHTML = '<span></span><span></span><span></span>';
        container.appendChild(author);
        container.appendChild(indicator);
        this.chatContainer.appendChild(container);
        this.chatContainer.scrollTop = this.chatContainer.scrollHeight;
    }

    removeTypingIndicator(modelName) {
        this.chatContainer
            .querySelectorAll(`.typing-container[data-model="${modelName}"]`)
            .forEach((el) => el.remove());
    }

    removeAllTypingIndicators() {
        this.chatContainer.querySelectorAll('.typing-container').forEach((el) => el.remove());
    }

    // --- generic messages -------------------------------------------------
    addMessage(type, author, content) {
        const messageElement = document.createElement('div');
        messageElement.classList.add('chat-message', `message-${type}`);
        const authorElement = document.createElement('span');
        authorElement.classList.add('font-semibold');
        const contentElement = document.createElement('span');
        contentElement.textContent = content;

        if (type === 'user') {
            messageElement.classList.add('text-right', 'mb-2');
            authorElement.classList.add('text-blue-400');
            authorElement.textContent = `${author}: `;
            messageElement.appendChild(contentElement);
            messageElement.appendChild(authorElement);
        } else if (type === 'ai') {
            messageElement.classList.add('text-left', 'mb-4');
            const avatar = document.createElement('div');
            avatar.classList.add('w-8', 'h-8', 'rounded-full', 'bg-gray-600', 'mr-2',
                'inline-block', 'align-top', 'ai-avatar');
            avatar.style.backgroundImage = `url(/static/images/${avatarFor(author)})`;
            avatar.style.backgroundSize = 'cover';
            avatar.style.backgroundPosition = 'center';
            avatar.title = author;
            const wrapper = document.createElement('div');
            wrapper.classList.add('inline-block', 'bg-gray-700', 'rounded-lg', 'px-3', 'py-2',
                'max-w-[80%]');
            authorElement.classList.add('text-green-400', 'block', 'text-sm');
            authorElement.textContent = author;
            contentElement.classList.add('text-gray-200');
            wrapper.appendChild(authorElement);
            wrapper.appendChild(contentElement);
            messageElement.appendChild(avatar);
            messageElement.appendChild(wrapper);
        } else {
            messageElement.classList.add('text-center', 'text-gray-500', 'text-sm', 'my-2');
            authorElement.textContent = `[${author}]`;
            messageElement.appendChild(authorElement);
            messageElement.appendChild(document.createTextNode(' '));
            messageElement.appendChild(contentElement);
        }

        this.chatContainer.appendChild(messageElement);
        this.chatContainer.scrollTop = this.chatContainer.scrollHeight;
    }

    updateInputPlaceholder() {
        this.inputField.placeholder = this.currentDiscussionId === null
            ? 'Start a new discussion by typing your topic here...'
            : 'Type your message to continue the discussion...';
    }

    addContinueButton() {
        if (document.getElementById('continue-discussion-btn')) return;
        const wrap = document.createElement('div');
        wrap.className = 'flex flex-col items-center my-4';
        const info = document.createElement('div');
        info.className = 'text-sm text-gray-400 mb-2 text-center';
        info.textContent = `${this.rounds} round(s) will be generated next`;
        const btn = document.createElement('button');
        btn.id = 'continue-discussion-btn';
        btn.className = 'bg-indigo-600 hover:bg-indigo-700 text-white py-2 px-4 rounded-lg ' +
            'transition-colors focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500';
        btn.textContent = 'Continue Discussion';
        btn.addEventListener('click', () => this.continueDiscussion());
        wrap.appendChild(info);
        wrap.appendChild(btn);
        this.chatContainer.appendChild(wrap);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const councilMembersUI = new CouncilMembersUI();
    new ChatInterface(councilMembersUI);
});
