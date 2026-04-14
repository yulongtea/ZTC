// ===================================
// 智护长伴 - 完整应用逻辑
// v2.3: 修复 SSE 可靠性、音频播放、设备状态
// ===================================

// API 配置
const API_BASE = '/api';
let sessionId = 'default_' + Date.now();

// 状态管理
const state = {
    sseConnection: null,
    lastEventId: 0,
    lastAssistantText: null,
    healthRecords: [],
    emergencyContacts: [],
    isSpeaking: false,
    audioUnlocked: false   // 浏览器音频上下文是否已解锁
};

// ===================================
// 初始化
// ===================================
document.addEventListener('DOMContentLoaded', () => {
    console.log('智护长伴启动...');
    unlockAudioOnInteraction();
    loadDeviceStatus();
    initSSEConnection();
    loadHealthData();
    loadEmergencyContacts();
    addWelcomeMessage();
});

// ===================================
// 浏览器音频解锁（解决 autoplay 限制）
// ===================================
function unlockAudioOnInteraction() {
    if (state.audioUnlocked) return;

    function unlock() {
        // 创建一个静音 Audio 并播放，解锁浏览器音频上下文
        try {
            const silent = new Audio('data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=');
            silent.play().then(() => {
                state.audioUnlocked = true;
                console.log('Audio context unlocked');
            }).catch(() => {});
        } catch {}
        document.removeEventListener('click', unlock);
        document.removeEventListener('touchstart', unlock);
        document.removeEventListener('keydown', unlock);
    }

    document.addEventListener('click', unlock);
    document.addEventListener('touchstart', unlock);
    document.addEventListener('keydown', unlock);
}

// ===================================
// SSE 连接 - 实时事件推送（唯一数据通道）
// ===================================
function initSSEConnection() {
    // 关闭旧连接
    if (state.sseConnection) {
        try { state.sseConnection.close(); } catch {}
        state.sseConnection = null;
    }

    try {
        const eventSource = new EventSource(`${API_BASE}/events/stream`);

        eventSource.onopen = () => {
            console.log('SSE连接已建立');
            updateStatus('system', 'online');
        };

        eventSource.onmessage = (e) => {
            try {
                const envelope = JSON.parse(e.data);
                state.lastEventId = Math.max(state.lastEventId, envelope.id || 0);
                const payload = envelope.payload || envelope;
                handleServerEvent(payload);
            } catch (error) {
                console.error('事件解析错误:', error);
            }
        };

        eventSource.onerror = (e) => {
            console.warn('SSE连接错误，5秒后重连');
            // 关闭当前连接
            try { eventSource.close(); } catch {}
            state.sseConnection = null;
            setTimeout(initSSEConnection, 5000);
        };

        state.sseConnection = eventSource;
    } catch (error) {
        console.error('SSE初始化失败:', error);
        setTimeout(pollEvents, 5000);
    }
}

function handleServerEvent(event) {
    console.log('收到服务器事件:', event.type, event.data || '');

    switch (event.type) {
        case 'emergency_alert':
            handleEmergencyAlert(event.data);
            break;
        case 'care_reminder':
            handleCareReminder(event.data);
            break;
        case 'conversation':
            handleConversationEvent(event.data);
            break;
        case 'tool_executed':
            handleToolExecuted(event.data);
            break;
        case 'video_event':
            handleVideoEvent(event.data);
            break;
        default:
            console.log('未知事件类型:', event.type);
    }

    // 更新事件日志
    addEventLog(event);
}

function pollEvents() {
    fetch(`${API_BASE}/events/poll?since=${state.lastEventId}`)
        .then(response => response.json())
        .then(({ events, latest }) => {
            if (!Array.isArray(events)) return;
            if (typeof latest === 'number') state.lastEventId = Math.max(state.lastEventId, latest);
            events.forEach(envelope => {
                state.lastEventId = Math.max(state.lastEventId, envelope.id || 0);
                const payload = envelope.payload || envelope;
                handleServerEvent(payload);
            });
        })
        .catch(error => console.error('轮询失败:', error));
}

// ===================================
// 事件处理
// ===================================
function handleEmergencyAlert(data) {
    showNotification('紧急警报', data.message || '检测到紧急情况！', 'emergency');

    if ('Notification' in window && Notification.permission === 'granted') {
        new Notification('智护长伴 - 紧急警报', {
            body: data.message,
            icon: '/static/icon-192.png',
            tag: 'emergency',
            requireInteraction: true
        });
    }
}

