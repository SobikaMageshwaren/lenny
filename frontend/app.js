// Global State Management
let state = {
    sessions: [],
    currentSessionId: null,
    settings: {},
    artifacts: {}, // Stores extracted artifacts by ID: { id, title, type, code }
    activeArtifactId: null,
    isStreaming: false
};

// Initialize Markdown-IT
const md = window.markdownit({
    html: true, // Allow HTML widgets
    linkify: true,
    typographer: true
});

// Configure markdown target="_blank" links
const defaultRender = md.renderer.rules.link_open || function(tokens, idx, options, env, self) {
    return self.renderToken(tokens, idx, options);
};
md.renderer.rules.link_open = function(tokens, idx, options, env, self) {
    tokens[idx].attrSet('target', '_blank');
    tokens[idx].attrSet('rel', 'noopener noreferrer');
    return defaultRender(tokens, idx, options, env, self);
};

// DOM Elements
const sessionsList = document.getElementById("sessions-list");
const chatMessages = document.getElementById("chat-messages");
const chatInput = document.getElementById("chat-input");
const chatForm = document.getElementById("chat-form");
const welcomeScreen = document.getElementById("welcome-screen");
const currentChatTitle = document.getElementById("current-chat-title");
const newChatBtn = document.getElementById("new-chat-btn");
const toggleArtifactsBtn = document.getElementById("toggle-artifacts-btn");

// Workspace (Right Panel) Elements
const artifactWorkspace = document.getElementById("artifact-workspace");
const artifactTitle = document.getElementById("artifact-title");
const artifactType = document.getElementById("artifact-type");
const artifactIframe = document.getElementById("artifact-iframe");
const artifactPreviewMd = document.getElementById("artifact-preview-md");
const artifactCodeBlock = document.getElementById("artifact-code-block");
const tabPreviewBtn = document.getElementById("tab-preview-btn");
const tabCodeBtn = document.getElementById("tab-code-btn");
const panelPreview = document.getElementById("panel-preview");
const panelCode = document.getElementById("panel-code");
const closeWorkspaceBtn = document.getElementById("close-workspace-btn");

// Settings Elements
const settingsToggle = document.getElementById("settings-toggle");
const settingsDrawer = document.getElementById("settings-drawer");
const providerSelect = document.getElementById("provider-select");
const modelInput = document.getElementById("model-input");
const saveSettingsBtn = document.getElementById("save-settings-btn");
const engineStatus = document.getElementById("engine-status");

// ON LOAD
document.addEventListener("DOMContentLoaded", () => {
    initApp();
    setupEventListeners();
});

async function initApp() {
    await loadSettings();
    await loadSessions();
    
    // Auto-create a session if none exist
    if (state.sessions.length === 0) {
        await startNewChat();
    } else {
        // Load the most recent session
        await selectSession(state.sessions[0].id);
    }
}

function setupEventListeners() {
    // New Chat Button
    newChatBtn.addEventListener("click", startNewChat);
    
    // Form Submit
    chatForm.addEventListener("submit", (e) => {
        e.preventDefault();
        handleSendMessage();
    });
    
    // Auto-resize textarea
    chatInput.addEventListener("input", () => {
        chatInput.style.height = "auto";
        chatInput.style.height = (chatInput.scrollHeight - 10) + "px";
    });
    
    // Enter to Send, Shift+Enter for new line
    chatInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            chatForm.requestSubmit();
        }
    });
    
    // Suggestion Chips
    document.querySelectorAll(".chip").forEach(chip => {
        chip.addEventListener("click", () => {
            chatInput.value = chip.getAttribute("data-prompt");
            chatInput.focus();
            chatInput.style.height = "auto";
            chatInput.style.height = (chatInput.scrollHeight - 10) + "px";
        });
    });
    
    // Settings Drawer Toggle
    settingsToggle.addEventListener("click", () => {
        settingsToggle.classList.toggle("open");
        settingsDrawer.classList.toggle("open");
    });
    
    // Provider Select Change
    providerSelect.addEventListener("change", () => {
        updateModelInputPlaceholder();
    });
    
    // Save Settings
    saveSettingsBtn.addEventListener("click", saveSettings);
    
    // Artifact Tabs
    tabPreviewBtn.addEventListener("click", () => setActiveTab("preview"));
    tabCodeBtn.addEventListener("click", () => setActiveTab("code"));
    
    // Close Workspace
    closeWorkspaceBtn.addEventListener("click", hideWorkspace);
    
    // Toggle Workspace header button
    toggleArtifactsBtn.addEventListener("click", () => {
        if (artifactWorkspace.style.display === "none") {
            showWorkspace();
        } else {
            hideWorkspace();
        }
    });
}

