// ===================================
// 智护长伴 - 完整应用逻辑
// ===================================

// API 配置
const API_BASE = '/api';
let sessionId = 'default_' + Date.now();

// 状态管理
const state = {
    isRecording: false,
    isProcessing: false,
    isSpeaking: false,
    audioBlob: null,
    mediaRecorder: null,
    audioChunks: [],
    sseConnection: null,
    lastEventId: 0,
    lastAudioUrl: null,
    lastAssistantText: null,
    lastConversationText: null,
    healthRecords: [],
    emergencyContacts: []
};

// ===================================
// 初始化
// ===================================
document.addEventListener('DOMContentLoaded', () => {
    console.log('智护长伴启动...');
    initEventListeners();
    initSSEConnection();
    loadHealthData();
    loadEmergencyContacts();
    addWelcomeMessage();
    checkSystemHealth();
});

function initEventListeners() {
    // 语音按钮
    const voiceButton = document.getElementById('voice-button');
    if (voiceButton) {
        voiceButton.addEventListener('click', toggleRecording);
    }

    // 播放按钮
    const playButton = document.getElementById('play-button');
    if (playButton) {
        playButton.addEventListener('click', playLastResponse);
    }

    // 智能家居控制按钮
    const controlButtons = document.querySelectorAll('.control-button');
    controlButtons.forEach(button => {
        button.addEventListener('click', handleSmartHomeControl);
    });

    // 添加健康记录按钮
    const addRecordButton = document.getElementById('add-record-button');
    if (addRecordButton) {
        addRecordButton.addEventListener('click', showAddHealthRecordDialog);
    }

    // 紧急求助按钮
    const emergencyButton = document.getElementById('emergency-button');
    if (emergencyButton) {
        emergencyButton.addEventListener('click', handleEmergency);
    }
}

// ===================================
// SSE 连接 - 实时事件推送
// ===================================
function initSSEConnection() {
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

        eventSource.onerror = (error) => {
            console.error('SSE连接错误:', error);
            // 5秒后重连
            setTimeout(initSSEConnection, 5000);
        };

        state.sseConnection = eventSource;
    } catch (error) {
        console.error('SSE初始化失败:', error);
        // SSE不支持，降级为轮询
        setInterval(pollEvents, 5000);
    }
}

function handleServerEvent(event) {
    console.log('收到服务器事件:', event);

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
    // SSE不支持时的降级方案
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
    console.log('紧急警报:', data);

    // 显示紧急通知
    showNotification('🆘 紧急警报', data.message || '检测到紧急情况！', 'emergency');

    // 播放警报声音（如果支持）
    if ('Notification' in window && Notification.permission === 'granted') {
        new Notification('🆘 智护长伴 - 紧急警报', {
            body: data.message,
            icon: '/static/icon-192.png',
            tag: 'emergency',
            requireInteraction: true
        });
    }
}

function handleCareReminder(data) {
    console.log('关怀提醒:', data);

    // 显示关怀提醒
    showNotification('💝 关怀提醒', data.message || '该起来活动活动了', 'info');

    // 添加到对话
    addAssistantMessage(data.message);
}

function handleConversationEvent(data) {
    console.log('对话事件:', data);

    if (data.user_input) {
        addUserMessage(data.user_input);
        state.lastConversationText = data.user_input;
    }

    if (data.response) {
        addAssistantMessage(data.response);
        state.lastAssistantText = data.response;
        enablePlayButton(true);
    }

    if (data.audio_url) {
        state.lastAudioUrl = data.audio_url;
        enablePlayButton(true);
    }

    // 如果有工具调用，显示反馈
    if (data.tool_used) {
        showActionFeedback(`工具已执行: ${data.tool_used}`);
        syncSmartHomeCardByTool(data.tool_used, data.user_input || '', null);
    }
}

function handleToolExecuted(data) {
    console.log('工具执行:', data);
    showActionFeedback(`已执行: ${data.tool}`);
    syncSmartHomeCardByTool(data.tool, '', data.args || null);
}

function handleVideoEvent(data) {
    console.log('视频事件:', data);

    if (data.action === 'fall_detected') {
        updateStatus('camera', 'danger');
    } else {
        updateStatus('camera', 'active');
    }
}

// ===================================
// 语音录制
// ===================================
async function toggleRecording() {
    if (state.isRecording) {
        stopRecording();
    } else {
        await startRecording();
    }
}