function handleCareReminder(data) {
    showNotification('关怀提醒', data.message || '该起来活动活动了', 'info');
    appendAssistantMessage(data.message);

    // 优先使用后端 TTS 音频，否则使用浏览器 speechSynthesis
    if (data.audio_b64) {
        playBase64Audio(data.audio_b64);
    } else if (data.message) {
        speakText(data.message);
    }
}

function handleConversationEvent(data) {
    if (data.user_input) {
        appendUserMessage(data.user_input);
        updateStatus('mic', 'idle');
    }

    if (data.response) {
        state.lastAssistantText = data.response;
        appendAssistantMessage(data.response);
    }

    // TTS 音频播放：优先后端 TTS，否则浏览器 speechSynthesis
    if (data.audio_b64) {
        playBase64Audio(data.audio_b64);
    } else if (data.response) {
        speakText(data.response);
    }

    if (data.tool_used) {
        showActionFeedback(`工具已执行: ${data.tool_used}`);
        syncSmartHomeCardByTool(data.tool_used, data.user_input || '', null);
    }
}

function handleToolExecuted(data) {
    showActionFeedback(`已执行: ${data.tool}`);
    syncSmartHomeCardByTool(data.tool, '', data.args || null);
}

function handleVideoEvent(data) {
    if (data.action === 'fall_detected') {
        updateStatus('camera', 'danger');
    } else {
        updateStatus('camera', 'active');
    }
}

// ===================================
// 对话显示（追加式，不是覆盖式）
// ===================================
function appendUserMessage(text) {
    const container = document.getElementById('conversation-container');
    if (!container) return;

    const div = document.createElement('div');
    div.className = 'user-message';
    div.innerHTML = `<div class="message-label">您说：</div><div class="message-content">${escapeHtml(text)}</div>`;
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
}

function appendAssistantMessage(text) {
    const container = document.getElementById('conversation-container');
    if (!container) return;

    const div = document.createElement('div');
    div.className = 'assistant-message';
    div.innerHTML = `
        <div class="message-label">助手：</div>
        <div class="message-content">${escapeHtml(text)}</div>
    `;
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
}

function addWelcomeMessage() {
    appendAssistantMessage('爷爷/奶奶，您好！我是智护长伴。请直接对着我说话，我会帮助您。');
}

function escapeHtml(str) {
    const d = document.createElement('div');
    d.textContent = str;
    return d.innerHTML;
}

// ===================================
// 音频播放
// ===================================
function playBase64Audio(b64) {
    if (!b64) return;
    try {
        const binaryStr = atob(b64);
        const bytes = new Uint8Array(binaryStr.length);
        for (let i = 0; i < binaryStr.length; i++) {
            bytes[i] = binaryStr.charCodeAt(i);
        }
        const blob = new Blob([bytes], { type: 'audio/wav' });
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);

        state.isSpeaking = true;
        updateStatus('ai', 'speaking');

        audio.onended = () => {
            state.isSpeaking = false;
            updateStatus('ai', 'online');
            URL.revokeObjectURL(url);
        };
        audio.onerror = (e) => {
            console.error('Audio playback error, falling back to speechSynthesis');
            state.isSpeaking = false;
            updateStatus('ai', 'online');
            URL.revokeObjectURL(url);
            // 回退到浏览器 TTS
            if (state.lastAssistantText) {
                speakText(state.lastAssistantText);
            }
        };
        audio.play().catch((err) => {
            console.warn('Autoplay blocked, falling back to speechSynthesis:', err.name);
            state.isSpeaking = false;
            updateStatus('ai', 'online');
            URL.revokeObjectURL(url);
            if (state.lastAssistantText) {
                speakText(state.lastAssistantText);
            }
        });
    } catch (error) {
        console.error('Audio decode error:', error);
        state.isSpeaking = false;
        updateStatus('ai', 'online');
        if (state.lastAssistantText) {
            speakText(state.lastAssistantText);
        }
    }
}