// SETTINGS MANAGEMENT
async function loadSettings() {
    try {
        const res = await fetch("/api/settings");
        state.settings = await res.json();
        
        providerSelect.value = state.settings.provider;
        updateModelInputPlaceholder();
        
        // Setup autocomplete datalist for local Ollama models
        let datalist = document.getElementById("ollama-models-list");
        if (!datalist) {
            datalist = document.createElement("datalist");
            datalist.id = "ollama-models-list";
            document.body.appendChild(datalist);
        }
        datalist.innerHTML = "";
        
        if (state.settings.available_ollama_models && state.settings.available_ollama_models.length > 0) {
            state.settings.available_ollama_models.forEach(model => {
                const option = document.createElement("option");
                option.value = model;
                datalist.appendChild(option);
            });
            modelInput.setAttribute("list", "ollama-models-list");
            
            // Auto-correct llama3 to first available local model if llama3 is missing
            if (state.settings.provider === "ollama" && 
                (state.settings.ollama_model === "llama3" || !state.settings.ollama_model) && 
                !state.settings.available_ollama_models.includes("llama3") && 
                !state.settings.available_ollama_models.includes("llama3:latest")) {
                
                modelInput.value = state.settings.available_ollama_models[0];
            }
        }
        
        // Show status
        engineStatus.textContent = "Active (" + state.settings.provider.toUpperCase() + ")";
        engineStatus.className = "status-indicator active";
    } catch (e) {
        console.error("Failed to load settings", e);
        engineStatus.textContent = "Offline";
        engineStatus.className = "status-indicator";
    }
}

function updateModelInputPlaceholder() {
    const provider = providerSelect.value;
    const modelGroup = document.getElementById("model-group");
    
    modelGroup.style.display = "block";
    
    if (provider === "ollama") {
        modelInput.value = state.settings.ollama_model || "llama3";
        modelInput.placeholder = "e.g. llama3, mistral, phi3";
    } else if (provider === "openai") {
        modelInput.value = state.settings.openai_model || "gpt-4o-mini";
        modelInput.placeholder = "e.g. gpt-4o-mini, gpt-4";
    } else if (provider === "gemini") {
        modelInput.value = state.settings.gemini_model || "gemini-1.5-flash";
        modelInput.placeholder = "e.g. gemini-1.5-flash";
    } else if (provider === "anthropic") {
        modelInput.value = state.settings.anthropic_model || "claude-3-5-sonnet-20240620";
        modelInput.placeholder = "e.g. claude-3-5-sonnet-20240620";
    }
}