async function startRecording() {
    if (state.isRecording || state.isProcessing || state.isSpeaking) {
        console.log('正在处理中，请稍候...');
        return;
    }

    try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        state.mediaRecorder = new MediaRecorder(stream, {
            mimeType: 'audio/webm;codecs=opus'
        });
        state.audioChunks = [];

        state.mediaRecorder.ondataavailable = (event) => {
            if (event.data.size > 0) {
                state.audioChunks.push(event.data);
            }
        };

        state.mediaRecorder.onstop = async () => {
            state.mediaRecorder.stream.getTracks().forEach(track => track.stop());

            const mimeType = state.mediaRecorder.mimeType || 'audio/webm';
            state.audioBlob = new Blob(state.audioChunks, { type: mimeType });

            console.log('录音完成，大小:', state.audioBlob.size, '字节');

            state.isRecording = false;
            updateVoiceButtonState('idle');
            await processAudio();
        };

        state.mediaRecorder.start(100);
        state.isRecording = true;
        updateVoiceButtonState('recording');
        updateStatus('mic', 'listening');

    } catch (error) {
        console.error('无法访问麦克风:', error);
        showNotification('错误', '无法访问麦克风，请检查权限设置', 'error');
    }
}

function stopRecording() {
    if (!state.isRecording) {
        console.log('当前没有录音');
        return;
    }

    console.log('停止录音...');
    if (state.mediaRecorder && state.mediaRecorder.state === 'recording') {
        state.mediaRecorder.stop();
    }

    state.isRecording = false;
    updateVoiceButtonState('processing');
    updateStatus('mic', 'processing');
}

async function processAudio() {
    state.isProcessing = true;
    updateStatus('mic', 'processing');

    try {
        console.log('开始处理音频...');
        const wavBlob = await convertToWav(state.audioBlob);
        console.log('WAV 转换完成，大小:', wavBlob.size, '字节');

        const reader = new FileReader();
        reader.onloadend = async () => {
            try {
                const base64Audio = reader.result.split(',')[1];
                console.log('音频 Base64 大小:', base64Audio.length, '字符');

                const response = await fetch(`${API_BASE}/audio/process`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        audio: base64Audio,
                        session_id: sessionId
                    })
                });

                const data = await response.json();
                console.log('响应数据:', data);

                if (data.error) {
                    throw new Error(data.error);
                }

                // 显示识别的文本
                if (data.text) {
                    addUserMessage(data.text);
                    state.lastConversationText = data.text;
                }

                // 显示AI回复
                if (data.response) {
                    addAssistantMessage(data.response);

                    state.lastAssistantText = data.response;
                    enablePlayButton(true);
                    if (data.audio_url) {
                        state.lastAudioUrl = data.audio_url;
                    }
                }
                state.isProcessing = false;
                updateStatus('mic', 'idle');

            } catch (error) {
                console.error('处理音频时出错:', error);
                addAssistantMessage(`处理失败: ${error.message}`);
                state.isProcessing = false;
                updateStatus('mic', 'error');
            }
        };
        reader.readAsDataURL(wavBlob);

    } catch (error) {
        console.error('音频转换失败:', error);
        addAssistantMessage(`音频转换失败: ${error.message}`);
        state.isProcessing = false;
        updateStatus('mic', 'error');
    }
}

async function convertToWav(blob) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = async () => {
            try {
                const arrayBuffer = reader.result;
                const audioContext = new (window.AudioContext || window.webkitAudioContext)({
                    sampleRate: 16000
                });

                const audioBuffer = await audioContext.decodeAudioData(arrayBuffer);

                const numberOfChannels = 1;
                const sampleRate = 16000;
                const bitsPerSample = 16;
                const bytesPerSample = bitsPerSample / 8;
                const blockAlign = numberOfChannels * bytesPerSample;

                let audioData;
                if (audioBuffer.numberOfChannels > 1) {
                    const leftChannel = audioBuffer.getChannelData(0);
                    const rightChannel = audioBuffer.getChannelData(1);
                    audioData = new Float32Array(leftChannel.length);
                    for (let i = 0; i < leftChannel.length; i++) {
                        audioData[i] = (leftChannel[i] + rightChannel[i]) / 2;
                    }
                } else {
                    audioData = audioBuffer.getChannelData(0);
                }

                const dataLength = audioData.length * bytesPerSample;
                const buffer = new ArrayBuffer(44 + dataLength);
                const view = new DataView(buffer);

                const writeString = (offset, string) => {
                    for (let i = 0; i < string.length; i++) {
                        view.setUint8(offset + i, string.charCodeAt(i));
                    }
                };

                writeString(0, 'RIFF');
                view.setUint32(4, 36 + dataLength, true);
                writeString(8, 'WAVE');
                writeString(12, 'fmt ');
                view.setUint32(16, 16, true);
                view.setUint16(20, 1, true);
                view.setUint16(22, numberOfChannels, true);
                view.setUint32(24, sampleRate, true);
                view.setUint32(28, sampleRate * blockAlign, true);
                view.setUint16(32, blockAlign, true);
                view.setUint16(34, bitsPerSample, true);
                writeString(36, 'data');
                view.setUint32(40, dataLength, true);

                let offset = 44;
                for (let i = 0; i < audioData.length; i++) {
                    const sample = Math.max(-1, Math.min(1, audioData[i]));
                    const intSample = sample < 0 ? sample * 0x8000 : sample * 0x7FFF;
                    view.setInt16(offset, intSample, true);
                    offset += 2;
                }

                audioContext.close();
                resolve(new Blob([buffer], { type: 'audio/wav' }));

            } catch (error) {
                reject(error);
            }
        };
        reader.onerror = () => reject(reader.error);
        reader.readAsArrayBuffer(blob);
    });
}