// ===================================
// 事件日志
// ===================================
function addEventLog(event) {
    const eventList = document.getElementById('event-list');
    if (!eventList) return;

    const time = new Date().toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit'
    });

    const eventItem = document.createElement('div');
    eventItem.className = 'event-item';

    let eventText = '';
    switch (event.type) {
        case 'emergency_alert':
            eventText = `${event.data.message || '紧急警报'}`;
            break;
        case 'care_reminder':
            eventText = `${event.data.message || '关怀提醒'}`;
            break;
        case 'conversation':
            eventText = `对话: ${event.data.user_input || ''}`;
            break;
        case 'tool_executed':
            eventText = `工具: ${event.data.tool}`;
            break;
        default:
            eventText = `${event.type}`;
    }

    eventItem.innerHTML = `
        <span class="event-time">${time}</span>
        <span class="event-text">${eventText}</span>
    `;

    eventList.insertBefore(eventItem, eventList.firstChild);

    // 只保留最近20条
    while (eventList.children.length > 20) {
        eventList.removeChild(eventList.lastChild);
    }
}

// ===================================
// 状态更新
// ===================================
function updateStatus(component, status) {
    const map = {
        mic: { id: 'mic-status', labels: { idle: '监听中', listening: '聆听中', processing: '处理中', error: '错误' } },
        ai:  { id: 'ai-status',  labels: { online: '在线', speaking: '播放中', processing: '思考中', offline: '离线' } }
    };
    const cfg = map[component];
    if (!cfg) return;
    const label = cfg.labels[status];
    if (label) setText(cfg.id, label);
}

// ===================================
// 通知
// ===================================
function showNotification(title, message, type = 'info') {
    if ('Notification' in window && Notification.permission === 'default') {
        Notification.requestPermission();
    }

    if ('Notification' in window && Notification.permission === 'granted') {
        new Notification(title, {
            body: message,
            icon: '/static/icon-192.png',
            tag: type
        });
    }

    showToast(`${title}：${message}`, type);
}

function speakText(text) {
    if (!('speechSynthesis' in window)) {
        showToast('当前浏览器不支持语音播报', 'error');
        return;
    }
    try {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = 'zh-CN';
        utter.rate = 1.0;
        utter.pitch = 1.0;
        utter.onstart = () => {
            state.isSpeaking = true;
            updateStatus('ai', 'speaking');
        };
        utter.onend = () => {
            state.isSpeaking = false;
            updateStatus('ai', 'online');
        };
        utter.onerror = () => {
            state.isSpeaking = false;
            updateStatus('ai', 'online');
        };
        window.speechSynthesis.speak(utter);
    } catch {
        state.isSpeaking = false;
        updateStatus('ai', 'online');
    }
}

// ===================================
// 智能家居控制
// ===================================
function handleSmartHomeControl(event) {
    const button = event.currentTarget;
    const device = button.dataset.device;
    const location = button.dataset.location;

    button.classList.toggle('active');

    const statusElement = button.querySelector('.control-status');
    let newStatus = '开';
    let action = '打开';

    if (button.classList.contains('active')) {
        newStatus = '开';
        action = '打开';
    } else {
        newStatus = '关';
        action = '关闭';
    }

    if (device === 'light') {
        statusElement.textContent = newStatus;
        showActionFeedback(`${action}了${location}的灯`);
    } else if (device === 'ac') {
        statusElement.textContent = '26°C';
        showActionFeedback(`空调已调至26度`);
    } else if (device === 'curtain') {
        statusElement.textContent = newStatus;
        showActionFeedback(`${action}了窗帘`);
    } else if (device === 'tv') {
        statusElement.textContent = newStatus;
        showActionFeedback(`${action}了电视`);
    } else if (device === 'music') {
        statusElement.textContent = newStatus;
        showActionFeedback(`${action}了音乐`);
    }

    sendDeviceControl(device, location, action);
}

async function sendDeviceControl(device, location, action) {
    try {
        await fetch(`${API_BASE}/smart-home/control`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ device, location, action })
        });
    } catch (error) {
        console.error('发送设备控制失败:', error);
    }
}

function showActionFeedback(message) {
    const feedback = document.getElementById('action-feedback');
    const feedbackText = document.getElementById('feedback-text');

    if (feedback && feedbackText) {
        feedbackText.textContent = message;
        feedback.style.display = 'flex';
        setTimeout(() => { feedback.style.display = 'none'; }, 3000);
    }
}