async function saveSettings() {
    const provider = providerSelect.value;
    const model = modelInput.value.strip ? modelInput.value.strip() : modelInput.value.trim();
    
    const payload = { provider };
    if (provider === "ollama") payload.ollama_model = model;
    if (provider === "openai") payload.openai_model = model;
    if (provider === "gemini") payload.gemini_model = model;
    if (provider === "anthropic") payload.anthropic_model = model;
    
    try {
        saveSettingsBtn.textContent = "Saving...";
        saveSettingsBtn.disabled = true;
        
        const res = await fetch("/api/settings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        
        const data = await res.json();
        if (data.status === "success") {
            state.settings = data.settings;
            engineStatus.textContent = "Active (" + provider.toUpperCase() + ")";
            engineStatus.className = "status-indicator active";
            alert("Configuration updated successfully!");
        }
    } catch (e) {
        console.error("Save settings failed", e);
        alert("Failed to update configuration.");
    } finally {
        saveSettingsBtn.textContent = "Save Config";
        saveSettingsBtn.disabled = false;
    }
}

// SESSION MANAGEMENT
async function loadSessions() {
    try {
        const res = await fetch("/api/sessions");
        state.sessions = await res.json();
        renderSessions();
    } catch (e) {
        console.error("Failed to load sessions", e);
        sessionsList.innerHTML = `<div class="error-placeholder">Error loading chat history</div>`;
    }
}

function renderSessions() {
    if (state.sessions.length === 0) {
        sessionsList.innerHTML = `<div class="empty-placeholder">No conversations yet</div>`;
        return;
    }
    
    sessionsList.innerHTML = "";
    state.sessions.forEach(sess => {
        const item = document.createElement("div");
        item.className = `session-item ${sess.id === state.currentSessionId ? 'active' : ''}`;
        item.setAttribute("data-id", sess.id);
        
        item.innerHTML = `
            <div class="session-title-wrapper">
                <i data-lucide="message-square"></i>
                <span title="${sess.title}">${sess.title}</span>
            </div>
            <button class="btn-delete-session" title="Delete conversation">
                <i data-lucide="trash-2"></i>
            </button>
        `;
        
        // Select session on click
        item.querySelector(".session-title-wrapper").addEventListener("click", () => {
            selectSession(sess.id);
        });
        
        // Delete session on click
        item.querySelector(".btn-delete-session").addEventListener("click", (e) => {
            e.stopPropagation();
            if (confirm("Are you sure you want to delete this conversation?")) {
                deleteSession(sess.id);
            }
        });
        
        sessionsList.appendChild(item);
    });
    
    lucide.createIcons();
}

async function startNewChat() {
    try {
        const res = await fetch("/api/sessions", {
            method: "POST",
            headers: { "Content-Type": "application/json" }
        });
        const session = await res.json();
        
        state.sessions.unshift(session);
        renderSessions();
        await selectSession(session.id);
    } catch (e) {
        console.error("Failed to start new chat", e);
    }
}

async function selectSession(sessionId) {
    state.currentSessionId = sessionId;
    
    // Update active class in sidebar
    document.querySelectorAll(".session-item").forEach(item => {
        if (item.getAttribute("data-id") === sessionId) {
            item.classList.add("active");
        } else {
            item.classList.remove("active");
        }
    });
    
    // Clear workspace
    hideWorkspace();
    state.artifacts = {};
    state.activeArtifactId = null;
    
    // Load messages
    await loadMessages(sessionId);
}

async function deleteSession(sessionId) {
    try {
        await fetch(`/api/sessions/${sessionId}`, { method: "DELETE" });
        state.sessions = state.sessions.filter(s => s.id !== sessionId);
        renderSessions();
        
        if (state.currentSessionId === sessionId) {
            if (state.sessions.length > 0) {
                await selectSession(state.sessions[0].id);
            } else {
                await startNewChat();
            }
        }
    } catch (e) {
        console.error("Delete session failed", e);
    }
}

// MESSAGE RENDERING & APIS
async function loadMessages(sessionId) {
    try {
        chatMessages.innerHTML = `<div class="loading-placeholder">Loading messages...</div>`;
        
        const res = await fetch(`/api/sessions/${sessionId}/messages`);
        const messages = await res.json();
        
        chatMessages.innerHTML = "";
        
        if (messages.length === 0) {
            // Render welcome greeting
            chatMessages.appendChild(welcomeScreen);
            welcomeScreen.style.display = "flex";
            currentChatTitle.textContent = "New Conversation";
            return;
        }
        
        welcomeScreen.style.display = "none";
        
        // Find session title
        const currentSess = state.sessions.find(s => s.id === sessionId);
        currentChatTitle.textContent = currentSess ? currentSess.title : "Lenny's Growth Q&A";
        
        messages.forEach(msg => {
            appendMessageBubble(msg.role, msg.content);
        });
        
        scrollToBottom();
    } catch (e) {
        console.error("Load messages failed", e);
        chatMessages.innerHTML = `<div class="error-placeholder">Failed to load chat history.</div>`;
    }
}

function appendMessageBubble(role, content) {
    welcomeScreen.style.display = "none";
    
    const bubble = document.createElement("div");
    bubble.className = `message-bubble ${role}`;
    
    const meta = document.createElement("div");
    meta.className = "message-meta";
    meta.textContent = role === "user" ? "You" : "Lenny Growth Assistant";
    
    const body = document.createElement("div");
    body.className = "message-body";
    
    // Extract artifacts and clean the content
    const { cleanText, artifacts } = extractArtifacts(content);
    
    // Save found artifacts to state
    artifacts.forEach(art => {
        state.artifacts[art.id] = art;
        toggleArtifactsBtn.style.display = "flex";
    });
    
    // Render markdown
    body.innerHTML = md.render(cleanText);
    
    bubble.appendChild(meta);
    bubble.appendChild(body);
    chatMessages.appendChild(bubble);
    
    // Highlight inline code segments using Prism
    body.querySelectorAll("pre code").forEach(block => {
        Prism.highlightElement(block);
    });
    
    // Add event listeners to active artifact widget cards
    body.querySelectorAll(".chat-artifact-widget").forEach(widget => {
        const id = widget.getAttribute("data-artifact-id");
        if (id) {
            widget.addEventListener("click", () => openArtifact(id));
        }
    });
    
    lucide.createIcons();
    return body;
}

// ARTIFACT EXTRACTION ENGINE (Claude-like Artifacts parser)
function extractArtifacts(rawText) {
    const artifacts = [];
    let cleanText = rawText;
    
    // 1. Process complete artifacts
    // Matches: <antigravity-artifact id="ID" title="TITLE" type="TYPE">CODE</antigravity-artifact>
    const completeRegex = /<antigravity-artifact\s+id="([^"]+)"\s+title="([^"]+)"\s+type="([^"]+)">([\s\S]*?)<\/antigravity-artifact>/g;
    let match;
    
    while ((match = completeRegex.exec(rawText)) !== null) {
        const [fullTag, id, title, type, code] = match;
        artifacts.push({ id, title, type, code: code.trim() });
        
        // Build a sleek, premium widget block that takes the place of the artifact tag in the chat thread
        const widgetHtml = `
        <div class="chat-artifact-widget" data-artifact-id="${id}" style="cursor: pointer;">
            <div class="artifact-widget-info">
                <div class="artifact-widget-icon">
                    <i data-lucide="${type === 'html' ? 'layout' : type === 'svg' ? 'image' : 'file-text'}"></i>
                </div>
                <div class="artifact-widget-text">
                    <div class="artifact-widget-title">${title}</div>
                    <div class="artifact-widget-meta">${type.toUpperCase()} Component in Workspace</div>
                </div>
            </div>
            <button class="btn-open-artifact">
                <i data-lucide="external-link"></i> View Workspace
            </button>
        </div>`;
        cleanText = cleanText.replace(fullTag, widgetHtml);
    }
    
    // 2. Process incomplete artifacts (for streaming)
    // Hides the code block during output generation
    const incompleteRegex = /<antigravity-artifact\s+id="([^"]+)"\s+title="([^"]+)"\s+type="([^"]+)">([\s\S]*?)$/;
    const incMatch = cleanText.match(incompleteRegex);
    if (incMatch) {
        const [fullMatch, id, title, type, partialCode] = incMatch;
        const streamingWidget = `
        <div class="chat-artifact-widget loading" style="border-color: rgba(16, 185, 129, 0.4); background: rgba(16,185,129,0.03);">
            <div class="artifact-widget-info">
                <div class="pulse-dot"></div>
                <div class="artifact-widget-text">
                    <div class="artifact-widget-title" style="color: var(--primary); font-weight: 500;">Generating: ${title}...</div>
                    <div class="artifact-widget-meta">Streaming workspace components to right panel...</div>
                </div>
            </div>
        </div>`;
        cleanText = cleanText.replace(fullMatch, streamingWidget);
    }
    
    return { cleanText, artifacts };
}