function playTTS(base64Audio) {
    try {
        const audioData = atob(base64Audio);
        const arrayBuffer = new ArrayBuffer(audioData.length);
        const view = new Uint8Array(arrayBuffer);

        for (let i = 0; i < audioData.length; i++) {
            view[i] = audioData.charCodeAt(i);
        }

        const audioBlob = new Blob([arrayBuffer], { type: 'audio/wav' });
        const audioUrl = URL.createObjectURL(audioBlob);

        const audio = new Audio(audioUrl);
        audio.play();

        state.isSpeaking = true;
        updateStatus('ai', 'speaking');

        audio.onended = () => {
            state.isSpeaking = false;
            updateStatus('ai', 'online');
            URL.revokeObjectURL(audioUrl);
        };

    } catch (error) {
        console.error('TTS 播放失败:', error);
        state.isSpeaking = false;
        updateStatus('ai', 'online');
    }
}

function playLastResponse() {
    // 优先播放助手response文本（你要求的“好的，已为你打开客厅灯”这类）
    if (state.lastAssistantText) {
        speakText(state.lastAssistantText);
        return;
    }
    if (state.lastAudioUrl) {
        const audio = new Audio(state.lastAudioUrl);
        state.isSpeaking = true;
        updateStatus('ai', 'speaking');
        audio.play().catch(() => {
            showToast('播放失败', 'error');
            state.isSpeaking = false;
            updateStatus('ai', 'online');
        });
        audio.onended = () => {
            state.isSpeaking = false;
            updateStatus('ai', 'online');
        };
        return;
    }
    if (state.lastConversationText) {
        speakText(state.lastConversationText);
        return;
    }
    showToast('暂无语音可播放', 'info');
}

// ===================================
// 智能家居控制
// ===================================
function handleSmartHomeControl(event) {
    const button = event.currentTarget;
    const device = button.dataset.device;
    const location = button.dataset.location;

    console.log('控制设备:', device, location);

    // 切换激活状态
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

    // 更新状态显示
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

    // 发送控制命令到后端
    sendDeviceControl(device, location, action);
}

async function sendDeviceControl(device, location, action) {
    try {
        await fetch(`${API_BASE}/smart-home/control`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                device: device,
                location: location,
                action: action
            })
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

        setTimeout(() => {
            feedback.style.display = 'none';
        }, 3000);
    }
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
    if (!records || records.length === 0) {
        return;
    }

    // 找到最近的各项记录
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
    // 简化版：使用prompt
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
            body: JSON.stringify({
                type: type,
                value: value
            })
        });

        const data = await response.json();

        if (data.success) {
            showNotification('成功', '健康记录已添加', 'success');
            loadHealthData(); // 重新加载数据
        } else {
            showNotification('错误', data.message || '添加失败', 'error');
        }
    } catch (error) {
        console.error('添加健康记录失败:', error);
        showNotification('错误', '添加失败，请稍后重试', 'error');
    }
}

// ===================================
// 紧急求助
// ===================================
async function handleEmergency() {
    if (!confirm('确定要触发紧急求助吗？')) {
        return;
    }

    try {
        const response = await fetch(`${API_BASE}/emergency/trigger`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' }
        });

        const data = await response.json();

        showNotification('🆘 紧急求助', '已触发紧急求助程序，正在联系紧急联系人', 'emergency');

        if (data.contacts && data.contacts.length > 0) {
            updateEmergencyContacts(data.contacts);
        }

    } catch (error) {
        console.error('紧急求助失败:', error);
        showNotification('错误', '紧急求助遇到问题，请直接拨打紧急电话！', 'error');
    }
}