// ===================================
// 设备状态检测（带超时）
// ===================================
async function loadDeviceStatus() {
    const timeoutMs = 8000;
    let settled = false;

    // 超时保底：如果 API 太慢，将 "检测中..." 改为 "加载中..."
    const fallbackTimer = setTimeout(() => {
        if (!settled) {
            ['camera-status', 'mic-status', 'tts-status', 'asr-status', 'ai-status'].forEach(id => {
                const el = document.getElementById(id);
                if (el && el.textContent.includes('检测中')) {
                    el.textContent = '加载中...';
                }
            });
        }
    }, 5000);

    try {
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

        const resp = await fetch(`${API_BASE}/devices/status`, { signal: controller.signal });
        clearTimeout(timeoutId);

        settled = true;
        clearTimeout(fallbackTimer);

        const { devices } = await resp.json();

        // 摄像头
        const cam = devices.camera || {};
        setText('camera-status', cam.available ? '正常' : '不可用');
        setCardState('camera-status', cam.available);

        // 麦克风
        const mic = devices.microphone || {};
        setText('mic-status', mic.available ? '监听中' : '不可用');
        setCardState('mic-status', mic.available);

        // TTS
        const tts = devices.tts || {};
        setText('tts-status', tts.available ? '正常' : '不可用');
        setCardState('tts-status', tts.available);

        // ASR
        const asr = devices.asr || {};
        setText('asr-status', asr.available ? '正常' : '不可用');
        setCardState('asr-status', asr.available);

        // LLM
        const llm = devices.llm || {};
        setText('ai-status', llm.available ? '在线' : '不可用');
        setCardState('ai-status', llm.available);

    } catch (error) {
        settled = true;
        clearTimeout(fallbackTimer);
        console.error('设备状态检测失败:', error);
        ['camera-status', 'mic-status', 'tts-status', 'asr-status', 'ai-status'].forEach(id => {
            setText(id, '检测失败');
        });
    }
}

function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
}

function setCardState(id, ok) {
    const el = document.getElementById(id);
    if (!el) return;
    const card = el.closest('.status-card');
    if (card) card.classList.toggle('device-ok', ok);
}

// ===================================
// 健康数据管理
// ===================================
async function loadHealthData() {
    try {
        const response = await fetch(`${API_BASE}/health/records`);
        const data = await response.json();
        if (data.records) {
            state.healthRecords = data.records;
            updateHealthDisplay(data.records);
        }
    } catch (error) {
        console.error('加载健康数据失败:', error);
    }
}

function updateHealthDisplay(records) {
    if (!records || records.length === 0) return;

    const latest = {
        blood_pressure: records.find(r => r.record_type === 'blood_pressure'),
        blood_sugar: records.find(r => r.record_type === 'blood_sugar'),
        heart_rate: records.find(r => r.record_type === 'heart_rate')
    };

    if (latest.blood_pressure) {
        document.getElementById('blood-pressure').textContent =
            `${latest.blood_pressure.value} ${latest.blood_pressure.unit}`;
    }
    if (latest.blood_sugar) {
        document.getElementById('blood-sugar').textContent =
            `${latest.blood_sugar.value} ${latest.blood_sugar.unit}`;
    }
    if (latest.heart_rate) {
        document.getElementById('heart-rate').textContent =
            `${latest.heart_rate.value} ${latest.heart_rate.unit}`;
    }
}

function showAddHealthRecordDialog() {
    const recordType = prompt('请输入记录类型（血压/血糖/心率）：');
    if (!recordType) return;
    const value = prompt('请输入数值：');
    if (!value) return;
    addHealthRecord(recordType, value);
}

async function addHealthRecord(type, value) {
    try {
        const response = await fetch(`${API_BASE}/health/record`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ type, value })
        });
        const data = await response.json();
        if (data.success) {
            showNotification('成功', '健康记录已添加', 'success');
            loadHealthData();
        } else {
            showNotification('错误', data.message || '添加失败', 'error');
        }
    } catch (error) {
        showNotification('错误', '添加失败，请稍后重试', 'error');
    }
}

// ===================================
// 紧急求助
// ===================================
async function handleEmergency() {
    if (!confirm('确定要触发紧急求助吗？')) return;

    try {
        const response = await fetch(`${API_BASE}/emergency/trigger`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' }
        });
        const data = await response.json();
        showNotification('紧急求助', '已触发紧急求助程序', 'emergency');
        if (data.contacts && data.contacts.length > 0) {
            updateEmergencyContacts(data.contacts);
        }
    } catch (error) {
        showNotification('错误', '紧急求助遇到问题，请直接拨打紧急电话！', 'error');
    }
}