// SEND MESSAGE & STREAM FLOW
async function handleSendMessage() {
    if (state.isStreaming) return;
    
    const text = chatInput.value.strip ? chatInput.value.strip() : chatInput.value.trim();
    if (!text) return;
    
    // Clear input field and resize it back to default
    chatInput.value = "";
    chatInput.style.height = "auto";
    
    // Append User Message
    appendMessageBubble("user", text);
    scrollToBottom();
    
    state.isStreaming = true;
    
    // Append Typing Indicator
    const typingIndicator = document.createElement("div");
    typingIndicator.className = "typing-indicator";
    typingIndicator.innerHTML = "<span></span><span></span><span></span>";
    chatMessages.appendChild(typingIndicator);
    scrollToBottom();
    
    // Prepare Placeholder Assistant Bubble
    let assistantBubbleBody = null;
    let accumulatedReply = "";
    
    try {
        const response = await fetch(`/api/sessions/${state.currentSessionId}/chat`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ message: text, stream: true })
        });
        
        // Remove typing indicator
        if (typingIndicator.parentNode) {
            typingIndicator.parentNode.removeChild(typingIndicator);
        }
        
        if (!response.ok) {
            const errText = await response.text();
            appendMessageBubble("assistant", `Error: ${response.status} - ${errText}`);
            state.isStreaming = false;
            return;
        }
        
        // Read Chunk Stream
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let done = false;
        
        // Create actual bubble for Assistant content stream
        const bubble = document.createElement("div");
        bubble.className = "message-bubble assistant";
        bubble.innerHTML = `
            <div class="message-meta">Lenny Growth Assistant</div>
            <div class="message-body"></div>
        `;
        chatMessages.appendChild(bubble);
        assistantBubbleBody = bubble.querySelector(".message-body");
        
        // Loop chunks
        while (!done) {
            const { value, done: readerDone } = await reader.read();
            done = readerDone;
            
            if (value) {
                const chunk = decoder.decode(value, { stream: true });
                accumulatedReply += chunk;
                
                // Parse layout variables and artifacts
                const { cleanText, artifacts } = extractArtifacts(accumulatedReply);
                
                // Update workspace live if an artifact is being generated or completed
                artifacts.forEach(art => {
                    const isNew = !state.artifacts[art.id] || state.artifacts[art.id].code !== art.code;
                    state.artifacts[art.id] = art;
                    toggleArtifactsBtn.style.display = "flex";
                    
                    // Live load to workspace if it is the first/newest artifact
                    if (isNew) {
                        loadArtifactToWorkspace(art);
                    }
                });
                
                // Also check if there's an incomplete artifact being generated, update the workspace
                const incompleteRegex = /<antigravity-artifact\s+id="([^"]+)"\s+title="([^"]+)"\s+type="([^"]+)">([\s\S]*?)$/;
                const incMatch = accumulatedReply.match(incompleteRegex);
                if (incMatch) {
                    const [_, id, title, type, partialCode] = incMatch;
                    const partialArt = { id, title, type, code: partialCode.trim() };
                    state.artifacts[id] = partialArt;
                    toggleArtifactsBtn.style.display = "flex";
                    
                    // Keep updating preview block
                    loadArtifactToWorkspace(partialArt, true); // true for partial/streaming render
                }
                
                // Render markdown inside chat bubble body
                assistantBubbleBody.innerHTML = md.render(cleanText);
                
                // Handle click listeners on newly rendered widget buttons
                assistantBubbleBody.querySelectorAll(".chat-artifact-widget").forEach(widget => {
                    const id = widget.getAttribute("data-artifact-id");
                    if (id) {
                        widget.addEventListener("click", () => openArtifact(id));
                    }
                });
                
                scrollToBottom();
            }
        }
        
        // End of stream - trigger final Prism highlights
        assistantBubbleBody.querySelectorAll("pre code").forEach(block => {
            Prism.highlightElement(block);
        });
        lucide.createIcons();
        
        // Refresh session list to update active titles (since title changes from "New Conversation" to prompt snippet)
        await loadSessions();
        
    } catch (e) {
        console.error("Chat communication failed", e);
        if (typingIndicator.parentNode) {
            typingIndicator.parentNode.removeChild(typingIndicator);
        }
        appendMessageBubble("assistant", `Error communicating with model: ${e.message}`);
    } finally {
        state.isStreaming = false;
    }
}