async function loadEmergencyContacts() {
    try {
        const response = await fetch(`${API_BASE}/emergency/contacts`);
        const data = await response.json();

        if (data.contacts) {
            updateEmergencyContacts(data.contacts);
        }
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
            </div>
        `;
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
// UI 辅助函数
// ===================================
function addUserMessage(text) {
    const userMessage = document.getElementById('user-message');
    const userText = document.getElementById('user-text');

    if (userMessage && userText) {
        userText.textContent = text;
        userMessage.style.display = 'block';
    }
}

function addAssistantMessage(text) {
    const assistantMessage = document.getElementById('assistant-message');
    const assistantText = document.getElementById('assistant-text');

    if (assistantMessage && assistantText) {
        assistantText.textContent = text;
        assistantMessage.style.display = 'block';
    }
}

function addWelcomeMessage() {
    addAssistantMessage('爷爷/奶奶，您好！我是智护长伴。点击麦克风说话，我会帮助您。');
}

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
            eventText = `🆘 ${event.data.message || '紧急警报'}`;
            break;
        case 'care_reminder':
            eventText = `💝 ${event.data.message || '关怀提醒'}`;
            break;
        case 'conversation':
            eventText = `💬 对话: ${event.data.user_input || ''}`;
            break;
        case 'tool_executed':
            eventText = `🔧 工具: ${event.data.tool}`;
            break;
        default:
            eventText = `📌 ${event.type}`;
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

function updateVoiceButtonState(status) {
    const voiceButton = document.getElementById('voice-button');
    if (!voiceButton) return;

    voiceButton.classList.remove('recording');

    switch (status) {
        case 'recording':
            voiceButton.classList.add('recording');
            voiceButton.querySelector('.voice-text').textContent = '录音中...';
            break;
        case 'processing':
            voiceButton.querySelector('.voice-text').textContent = '处理中...';
            break;
        default:
            voiceButton.querySelector('.voice-text').textContent = '点击说话';
    }
}

function updateStatus(component, status) {
    const statusMap = {
        camera: {
            elementId: 'camera-status',
            statusMap: {
                'online': '正常',
                'active': '活跃',
                'danger': '异常',
                'offline': '离线'
            }
        },
        mic: {
            elementId: 'mic-status',
            statusMap: {
                'idle': '待机',
                'listening': '聆听中',
                'processing': '处理中',
                'error': '错误'
            }
        },
        ai: {
            elementId: 'ai-status',
            statusMap: {
                'online': '在线',
                'speaking': '播放中',
                'processing': '思考中',
                'offline': '离线'
            }
        },
        system: {
            elementId: null, // 系统状态没有单独的显示
            statusMap: {}
        }
    };

    const config = statusMap[component];
    if (!config) return;

    const statusText = config.statusMap[status];
    if (!statusText) return;

    if (config.elementId) {
        const element = document.getElementById(config.elementId);
        if (element) {
            element.textContent = statusText;
        }
    }
}

function showNotification(title, message, type = 'info') {
    console.log(`[${type}] ${title}: ${message}`);

    // 使用自定义通知或浏览器通知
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
    if (text.includes('关闭') || text.includes('关掉')) return '关闭';
    if (text.includes('打开') || text.includes('开启')) return '打开';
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

function enablePlayButton(enabled) {
    const playButton = document.getElementById('play-button');
    if (!playButton) return;
    playButton.disabled = !enabled;
    playButton.setAttribute('aria-disabled', String(!enabled));
}

function showToast(message, type = 'info') {
    const host = document.getElementById('toast-host');
    if (!host) return;

    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    el.textContent = message;
    host.appendChild(el);

    requestAnimationFrame(() => {
        el.classList.add('toast-in');
    });

    setTimeout(() => {
        el.classList.remove('toast-in');
        el.classList.add('toast-out');
        setTimeout(() => {
            try { host.removeChild(el); } catch {}
        }, 250);
    }, 2800);
}

async function checkSystemHealth() {
    try {
        const response = await fetch(`${API_BASE}/health`);
        const data = await response.json();

        if (data.status === 'healthy') {
            console.log('✅ 系统健康');
        } else {
            console.warn('⚠️ 系统状态异常');
        }

        return data.status === 'healthy';
    } catch (error) {
        console.error('❌ 健康检查失败:', error);
        return false;
    }
}

// ===================================
// 键盘快捷键
// ===================================
document.addEventListener('keydown', (e) => {
    // 空格键开始/停止录音
    if (e.code === 'Space' && !e.repeat) {
        e.preventDefault();
        if (!state.isRecording) {
            startRecording();
        }
    }
});

document.addEventListener('keyup', (e) => {
    if (e.code === 'Space') {
        e.preventDefault();
        stopRecording();
    }
});

// ===================================
// 错误处理
// ===================================
window.addEventListener('error', (e) => {
    console.error('发生错误:', e.error);
});

window.addEventListener('unhandledrejection', (e) => {
    console.error('未处理的Promise错误:', e.reason);
});