async function loadEmergencyContacts() {
    try {
        const response = await fetch(`${API_BASE}/emergency/contacts`);
        const data = await response.json();
        if (data.contacts) updateEmergencyContacts(data.contacts);
    } catch (error) {
        console.error('加载紧急联系人失败:', error);
    }
}

function updateEmergencyContacts(contacts) {
    state.emergencyContacts = contacts;
    const contactsList = document.getElementById('contacts-list');
    if (!contactsList) return;

    if (contacts.length === 0) {
        contactsList.innerHTML = `
            <div class="contact-item">
                <span class="contact-name">暂无联系人</span>
                <span class="contact-phone">请先添加</span>
            </div>`;
        return;
    }

    contactsList.innerHTML = contacts.map(contact => `
        <div class="contact-item">
            <span class="contact-name">${contact.name} (${contact.relationship || '联系人'})</span>
            <span class="contact-phone">${contact.phone}</span>
        </div>
    `).join('');
}

// ===================================
// 智能家居同步
// ===================================
function syncSmartHomeCardByTool(tool, userInput, args) {
    if (!tool) return;

    if (tool === 'turn_on_light') {
        const location = (args && args.location) || inferLocation(userInput) || '客厅';
        const action = (args && args.action) || inferAction(userInput) || '打开';
        const button = findControlButton('light', location);
        if (button) setControlButtonState(button, action !== '关闭', action !== '关闭' ? '开' : '关');
        return;
    }

    if (tool === 'open_curtain') {
        const location = (args && args.location) || inferLocation(userInput) || '客厅';
        const action = (args && args.action) || inferAction(userInput) || '打开';
        const button = findControlButton('curtain', location);
        if (button) setControlButtonState(button, action !== '关闭', action !== '关闭' ? '开' : '关');
        return;
    }

    if (tool === 'adjust_ac') {
        const button = findControlButton('ac');
        if (button) {
            const action = (args && args.action) || inferAction(userInput) || '打开';
            if (action === '关闭') {
                setControlButtonState(button, false, '关');
            } else {
                const temp = args && args.temperature ? `${args.temperature}°C` : '26°C';
                setControlButtonState(button, true, temp);
            }
        }
        return;
    }

    if (tool === 'control_tv') {
        const button = findControlButton('tv');
        if (button) {
            const isOn = !args || !args.action || args.action !== '关闭';
            setControlButtonState(button, isOn, isOn ? '开' : '关');
        }
        return;
    }

    if (tool === 'play_music') {
        const button = findControlButton('music');
        if (button) {
            const action = (args && args.action) || inferAction(userInput) || '打开';
            setControlButtonState(button, action !== '关闭', action !== '关闭' ? '开' : '关');
        }
    }
}

function inferLocation(text) {
    if (!text) return null;
    const locations = ['客厅', '卧室', '厨房', '卫生间', '阳台', '书房'];
    for (const l of locations) {
        if (text.includes(l)) return l;
    }
    return null;
}

function inferAction(text) {
    if (!text) return null;
    if (text.includes('关闭') || text.includes('关掉') || text.includes('关灯')) return '关闭';
    if (text.includes('打开') || text.includes('开启') || text.includes('开灯')) return '打开';
    return null;
}

function findControlButton(device, location = null) {
    const buttons = document.querySelectorAll(`.control-button[data-device="${device}"]`);
    if (!buttons || buttons.length === 0) return null;
    if (!location) return buttons[0];
    for (const btn of buttons) {
        if ((btn.dataset.location || '') === location) return btn;
    }
    return buttons[0];
}

function setControlButtonState(button, isOn, statusText) {
    if (!button) return;
    button.classList.toggle('active', isOn);
    const statusEl = button.querySelector('.control-status');
    if (statusEl && statusText) statusEl.textContent = statusText;
}

// ===================================
// Toast
// ===================================
function showToast(message, type = 'info') {
    const host = document.getElementById('toast-host');
    if (!host) return;

    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    el.textContent = message;
    host.appendChild(el);

    requestAnimationFrame(() => { el.classList.add('toast-in'); });

    setTimeout(() => {
        el.classList.remove('toast-in');
        el.classList.add('toast-out');
        setTimeout(() => { try { host.removeChild(el); } catch {} }, 250);
    }, 2800);
}

// ===================================
// 错误处理
// ===================================
window.addEventListener('error', (e) => {
    console.error('Global error:', e.error);
});

window.addEventListener('unhandledrejection', (e) => {
    console.error('Unhandled promise:', e.reason);
});