// ARTIFACT WORKSPACE CONTROLLER
function openArtifact(id) {
    const art = state.artifacts[id];
    if (!art) return;
    
    state.activeArtifactId = id;
    loadArtifactToWorkspace(art);
    showWorkspace();
}

function loadArtifactToWorkspace(art, isPartial = false) {
    artifactTitle.textContent = art.title;
    artifactType.textContent = art.type;
    
    // Set code tab text
    artifactCodeBlock.textContent = art.code;
    // Set appropriate class for syntax highlighting
    artifactCodeBlock.className = `language-${art.type === 'html' ? 'markup' : art.type}`;
    if (!isPartial) {
        Prism.highlightElement(artifactCodeBlock);
    }
    
    // Render Preview
    if (art.type === "html") {
        artifactIframe.style.display = "block";
        artifactPreviewMd.style.display = "none";
        
        // We write using a clean Blob URL to enable sandbox execution safely
        try {
            const blob = new Blob([art.code], { type: "text/html" });
            const blobUrl = URL.createObjectURL(blob);
            artifactIframe.src = blobUrl;
        } catch (e) {
            // Fallback to srcdoc if blob creation fails
            artifactIframe.srcdoc = art.code;
        }
    } else if (art.type === "svg") {
        artifactIframe.style.display = "block";
        artifactPreviewMd.style.display = "none";
        
        // Wrap SVG code inside standard HTML base to display beautifully in iframe
        const svgHtml = `<!DOCTYPE html><html><head><style>
            body { margin: 0; display: flex; align-items: center; justify-content: center; height: 100vh; background: #0f172a; overflow: hidden; }
            svg { max-width: 95%; max-height: 95%; }
        </style></head><body>${art.code}</body></html>`;
        artifactIframe.srcdoc = svgHtml;
    } else if (art.type === "markdown") {
        artifactIframe.style.display = "none";
        artifactPreviewMd.style.display = "block";
        artifactPreviewMd.innerHTML = md.render(art.code);
    } else {
        // Plain text / JavaScript preview
        artifactIframe.style.display = "none";
        artifactPreviewMd.style.display = "block";
        artifactPreviewMd.innerHTML = `<pre style="color:var(--text-primary); font-family:var(--font-mono); font-size:0.875rem;"><code>${escapeHtml(art.code)}</code></pre>`;
    }
}

function setActiveTab(tab) {
    if (tab === "preview") {
        tabPreviewBtn.classList.add("active");
        tabCodeBtn.classList.remove("active");
        panelPreview.classList.add("active");
        panelCode.classList.remove("active");
    } else {
        tabPreviewBtn.classList.remove("active");
        tabCodeBtn.classList.add("active");
        panelPreview.classList.remove("active");
        panelCode.classList.add("active");
        
        // Trigger highlight refresh just in case
        Prism.highlightElement(artifactCodeBlock);
    }
}

function showWorkspace() {
    artifactWorkspace.style.display = "flex";
    // Adjust splitting sizes if on wider screen
    if (window.innerWidth > 1024) {
        document.documentElement.style.setProperty('--workspace-width', '50%');
    }
    lucide.createIcons();
}

function hideWorkspace() {
    artifactWorkspace.style.display = "none";
    document.documentElement.style.setProperty('--workspace-width', '0%');
}

// UTILITIES
function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function escapeHtml(text) {
    return text
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}
